"""Completeness gap analysis across catalog, assembly, and atomic tiers."""

from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path
import re
from typing import TYPE_CHECKING

from .model import GAP_TIERS, UNIVERSAL_PROFILE_PROPERTIES
from .sources import asset_path

if TYPE_CHECKING:
    from .store import MaterialStore


def find_gaps(
    store: MaterialStore,
    assets: Path,
    node_id: str | None = None,
    *,
    tier: str = "assembly",
    category: str | None = None,
) -> dict:
    if tier not in GAP_TIERS:
        raise ValueError(f"Invalid tier '{tier}': expected one of {', '.join(GAP_TIERS)}")

    if node_id is not None:
        store.get_node(node_id, include_guide=False)
        p_nodes = {n["id"] for n in store.walk(node_id, trace=False)["nodes"]}
        t_nodes = {n["id"] for n in store.walk(node_id, trace=True)["nodes"]}
        scope_ids = p_nodes | t_nodes
    else:
        scope_ids = {r["id"] for r in store.conn.execute("SELECT id FROM nodes")}

    all_nodes = {n["id"]: n for n in store._all_nodes_by_id(scope_ids)}
    out_by: dict[str, list[dict]] = defaultdict(list)
    inc_by: dict[str, list[dict]] = defaultdict(list)
    all_stmt_rows = store.conn.execute("SELECT * FROM statements").fetchall()
    for stmt in store._hydrate_statements(all_stmt_rows):
        out_by[stmt["subject"]].append(stmt)
        if "target" in stmt:
            inc_by[stmt["target"]].append(stmt)

    items: list[dict] = []

    def add(cat: str, code: str, message: str, *, node: dict | None = None, statement: dict | None = None):
        if category and cat != category:
            return
        entry: dict = {"category": cat, "code": code, "message": message}
        if node:
            entry["nodeId"] = node["id"]
            entry["label"] = node["label"]
            entry["kind"] = node["kind"]
        if statement:
            entry["statementId"] = statement["id"]
        items.append(entry)

    stages_present: set[str] = set()
    for nid in sorted(scope_ids):
        node = all_nodes[nid]
        kind = node["kind"]
        out = out_by[nid]
        inc = inc_by[nid]

        # Tier 1: catalog checks (always run)
        if kind == "productModel":
            if not any(r.get("predicate") == "manufacturedBy" for r in out):
                add("valueChain", "model-missing-manufacturer", "productModel has no manufacturedBy actor", node=node)
            for rd_link in out:
                if rd_link.get("predicate") != "realizesDesign":
                    continue
                rd = all_nodes.get(rd_link["target"])
                ep = (rd or {}).get("expectedProfile") or {}
                model_params = node.get("parameters") or {}
                for expected_param in ep.get("parameters") or ():
                    if expected_param not in model_params:
                        add(
                            "properties",
                            "profile-missing-parameter",
                            f"productModel is missing expected parameter '{expected_param}' for {rd['id']}",
                            node=node,
                        )
                if ep.get("properties") or ep.get("materialRoles"):
                    child_variants = [
                        r["subject"] for r in inc if r.get("predicate") == "isVariantOf"
                    ]
                    if ep.get("properties"):
                        present_props = {r["property"] for r in out if "property" in r}
                        for cv_id in child_variants:
                            present_props.update(r["property"] for r in out_by[cv_id] if "property" in r)
                        for expected_prop in ep["properties"]:
                            if expected_prop not in present_props:
                                add(
                                    "properties",
                                    "profile-missing-property",
                                    f"productModel is missing expected property '{expected_prop}' for {rd['id']}",
                                    node=node,
                                )
                    if ep.get("materialRoles"):
                        made_of_roles = [
                            ((r.get("qualifiers") or {}).get("role") or "")
                            for r in out
                            if r.get("predicate") == "madeOf"
                        ]
                        for cv_id in child_variants:
                            made_of_roles.extend(
                                ((r.get("qualifiers") or {}).get("role") or "")
                                for r in out_by[cv_id]
                                if r.get("predicate") == "madeOf"
                            )
                        for expected_role in ep["materialRoles"]:
                            pat = re.compile(rf"\b{re.escape(expected_role)}\b", re.I)
                            if not any(pat.search(role_text) for role_text in made_of_roles):
                                add(
                                    "composition",
                                    "profile-missing-material-role",
                                    f"productModel is missing madeOf material for '{expected_role}' role of {rd['id']}",
                                    node=node,
                                )
                if ep.get("interfaces"):
                    present_ifaces = {
                        (r.get("qualifiers") or {}).get("interface")
                        for r in out
                        if r.get("predicate") == "compatibleWith"
                    }
                    for expected_iface in ep["interfaces"]:
                        if expected_iface not in present_ifaces:
                            add(
                                "composition",
                                "profile-missing-interface",
                                f"productModel is missing expected interface '{expected_iface}' for {rd['id']}",
                                node=node,
                            )
        elif kind == "referenceDesign":
            if any(r.get("predicate") == "realizesDesign" for r in inc):
                ep_props = set(((node.get("expectedProfile") or {}).get("properties")) or ())
                for uprop in UNIVERSAL_PROFILE_PROPERTIES:
                    if uprop not in ep_props:
                        add(
                            "properties",
                            "profile-missing-universal-property",
                            f"Realized referenceDesign expectedProfile is missing universal property '{uprop}'",
                            node=node,
                        )
        elif kind == "productVariant":
            if not any(r.get("predicate") == "isVariantOf" for r in out):
                add("composition", "variant-missing-model", "productVariant has no isVariantOf productModel", node=node)
            if not any(r.get("predicate") == "realizesDesign" for r in out):
                add("composition", "variant-missing-design", "productVariant has no realizesDesign link", node=node)
        elif kind == "source":
            meta = node["source"]
            digest = meta.get("sha256")
            snapshot = asset_path(assets, digest, meta["mediaType"]) if digest else None
            if not (snapshot and snapshot.is_file()):
                add("evidence", "source-not-archived", "Source is link-only (no verified local archive)", node=node)

        for row in out:
            if "property" in row and row.get("state") in {"unknown", "withheld"} and not row.get("inheritedFrom"):
                scope_str = f" ({row['scope']})" if row.get("scope") else ""
                add(
                    "properties",
                    f"property-{row['state']}",
                    f"{row['property']}{scope_str} is {row['state']}",
                    node=node,
                    statement=row,
                )

        if kind == "process":
            stages_present.add(node["stage"])

        if tier == "catalog":
            continue

        # Tier 2: assembly checks
        if kind == "referenceDesign":
            is_taxonomy_stub = any(
                r.get("predicate") == "hasPart"
                and (r.get("qualifiers") or {}).get("role") == "taxonomy-division"
                for r in inc
            )
            has_parts = any(r.get("predicate") == "hasPart" for r in out)
            realized = any(r.get("predicate") == "realizesDesign" for r in inc)
            if not realized:
                anc_q = deque(r["subject"] for r in inc if r.get("predicate") == "hasPart")
                anc_seen: set[str] = set()
                while anc_q and not realized:
                    aid = anc_q.popleft()
                    if aid in anc_seen:
                        continue
                    anc_seen.add(aid)
                    if any(r.get("predicate") == "realizesDesign" for r in inc_by[aid]):
                        realized = True
                        break
                    for pr in inc_by[aid]:
                        if pr.get("predicate") == "hasPart":
                            anc_q.append(pr["subject"])
            has_mat = any(r.get("predicate") == "madeOf" for r in out)
            if not is_taxonomy_stub and not has_parts and not realized and not has_mat:
                add("composition", "part-missing-material", "Leaf part has no madeOf material", node=node)
            if not is_taxonomy_stub and not has_parts and not realized and not any(r.get("predicate") == "produces" for r in inc):
                add("valueChain", "part-missing-process", "Leaf part has no upstream producing process", node=node)
        elif kind == "productModel":
            if not any(r.get("predicate") == "produces" for r in inc):
                add("valueChain", "product-missing-process", "productModel has no upstream producing process", node=node)
        elif kind == "productVariant":
            parent_models = [r["target"] for r in out if r.get("predicate") == "isVariantOf"]
            parent_produced = any(
                any(pr.get("predicate") == "produces" for pr in inc_by[mid])
                for mid in parent_models
            )
            if not any(r.get("predicate") == "produces" for r in inc) and not parent_produced:
                add("valueChain", "product-missing-process", "productVariant has no upstream producing process", node=node)
        elif kind == "process":
            if not any(r.get("predicate") == "performedBy" for r in out):
                add("valueChain", "process-missing-actor", "Process has no performedBy actor", node=node)

        if tier == "assembly":
            continue

        # Tier 3: atomic checks
        if kind == "material":
            if not any(r.get("predicate") in {"hasComposition", "hasStructure"} for r in out):
                add("composition", "material-missing-chemistry", "Material has no composition or structure model", node=node)
            if not any(r.get("predicate") == "produces" for r in inc):
                add("valueChain", "material-missing-process", "Material has no upstream producing or extraction process", node=node)
        elif kind == "structureModel":
            if not any(r.get("predicate") == "includesChemical" for r in out):
                add("composition", "structure-missing-chemical", "structureModel has no includesChemical links", node=node)
        elif kind == "chemicalEntity":
            if not any(i.get("namespace") == "cas" for i in (node.get("identifiers") or ())):
                add("composition", "chemical-missing-cas", "chemicalEntity has no CAS Registry Number identifier", node=node)

    if tier == "assembly":
        for stage in ("fabrication", "installation"):
            if stage not in stages_present:
                add("valueChain", "missing-stage", f"No '{stage}' stage processes represented")
    elif tier == "atomic":
        for stage in ("extraction", "fabrication", "distribution", "installation"):
            if stage not in stages_present:
                add("valueChain", "missing-stage", f"No '{stage}' stage processes represented")

    counts: dict[str, int] = defaultdict(int)
    for item in items:
        counts[item["category"]] += 1
    return {
        "scope": node_id or "graph",
        "tier": tier,
        "summary": {
            "total": len(items),
            "composition": counts["composition"],
            "valueChain": counts["valueChain"],
            "properties": counts["properties"],
            "evidence": counts["evidence"],
        },
        "gaps": items,
    }
