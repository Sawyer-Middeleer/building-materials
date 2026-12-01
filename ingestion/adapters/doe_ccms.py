"""Polite Bronze primary capture and lossless Bronze-to-Silver extractor for Federal HVAC & Water Heating Certification Data.

Primary unauthenticated public federal endpoints (U.S. EPA / DOE ENERGY STAR Open Data Socrata API):
  - heat-pump:    https://data.energystar.gov/resource/83eb-xbyy.json  (10 CFR 430 Appendix M1 / AHRI 210/240)
  - furnace:      https://data.energystar.gov/resource/i97v-e8au.json  (10 CFR 430 Appendix N / ASHRAE 103)
  - water-heater: https://data.energystar.gov/resource/pbpq-swnu.json  (10 CFR 430 Appendix E)
  - boiler:       https://data.energystar.gov/resource/6rww-hpns.json  (10 CFR 430 Appendix N / ASHRAE 103)
  - light-commercial-hvac: https://data.energystar.gov/resource/e4mh-a2u3.json (AHRI 340/360)

Note on DOE CCMS (www.regulations.doe.gov/certification-data/):
  Direct unauthenticated HTTP fetches to regulations.doe.gov/certification-data/ returned HTTP 403
  Forbidden (WAF-gated) during live probing and are NOT bypassed. All DOE 10 CFR 430 federal
  efficiency ratings (SEER2, EER2, HSPF2, COP, AFUE, UEF, FHR, Storage Volume) and AHRI reference
  numbers are captured from the authoritative unauthenticated U.S. EPA/DOE ENERGY STAR Open Data
  Socrata REST API instead.

Design invariants (docs/catalog-ingestion-workflow.md):
- Polite HTTP capture (`>= 1.0 s` delay between requests, descriptive User-Agent, <= MAX_ASSET_BYTES).
- `extract` reads ONLY from archived Bronze sources under `data/sources/` + `.materials/blobs/`.
- Preserves 100% of raw JSON field values verbatim as strings in Silver `records.jsonl["raw"]`
  (never stripping units, converting numbers, or dropping out-of-scope equipment/fuel types) so
  Hop 3 spot-check verification against Bronze JSON blobs passes 100%.
- Emits normalized `context` fields for conservative `quarantineRules` filtering (e.g., quarantining
  oil furnaces, commercial/solar water heaters, or non-matching equipment configurations) and
  deterministic `material.*` refrigerant/casing link derivation in `ingestion/mappings/*.yaml`.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from building_materials.model import MAX_ASSET_BYTES
from building_materials.sources import asset_path

SOCRATA_BASE = "https://data.energystar.gov"
ENERGY_STAR_ISSUER = "U.S. Environmental Protection Agency / U.S. Department of Energy (ENERGY STAR)"

USER_AGENT = (
    "BuildingMaterialsGraph/2.0 "
    "(Federal-HVAC-WaterHeater-Ingestion; polite-rate-limited-capture)"
)

MIN_DELAY_SECONDS = 1.0
DEFAULT_DELAY_SECONDS = 1.2
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_RETRIES = 3

CHANNELS: dict[str, dict[str, Any]] = {
    "heat-pump": {
        "dataset_id": "83eb-xbyy",
        "title": "ENERGY STAR Certified Heat Pumps",
        "target_design": "mep.hvac.heat-pump",
        "standard": "10 CFR 430 Subpart B Appendix M1 / AHRI 210/240",
        "brand_field": "outdoor_unit_brand_name",
        "type_field": "product_type",
        "id_field": "pd_id",
        "default_limit": 200,
        "units": {
            "seer2_btu_wh": "Btu/(W·h)",
            "eer2_btu_wh": "Btu/(W·h)",
            "hspf2_btu_wh": "Btu/(W·h)",
            "cooling_capacity_btu_h": "Btu/h",
            "heating_capacity_at_47_f_btu_h": "Btu/h",
            "heating_capacity_at_17_f_btu_h": "Btu/h",
            "heating_capacity_at_5_f_btu_h": "Btu/h",
            "cop_at_5_f": "1",
        },
        "footnotes": [
            "SEER2, EER2, and HSPF2 reported in Btu/(W·h) per DOE 10 CFR 430 Subpart B Appendix M1 / AHRI 210/240.",
            "Cooling and heating capacities reported in Btu/h; COP at 5 °F is dimensionless (W/W).",
            "Blank or omitted JSON keys represent uncertified or non-applicable rating points (e.g., non-cold-climate units omit 5 °F fields).",
        ],
    },
    "furnace": {
        "dataset_id": "i97v-e8au",
        "title": "ENERGY STAR Certified Furnaces",
        "target_design": "mep.hvac.furnace",
        "standard": "10 CFR 430 Subpart B Appendix N / ASHRAE 103",
        "brand_field": "brand_name",
        "type_field": "fuel_type",
        "id_field": "pd_id",
        "default_limit": 5000,
        "units": {
            "efficiency_afue": "%",
        },
        "footnotes": [
            "Efficiency (AFUE) reported in percent (%) per DOE 10 CFR 430 Subpart B Appendix N / ASHRAE 103.",
            "ENERGY STAR Certified Furnaces dataset does not publish rated Btu/h heating output capacity; heatingCapacity is honestly omitted or marked unknown unless supplemented by archived manufacturer datasheets.",
        ],
    },
    "water-heater": {
        "dataset_id": "pbpq-swnu",
        "title": "ENERGY STAR Certified Water Heaters",
        "target_design": "mep.plumbing.water-heater",
        "standard": "10 CFR 430 Subpart B Appendix E",
        "brand_field": "brand_name",
        "type_field": "type",
        "id_field": "pd_id",
        "default_limit": 5000,
        "units": {
            "uniform_energy_factor_uef": "1",
            "first_hour_rating_gallons": "gal/h",
            "storage_volume_gallons": "gal",
            "maximum_gallons_per_minute": "gpm",
            "minimum_gallons_per_minute": "gpm",
            "input_rate_for_gas_thousand_btu_per_hour": "Btu/h",
            "electric_input_kw": "kW",
            "recovery_efficiency": "%",
            "tank_height_inches": "in",
            "tank_diameter_inches": "in",
            "water_heater_height_inches": "in",
            "water_heater_width_inches": "in",
            "water_heater_depth_inches": "in",
            "sound_pressure_level": "dB",
        },
        "footnotes": [
            "Uniform Energy Factor (UEF), First Hour Rating (gal/h), and Storage Volume (gal) tested per DOE 10 CFR 430 Subpart B Appendix E.",
            "Note: Socrata field 'input_rate_for_gas_thousand_btu_per_hour' stores raw Btu/hr values (e.g. '199000' for a 199,000 Btu/h tankless unit), matching the Socrata column title 'Max. Input Rate for Gas Products (Btu/hr)'.",
            "Mixed residential equipment types (Hybrid/Electric Heat Pump, Gas Tankless, Gas Storage, Residential-duty Commercial, Solar) are retained verbatim in Silver for deterministic scope routing.",
        ],
    },
    "boiler": {
        "dataset_id": "6rww-hpns",
        "title": "ENERGY STAR Certified Boilers",
        "target_design": "mep.hvac.furnace",
        "standard": "10 CFR 430 Subpart B Appendix N / ASHRAE 103",
        "brand_field": "brand_name",
        "type_field": "fuel_type",
        "id_field": "pd_id",
        "default_limit": 2000,
        "units": {
            "efficiency_afue": "%",
        },
        "footnotes": [
            "Efficiency (AFUE) reported in percent (%) per DOE 10 CFR 430 Subpart B Appendix N.",
        ],
    },
    "light-commercial-hvac": {
        "dataset_id": "e4mh-a2u3",
        "title": "ENERGY STAR Certified Light Commercial HVAC",
        "target_design": "mep.hvac.heat-pump",
        "standard": "AHRI 340/360 / AHRI 210/240",
        "brand_field": "brand_name",
        "type_field": "type",
        "id_field": "pd_id",
        "default_limit": 500,
        "units": {
            "cooling_capacity_kbtu_h": "kBtu/h",
            "heating_capacity_at_47f_kbtu_h": "kBtu/h",
            "heating_capacity_at_17f_kbtu_h": "kBtu/h",
            "heating_capacity_at_5f_kbtu_h": "kBtu/h",
            "seer2_rating_btu_wh": "Btu/(W·h)",
            "eer2_rating_btu_wh": "Btu/(W·h)",
            "hspf2_rating_btu_wh": "Btu/(W·h)",
            "cop_rating": "1",
            "cop_rating_at_17_f": "1",
            "cop_rating_at_5_f": "1",
        },
        "footnotes": [
            "Light commercial HVAC capacities reported in kBtu/h; efficiency ratios in Btu/(W·h) or dimensionless COP.",
        ],
    },
}

REFRIGERANT_MATERIAL_MAP: dict[str, tuple[str, str]] = {
    "r-454b": ("r-454b", "material.refrigerant-r454b"),
    "r454b": ("r-454b", "material.refrigerant-r454b"),
    "r-32": ("r-32", "material.refrigerant-r32"),
    "r32": ("r-32", "material.refrigerant-r32"),
    "r-410a": ("r-410a", "material.refrigerant-r410a"),
    "r410a": ("r-410a", "material.refrigerant-r410a"),
    "r-134a": ("r-134a", "material.refrigerant-r134a"),
    "r134a": ("r-134a", "material.refrigerant-r134a"),
    "r-744 (co2)": ("r-744", "material.refrigerant-r744"),
    "r-744": ("r-744", "material.refrigerant-r744"),
    "co2": ("r-744", "material.refrigerant-r744"),
}


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return re.sub(r"-{2,}", "-", cleaned)


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\xa0", " ")).strip()


def _normalize_source_id(source_id: str) -> str:
    sid = source_id.strip()
    return sid if sid.startswith("source.") else f"source.{sid}"


def _locate_source_yaml(data_dir: Path, source_id: str) -> tuple[Path, dict[str, Any]]:
    norm_id = _normalize_source_id(source_id)
    rel_parts = norm_id.removeprefix("source.").split(".")
    direct = data_dir / "sources" / Path(*rel_parts[:-1]) / f"{rel_parts[-1]}.yaml"
    candidates = [direct] if direct.is_file() else list((data_dir / "sources").rglob("*.yaml"))
    for path in candidates:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            continue
        if doc.get("id") == norm_id:
            return path, doc
        for ent in doc.get("entities") or ():
            if isinstance(ent, dict) and ent.get("id") == norm_id:
                return path, ent
    raise FileNotFoundError(f"Archived Bronze source '{norm_id}' not found under {data_dir / 'sources'}")


def _http_get_bytes(
    url: str,
    *,
    delay: float = DEFAULT_DELAY_SECONDS,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    retries: int = DEFAULT_RETRIES,
) -> tuple[bytes, str]:
    wait_s = max(MIN_DELAY_SECONDS, float(delay))
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, */*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    last_exc: Exception | None = None
    for attempt in range(1, max(1, int(retries)) + 1):
        if attempt > 1:
            time.sleep(min(16.0, wait_s * (2 ** (attempt - 1))))
        req = Request(url, headers=headers, method="GET")
        try:
            with urlopen(req, timeout=float(timeout)) as resp:
                data = resp.read(MAX_ASSET_BYTES + 1)
                if not data or len(data) > MAX_ASSET_BYTES:
                    raise ValueError(f"Response size {len(data)} violates 1..{MAX_ASSET_BYTES} bytes")
                return data, resp.geturl()
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            last_exc = exc
            if isinstance(exc, HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                raise
            if isinstance(exc, ValueError):
                raise
    assert last_exc is not None
    raise last_exc


def _soql_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def fetch_channel(
    *,
    channel: str,
    out_dir: Path,
    brand: str | None = None,
    where: str | None = None,
    limit: int | None = None,
    offset: int = 0,
    delay: float = DEFAULT_DELAY_SECONDS,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    retries: int = DEFAULT_RETRIES,
) -> dict[str, Any]:
    """Politely fetch a public ENERGY STAR Socrata JSON slice (<= 32 MiB) ready for import-source."""
    if channel not in CHANNELS:
        raise ValueError(f"Unsupported channel '{channel}'; expected one of {', '.join(CHANNELS)}")
    cfg = CHANNELS[channel]
    ds_id = cfg["dataset_id"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    clauses: list[str] = []
    if brand:
        clauses.append(f"{cfg['brand_field']}={_soql_quote(brand)}")
    if where:
        clauses.append(f"({where})")

    eff_limit = int(limit) if limit is not None else int(cfg["default_limit"])
    params: dict[str, Any] = {
        "$limit": eff_limit,
        "$offset": int(offset),
        "$order": f"{cfg['id_field']} ASC",
    }
    if clauses:
        params["$where"] = " AND ".join(clauses)

    url = f"{SOCRATA_BASE}/resource/{ds_id}.json?{urlencode(params)}"
    payload, final_url = _http_get_bytes(url, delay=delay, timeout=timeout, retries=retries)
    rows = json.loads(payload.decode("utf-8"))
    if not isinstance(rows, list):
        raise ValueError(f"Expected JSON list from Socrata endpoint {final_url}, got {type(rows).__name__}")

    today = datetime.now(UTC).strftime("%Y-%m-%d")
    brand_part = f"-{_slugify(brand)}" if brand else "-full"
    off_part = f"-off{offset}" if offset else ""
    out_file = out_dir / f"energystar_{channel.replace('-', '_')}{brand_part.replace('-', '_')}{off_part}_{today}.json"
    out_file.write_bytes(payload)

    digest = hashlib.sha256(payload).hexdigest()
    slug = f"energystar.{channel}{brand_part}{off_part}-{today}"
    title_suffix = f" — {brand}" if brand else " (Full Federal Directory)"
    return {
        "channel": channel,
        "dataset_id": ds_id,
        "url": final_url,
        "file": str(out_file),
        "bytes": len(payload),
        "sha256": digest,
        "row_count": len(rows),
        "suggested_id": slug,
        "issuer": ENERGY_STAR_ISSUER,
        "title": f"{cfg['title']}{title_suffix}",
        "revision": today,
    }


def _load_bronze_json_rows(
    data_dir: Path,
    assets_dir: Path,
    source_id: str,
) -> tuple[dict[str, Any], Path, str, list[dict[str, Any]]]:
    _, src_node = _locate_source_yaml(data_dir, source_id)
    meta = src_node["source"]
    bpath = asset_path(assets_dir, meta["sha256"], meta["mediaType"])
    if not bpath.is_file():
        raise FileNotFoundError(f"Archived Bronze blob missing: {bpath}")
    payload = bpath.read_bytes()
    actual_sha = hashlib.sha256(payload).hexdigest()
    if actual_sha != meta["sha256"]:
        raise ValueError(f"Bronze SHA-256 mismatch for {src_node['id']}: {actual_sha} != {meta['sha256']}")
    parsed = json.loads(payload.decode("utf-8"))
    if not isinstance(parsed, list):
        raise ValueError(f"Archived Bronze JSON '{src_node['id']}' must be a list of records")
    return src_node, bpath, actual_sha, parsed


def _map_refrigerant(raw_ref: str) -> tuple[str, str]:
    key = _clean_text(raw_ref).lower()
    if not key:
        return "", ""
    if key in REFRIGERANT_MATERIAL_MAP:
        return REFRIGERANT_MATERIAL_MAP[key]
    return _slugify(key), ""


def _build_display_name(brand: str, model_number: str, extra: str = "") -> str:
    b = _clean_text(brand)
    m = _clean_text(model_number)
    e = _clean_text(extra)
    base = m if (b and m.lower().startswith(b.lower())) else (f"{b} {m}".strip() if (b or m) else "Certified Unit")
    if e and e.lower() not in base.lower():
        return f"{base} / {e}"
    return base


def _build_row_context(channel: str, raw: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    cfg = CHANNELS[channel]
    pd_id = _clean_text(raw.get("pd_id"))
    partner = _clean_text(raw.get("energy_star_partner"))
    brand = _clean_text(raw.get(cfg["brand_field"]))
    model_num = _clean_text(raw.get("model_number"))
    markets = _clean_text(raw.get("markets"))
    is_us_market = "united states" in markets.lower() if markets else True
    row_footnotes: list[str] = []

    ctx: dict[str, Any] = {
        "channel": channel,
        "pd_id_slug": _slugify(pd_id) if pd_id else "",
        "energy_star_partner": partner,
        "brand": brand,
        "brand_slug": _slugify(brand),
        "model_number": model_num,
        "markets": markets,
        "is_us_market": is_us_market,
    }

    if channel == "heat-pump":
        ptype = _clean_text(raw.get("product_type"))
        indoor = _clean_text(raw.get("indoor_unit_model_number"))
        series = _clean_text(raw.get("series_name"))
        cold = _clean_text(raw.get("cold_climate"))
        staging = _clean_text(raw.get("compressor_staging"))
        ref_raw = _clean_text(raw.get("refrigerant_type"))
        ref_gwp = _clean_text(raw.get("refrigerant_with_gwp"))
        ref_slug, ref_mat = _map_refrigerant(ref_raw)
        ahri = _clean_text(raw.get("ahri_reference_number"))

        pt_low = ptype.lower()
        if "mini" in pt_low or "multi" in pt_low:
            cfg_class = "mini-multi-split"
        elif "single package" in pt_low or "packaged" in pt_low:
            cfg_class = "single-package"
        elif "split" in pt_low:
            cfg_class = "split-system"
        else:
            cfg_class = _slugify(ptype) or "other"

        ctx.update({
            "series_name": series,
            "indoor_unit_model_number": indoor,
            "display_name": _build_display_name(brand, model_num, indoor),
            "product_type": ptype,
            "configuration_class": cfg_class,
            "cold_climate": cold,
            "compressor_staging": staging,
            "refrigerant_type": ref_raw,
            "refrigerant_slug": ref_slug,
            "refrigerant_material_id": ref_mat,
            "refrigerant_role": f"factory refrigerant working fluid ({ref_gwp or ref_raw})" if ref_raw else "",
            "ahri_reference_number": ahri,
            "cooling_conditions": (
                f"DOE 10 CFR 430 Appendix M1 / AHRI 210/240 rated cooling ({ptype or 'Heat Pump'}; "
                f"Outdoor: {model_num}; Indoor: {indoor or 'N/A'}; Refrigerant: {ref_raw or 'N/A'})"
            ),
            "heating_47f_conditions": (
                f"AHRI 210/240 full-load heating at 47 °F outdoor ambient (Staging: {staging or 'N/A'}; Cold Climate: {cold or 'N/A'})"
            ),
            "heating_5f_conditions": (
                f"AHRI 210/240 cold-climate heating capacity at 5 °F outdoor ambient (Cold Climate: {cold or 'N/A'})"
            ),
            "cop_5f_conditions": (
                f"AHRI 210/240 low-ambient heating COP at 5 °F outdoor temperature (Cold Climate: {cold or 'N/A'})"
            ),
        })

    elif channel == "furnace":
        model_name = _clean_text(raw.get("model_name"))
        fuel = _clean_text(raw.get("fuel_type"))
        region = _clean_text(raw.get("furnace_is_energy_star_certified_in"))
        two_way = _clean_text(raw.get("capable_of_two_way_communication"))
        dhw = _clean_text(raw.get("can_integrate_hot_water_heating"))

        f_low = fuel.lower()
        if "oil" in f_low:
            fuel_class = "oil"
        elif "natural gas" in f_low and "propane" in f_low:
            fuel_class = "natural-gas-propane"
        elif "natural gas" in f_low:
            fuel_class = "natural-gas"
        elif "propane" in f_low:
            fuel_class = "propane"
        else:
            fuel_class = _slugify(fuel) or "other"

        ctx.update({
            "model_name": model_name,
            "display_name": _build_display_name(brand, model_num or model_name),
            "fuel_type": fuel,
            "fuel_class": fuel_class,
            "certification_region": region,
            "capable_of_two_way_communication": two_way,
            "can_integrate_hot_water_heating": dhw,
            "afue_conditions": (
                f"DOE 10 CFR 430 Appendix N / ASHRAE 103 AFUE (Fuel: {fuel or 'N/A'}; "
                f"ENERGY STAR Region: {region or 'All'})"
            ),
        })

    elif channel == "water-heater":
        model_name = _clean_text(raw.get("model_name"))
        eq_type = _clean_text(raw.get("type"))
        hp_type = _clean_text(raw.get("heat_pump_type"))
        fuel = _clean_text(raw.get("fuel"))
        vent = _clean_text(raw.get("vent_type"))
        draw = _clean_text(raw.get("draw_pattern"))
        ref_raw = _clean_text(raw.get("refrigerant_type"))
        ref_gwp = _clean_text(raw.get("refrigerant_with_gwp"))
        ref_slug, ref_mat = _map_refrigerant(ref_raw)

        t_low = eq_type.lower()
        if "heat pump" in t_low:
            eq_class = "hpwh"
        elif "tankless" in t_low:
            eq_class = "gas-tankless"
        elif "residential-duty commercial" in t_low or "commercial" in t_low:
            eq_class = "residential-duty-commercial"
        elif "gas storage" in t_low:
            eq_class = "gas-storage"
        elif "solar" in t_low:
            eq_class = "solar"
        else:
            eq_class = _slugify(eq_type) or "other"

        ctx.update({
            "model_name": model_name,
            "display_name": _build_display_name(brand, model_num or model_name),
            "equipment_type": eq_type,
            "equipment_class": eq_class,
            "heat_pump_type": hp_type,
            "fuel_type": fuel,
            "vent_type": vent or ("Unvented Electric" if eq_class == "hpwh" else ""),
            "draw_pattern": draw,
            "refrigerant_type": ref_raw,
            "refrigerant_slug": ref_slug,
            "refrigerant_material_id": ref_mat,
            "refrigerant_role": f"HPWH refrigerant working fluid ({ref_gwp or ref_raw})" if ref_raw else "",
            "uef_conditions": (
                f"DOE 10 CFR 430 Appendix E UEF ({eq_type or 'Water Heater'}; Fuel: {fuel or 'N/A'}; "
                f"Draw Pattern: {draw or 'N/A'})"
            ),
            "fhr_conditions": (
                f"DOE 10 CFR 430 Appendix E First Hour Rating (Draw Pattern: {draw or 'N/A'})"
            ),
            "storage_conditions": (
                f"Rated internal tank storage volume per DOE 10 CFR 430 Appendix E ({eq_type or 'Water Heater'})"
            ),
            "heating_input_conditions": (
                f"Rated maximum burner/element thermal input ({eq_type or 'Water Heater'}; Fuel: {fuel or 'N/A'})"
            ),
        })

    else:
        model_name = _clean_text(raw.get("model_name"))
        ctx.update({
            "model_name": model_name,
            "display_name": _build_display_name(brand, model_num or model_name),
            "equipment_type": _clean_text(raw.get(cfg["type_field"])),
        })

    return ctx, row_footnotes


def summarize_bronze(
    *,
    data_dir: Path,
    assets_dir: Path,
    channel: str,
    source_ids: list[str],
) -> dict[str, Any]:
    """Compute exact brand/type/fuel/refrigerant denominator stats from archived Bronze JSON(s)."""
    if channel not in CHANNELS:
        raise ValueError(f"Unsupported channel '{channel}'; expected one of {', '.join(CHANNELS)}")
    cfg = CHANNELS[channel]
    all_rows: list[dict[str, Any]] = []
    sources_info: list[dict[str, Any]] = []
    for sid in source_ids:
        src_node, _, sha, rows = _load_bronze_json_rows(data_dir, assets_dir, sid)
        sources_info.append({"source_id": src_node["id"], "sha256": sha, "rows": len(rows)})
        all_rows.extend(rows)

    by_brand = Counter(_clean_text(r.get(cfg["brand_field"])) for r in all_rows)
    by_type = Counter(_clean_text(r.get(cfg["type_field"])) for r in all_rows)
    out: dict[str, Any] = {
        "channel": channel,
        "dataset_id": cfg["dataset_id"],
        "standard": cfg["standard"],
        "sources": sources_info,
        "total_rows": len(all_rows),
        "distinct_brands": len([b for b in by_brand if b]),
        "by_type": dict(by_type.most_common()),
        "top_brands": by_brand.most_common(25),
    }
    if any("refrigerant_type" in r for r in all_rows):
        by_ref = Counter(_clean_text(r.get("refrigerant_type")) or "None" for r in all_rows)
        out["by_refrigerant"] = dict(by_ref.most_common())
    return out


def extract_silver_from_bronze(
    *,
    data_dir: Path,
    assets_dir: Path,
    channel: str,
    source_ids: list[str],
    batch_id: str,
    out_silver_dir: Path,
    brands: list[str] | None = None,
    partner: str | None = None,
    series: str | None = None,
) -> dict[str, Any]:
    """Losslessly extract Silver manifest.json + records.jsonl from archived ENERGY STAR Bronze JSON(s)."""
    if channel not in CHANNELS:
        raise ValueError(f"Unsupported channel '{channel}'; expected one of {', '.join(CHANNELS)}")
    cfg = CHANNELS[channel]
    data_dir = Path(data_dir)
    assets_dir = Path(assets_dir)
    out_silver_dir = Path(out_silver_dir)
    out_silver_dir.mkdir(parents=True, exist_ok=True)

    brand_targets = {b.strip().lower() for b in (brands or []) if b.strip()}
    partner_target = partner.strip().lower() if partner else None
    series_target = series.strip().lower() if series else None

    loaded_sources: list[tuple[dict[str, Any], Path, str, list[dict[str, Any]]]] = []
    all_columns_order: list[str] = []
    seen_cols: set[str] = set()
    dir_total_rows = 0
    dir_by_type = Counter()
    dir_brands: set[str] = set()

    for sid in source_ids:
        src_node, bpath, sha, rows = _load_bronze_json_rows(data_dir, assets_dir, sid)
        loaded_sources.append((src_node, bpath, sha, rows))
        dir_total_rows += len(rows)
        for r in rows:
            if not isinstance(r, dict):
                continue
            b_val = _clean_text(r.get(cfg["brand_field"]))
            if b_val:
                dir_brands.add(b_val)
            dir_by_type[_clean_text(r.get(cfg["type_field"]))] += 1
            for k in r.keys():
                if not str(k).startswith(":") and k not in seen_cols:
                    seen_cols.add(k)
                    all_columns_order.append(str(k))

    silver_records: list[dict[str, Any]] = []
    manifest_sources: list[dict[str, Any]] = []
    sel_by_type = Counter()
    sel_by_ref = Counter()
    sel_brands: set[str] = set()

    for src_node, bpath, sha, rows in loaded_sources:
        norm_sid = src_node["id"]
        meta = src_node["source"]
        src_kept = 0
        for idx, rec in enumerate(rows, start=1):
            if not isinstance(rec, dict):
                continue
            if brand_targets and _clean_text(rec.get(cfg["brand_field"])).lower() not in brand_targets:
                continue
            if partner_target and _clean_text(rec.get("energy_star_partner")).lower() != partner_target:
                continue
            if series_target and _clean_text(rec.get("series_name")).lower() != series_target:
                continue

            # Preserve 100% of raw JSON string values verbatim (Hop 3 safe)
            raw_map: dict[str, str] = {}
            for col in all_columns_order:
                val = rec.get(col)
                if val is None:
                    raw_map[col] = ""
                elif isinstance(val, str):
                    raw_map[col] = val
                else:
                    raw_map[col] = str(val)

            ctx, row_footnotes = _build_row_context(channel, raw_map)
            sel_by_type[_clean_text(raw_map.get(cfg["type_field"]))] += 1
            if ctx.get("brand"):
                sel_brands.add(ctx["brand"])
            if "refrigerant_type" in raw_map:
                sel_by_ref[_clean_text(raw_map.get("refrigerant_type")) or "None"] += 1

            silver_records.append({
                "source_id": norm_sid,
                "source_sha256": sha,
                "source_row": idx,
                "raw": raw_map,
                "context": ctx,
                "footnotes": row_footnotes,
            })
            src_kept += 1

        try:
            rel_asset = bpath.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            rel_asset = bpath.as_posix()

        manifest_sources.append({
            "source_id": norm_sid,
            "origin": meta["origin"],
            "media_type": meta["mediaType"],
            "sha256": sha,
            "asset_path": rel_asset,
            "row_count": src_kept,
        })

    if not silver_records:
        raise ValueError(
            f"No {channel} rows matched filters brands={brands!r}, partner={partner!r}, series={series!r}"
        )

    units = {col: unit for col, unit in cfg["units"].items() if col in all_columns_order}
    denominator: dict[str, Any] = {
        "registry": f"{cfg['title']} (data.energystar.gov / {cfg['dataset_id']})",
        "governing_standard": cfg["standard"],
        "as_of": str(loaded_sources[0][0].get("revision") or datetime.now(UTC).strftime("%Y-%m-%d")),
        "bronze_source_ids": [s["source_id"] for s in manifest_sources],
        "bronze_total_rows": dir_total_rows,
        "bronze_distinct_brands": len(dir_brands),
        "bronze_by_type": dict(dir_by_type.most_common()),
        "target_brands": sorted(sel_brands),
        "extracted_rows": len(silver_records),
        "extracted_by_type": dict(sel_by_type.most_common()),
        "total_certified_skus_in_scope": len(silver_records),
    }
    if sel_by_ref:
        denominator["extracted_by_refrigerant"] = dict(sel_by_ref.most_common())

    manifest = {
        "batch_id": batch_id,
        "created_at": datetime.now(UTC).isoformat(),
        "adapter": "ingestion/adapters/doe_ccms.py",
        "sources": manifest_sources,
        "columns": all_columns_order,
        "units": units,
        "footnotes": list(cfg["footnotes"]),
        "denominator": denominator,
    }

    (out_silver_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    with (out_silver_dir / "records.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for rec in silver_records:
            handle.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {
        "batch_id": batch_id,
        "channel": channel,
        "silver_dir": str(out_silver_dir),
        "silver_rows": len(silver_records),
        "columns_count": len(all_columns_order),
        "denominator": denominator,
    }


def _parse_csv_arg(value: str | None) -> list[str]:
    if not value:
        return []
    return [tok.strip() for tok in value.split(",") if tok.strip()]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Polite Bronze capture and lossless Silver extractor for Federal ENERGY STAR / DOE 10 CFR 430 HVAC & Water Heating data."
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="Politely fetch a public ENERGY STAR Socrata JSON slice (<= 32 MiB).")
    f.add_argument("--channel", choices=sorted(CHANNELS), required=True)
    f.add_argument("--out-dir", type=Path, required=True)
    f.add_argument("--brand", default=None, help="Exact Socrata brand string (e.g., 'Carrier', 'Rheem', 'Mitsubishi Electric').")
    f.add_argument("--where", default=None, help="Optional additional SoQL $where predicate.")
    f.add_argument("--limit", type=int, default=None)
    f.add_argument("--offset", type=int, default=0)
    f.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS)

    s = sub.add_parser("summary", help="Summarize brand/type/refrigerant denominators from archived Bronze JSON(s).")
    s.add_argument("--channel", choices=sorted(CHANNELS), required=True)
    s.add_argument("--data", type=Path, default=REPO_ROOT / "data")
    s.add_argument("--assets", type=Path, default=REPO_ROOT / ".materials")
    s.add_argument("--source", required=True, action="append", help="Archived Bronze source ID (repeatable or comma-separated).")

    e = sub.add_parser("extract", help="Losslessly extract Silver manifest.json + records.jsonl from archived Bronze JSON(s).")
    e.add_argument("--channel", choices=sorted(CHANNELS), required=True)
    e.add_argument("--data", type=Path, default=REPO_ROOT / "data")
    e.add_argument("--assets", type=Path, default=REPO_ROOT / ".materials")
    e.add_argument("--source", required=True, action="append", help="Archived Bronze source ID (repeatable or comma-separated).")
    e.add_argument("--batch-id", required=True)
    e.add_argument("--brands", default=None, help="Optional comma-separated brand filter (exact case-insensitive).")
    e.add_argument("--partner", default=None, help="Optional exact ENERGY STAR Partner filter.")
    e.add_argument("--series", default=None, help="Optional exact series_name filter (heat-pump channel).")
    e.add_argument("--out-silver", type=Path, required=True)

    return p


def _flatten_sources(raw_sources: list[str]) -> list[str]:
    out: list[str] = []
    for item in raw_sources:
        out.extend(_parse_csv_arg(item))
    return out


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "fetch":
        res = fetch_channel(
            channel=args.channel,
            out_dir=args.out_dir,
            brand=args.brand,
            where=args.where,
            limit=args.limit,
            offset=args.offset,
            delay=args.delay,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "summary":
        res = summarize_bronze(
            data_dir=args.data,
            assets_dir=args.assets,
            channel=args.channel,
            source_ids=_flatten_sources(args.source),
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "extract":
        res = extract_silver_from_bronze(
            data_dir=args.data,
            assets_dir=args.assets,
            channel=args.channel,
            source_ids=_flatten_sources(args.source),
            batch_id=args.batch_id,
            out_silver_dir=args.out_silver,
            brands=_parse_csv_arg(args.brands),
            partner=args.partner,
            series=args.series,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
