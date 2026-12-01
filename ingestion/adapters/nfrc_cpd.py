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

MIN_DELAY_SECONDS = 2.0
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_RETRIES = 3

GAP_FILL_RE = re.compile(r"Fill\s+\d+\s*:\s*([A-Z0-9]+)\b")
SERIES_PREFIX_RE = re.compile(r"^([A-Z0-9]+-[A-Z0-9]+-[A-Z0-9]+)-")
WINDOW_OPERATOR_TYPES = frozenset({
    "PRAW",
    "CSSV",
    "CSDV",
    "FIXD",
    "VSSH",
    "VSDH",
    "HSOX",
    "HSXX",
    "FXTR",
    "DATT",
    "GWGH",
    "PVHR",
    "AW",
    "CA",
    "PRCA",
    "SH",
    "DH",
    "HS",
    "FX",
    "PC",
    "TR",
})


def _classify_product_type_bucket(text: str) -> str:
    low = text.lower()
    if "door" in low or "sidelite" in low:
        return "door"
    if ("window" in low or "transom" in low) and "window wall" not in low:
        return "window"
    return "other"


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


def search_mfr_directory(
    *,
    data_dir: Path,
    assets_dir: Path,
    query: str,
    mfr_directory_source_id: str = "source.nfrc.cpd-mfr-directory",
) -> dict[str, Any]:
    """Search the already-archived NFRC CPD manufacturer directory without HTTP requests."""
    mdir_doc = _load_source_manifest(Path(data_dir), mfr_directory_source_id)
    mdir_blob = asset_path(Path(assets_dir), mdir_doc["source"]["sha256"], mdir_doc["source"]["mediaType"])
    if not mdir_blob.is_file():
        raise FileNotFoundError(f"Archived NFRC directory blob missing: {mdir_blob}")
    html_text = mdir_blob.read_text(encoding="utf-8", errors="replace")
    opts = _parse_select_options(html_text, "ctl00_MainContent_ddlMfrs")
    valid = [(v, l) for v, l in opts if v and v not in {"0", "-1"}]
    needle = query.strip().lower()
    matches = [
        {"mfr_id": v, "mfr_label": l}
        for v, l in valid
        if not needle or needle in l.lower() or needle == v.lower()
    ]
    return {
        "source_id": mdir_doc["id"],
        "total_brands": len(valid),
        "query": query,
        "match_count": len(matches),
        "matches": matches,
    }


def fetch_nfrc_pilot(
    *,
    out_dir: Path,
    mfr_id: str | None = None,
    mfr_name: str | None = None,
    brand_slug: str | None = None,
    lines: list[str] | None = None,
    max_pages_map: dict[str, int] | None = None,
    default_max_pages: int | None = None,
    delay: float = MIN_DELAY_SECONDS,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    retries: int = DEFAULT_RETRIES,
    include_code_listing: bool = True,
    include_mfr_directory: bool = True,
    include_denominator: bool = True,
) -> dict[str, Any]:
    """Politely capture NFRC CPD brand denominator exports and/or SKU detail HTML pages."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = list(lines) if lines else []
    max_pages_map = max_pages_map or {}

    if not include_denominator and not lines and not include_code_listing:
        raise ValueError("Nothing to fetch: provide --lines or omit --skip-denominator.")

    session = PoliteNfrcSession(delay=delay, timeout=timeout, retries=retries)
    captured: list[dict[str, Any]] = []

    if include_code_listing:
        pdf_bytes, _, _ = session.request(NFRC_CODE_LISTING_URL)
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

    resolved_mfr_id = mfr_id.strip() if mfr_id else None
    mfr_label = f"Manufacturer {resolved_mfr_id}" if resolved_mfr_id else (mfr_name or "")
    total_brands: int | None = None
    prod_options: list[tuple[str, str]] = []
    product_lines_summary: dict[str, Any] = {}
    resolved_brand_slug = _slugify(brand_slug) if brand_slug else ""

    if include_denominator:
        if not resolved_mfr_id and not mfr_name:
            raise ValueError("Provide --mfr-id or --mfr-name when capturing brand denominator exports.")

        # 1. GET ByMfr search page (establishes session cookie + captures brand directory denominator)
        bymfr_bytes, bymfr_url, _ = session.request(NFRC_BY_MFR_URL)
        bymfr_html = bymfr_bytes.decode("utf-8", errors="replace")

        mfr_options = _parse_select_options(bymfr_html, "ctl00_MainContent_ddlMfrs")
        non_zero_mfrs = [(v, l) for v, l in mfr_options if v and v not in {"0", "-1"}]
        total_brands = len(non_zero_mfrs)

        if not resolved_mfr_id and mfr_name:
            needle = mfr_name.strip().lower()
            exact = [(v, l) for v, l in non_zero_mfrs if l.lower() == needle]
            cands = exact or [(v, l) for v, l in non_zero_mfrs if needle in l.lower()]
            if not cands:
                raise ValueError(f"No NFRC CPD manufacturer matched --mfr-name '{mfr_name}'")
            if len(cands) > 1:
                formatted = ", ".join(f"{v}={l}" for v, l in cands[:10])
                raise ValueError(f"Ambiguous --mfr-name '{mfr_name}'; pass --mfr-id from: {formatted}")
            resolved_mfr_id, mfr_label = cands[0]
        else:
            mfr_label = next((l for v, l in non_zero_mfrs if v == resolved_mfr_id), f"Manufacturer {resolved_mfr_id}")

        if not resolved_brand_slug:
            if resolved_mfr_id == "1366":
                resolved_brand_slug = "alpen"
            else:
                resolved_brand_slug = _slugify(mfr_label.split()[0]) or f"mfr-{resolved_mfr_id}"

        if include_mfr_directory:
            bymfr_path = out_dir / "nfrc_cpd_by_mfr.html"
            bymfr_path.write_bytes(bymfr_bytes)
            captured.append({
                "role": "mfr_directory",
                "suggested_id": "nfrc.cpd-mfr-directory",
                "file": str(bymfr_path),
                "url": NFRC_BY_MFR_URL,
                "title": "NFRC CPD Manufacturer Directory Search Page",
                "issuer": "National Fenestration Rating Council",
                "total_brands": total_brands,
                "bytes": len(bymfr_bytes),
            })

        # 2. Postback selecting manufacturer to populate ddlAvailProds
        fields = _extract_asp_form_fields(bymfr_html)
        fields["__EVENTTARGET"] = "ctl00$MainContent$ddlMfrs"
        fields["__EVENTARGUMENT"] = ""
        fields["ctl00$MainContent$ddlMfrs"] = resolved_mfr_id
        mfr_sel_bytes, _, _ = session.request(NFRC_BY_MFR_URL, data=fields, referer=bymfr_url)
        mfr_sel_html = mfr_sel_bytes.decode("utf-8", errors="replace")
        prod_options = [
            (v, l)
            for v, l in _parse_select_options(mfr_sel_html, "ctl00_MainContent_ddlAvailProds")
            if v and not v.lower().startswith("select")
        ]

        # 3. Export Product_Lines across every ddlAvailProds category for denominator accounting
        all_lines_seen: set[str] = set()
        window_lines_seen: set[str] = set()
        door_lines_seen: set[str] = set()
        other_lines_seen: set[str] = set()
        by_product_type: dict[str, list[dict[str, str]]] = {}

        for prod_val, prod_label in prod_options:
            search_fields = _extract_asp_form_fields(mfr_sel_html)
            search_fields["__EVENTTARGET"] = ""
            search_fields["__EVENTARGUMENT"] = ""
            search_fields["ctl00$MainContent$ddlMfrs"] = resolved_mfr_id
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
            exp_path = out_dir / f"{resolved_brand_slug}_product_lines_{prod_slug}.html"
            exp_path.write_bytes(exp_bytes)

            exp_rows = _parse_product_line_export(exp_bytes.decode("utf-8", errors="replace"))
            bucket = _classify_product_type_bucket(prod_label)
            parsed_lines: list[dict[str, str]] = []
            for r in exp_rows:
                code = r.get("Product Line", "")
                series = r.get("Series/Model", "")
                if code:
                    all_lines_seen.add(code)
                    if bucket == "window":
                        window_lines_seen.add(code)
                    elif bucket == "door":
                        door_lines_seen.add(code)
                    else:
                        other_lines_seen.add(code)
                    parsed_lines.append({"product_line": code, "series_model": series})
            by_product_type[prod_label] = parsed_lines

            captured.append({
                "role": "denominator_product_lines",
                "product_type": prod_label,
                "bucket": bucket,
                "line_count": len(parsed_lines),
                "suggested_id": f"nfrc.cpd-{resolved_brand_slug}-lines-{prod_slug}",
                "file": str(exp_path),
                "url": NFRC_PRODUCTLINE_URL,
                "title": f"NFRC CPD {mfr_label} Product Lines — {prod_label}",
                "issuer": "National Fenestration Rating Council",
                "bytes": len(exp_bytes),
            })

        product_lines_summary = {
            "total_lines": len(all_lines_seen),
            "window_lines": len(window_lines_seen),
            "door_lines": len(door_lines_seen),
            "other_lines": len(other_lines_seen),
            "by_product_type": by_product_type,
        }

    # 4. Capture paginated cpd_search_detail.aspx HTML pages for each requested CPD line
    id_prefix = f"{resolved_brand_slug}-" if brand_slug else ""
    file_prefix = f"{resolved_brand_slug}_" if brand_slug else ""
    for cpd_line in lines:
        detail_url = NFRC_DETAIL_URL_TEMPLATE.format(cpdnum=cpd_line)
        line_slug = _slugify(cpd_line)
        p1_bytes, _, _ = session.request(detail_url, referer=NFRC_PRODUCTLINE_URL)
        p1_html = p1_bytes.decode("utf-8", errors="replace")
        p1_path = out_dir / f"{file_prefix}{line_slug}_p1.html"
        p1_path.write_bytes(p1_bytes)

        meta_p1 = _parse_detail_metadata(p1_html)
        if not mfr_label and meta_p1["manufacturer"]:
            mfr_label = meta_p1["manufacturer"]
        declared = meta_p1["declared_products"] or 0
        total_pages = max(1, (declared + 24) // 25) if declared else 1
        line_cap = max_pages_map.get(cpd_line, default_max_pages if default_max_pages is not None else total_pages)
        target_pages = min(total_pages, line_cap)

        captured.append({
            "role": "sku_detail_page",
            "cpd_line": cpd_line,
            "page": 1,
            "total_pages": total_pages,
            "declared_products": declared,
            "operator_type": meta_p1["operator_type"],
            "series_name": meta_p1["series_name"],
            "suggested_id": f"nfrc.cpd-{id_prefix}{line_slug}-p1",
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
            meta_pk = _parse_detail_metadata(cur_html)
            if meta_pk["page_index"] != page_idx:
                raise RuntimeError(
                    f"NFRC pagination for {cpd_line} requested page {page_idx} "
                    f"but received page {meta_pk['page_index']} (ASP.NET pager window limit is 10 pages)."
                )
            pk_path = out_dir / f"{file_prefix}{line_slug}_p{page_idx}.html"
            pk_path.write_bytes(pk_bytes)
            captured.append({
                "role": "sku_detail_page",
                "cpd_line": cpd_line,
                "page": page_idx,
                "total_pages": total_pages,
                "declared_products": declared,
                "operator_type": meta_p1["operator_type"],
                "series_name": meta_p1["series_name"],
                "suggested_id": f"nfrc.cpd-{id_prefix}{line_slug}-p{page_idx}",
                "file": str(pk_path),
                "url": detail_url,
                "title": f"NFRC CPD Detail {cpd_line} ({meta_p1['series_name']}) Page {page_idx}",
                "issuer": "National Fenestration Rating Council",
                "bytes": len(pk_bytes),
            })

    index: dict[str, Any] = {
        "captured_at": datetime.now(UTC).isoformat(),
        "mfr_id": resolved_mfr_id,
        "mfr_label": mfr_label,
        "brand_slug": resolved_brand_slug or None,
        "total_brands": total_brands,
        "product_types_count": len(prod_options),
        "product_lines_summary": product_lines_summary,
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

    has_air_el = soup.find(id="ctl00_MainContent_lblAirLeakage") is not None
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
        if meta["air_leakage"] or has_air_el:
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


def _normalize_frame_sash_material(frame_sash_raw: str) -> str:
    low = frame_sash_raw.lower()
    if not low:
        return ""
    if "metal clad wood" in low or "wood/metal" in low:
        return "Metal Clad Wood"
    if "vinyl/wood" in low:
        return "Vinyl/Wood"
    if "fiberglass/wood" in low:
        return "Fiberglass/Wood"
    if "composite/wood" in low:
        return "Composite/Wood"
    if "aluminum/vinyl" in low:
        return "Aluminum/Vinyl"
    if low.startswith("fiberglass"):
        return "Fiberglass"
    if low.startswith("vinyl") or low.startswith("cellular pvc"):
        return "Vinyl"
    if low.startswith("aluminum"):
        return "Aluminum"
    if low.startswith("wood"):
        return "Wood"
    if low.startswith("composite"):
        return "Composite"
    if low.startswith("steel"):
        return "Steel"
    if low.startswith("bronze") or low.startswith("brass"):
        return "Bronze"
    return frame_sash_raw.split("/", 1)[0].strip()


def _derive_row_context(raw_row: dict[str, str], meta: dict[str, Any]) -> dict[str, Any]:
    cpd = raw_row.get("CPD #", "")
    series_m = SERIES_PREFIX_RE.match(cpd)
    series_code = series_m.group(1) if series_m else ""

    desc = raw_row.get("Product Description", "")
    frame_sash_raw = desc.split(",", 1)[0].strip() if desc else ""
    frame_sash = _normalize_frame_sash_material(frame_sash_raw)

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
        "frame_sash_raw": frame_sash_raw,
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
    other_lines: set[str] = set()
    norm_denom_ids: list[str] = []
    for dsid in denominator_source_ids:
        ddoc = _load_source_manifest(data_dir, dsid)
        norm_denom_ids.append(ddoc["id"])
        dblob = asset_path(assets_dir, ddoc["source"]["sha256"], ddoc["source"]["mediaType"])
        dhtml = dblob.read_text(encoding="utf-8", errors="replace")
        drows = _parse_product_line_export(dhtml)
        bucket = _classify_product_type_bucket(f"{ddoc['id']} {ddoc.get('label', '')}")
        for r in drows:
            sm = r.get("Product Line") or r.get("Series/Model", "")
            if sm:
                all_lines.add(sm)
                if bucket == "door":
                    door_lines.add(sm)
                elif bucket == "window":
                    window_lines.add(sm)
                else:
                    other_lines.add(sm)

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
        if rec["context"].get("operator_type") in WINDOW_OPERATOR_TYPES and rec["context"].get("series")
    }
    out_of_scope_lines = {
        rec["context"]["series"]
        for rec in silver_records
        if rec["context"].get("operator_type") not in WINDOW_OPERATOR_TYPES and rec["context"].get("series")
    }
    total_certified_in_scope = sum(line_declared_products.get(line, 0) for line in in_scope_lines)
    coverage_notes = (
        f"Archived {len(in_scope_lines)} in-scope window line(s) ({total_certified_in_scope} declared certified SKUs)"
        + (
            f" plus {len(out_of_scope_lines)} out-of-scope line capture(s) for quarantine verification."
            if out_of_scope_lines
            else "."
        )
    )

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
        "target_brand_other_lines": len(other_lines),
        "ingested_lines": len(in_scope_lines),
        "quarantined_lines": len(out_of_scope_lines),
        "total_certified_skus_in_scope": total_certified_in_scope,
        "line_declared_products": line_declared_products,
        "coverage_notes": coverage_notes,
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

    p_search = sub.add_parser(
        "search-mfr",
        help="Search archived source.nfrc.cpd-mfr-directory for manufacturer IDs (no HTTP)",
    )
    p_search.add_argument("query", nargs="?", default="", help="Case-insensitive brand substring or mfr_id")
    p_search.add_argument("--data", type=Path, default=Path("data"))
    p_search.add_argument("--assets", type=Path, default=Path(".materials"))
    p_search.add_argument("--mfr-directory-source", default="source.nfrc.cpd-mfr-directory")

    p_fetch = sub.add_parser("fetch", help="Politely capture NFRC CPD HTML/PDF into a temp output dir")
    p_fetch.add_argument("--out", type=Path, required=True, help="Caller-specified temporary output directory")
    p_fetch.add_argument("--mfr-id", default=None, help="NFRC ddlMfrs value (use search-mfr to look up)")
    p_fetch.add_argument("--mfr-name", default=None, help="Manufacturer substring to resolve against ddlMfrs")
    p_fetch.add_argument(
        "--brand-slug",
        default=None,
        help="Short lowercase brand slug for filenames & suggested_id (e.g. pella, marvin, ykk-ap)",
    )
    p_fetch.add_argument(
        "--lines",
        nargs="*",
        default=[],
        help="Optional CPD line codes to capture detail pages for (omit to fetch denominator product-line exports only)",
    )
    p_fetch.add_argument(
        "--max-pages",
        nargs="*",
        default=[],
        help="Optional LINE=N page caps (e.g. PEL-M-100=8)",
    )
    p_fetch.add_argument(
        "--default-max-pages",
        type=int,
        default=None,
        help="Optional default max pages per line when not overridden in --max-pages (e.g. 8)",
    )
    p_fetch.add_argument("--delay", type=float, default=MIN_DELAY_SECONDS, help="Minimum delay >= 2.0s")
    p_fetch.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS, help="HTTP timeout in seconds")
    p_fetch.add_argument("--retries", type=int, default=DEFAULT_RETRIES, help="Retry attempts")
    p_fetch.add_argument("--skip-code-listing", action="store_true", help="Skip already-archived CPD code listing PDF")
    p_fetch.add_argument("--skip-mfr-directory", action="store_true", help="Skip saving duplicate cpd-mfr-directory HTML")
    p_fetch.add_argument(
        "--skip-denominator",
        action="store_true",
        help="Skip ByMfr product-line exports and fetch only --lines detail pages",
    )

    p_ext = sub.add_parser("extract", help="Extract lossless Silver batch from archived Bronze blobs")
    p_ext.add_argument("--data", type=Path, default=Path("data"))
    p_ext.add_argument("--assets", type=Path, default=Path(".materials"))
    p_ext.add_argument("--batch-id", required=True)
    p_ext.add_argument("--sku-sources", nargs="+", required=True)
    p_ext.add_argument("--denominator-sources", nargs="*", default=[])
    p_ext.add_argument("--mfr-directory-source", default=None)
    p_ext.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)
    if args.command == "search-mfr":
        res = search_mfr_directory(
            data_dir=args.data,
            assets_dir=args.assets,
            query=args.query,
            mfr_directory_source_id=args.mfr_directory_source,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "fetch":
        max_pages_map: dict[str, int] = {}
        for item in args.max_pages:
            if "=" in item:
                k, v = item.split("=", 1)
                max_pages_map[k.strip()] = int(v.strip())
        res = fetch_nfrc_pilot(
            out_dir=args.out,
            mfr_id=args.mfr_id,
            mfr_name=args.mfr_name,
            brand_slug=args.brand_slug,
            lines=args.lines,
            max_pages_map=max_pages_map,
            default_max_pages=args.default_max_pages,
            delay=args.delay,
            timeout=args.timeout,
            retries=args.retries,
            include_code_listing=not args.skip_code_listing,
            include_mfr_directory=not args.skip_mfr_directory,
            include_denominator=not args.skip_denominator,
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
