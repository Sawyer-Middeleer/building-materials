"""Polite Bronze primary capture and lossless Bronze-to-Silver extractor for NFRC CPD."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import http.cookiejar
import json
from pathlib import Path
import re
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

from bs4 import BeautifulSoup
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from building_materials.sources import asset_path

USER_AGENT = (
    "BuildingMaterialsGraph/2.0 "
    "(NFRC-CPD-Catalog-Pilot; polite-rate-limited-capture)"
)
NFRC_BY_MFR_URL = "https://search.nfrc.org/search/cpd/cpd_search_default_ByMfr.aspx?SearchOption=M"
NFRC_PRODUCTLINE_URL = "https://search.nfrc.org/search/cpd/cpd_search_productline.aspx"
NFRC_DETAIL_URL_TEMPLATE = "https://search.nfrc.org/search/cpd/cpd_search_detail.aspx?cpdnum={cpdnum}"
NFRC_CODE_LISTING_URL = (
    "https://cdn.ymaws.com/nfrccommunity.org/resource/resmgr/cpd-2_0info/nfrc_cpd_code_listing.pdf"
)

MIN_DELAY_SECONDS = 1.8
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_RETRIES = 3

GAP_FILL_RE = re.compile(r"Fill\s+\d+\s*:\s*([A-Z0-9]+)\b")
SERIES_PREFIX_RE = re.compile(r"^([A-Z]+-[A-Z0-9]+-\d+)-")


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return re.sub(r"-{2,}", "-", cleaned)


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value.replace("\xa0", " ")).strip()


class PoliteNfrcSession:
    """Rate-limited, cookie-preserving HTTP client with retries and exponential backoff."""

    def __init__(
        self,
        *,
        delay: float = MIN_DELAY_SECONDS,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        retries: int = DEFAULT_RETRIES,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.delay = max(MIN_DELAY_SECONDS, float(delay))
        self.timeout = float(timeout)
        self.retries = max(1, int(retries))
        self.user_agent = user_agent
        self.cookie_jar = http.cookiejar.CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.cookie_jar))
        self._last_nfrc_request: float | None = None

    def _throttle_if_nfrc(self, url: str) -> None:
        if "search.nfrc.org" not in url.lower():
            return
        if self._last_nfrc_request is not None:
            elapsed = time.monotonic() - self._last_nfrc_request
            remaining = self.delay - elapsed
            if remaining > 0:
                time.sleep(remaining)

    def request(
        self,
        url: str,
        *,
        data: dict[str, str] | None = None,
        referer: str | None = None,
    ) -> tuple[bytes, str, dict[str, str]]:
        encoded = urlencode(data).encode("utf-8") if data is not None else None
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.9",
            "Accept-Language": "en-US,en;q=0.9",
        }
        if encoded is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        if referer:
            headers["Referer"] = referer

        last_exc: Exception | None = None
        for attempt in range(1, self.retries + 1):
            self._throttle_if_nfrc(url)
            req = Request(url, data=encoded, headers=headers, method="POST" if encoded is not None else "GET")
            try:
                if "search.nfrc.org" in url.lower():
                    self._last_nfrc_request = time.monotonic()
                with self.opener.open(req, timeout=self.timeout) as resp:
                    payload = resp.read()
                    final_url = resp.geturl()
                    resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                if "generic_error.aspx" in final_url.lower():
                    raise RuntimeError(f"NFRC server redirected to error page: {final_url}")
                return payload, final_url, resp_headers
            except (HTTPError, URLError, TimeoutError, RuntimeError) as exc:
                last_exc = exc
                if isinstance(exc, HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                    raise
                if attempt < self.retries:
                    backoff = min(16.0, 2.0 ** attempt)
                    time.sleep(backoff)
        assert last_exc is not None
        raise last_exc


def _extract_asp_form_fields(html_text: str) -> dict[str, str]:
    soup = BeautifulSoup(html_text, "lxml")
    fields: dict[str, str] = {}
    for inp in soup.find_all("input"):
        name = inp.get("name")
        if not name:
            continue
        itype = (inp.get("type") or "").lower()
        if itype in {"submit", "button", "image", "reset", "file"}:
            continue
        if itype in {"checkbox", "radio"} and not inp.has_attr("checked"):
            continue
        fields[name] = inp.get("value") or ""
    return fields


def _parse_select_options(html_text: str, select_id: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html_text, "lxml")
    sel = soup.find("select", id=select_id)
    if sel is None:
        return []
    out: list[tuple[str, str]] = []
    for opt in sel.find_all("option"):
        val = (opt.get("value") or "").strip()
        label = _clean_text(opt.get_text())
        out.append((val, label))
    return out


def fetch_nfrc_pilot(
    *,
    out_dir: Path,
    mfr_id: str = "1366",
    lines: list[str] | None = None,
    max_pages_map: dict[str, int] | None = None,
    delay: float = MIN_DELAY_SECONDS,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    retries: int = DEFAULT_RETRIES,
    include_code_listing: bool = True,
) -> dict[str, Any]:
    """Politely capture NFRC CPD code listing, brand denominator exports, and SKU HTML pages."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = lines or ["ALP-A-42", "ALP-M-28"]
    max_pages_map = max_pages_map or {}

    session = PoliteNfrcSession(delay=delay, timeout=timeout, retries=retries)
    captured: list[dict[str, Any]] = []

    if include_code_listing:
        pdf_bytes, pdf_url, _ = session.request(NFRC_CODE_LISTING_URL)
        pdf_path = out_dir / "nfrc_cpd_code_listing.pdf"
        pdf_path.write_bytes(pdf_bytes)
        captured.append({
            "role": "code_listing",
            "suggested_id": "nfrc.cpd-code-listing",
            "file": str(pdf_path),
            "url": NFRC_CODE_LISTING_URL,
            "title": "NFRC Certified Products Directory (CPD) 2.0 Code Listing",
            "issuer": "National Fenestration Rating Council",
            "bytes": len(pdf_bytes),
        })

    # 1. GET ByMfr search page (establishes session cookie + captures brand directory denominator)
    bymfr_bytes, bymfr_url, _ = session.request(NFRC_BY_MFR_URL)
    bymfr_html = bymfr_bytes.decode("utf-8", errors="replace")
    bymfr_path = out_dir / "nfrc_cpd_by_mfr.html"
    bymfr_path.write_bytes(bymfr_bytes)

    mfr_options = _parse_select_options(bymfr_html, "ctl00_MainContent_ddlMfrs")
    non_zero_mfrs = [(v, l) for v, l in mfr_options if v and v != "0" and v != "-1"]
    mfr_label = next((l for v, l in non_zero_mfrs if v == mfr_id), f"Manufacturer {mfr_id}")
    captured.append({
        "role": "mfr_directory",
        "suggested_id": "nfrc.cpd-mfr-directory",
        "file": str(bymfr_path),
        "url": NFRC_BY_MFR_URL,
        "title": "NFRC CPD Manufacturer Directory Search Page",
        "issuer": "National Fenestration Rating Council",
        "total_brands": len(non_zero_mfrs),
        "bytes": len(bymfr_bytes),
    })

    # 2. Postback selecting manufacturer to populate ddlAvailProds
    fields = _extract_asp_form_fields(bymfr_html)
    fields["__EVENTTARGET"] = "ctl00$MainContent$ddlMfrs"
    fields["__EVENTARGUMENT"] = ""
    fields["ctl00$MainContent$ddlMfrs"] = mfr_id
    mfr_sel_bytes, _, _ = session.request(NFRC_BY_MFR_URL, data=fields, referer=bymfr_url)
    mfr_sel_html = mfr_sel_bytes.decode("utf-8", errors="replace")
    prod_options = [
        (v, l)
        for v, l in _parse_select_options(mfr_sel_html, "ctl00_MainContent_ddlAvailProds")
        if v and not v.lower().startswith("select")
    ]

    # 3. Export Product_Lines across every ddlAvailProds category for denominator accounting
    for prod_val, prod_label in prod_options:
        search_fields = _extract_asp_form_fields(mfr_sel_html)
        search_fields["__EVENTTARGET"] = ""
        search_fields["__EVENTARGUMENT"] = ""
        search_fields["ctl00$MainContent$ddlMfrs"] = mfr_id
        search_fields["ctl00$MainContent$ddlAvailProds"] = prod_val
        search_fields["ctl00$MainContent$btnSimple"] = "Find Product Lines"
        pl_bytes, pl_url, _ = session.request(NFRC_BY_MFR_URL, data=search_fields, referer=NFRC_BY_MFR_URL)
        pl_html = pl_bytes.decode("utf-8", errors="replace")

        export_fields = _extract_asp_form_fields(pl_html)
        export_fields["__EVENTTARGET"] = ""
        export_fields["__EVENTARGUMENT"] = ""
        export_fields["ctl00$MainContent$btnExport"] = "Export Product Line list to Excel"
        exp_bytes, _, _ = session.request(pl_url, data=export_fields, referer=pl_url)

        prod_slug = _slugify(prod_label)
        exp_path = out_dir / f"alpen_product_lines_{prod_slug}.html"
        exp_path.write_bytes(exp_bytes)
        captured.append({
            "role": "denominator_product_lines",
            "product_type": prod_label,
            "suggested_id": f"nfrc.cpd-alpen-lines-{prod_slug}",
            "file": str(exp_path),
            "url": NFRC_PRODUCTLINE_URL,
            "title": f"NFRC CPD {mfr_label} Product Lines — {prod_label}",
            "issuer": "National Fenestration Rating Council",
            "bytes": len(exp_bytes),
        })

    # 4. Capture paginated cpd_search_detail.aspx HTML pages for each requested CPD line
    for cpd_line in lines:
        detail_url = NFRC_DETAIL_URL_TEMPLATE.format(cpdnum=cpd_line)
        line_slug = _slugify(cpd_line)
        p1_bytes, _, _ = session.request(detail_url, referer=NFRC_PRODUCTLINE_URL)
        p1_html = p1_bytes.decode("utf-8", errors="replace")
        p1_path = out_dir / f"{line_slug}_p1.html"
        p1_path.write_bytes(p1_bytes)

        meta_p1 = _parse_detail_metadata(p1_html)
        declared = meta_p1["declared_products"] or 0
        total_pages = max(1, (declared + 24) // 25) if declared else 1
        max_pages = max_pages_map.get(cpd_line, total_pages)
        target_pages = min(total_pages, max_pages)

        captured.append({
            "role": "sku_detail_page",
            "cpd_line": cpd_line,
            "page": 1,
            "declared_products": declared,
            "operator_type": meta_p1["operator_type"],
            "suggested_id": f"nfrc.cpd-{line_slug}-p1",
            "file": str(p1_path),
            "url": detail_url,
            "title": f"NFRC CPD Detail {cpd_line} ({meta_p1['series_name']}) Page 1",
            "issuer": "National Fenestration Rating Council",
            "bytes": len(p1_bytes),
        })

        cur_html = p1_html
        for page_idx in range(2, target_pages + 1):
            page_fields = _extract_asp_form_fields(cur_html)
            page_fields["__EVENTTARGET"] = "ctl00$MainContent$gvResults"
            page_fields["__EVENTARGUMENT"] = f"Page${page_idx}"
            pk_bytes, _, _ = session.request(detail_url, data=page_fields, referer=detail_url)
            cur_html = pk_bytes.decode("utf-8", errors="replace")
            pk_path = out_dir / f"{line_slug}_p{page_idx}.html"
            pk_path.write_bytes(pk_bytes)
            captured.append({
                "role": "sku_detail_page",
                "cpd_line": cpd_line,
                "page": page_idx,
                "declared_products": declared,
                "operator_type": meta_p1["operator_type"],
                "suggested_id": f"nfrc.cpd-{line_slug}-p{page_idx}",
                "file": str(pk_path),
                "url": detail_url,
                "title": f"NFRC CPD Detail {cpd_line} ({meta_p1['series_name']}) Page {page_idx}",
                "issuer": "National Fenestration Rating Council",
                "bytes": len(pk_bytes),
            })

    index = {
        "captured_at": datetime.now(UTC).isoformat(),
        "mfr_id": mfr_id,
        "mfr_label": mfr_label,
        "total_brands": len(non_zero_mfrs),
        "product_types_count": len(prod_options),
        "artifacts": captured,
    }
    (out_dir / "capture_index.json").write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return index


def _parse_detail_metadata(html_text: str) -> dict[str, Any]:
    soup = BeautifulSoup(html_text, "lxml")

    def text_of(el_id: str) -> str:
        el = soup.find(id=el_id)
        return _clean_text(el.get_text()) if el else ""

    prods_raw = text_of("ctl00_MainContent_prodsCount")
    prods_match = re.search(r"\d+", prods_raw)
    declared_products = int(prods_match.group(0)) if prods_match else None

    # Active pager span inside gvResults nested table
    page_index = 1
    gv = soup.find(id="ctl00_MainContent_gvResults")
    if gv is not None:
        for tr in gv.find_all("tr", recursive=False) or gv.find_all("tr"):
            nested = tr.find("table")
            if nested is not None:
                for span in nested.find_all("span"):
                    st = _clean_text(span.get_text())
                    if st.isdigit():
                        page_index = int(st)
                        break

    footnotes: list[str] = []
    for td in soup.select("td.searchKey"):
        txt = _clean_text(td.get_text(" ", strip=True))
        if txt and txt not in footnotes:
            footnotes.append(txt)

    return {
        "manufacturer": text_of("ctl00_MainContent_lblMfrNm"),
        "series_name": text_of("ctl00_MainContent_lblSeriesNm"),
        "operator_type": text_of("ctl00_MainContent_lblOperator"),
        "air_leakage": text_of("ctl00_MainContent_lblAirLeakage"),
        "vr_std": text_of("ctl00_MainContent_lblVRStd"),
        "vr_enhanced": text_of("ctl00_MainContent_lblVREnhanced"),
        "declared_products": declared_products,
        "page_index": page_index,
        "footnotes": footnotes,
    }


def _parse_detail_rows(html_text: str) -> tuple[dict[str, Any], list[str], list[dict[str, str]]]:
    meta = _parse_detail_metadata(html_text)
    soup = BeautifulSoup(html_text, "lxml")
    gv = soup.find(id="ctl00_MainContent_gvResults")
    if gv is None:
        raise ValueError("Missing #ctl00_MainContent_gvResults table in archived HTML")

    # Direct table rows (tbody may or may not be present in lxml parse)
    tbody = gv.find("tbody", recursive=False)
    tr_list = tbody.find_all("tr", recursive=False) if tbody is not None else gv.find_all("tr", recursive=False)

    headers: list[str] = []
    rows: list[dict[str, str]] = []
    for tr in tr_list:
        if tr.find("table") is not None:
            continue
        ths = tr.find_all("th", recursive=False)
        if ths:
            headers = [_clean_text(th.get_text()) for th in ths]
            continue
        tds = tr.find_all("td", recursive=False)
        if not tds or not headers:
            continue
        if len(tds) != len(headers):
            raise ValueError(f"Column count mismatch in gvResults row: {len(tds)} != {len(headers)}")
        raw_row = {headers[i]: _clean_text(tds[i].get_text()) for i in range(len(headers))}
        if meta["air_leakage"]:
            raw_row["Air Leakage"] = meta["air_leakage"]
        rows.append(raw_row)

    return meta, headers, rows


def _load_source_manifest(data_dir: Path, source_id: str) -> dict[str, Any]:
    slug = source_id[len("source."):] if source_id.startswith("source.") else source_id
    yaml_path = data_dir / "sources" / Path(*slug.split(".")[:-1]) / f"{slug.split('.')[-1]}.yaml"
    if not yaml_path.is_file():
        raise FileNotFoundError(f"Source manifest not found for '{source_id}': {yaml_path}")
    doc = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("kind") != "source":
        raise ValueError(f"Invalid source manifest at {yaml_path}")
    return doc


def _parse_product_line_export(html_text: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html_text, "lxml")
    table = soup.find("table")
    if table is None:
        return []
    rows = table.find_all("tr")
    if not rows:
        return []
    headers = [_clean_text(th.get_text()) for th in rows[0].find_all("th")]
    out: list[dict[str, str]] = []
    for tr in rows[1:]:
        tds = tr.find_all("td")
        if len(tds) != len(headers):
            continue
        out.append({headers[i]: _clean_text(tds[i].get_text()) for i in range(len(headers))})
    return out


def _derive_row_context(raw_row: dict[str, str], meta: dict[str, Any]) -> dict[str, Any]:
    cpd = raw_row.get("CPD #", "")
    series_m = SERIES_PREFIX_RE.match(cpd)
    series_code = series_m.group(1) if series_m else ""

    desc = raw_row.get("Product Description", "")
    frame_sash = ""
    if desc.lower().startswith("fiberglass"):
        frame_sash = "Fiberglass"
    elif desc.lower().startswith("vinyl"):
        frame_sash = "Vinyl"
    elif desc.lower().startswith("aluminum"):
        frame_sash = "Aluminum"
    elif desc:
        frame_sash = desc.split("/", 1)[0].strip()

    fills = GAP_FILL_RE.findall(desc)
    unique_fills = list(dict.fromkeys(fills))
    gap_fill_code = unique_fills[0] if len(unique_fills) == 1 else ("+".join(unique_fills) if unique_fills else "")

    return {
        "manufacturer": meta["manufacturer"],
        "series": series_code,
        "series_name": meta["series_name"],
        "operator_type": meta["operator_type"],
        "air_leakage": meta["air_leakage"],
        "frame_sash_material": frame_sash,
        "gap_fill_code": gap_fill_code,
        "gap_fill_codes": unique_fills,
        "page_index": meta["page_index"],
    }


def extract_silver_from_bronze(
    *,
    data_dir: Path,
    assets_dir: Path,
    batch_id: str,
    sku_source_ids: list[str],
    denominator_source_ids: list[str] | None = None,
    mfr_directory_source_id: str | None = None,
    out_silver_dir: Path,
) -> dict[str, Any]:
    """Extract lossless Silver manifest.json and records.jsonl ONLY from archived Bronze blobs."""
    data_dir = Path(data_dir)
    assets_dir = Path(assets_dir)
    out_silver_dir = Path(out_silver_dir)
    out_silver_dir.mkdir(parents=True, exist_ok=True)
    denominator_source_ids = denominator_source_ids or []

    manifest_sources: list[dict[str, Any]] = []
    silver_records: list[dict[str, Any]] = []
    ordered_columns: list[str] = []
    all_footnotes: list[str] = [
        "'-' indicates no NFRC certified value for that SKU",
        "Air Leakage values prefixed with '<=' or '≤' denote NFRC 400 upper-bound test threshold",
    ]
    line_declared_products: dict[str, int] = {}
    target_brand = ""

    for sid in sku_source_ids:
        src_doc = _load_source_manifest(data_dir, sid)
        src_meta = src_doc["source"]
        digest = src_meta["sha256"]
        mtype = src_meta["mediaType"]
        blob = asset_path(assets_dir, digest, mtype)
        if not blob.is_file():
            raise FileNotFoundError(f"Archived Bronze blob missing for {src_doc['id']}: {blob}")
        html_text = blob.read_text(encoding="utf-8", errors="replace")

        meta, _headers, rows = _parse_detail_rows(html_text)
        if not target_brand and meta["manufacturer"]:
            target_brand = meta["manufacturer"]

        for fn in meta["footnotes"]:
            if fn not in all_footnotes:
                all_footnotes.append(fn)

        row_footnotes = list(all_footnotes)
        for idx, raw_row in enumerate(rows, start=1):
            for col in raw_row.keys():
                if col not in ordered_columns:
                    ordered_columns.append(col)
            ctx = _derive_row_context(raw_row, meta)
            if ctx["series"] and meta["declared_products"] is not None:
                line_declared_products[ctx["series"]] = meta["declared_products"]
            silver_records.append({
                "source_id": src_doc["id"],
                "source_sha256": digest,
                "source_row": idx,
                "raw": raw_row,
                "context": ctx,
                "footnotes": row_footnotes,
            })

        try:
            rel_asset = blob.resolve().relative_to(data_dir.parent.resolve()).as_posix()
        except ValueError:
            rel_asset = blob.as_posix()

        manifest_sources.append({
            "source_id": src_doc["id"],
            "origin": src_meta["origin"],
            "media_type": mtype,
            "sha256": digest,
            "asset_path": rel_asset,
            "row_count": len(rows),
        })

    # Compute denominator coverage strictly from archived Bronze blobs
    total_brands: int | None = None
    if mfr_directory_source_id:
        mdir_doc = _load_source_manifest(data_dir, mfr_directory_source_id)
        mdir_blob = asset_path(assets_dir, mdir_doc["source"]["sha256"], mdir_doc["source"]["mediaType"])
        mdir_html = mdir_blob.read_text(encoding="utf-8", errors="replace")
        opts = _parse_select_options(mdir_html, "ctl00_MainContent_ddlMfrs")
        total_brands = len([v for v, _ in opts if v and v not in {"0", "-1"}])

    all_lines: set[str] = set()
    window_lines: set[str] = set()
    door_lines: set[str] = set()
    norm_denom_ids: list[str] = []
    for dsid in denominator_source_ids:
        ddoc = _load_source_manifest(data_dir, dsid)
        norm_denom_ids.append(ddoc["id"])
        dblob = asset_path(assets_dir, ddoc["source"]["sha256"], ddoc["source"]["mediaType"])
        dhtml = dblob.read_text(encoding="utf-8", errors="replace")
        drows = _parse_product_line_export(dhtml)
        is_door = "door" in ddoc["id"].lower() or "door" in ddoc.get("label", "").lower()
        for r in drows:
            sm = r.get("Product Line") or r.get("Series/Model", "")
            if sm:
                all_lines.add(sm)
                if is_door:
                    door_lines.add(sm)
                else:
                    window_lines.add(sm)

    units: dict[str, str] = {}
    unit_map = {
        "U-factor": "Btu/(h·ft²·°F)",
        "SHGC": "1",
        "VT": "1",
        "Condensation Index": "1",
        "Condensation Resistance": "1",
        "Air Leakage": "cfm/ft²",
    }
    for col in ordered_columns:
        if col in unit_map:
            units[col] = unit_map[col]

    in_scope_lines = {
        rec["context"]["series"]
        for rec in silver_records
        if rec["context"].get("operator_type") != "DDSG" and rec["context"].get("series")
    }
    total_certified_in_scope = sum(line_declared_products.get(line, 0) for line in in_scope_lines)

    denominator: dict[str, Any] = {
        "registry": "NFRC CPD",
        "as_of": datetime.now(UTC).strftime("%Y-%m-%d"),
        "denominator_source_id": norm_denom_ids[0] if norm_denom_ids else "",
        "denominator_source_ids": norm_denom_ids,
        "total_brands": total_brands,
        "target_brand": target_brand,
        "total_lines": len(all_lines),
        "target_brand_lines": len(all_lines),
        "target_brand_window_lines": len(window_lines),
        "target_brand_door_lines": len(door_lines),
        "ingested_lines": len(in_scope_lines),
        "quarantined_lines": len({
            rec["context"]["series"]
            for rec in silver_records
            if rec["context"].get("operator_type") == "DDSG" and rec["context"].get("series")
        }),
        "total_certified_skus_in_scope": total_certified_in_scope,
        "line_declared_products": line_declared_products,
        "coverage_notes": (
            f"Archived {len(in_scope_lines)} in-scope window line(s) ({total_certified_in_scope} certified SKUs) "
            f"plus out-of-scope door line capture(s) for quarantine verification."
        ),
    }

    manifest = {
        "batch_id": batch_id,
        "created_at": datetime.now(UTC).isoformat(),
        "adapter": "ingestion/adapters/nfrc_cpd.py",
        "sources": manifest_sources,
        "columns": ordered_columns,
        "units": units,
        "footnotes": all_footnotes,
        "denominator": denominator,
    }

    (out_silver_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    with (out_silver_dir / "records.jsonl").open("w", encoding="utf-8") as handle:
        for rec in silver_records:
            handle.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {
        "batch_id": batch_id,
        "sources": len(manifest_sources),
        "rows": len(silver_records),
        "columns": ordered_columns,
        "denominator": denominator,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NFRC CPD polite capture & Bronze-to-Silver extractor")
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch", help="Politely capture NFRC CPD HTML/PDF into a temp output dir")
    p_fetch.add_argument("--out", type=Path, required=True, help="Caller-specified temporary output directory")
    p_fetch.add_argument("--mfr-id", default="1366", help="NFRC ddlMfrs value (default 1366 = Alpen HPP)")
    p_fetch.add_argument("--lines", nargs="+", default=["ALP-A-42", "ALP-M-28"], help="CPD lines to capture")
    p_fetch.add_argument(
        "--max-pages",
        nargs="*",
        default=["ALP-M-28=1"],
        help="Optional LINE=N page caps (e.g. ALP-M-28=1)",
    )
    p_fetch.add_argument("--delay", type=float, default=MIN_DELAY_SECONDS, help="Minimum delay >= 1.8s")
    p_fetch.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS, help="HTTP timeout in seconds")
    p_fetch.add_argument("--retries", type=int, default=DEFAULT_RETRIES, help="Retry attempts")
    p_fetch.add_argument("--skip-code-listing", action="store_true")

    p_ext = sub.add_parser("extract", help="Extract lossless Silver batch from archived Bronze blobs")
    p_ext.add_argument("--data", type=Path, default=Path("data"))
    p_ext.add_argument("--assets", type=Path, default=Path(".materials"))
    p_ext.add_argument("--batch-id", required=True)
    p_ext.add_argument("--sku-sources", nargs="+", required=True)
    p_ext.add_argument("--denominator-sources", nargs="*", default=[])
    p_ext.add_argument("--mfr-directory-source", default=None)
    p_ext.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)
    if args.command == "fetch":
        max_pages_map: dict[str, int] = {}
        for item in args.max_pages:
            if "=" in item:
                k, v = item.split("=", 1)
                max_pages_map[k.strip()] = int(v.strip())
        res = fetch_nfrc_pilot(
            out_dir=args.out,
            mfr_id=args.mfr_id,
            lines=args.lines,
            max_pages_map=max_pages_map,
            delay=args.delay,
            timeout=args.timeout,
            retries=args.retries,
            include_code_listing=not args.skip_code_listing,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "extract":
        res = extract_silver_from_bronze(
            data_dir=args.data,
            assets_dir=args.assets,
            batch_id=args.batch_id,
            sku_source_ids=args.sku_sources,
            denominator_source_ids=args.denominator_sources,
            mfr_directory_source_id=args.mfr_directory_source,
            out_silver_dir=args.out,
        )
        print(json.dumps(res, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
