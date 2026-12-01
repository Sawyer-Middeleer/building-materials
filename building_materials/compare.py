"""Side-by-side node comparison, band classification, catalog stats, and profile checks."""

from __future__ import annotations

import json
import statistics
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .store import MaterialStore


def classify_band(store: MaterialStore, property_name: str, si_value: float | None) -> dict | None:
    if si_value is None:
        return None
    row = store.conn.execute(
        "SELECT bands_json FROM property_guides WHERE property = ?", (property_name,)
    ).fetchone()
    if row is None or row["bands_json"] is None:
        return None
    for band in json.loads(row["bands_json"]):
        low = band.get("min")
        high = band.get("max")
        if (low is None or si_value >= low) and (high is None or si_value < high):
            return {"label": band["label"], "meaning": band["meaning"]}
    return None


def catalog_stats(
    store: MaterialStore,
    design_id: str,
    property_name: str,
    scope: str | None = None,
) -> dict | None:
    clauses = [
        "n.kind = 'productVariant'",
        "rd.predicate = 'realizesDesign'",
        "rd.target_id = ?",
        "s.property = ?",
        "s.si_value IS NOT NULL",
    ]
    params: list = [design_id, property_name]
    if scope is not None:
        clauses.append("s.scope = ?")
        params.append(scope)
    else:
        clauses.append("s.scope IS NULL")
    where_sql = " AND ".join(clauses)
    rows = store.conn.execute(
        f"""SELECT s.subject_id, s.si_value, s.si_unit
            FROM statements s
            JOIN nodes n ON n.id = s.subject_id
            JOIN statements rd ON rd.subject_id = n.id
            WHERE {where_sql}
            ORDER BY s.subject_id, s.id""",
        params,
    ).fetchall()
    by_variant: dict[str, tuple[float, str]] = {}
    for r in rows:
        by_variant.setdefault(r["subject_id"], (float(r["si_value"]), r["si_unit"]))
    if len(by_variant) < 2:
        return None
    units = {u for _, u in by_variant.values()}
    if len(units) != 1:
        return None
    vals = sorted(v for v, _ in by_variant.values())
    unit = next(iter(units))
    return {
        "count": len(vals),
        "unit": unit,
        "min": round(min(vals), 6),
        "median": round(float(statistics.median(vals)), 6),
        "max": round(max(vals), 6),
    }


def _parent_model_id(store: MaterialStore, node_id: str) -> str | None:
    row = store.conn.execute(
        "SELECT target_id FROM statements WHERE subject_id = ? AND predicate = 'isVariantOf' LIMIT 1",
        (node_id,),
    ).fetchone()
    return row["target_id"] if row else None


def _collect_compatibility(store: MaterialStore, node_id: str, parts_walk: dict) -> dict:
    model_id = _parent_model_id(store, node_id)
    compat_subjects = list(dict.fromkeys([node_id] + ([model_id] if model_id else [])))
    compat_by_id: dict[str, object] = {}
    for start in range(0, len(compat_subjects), 500):
        chunk = compat_subjects[start : start + 500]
        ph = ",".join("?" * len(chunk))
        for row in store.conn.execute(
            f"SELECT * FROM statements WHERE subject_id IN ({ph}) AND predicate = 'compatibleWith' ORDER BY id",
            chunk,
        ):
            compat_by_id[row["id"]] = row
    compat_rows = [compat_by_id[k] for k in sorted(compat_by_id)]

    mat_ids = [n["id"] for n in parts_walk["nodes"] if n["kind"] == "material"]
    incompat_ids = list(dict.fromkeys([*compat_subjects, *mat_ids]))
    incompat_by_id: dict[str, object] = {}
    for start in range(0, len(incompat_ids), 250):
        chunk = incompat_ids[start : start + 250]
        ph2 = ",".join("?" * len(chunk))
        for row in store.conn.execute(
            f"""SELECT * FROM statements
                WHERE predicate = 'incompatibleWith'
                  AND (subject_id IN ({ph2}) OR target_id IN ({ph2}))
                ORDER BY id""",
            [*chunk, *chunk],
        ):
            incompat_by_id[row["id"]] = row
    incompat_rows = [incompat_by_id[k] for k in sorted(incompat_by_id)]
    return {
        "compatibleWith": store._hydrate_statements(compat_rows),
        "incompatibleWith": store._hydrate_statements(incompat_rows),
    }


def _property_prefers_higher(store: MaterialStore, prop: str) -> bool:
    row = store.conn.execute(
        "SELECT better_direction FROM property_guides WHERE property = ?", (prop,)
    ).fetchone()
    if row is None or not row["better_direction"]:
        return False
    return row["better_direction"].strip().lower().startswith("higher")


def _evaluate_profile(store: MaterialStore, profile_id: str, lfacts: dict, rfacts: dict) -> dict:
    profile_node = store.get_node(profile_id, include_guide=True)
    if profile_node["kind"] != "requirement":
        raise ValueError(f"Profile '{profile_id}' must be a requirement node (got {profile_node['kind']})")
    req_stmts = store.facts(profile_id)["statements"]

    def check_side(side_facts: dict) -> list[dict]:
        results = []
        for req in req_stmts:
            prop = req["property"]
            scope = req.get("scope") or ""
            limit_si_obj = req.get("siQuantity") or {}
            limit_si = limit_si_obj.get("value")
            actual_stmt = side_facts.get((prop, scope))
            actual_si = (actual_stmt.get("siQuantity") or {}).get("value") if actual_stmt else None
            if actual_si is None:
                status = "unknown"
            elif "min" in limit_si_obj and "max" in limit_si_obj:
                status = "pass" if limit_si_obj["min"] <= actual_si <= limit_si_obj["max"] else "fail"
            elif limit_si is None:
                status = "unknown"
            elif _property_prefers_higher(store, prop):
                status = "pass" if actual_si >= limit_si else "fail"
            else:
                status = "pass" if actual_si <= limit_si else "fail"
            results.append({
                "property": prop,
                "scope": scope or None,
                "status": status,
                "limit": req.get("quantity"),
                "limitSi": req.get("siQuantity"),
                "actual": actual_stmt.get("quantity") if actual_stmt else None,
                "actualSi": actual_stmt.get("siQuantity") if actual_stmt else None,
            })
        return results

    return {
        "profile": profile_node,
        "left": check_side(lfacts),
        "right": check_side(rfacts),
    }


def compare_nodes(
    store: MaterialStore,
    left_id: str,
    right_id: str,
    *,
    profile_id: str | None = None,
) -> dict:
    left = store.get_node(left_id, include_guide=False)
    right = store.get_node(right_id, include_guide=False)
    left_parts = store.walk(left_id, trace=False)
    right_parts = store.walk(right_id, trace=False)
    left_trace = store.walk(left_id, trace=True)
    right_trace = store.walk(right_id, trace=True)

    def diff_nodes(lwalk: dict, rwalk: dict, kind: str) -> dict:
        lmap = {n["id"]: n for n in lwalk["nodes"] if n["kind"] == kind}
        rmap = {n["id"]: n for n in rwalk["nodes"] if n["kind"] == kind}
        return {
            "shared": [lmap[nid] for nid in lmap if nid in rmap],
            "onlyLeft": [lmap[nid] for nid in lmap if nid not in rmap],
            "onlyRight": [rmap[nid] for nid in rmap if nid not in lmap],
        }

    def realizes_ids(root_id: str) -> list[str]:
        return [
            r["target_id"]
            for r in store.conn.execute(
                "SELECT target_id FROM statements WHERE subject_id = ? AND predicate = 'realizesDesign'",
                (root_id,),
            )
        ]

    l_designs = realizes_ids(left_id)
    r_designs = realizes_ids(right_id)
    shared_design = next((d for d in l_designs if d in r_designs), None)

    def collect_facts(root_id: str, designs: list[str]) -> dict[tuple[str, str], dict]:
        by_key: dict[tuple[str, str], dict] = {}
        for sid in [root_id, *designs]:
            for stmt in store.facts(sid)["statements"]:
                key = (stmt["property"], stmt.get("scope") or "")
                by_key.setdefault(key, stmt)
        return by_key

    lfacts = collect_facts(left_id, l_designs)
    rfacts = collect_facts(right_id, r_designs)
    keys = list(dict.fromkeys([*lfacts.keys(), *rfacts.keys()]))
    facts = []
    for prop, scope in keys:
        lf = lfacts.get((prop, scope))
        rf = rfacts.get((prop, scope))
        l_si = (lf.get("siQuantity") or {}).get("value") if lf else None
        r_si = (rf.get("siQuantity") or {}).get("value") if rf else None
        entry: dict = {
            "property": prop,
            "scope": scope or None,
            "left": lf,
            "right": rf,
            "leftBand": classify_band(store, prop, l_si),
            "rightBand": classify_band(store, prop, r_si),
            "catalogStats": catalog_stats(store, shared_design, prop, scope or None) if shared_design else None,
        }
        facts.append(entry)

    part_ids_l = {s["target"] for s in left_parts["statements"] if s.get("predicate") == "hasPart"}
    part_ids_r = {s["target"] for s in right_parts["statements"] if s.get("predicate") == "hasPart"}
    all_part_nodes = {n["id"]: n for n in [*left_parts["nodes"], *right_parts["nodes"]]}
    parts_diff = {
        "shared": [all_part_nodes[nid] for nid in sorted(part_ids_l & part_ids_r)],
        "onlyLeft": [all_part_nodes[nid] for nid in sorted(part_ids_l - part_ids_r)],
        "onlyRight": [all_part_nodes[nid] for nid in sorted(part_ids_r - part_ids_l)],
    }

    def model_params(node: dict) -> dict | None:
        if "parameters" in node:
            return node["parameters"]
        mid = _parent_model_id(store, node["id"])
        if mid:
            return store.get_node(mid, include_guide=False).get("parameters")
        return None

    result: dict = {
        "left": left,
        "right": right,
        "facts": facts,
        "parameters": {
            "left": model_params(left),
            "right": model_params(right),
        },
        "compatibility": {
            "left": _collect_compatibility(store, left_id, left_parts),
            "right": _collect_compatibility(store, right_id, right_parts),
        },
        "materials": diff_nodes(left_parts, right_parts, "material"),
        "parts": parts_diff,
        "processes": diff_nodes(left_trace, right_trace, "process"),
    }
    if profile_id:
        result["profileCheck"] = _evaluate_profile(store, profile_id, lfacts, rfacts)
    return result
