"""Domain-agnostic Silver-to-Gold catalog ingestion mapper and verification engine."""

from __future__ import annotations

import copy
import csv
from datetime import UTC, datetime
import hashlib
import html
import json
import math
from pathlib import Path
import random
import re
import statistics
from tempfile import TemporaryDirectory

try:
    import pypdf
except ImportError:
    pypdf = None

import yaml

from .compiler import compile_dir, load_yaml
from .db_build import build_db, ensure_db
from .model import (
    DEFAULT_ASSETS,
    EN15804_SCOPE_RE,
    EPD_PROPERTIES,
    ID_RE,
    IDENTIFIER_NAMESPACES,
    SI_CONVERSIONS,
    UNIQUE_IDENTIFIER_NAMESPACES,
    to_si_quantity,
)
from .sources import asset_path
from .store import MaterialStore
from .tables import PLACEHOLDER_RE
from .validator import validate_bundle

REQUIRED_MANIFEST_KEYS = (
    "batch_id",
    "created_at",
    "adapter",
    "sources",
    "columns",
    "units",
    "footnotes",
    "denominator",
)
REQUIRED_SOURCE_KEYS = (
    "source_id",
    "origin",
    "media_type",
    "sha256",
    "asset_path",
    "row_count",
)
REQUIRED_RECORD_KEYS = (
    "source_id",
    "source_sha256",
    "source_row",
    "raw",
    "context",
    "footnotes",
)
DISPOSITIONS = frozenset({"mapped", "ignored", "unmapped_residual"})
STATEMENT_BASES = frozenset({
    "measured",
    "simulated",
    "manufacturer-declared",
    "specification",
    "typical-reference",
    "inferred",
})
LOCATOR_KEYS = frozenset({
    "page",
    "section",
    "table",
    "row",
    "column",
    "figure",
    "anchor",
    "quote",
})
QUARANTINE_REASON_CODES = frozenset({
    "design-scope-mismatch",
    "standard-or-scope-conflict",
    "missing-required-identity-or-provenance",
    "missing-or-unparseable-core-metric",
    "duplicate-id-conflict",
    "bounds-hard-violation",
})
DEFAULT_SENTINEL_TOKENS = ("-", "N/A", "NA", "NR", "TBD")
INEQUALITY_RE = re.compile(r"^(<=|>=|≤|≥|<|>)\s*(.+)$")
THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d)")
SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9-]+")
SLUG_MULTI_DASH_RE = re.compile(r"-{2,}")
HTML_TAG_RE = re.compile(r"<[^>]+>")


class IngestError(ValueError):
    """Raised when Silver input or mapping specification is structurally invalid."""


def _row_uid(source_id: str, source_row: int | str) -> tuple[str, int | str]:
    return (str(source_id), source_row)


def _slugify(value: str) -> str:
    cleaned = SLUG_NON_ALNUM_RE.sub("-", value.lower())
    cleaned = SLUG_MULTI_DASH_RE.sub("-", cleaned)
    return cleaned.strip(".-")


def _extract_placeholders(obj) -> set[str]:
    found: set[str] = set()
    if isinstance(obj, str):
        found.update(PLACEHOLDER_RE.findall(obj))
    elif isinstance(obj, list):
        for item in obj:
            found.update(_extract_placeholders(item))
    elif isinstance(obj, dict):
        for val in obj.values():
            found.update(_extract_placeholders(val))
    return found


def _interpolate_str(template: str, row: dict[str, str]) -> str:
    def _replace(match: re.Match) -> str:
        col = match.group(1)
        if col not in row:
            raise IngestError(f"Unknown template placeholder '{{{col}}}'")
        return str(row[col]).strip()

    return PLACEHOLDER_RE.sub(_replace, template)


def _interpolate_obj(obj, row: dict[str, str]):
    if isinstance(obj, str):
        return _interpolate_str(obj, row)
    if isinstance(obj, list):
        return [_interpolate_obj(item, row) for item in obj]
    if isinstance(obj, dict):
        return {k: _interpolate_obj(v, row) for k, v in obj.items()}
    return copy.deepcopy(obj)


def load_silver(silver_dir: Path, *, strict_counts: bool = True) -> tuple[dict, list[dict]]:
    """Read Silver manifest.json and records.jsonl and validate structural integrity."""
    silver_dir = Path(silver_dir)
    if not silver_dir.is_dir():
        raise IngestError(f"Silver directory not found: {silver_dir}")
    manifest_path = silver_dir / "manifest.json"
    records_path = silver_dir / "records.jsonl"
    if not manifest_path.is_file():
        raise IngestError(f"Silver manifest.json not found: {manifest_path}")
    if not records_path.is_file():
        raise IngestError(f"Silver records.jsonl not found: {records_path}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise IngestError(f"Invalid JSON in {manifest_path}: {exc}") from exc
    if not isinstance(manifest, dict):
        raise IngestError(f"Silver manifest must be a JSON object: {manifest_path}")

    missing_keys = [k for k in REQUIRED_MANIFEST_KEYS if k not in manifest]
    if missing_keys:
        raise IngestError(f"Silver manifest missing required keys: {', '.join(missing_keys)}")

    if not isinstance(manifest["sources"], list) or not manifest["sources"]:
        raise IngestError("Silver manifest 'sources' must be a non-empty list")
    expected_counts: dict[str, int] = {}
    for idx, src in enumerate(manifest["sources"]):
        if not isinstance(src, dict):
            raise IngestError(f"Silver manifest sources[{idx}] must be an object")
        miss_src = [k for k in REQUIRED_SOURCE_KEYS if k not in src]
        if miss_src:
            raise IngestError(f"Silver manifest sources[{idx}] missing keys: {', '.join(miss_src)}")
        sid = str(src["source_id"])
        if sid in expected_counts:
            raise IngestError(f"Duplicate source_id '{sid}' in Silver manifest.sources")
        if not isinstance(src["row_count"], int) or isinstance(src["row_count"], bool) or src["row_count"] < 0:
            raise IngestError(f"Silver manifest sources[{idx}].row_count must be a non-negative integer")
        expected_counts[sid] = src["row_count"]

    if not isinstance(manifest["columns"], list) or not all(isinstance(c, str) for c in manifest["columns"]):
        raise IngestError("Silver manifest 'columns' must be a list of strings")
    if not isinstance(manifest["units"], dict):
        raise IngestError("Silver manifest 'units' must be an object")
    if not isinstance(manifest["footnotes"], list):
        raise IngestError("Silver manifest 'footnotes' must be a list")
    if not isinstance(manifest["denominator"], dict):
        raise IngestError("Silver manifest 'denominator' must be an object")

    records: list[dict] = []
    seen_row_keys: set[tuple[str, int | str]] = set()
    observed_counts: dict[str, int] = {sid: 0 for sid in expected_counts}

    with records_path.open("r", encoding="utf-8") as handle:
        for line_num, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                rec = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise IngestError(f"Invalid JSON in {records_path}:{line_num}: {exc}") from exc
            if not isinstance(rec, dict):
                raise IngestError(f"Silver record at {records_path}:{line_num} must be an object")
            miss_rec = [k for k in REQUIRED_RECORD_KEYS if k not in rec]
            if miss_rec:
                raise IngestError(
                    f"Silver record at {records_path}:{line_num} missing keys: {', '.join(miss_rec)}"
                )
            if not isinstance(rec["raw"], dict):
                raise IngestError(f"Silver record at {records_path}:{line_num} 'raw' must be an object")
            if not isinstance(rec["context"], dict):
                raise IngestError(f"Silver record at {records_path}:{line_num} 'context' must be an object")
            if not isinstance(rec["footnotes"], list):
                raise IngestError(f"Silver record at {records_path}:{line_num} 'footnotes' must be a list")

            sid = str(rec["source_id"])
            srow = rec["source_row"]
            row_key = _row_uid(sid, srow)
            if row_key in seen_row_keys:
                raise IngestError(
                    f"Duplicate Silver (source_id, source_row) key ({sid!r}, {srow!r}) at line {line_num}"
                )
            seen_row_keys.add(row_key)
            if sid not in expected_counts:
                if strict_counts:
                    raise IngestError(f"Silver record references unknown source_id '{sid}' not in manifest.sources")
                observed_counts[sid] = observed_counts.get(sid, 0) + 1
            else:
                observed_counts[sid] += 1
            records.append(rec)

    if strict_counts:
        for sid, exp in expected_counts.items():
            obs = observed_counts.get(sid, 0)
            if obs != exp:
                raise IngestError(
                    f"Silver row_count mismatch for '{sid}': manifest declares {exp}, records.jsonl has {obs}"
                )

    return manifest, records


def _normalize_columns_spec(raw_cols) -> tuple[dict[str, dict], list[str]]:
    """Normalize mapping.columns (dict or list) and return (col_map, overlaps)."""
    overlaps: list[str] = []
    if isinstance(raw_cols, dict):
        out: dict[str, dict] = {}
        for col_name, col_spec in raw_cols.items():
            if not isinstance(col_spec, dict):
                raise IngestError(f"Column spec for '{col_name}' must be a mapping")
            out[str(col_name)] = col_spec
        return out, overlaps
    if isinstance(raw_cols, list):
        out = {}
        for idx, item in enumerate(raw_cols):
            if not isinstance(item, dict) or not item.get("column"):
                raise IngestError(f"mapping.columns[{idx}] must be a mapping with 'column'")
            col_name = str(item["column"])
            if col_name in out:
                if col_name not in overlaps:
                    overlaps.append(col_name)
                continue
            out[col_name] = {k: v for k, v in item.items() if k != "column"}
        return out, overlaps
    raise IngestError("'columns' in mapping spec must be a mapping or list")


def _bound_to_si(val: float | int, unit: str | None, prop: str) -> float:
    num = float(val)
    if unit is None:
        return num
    si = to_si_quantity({"value": num, "unit": unit})
    if si is None:
        raise IngestError(f"bounds.{prop}.unit '{unit}' has no SI_CONVERSIONS mapping")
    return float(si["value"])


def validate_mapping_spec(spec: dict, silver_columns: set[str]) -> dict:
    """Validate declarative mapping spec and 100% Silver column classification."""
    if not isinstance(spec, dict):
        raise IngestError("Mapping specification must be a YAML mapping")
    if spec.get("schemaVersion") != 1:
        raise IngestError(f"Unsupported mapping schemaVersion: {spec.get('schemaVersion')!r} (expected 1)")
    for req_key in ("specId", "targetDesign", "productModel", "sourceRef", "columns", "quarantineRules", "bounds"):
        if req_key not in spec:
            raise IngestError(f"Mapping spec missing required key '{req_key}'")

    if not isinstance(spec["specId"], str) or not spec["specId"].strip():
        raise IngestError("Mapping 'specId' must be a non-empty string")
    if not isinstance(spec["targetDesign"], str) or not ID_RE.match(spec["targetDesign"]):
        raise IngestError(f"Mapping 'targetDesign' must match ID convention: {spec.get('targetDesign')!r}")

    pm = spec["productModel"]
    if not isinstance(pm, dict):
        raise IngestError("Mapping 'productModel' must be a mapping")
    for req_pm in ("id", "label", "manufacturedBy", "variantIdTemplate", "variantLabelTemplate", "csvFile"):
        if not isinstance(pm.get(req_pm), str) or not pm[req_pm].strip():
            raise IngestError(f"Mapping productModel.{req_pm} must be a non-empty string")
    if not ID_RE.match(pm["id"]):
        raise IngestError(f"Mapping productModel.id '{pm['id']}' must match ID convention")
    if not ID_RE.match(pm["manufacturedBy"]):
        raise IngestError(f"Mapping productModel.manufacturedBy '{pm['manufacturedBy']}' must match ID convention")

    vdefs = pm.get("variantDefaults") or {}
    if vdefs:
        if not isinstance(vdefs, dict):
            raise IngestError("Mapping productModel.variantDefaults must be a mapping")
        if _extract_placeholders(vdefs):
            raise IngestError("Mapping productModel.variantDefaults must be static (no {placeholder} templates)")

    source_ref = spec["sourceRef"]
    if not isinstance(source_ref, dict):
        raise IngestError("Mapping 'sourceRef' must be a mapping")
    has_sid = bool(isinstance(source_ref.get("sourceId"), str) and source_ref["sourceId"].strip())
    has_sid_col = bool(isinstance(source_ref.get("sourceIdColumn"), str) and source_ref["sourceIdColumn"].strip())
    if not has_sid and not has_sid_col:
        raise IngestError("Mapping 'sourceRef' must declare either 'sourceId' or 'sourceIdColumn'")
    loc_tpl = source_ref.get("locatorTemplate")
    if not isinstance(loc_tpl, dict) or not loc_tpl:
        raise IngestError("Mapping 'sourceRef.locatorTemplate' must be a non-empty mapping")
    bad_loc_keys = set(loc_tpl.keys()) - LOCATOR_KEYS
    if bad_loc_keys:
        raise IngestError(f"Invalid locatorTemplate keys: {', '.join(sorted(bad_loc_keys))}")

    if not isinstance(spec["quarantineRules"], dict):
        raise IngestError("Mapping 'quarantineRules' must be a mapping")
    if not isinstance(spec["bounds"], dict):
        raise IngestError("Mapping 'bounds' must be a mapping")

    col_map, overlaps = _normalize_columns_spec(spec["columns"])
    if overlaps:
        raise IngestError(f"Duplicate column classifications in mapping.columns: {', '.join(overlaps)}")

    mapped_cols: dict[str, dict] = {}
    ignored_cols: dict[str, str] = {}
    residual_cols: set[str] = set()

    for col_name, col_spec in col_map.items():
        disp = col_spec.get("disposition")
        if disp not in DISPOSITIONS:
            raise IngestError(
                f"Column '{col_name}' has invalid disposition {disp!r} (expected one of {sorted(DISPOSITIONS)})"
            )
        if disp == "ignored":
            reason = str(col_spec.get("reason") or "").strip()
            if not reason:
                raise IngestError(f"Ignored column '{col_name}' must declare a non-empty 'reason'")
            ignored_cols[col_name] = reason
        elif disp == "unmapped_residual":
            residual_cols.add(col_name)
        else:
            mapped_cols[col_name] = col_spec

    unaccounted = sorted(silver_columns - set(col_map.keys()))
    if unaccounted:
        raise IngestError(
            f"Silver columns unaccounted for in mapping.columns: {', '.join(unaccounted)}"
        )

    csv_cols_seen: set[str] = set()
    conditions_cols: set[str] = set()
    for col_name, col_spec in mapped_cols.items():
        target_kind = col_spec.get("target")
        if target_kind not in {"property", "identifier", "locator", "label", "link", "conditions"}:
            raise IngestError(f"Mapped column '{col_name}' has invalid target {target_kind!r}")
        csv_col = col_spec.get("csvColumn")
        if not isinstance(csv_col, str) or not csv_col.strip():
            raise IngestError(f"Mapped column '{col_name}' must declare non-empty 'csvColumn'")
        if csv_col in csv_cols_seen:
            raise IngestError(f"Duplicate mapped csvColumn '{csv_col}'")
        csv_cols_seen.add(csv_col)

        if target_kind == "property":
            prop_name = col_spec.get("property")
            if not isinstance(prop_name, str) or not prop_name.strip():
                raise IngestError(f"Mapped property column '{col_name}' must declare 'property'")
            vtype = col_spec.get("valueType")
            if vtype not in {"string", "boolean"}:
                unit = col_spec.get("unit")
                if not isinstance(unit, str) or unit not in SI_CONVERSIONS:
                    raise IngestError(
                        f"Mapped numeric property column '{col_name}' unit {unit!r} must be in SI_CONVERSIONS"
                    )
            basis = col_spec.get("basis")
            if basis is not None and basis not in STATEMENT_BASES:
                raise IngestError(f"Mapped property column '{col_name}' has invalid basis {basis!r}")
            cond_col = col_spec.get("conditionsColumn")
            if cond_col is not None:
                if not isinstance(cond_col, str) or not cond_col.strip():
                    raise IngestError(f"Column '{col_name}' conditionsColumn must be a non-empty string")
                if cond_col in csv_cols_seen or cond_col in conditions_cols:
                    raise IngestError(f"conditionsColumn '{cond_col}' collides with another CSV column")
                conditions_cols.add(cond_col)
        elif target_kind == "identifier":
            ns = col_spec.get("namespace")
            if ns not in IDENTIFIER_NAMESPACES:
                raise IngestError(f"Mapped identifier column '{col_name}' has unknown namespace {ns!r}")

    derived_cols = spec.get("derivedColumns") or {}
    if not isinstance(derived_cols, dict):
        raise IngestError("Mapping 'derivedColumns' must be a mapping")
    for dcol, dspec in derived_cols.items():
        if not isinstance(dspec, dict):
            raise IngestError(f"derivedColumns.{dcol} must be a mapping")
        if "from" not in dspec and "fromContext" not in dspec:
            raise IngestError(f"derivedColumns.{dcol} must specify 'from' or 'fromContext'")
        if dcol in csv_cols_seen or dcol in conditions_cols:
            raise IngestError(f"derivedColumns.{dcol} collides with another CSV column")

    available_csv_cols = (
        csv_cols_seen
        | conditions_cols
        | set(derived_cols.keys())
        | ({source_ref["sourceIdColumn"]} if has_sid_col else set())
    )

    placeholders_used: set[str] = set()
    placeholders_used.update(_extract_placeholders(pm["variantIdTemplate"]))
    placeholders_used.update(_extract_placeholders(pm["variantLabelTemplate"]))
    placeholders_used.update(_extract_placeholders(pm.get("variantIdentifiers") or []))
    for ident in pm.get("identifiers") or ():
        if isinstance(ident, dict) and _extract_placeholders(ident.get("value", "")):
            placeholders_used.update(_extract_placeholders(ident["value"]))
    placeholders_used.update(_extract_placeholders(spec.get("variantLinks") or []))
    placeholders_used.update(_extract_placeholders(loc_tpl))
    for col_spec in mapped_cols.values():
        for key in ("conditions", "quantityBasis", "locatorColumn", "scope", "method", "geography", "pcr", "validUntil", "plantActor"):
            if key in col_spec:
                placeholders_used.update(_extract_placeholders(col_spec[key]))

    unresolved = sorted(placeholders_used - available_csv_cols)
    if unresolved:
        raise IngestError(
            f"Unresolved template placeholder(s) not backed by any emitted CSV column: {', '.join(unresolved)}"
        )

    for prop_name, bspec in spec["bounds"].items():
        if not isinstance(bspec, dict):
            raise IngestError(f"bounds.{prop_name} must be a mapping")
        bunit = bspec.get("unit")
        if bunit is not None and bunit not in SI_CONVERSIONS:
            raise IngestError(f"bounds.{prop_name}.unit '{bunit}' must be in SI_CONVERSIONS")

    return col_map


def _apply_single_transform(
    val: str,
    tname: str,
    *,
    raw_original: str,
    col_name: str,
    col_spec: dict,
    is_required: bool,
    is_sentinel_col: bool,
    sentinel_tokens_lower: set[str],
    state: dict,
) -> tuple[str, bool]:
    """Apply a single transform step. Returns (new_val, short_circuit)."""
    if tname == "strip":
        return val.strip(), False
    if tname == "lower":
        return val.lower(), False
    if tname == "upper":
        return val.upper(), False
    if tname == "slugify":
        return _slugify(val), False
    if tname == "strip_thousands":
        return THOUSANDS_RE.sub("", val), False
    if tname == "strip_percent":
        stripped = val.strip()
        return (stripped[:-1].strip() if stripped.endswith("%") else stripped), False
    if tname == "sentinel_to_unknown":
        token_low = val.strip().lower()
        if token_low in sentinel_tokens_lower:
            if is_required:
                raise _QuarantineRow(
                    "missing-or-unparseable-core-metric",
                    f"Required metric '{col_name}' has sentinel value {raw_original!r}",
                )
            if is_sentinel_col:
                target_state = str(col_spec.get("sentinelState", "unknown")).lower()
                if target_state not in {"unknown", "withheld"}:
                    target_state = "unknown"
                state["is_sentinel"] = True
                state["condition_text"] = f"Reported as sentinel '{raw_original}' in primary record"
                return target_state, True
            raise _QuarantineRow(
                "missing-or-unparseable-core-metric",
                f"Metric '{col_name}' has sentinel value {raw_original!r} and is not in sentinelToUnknownColumns",
            )
        return val, False
    if tname == "strip_inequality_with_condition":
        m = INEQUALITY_RE.match(val.strip())
        unit_str = col_spec.get("unit")
        if m:
            op, rest = m.group(1), m.group(2).strip()
            state["inequality_op"] = op
            unit_suffix = f" {unit_str}" if unit_str and unit_str != "1" else ""
            state["condition_text"] = f"Reported as '{raw_original.strip()}{unit_suffix}' in primary record"
            return rest, False
        method = col_spec.get("method")
        default_cond = col_spec.get("defaultCondition") or (
            f"Certified per {method}" if method else "Reported verbatim in primary record"
        )
        state["condition_text"] = str(default_cond)
        return val, False
    if tname == "parse_float":
        try:
            num = float(val)
        except ValueError as exc:
            raise _QuarantineRow(
                "missing-or-unparseable-core-metric",
                f"Column '{col_name}' value {raw_original!r} cannot be parsed as float",
            ) from exc
        if not math.isfinite(num):
            raise _QuarantineRow(
                "missing-or-unparseable-core-metric",
                f"Column '{col_name}' value {raw_original!r} is non-finite",
            )
        state["numeric_value"] = num
        if num.is_integer() and "." not in val and "e" not in val.lower():
            return str(int(num)), False
        return str(num), False
    raise IngestError(f"Unknown transform '{tname}' on column '{col_name}'")


class _QuarantineRow(Exception):
    def __init__(self, reason_code: str, reason_detail: str):
        super().__init__(reason_detail)
        self.reason_code = reason_code
        self.reason_detail = reason_detail


def _eval_predicates(predicates: dict | None, source_dict: dict, default_reason: str) -> None:
    if not predicates:
        return
    for pred_key, expected in predicates.items():
        reason_code = default_reason
        expected_val = expected
        if isinstance(expected, dict) and "values" in expected:
            reason_code = str(expected.get("reason_code") or default_reason)
            expected_val = expected["values"]
        elif isinstance(expected, dict) and "value" in expected:
            reason_code = str(expected.get("reason_code") or default_reason)
            expected_val = expected["value"]

        if pred_key.endswith("_not_in"):
            field = pred_key[: -len("_not_in")]
            actual = source_dict.get(field)
            if actual not in expected_val:
                raise _QuarantineRow(
                    reason_code,
                    f"Field '{field}' value {actual!r} not in allowed set {expected_val!r}",
                )
        elif pred_key.endswith("_in"):
            field = pred_key[: -len("_in")]
            actual = source_dict.get(field)
            if actual in expected_val:
                raise _QuarantineRow(
                    reason_code,
                    f"Field '{field}' value {actual!r} is in excluded set {expected_val!r}",
                )
        elif pred_key.endswith("_not_equals"):
            field = pred_key[: -len("_not_equals")]
            actual = source_dict.get(field)
            if actual != expected_val:
                raise _QuarantineRow(
                    reason_code,
                    f"Field '{field}' value {actual!r} != {expected_val!r}",
                )
        elif pred_key.endswith("_equals"):
            field = pred_key[: -len("_equals")]
            actual = source_dict.get(field)
            if actual == expected_val:
                raise _QuarantineRow(
                    reason_code,
                    f"Field '{field}' value {actual!r} == excluded {expected_val!r}",
                )
        else:
            raise IngestError(f"Unsupported quarantine predicate '{pred_key}'")


def _transform_column_cell(
    raw_val: str | None,
    *,
    col_name: str,
    col_spec: dict,
    required_metrics: set[str],
    sentinel_cols: set[str],
    sentinel_tokens_lower: set[str],
) -> tuple[str, dict]:
    """Run deterministic transform pipeline for a single Silver cell."""
    is_required = col_name in required_metrics
    is_sentinel_col = col_name in sentinel_cols
    raw_str = "" if raw_val is None else str(raw_val)
    trimmed = raw_str.strip()
    state: dict = {"is_sentinel": False, "inequality_op": None, "condition_text": None, "numeric_value": None}

    if trimmed == "":
        if is_required:
            raise _QuarantineRow(
                "missing-or-unparseable-core-metric",
                f"Required metric '{col_name}' is blank",
            )
        if col_spec.get("conditionsColumn"):
            state["condition_text"] = str(col_spec.get("defaultCondition") or "Not reported in primary record")
        return "", state

    transforms = list(col_spec.get("transforms") or [])
    if is_sentinel_col and "sentinel_to_unknown" not in transforms and trimmed.lower() in sentinel_tokens_lower:
        transforms.insert(0, "sentinel_to_unknown")
    elif is_required and "sentinel_to_unknown" not in transforms and trimmed.lower() in sentinel_tokens_lower:
        raise _QuarantineRow(
            "missing-or-unparseable-core-metric",
            f"Required metric '{col_name}' has sentinel value {raw_str!r}",
        )

    cur = raw_str
    for tname in transforms:
        cur, short_circuit = _apply_single_transform(
            cur,
            tname,
            raw_original=raw_str,
            col_name=col_name,
            col_spec=col_spec,
            is_required=is_required,
            is_sentinel_col=is_sentinel_col,
            sentinel_tokens_lower=sentinel_tokens_lower,
            state=state,
        )
        if short_circuit:
            break

    if (
        col_spec.get("target") == "property"
        and col_spec.get("valueType") not in {"string", "boolean"}
        and cur != ""
        and not state["is_sentinel"]
        and state["numeric_value"] is None
    ):
        try:
            num = float(cur)
        except ValueError as exc:
            raise _QuarantineRow(
                "missing-or-unparseable-core-metric",
                f"Column '{col_name}' value {raw_str!r} is non-numeric",
            ) from exc
        if not math.isfinite(num):
            raise _QuarantineRow(
                "missing-or-unparseable-core-metric",
                f"Column '{col_name}' value {raw_str!r} is non-finite",
            )
        state["numeric_value"] = num
    elif (
        col_spec.get("target") == "property"
        and col_spec.get("valueType") == "boolean"
        and cur.strip() != ""
        and not state["is_sentinel"]
    ):
        low = cur.strip().lower()
        if low in {"unknown", "withheld"}:
            if is_required:
                raise _QuarantineRow(
                    "missing-or-unparseable-core-metric",
                    f"Required metric '{col_name}' has state value {raw_str!r}",
                )
        elif low not in {"true", "1", "yes", "false", "0", "no"}:
            raise _QuarantineRow(
                "missing-or-unparseable-core-metric",
                f"Column '{col_name}' value {raw_str!r} is not a valid boolean",
            )

    if col_spec.get("conditionsColumn") and not state["condition_text"]:
        method = col_spec.get("method")
        state["condition_text"] = str(
            col_spec.get("defaultCondition")
            or (f"Certified per {method}" if method else "Reported verbatim in primary record")
        )

    return cur, state


def _compute_derived_value(dspec: dict, rec: dict) -> str:
    if "from" in dspec:
        raw_val = rec["raw"].get(dspec["from"])
    else:
        raw_val = rec["context"].get(dspec["fromContext"])
    cur = "" if raw_val is None else str(raw_val)
    for tname in dspec.get("transforms") or ():
        if tname == "strip":
            cur = cur.strip()
        elif tname == "lower":
            cur = cur.lower()
        elif tname == "upper":
            cur = cur.upper()
        elif tname == "slugify":
            cur = _slugify(cur)
        elif tname == "strip_thousands":
            cur = THOUSANDS_RE.sub("", cur)
        elif tname == "strip_percent":
            cur = cur[:-1].strip() if cur.endswith("%") else cur
        else:
            raise IngestError(f"Unsupported derivedColumns transform '{tname}'")
    if "valueMap" in dspec:
        vmap = dspec["valueMap"]
        if cur in vmap:
            cur = str(vmap[cur])
        elif "default" in dspec:
            cur = str(dspec["default"])
        else:
            cur = ""
    return cur


def _resolve_gold_paths(spec: dict, out_data_dir: Path) -> tuple[Path, Path]:
    pm = spec["productModel"]
    custom_path = pm.get("outputPath") or pm.get("yamlFile")
    if custom_path:
        yaml_path = out_data_dir / custom_path
    else:
        parts = pm["id"].split(".")
        mfg = pm["manufacturedBy"]
        vendor_slug = mfg.split(".", 1)[1] if "." in mfg else mfg
        line_slug = parts[-1] if len(parts) >= 3 else pm["id"].replace(".", "-")
        yaml_path = out_data_dir / "products" / vendor_slug / f"{line_slug}.yaml"
    csv_path = yaml_path.parent / pm["csvFile"]
    return yaml_path, csv_path


def _split_model_and_variant_identifiers(pm: dict, col_map: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """Separate static productModel identifiers from row-templated variantsTable identifiers."""
    model_idents: list[dict] = []
    seen_model: set[tuple[str, str]] = set()

    def add_model_ident(ns: str, val: str) -> None:
        key = (ns, val)
        if key not in seen_model:
            seen_model.add(key)
            model_idents.append({"namespace": ns, "value": val})

    if pm.get("masterformat"):
        add_model_ident("masterformat", str(pm["masterformat"]))
    if pm.get("uniformat2"):
        add_model_ident("uniformat2", str(pm["uniformat2"]))

    variant_idents: list[dict] = []
    seen_variant: set[tuple[str, str]] = set()

    def add_variant_ident(ns: str, val: str) -> None:
        key = (ns, val)
        if key not in seen_variant:
            seen_variant.add(key)
            variant_idents.append({"namespace": ns, "value": val})

    for ident in pm.get("identifiers") or ():
        ns = str(ident["namespace"])
        val = str(ident["value"])
        if _extract_placeholders(val):
            add_variant_ident(ns, val)
        else:
            add_model_ident(ns, val)

    for ident in pm.get("variantIdentifiers") or ():
        add_variant_ident(str(ident["namespace"]), str(ident["value"]))

    for col_spec in col_map.values():
        if col_spec.get("disposition") == "mapped" and col_spec.get("target") == "identifier":
            add_variant_ident(str(col_spec["namespace"]), f"{{{col_spec['csvColumn']}}}")

    return model_idents, variant_idents


def _scan_existing_gold(out_data_dir: Path, target_model_id: str, target_rel_yaml: str) -> tuple[dict, set[str]]:
    """Collect existing UNIQUE_IDENTIFIER_NAMESPACES owners and node IDs in out_data_dir, excluding target model."""
    existing_unique: dict[tuple[str, str, str], dict] = {}
    existing_node_ids: set[str] = set()
    if not out_data_dir.is_dir():
        return existing_unique, existing_node_ids
    has_yaml = any(
        p.is_file() and p.suffix.lower() in {".yaml", ".yml"}
        for p in out_data_dir.rglob("*")
    )
    if not has_yaml:
        return existing_unique, existing_node_ids

    bundle = compile_dir(out_data_dir)
    stmts_by_subj: dict[str, list[dict]] = {}
    for stmt in bundle.statements:
        stmts_by_subj.setdefault(stmt["subject"], []).append(stmt)

    excluded_variants: set[str] = set()
    for node in bundle.nodes:
        nid = node["id"]
        prov = bundle.provenance.get(nid)
        prov_file = prov.file if prov else None
        if nid == target_model_id or prov_file == target_rel_yaml:
            excluded_variants.add(nid)
            continue
        if node["kind"] == "productVariant":
            parents = [s["target"] for s in stmts_by_subj.get(nid, ()) if s.get("predicate") == "isVariantOf"]
            if target_model_id in parents:
                excluded_variants.add(nid)
                continue

    for node in bundle.nodes:
        nid = node["id"]
        if nid in excluded_variants:
            continue
        existing_node_ids.add(nid)
        for ident in node.get("identifiers", ()):
            ns = ident["namespace"].strip()
            val = ident["value"].strip()
            if ns in UNIQUE_IDENTIFIER_NAMESPACES and val:
                existing_unique[(node["kind"], ns, val.lower())] = {
                    "node_id": nid,
                    "kind": node["kind"],
                }

    return existing_unique, existing_node_ids


def _static_fallback_locator(locator_tpl: dict, media_type: str | None) -> dict:
    loc: dict = {}
    for k, v in locator_tpl.items():
        if isinstance(v, str) and not _extract_placeholders(v):
            loc[k] = v
        elif isinstance(v, int):
            loc[k] = v
    if media_type == "application/pdf" and "page" not in loc:
        loc["page"] = 1
    if not loc or (set(loc.keys()) == {"page"}):
        loc["section"] = "Series Summary"
    return loc


def _build_gold_yaml_doc(
    spec: dict,
    manifest: dict,
    col_map: dict[str, dict],
    model_idents: list[dict],
    variant_idents: list[dict],
) -> dict:
    pm = spec["productModel"]
    source_ref = spec["sourceRef"]
    target_design = spec["targetDesign"]

    first_src = manifest["sources"][0]
    static_src_id = str(source_ref.get("sourceId") or first_src["source_id"])
    static_media = next(
        (s.get("media_type") for s in manifest["sources"] if s["source_id"] == static_src_id),
        first_src.get("media_type"),
    )
    static_loc = _static_fallback_locator(source_ref["locatorTemplate"], static_media)

    vd_spec = copy.deepcopy(pm.get("variantDefaults") or {})
    vd_defaults = copy.deepcopy(vd_spec.get("defaults") or {})
    if "basis" not in vd_defaults:
        vd_defaults["basis"] = "manufacturer-declared"
    if "evidence" not in vd_defaults:
        vd_defaults["evidence"] = [{"source": static_src_id, "locator": static_loc}]

    vd_links = copy.deepcopy(vd_spec.get("links") or [])
    if not any(l.get("predicate") == "realizesDesign" and l.get("target") == target_design for l in vd_links):
        vd_links.insert(0, {"predicate": "realizesDesign", "target": target_design})

    variant_defaults_block: dict = {
        "defaults": vd_defaults,
        "links": vd_links,
    }
    if vd_spec.get("properties"):
        variant_defaults_block["properties"] = copy.deepcopy(vd_spec["properties"])

    pm_defaults = copy.deepcopy(pm.get("defaults") or {})
    file_defaults: dict = {
        "basis": pm_defaults.get("basis") or vd_defaults["basis"],
        "evidence": copy.deepcopy(pm_defaults.get("evidence") or vd_defaults["evidence"]),
    }

    pm_links = copy.deepcopy(pm.get("links") or [])
    if not any(l.get("predicate") == "manufacturedBy" for l in pm_links):
        pm_links.insert(0, {"predicate": "manufacturedBy", "target": pm["manufacturedBy"]})
    if not any(l.get("predicate") == "realizesDesign" and l.get("target") == target_design for l in pm_links):
        pm_links.insert(1, {"predicate": "realizesDesign", "target": target_design})

    vt_evidence_source = (
        f"{{{source_ref['sourceIdColumn']}}}"
        if source_ref.get("sourceIdColumn")
        else str(source_ref["sourceId"])
    )
    vt_defaults_spec = copy.deepcopy(spec.get("variantsTableDefaults") or {})
    vt_defaults: dict = {
        "basis": vt_defaults_spec.get("basis") or vd_defaults.get("basis") or "manufacturer-declared",
    }
    for opt_k in ("scope", "method", "conditions", "geography", "pcr", "validUntil", "plantActor"):
        if opt_k in vt_defaults_spec:
            vt_defaults[opt_k] = copy.deepcopy(vt_defaults_spec[opt_k])
        elif opt_k in vd_defaults:
            vt_defaults[opt_k] = copy.deepcopy(vd_defaults[opt_k])
        elif opt_k in pm_defaults:
            vt_defaults[opt_k] = copy.deepcopy(pm_defaults[opt_k])
    vt_defaults["evidence"] = [
        {
            "source": vt_evidence_source,
            "locator": copy.deepcopy(source_ref["locatorTemplate"]),
        }
    ]

    vt_columns: dict = {}
    for col_spec in col_map.values():
        if col_spec.get("disposition") != "mapped" or col_spec.get("target") != "property":
            continue
        csv_col = col_spec["csvColumn"]
        entry: dict = {"property": col_spec["property"]}
        if col_spec.get("valueType") in {"string", "boolean"}:
            entry["valueType"] = col_spec["valueType"]
        else:
            entry["unit"] = col_spec["unit"]
        for opt_k in ("basis", "scope", "method", "geography", "pcr", "validUntil", "plantActor", "quantityBasis", "locatorColumn"):
            if opt_k in col_spec:
                entry[opt_k] = copy.deepcopy(col_spec[opt_k])
        if "conditionsColumn" in col_spec:
            entry["conditions"] = f"{{{col_spec['conditionsColumn']}}}"
        elif "conditions" in col_spec:
            entry["conditions"] = copy.deepcopy(col_spec["conditions"])
        vt_columns[csv_col] = entry

    variants_table: dict = {
        "csv": pm["csvFile"],
        "idTemplate": pm["variantIdTemplate"],
        "labelTemplate": pm["variantLabelTemplate"],
    }
    if variant_idents:
        variants_table["identifiers"] = variant_idents
    variants_table["defaults"] = vt_defaults
    if spec.get("variantLinks"):
        variants_table["links"] = copy.deepcopy(spec["variantLinks"])
    variants_table["columns"] = vt_columns

    entity: dict = {
        "id": pm["id"],
        "kind": "productModel",
        "label": pm["label"],
    }
    if pm.get("description"):
        entity["description"] = pm["description"]
    if model_idents:
        entity["identifiers"] = model_idents
    if pm.get("parameters"):
        entity["parameters"] = copy.deepcopy(pm["parameters"])
    entity["links"] = pm_links
    if pm.get("properties"):
        entity["properties"] = copy.deepcopy(pm["properties"])
    if pm.get("guide"):
        entity["guide"] = copy.deepcopy(pm["guide"])
    entity["variantDefaults"] = variant_defaults_block
    entity["variantsTable"] = variants_table

    return {
        "defaults": file_defaults,
        "entities": [entity],
    }


def _collect_gold_csv_headers(
    spec: dict,
    col_map: dict[str, dict],
    variant_idents: list[dict],
) -> list[str]:
    pm = spec["productModel"]
    source_ref = spec["sourceRef"]
    headers: list[str] = []

    def add_col(name: str) -> None:
        if name and name not in headers:
            headers.append(name)

    for ph in PLACEHOLDER_RE.findall(pm["variantIdTemplate"]):
        add_col(ph)
    for ph in PLACEHOLDER_RE.findall(pm["variantLabelTemplate"]):
        add_col(ph)
    for ident in variant_idents:
        for ph in PLACEHOLDER_RE.findall(str(ident.get("value", ""))):
            add_col(ph)
    if source_ref.get("sourceIdColumn"):
        add_col(str(source_ref["sourceIdColumn"]))
    for ph in sorted(_extract_placeholders(source_ref["locatorTemplate"])):
        add_col(ph)
    for ph in sorted(_extract_placeholders(spec.get("variantLinks") or [])):
        add_col(ph)
    for col_spec in col_map.values():
        if col_spec.get("disposition") != "mapped":
            continue
        if col_spec.get("target") == "property":
            add_col(col_spec["csvColumn"])
            if col_spec.get("conditionsColumn"):
                add_col(col_spec["conditionsColumn"])
            for k in ("conditions", "quantityBasis", "locatorColumn", "scope", "method", "geography", "pcr", "validUntil", "plantActor"):
                if k in col_spec:
                    for ph in sorted(_extract_placeholders(col_spec[k])):
                        add_col(ph)
        else:
            add_col(col_spec["csvColumn"])
    return headers


def _resolve_column_scope(col_spec: dict, spec: dict, csv_row: dict[str, str]) -> str | None:
    """Resolve effective statement scope from column spec or model/table defaults."""
    if "scope" in col_spec and col_spec["scope"] is not None:
        val = _interpolate_str(str(col_spec["scope"]), csv_row)
        return val if val != "" else None
    pm = spec.get("productModel") or {}
    vt_defs = spec.get("variantsTableDefaults") or {}
    vd_defs = (pm.get("variantDefaults") or {}).get("defaults") or {}
    pm_defs = pm.get("defaults") or {}
    for candidate in (vt_defs.get("scope"), vd_defs.get("scope"), pm_defs.get("scope")):
        if candidate is not None:
            val = _interpolate_str(str(candidate), csv_row)
            return val if val != "" else None
    return None


def _evaluate_silver_batch(
    manifest: dict,
    records: list[dict],
    spec: dict,
    col_map: dict[str, dict],
    *,
    existing_unique: dict[tuple[str, str, str], dict] | None = None,
    existing_node_ids: set[str] | None = None,
) -> dict:
    """Deterministically transform, validate, quarantine, and deduplicate Silver records."""
    existing_unique = existing_unique or {}
    existing_node_ids = existing_node_ids or set()
    pm = spec["productModel"]
    source_ref = spec["sourceRef"]
    q_rules = spec["quarantineRules"]
    bounds = spec["bounds"]
    model_id = pm["id"]
    target_design = spec["targetDesign"]

    required_metrics = set(q_rules.get("requiredMetrics") or ())
    sentinel_cols = set(q_rules.get("sentinelToUnknownColumns") or ())
    sentinel_tokens_lower = {
        str(tok).strip().lower()
        for tok in (q_rules.get("sentinelTokens") or DEFAULT_SENTINEL_TOKENS)
    }
    dedup_exact = bool(q_rules.get("deduplicateExactDuplicates", False))

    _, variant_idents = _split_model_and_variant_identifiers(pm, col_map)
    derived_cols = spec.get("derivedColumns") or {}

    primary_id_csv_col = next(
        (
            cs["csvColumn"]
            for cs in col_map.values()
            if cs.get("disposition") == "mapped" and cs.get("target") == "identifier"
        ),
        None,
    )

    accepted_rows: list[dict] = []
    quarantined_rows: list[dict] = []
    deduplicated_rows: list[dict] = []

    batch_seen_unique: dict[tuple[str, str], dict] = {}
    batch_seen_signatures: dict[str, dict] = {}
    batch_seen_variant_ids: set[str] = set()

    for rec in records:
        sid = str(rec["source_id"])
        srow = rec["source_row"]
        raw = rec["raw"]
        ctx = rec["context"]

        fallback_key = f"{sid}:{srow}"
        record_key = fallback_key
        if primary_id_csv_col:
            id_col_name = next(
                cn for cn, cs in col_map.items() if cs.get("csvColumn") == primary_id_csv_col
            )
            raw_ident = (raw.get(id_col_name) or "").strip() if raw.get(id_col_name) is not None else ""
            if raw_ident:
                record_key = raw_ident

        try:
            # 1. Context / raw scope & standard predicates
            _eval_predicates(q_rules.get("contextPredicates"), ctx, "design-scope-mismatch")
            _eval_predicates(q_rules.get("rawPredicates"), raw, "design-scope-mismatch")
            _eval_predicates(q_rules.get("standardPredicates"), ctx, "standard-or-scope-conflict")
            _eval_predicates(q_rules.get("scopePredicates"), ctx, "standard-or-scope-conflict")

            # 2. Provenance & column transforms
            if not sid.strip() or not str(rec.get("source_sha256") or "").strip():
                raise _QuarantineRow(
                    "missing-required-identity-or-provenance",
                    "Record missing non-empty source_id or source_sha256",
                )

            csv_row: dict[str, str] = {}
            if source_ref.get("sourceIdColumn"):
                csv_row[str(source_ref["sourceIdColumn"])] = sid

            for dcol, dspec in derived_cols.items():
                csv_row[dcol] = _compute_derived_value(dspec, rec)

            prop_states: dict[str, tuple[dict, str, dict]] = {}
            for col_name, col_spec in col_map.items():
                if col_spec.get("disposition") != "mapped":
                    continue
                val_str, tstate = _transform_column_cell(
                    raw.get(col_name),
                    col_name=col_name,
                    col_spec=col_spec,
                    required_metrics=required_metrics,
                    sentinel_cols=sentinel_cols,
                    sentinel_tokens_lower=sentinel_tokens_lower,
                )
                csv_col = col_spec["csvColumn"]
                csv_row[csv_col] = val_str
                if col_spec.get("conditionsColumn"):
                    csv_row[col_spec["conditionsColumn"]] = tstate["condition_text"] or "Reported verbatim"
                if col_spec.get("target") == "property":
                    prop_states[csv_col] = (col_spec, val_str, tstate)

            # 3. Variant identity & template resolution
            variant_id = _interpolate_str(pm["variantIdTemplate"], csv_row)
            variant_label = _interpolate_str(pm["variantLabelTemplate"], csv_row)
            if not variant_id or not ID_RE.match(variant_id):
                raise _QuarantineRow(
                    "missing-required-identity-or-provenance",
                    f"Resolved variant ID {variant_id!r} is empty or violates ID convention",
                )
            if not variant_label:
                raise _QuarantineRow(
                    "missing-required-identity-or-provenance",
                    "Resolved variant label is empty",
                )
            if primary_id_csv_col and not csv_row.get(primary_id_csv_col, "").strip():
                raise _QuarantineRow(
                    "missing-required-identity-or-provenance",
                    f"Primary identifier column '{primary_id_csv_col}' resolved empty",
                )

            loc_resolved = _interpolate_obj(source_ref["locatorTemplate"], csv_row)
            if not any(str(v).strip() for v in loc_resolved.values()):
                raise _QuarantineRow(
                    "missing-required-identity-or-provenance",
                    "Resolved source locator is empty",
                )

            # 4. EPD standard/scope check + two-tier hard bounds check
            sig_props: list[tuple[str, str, str]] = []
            for csv_col, (col_spec, val_str, tstate) in prop_states.items():
                prop_name = col_spec["property"]
                if val_str == "":
                    continue
                resolved_scope = _resolve_column_scope(col_spec, spec, csv_row)
                if prop_name in EPD_PROPERTIES:
                    if not resolved_scope or not EN15804_SCOPE_RE.match(resolved_scope):
                        raise _QuarantineRow(
                            "standard-or-scope-conflict",
                            f"EPD property '{prop_name}' requires valid EN 15804 scope, got {resolved_scope!r}",
                        )
                    if not tstate["is_sentinel"]:
                        unit_str = str(col_spec.get("unit") or "")
                        if "co2e" not in unit_str.lower():
                            raise _QuarantineRow(
                                "standard-or-scope-conflict",
                                f"EPD property '{prop_name}' unit {unit_str!r} must include 'CO2e'",
                            )
                        qbasis = (
                            _interpolate_str(str(col_spec["quantityBasis"]), csv_row)
                            if "quantityBasis" in col_spec
                            else ""
                        )
                        if not qbasis.strip():
                            raise _QuarantineRow(
                                "standard-or-scope-conflict",
                                f"EPD property '{prop_name}' requires non-empty quantityBasis",
                            )

                if tstate["is_sentinel"]:
                    sig_props.append((prop_name, resolved_scope or "", f"state:{val_str}"))
                elif tstate["numeric_value"] is not None:
                    num = float(tstate["numeric_value"])
                    si = to_si_quantity({"value": num, "unit": col_spec["unit"]})
                    if si is None:
                        raise IngestError(f"Unit {col_spec['unit']!r} not in SI_CONVERSIONS")
                    si_val = float(si["value"])
                    if prop_name in bounds:
                        bspec = bounds[prop_name]
                        bunit = bspec.get("unit")
                        hmin = bspec.get("hardMin", bspec.get("min"))
                        hmax = bspec.get("hardMax", bspec.get("max"))
                        if hmin is not None:
                            hmin_si = _bound_to_si(hmin, bunit, prop_name)
                            if si_val < hmin_si:
                                raise _QuarantineRow(
                                    "bounds-hard-violation",
                                    f"Property '{prop_name}' SI value {si_val} < hardMin {hmin_si}",
                                )
                        if hmax is not None:
                            hmax_si = _bound_to_si(hmax, bunit, prop_name)
                            if si_val > hmax_si:
                                raise _QuarantineRow(
                                    "bounds-hard-violation",
                                    f"Property '{prop_name}' SI value {si_val} > hardMax {hmax_si}",
                                )
                    sig_props.append((prop_name, resolved_scope or "", f"si:{si_val}:{si['unit']}"))
                else:
                    sig_props.append((prop_name, resolved_scope or "", f"val:{val_str}"))

            # 5. Links signature & unique identifier checks
            mat_targets: list[str] = []
            for link_tpl in spec.get("variantLinks") or ():
                if link_tpl.get("predicate") == "madeOf":
                    tgt = _interpolate_str(str(link_tpl["target"]), csv_row)
                    if tgt:
                        mat_targets.append(tgt)
            row_sig = {
                "design": target_design,
                "model": model_id,
                "mats": sorted(mat_targets),
                "props": sorted(sig_props),
            }
            sig_key = json.dumps(row_sig, sort_keys=True)

            resolved_unique_ids: list[tuple[str, str]] = []
            for ident in variant_idents:
                ns = ident["namespace"]
                ival = _interpolate_str(str(ident["value"]), csv_row)
                if ns in UNIQUE_IDENTIFIER_NAMESPACES and ival:
                    resolved_unique_ids.append((ns, ival))

            # Cross-Gold collision (always conflict since target model's own file was excluded)
            for ns, ival in resolved_unique_ids:
                gkey = ("productVariant", ns, ival.lower())
                if gkey in existing_unique:
                    owner = existing_unique[gkey]["node_id"]
                    raise _QuarantineRow(
                        "duplicate-id-conflict",
                        f"Unique identifier {ns}:{ival} already exists on Gold variant '{owner}'",
                    )

            if variant_id in existing_node_ids:
                raise _QuarantineRow(
                    "duplicate-id-conflict",
                    f"Variant ID '{variant_id}' collides with existing Gold node",
                )

            # Intra-batch unique-ID collision / exact deduplication
            dedup_match = None
            for ns, ival in resolved_unique_ids:
                ukey = (ns, ival.lower())
                if ukey in batch_seen_unique:
                    prev = batch_seen_unique[ukey]
                    if prev["sig_key"] != sig_key:
                        raise _QuarantineRow(
                            "duplicate-id-conflict",
                            f"Duplicate {ns}:{ival} within batch has differing metrics/links from '{prev['record_key']}'",
                        )
                    dedup_match = (prev, f"{ns}:{ival}")
                    break

            if dedup_match is not None:
                prev, uid_str = dedup_match
                deduplicated_rows.append({
                    "dropped_record_key": record_key,
                    "kept_record_key": prev["record_key"],
                    "source_id": sid,
                    "source_row": srow,
                    "kept_source_id": prev["source_id"],
                    "kept_source_row": prev["source_row"],
                    "unique_id": uid_str,
                    "reason": "exact-duplicate",
                })
                continue

            if dedup_exact and sig_key in batch_seen_signatures:
                prev = batch_seen_signatures[sig_key]
                uid_str = f"{resolved_unique_ids[0][0]}:{resolved_unique_ids[0][1]}" if resolved_unique_ids else record_key
                deduplicated_rows.append({
                    "dropped_record_key": record_key,
                    "kept_record_key": prev["record_key"],
                    "source_id": sid,
                    "source_row": srow,
                    "kept_source_id": prev["source_id"],
                    "kept_source_row": prev["source_row"],
                    "unique_id": uid_str,
                    "reason": "exact-duplicate",
                })
                continue

            if variant_id in batch_seen_variant_ids:
                raise _QuarantineRow(
                    "duplicate-id-conflict",
                    f"Duplicate variant ID '{variant_id}' within batch",
                )

            entry_info = {
                "record_key": record_key,
                "source_id": sid,
                "source_row": srow,
                "variant_id": variant_id,
                "sig_key": sig_key,
            }
            for ns, ival in resolved_unique_ids:
                batch_seen_unique[(ns, ival.lower())] = entry_info
            batch_seen_signatures.setdefault(sig_key, entry_info)
            batch_seen_variant_ids.add(variant_id)

            accepted_rows.append({
                "source_id": sid,
                "source_row": srow,
                "record_key": record_key,
                "variant_id": variant_id,
                "csv_row": csv_row,
            })
        except _QuarantineRow as qexc:
            quarantined_rows.append({
                "source_id": sid,
                "source_row": srow,
                "record_key": record_key,
                "reason_code": qexc.reason_code,
                "reason_detail": qexc.reason_detail,
                "raw": raw,
            })

    return {
        "accepted": accepted_rows,
        "quarantined": quarantined_rows,
        "deduplicated": deduplicated_rows,
    }


def ingest_map(
    silver_dir: Path,
    mapping_path: Path,
    out_data_dir: Path,
    quarantine_dir: Path,
    *,
    dry_run: bool = False,
) -> dict:
    """Validate mapping, deterministically transform Silver -> Gold CSV/YAML & Quarantine."""
    silver_dir = Path(silver_dir)
    mapping_path = Path(mapping_path)
    out_data_dir = Path(out_data_dir)
    quarantine_dir = Path(quarantine_dir)

    manifest, records = load_silver(silver_dir, strict_counts=True)
    spec = load_yaml(mapping_path)
    silver_cols = set(manifest["columns"]) | {k for rec in records for k in rec["raw"].keys()}
    col_map = validate_mapping_spec(spec, silver_cols)

    yaml_path, csv_path = _resolve_gold_paths(spec, out_data_dir)
    rel_yaml = (
        yaml_path.relative_to(out_data_dir).as_posix()
        if out_data_dir.is_dir() and yaml_path.resolve().is_relative_to(out_data_dir.resolve())
        else yaml_path.name
    )
    existing_unique, existing_node_ids = _scan_existing_gold(
        out_data_dir, spec["productModel"]["id"], rel_yaml
    )

    outcome = _evaluate_silver_batch(
        manifest,
        records,
        spec,
        col_map,
        existing_unique=existing_unique,
        existing_node_ids=existing_node_ids,
    )
    accepted = outcome["accepted"]
    quarantined = outcome["quarantined"]
    deduplicated = outcome["deduplicated"]

    by_reason: dict[str, int] = {}
    for q in quarantined:
        rc = q["reason_code"]
        by_reason[rc] = by_reason.get(rc, 0) + 1

    model_idents, variant_idents = _split_model_and_variant_identifiers(spec["productModel"], col_map)
    gold_doc = _build_gold_yaml_doc(spec, manifest, col_map, model_idents, variant_idents)
    csv_headers = _collect_gold_csv_headers(spec, col_map, variant_idents)

    if not dry_run:
        yaml_path.parent.mkdir(parents=True, exist_ok=True)
        yaml_text = yaml.safe_dump(gold_doc, sort_keys=False, allow_unicode=True)
        yaml_path.write_text(yaml_text, encoding="utf-8")

        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=csv_headers, extrasaction="ignore")
            writer.writeheader()
            for item in accepted:
                writer.writerow({h: item["csv_row"].get(h, "") for h in csv_headers})

        quarantine_dir.mkdir(parents=True, exist_ok=True)
        q_jsonl_path = quarantine_dir / "quarantine.jsonl"
        with q_jsonl_path.open("w", encoding="utf-8", newline="\n") as handle:
            for item in quarantined:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")

        dedup_jsonl_path = quarantine_dir / "deduplicated.jsonl"
        with dedup_jsonl_path.open("w", encoding="utf-8", newline="\n") as handle:
            for item in deduplicated:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")

        summary_payload = {
            "batch_id": manifest["batch_id"],
            "quarantined_count": len(quarantined),
            "by_reason": by_reason,
            "deduplicated_count": len(deduplicated),
        }
        (quarantine_dir / "summary.json").write_text(
            json.dumps(summary_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return {
        "batch_id": manifest["batch_id"],
        "spec_id": spec["specId"],
        "dry_run": dry_run,
        "silver_rows": len(records),
        "gold_mapped_rows": len(accepted),
        "quarantined_rows": len(quarantined),
        "deduplicated_rows": len(deduplicated),
        "by_reason": by_reason,
        "gold_yaml_path": str(yaml_path),
        "gold_csv_path": str(csv_path),
        "quarantine_dir": str(quarantine_dir),
    }


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            s = line.strip()
            if s:
                rows.append(json.loads(s))
    return rows


def _extract_blob_text(blob_path: Path, media_type: str) -> str:
    if media_type == "application/pdf":
        if pypdf is None:
            raise IngestError("pypdf is required to spot-check application/pdf Bronze blobs")
        reader = pypdf.PdfReader(blob_path)
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    raw_bytes = blob_path.read_bytes()
    text = raw_bytes.decode("utf-8", errors="replace")
    if media_type == "text/html":
        stripped = HTML_TAG_RE.sub(" ", text)
        return text + "\n" + html.unescape(stripped)
    return text


def _normalize_search_text(text: str) -> str:
    return " ".join(html.unescape(text).lower().split())


def _token_in_blob(raw_token: str, blob_raw: str, blob_norm: str) -> bool:
    if raw_token in blob_raw:
        return True
    tok_norm = _normalize_search_text(raw_token)
    if tok_norm and tok_norm in blob_norm:
        return True
    m = INEQUALITY_RE.match(raw_token.strip())
    if m:
        num_part = m.group(2).strip()
        if num_part in blob_raw or _normalize_search_text(num_part) in blob_norm:
            return True
    return False


def _render_markdown_report(report: dict) -> str:
    ra = report["row_accounting"]
    ca = report["column_accounting"]
    bo = report["bounds_and_outliers"]
    dc = report["denominator_coverage"]
    sc = report["spot_checks"]

    lines = [
        f"# Ingestion Verification Report: `{report['batch_id']}`",
        "",
        f"- **Status:** {'PASSED' if report['passed'] else 'FAILED'}",
        f"- **Mapping Spec:** `{report['spec_id']}`",
        f"- **Target Design:** `{report['target_design']}`",
        f"- **Generated At:** `{report['generated_at']}`",
        "",
        "## Row Accounting",
        f"- Bronze rows: `{ra['bronze_rows']}`",
        f"- Silver rows: `{ra['silver_rows']}` (`bronze_equals_silver={ra['bronze_equals_silver']}`)",
        f"- Gold mapped rows: `{ra['gold_mapped_rows']}`",
        f"- Quarantined rows: `{ra['quarantined_rows']}`",
        f"- Deduplicated rows: `{ra['deduplicated_rows']}` (`silver_conserved={ra['silver_conserved']}`)",
        "",
        "## Column Accounting",
        f"- Total Silver columns: `{ca['total_source_columns']}` (`coverage_pct={ca['coverage_pct']}%`)",
        f"- Mapped: `{len(ca['mapped'])}`",
        f"- Ignored (with reason): `{len(ca['ignored'])}`",
        f"- Unmapped residual (retained in Silver): `{len(ca['unmapped_residual'])}`",
        f"- Unaccounted: `{ca['unaccounted']}`",
        f"- Overlaps: `{ca['overlaps']}`",
        "",
        "## Bounds & Peer-Group Outliers",
        f"- Bounds violations: `{len(bo['bounds_violations'])}`",
        f"- Peer outliers (review flags): `{len(bo['peer_outliers'])}`",
        f"- Sentinel counts: `{bo['sentinel_counts']}`",
        f"- Inequality counts: `{bo['inequality_counts']}`",
        "",
        "## Denominator Coverage",
        f"- Registry: `{dc.get('registry', 'N/A')}`",
        f"- Silver extracted SKUs: `{dc.get('silver_extracted_skus')}` | Ingested SKUs: `{dc.get('ingested_skus')}` | Quarantined SKUs: `{dc.get('quarantined_skus')}`",
        "",
        "## 3-Hop Spot Checks",
        f"- Sampled: `{sc['sampled_count']}` | Passed: `{sc['passed']}`",
    ]
    return "\n".join(lines) + "\n"


def ingest_verify(
    silver_dir: Path,
    mapping_path: Path,
    data_dir: Path,
    quarantine_dir: Path,
    out_prefix: Path,
    *,
    assets_dir: Path = DEFAULT_ASSETS,
    db_path: Path | None = None,
    spot_check: int = 10,
) -> dict:
    """Reconcile Bronze/Silver/Gold conservation, 100% column coverage, bounds/outliers, denominator, and 3-hop spot checks."""
    silver_dir = Path(silver_dir)
    mapping_path = Path(mapping_path)
    data_dir = Path(data_dir)
    quarantine_dir = Path(quarantine_dir)
    out_prefix = Path(out_prefix)
    assets_dir = Path(assets_dir)

    manifest, records = load_silver(silver_dir, strict_counts=False)
    spec = load_yaml(mapping_path)
    silver_cols = set(manifest["columns"]) | {k for rec in records for k in rec["raw"].keys()}
    col_map, col_overlaps = _normalize_columns_spec(spec["columns"])

    # Column accounting (non-raising so report records failures cleanly)
    mapped_list: list[str] = []
    ignored_list: list[dict] = []
    residual_list: list[str] = []
    missing_ignored_reasons: list[str] = []
    invalid_dispositions: list[str] = []

    for col in sorted(silver_cols):
        if col not in col_map:
            continue
        cs = col_map[col]
        disp = cs.get("disposition")
        if disp == "mapped":
            mapped_list.append(col)
        elif disp == "ignored":
            reason = str(cs.get("reason") or "").strip()
            if not reason:
                missing_ignored_reasons.append(col)
            ignored_list.append({"column": col, "reason": reason})
        elif disp == "unmapped_residual":
            residual_list.append(col)
        else:
            invalid_dispositions.append(col)

    classified_valid = (
        set(mapped_list)
        | {e["column"] for e in ignored_list if e["reason"]}
        | set(residual_list)
    )
    unaccounted = sorted(silver_cols - classified_valid)
    overlaps = sorted(set(col_overlaps) | set(invalid_dispositions))
    coverage_pct = (
        100.0
        if not silver_cols
        else round(100.0 * len(classified_valid) / len(silver_cols), 2)
    )

    column_accounting = {
        "total_source_columns": len(silver_cols),
        "mapped": mapped_list,
        "ignored": ignored_list,
        "unmapped_residual": residual_list,
        "unaccounted": unaccounted,
        "overlaps": overlaps,
        "missing_ignored_reasons": missing_ignored_reasons,
        "coverage_pct": coverage_pct,
    }

    # Validate mapping spec if columns are valid (otherwise still proceed for report)
    if not unaccounted and not overlaps and not missing_ignored_reasons:
        validate_mapping_spec(spec, silver_cols)

    # Row accounting: Bronze vs Silver
    expected_by_source = {str(s["source_id"]): int(s["row_count"]) for s in manifest["sources"]}
    observed_by_source: dict[str, int] = {sid: 0 for sid in expected_by_source}
    unknown_source_ids: set[str] = set()
    records_by_key: dict[tuple[str, int | str], dict] = {}
    for rec in records:
        sid = str(rec["source_id"])
        records_by_key[_row_uid(sid, rec["source_row"])] = rec
        if sid in observed_by_source:
            observed_by_source[sid] += 1
        else:
            unknown_source_ids.add(sid)

    bronze_rows = sum(expected_by_source.values())
    silver_rows = len(records)
    per_source_mismatches = [
        {"source_id": sid, "expected": exp, "observed": observed_by_source.get(sid, 0)}
        for sid, exp in expected_by_source.items()
        if observed_by_source.get(sid, 0) != exp
    ]
    bronze_equals_silver = (
        bronze_rows == silver_rows
        and not per_source_mismatches
        and not unknown_source_ids
    )

    quarantined_entries = _read_jsonl(quarantine_dir / "quarantine.jsonl")
    dedup_entries = _read_jsonl(quarantine_dir / "deduplicated.jsonl")
    quarantined_keys = {
        _row_uid(e["source_id"], e["source_row"])
        for e in quarantined_entries
        if isinstance(e, dict) and "source_id" in e and "source_row" in e
    }
    dedup_keys = {
        _row_uid(e["source_id"], e["source_row"])
        for e in dedup_entries
        if isinstance(e, dict) and "source_id" in e and "source_row" in e
    }
    quarantine_unique_rows = len(quarantined_entries) == len(quarantined_keys)
    dedup_unique_rows = len(dedup_entries) == len(dedup_keys)
    quarantine_valid_reasons = all(
        isinstance(e, dict) and e.get("reason_code") in QUARANTINE_REASON_CODES
        for e in quarantined_entries
    )

    # Read emitted Gold CSV and reconcile against non-quarantined/non-deduped Silver rows
    yaml_path, csv_path = _resolve_gold_paths(spec, data_dir)
    gold_csv_rows: list[dict[str, str]] = []
    if csv_path.is_file():
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            gold_csv_rows = list(csv.DictReader(handle))

    # Build expected Gold variant_id -> Silver record join using deterministic replay
    rel_yaml = (
        yaml_path.relative_to(data_dir).as_posix()
        if data_dir.is_dir() and yaml_path.resolve().is_relative_to(data_dir.resolve())
        else yaml_path.name
    )
    existing_unique, existing_node_ids = _scan_existing_gold(
        data_dir, spec["productModel"]["id"], rel_yaml
    )
    replay = _evaluate_silver_batch(
        manifest,
        records,
        spec,
        col_map,
        existing_unique=existing_unique,
        existing_node_ids=existing_node_ids,
    )
    accepted_by_vid = {item["variant_id"]: item for item in replay["accepted"]}
    gold_replay_keys = {_row_uid(item["source_id"], item["source_row"]) for item in replay["accepted"]}

    pm = spec["productModel"]
    _, variant_idents = _split_model_and_variant_identifiers(pm, col_map)
    csv_vids = [
        _interpolate_str(pm["variantIdTemplate"], row)
        for row in gold_csv_rows
    ]
    csv_vid_set = set(csv_vids)
    matched_silver_keys = {
        _row_uid(accepted_by_vid[vid]["source_id"], accepted_by_vid[vid]["source_row"])
        for vid in csv_vids
        if vid in accepted_by_vid
    }

    silver_key_set = set(records_by_key.keys())
    quarantine_in_silver = quarantined_keys <= silver_key_set
    dedup_in_silver = dedup_keys <= silver_key_set
    disjoint_gq = len(matched_silver_keys & quarantined_keys) == 0
    disjoint_gd = len(matched_silver_keys & dedup_keys) == 0
    disjoint_qd = len(quarantined_keys & dedup_keys) == 0
    csv_matches_replay = (
        len(gold_csv_rows) == len(csv_vid_set)
        and csv_vid_set == set(accepted_by_vid.keys())
        and matched_silver_keys == gold_replay_keys
    )
    silver_conserved = (
        disjoint_gq
        and disjoint_gd
        and disjoint_qd
        and quarantine_unique_rows
        and dedup_unique_rows
        and quarantine_valid_reasons
        and quarantine_in_silver
        and dedup_in_silver
        and csv_matches_replay
        and (len(matched_silver_keys) + len(quarantined_keys) + len(dedup_keys) == silver_rows)
    )

    row_accounting = {
        "bronze_rows": bronze_rows,
        "silver_rows": silver_rows,
        "gold_mapped_rows": len(gold_csv_rows),
        "quarantined_rows": len(quarantined_entries),
        "deduplicated_rows": len(dedup_entries),
        "bronze_equals_silver": bronze_equals_silver,
        "silver_conserved": silver_conserved,
        "disjoint_sets": disjoint_gq and disjoint_gd and disjoint_qd,
        "quarantine_unique_rows": quarantine_unique_rows,
        "dedup_unique_rows": dedup_unique_rows,
        "quarantine_valid_reasons": quarantine_valid_reasons,
        "quarantine_in_silver": quarantine_in_silver,
        "dedup_in_silver": dedup_in_silver,
        "per_source_mismatches": per_source_mismatches,
    }

    # Compile & validate Gold bundle + prepare isolated SQLite store
    bundle = validate_bundle(compile_dir(data_dir))
    model_id = pm["id"]
    target_design = spec["targetDesign"]

    def _run_db_checks(store: MaterialStore) -> tuple[dict, dict]:
        bounds_spec = spec["bounds"]
        z_thresh = float(spec.get("outlierZThreshold", 3.5))
        iqr_factor = float(spec.get("outlierIqrFactor", 1.5))

        # Identify batch variants in Gold
        batch_vids = sorted(csv_vid_set)
        stmts_by_subj: dict[str, list[dict]] = {}
        for stmt in bundle.statements:
            if not stmt.get("inheritedFrom"):
                stmts_by_subj.setdefault(stmt["subject"], []).append(stmt)

        mapped_prop_cols = [
            (col_name, cs)
            for col_name, cs in col_map.items()
            if cs.get("disposition") == "mapped" and cs.get("target") == "property"
        ]

        sentinel_counts: dict[str, int] = {}
        inequality_counts: dict[str, int] = {}
        bounds_violations: list[dict] = []
        prop_scopes: set[tuple[str, str | None]] = set()
        variant_primary_metric: dict[str, float] = {}
        primary_prop = mapped_prop_cols[0][1]["property"] if mapped_prop_cols else None
        ineq_vids: set[str] = set()
        sentinel_vids: set[str] = set()

        for vid in batch_vids:
            acc_item = accepted_by_vid.get(vid)
            silver_raw = (
                records_by_key[_row_uid(acc_item["source_id"], acc_item["source_row"])]["raw"]
                if acc_item
                else {}
            )
            v_stmts = stmts_by_subj.get(vid, ())
            by_prop: dict[tuple[str, str], dict] = {
                (s["property"], s.get("scope") or ""): s for s in v_stmts if "property" in s
            }
            for col_name, cs in mapped_prop_cols:
                prop_name = cs["property"]
                if acc_item is not None:
                    resolved_scope = _resolve_column_scope(cs, spec, acc_item["csv_row"])
                else:
                    raw_scope = cs.get("scope")
                    resolved_scope = (
                        str(raw_scope)
                        if raw_scope is not None and not _extract_placeholders(raw_scope)
                        else _resolve_column_scope({}, spec, {})
                    )
                stmt = by_prop.get((prop_name, resolved_scope or ""))
                if stmt is None:
                    continue
                scope_val = stmt.get("scope")
                raw_cell = silver_raw.get(col_name)
                raw_str = "" if raw_cell is None else str(raw_cell).strip()
                if stmt.get("state") in {"unknown", "withheld"}:
                    sentinel_counts[prop_name] = sentinel_counts.get(prop_name, 0) + 1
                    sentinel_vids.add(vid)
                    continue
                if INEQUALITY_RE.match(raw_str):
                    inequality_counts[prop_name] = inequality_counts.get(prop_name, 0) + 1
                    ineq_vids.add(vid)
                qty = stmt.get("quantity")
                if not qty:
                    continue
                prop_scopes.add((prop_name, scope_val))
                si_qty = stmt.get("siQuantity") or to_si_quantity(qty)
                if si_qty is None:
                    continue
                si_val = float(si_qty["value"])
                if prop_name == primary_prop and vid not in variant_primary_metric:
                    variant_primary_metric[vid] = si_val

                if prop_name in bounds_spec:
                    bspec = bounds_spec[prop_name]
                    bunit = bspec.get("unit")
                    hmin = bspec.get("hardMin", bspec.get("min"))
                    hmax = bspec.get("hardMax", bspec.get("max"))
                    smin = bspec.get("softMin")
                    smax = bspec.get("softMax")
                    if hmin is not None and si_val < _bound_to_si(hmin, bunit, prop_name):
                        bounds_violations.append({
                            "variant_id": vid,
                            "property": prop_name,
                            "severity": "error",
                            "bound": "hardMin",
                            "si_value": si_val,
                            "threshold_si": _bound_to_si(hmin, bunit, prop_name),
                            "si_unit": si_qty["unit"],
                        })
                    elif hmax is not None and si_val > _bound_to_si(hmax, bunit, prop_name):
                        bounds_violations.append({
                            "variant_id": vid,
                            "property": prop_name,
                            "severity": "error",
                            "bound": "hardMax",
                            "si_value": si_val,
                            "threshold_si": _bound_to_si(hmax, bunit, prop_name),
                            "si_unit": si_qty["unit"],
                        })
                    elif smin is not None and si_val < _bound_to_si(smin, bunit, prop_name):
                        bounds_violations.append({
                            "variant_id": vid,
                            "property": prop_name,
                            "severity": "warning",
                            "bound": "softMin",
                            "si_value": si_val,
                            "threshold_si": _bound_to_si(smin, bunit, prop_name),
                            "si_unit": si_qty["unit"],
                        })
                    elif smax is not None and si_val > _bound_to_si(smax, bunit, prop_name):
                        bounds_violations.append({
                            "variant_id": vid,
                            "property": prop_name,
                            "severity": "warning",
                            "bound": "softMax",
                            "si_value": si_val,
                            "threshold_si": _bound_to_si(smax, bunit, prop_name),
                            "si_unit": si_qty["unit"],
                        })

        # Peer-group outliers across all Gold productVariants in targetDesign
        peer_outliers: list[dict] = []
        skipped_small: list[dict] = []
        peer_group_stats: list[dict] = []

        for prop_name, scope_val in sorted(prop_scopes, key=lambda x: (x[0], x[1] or "")):
            clauses = [
                "n.kind = 'productVariant'",
                "rd.predicate = 'realizesDesign'",
                "rd.target_id = ?",
                "s.property = ?",
                "s.si_value IS NOT NULL",
            ]
            params: list = [target_design, prop_name]
            if scope_val is not None:
                clauses.append("s.scope = ?")
                params.append(scope_val)
            else:
                clauses.append("s.scope IS NULL")
            rows = store.conn.execute(
                f"""SELECT s.subject_id, s.si_value, s.si_unit
                    FROM statements s
                    JOIN nodes n ON n.id = s.subject_id
                    JOIN statements rd ON rd.subject_id = n.id
                    WHERE {' AND '.join(clauses)}
                    ORDER BY s.subject_id, s.id""",
                params,
            ).fetchall()
            by_var: dict[str, tuple[float, str]] = {}
            for r in rows:
                by_var.setdefault(r["subject_id"], (float(r["si_value"]), r["si_unit"]))

            n_peer = len(by_var)
            if n_peer < 5:
                skipped_small.append({
                    "property": prop_name,
                    "scope": scope_val,
                    "count": n_peer,
                    "reason": "skipped_small_peer_group",
                })
                continue

            vals = sorted(v for v, _ in by_var.values())
            q1, _, q3 = statistics.quantiles(vals, n=4, method="inclusive")
            iqr = q3 - q1
            med = float(statistics.median(vals))
            mad = float(statistics.median([abs(x - med) for x in vals]))
            peer_group_stats.append({
                "property": prop_name,
                "scope": scope_val,
                "count": n_peer,
                "median": round(med, 6),
                "q1": round(q1, 6),
                "q3": round(q3, 6),
                "iqr": round(iqr, 6),
                "mad": round(mad, 6),
                "iqr_skipped_zero": iqr == 0,
                "mad_zero": mad == 0,
            })

            for vid in batch_vids:
                if vid not in by_var:
                    continue
                x, si_unit = by_var[vid]
                detectors: list[str] = []
                mod_z: float | None = None
                if iqr > 0 and (x < q1 - iqr_factor * iqr or x > q3 + iqr_factor * iqr):
                    detectors.append("tukey_iqr")
                if mad == 0:
                    if x != med:
                        detectors.append("mad_zero_deviation")
                else:
                    mod_z = 0.6745 * (x - med) / mad
                    if abs(mod_z) > z_thresh:
                        detectors.append("mad_modified_z")
                if detectors:
                    peer_outliers.append({
                        "variant_id": vid,
                        "property": prop_name,
                        "scope": scope_val,
                        "si_value": x,
                        "si_unit": si_unit,
                        "median": round(med, 6),
                        "modified_z": round(mod_z, 4) if mod_z is not None else None,
                        "detectors": detectors,
                        "severity": "warning",
                    })

        bounds_block = {
            "bounds_violations": bounds_violations,
            "peer_outliers": peer_outliers,
            "skipped_small_peer_groups": skipped_small,
            "peer_group_stats": peer_group_stats,
            "sentinel_counts": sentinel_counts,
            "inequality_counts": inequality_counts,
        }

        # Stratified 3-hop spot check selection
        target_n = min(max(0, int(spot_check)), len(batch_vids))
        chosen: list[str] = []
        if target_n > 0:
            ranked = sorted(variant_primary_metric.items(), key=lambda kv: (kv[1], kv[0]))
            candidates: list[str] = []
            if ranked:
                candidates.append(ranked[0][0])
                candidates.append(ranked[-1][0])
                candidates.append(ranked[len(ranked) // 2][0])
            candidates.append(batch_vids[0])
            candidates.append(batch_vids[-1])
            if ineq_vids:
                candidates.append(sorted(ineq_vids)[0])
            if sentinel_vids:
                candidates.append(sorted(sentinel_vids)[0])
            for c in candidates:
                if c not in chosen and len(chosen) < target_n:
                    chosen.append(c)
            remaining = [v for v in batch_vids if v not in chosen]
            if remaining and len(chosen) < target_n:
                rng = random.Random(42)
                chosen.extend(rng.sample(remaining, min(target_n - len(chosen), len(remaining))))

        source_meta_map = {str(s["source_id"]): s for s in manifest["sources"]}
        blob_cache: dict[str, tuple[str, str, str]] = {}
        spot_items: list[dict] = []

        for vid in chosen:
            discrepancies: list[str] = []
            acc_item = accepted_by_vid.get(vid)
            if acc_item is None:
                spot_items.append({
                    "variant_id": vid,
                    "passed": False,
                    "discrepancies": ["Variant not found in deterministic Silver replay"],
                })
                continue

            rec_key = _row_uid(acc_item["source_id"], acc_item["source_row"])
            silver_rec = records_by_key.get(rec_key)
            if silver_rec is None:
                spot_items.append({
                    "variant_id": vid,
                    "passed": False,
                    "discrepancies": ["Joined Silver record missing"],
                })
                continue

            # Hop 1: Gold <-> SQLite MaterialStore
            try:
                store_node = store.get_node(vid, include_guide=False)
                store_facts = store.facts(vid, include_inherited=False)["statements"]
            except Exception as exc:
                spot_items.append({
                    "variant_id": vid,
                    "passed": False,
                    "discrepancies": [f"Hop 1 SQLite lookup failed: {exc}"],
                })
                continue

            store_idents = {(i["namespace"], i["value"]) for i in store_node.get("identifiers", ())}
            expected_idents = set()
            for ident in variant_idents:
                ival = _interpolate_str(str(ident["value"]), acc_item["csv_row"])
                if ival:
                    expected_idents.add((ident["namespace"], ival))
            if not expected_idents.issubset(store_idents):
                discrepancies.append(f"Hop 1 identifier mismatch: expected {expected_idents}, got {store_idents}")

            facts_by_prop = {
                (s["property"], s.get("scope") or ""): s
                for s in store_facts
                if "property" in s
            }
            for stmt in store_facts:
                if "quantity" in stmt:
                    expected_si = to_si_quantity(stmt["quantity"])
                    expected_si_cmp = (
                        {k: v for k, v in expected_si.items() if k != "basis"}
                        if expected_si is not None
                        else None
                    )
                    if stmt.get("siQuantity") != expected_si_cmp:
                        discrepancies.append(f"Hop 1 siQuantity mismatch on {stmt['property']}")
                for ev in stmt.get("evidence", ()):
                    try:
                        snode = store.get_node(ev["source"], include_guide=False)
                        if snode["kind"] != "source":
                            discrepancies.append(f"Hop 1 evidence '{ev['source']}' is not kind 'source'")
                    except Exception:
                        discrepancies.append(f"Hop 1 missing source node '{ev['source']}'")

            # Hop 2: Gold <-> Silver
            for col_name, cs in mapped_prop_cols:
                prop_name = cs["property"]
                raw_cell = silver_rec["raw"].get(col_name)
                try:
                    t_val, t_state = _transform_column_cell(
                        raw_cell,
                        col_name=col_name,
                        col_spec=cs,
                        required_metrics=set(spec["quarantineRules"].get("requiredMetrics") or ()),
                        sentinel_cols=set(spec["quarantineRules"].get("sentinelToUnknownColumns") or ()),
                        sentinel_tokens_lower={
                            str(t).strip().lower()
                            for t in (spec["quarantineRules"].get("sentinelTokens") or DEFAULT_SENTINEL_TOKENS)
                        },
                    )
                except _QuarantineRow as qexc:
                    discrepancies.append(f"Hop 2 replay quarantined {prop_name}: {qexc.reason_detail}")
                    continue
                resolved_scope = _resolve_column_scope(cs, spec, acc_item["csv_row"])
                stmt = facts_by_prop.get((prop_name, resolved_scope or ""))
                if t_val == "":
                    if stmt is not None:
                        discrepancies.append(f"Hop 2 expected blank omission for {prop_name}")
                    continue
                if stmt is None:
                    discrepancies.append(f"Hop 2 missing statement for {prop_name}")
                    continue
                if t_state["is_sentinel"]:
                    if stmt.get("state") != t_val:
                        discrepancies.append(f"Hop 2 sentinel state mismatch on {prop_name}: {stmt.get('state')} != {t_val}")
                elif t_state["numeric_value"] is not None:
                    qty = stmt.get("quantity") or {}
                    if qty.get("unit") != cs["unit"] or not math.isclose(
                        float(qty.get("value", math.nan)), float(t_state["numeric_value"]), rel_tol=1e-9, abs_tol=1e-9
                    ):
                        discrepancies.append(f"Hop 2 numeric/unit mismatch on {prop_name}")
                    if "quantityBasis" in cs:
                        expected_qbasis = _interpolate_str(str(cs["quantityBasis"]), acc_item["csv_row"])
                        if qty.get("basis") != expected_qbasis:
                            discrepancies.append(
                                f"Hop 2 quantity.basis mismatch on {prop_name}: {qty.get('basis')!r} != {expected_qbasis!r}"
                            )
                elif cs.get("valueType") == "boolean":
                    low = str(t_val).strip().lower()
                    if low in {"unknown", "withheld"}:
                        if stmt.get("state") != low:
                            discrepancies.append(f"Hop 2 state mismatch on {prop_name}: {stmt.get('state')} != {low}")
                    elif low in {"true", "1", "yes"}:
                        if stmt.get("value") is not True:
                            discrepancies.append(f"Hop 2 value mismatch on {prop_name}: {stmt.get('value')!r} != True")
                    elif low in {"false", "0", "no"}:
                        if stmt.get("value") is not False:
                            discrepancies.append(f"Hop 2 value mismatch on {prop_name}: {stmt.get('value')!r} != False")
                    else:
                        discrepancies.append(f"Hop 2 invalid boolean value on {prop_name}: {t_val!r}")
                else:
                    low = str(t_val).strip().lower()
                    if low in {"unknown", "withheld"}:
                        if stmt.get("state") != low:
                            discrepancies.append(f"Hop 2 state mismatch on {prop_name}: {stmt.get('state')} != {low}")
                    elif str(stmt.get("value")) != str(t_val).strip():
                        discrepancies.append(f"Hop 2 value mismatch on {prop_name}")

                expected_loc = _interpolate_obj(spec["sourceRef"]["locatorTemplate"], acc_item["csv_row"])
                actual_locs = [ev.get("locator") or {} for ev in stmt.get("evidence", ())]
                if not any(
                    all(str(loc.get(k)) == str(v) for k, v in expected_loc.items())
                    for loc in actual_locs
                ):
                    discrepancies.append(f"Hop 2 locator mismatch on {prop_name}: expected {expected_loc}")

            # Hop 3: Silver <-> Bronze blob
            sid = silver_rec["source_id"]
            src_meta = source_meta_map.get(sid)
            if src_meta is None:
                discrepancies.append(f"Hop 3 source_id '{sid}' not found in manifest.sources")
            else:
                digest = src_meta["sha256"]
                mtype = src_meta["media_type"]
                if sid not in blob_cache:
                    bpath = asset_path(assets_dir, digest, mtype)
                    if not bpath.is_file():
                        discrepancies.append(f"Hop 3 missing Bronze blob: {bpath}")
                    else:
                        actual_sha = hashlib.sha256(bpath.read_bytes()).hexdigest()
                        if actual_sha != digest:
                            discrepancies.append(f"Hop 3 SHA-256 mismatch for {bpath}")
                        else:
                            btext = _extract_blob_text(bpath, mtype)
                            blob_cache[sid] = (btext, _normalize_search_text(btext), actual_sha)
                if sid in blob_cache:
                    blob_raw, blob_norm, actual_sha = blob_cache[sid]
                    try:
                        snode = store.get_node(sid, include_guide=False)
                        if snode["source"].get("sha256") != actual_sha:
                            discrepancies.append(f"Hop 3 SQLite source sha256 mismatch for {sid}")
                    except Exception:
                        discrepancies.append(f"Hop 3 SQLite source node '{sid}' missing")

                    # Check primary identifier + non-blank mapped raw tokens appear in Bronze blob
                    tokens_to_check: list[str] = []
                    for col_name, cs in col_map.items():
                        if cs.get("disposition") != "mapped":
                            continue
                        raw_tok = silver_rec["raw"].get(col_name)
                        if raw_tok is not None and str(raw_tok).strip():
                            tokens_to_check.append(str(raw_tok).strip())
                    for tok in tokens_to_check:
                        if not _token_in_blob(tok, blob_raw, blob_norm):
                            discrepancies.append(f"Hop 3 raw token {tok!r} not found in Bronze blob '{sid}'")

            spot_items.append({
                "variant_id": vid,
                "source_id": silver_rec["source_id"],
                "source_row": silver_rec["source_row"],
                "passed": len(discrepancies) == 0,
                "discrepancies": discrepancies,
            })

        spot_block = {
            "requested": int(spot_check),
            "sampled_count": len(spot_items),
            "passed": all(item["passed"] for item in spot_items) and (len(spot_items) == target_n),
            "samples": spot_items,
        }
        return bounds_block, spot_block

    if db_path is not None:
        resolved_db = ensure_db(data_dir, Path(db_path))
        with MaterialStore(resolved_db) as store:
            bounds_and_outliers, spot_checks = _run_db_checks(store)
    else:
        with TemporaryDirectory() as tmp:
            tmp_db = Path(tmp) / "verify.db"
            build_db(bundle, tmp_db)
            with MaterialStore(tmp_db) as store:
                bounds_and_outliers, spot_checks = _run_db_checks(store)

    denom_raw = copy.deepcopy(manifest.get("denominator") or {})
    denominator_coverage = {
        **denom_raw,
        "scope_filter": f"realizesDesign == {target_design}",
        "silver_extracted_skus": silver_rows,
        "ingested_skus": len(gold_csv_rows),
        "quarantined_skus": len(quarantined_entries),
    }

    hard_errors = [
        v for v in bounds_and_outliers["bounds_violations"] if v.get("severity") == "error"
    ]
    passed = bool(
        row_accounting["bronze_equals_silver"]
        and row_accounting["silver_conserved"]
        and column_accounting["coverage_pct"] == 100.0
        and not column_accounting["unaccounted"]
        and not column_accounting["overlaps"]
        and not column_accounting["missing_ignored_reasons"]
        and len(hard_errors) == 0
        and spot_checks["passed"]
    )

    report = {
        "batch_id": manifest["batch_id"],
        "spec_id": spec["specId"],
        "target_design": target_design,
        "generated_at": datetime.now(UTC).isoformat(),
        "passed": passed,
        "row_accounting": row_accounting,
        "column_accounting": column_accounting,
        "bounds_and_outliers": bounds_and_outliers,
        "denominator_coverage": denominator_coverage,
        "spot_checks": spot_checks,
    }

    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    json_path = Path(f"{out_prefix}-report.json")
    md_path = Path(f"{out_prefix}-report.md")
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(_render_markdown_report(report), encoding="utf-8")

    return {
        **report,
        "report_json_path": str(json_path),
        "report_md_path": str(md_path),
    }
