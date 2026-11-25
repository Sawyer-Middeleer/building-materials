"""CSV variantsTable expansion and productModel -> productVariant inheritance."""

from collections.abc import Callable
import copy
import csv
from pathlib import Path
import re

from .model import CompileError, Provenance

PLACEHOLDER_RE = re.compile(r"\{([A-Za-z0-9_.-]+)\}")


def _interpolate_str(template: str, row: dict[str, str], prov: Provenance) -> str:
    def _replace(match: re.Match) -> str:
        col = match.group(1)
        if col not in row:
            raise CompileError(f"Unknown template column '{{{col}}}'", prov)
        return str(row[col]).strip()

    return PLACEHOLDER_RE.sub(_replace, template)


def _interpolate_obj(obj, row: dict[str, str], prov: Provenance):
    if isinstance(obj, str):
        return _interpolate_str(obj, row, prov)
    if isinstance(obj, list):
        return [_interpolate_obj(v, row, prov) for v in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            val = _interpolate_obj(v, row, prov)
            if k == "page" and isinstance(val, str):
                try:
                    val = int(val)
                except ValueError as exc:
                    raise CompileError(f"Locator page '{val}' must be an integer", prov) from exc
            out[k] = val
        return out
    return copy.deepcopy(obj)


def expand_variants_table(
    model_id: str,
    table_spec: dict,
    *,
    yaml_path: Path,
    data_dir: Path,
    entity_defaults: dict,
    merge_defaults: Callable[[dict, dict | None], dict],
    lower_statement: Callable,
    seen_node_ids: set[str],
    seen_stmt_ids: set[str],
    explicit_stmt_ids: set[str],
    nodes: list[dict],
    statements: list[dict],
    provenance: dict[str, Provenance],
) -> None:
    rel_yaml = yaml_path.relative_to(data_dir).as_posix()
    spec_prov = Provenance(rel_yaml)
    if not isinstance(table_spec, dict):
        raise CompileError("'variantsTable' must be a mapping", spec_prov)

    id_template = table_spec.get("idTemplate")
    label_template = table_spec.get("labelTemplate")
    if not id_template or not label_template:
        raise CompileError("'variantsTable' requires 'idTemplate' and 'labelTemplate'", spec_prov)

    if "csv" in table_spec and "rows" in table_spec:
        raise CompileError("'variantsTable' must specify either 'csv' or 'rows', not both", spec_prov)

    table_defaults = merge_defaults(entity_defaults, table_spec.get("defaults"))

    if "csv" in table_spec:
        csv_path = (yaml_path.parent / table_spec["csv"]).resolve()
        if not csv_path.is_file():
            raise CompileError(f"variantsTable CSV not found: {table_spec['csv']}", spec_prov)
        source_rel = csv_path.relative_to(data_dir.resolve()).as_posix()
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = [(idx, row) for idx, row in enumerate(reader, start=2)]
    elif "rows" in table_spec:
        raw_rows = table_spec["rows"]
        if not isinstance(raw_rows, list):
            raise CompileError("'variantsTable.rows' must be a list", spec_prov)
        source_rel = rel_yaml
        rows = [(idx, {k: str(v) for k, v in row.items()}) for idx, row in enumerate(raw_rows, start=1)]
    else:
        raise CompileError("'variantsTable' requires 'csv' or 'rows'", spec_prov)

    columns = table_spec.get("columns") or {}
    if not isinstance(columns, dict):
        raise CompileError("'variantsTable.columns' must be a mapping", spec_prov)

    template_links = table_spec.get("links") or []

    for row_num, row in rows:
        row_prov = Provenance(source_rel, row=row_num)
        variant_id = _interpolate_str(id_template, row, row_prov)
        variant_label = _interpolate_str(label_template, row, row_prov)
        if variant_id in seen_node_ids:
            raise CompileError(f"Duplicate node ID '{variant_id}' from variantsTable", row_prov)
        seen_node_ids.add(variant_id)

        node: dict = {
            "id": variant_id,
            "kind": "productVariant",
            "label": variant_label,
        }
        if "identifiers" in table_spec:
            idents = []
            for ident_tpl in table_spec["identifiers"]:
                val = _interpolate_str(ident_tpl["value"], row, row_prov)
                if val:
                    idents.append({"namespace": ident_tpl["namespace"], "value": val})
            if idents:
                node["identifiers"] = idents
        nodes.append(node)
        provenance[variant_id] = row_prov

        row_defaults = _interpolate_obj(table_defaults, row, row_prov)

        iv_stmt = lower_statement(
            variant_id,
            {"predicate": "isVariantOf", "target": model_id},
            row_defaults,
            is_link=True,
            seen_ids=seen_stmt_ids,
            explicit_ids=explicit_stmt_ids,
            prov=row_prov,
        )
        statements.append(iv_stmt)
        provenance[iv_stmt["id"]] = row_prov

        for link_tpl in template_links:
            resolved_link = _interpolate_obj(link_tpl, row, row_prov)
            if not resolved_link.get("target"):
                continue
            l_stmt = lower_statement(
                variant_id,
                resolved_link,
                row_defaults,
                is_link=True,
                seen_ids=seen_stmt_ids,
                explicit_ids=explicit_stmt_ids,
                prov=row_prov,
            )
            statements.append(l_stmt)
            provenance[l_stmt["id"]] = row_prov

        for col_name, col_spec in columns.items():
            if col_name not in row:
                raise CompileError(f"CSV missing configured column '{col_name}'", row_prov)
            raw_val = (row[col_name] or "").strip()
            if not raw_val:
                continue

            prop_item: dict = {"property": col_spec["property"]}
            for copy_key in ("basis", "scope", "method", "conditions", "geography", "pcr", "validUntil", "plantActor"):
                if copy_key in col_spec:
                    prop_item[copy_key] = _interpolate_obj(col_spec[copy_key], row, row_prov)

            if "locatorColumn" in col_spec:
                col_loc = _interpolate_str(str(col_spec["locatorColumn"]), row, row_prov)
                if col_loc:
                    prop_item["locator"] = {"column": col_loc}

            low = raw_val.lower()
            if low in {"unknown", "withheld"}:
                prop_item["state"] = low
            elif col_spec.get("valueType") == "string":
                prop_item["value"] = raw_val
            elif col_spec.get("valueType") == "boolean":
                if low in {"true", "1", "yes"}:
                    prop_item["value"] = True
                elif low in {"false", "0", "no"}:
                    prop_item["value"] = False
                else:
                    raise CompileError(
                        f"Column '{col_name}' expects boolean, got '{raw_val}'", row_prov
                    )
            else:
                try:
                    num = float(raw_val)
                except ValueError as exc:
                    raise CompileError(
                        f"Column '{col_name}' expects numeric value (or unknown/withheld), got '{raw_val}'",
                        row_prov,
                    ) from exc
                qty: dict = {"value": num, "unit": col_spec["unit"]}
                if "quantityBasis" in col_spec:
                    qty["basis"] = _interpolate_str(str(col_spec["quantityBasis"]), row, row_prov)
                prop_item["quantity"] = qty

            p_stmt = lower_statement(
                variant_id,
                prop_item,
                row_defaults,
                is_link=False,
                seen_ids=seen_stmt_ids,
                explicit_ids=explicit_stmt_ids,
                prov=row_prov,
            )
            statements.append(p_stmt)
            provenance[p_stmt["id"]] = row_prov


def apply_model_inheritance(
    nodes: list[dict],
    statements: list[dict],
    model_variant_defaults: dict[str, dict],
    *,
    synthesize_statement_id: Callable,
    lower_statement: Callable,
    seen_stmt_ids: set[str],
    explicit_stmt_ids: set[str],
    provenance: dict[str, Provenance],
) -> None:
    """Materialize inherited productModel properties and variantDefaults onto child productVariants."""
    nodes_by_id = {n["id"]: n for n in nodes}
    by_subject: dict[str, list[dict]] = {}
    for stmt in statements:
        by_subject.setdefault(stmt["subject"], []).append(stmt)

    variant_to_model: list[tuple[str, str]] = []
    for node in nodes:
        if node["kind"] != "productVariant":
            continue
        vid = node["id"]
        parents = [
            s["target"]
            for s in by_subject.get(vid, ())
            if s.get("predicate") == "isVariantOf" and nodes_by_id.get(s["target"], {}).get("kind") == "productModel"
        ]
        if len(parents) == 1:
            variant_to_model.append((vid, parents[0]))

    new_statements: list[dict] = []
    for vid, mid in variant_to_model:
        v_prov = provenance.get(vid, Provenance("<inherited>"))
        existing = by_subject.get(vid, ())

        existing_prop_keys = {
            (s["property"], s.get("scope") or "")
            for s in existing
            if "property" in s
        }
        existing_link_keys = {
            (
                s["predicate"],
                (s.get("qualifiers") or {}).get("role") or "",
                (s.get("qualifiers") or {}).get("position") or "",
                (s.get("qualifiers") or {}).get("interface") or "",
            )
            for s in existing
            if "predicate" in s
        }

        for m_stmt in by_subject.get(mid, ()):
            if "property" not in m_stmt:
                continue
            pkey = (m_stmt["property"], m_stmt.get("scope") or "")
            if pkey in existing_prop_keys:
                continue
            cloned = copy.deepcopy(m_stmt)
            cloned.pop("id", None)
            cloned["subject"] = vid
            cloned["inheritedFrom"] = m_stmt["id"]
            cloned["id"] = synthesize_statement_id(
                cloned, seen_ids=seen_stmt_ids, explicit_ids=explicit_stmt_ids, prov=v_prov
            )
            new_statements.append(cloned)
            provenance[cloned["id"]] = v_prov
            existing_prop_keys.add(pkey)

        vdefs = model_variant_defaults.get(mid)
        if not vdefs:
            continue
        base_defaults = vdefs["defaults"]
        for link_tpl in vdefs.get("links") or ():
            qual = link_tpl.get("qualifiers") or {}
            lkey = (
                link_tpl["predicate"],
                qual.get("role") or "",
                qual.get("position") or "",
                qual.get("interface") or "",
            )
            if lkey in existing_link_keys:
                continue
            l_stmt = lower_statement(
                vid,
                link_tpl,
                base_defaults,
                is_link=True,
                seen_ids=seen_stmt_ids,
                explicit_ids=explicit_stmt_ids,
                prov=v_prov,
            )
            l_stmt["inheritedFrom"] = mid
            new_statements.append(l_stmt)
            provenance[l_stmt["id"]] = v_prov
            existing_link_keys.add(lkey)

        for prop_tpl in vdefs.get("properties") or ():
            pkey = (prop_tpl["property"], prop_tpl.get("scope", base_defaults.get("scope")) or "")
            if pkey in existing_prop_keys:
                continue
            p_stmt = lower_statement(
                vid,
                prop_tpl,
                base_defaults,
                is_link=False,
                seen_ids=seen_stmt_ids,
                explicit_ids=explicit_stmt_ids,
                prov=v_prov,
            )
            p_stmt["inheritedFrom"] = mid
            new_statements.append(p_stmt)
            provenance[p_stmt["id"]] = v_prov
            existing_prop_keys.add(pkey)

    statements.extend(new_statements)
