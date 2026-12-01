"""Polite Bronze primary capture and lossless Bronze-to-Silver extractor for the CRRC Rated Roof Products Directory.

Primary unauthenticated endpoint:
  https://portal.coolroofs.org/directory/roof/download
  (linked publicly from https://coolroofs.org/directory/roof)

Design invariants (docs/catalog-ingestion-workflow.md):
- Polite HTTP capture (`>= 1.0 s` delay, descriptive User-Agent, <= MAX_ASSET_BYTES).
- `extract` reads ONLY from archived Bronze sources under `data/sources/` + `.materials/blobs/`.
- Preserves 100% of raw CRRC CSV columns verbatim in Silver `records.jsonl["raw"]`
  (never stripping `*` Rapid Rating markers, converting units, or dropping out-of-scope roof types).
- Captures CRRC preamble/footnote rows (daily export notice & Rapid Ratings footnote) in
  `manifest.json["footnotes"]` and per-row `footnotes` when Rapid Rating `*` values appear.
- Emits normalized `context` fields for conservative `quarantineRules` filtering and deterministic
  material/condition derivation in declarative `ingestion/mappings/*.yaml` specs.
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import UTC, datetime
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from building_materials.model import MAX_ASSET_BYTES
from building_materials.sources import asset_path

CRRC_ROOF_DOWNLOAD_URL = "https://portal.coolroofs.org/directory/roof/download"
CRRC_ROOF_DIRECTORY_URL = "https://coolroofs.org/directory/roof"
CRRC_ISSUER = "Cool Roof Rating Council (CRRC)"

USER_AGENT = (
    "BuildingMaterialsGraph/2.0 "
    "(CRRC-Roof-Directory-Ingestion; polite-rate-limited-capture)"
)

MIN_DELAY_SECONDS = 1.0
DEFAULT_DELAY_SECONDS = 1.5
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_RETRIES = 3

# Dimensionless units for CRRC optical/radiative metrics (ANSI/CRRC S100 / ASTM E1980)
CRRC_COLUMN_UNITS: dict[str, str] = {
    "Initial Solar Reflectance": "1",
    "3 Year Solar Reflectance": "1",
    "Initial Thermal Emittance": "1",
    "3 Year Thermal Emittance": "1",
    "Initial SRI": "1",
    "3 Year SRI": "1",
}

POLYMER_FAMILY_MAP: dict[str, str] = {
    "TPO": "tpo",
    "EPDM": "epdm",
    "PVC": "pvc",
    "KEE": "pvc-kee",
    "KEE-PVC Sheets": "pvc-kee",
    "Hypalon": "cspe",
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


def _parse_crrc_csv_bytes(payload: bytes) -> tuple[list[str], list[str], list[tuple[int, dict[str, str]]]]:
    """Parse raw CRRC CSV bytes into (headers, preamble_footnotes, [(csv_line_num, raw_dict)]).

    Preserves every data cell verbatim without modifying whitespace/asterisks inside values,
    while separating CRRC's non-data preamble note rows (row 2 export notice, row 3 Rapid Rating footnote).
    """
    text = payload.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        headers = next(reader)
    except StopIteration as exc:
        raise ValueError("CRRC CSV payload is empty") from exc

    footnotes: list[str] = []
    data_rows: list[tuple[int, dict[str, str]]] = []

    for line_num, row in enumerate(reader, start=2):
        if not row or not any(cell.strip() for cell in row):
            continue
        # CRRC includes 2 informational preamble rows where only column 0 is populated
        if row[0].strip() and all(cell == "" for cell in row[1:]):
            footnotes.append(row[0].strip())
            continue
        # Pad or preserve exact header alignment
        padded = list(row) + [""] * max(0, len(headers) - len(row))
        raw_dict = {headers[i]: padded[i] for i in range(len(headers))}
        data_rows.append((line_num, raw_dict))

    return headers, footnotes, data_rows


def _build_display_name(brand: str, model: str, color: str) -> str:
    b = _clean_text(brand)
    m = _clean_text(model)
    c = _clean_text(color)
    if b and m:
        if m.lower().startswith(b.lower()):
            base = m
        else:
            base = f"{b} {m}"
    else:
        base = m or b or "Rated Roof Product"
    if c and c.lower() not in base.lower():
        return f"{base} — {c}"
    return base


def _build_row_context(raw: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    """Derive normalized Silver context fields without altering raw values."""
    crrc_id = _clean_text(raw.get("CRRC Product ID"))
    mfr = _clean_text(raw.get("Manufacturer"))
    brand = _clean_text(raw.get("Brand"))
    model = _clean_text(raw.get("Model"))
    primary_type = _clean_text(raw.get("Primary Product Type"))
    secondary_type = _clean_text(raw.get("Secondary Product Type"))
    color = _clean_text(raw.get("Color"))
    slope = _clean_text(raw.get("Slope"))
    init_sr = _clean_text(raw.get("Initial Solar Reflectance"))
    aged_sr = _clean_text(raw.get("3 Year Solar Reflectance"))
    init_te = _clean_text(raw.get("Initial Thermal Emittance"))
    aged_te = _clean_text(raw.get("3 Year Thermal Emittance"))
    aged_sri = _clean_text(raw.get("3 Year SRI"))

    is_rapid = any("*" in v for v in (aged_sr, aged_te, aged_sri))
    if not aged_sri:
        aged_rating_type = "pending"
    elif is_rapid:
        aged_rating_type = "rapid-rating-simulated"
    else:
        aged_rating_type = "measured-3yr"

    row_footnotes: list[str] = []
    if is_rapid:
        row_footnotes.append(
            "*CRRC Rapid Ratings: interim laboratory-aged simulated values pending 3-year outdoor weathering."
        )

    polymer_family = POLYMER_FAMILY_MAP.get(secondary_type, _slugify(secondary_type) if secondary_type else "other")

    init_parts = [f"Initial ASTM E1980 SRI (SR={init_sr}, TE={init_te}"]
    if color:
        init_parts.append(f"; Color: {color}")
    if slope:
        init_parts.append(f"; Slope: {slope}")
    init_parts.append("; ANSI/CRRC S100)")
    initial_sri_conditions = "".join(init_parts)

    if aged_rating_type == "measured-3yr":
        aged_sri_conditions = (
            f"3-year outdoor weathered ASTM E1980 SRI "
            f"(3-yr SR={aged_sr}, 3-yr TE={aged_te}; Color: {color or 'Unspecified'}; ANSI/CRRC S100)"
        )
    elif aged_rating_type == "rapid-rating-simulated":
        aged_sri_conditions = (
            f"CRRC Rapid Rating interim laboratory-aged SRI "
            f"(SR={aged_sr}, TE={aged_te}; Color: {color or 'Unspecified'}; ANSI/CRRC S100)"
        )
    else:
        aged_sri_conditions = "3-year aged SRI pending weathering in CRRC Rated Roof Products Directory."

    ctx: dict[str, Any] = {
        "crrc_id_slug": _slugify(crrc_id),
        "manufacturer": mfr,
        "manufacturer_slug": _slugify(mfr),
        "brand": brand,
        "model": model,
        "display_name": _build_display_name(brand, model, color),
        "primary_product_type": primary_type,
        "secondary_product_type": secondary_type,
        "polymer_family": polymer_family,
        "color": color,
        "slope": slope,
        "aged_rating_type": aged_rating_type,
        "has_rapid_rating": is_rapid,
        "initial_sri_conditions": initial_sri_conditions,
        "aged_sri_conditions": aged_sri_conditions,
    }
    return ctx, row_footnotes


def fetch_crrc_directory(
    *,
    out_dir: Path,
    url: str = CRRC_ROOF_DOWNLOAD_URL,
    delay: float = DEFAULT_DELAY_SECONDS,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    retries: int = DEFAULT_RETRIES,
) -> dict[str, Any]:
    """Politely download the public CRRC Rated Roof Products Directory CSV (<= 32 MiB) for import-source."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wait_s = max(MIN_DELAY_SECONDS, float(delay))
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/csv, text/plain, */*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    last_exc: Exception | None = None
    payload: bytes | None = None
    final_url = url
    resp_headers: dict[str, str] = {}

    for attempt in range(1, max(1, int(retries)) + 1):
        if attempt > 1:
            time.sleep(min(16.0, wait_s * (2 ** (attempt - 1))))
        req = Request(url, headers=headers, method="GET")
        try:
            with urlopen(req, timeout=float(timeout)) as resp:
                data = resp.read(MAX_ASSET_BYTES + 1)
                if not data or len(data) > MAX_ASSET_BYTES:
                    raise ValueError(f"CRRC response size {len(data)} violates 1..{MAX_ASSET_BYTES} bytes")
                payload = data
                final_url = resp.geturl()
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                break
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            last_exc = exc
            if isinstance(exc, HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                raise
            if isinstance(exc, ValueError):
                raise

    if payload is None:
        assert last_exc is not None
        raise last_exc

    today = datetime.now(UTC).strftime("%Y-%m-%d")
    out_file = out_dir / f"crrc_rated_roof_products_{today}.csv"
    out_file.write_bytes(payload)

    csv_headers, footnotes, rows = _parse_crrc_csv_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    return {
        "url": final_url,
        "file": str(out_file),
        "bytes": len(payload),
        "sha256": digest,
        "suggested_id": f"crrc.rated-roof-products-directory-{today}",
        "issuer": CRRC_ISSUER,
        "title": "CRRC Rated Roof Products Directory (Full Daily CSV Export)",
        "revision": today,
        "content_disposition": resp_headers.get("content-disposition", ""),
        "columns_count": len(csv_headers),
        "footnotes_count": len(footnotes),
        "total_rows": len(rows),
    }


def summarize_bronze_directory(
    *,
    data_dir: Path,
    assets_dir: Path,
    source_id: str,
) -> dict[str, Any]:
    """Compute exact North American CRRC denominator statistics from an archived Bronze CSV."""
    _, src_node = _locate_source_yaml(data_dir, source_id)
    meta = src_node["source"]
    bpath = asset_path(assets_dir, meta["sha256"], meta["mediaType"])
    if not bpath.is_file():
        raise FileNotFoundError(f"Archived Bronze blob missing: {bpath}")

    payload = bpath.read_bytes()
    actual_sha = hashlib.sha256(payload).hexdigest()
    if actual_sha != meta["sha256"]:
        raise ValueError(f"Bronze SHA-256 mismatch for {src_node['id']}: {actual_sha} != {meta['sha256']}")

    headers, footnotes, rows = _parse_crrc_csv_bytes(payload)
    by_primary = Counter(_clean_text(r.get("Primary Product Type")) for _, r in rows)
    sp_rows = [r for _, r in rows if _clean_text(r.get("Primary Product Type")) == "Single-Ply"]
    by_sp_secondary = Counter(_clean_text(r.get("Secondary Product Type")) for r in sp_rows)
    by_sp_mfr = Counter(_clean_text(r.get("Manufacturer")) for r in sp_rows)

    return {
        "source_id": src_node["id"],
        "sha256": actual_sha,
        "revision": str(src_node.get("revision") or ""),
        "columns": headers,
        "footnotes": footnotes,
        "total_rated_products": len(rows),
        "total_manufacturers": len({_clean_text(r.get("Manufacturer")) for _, r in rows if _clean_text(r.get("Manufacturer"))}),
        "total_brands": len({_clean_text(r.get("Brand")) for _, r in rows if _clean_text(r.get("Brand"))}),
        "by_primary_product_type": dict(by_primary.most_common()),
        "single_ply_total": len(sp_rows),
        "single_ply_manufacturers": len(by_sp_mfr),
        "single_ply_by_secondary_type": dict(by_sp_secondary.most_common()),
        "top_single_ply_manufacturers": by_sp_mfr.most_common(20),
    }


def extract_silver_from_bronze(
    *,
    data_dir: Path,
    assets_dir: Path,
    source_id: str,
    batch_id: str,
    out_silver_dir: Path,
    manufacturer: str | None = None,
    brands: list[str] | None = None,
) -> dict[str, Any]:
    """Losslessly extract Silver manifest.json + records.jsonl from archived CRRC Bronze CSV.

    When `manufacturer` (exact case-insensitive match on Manufacturer column) is provided,
    ALL rows for that manufacturer across ALL Primary Product Types are extracted without
    filtering out non-Single-Ply roof types so `ingest-map` can deterministically quarantine
    out-of-scope roof types (`design-scope-mismatch`).
    """
    data_dir = Path(data_dir)
    assets_dir = Path(assets_dir)
    out_silver_dir = Path(out_silver_dir)
    out_silver_dir.mkdir(parents=True, exist_ok=True)

    _, src_node = _locate_source_yaml(data_dir, source_id)
    norm_sid = src_node["id"]
    meta = src_node["source"]
    bpath = asset_path(assets_dir, meta["sha256"], meta["mediaType"])
    if not bpath.is_file():
        raise FileNotFoundError(f"Archived Bronze blob missing: {bpath}")

    payload = bpath.read_bytes()
    actual_sha = hashlib.sha256(payload).hexdigest()
    if actual_sha != meta["sha256"]:
        raise ValueError(f"Bronze SHA-256 mismatch for {norm_sid}: {actual_sha} != {meta['sha256']}")

    headers, preamble_footnotes, all_rows = _parse_crrc_csv_bytes(payload)

    # Full-directory denominator counts
    dir_by_primary = Counter(_clean_text(r.get("Primary Product Type")) for _, r in all_rows)
    dir_sp_rows = [r for _, r in all_rows if _clean_text(r.get("Primary Product Type")) == "Single-Ply"]
    dir_by_sp_secondary = Counter(_clean_text(r.get("Secondary Product Type")) for r in dir_sp_rows)
    dir_total_mfrs = len({_clean_text(r.get("Manufacturer")) for _, r in all_rows if _clean_text(r.get("Manufacturer"))})
    dir_total_brands = len({_clean_text(r.get("Brand")) for _, r in all_rows if _clean_text(r.get("Brand"))})

    mfr_target_low = manufacturer.strip().lower() if manufacturer else None
    brand_targets_low = {b.strip().lower() for b in (brands or []) if b.strip()}

    selected_rows: list[tuple[int, dict[str, str]]] = []
    for line_num, raw in all_rows:
        if mfr_target_low is not None and _clean_text(raw.get("Manufacturer")).lower() != mfr_target_low:
            continue
        if brand_targets_low and _clean_text(raw.get("Brand")).lower() not in brand_targets_low:
            continue
        selected_rows.append((line_num, raw))

    if not selected_rows:
        raise ValueError(
            f"No CRRC rows matched filter manufacturer={manufacturer!r}, brands={brands!r} in {norm_sid}"
        )

    silver_records: list[dict[str, Any]] = []
    sel_by_primary = Counter()
    sel_sp_by_secondary = Counter()
    sel_brands: set[str] = set()
    sel_mfrs: set[str] = set()

    for line_num, raw in selected_rows:
        ctx, row_footnotes = _build_row_context(raw)
        pt = ctx["primary_product_type"]
        sel_by_primary[pt] += 1
        if pt == "Single-Ply":
            sel_sp_by_secondary[ctx["secondary_product_type"]] += 1
        if ctx["brand"]:
            sel_brands.add(ctx["brand"])
        if ctx["manufacturer"]:
            sel_mfrs.add(ctx["manufacturer"])

        silver_records.append({
            "source_id": norm_sid,
            "source_sha256": actual_sha,
            "source_row": line_num,
            "raw": raw,
            "context": ctx,
            "footnotes": row_footnotes,
        })

    try:
        rel_asset = bpath.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        rel_asset = bpath.as_posix()

    manifest_sources = [
        {
            "source_id": norm_sid,
            "origin": meta["origin"],
            "media_type": meta["mediaType"],
            "sha256": actual_sha,
            "asset_path": rel_asset,
            "row_count": len(silver_records),
        }
    ]

    units = {col: unit for col, unit in CRRC_COLUMN_UNITS.items() if col in headers}
    single_ply_in_batch = sel_by_primary.get("Single-Ply", 0)
    non_single_ply_in_batch = len(silver_records) - single_ply_in_batch

    denominator: dict[str, Any] = {
        "registry": "CRRC Rated Roof Products Directory",
        "as_of": str(src_node.get("revision") or datetime.now(UTC).strftime("%Y-%m-%d")),
        "denominator_source_id": norm_sid,
        "directory_total_products": len(all_rows),
        "directory_total_manufacturers": dir_total_mfrs,
        "directory_total_brands": dir_total_brands,
        "directory_by_primary_product_type": dict(dir_by_primary.most_common()),
        "directory_single_ply_total": len(dir_sp_rows),
        "directory_single_ply_by_secondary_type": dict(dir_by_sp_secondary.most_common()),
        "target_manufacturer": manufacturer or ", ".join(sorted(sel_mfrs)[:5]),
        "target_brands": sorted(sel_brands),
        "manufacturer_total_products": len(silver_records),
        "manufacturer_by_primary_product_type": dict(sel_by_primary.most_common()),
        "manufacturer_single_ply_products": single_ply_in_batch,
        "manufacturer_single_ply_by_secondary_type": dict(sel_sp_by_secondary.most_common()),
        "manufacturer_non_single_ply_products": non_single_ply_in_batch,
        "total_certified_skus_in_scope": single_ply_in_batch,
        "coverage_notes": (
            f"Extracted 100% ({len(silver_records)}/{len(silver_records)}) of CRRC rows for "
            f"'{manufacturer or 'all'}': {single_ply_in_batch} Single-Ply membranes + "
            f"{non_single_ply_in_batch} non-Single-Ply roof products retained in Silver for "
            f"deterministic design-scope-mismatch quarantine."
        ),
    }

    manifest = {
        "batch_id": batch_id,
        "created_at": datetime.now(UTC).isoformat(),
        "adapter": "ingestion/adapters/crrc_roofing.py",
        "sources": manifest_sources,
        "columns": headers,
        "units": units,
        "footnotes": preamble_footnotes,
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
        "silver_dir": str(out_silver_dir),
        "source_id": norm_sid,
        "silver_rows": len(silver_records),
        "single_ply_rows": single_ply_in_batch,
        "non_single_ply_rows": non_single_ply_in_batch,
        "columns_count": len(headers),
        "denominator": denominator,
    }


def _parse_csv_arg(value: str | None) -> list[str]:
    if not value:
        return []
    return [tok.strip() for tok in value.split(",") if tok.strip()]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Polite Bronze capture and lossless Silver extractor for the CRRC Rated Roof Products Directory."
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="Politely download the public CRRC Roof Directory CSV (<= 32 MiB).")
    f.add_argument("--out-dir", type=Path, required=True)
    f.add_argument("--url", default=CRRC_ROOF_DOWNLOAD_URL)
    f.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS)

    s = sub.add_parser("summary", help="Inspect full CRRC denominator counts from an archived Bronze CSV.")
    s.add_argument("--data", type=Path, default=REPO_ROOT / "data")
    s.add_argument("--assets", type=Path, default=REPO_ROOT / ".materials")
    s.add_argument("--source", required=True, help="Archived Bronze source ID (e.g. source.crrc.rated-roof-products-directory-2026-12-01).")

    e = sub.add_parser("extract", help="Losslessly extract Silver manifest.json + records.jsonl from archived CRRC Bronze CSV.")
    e.add_argument("--data", type=Path, default=REPO_ROOT / "data")
    e.add_argument("--assets", type=Path, default=REPO_ROOT / ".materials")
    e.add_argument("--source", required=True, help="Archived Bronze source ID.")
    e.add_argument("--batch-id", required=True)
    e.add_argument("--manufacturer", default=None, help="Exact CRRC Manufacturer string (case-insensitive).")
    e.add_argument("--brands", default=None, help="Optional comma-separated CRRC Brand filter.")
    e.add_argument("--out-silver", type=Path, required=True)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "fetch":
        res = fetch_crrc_directory(out_dir=args.out_dir, url=args.url, delay=args.delay)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "summary":
        res = summarize_bronze_directory(data_dir=args.data, assets_dir=args.assets, source_id=args.source)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "extract":
        res = extract_silver_from_bronze(
            data_dir=args.data,
            assets_dir=args.assets,
            source_id=args.source,
            batch_id=args.batch_id,
            out_silver_dir=args.out_silver,
            manufacturer=args.manufacturer,
            brands=_parse_csv_arg(args.brands),
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
