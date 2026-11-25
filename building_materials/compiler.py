"""Entity-centric YAML + CSV SKU matrix compiler lowering data/ into canonical IR."""

import copy
import hashlib
import json
from pathlib import Path
import re

import yaml

from .model import CompiledBundle, CompileError, Provenance, to_si_quantity
from .tables import apply_model_inheritance, expand_variants_table


class SafeStringLoader(yaml.SafeLoader):
    """YAML SafeLoader that keeps ISO dates/timestamps as plain strings."""


# Strip implicit timestamp resolvers so YYYY-MM-DD stays str for JSON Schema `format: date`.
for _ch, _resolvers in list(SafeStringLoader.yaml_implicit_resolvers.items()):
    SafeStringLoader.yaml_implicit_resolvers[_ch] = [
        (tag, regexp) for tag, regexp in _resolvers if tag != "tag:yaml.org,2002:timestamp"
    ]


NODE_FIELDS = {
    "id",
    "kind",
    "label",
    "description",
    "revision",
    "scale",
    "stage",
    "identifiers",
    "source",
    "parameters",
    "expectedProfile",
}
ENTITY_CONTAINER_FIELDS = NODE_FIELDS | {
    "defaults",
    "links",
    "properties",
    "guide",
    "variantDefaults",
    "variantsTable",
}
DEFAULTABLE_FIELDS = (
    "basis",
    "scope",
    "method",
    "conditions",
    "geography",
    "pcr",
    "validUntil",
    "plantActor",
    "qualifiers",
    "evidence",
)
STATEMENT_OPTIONAL_FIELDS = (
    "scope",
    "method",
    "conditions",
    "geography",
    "pcr",
    "validUntil",
    "plantActor",
    "derivedFrom",
)
SLUG_SANITIZE_RE = re.compile(r"[^a-z0-9._-]+")
PLACEHOLDER_RE = re.compile(r"\{([A-Za-z0-9_.-]+)\}")


def load_yaml(path: Path):
    """Parse a YAML file with date-safe string preservation."""
    try:
        return yaml.load(path.read_text(encoding="utf-8"), Loader=SafeStringLoader)
    except yaml.YAMLError as exc:
        raise CompileError(f"YAML parse error: {exc}", Provenance(str(path))) from exc


def compute_data_fingerprint(data_dir: Path) -> str:
    """Compute a deterministic SHA-256 fingerprint across all YAML and CSV files under data/."""
    hasher = hashlib.sha256()
    if not data_dir.is_dir():
        return hasher.hexdigest()
    files = sorted(
        p for p in data_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in {".yaml", ".yml", ".csv"}
    )
    for path in files:
        rel = path.relative_to(data_dir).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def _merge_defaults(parent: dict, child: dict | None) -> dict:
    """Deep-merge file/entity defaults without mutating inputs."""
    merged = copy.deepcopy(parent)
    if not child:
        return merged
    for key in DEFAULTABLE_FIELDS:
        if key not in child:
            continue
        if key == "qualifiers" and isinstance(merged.get("qualifiers"), dict) and isinstance(child[key], dict):
            q = copy.deepcopy(merged["qualifiers"])
            q.update(copy.deepcopy(child[key]))
            merged["qualifiers"] = q
        else:
            merged[key] = copy.deepcopy(child[key])
    return merged


def _resolve_evidence(item: dict, defaults: dict, prov: Provenance) -> list[dict]:
    """Resolve item evidence, supporting shorthand `locator:` overlay on single default source."""
    default_ev = defaults.get("evidence")
    raw_ev = item.get("evidence")
    shorthand_locator = item.get("locator")

    if raw_ev is not None and shorthand_locator is not None:
        raise CompileError("Specify either 'evidence' or shorthand 'locator', not both", prov)

    if shorthand_locator is not None:
        if not isinstance(shorthand_locator, dict):
            raise CompileError("Shorthand 'locator' must be a mapping", prov)
        if not default_ev or not isinstance(default_ev, list) or len(default_ev) != 1:
            raise CompileError(
                "Shorthand 'locator' requires a single default evidence entry in file or entity defaults",
                prov,
            )
        base = copy.deepcopy(default_ev[0])
        loc = copy.deepcopy(base.get("locator") or {})
        loc.update(copy.deepcopy(shorthand_locator))
        base["locator"] = loc
        return [base]

    if raw_ev is None:
        if default_ev is None:
            raise CompileError("Statement is missing 'evidence' (and no default evidence is set)", prov)
        return copy.deepcopy(default_ev)

    if not isinstance(raw_ev, list) or not raw_ev:
        raise CompileError("'evidence' must be a non-empty list", prov)

    resolved = []
    for entry in raw_ev:
        if not isinstance(entry, dict):
            raise CompileError("Each evidence entry must be a mapping", prov)
        out = copy.deepcopy(entry)
        if "source" not in out:
            if default_ev and len(default_ev) == 1 and "source" in default_ev[0]:
                out["source"] = default_ev[0]["source"]
                base_loc = copy.deepcopy(default_ev[0].get("locator") or {})
                base_loc.update(out.get("locator") or {})
                out["locator"] = base_loc
            else:
                raise CompileError("Evidence entry missing 'source'", prov)
        resolved.append(out)
    return resolved


def _sanitize_slug(text: str) -> str:
    cleaned = SLUG_SANITIZE_RE.sub("-", text.lower()).strip(".-")
    return cleaned or "stmt"


def _synthesize_statement_id(
    stmt: dict,
    *,
    seen_ids: set[str],
    explicit_ids: set[str],
    prov: Provenance,
) -> str:
    """Use explicit ID if given; otherwise synthesize a readable deterministic ID."""
    if "id" in stmt and stmt["id"] is not None:
        sid = str(stmt["id"])
        if sid in seen_ids:
            raise CompileError(f"Duplicate explicit statement ID '{sid}'", prov)
        explicit_ids.add(sid)
        seen_ids.add(sid)
        return sid

    subject = stmt["subject"]
    parts = [subject]
    if "predicate" in stmt:
        parts.extend([stmt["predicate"], stmt["target"]])
        qual = stmt.get("qualifiers") or {}
        if qual.get("role"):
            parts.append(str(qual["role"]))
        elif qual.get("position"):
            parts.append(str(qual["position"]))
    else:
        parts.append(stmt["property"])
        if stmt.get("scope"):
            parts.append(str(stmt["scope"]))

    base = _sanitize_slug(".".join(parts))
    if base not in seen_ids:
        seen_ids.add(base)
        return base

    canonical_key = {
        "subject": stmt["subject"],
        "predicate": stmt.get("predicate"),
        "target": stmt.get("target"),
        "property": stmt.get("property"),
        "scope": stmt.get("scope"),
        "qualifiers": stmt.get("qualifiers"),
        "value": stmt.get("value"),
        "quantity": stmt.get("quantity"),
        "state": stmt.get("state"),
        "conditions": stmt.get("conditions"),
        "geography": stmt.get("geography"),
        "validUntil": stmt.get("validUntil"),
    }
    digest = hashlib.sha256(
        json.dumps(canonical_key, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:6]
    candidate = f"{base}.{digest}"
    counter = 2
    while candidate in seen_ids:
        candidate = f"{base}.{digest}.{counter}"
        counter += 1
    seen_ids.add(candidate)
    return candidate


def _lower_statement(
    subject_id: str,
    item: dict,
    defaults: dict,
    *,
    is_link: bool,
    seen_ids: set[str],
    explicit_ids: set[str],
    prov: Provenance,
) -> dict:
    if not isinstance(item, dict):
        raise CompileError("Link/property item must be a mapping", prov)

    stmt: dict = {"subject": subject_id}
    if "id" in item:
        stmt["id"] = item["id"]

    if is_link:
        if "predicate" not in item or "target" not in item:
            raise CompileError("Link item requires 'predicate' and 'target'", prov)
        stmt["predicate"] = item["predicate"]
        stmt["target"] = item["target"]
    else:
        if "property" not in item:
            raise CompileError("Property item requires 'property'", prov)
        stmt["property"] = item["property"]
        for val_key in ("value", "quantity", "state"):
            if val_key in item:
                stmt[val_key] = copy.deepcopy(item[val_key])
        if "quantity" in stmt:
            si = to_si_quantity(stmt["quantity"])
            if si is not None:
                stmt["siQuantity"] = si

    basis = item.get("basis", defaults.get("basis"))
    if not basis:
        raise CompileError("Statement is missing 'basis' (and no default basis is set)", prov)
    stmt["basis"] = basis

    for opt_key in STATEMENT_OPTIONAL_FIELDS:
        if opt_key in item:
            stmt[opt_key] = copy.deepcopy(item[opt_key])
        elif opt_key in defaults and opt_key != "derivedFrom":
            stmt[opt_key] = copy.deepcopy(defaults[opt_key])

    qual = copy.deepcopy(defaults.get("qualifiers") or {})
    if isinstance(item.get("qualifiers"), dict):
        qual.update(copy.deepcopy(item["qualifiers"]))
    if qual:
        stmt["qualifiers"] = qual

    stmt["evidence"] = _resolve_evidence(item, defaults, prov)
    stmt["id"] = _synthesize_statement_id(
        stmt, seen_ids=seen_ids, explicit_ids=explicit_ids, prov=prov
    )
    return stmt


def _lower_parameters(raw_params: dict, defaults: dict, prov: Provenance) -> dict:
    """Normalize node.parameters entries and require resolved evidence on every parameter."""
    if not isinstance(raw_params, dict) or not raw_params:
        raise CompileError("'parameters' must be a non-empty mapping", prov)
    lowered: dict = {}
    for key, val in raw_params.items():
        if isinstance(val, list):
            item: dict = {"values": copy.deepcopy(val)}
            ev = _resolve_evidence({}, defaults, prov)
            item["evidence"] = ev
            lowered[key] = item
        elif isinstance(val, dict):
            item = {k: copy.deepcopy(v) for k, v in val.items() if k not in {"evidence", "locator"}}
            item["evidence"] = _resolve_evidence(val, defaults, prov)
            lowered[key] = item
        else:
            raise CompileError(f"Parameter '{key}' must be a list or mapping", prov)
    return lowered


def compile_dir(data_dir: Path) -> CompiledBundle:
    """Recursively load and lower all YAML + CSV files under data_dir into a CompiledBundle."""
    if not data_dir.is_dir():
        raise CompileError(f"Data directory not found: {data_dir}")

    yaml_files = sorted(
        p for p in data_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in {".yaml", ".yml"}
    )
    if not yaml_files:
        raise CompileError(f"No YAML files found under {data_dir}")

    nodes: list[dict] = []
    statements: list[dict] = []
    guide_nodes: dict[str, dict] = {}
    guide_props: dict[str, dict] = {}
    guide_params: dict[str, dict] = {}
    guide_ifaces: dict[str, dict] = {}
    provenance: dict[str, Provenance] = {}
    model_variant_defaults: dict[str, dict] = {}
    seen_node_ids: set[str] = set()
    seen_stmt_ids: set[str] = set()
    explicit_stmt_ids: set[str] = set()

    for path in yaml_files:
        rel = path.relative_to(data_dir).as_posix()
        file_prov = Provenance(rel)
        doc = load_yaml(path)
        if doc is None:
            continue
        if not isinstance(doc, dict):
            raise CompileError("Top-level YAML document must be a mapping", file_prov)

        has_guide_block = False
        for block_key, dest, prov_prefix in (
            ("propertyGuides", guide_props, "propertyGuide"),
            ("parameterGuides", guide_params, "parameterGuide"),
            ("interfaceGuides", guide_ifaces, "interfaceGuide"),
        ):
            if block_key in doc:
                has_guide_block = True
                block = doc[block_key]
                if not isinstance(block, dict):
                    raise CompileError(f"'{block_key}' must be a mapping", file_prov)
                for g_key, g_val in block.items():
                    if g_key in dest:
                        raise CompileError(f"Duplicate {prov_prefix} '{g_key}'", file_prov)
                    dest[g_key] = copy.deepcopy(g_val)
                    provenance[f"{prov_prefix}:{g_key}"] = file_prov

        file_defaults = _merge_defaults({}, doc.get("defaults"))

        if "entities" in doc:
            raw_entities = doc["entities"]
            if not isinstance(raw_entities, list):
                raise CompileError("'entities' must be a list", file_prov)
        elif "id" in doc:
            raw_entities = [doc]
        elif has_guide_block:
            raw_entities = []
        else:
            raise CompileError(
                "YAML file must contain 'entities', a single entity with 'id', or guide registries",
                file_prov,
            )

        for entity in raw_entities:
            if not isinstance(entity, dict):
                raise CompileError("Each entity must be a mapping", file_prov)
            unknown_keys = set(entity.keys()) - ENTITY_CONTAINER_FIELDS
            if unknown_keys:
                raise CompileError(
                    f"Unknown entity fields: {', '.join(sorted(unknown_keys))}", file_prov
                )
            node_id = entity.get("id")
            if not isinstance(node_id, str) or not node_id:
                raise CompileError("Entity is missing string 'id'", file_prov)
            if node_id in seen_node_ids:
                raise CompileError(f"Duplicate node ID '{node_id}'", file_prov)
            seen_node_ids.add(node_id)

            node = {k: copy.deepcopy(entity[k]) for k in NODE_FIELDS if k in entity and k != "parameters"}
            entity_defaults = _merge_defaults(file_defaults, entity.get("defaults"))
            if "parameters" in entity:
                node["parameters"] = _lower_parameters(entity["parameters"], entity_defaults, file_prov)
            nodes.append(node)
            provenance[node_id] = file_prov

            for link in entity.get("links") or ():
                stmt = _lower_statement(
                    node_id,
                    link,
                    entity_defaults,
                    is_link=True,
                    seen_ids=seen_stmt_ids,
                    explicit_ids=explicit_stmt_ids,
                    prov=file_prov,
                )
                statements.append(stmt)
                provenance[stmt["id"]] = file_prov

            for prop in entity.get("properties") or ():
                stmt = _lower_statement(
                    node_id,
                    prop,
                    entity_defaults,
                    is_link=False,
                    seen_ids=seen_stmt_ids,
                    explicit_ids=explicit_stmt_ids,
                    prov=file_prov,
                )
                statements.append(stmt)
                provenance[stmt["id"]] = file_prov

            if "guide" in entity:
                if node_id in guide_nodes:
                    raise CompileError(f"Duplicate guide entry for node '{node_id}'", file_prov)
                guide_nodes[node_id] = copy.deepcopy(entity["guide"])

            if "variantDefaults" in entity:
                if node.get("kind") != "productModel":
                    raise CompileError("'variantDefaults' is only allowed on productModel entities", file_prov)
                vd = entity["variantDefaults"]
                if not isinstance(vd, dict):
                    raise CompileError("'variantDefaults' must be a mapping", file_prov)
                model_variant_defaults[node_id] = {
                    "defaults": _merge_defaults(entity_defaults, vd.get("defaults")),
                    "links": copy.deepcopy(vd.get("links") or []),
                    "properties": copy.deepcopy(vd.get("properties") or []),
                }

            if "variantsTable" in entity:
                if node.get("kind") != "productModel":
                    raise CompileError("'variantsTable' is only allowed on productModel entities", file_prov)
                expand_variants_table(
                    node_id,
                    entity["variantsTable"],
                    yaml_path=path,
                    data_dir=data_dir,
                    entity_defaults=entity_defaults,
                    merge_defaults=_merge_defaults,
                    lower_statement=_lower_statement,
                    seen_node_ids=seen_node_ids,
                    seen_stmt_ids=seen_stmt_ids,
                    explicit_stmt_ids=explicit_stmt_ids,
                    nodes=nodes,
                    statements=statements,
                    provenance=provenance,
                )

    apply_model_inheritance(
        nodes,
        statements,
        model_variant_defaults,
        synthesize_statement_id=_synthesize_statement_id,
        lower_statement=_lower_statement,
        seen_stmt_ids=seen_stmt_ids,
        explicit_stmt_ids=explicit_stmt_ids,
        provenance=provenance,
    )

    return CompiledBundle(
        nodes=nodes,
        statements=statements,
        guide={
            "schemaVersion": 1,
            "properties": guide_props,
            "nodes": guide_nodes,
            "parameters": guide_params,
            "interfaces": guide_ifaces,
        },
        provenance=provenance,
        fingerprint=compute_data_fingerprint(data_dir),
    )
