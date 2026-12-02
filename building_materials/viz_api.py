"""Domain-agnostic aggregation queries for programmatic graph & ingestion visualization."""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING

import yaml

from .compare import classify_band
from .model import ROOT

if TYPE_CHECKING:
    from .store import MaterialStore

SQL_CHUNK = 500


def _chunks(items: list[str], size: int = SQL_CHUNK):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def list_property_guides(store: "MaterialStore") -> dict[str, dict]:
    """Return every registered property guide directly from SQLite."""
    out: dict[str, dict] = {}
    for row in store.conn.execute("SELECT * FROM property_guides ORDER BY property"):
        out[row["property"]] = {
            "property": row["property"],
            **store._row_to_property_guide(row),
        }
    return out


def _folder_category(source_file: str | None, fallback: str) -> str:
    if not source_file:
        return fallback
    parts = Path(source_file).parts
    if len(parts) >= 3:
        raw = parts[1]
    elif len(parts) == 2:
        raw = Path(parts[1]).stem
    else:
        return fallback
    return raw.replace("-", " ").replace("_", " ").title()


def catalog_summary(store: "MaterialStore") -> dict:
    """Return graph-driven division tree, enriched product models, materials, and chemicals."""
    conn = store.conn

    # 1. Load all referenceDesign nodes & hasPart edges
    rd_rows = conn.execute(
        "SELECT id, label, description, scale, expected_profile_json FROM nodes WHERE kind = 'referenceDesign' ORDER BY id"
    ).fetchall()
    rd_map: dict[str, dict] = {}
    for r in rd_rows:
        rd_map[r["id"]] = {
            "id": r["id"],
            "label": r["label"],
            "description": r["description"],
            "scale": r["scale"],
            "expectedProfile": json.loads(r["expected_profile_json"]) if r["expected_profile_json"] else None,
            "identifiers": [],
            "parentId": None,
            "children": [],
            "directModelCount": 0,
            "directVariantCount": 0,
            "totalModelCount": 0,
            "totalVariantCount": 0,
            "brands": set(),
        }

    for ir in conn.execute(
        "SELECT node_id, namespace, value FROM node_identifiers WHERE node_id IN (SELECT id FROM nodes WHERE kind = 'referenceDesign')"
    ):
        if ir["node_id"] in rd_map:
            rd_map[ir["node_id"]]["identifiers"].append({"namespace": ir["namespace"], "value": ir["value"]})

    for er in conn.execute(
        """
        SELECT subject_id, target_id, qual_sequence
        FROM statements
        WHERE predicate = 'hasPart'
          AND subject_id IN (SELECT id FROM nodes WHERE kind = 'referenceDesign')
          AND target_id IN (SELECT id FROM nodes WHERE kind = 'referenceDesign')
        ORDER BY COALESCE(qual_sequence, 999), target_id
        """
    ):
        parent_id, child_id = er["subject_id"], er["target_id"]
        if parent_id in rd_map and child_id in rd_map and rd_map[child_id]["parentId"] is None:
            rd_map[child_id]["parentId"] = parent_id
            rd_map[parent_id]["children"].append(child_id)

    # Top-level division lookup (direct child of 'building')
    top_divisions = set(rd_map.get("building", {}).get("children", []))

    def find_division(design_id: str | None) -> str | None:
        cur = design_id
        seen: set[str] = set()
        while cur and cur not in seen:
            seen.add(cur)
            if cur in top_divisions:
                return cur
            parent = rd_map.get(cur, {}).get("parentId")
            if not parent or parent == "building":
                return cur if cur != "building" else None
            cur = parent
        return None

    # 2. Load productModels, manufacturers, realizesDesign, and variant counts
    pm_rows = conn.execute(
        """
        SELECT n.id, n.label, n.description, n.parameters_json, g.summary
        FROM nodes n
        LEFT JOIN node_guides g ON g.node_id = n.id
        WHERE n.kind = 'productModel'
        ORDER BY n.label
        """
    ).fetchall()

    pm_design: dict[str, str] = {}
    for r in conn.execute(
        "SELECT subject_id, target_id FROM statements WHERE predicate = 'realizesDesign'"
    ):
        pm_design[r["subject_id"]] = r["target_id"]

    pm_mfr: dict[str, tuple[str, str]] = {}
    for r in conn.execute(
        """
        SELECT s.subject_id, a.id AS actor_id, a.label AS actor_label
        FROM statements s
        JOIN nodes a ON a.id = s.target_id
        WHERE s.predicate = 'manufacturedBy'
        """
    ):
        pm_mfr[r["subject_id"]] = (r["actor_id"], r["actor_label"])

    pm_var_counts: dict[str, int] = defaultdict(int)
    for r in conn.execute(
        """
        SELECT target_id AS model_id, COUNT(DISTINCT subject_id) AS cnt
        FROM statements
        WHERE predicate = 'isVariantOf'
        GROUP BY target_id
        """
    ):
        pm_var_counts[r["model_id"]] = r["cnt"]

    pm_idents: dict[str, list[dict]] = defaultdict(list)
    for r in conn.execute(
        "SELECT node_id, namespace, value FROM node_identifiers WHERE node_id IN (SELECT id FROM nodes WHERE kind = 'productModel')"
    ):
        pm_idents[r["node_id"]].append({"namespace": r["namespace"], "value": r["value"]})

    # Per-model quick numeric metric ranges (across variants + direct model statements)
    var_to_model: dict[str, str] = {}
    for r in conn.execute(
        "SELECT subject_id, target_id FROM statements WHERE predicate = 'isVariantOf'"
    ):
        var_to_model[r["subject_id"]] = r["target_id"]

    model_prop_vals: dict[str, dict[tuple[str, str], list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in conn.execute(
        """
        SELECT subject_id, property, quantity_value, quantity_unit
        FROM statements
        WHERE property IS NOT NULL AND quantity_value IS NOT NULL
        """
    ):
        sid = r["subject_id"]
        mid = var_to_model.get(sid, sid)
        model_prop_vals[mid][(r["property"], r["quantity_unit"] or "")].append(float(r["quantity_value"]))

    prop_guides = list_property_guides(store)

    products: list[dict] = []
    for r in pm_rows:
        mid = r["id"]
        design_id = pm_design.get(mid)
        div_id = find_division(design_id)
        mfr_id, mfr_label = pm_mfr.get(mid, (None, None))
        vcnt = pm_var_counts.get(mid, 0)

        if design_id and design_id in rd_map:
            rd_map[design_id]["directModelCount"] += 1
            rd_map[design_id]["directVariantCount"] += vcnt
            if mfr_id:
                rd_map[design_id]["brands"].add(mfr_id)

        # Pick up to 3 headline metrics ordered by expectedProfile priority then count
        expected_props = list((rd_map.get(design_id or "", {}).get("expectedProfile") or {}).get("properties") or [])
        prop_entries = []
        for (prop, unit), vals in model_prop_vals.get(mid, {}).items():
            if not vals:
                continue
            p_rank = expected_props.index(prop) if prop in expected_props else 999
            g = prop_guides.get(prop, {})
            prop_entries.append({
                "property": prop,
                "label": g.get("title") or prop,
                "unit": unit,
                "min": min(vals),
                "max": max(vals),
                "count": len(vals),
                "_rank": p_rank,
            })
        prop_entries.sort(key=lambda x: (x["_rank"], -x["count"], x["property"]))
        primary_metrics = [{k: v for k, v in e.items() if k != "_rank"} for e in prop_entries[:3]]

        products.append({
            "id": mid,
            "kind": "productModel",
            "label": r["label"],
            "description": r["description"],
            "identifiers": pm_idents.get(mid, []),
            "guide": {"summary": r["summary"]} if r["summary"] else None,
            "designId": design_id,
            "designLabel": rd_map[design_id]["label"] if design_id in rd_map else "Unclassified",
            "divisionId": div_id,
            "divisionLabel": rd_map[div_id]["label"] if div_id in rd_map else "Other",
            "manufacturerId": mfr_id,
            "manufacturerLabel": mfr_label,
            "variantCount": vcnt,
            "primaryMetrics": primary_metrics,
        })

    # Roll up counts along the referenceDesign tree
    def rollup(nid: str) -> tuple[int, int, set[str]]:
        node = rd_map[nid]
        tm = node["directModelCount"]
        tv = node["directVariantCount"]
        tb = set(node["brands"])
        for cid in node["children"]:
            cm, cv, cb = rollup(cid)
            tm += cm
            tv += cv
            tb |= cb
        node["totalModelCount"] = tm
        node["totalVariantCount"] = tv
        node["brandCount"] = len(tb)
        return tm, tv, tb

    if "building" in rd_map:
        rollup("building")
    for nid in rd_map:
        if rd_map[nid]["totalModelCount"] == 0 and rd_map[nid]["directModelCount"] > 0:
            rollup(nid)

    divisions = []
    for nid, d in rd_map.items():
        u2 = next((i["value"] for i in d["identifiers"] if i["namespace"] == "uniformat2"), None)
        mf = next((i["value"] for i in d["identifiers"] if i["namespace"] == "masterformat"), None)
        divisions.append({
            "id": nid,
            "label": d["label"],
            "parentId": d["parentId"],
            "children": d["children"],
            "uniformat2": u2,
            "masterformat": mf,
            "expectedProfile": d["expectedProfile"],
            "directModelCount": d["directModelCount"],
            "directVariantCount": d["directVariantCount"],
            "totalModelCount": d["totalModelCount"],
            "totalVariantCount": d["totalVariantCount"],
            "brandCount": d.get("brandCount", len(d["brands"])),
            "isRealized": d["directModelCount"] > 0,
        })

    # 3. Enriched Materials & Chemicals (category derived strictly from data file folder)
    mat_used: dict[str, int] = defaultdict(int)
    for r in conn.execute("SELECT target_id, COUNT(DISTINCT subject_id) AS cnt FROM statements WHERE predicate = 'madeOf' GROUP BY target_id"):
        mat_used[r["target_id"]] = r["cnt"]

    mat_chem: dict[str, int] = defaultdict(int)
    for r in conn.execute("SELECT subject_id, COUNT(DISTINCT target_id) AS cnt FROM statements WHERE predicate IN ('hasComposition', 'includesChemical') GROUP BY subject_id"):
        mat_chem[r["subject_id"]] = r["cnt"]

    mat_inc: dict[str, int] = defaultdict(int)
    for r in conn.execute("SELECT subject_id, target_id FROM statements WHERE predicate = 'incompatibleWith'"):
        mat_inc[r["subject_id"]] += 1
        mat_inc[r["target_id"]] += 1

    materials = []
    for r in conn.execute(
        """
        SELECT n.id, n.label, n.source_file, g.summary
        FROM nodes n
        LEFT JOIN node_guides g ON g.node_id = n.id
        WHERE n.kind = 'material'
        ORDER BY n.label
        """
    ):
        mid = r["id"]
        materials.append({
            "id": mid,
            "kind": "material",
            "label": r["label"],
            "category": _folder_category(r["source_file"], "Materials"),
            "guide": {"summary": r["summary"]} if r["summary"] else None,
            "usedByCount": mat_used.get(mid, 0),
            "chemicalCount": mat_chem.get(mid, 0),
            "incompatibilityCount": mat_inc.get(mid, 0),
        })

    chem_used: dict[str, int] = defaultdict(int)
    for r in conn.execute(
        "SELECT target_id, COUNT(DISTINCT subject_id) AS cnt FROM statements WHERE predicate IN ('hasComposition', 'includesChemical') GROUP BY target_id"
    ):
        chem_used[r["target_id"]] = r["cnt"]

    chem_cas: dict[str, list[dict]] = defaultdict(list)
    for r in conn.execute(
        "SELECT node_id, namespace, value FROM node_identifiers WHERE node_id IN (SELECT id FROM nodes WHERE kind = 'chemicalEntity')"
    ):
        chem_cas[r["node_id"]].append({"namespace": r["namespace"], "value": r["value"]})

    chemicals = []
    for r in conn.execute(
        """
        SELECT n.id, n.label, n.source_file, g.summary
        FROM nodes n
        LEFT JOIN node_guides g ON g.node_id = n.id
        WHERE n.kind = 'chemicalEntity'
        ORDER BY n.label
        """
    ):
        cid = r["id"]
        chemicals.append({
            "id": cid,
            "kind": "chemicalEntity",
            "label": r["label"],
            "category": _folder_category(r["source_file"], "Chemicals"),
            "identifiers": chem_cas.get(cid, []),
            "guide": {"summary": r["summary"]} if r["summary"] else None,
            "usedByCount": chem_used.get(cid, 0),
        })

    # Corpus counts by kind
    kind_counts = {
        r["kind"]: r["cnt"]
        for r in conn.execute("SELECT kind, COUNT(*) AS cnt FROM nodes GROUP BY kind")
    }
    meta = store.meta()

    return {
        "counts": {
            **meta["counts"],
            "byKind": kind_counts,
            "realizedDesigns": sum(1 for d in divisions if d["isRealized"]),
        },
        "divisions": divisions,
        "products": products,
        "materials": materials,
        "chemicals": chemicals,
    }


def node_variants(store: "MaterialStore", node_id: str) -> dict:
    """Bulk-fetch all productVariants + numeric metrics + materials for a productModel or referenceDesign."""
    node = store.get_node(node_id, include_guide=False)
    conn = store.conn
    kind = node["kind"]

    if kind == "productModel":
        var_ids = [
            r["subject_id"]
            for r in conn.execute(
                "SELECT DISTINCT subject_id FROM statements WHERE predicate = 'isVariantOf' AND target_id = ? ORDER BY subject_id",
                (node_id,),
            )
        ]
        design_row = conn.execute(
            "SELECT target_id FROM statements WHERE predicate = 'realizesDesign' AND subject_id = ? LIMIT 1",
            (node_id,),
        ).fetchone()
        design_id = design_row["target_id"] if design_row else None
    elif kind == "referenceDesign":
        design_id = node_id
        # Collect direct productVariants realizing this design AND variants of models realizing this design
        model_ids = [
            r["subject_id"]
            for r in conn.execute(
                """
                SELECT DISTINCT s.subject_id
                FROM statements s
                JOIN nodes n ON n.id = s.subject_id
                WHERE s.predicate = 'realizesDesign' AND s.target_id = ? AND n.kind = 'productModel'
                """,
                (node_id,),
            )
        ]
        var_set: set[str] = set()
        for r in conn.execute(
            """
            SELECT DISTINCT s.subject_id
            FROM statements s
            JOIN nodes n ON n.id = s.subject_id
            WHERE s.predicate = 'realizesDesign' AND s.target_id = ? AND n.kind = 'productVariant'
            """,
            (node_id,),
        ):
            var_set.add(r["subject_id"])
        for chunk in _chunks(model_ids):
            ph = ",".join("?" * len(chunk))
            for r in conn.execute(
                f"SELECT DISTINCT subject_id FROM statements WHERE predicate = 'isVariantOf' AND target_id IN ({ph})",
                chunk,
            ):
                var_set.add(r["subject_id"])
        var_ids = sorted(var_set)
    else:
        return {
            "node": {"id": node["id"], "kind": kind, "label": node["label"]},
            "properties": [],
            "variants": [],
        }

    expected_props: list[str] = []
    if design_id:
        dnode = store.get_node(design_id, include_guide=False)
        expected_props = list((dnode.get("expectedProfile") or {}).get("properties") or [])

    if not var_ids:
        return {
            "node": {"id": node["id"], "kind": kind, "label": node["label"], "designId": design_id},
            "properties": [],
            "variants": [],
        }

    # Hydrate variant basic info, parent model, brand, identifiers, materials, and numeric properties in chunks
    var_labels: dict[str, str] = {}
    var_idents: dict[str, list[dict]] = defaultdict(list)
    var_model: dict[str, tuple[str, str]] = {}
    model_brand: dict[str, tuple[str, str]] = {}
    var_materials: dict[str, list[dict]] = defaultdict(list)
    var_metrics: dict[str, dict[str, dict]] = defaultdict(dict)
    prop_scopes: dict[str, set[str]] = defaultdict(set)
    raw_stmts: list[tuple[str, str, str, float, str, float | None, str | None, str | None, str]] = []

    for r in conn.execute(
        """
        SELECT s.subject_id AS model_id, a.id AS actor_id, a.label AS actor_label
        FROM statements s
        JOIN nodes a ON a.id = s.target_id
        WHERE s.predicate = 'manufacturedBy'
        """
    ):
        model_brand[r["model_id"]] = (r["actor_id"], r["actor_label"])

    for chunk in _chunks(var_ids):
        ph = ",".join("?" * len(chunk))
        for r in conn.execute(f"SELECT id, label FROM nodes WHERE id IN ({ph})", chunk):
            var_labels[r["id"]] = r["label"]
        for r in conn.execute(
            f"SELECT node_id, namespace, value FROM node_identifiers WHERE node_id IN ({ph}) ORDER BY namespace, value",
            chunk,
        ):
            var_idents[r["node_id"]].append({"namespace": r["namespace"], "value": r["value"]})
        for r in conn.execute(
            f"""
            SELECT s.subject_id, m.id AS model_id, m.label AS model_label
            FROM statements s
            JOIN nodes m ON m.id = s.target_id
            WHERE s.predicate = 'isVariantOf' AND s.subject_id IN ({ph})
            """,
            chunk,
        ):
            var_model[r["subject_id"]] = (r["model_id"], r["model_label"])
        for r in conn.execute(
            f"""
            SELECT s.subject_id, m.id AS mat_id, m.label AS mat_label, s.qual_role
            FROM statements s
            JOIN nodes m ON m.id = s.target_id
            WHERE s.predicate = 'madeOf' AND s.subject_id IN ({ph})
            """,
            chunk,
        ):
            var_materials[r["subject_id"]].append({
                "id": r["mat_id"],
                "label": r["mat_label"],
                "role": r["qual_role"] or "",
            })
        for r in conn.execute(
            f"""
            SELECT subject_id, property, scope, quantity_value, quantity_unit,
                   si_value, si_unit, conditions, basis
            FROM statements
            WHERE subject_id IN ({ph})
              AND property IS NOT NULL
              AND quantity_value IS NOT NULL
            """,
            chunk,
        ):
            scope = r["scope"] or ""
            prop_scopes[r["property"]].add(scope)
            raw_stmts.append((
                r["subject_id"],
                r["property"],
                scope,
                float(r["quantity_value"]),
                r["quantity_unit"] or "",
                float(r["si_value"]) if r["si_value"] is not None else None,
                r["si_unit"],
                r["conditions"],
                r["basis"],
            ))

    # Build clean metric keys (only append ::scope when a property has multiple distinct scopes in this cohort)
    prop_guides = list_property_guides(store)
    metric_agg: dict[str, dict] = {}
    for sid, prop, scope, qval, qunit, sival, siunit, cond, basis in raw_stmts:
        multi_scope = len(prop_scopes[prop]) > 1 and bool(scope)
        key = f"{prop}::{scope}" if multi_scope else prop
        if key not in var_metrics[sid]:
            band = classify_band(store, prop, sival if sival is not None else qval)
            var_metrics[sid][key] = {
                "value": qval,
                "unit": qunit,
                "siValue": sival,
                "siUnit": siunit,
                "conditions": cond,
                "basis": basis,
                "band": band["label"] if band else None,
            }
            agg = metric_agg.setdefault(
                key,
                {
                    "key": key,
                    "property": prop,
                    "scope": scope or None,
                    "unit": qunit,
                    "siUnit": siunit,
                    "vals": [],
                    "siVals": [],
                },
            )
            agg["vals"].append(qval)
            if sival is not None:
                agg["siVals"].append(sival)

    properties = []
    for key, agg in metric_agg.items():
        prop = agg["property"]
        g = prop_guides.get(prop, {})
        base_label = g.get("title") or prop
        label = f"{base_label} ({agg['scope']})" if agg["scope"] and "::" in key else base_label
        vals = sorted(agg["vals"])
        si_vals = sorted(agg["siVals"])
        has_variance = len(vals) >= 2 and vals[0] != vals[-1]
        is_expected = prop in expected_props
        exp_idx = expected_props.index(prop) if is_expected else 999
        properties.append({
            "key": key,
            "property": prop,
            "scope": agg["scope"],
            "label": label,
            "unit": agg["unit"],
            "siUnit": agg["siUnit"],
            "ucumUnit": g.get("ucumUnit"),
            "betterDirection": g.get("betterDirection"),
            "bands": g.get("bands") or [],
            "count": len(vals),
            "min": vals[0],
            "median": median(vals),
            "max": vals[-1],
            "siMin": si_vals[0] if si_vals else None,
            "siMedian": median(si_vals) if si_vals else None,
            "siMax": si_vals[-1] if si_vals else None,
            "hasVariance": has_variance,
            "isExpected": is_expected,
            "_rank": (0 if has_variance else 1, 0 if is_expected else 1, exp_idx, -len(vals), key),
        })
    properties.sort(key=lambda p: p["_rank"])
    for p in properties:
        p.pop("_rank", None)

    variants = []
    for vid in var_ids:
        mid, mlabel = var_model.get(vid, (node_id if kind == "productModel" else None, node["label"] if kind == "productModel" else None))
        bid, blabel = model_brand.get(mid or "", (None, None))
        variants.append({
            "id": vid,
            "label": var_labels.get(vid, vid),
            "modelId": mid,
            "modelLabel": mlabel,
            "brandId": bid,
            "brandLabel": blabel,
            "identifiers": var_idents.get(vid, []),
            "materials": var_materials.get(vid, []),
            "metrics": var_metrics.get(vid, {}),
        })

    return {
        "node": {
            "id": node["id"],
            "kind": kind,
            "label": node["label"],
            "designId": design_id,
            "expectedProfile": (store.get_node(design_id, include_guide=False).get("expectedProfile") if design_id else None),
        },
        "properties": properties,
        "variants": variants,
    }


def ingestion_overview(root: Path = ROOT) -> dict:
    """Aggregate live ingestion reports, quarantine summaries, and coverage.yaml telemetry."""
    reports_dir = root / "ingestion" / "reports"
    quarantine_dir = root / "ingestion" / "quarantine"
    coverage_path = root / "docs" / "discovery" / "coverage.yaml"

    batches: list[dict] = []
    if reports_dir.is_dir():
        for rp in sorted(reports_dir.glob("*-report.json")):
            try:
                data = json.loads(rp.read_text(encoding="utf-8"))
            except Exception:
                continue
            report_id = rp.stem[:-len("-report")] if rp.stem.endswith("-report") else rp.stem
            bid = data.get("batch_id") or report_id
            is_promo = report_id.startswith("promo-")
            ra = data.get("row_accounting") or {}
            ca = data.get("column_accounting") or {}
            bo = data.get("bounds_and_outliers") or {}
            dc = data.get("denominator_coverage") or {}
            sc = data.get("spot_checks") or {}

            # Normalize HPD custom report shape as well as standard ingest-verify shape
            bronze_rows = int(ra.get("bronze_rows", ra.get("bronze_substance_rows", 0)) or 0)
            silver_rows = int(ra.get("silver_rows", ra.get("silver_substance_rows", 0)) or 0)
            gold_mapped = int(ra.get("gold_mapped_rows", ra.get("cas_verified_rows", 0)) or 0)
            quarantined = int(ra.get("quarantined_rows", 0) or 0)
            dedup = int(ra.get("deduplicated_rows", 0) or 0)
            passed = bool(data.get("passed", data.get("overall_passed", True)))
            samples_list = sc.get("samples") or sc.get("results") or sc.get("items") or []
            spot_sampled = int(sc.get("sampled", sc.get("sampled_count", sc.get("checked", len(samples_list)))) or 0)
            spot_passed = bool(sc.get("passed", True))
            bounds_v = len(bo.get("bounds_violations") or []) if isinstance(bo.get("bounds_violations"), list) else int(bo.get("bounds_violations", 0) or 0)
            peer_o = len(bo.get("peer_outliers") or []) if isinstance(bo.get("peer_outliers"), list) else int(bo.get("peer_outliers", 0) or 0)

            batches.append({
                "reportId": report_id,
                "batchId": bid,
                "specId": data.get("spec_id") or ("hpd-chemistry" if "hpd" in bid else ""),
                "targetDesign": data.get("target_design") or ("materials-chemistry" if "hpd" in bid else ""),
                "registry": dc.get("registry") or ("HPD Collaborative" if "hpd" in bid else "Unknown"),
                "isPromo": is_promo,
                "passed": passed,
                "generatedAt": data.get("generated_at") or "",
                "bronzeRows": bronze_rows,
                "silverRows": silver_rows,
                "goldMapped": gold_mapped,
                "quarantined": quarantined,
                "deduplicated": dedup,
                "columnCoveragePct": float(ca.get("coverage_pct", 100.0) or 100.0),
                "mappedCols": len(ca.get("mapped") or []) if isinstance(ca.get("mapped"), list) else int(ca.get("mapped", 0) or 0),
                "residualCols": len(ca.get("unmapped_residual") or []) if isinstance(ca.get("unmapped_residual"), list) else int(ca.get("unmapped_residual", 0) or 0),
                "ignoredCols": len(ca.get("ignored") or []) if isinstance(ca.get("ignored"), list) else int(ca.get("ignored", 0) or 0),
                "boundsViolations": bounds_v,
                "peerOutliers": peer_o,
                "spotSampled": spot_sampled,
                "spotPassed": spot_passed,
                "denominator": dc,
            })

    # Quarantine breakdown (separating primary batches vs promo re-maps)
    q_by_reason: dict[str, int] = defaultdict(int)
    q_primary_batches: list[dict] = []
    if quarantine_dir.is_dir():
        for qsum in sorted(quarantine_dir.glob("*/summary.json")):
            bid = qsum.parent.name
            if bid.startswith("promo-"):
                continue
            try:
                qd = json.loads(qsum.read_text(encoding="utf-8"))
            except Exception:
                continue
            cnt = int(qd.get("quarantined_count", 0) or 0)
            by_r = qd.get("by_reason") or {}
            for rk, rv in by_r.items():
                q_by_reason[rk] += int(rv or 0)
            if cnt > 0:
                q_primary_batches.append({
                    "batchId": bid,
                    "quarantinedCount": cnt,
                    "byReason": by_r,
                })

    coverage_data: dict = {}
    if coverage_path.is_file():
        try:
            coverage_data = yaml.safe_load(coverage_path.read_text(encoding="utf-8")) or {}
        except Exception:
            coverage_data = {}

    primary_batches = [b for b in batches if not b["isPromo"]]
    promo_batches = [b for b in batches if b["isPromo"]]

    return {
        "summary": {
            "totalBatches": len(batches),
            "primaryBatches": len(primary_batches),
            "promoBatches": len(promo_batches),
            "passedBatches": sum(1 for b in batches if b["passed"]),
            "primaryBronzeRows": sum(b["bronzeRows"] for b in primary_batches),
            "primarySilverRows": sum(b["silverRows"] for b in primary_batches),
            "primaryGoldMapped": sum(b["goldMapped"] for b in primary_batches),
            "promoGoldMapped": sum(b["goldMapped"] for b in promo_batches),
            "totalGoldMapped": sum(b["goldMapped"] for b in batches),
            "primaryQuarantined": sum(b["quarantined"] for b in primary_batches),
            "totalBoundsViolations": sum(b["boundsViolations"] for b in batches),
            "totalPeerOutliers": sum(b["peerOutliers"] for b in batches),
            "totalSpotSampled": sum(b["spotSampled"] for b in batches),
            "spotPassedBatches": sum(1 for b in batches if b["spotPassed"]),
        },
        "quarantineByReason": dict(sorted(q_by_reason.items(), key=lambda kv: -kv[1])),
        "quarantineBatches": q_primary_batches,
        "coverageRegistries": coverage_data.get("registries") or {},
        "batches": batches,
    }
