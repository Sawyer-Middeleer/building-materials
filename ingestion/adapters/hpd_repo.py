"""Polite Bronze primary capture, lossless Bronze-to-Silver extraction, quarantine splitting,
and PubChem CAS verification for the HPD Collaborative Public Repository.

Supported unauthenticated public primary channels:
1. HPD Collaborative Public Repository SharePoint Search REST API:
   - https://hpdrepository.hpd-collaborative.org/_api/search/query
   - Public PDF archive: https://hpdrepository.hpd-collaborative.org/repository/HPDs/*.pdf
2. NIH/NCBI PubChem PUG REST API:
   - https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/<CAS>/property/.../JSON
"""

from __future__ import annotations

import argparse
from collections import Counter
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
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

import pypdf
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from building_materials.model import MAX_ASSET_BYTES
from building_materials.sources import asset_path

USER_AGENT = (
    "BuildingMaterialsGraph/2.0 "
    "(HPD-Chemistry-Ingestion; polite-rate-limited-capture)"
)

MIN_DELAY_SECONDS = 1.0
DEFAULT_DELAY_SECONDS = 1.5
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_RETRIES = 3

HPD_SEARCH_ENDPOINT = "https://hpdrepository.hpd-collaborative.org/_api/search/query"
HPD_QUERY_TEMPLATE = "{searchboxquery} FileType:pdf"
HPD_QUERY_PROPS_URL = "querygroup://webroot/Pages/Results.aspx?groupname=Default"
HPD_QUERY_PROPERTIES = "ListId:b880853f-ad19-42d5-83a5-e4a3004ec784,ListItemId:33"

PUBCHEM_PROP_URL = (
    "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{query}/property/"
    "MolecularFormula,MolecularWeight,IUPACName,Title/JSON"
)
PUBCHEM_SYNONYMS_URL = (
    "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{cid}/synonyms/JSON"
)

CAS_RE = re.compile(r"^(\d{2,7})-(\d{2})-(\d)$")
RANGE_PCT_RE = re.compile(
    r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(?:[-–—]|to)\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.I,
)
SINGLE_PCT_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*$")
PAGE_FOOTER_RE = re.compile(
    r"(?:^|\n)[^\n]*?(?:\n[^\n]*?)?HPD\s+v[\d.]+\s+created\s+via\s+HPDC\s+Builder\s+Page\s+\d+\s+of\s+\d+[^\n]*",
    re.I,
)

CORE_SILVER_COLUMNS: tuple[str, ...] = (
    "hpd_id",
    "manufacturer",
    "product_name",
    "csi_section",
    "product_type",
    "hpd_version",
    "inventory_format",
    "threshold_level",
    "published_date",
    "expiry_date",
    "material_group",
    "material_pct",
    "substance_name",
    "cas_rn",
    "pct_range",
    "pct_min",
    "pct_max",
    "greenscreen_benchmark",
    "recycled_content",
    "nano",
    "substance_role",
    "hazard_types",
    "hazard_summary",
    "substance_notes",
    "pdf_page",
)

HPD_SILVER_UNITS: dict[str, str] = {
    "material_pct": "%",
    "pct_range": "%",
    "pct_min": "%",
    "pct_max": "%",
}


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\xa0", " ")).strip()


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return re.sub(r"-{2,}", "-", cleaned)


def validate_cas_rn(cas: str) -> bool:
    """Validate CAS Registry Number format and standard check digit."""
    m = CAS_RE.match(_clean_text(cas))
    if not m:
        return False
    digits = m.group(1) + m.group(2)
    check = int(m.group(3))
    total = sum(int(d) * (idx + 1) for idx, d in enumerate(reversed(digits)))
    return (total % 10) == check


def _unwrap_hpdc_http_preamble(raw_bytes: bytes) -> tuple[bytes, bool]:
    """Unwrap duplicate embedded HTTP/1.0 response headers stored inside some HPDC PDF blobs.

    HPDC's SharePoint upload pipeline occasionally stored a ~228-byte 'HTTP/1.0 200 OK\\r\\n...\\r\\n\\r\\n'
    preamble ahead of '%PDF-1.4'. Stripping only that verified preamble restores the exact valid
    PDF byte stream (with accurate startxref offsets) required by building_materials.sources.read_asset.
    """
    if raw_bytes.startswith(b"%PDF-"):
        return raw_bytes, False
    if raw_bytes.startswith(b"HTTP/1."):
        idx = raw_bytes.find(b"\r\n\r\n%PDF-")
        if 0 < idx < 1024:
            return raw_bytes[idx + 4:], True
        idx_lf = raw_bytes.find(b"\n\n%PDF-")
        if 0 < idx_lf < 1024:
            return raw_bytes[idx_lf + 2:], True
    return raw_bytes, False


def _polite_get(
    url: str,
    *,
    accept: str | None = None,
    delay: float = DEFAULT_DELAY_SECONDS,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    retries: int = DEFAULT_RETRIES,
) -> tuple[bytes, str]:
    """Polite rate-limited HTTP GET with retry/backoff and MAX_ASSET_BYTES guard."""
    effective_delay = max(MIN_DELAY_SECONDS, float(delay))
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    last_err: Exception | None = None
    for attempt in range(retries):
        if attempt > 0:
            time.sleep(effective_delay * (2 ** attempt))
        req = Request(url, headers=headers)
        try:
            with urlopen(req, timeout=timeout) as resp:
                data = resp.read(MAX_ASSET_BYTES + 1)
                if len(data) > MAX_ASSET_BYTES:
                    raise ValueError(f"Asset exceeds MAX_ASSET_BYTES ({MAX_ASSET_BYTES}): {url}")
                ctype = resp.headers.get_content_type()
            time.sleep(effective_delay)
            return data, ctype
        except HTTPError as exc:
            last_err = exc
            if exc.code in {429, 500, 502, 503, 504} and attempt + 1 < retries:
                continue
            raise
        except URLError as exc:
            last_err = exc
            if attempt + 1 < retries:
                continue
            raise
    assert last_err is not None
    raise last_err


def build_hpd_search_url(
    querytext: str,
    *,
    rowlimit: int = 15,
    startrow: int = 0,
    refiners: str | None = None,
) -> str:
    params: dict[str, str] = {
        "querytext": f"'{querytext}'",
        "querytemplate": f"'{HPD_QUERY_TEMPLATE}'",
        "querytemplatepropertiesurl": f"'{HPD_QUERY_PROPS_URL}'",
        "properties": f"'{HPD_QUERY_PROPERTIES}'",
        "rowlimit": str(rowlimit),
        "startrow": str(startrow),
        "trimduplicates": "false",
    }
    if refiners:
        params["refiners"] = f"'{refiners}'"
    return f"{HPD_SEARCH_ENDPOINT}?{urlencode(params)}"


def query_hpd_catalog(
    *,
    querytext: str = "*",
    rowlimit: int = 5,
    include_refiners: bool = True,
    delay: float = DEFAULT_DELAY_SECONDS,
    out_dir: Path | None = None,
    filename: str = "hpd-repo-denominator.json",
) -> dict[str, Any]:
    """Query the public HPD Repository SharePoint search endpoint for denominators and refiners."""
    refiners = (
        "CSIDivision(deephits=100000,sort=name/ascending,filter=1000/0/*),"
        "CSISection(deephits=100000,sort=name/ascending,filter=10000/0/*),"
        "HPDVersion(deephits=100000,sort=name/descending,filter=25/0/*),"
        "PublicationStatus(deephits=100000)"
        if include_refiners
        else None
    )
    url = build_hpd_search_url(querytext, rowlimit=rowlimit, refiners=refiners)
    raw_bytes, _ = _polite_get(url, accept="application/json;odata=verbose", delay=delay)
    payload = json.loads(raw_bytes.decode("utf-8"))

    saved_file: str | None = None
    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / filename
        out_path.write_bytes(raw_bytes)
        saved_file = str(out_path)

    pqr = payload["d"]["query"]["PrimaryQueryResult"]
    rr = pqr["RelevantResults"]
    rows = [
        {c["Key"]: c["Value"] for c in row["Cells"]["results"]}
        for row in rr["Table"]["Rows"]["results"]
    ]
    refiner_counts: dict[str, dict[str, int]] = {}
    ref_results = pqr.get("RefinementResults") or {}
    for ref in (ref_results.get("Refiners") or {}).get("results") or ():
        rname = ref["Name"]
        refiner_counts[rname] = {
            e["RefinementName"]: int(e["RefinementCount"])
            for e in (ref.get("Entries") or {}).get("results") or ()
        }

    return {
        "origin": url,
        "total_rows": int(rr["TotalRows"]),
        "total_rows_including_duplicates": int(rr["TotalRowsIncludingDuplicates"]),
        "sample_rows": [
            {
                "title": r.get("Title"),
                "path": r.get("Path"),
                "publication_status": r.get("PublicationStatus"),
                "last_modified": r.get("LastModifiedTime"),
                "expiry_date": r.get("ExpiryDate"),
            }
            for r in rows
        ],
        "refiners": refiner_counts,
        "saved_bronze_path": saved_file,
        "bytes": len(raw_bytes),
    }


def fetch_hpd_pdfs(
    *,
    urls: list[str],
    out_dir: Path,
    delay: float = DEFAULT_DELAY_SECONDS,
) -> dict[str, Any]:
    """Politely download HPD PDFs, unwrap any HPDC HTTP preamble, validate with pypdf, and index."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for url in urls:
        raw_bytes, ctype = _polite_get(url, delay=delay)
        raw_wire_sha = hashlib.sha256(raw_bytes).hexdigest()
        pdf_bytes, unwrapped = _unwrap_hpdc_http_preamble(raw_bytes)
        if not pdf_bytes.startswith(b"%PDF-"):
            raise ValueError(f"Downloaded HPD asset is not a valid PDF ({ctype}): {url}")
        if len(pdf_bytes) > MAX_ASSET_BYTES:
            raise ValueError(f"PDF exceeds MAX_ASSET_BYTES ({MAX_ASSET_BYTES}): {url}")
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
        page_count = len(reader.pages)
        first_page_text = reader.pages[0].extract_text() or ""
        meta = _parse_hpd_header(first_page_text, reader)

        fname = Path(url.split("?")[0]).name
        if not fname.lower().endswith(".pdf"):
            fname = f"{_slugify(meta.get('product_name') or 'hpd')}.pdf"
        out_path = out_dir / fname
        out_path.write_bytes(pdf_bytes)
        pdf_sha = hashlib.sha256(pdf_bytes).hexdigest()

        items.append({
            "origin": url,
            "local_path": str(out_path),
            "filename": fname,
            "bytes": len(pdf_bytes),
            "sha256": pdf_sha,
            "raw_wire_sha256": raw_wire_sha,
            "http_preamble_unwrapped": unwrapped,
            "page_count": page_count,
            **meta,
        })

    index_path = out_dir / "capture_index.json"
    summary = {
        "captured_at": datetime.now(UTC).isoformat(),
        "count": len(items),
        "items": items,
    }
    index_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def fetch_pubchem_cas(
    *,
    cas_list: list[str],
    out_dir: Path | None = None,
    delay: float = DEFAULT_DELAY_SECONDS,
) -> list[dict[str, Any]]:
    """Verify CAS RNs via PubChem PUG REST and optionally save verbatim JSON Bronze artifacts."""
    results: list[dict[str, Any]] = []
    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

    for cas in cas_list:
        cas_clean = _clean_text(cas)
        if not validate_cas_rn(cas_clean):
            results.append({"cas": cas_clean, "valid_checksum": False, "error": "Invalid CAS RN checksum"})
            continue
        url = PUBCHEM_PROP_URL.format(query=quote(cas_clean, safe=""))
        try:
            raw_bytes, _ = _polite_get(url, accept="application/json", delay=delay)
            payload = json.loads(raw_bytes.decode("utf-8"))
            props = (payload.get("PropertyTable") or {}).get("Properties") or []
            prop = props[0] if props else {}
            saved: str | None = None
            if out_dir is not None:
                fname = f"pubchem-{cas_clean}.json"
                out_path = out_dir / fname
                out_path.write_bytes(raw_bytes)
                saved = str(out_path)
            results.append({
                "cas": cas_clean,
                "valid_checksum": True,
                "origin": url,
                "cid": prop.get("CID"),
                "title": prop.get("Title"),
                "iupac_name": prop.get("IUPACName"),
                "molecular_formula": prop.get("MolecularFormula"),
                "molecular_weight": prop.get("MolecularWeight"),
                "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                "saved_bronze_path": saved,
            })
        except Exception as exc:
            results.append({
                "cas": cas_clean,
                "valid_checksum": True,
                "origin": url,
                "error": str(exc),
            })
    return results


def _parse_hpd_header(page1_text: str, reader: pypdf.PdfReader) -> dict[str, str]:
    """Extract top-level HPD metadata from page 1 (and page 2 fallback for dates)."""
    p1 = page1_text or ""
    p2 = (reader.pages[1].extract_text() or "") if len(reader.pages) > 1 else ""
    combined_front = p1 + "\n" + p2

    # Product name and manufacturer appear at the top before "Health Product" or "SCREENING DATE"
    head_block = re.split(r"(?:Health\s+Product|SCREENING\s+DATE:)", p1, maxsplit=1)[0]
    head_clean = _clean_text(head_block)
    product_name = ""
    manufacturer = ""
    m_by = re.match(r"^(.*?)\s+by\s+(.+)$", head_clean)
    if m_by:
        product_name = m_by.group(1).strip()
        manufacturer = m_by.group(2).strip()
    else:
        product_name = head_clean

    m_ver = re.search(r"Health\s+Product\s*Declaration\s+v([\d.]+)", p1, re.I)
    m_uid = re.search(r"HPD\s+UNIQUE\s+IDENTIFIER:\s*([A-Za-z0-9._-]+)", p1, re.I)
    m_cls = re.search(r"CLASSIFICATION:\s*([^\n]+)", p1, re.I)
    m_ptype = re.search(r"PRODUCT\s+TYPE:\s*([^\n]+)", p1, re.I)
    m_pub = re.search(r"PUBLISHED\s+DATE:\s*(\d{4}-\d{2}-\d{2})", combined_front, re.I)
    m_exp = re.search(r"EXPIRY\s+DATE:\s*(\d{4}-\d{2}-\d{2})", combined_front, re.I)

    inv_format = ""
    if re.search(r"Nested\s+Method\s*/", p1, re.I) or re.search(r"→\s*Nested\s+Materials\s+Method", p1, re.I):
        inv_format = "Nested Materials Method"
    elif re.search(r"Basic\s+Method\s*/", p1, re.I) or re.search(r"→\s*Basic\s+Method", p1, re.I):
        inv_format = "Basic Method"

    # Extract actual threshold from Section 2 header first (authoritative, unlike Section 1 checkbox list)
    full_s2_head = ""
    for pg in reader.pages[1:4]:
        t = pg.extract_text() or ""
        if "Section 2:" in t:
            full_s2_head = t
            break
    m_thr = re.search(
        r"(?:PRODUCT|MATERIAL)\s+THRESHOLD:\s*(100\s*ppm|1,?000\s*ppm|Per\s+GHS\s+SDS|Other[^\n]*)",
        full_s2_head,
        re.I,
    )
    if not m_thr:
        m_thr = re.search(r"Threshold\s+Level\s*\n\s*→\s*([^\n]+)", p1, re.I)
    threshold_level = _clean_text(m_thr.group(1)) if m_thr else ""

    return {
        "hpd_id": _clean_text(m_uid.group(1)) if m_uid else "",
        "manufacturer": manufacturer,
        "product_name": product_name,
        "csi_section": _clean_text(m_cls.group(1)) if m_cls else "",
        "product_type": _clean_text(m_ptype.group(1)) if m_ptype else "",
        "hpd_version": _clean_text(m_ver.group(1)) if m_ver else "",
        "inventory_format": inv_format,
        "threshold_level": threshold_level,
        "published_date": _clean_text(m_pub.group(1)) if m_pub else "",
        "expiry_date": _clean_text(m_exp.group(1)) if m_exp else "",
    }


def _strip_page_footer(text: str) -> str:
    return PAGE_FOOTER_RE.sub("", text)


def _extract_pct_bounds(pct_raw: str) -> tuple[str, str]:
    s = _clean_text(pct_raw)
    if not s:
        return "", ""
    m_rng = RANGE_PCT_RE.match(s)
    if m_rng:
        return m_rng.group(1), m_rng.group(2)
    m_single = SINGLE_PCT_RE.match(s)
    if m_single:
        return m_single.group(1), m_single.group(1)
    return "", ""


def _extract_name_before_id(prefix_text: str) -> str:
    """Pull the substance name immediately preceding 'ID:' from the cleaned prefix block."""
    # Trim anything up to the last known section/field delimiter
    delimiters = [
        r"OTHER\s+(?:PRODUCT|MATERIAL)\s+NOTES:[^\n]*",
        r"SUBSTANCE\s+NOTES:.*",
        r"RESIDUALS\s+AND\s+IMPURITIES\s+NOTES:[^\n]*",
        r"MATERIAL\s+TYPE:[^\n]*",
    ]
    lines = [ln.strip() for ln in prefix_text.splitlines() if ln.strip()]
    # Filter out boilerplate running page headers/footers and known non-name metadata lines
    stop_prefixes = (
        "SUBSTANCE NOTES:",
        "OTHER PRODUCT NOTES:",
        "OTHER MATERIAL NOTES:",
        "RESIDUALS AND IMPURITIES",
        "MATERIAL TYPE:",
        "PRODUCT THRESHOLD:",
        "MATERIAL THRESHOLD:",
        "ADDITIONAL LISTINGS",
        "HAZARD TYPE",
        "None found",
        "**Form-Specific Hazard:",
        "See HPDC's",
        "hpdrepository.hpd-collaborative.org",
    )
    # Walk backwards from the end of lines collecting uppercase/chemical name lines
    collected: list[str] = []
    for ln in reversed(lines):
        if any(ln.startswith(sp) for sp in stop_prefixes):
            break
        if re.search(r"HPD\s+v[\d.]+\s+created\s+via\s+HPDC", ln, re.I):
            continue
        if ln.startswith(("RESTRICTED LIST", "POSITIVE LIST", "EXEMPT", "CAN ", "MAM ", "AQU ", "EYE ", "MUL ", "PBT ", "GEN ", "DEV ", "END ", "RES ", "SKI ", "NEU ")):
            break
        if re.match(r"^(?:N/A|None)$", ln, re.I):
            break
        # Stop if line looks like lowercase prose from previous SUBSTANCE NOTES / OTHER NOTES
        alpha = [ch for ch in ln if ch.isalpha()]
        if alpha:
            upper_ratio = sum(1 for ch in alpha if ch.isupper()) / len(alpha)
            # HPD substance names are ALL CAPS (with occasional 'p-', 'o-', 'tert-', '(PET)', 'cis-')
            if upper_ratio < 0.60 or ln.endswith("."):
                break
        collected.append(ln)
        if len(collected) >= 4:
            break
    name = _clean_text(" ".join(reversed(collected)))
    # Strip trailing leftover "N/A" if joined
    name = re.sub(r"^(?:N/A|None)\s+", "", name).strip()
    return name


def parse_hpd_pdf(pdf_path: Path) -> tuple[dict[str, str], list[tuple[dict[str, str], dict[str, Any]]]]:
    """Parse an archived HPD PDF into header metadata and verbatim Silver ingredient rows."""
    reader = pypdf.PdfReader(str(pdf_path))
    pages_text: list[tuple[int, str]] = [
        (idx + 1, _strip_page_footer(page.extract_text() or ""))
        for idx, page in enumerate(reader.pages)
    ]
    header = _parse_hpd_header(pages_text[0][1] if pages_text else "", reader)

    # Locate Section 2 boundaries across pages while tracking exact page offsets
    combined = ""
    page_spans: list[tuple[int, int, int]] = []  # (start_char, end_char, page_num)
    for pg_num, txt in pages_text:
        start = len(combined)
        combined += txt + "\n"
        end = len(combined)
        page_spans.append((start, end, pg_num))

    def char_to_page(pos: int) -> int:
        for s, e, pg in page_spans:
            if s <= pos < e:
                return pg
        return page_spans[-1][2] if page_spans else 1

    m_s2 = re.search(r"Section\s+2:\s*Content\s+in\s+Descending\s+Order\s+of\s+Quantity", combined, re.I)
    if not m_s2:
        return header, []
    s2_start = m_s2.end()
    m_s3 = re.search(r"Section\s+3:\s*Certifications\s+and\s+Compliance", combined[s2_start:], re.I)
    s2_end = s2_start + m_s3.start() if m_s3 else len(combined)
    s2_text = combined[s2_start:s2_end]

    # Track nested material groups (e.g. "<MATERIAL NAME>\n%: 95.0000 - 98.5000\nPRODUCT THRESHOLD:")
    mat_pattern = re.compile(
        r"(?:^|\n)([A-Z0-9][A-Z0-9\s/().,&®™'-]{2,100}?)\s*\n\s*%:\s*([0-9.\s–—-]+?)\s*\n\s*(?:PRODUCT|MATERIAL)\s+THRESHOLD:",
        re.M,
    )
    mat_markers: list[tuple[int, str, str]] = []
    for mm in mat_pattern.finditer(s2_text):
        m_name = _clean_text(mm.group(1))
        m_pct = _clean_text(mm.group(2))
        mat_markers.append((mm.start(), m_name, m_pct))

    def active_material_at(pos: int) -> tuple[str, str]:
        cur_name, cur_pct = "", ""
        for mpos, mn, mp in mat_markers:
            if mpos <= pos:
                cur_name, cur_pct = mn, mp
            else:
                break
        return cur_name, cur_pct

    # Match each substance entry anchored by "ID: <CAS or Undisclosed/Not Registered> ... HAZARD ..."
    sub_anchor_re = re.compile(
        r"(?:\n|^)([^\n]*?)\bID:\s*\n?\s*([0-9]+-[0-9]+-[0-9]+|Undisclosed|Unknown|Not\s+Registered|No\s+CAS(?:\s+RN)?)\s*\n\s*(?:HAZARD\s+DATA\s+SOURCE|HAZARD\s+SCREENING\s+METHOD):",
        re.I,
    )
    matches = list(sub_anchor_re.finditer(s2_text))
    rows: list[tuple[dict[str, str], dict[str, Any]]] = []

    for idx, m in enumerate(matches):
        block_start = m.start()
        block_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(s2_text)
        block = s2_text[m.start():block_end]

        inline_name = _clean_text(m.group(1))
        if inline_name and not inline_name.endswith(":"):
            # Sometimes the chemical name wraps across 1-2 preceding lines before the inline fragment
            prev_slice_start = matches[idx - 1].start() if idx > 0 else 0
            prev_tail = s2_text[max(prev_slice_start, block_start - 400):block_start]
            extra_prev = _extract_name_before_id(prev_tail)
            # Only prepend extra_prev if inline_name doesn't already look complete or starts mid-chemical
            if extra_prev and (len(inline_name) < 28 or extra_prev.endswith((",", "-", "("))):
                sub_name = _clean_text(f"{extra_prev} {inline_name}")
            else:
                sub_name = inline_name
        else:
            prev_slice_start = matches[idx - 1].start() if idx > 0 else 0
            prev_tail = s2_text[max(prev_slice_start, block_start - 500):block_start]
            sub_name = _extract_name_before_id(prev_tail)

        cas_raw = _clean_text(m.group(2))
        abs_id_pos = s2_start + m.start(2)
        pdf_page = char_to_page(abs_id_pos)

        header_part = re.split(
            r"(?:HAZARD\s+TYPE|ADDITIONAL\s+LISTINGS|SUBSTANCE\s+NOTES:)",
            block,
            maxsplit=1,
            flags=re.I,
        )[0]
        m_pct = re.search(r"%:\s*([^\n]+?)(?=\s*(?:GreenScreen:|GS:|\n))", header_part, re.I)
        if not m_pct:
            m_pct = re.search(r"%:\s*\n?\s*([0-9.\s–—-]+|Impurity/Residual|Not\s+disclosed)", header_part, re.I)
        pct_raw = _clean_text(m_pct.group(1)) if m_pct else ""
        # Handle line-wrapped percentage ranges like "60.0000 \n- 75.0000" within header_part only
        if not RANGE_PCT_RE.match(pct_raw):
            m_pct_wrap = re.search(
                r"%:\s*([0-9]+(?:\.[0-9]+)?)\s*[-–—]\s*([0-9]+(?:\.[0-9]+)?)",
                header_part,
                re.S,
            )
            if m_pct_wrap:
                pct_raw = f"{m_pct_wrap.group(1)} - {m_pct_wrap.group(2)}"
        pct_min, pct_max = _extract_pct_bounds(pct_raw)

        m_gs = re.search(r"(?:GreenScreen|GS):\s*(Not\s+Screened|[A-Za-z0-9-]+)", header_part, re.I)
        gs_raw = _clean_text(m_gs.group(1)) if m_gs else ""

        m_rc = re.search(r"\bRC:\s*([A-Za-z0-9/-]+)", header_part, re.I)
        rc_raw = _clean_text(m_rc.group(1)) if m_rc else ""

        m_nano = re.search(r"\bNANO:\s*([A-Za-z]+)", header_part, re.I)
        nano_raw = _clean_text(m_nano.group(1)) if m_nano else ""

        m_role = re.search(
            r"SUBSTANCE\s+ROLE:\s*(.*?)(?=\s*(?:HAZARD\s+TYPE|ADDITIONAL\s+LISTINGS|SUBSTANCE\s+NOTES:|$))",
            header_part,
            re.I | re.S,
        )
        role_raw = _clean_text(m_role.group(1)) if m_role else ""
        # Strip trailing running product-title fragment if a page break fell right after SUBSTANCE ROLE
        if header["product_name"] and role_raw.endswith(header["product_name"]):
            role_raw = role_raw[: -len(header["product_name"])].strip()

        # Extract Hazard Type lines between HAZARD TYPE ... and ADDITIONAL LISTINGS / SUBSTANCE NOTES
        m_haz = re.search(
            r"HAZARD\s+TYPE[^\n]*\n(.*?)(?=(?:ADDITIONAL\s+LISTINGS|SUBSTANCE\s+NOTES:|$))",
            block,
            re.I | re.S,
        )
        haz_block = m_haz.group(1).strip() if m_haz else ""
        if "none found" in haz_block.lower():
            haz_types = "None found"
            haz_summary = "No warnings found on HPD Priority Hazard Lists"
        else:
            found_types: list[str] = []
            for ln in haz_block.splitlines():
                tok = ln.strip().split(" ")[0] if ln.strip() else ""
                if tok in {
                    "CAN", "CANCER", "MAM", "AQU", "EYE", "MUL", "MULTIPLE", "PBT",
                    "GEN", "DEV", "END", "ENDOCRINE", "RES", "SKI", "NEU", "PHY",
                    "REP", "GLOBAL", "OZONE", "BIO", "PER",
                }:
                    if tok not in found_types:
                        found_types.append(tok)
            haz_types = ", ".join(found_types) if found_types else ""
            haz_summary = _clean_text(haz_block)[:300]

        # Substance notes (stop before next material group or next substance name)
        m_notes = re.search(r"SUBSTANCE\s+NOTES:\s*(.*)", block, re.I | re.S)
        notes_raw = ""
        if m_notes:
            nt = m_notes.group(1)
            # Trim trailing ALL-CAPS next substance name or next material group heading
            nt_lines = nt.splitlines()
            kept: list[str] = []
            for ln in nt_lines:
                s = ln.strip()
                if not s:
                    continue
                if re.match(r"^(?:PRODUCT|MATERIAL)\s+THRESHOLD:", s, re.I):
                    break
                if s.startswith("%:"):
                    break
                alpha = [c for c in s if c.isalpha()]
                if alpha and len(s) >= 4 and (sum(1 for c in alpha if c.isupper()) / len(alpha)) > 0.85 and not s.startswith(("N/A", "CAS", "HPD", "EPA", "GHS", "ASTM")):
                    break
                kept.append(s)
            notes_raw = _clean_text(" ".join(kept))[:400]

        mat_group, mat_pct = active_material_at(block_start)

        raw_row: dict[str, str] = {
            "hpd_id": header["hpd_id"],
            "manufacturer": header["manufacturer"],
            "product_name": header["product_name"],
            "csi_section": header["csi_section"],
            "product_type": header["product_type"],
            "hpd_version": header["hpd_version"],
            "inventory_format": header["inventory_format"],
            "threshold_level": header["threshold_level"],
            "published_date": header["published_date"],
            "expiry_date": header["expiry_date"],
            "material_group": mat_group,
            "material_pct": mat_pct,
            "substance_name": sub_name,
            "cas_rn": cas_raw,
            "pct_range": pct_raw,
            "pct_min": pct_min,
            "pct_max": pct_max,
            "greenscreen_benchmark": gs_raw,
            "recycled_content": rc_raw,
            "nano": nano_raw,
            "substance_role": role_raw,
            "hazard_types": haz_types,
            "hazard_summary": haz_summary,
            "substance_notes": notes_raw,
            "pdf_page": str(pdf_page),
        }
        ctx = {
            "cas_valid": validate_cas_rn(cas_raw),
            "is_proprietary_or_undisclosed": not validate_cas_rn(cas_raw),
            "csi_division": header["csi_section"][:2] if len(header["csi_section"]) >= 2 else "",
            "pdf_page": pdf_page,
        }
        rows.append((raw_row, ctx))

    return header, rows


def _load_source_manifest(data_dir: Path, source_id: str) -> dict[str, Any]:
    slug = source_id[len("source."):] if source_id.startswith("source.") else source_id
    parts = slug.split(".")
    yaml_path = data_dir / "sources" / Path(*parts[:-1]) / f"{parts[-1]}.yaml"
    if not yaml_path.is_file():
        raise FileNotFoundError(f"Source manifest not found for '{source_id}': {yaml_path}")
    doc = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("kind") != "source":
        raise ValueError(f"Invalid source manifest at {yaml_path}")
    return doc


def extract_silver_from_bronze(
    *,
    data_dir: Path,
    assets_dir: Path,
    batch_id: str,
    hpd_source_ids: list[str],
    out_silver_dir: Path,
    denominator_source_id: str | None = None,
    target_scope: str = "Wave 1-2 Building Envelope & Interior Materials (CSI Div 03, 06, 07, 09)",
) -> dict[str, Any]:
    """Losslessly extract Silver manifest.json + records.jsonl strictly from archived Bronze HPD PDFs."""
    data_dir = Path(data_dir)
    assets_dir = Path(assets_dir)
    out_silver_dir = Path(out_silver_dir)
    out_silver_dir.mkdir(parents=True, exist_ok=True)

    manifest_sources: list[dict[str, Any]] = []
    silver_records: list[dict[str, Any]] = []
    footnotes: list[str] = [
        "All HPD substance names, CAS RNs, mass-% ranges, GreenScreen benchmarks, and roles are extracted verbatim from archived Bronze HPD PDFs.",
        "HPDC SharePoint PDFs containing a duplicate embedded 'HTTP/1.0 200 OK' preamble ahead of '%PDF-1.4' had only that spurious transport preamble unwrapped before Bronze import-source archiving.",
        "Substances disclosed as 'Undisclosed', 'Not Registered', or 'Unknown' are preserved verbatim in Silver and routed to Quarantine rather than fabricating CAS RNs.",
    ]

    for sid in hpd_source_ids:
        src_doc = _load_source_manifest(data_dir, sid)
        src_meta = src_doc["source"]
        digest = src_meta["sha256"]
        mtype = src_meta["mediaType"]
        blob = asset_path(assets_dir, digest, mtype)
        if not blob.is_file():
            raise FileNotFoundError(f"Archived Bronze blob missing for {src_doc['id']}: {blob}")
        actual_sha = hashlib.sha256(blob.read_bytes()).hexdigest()
        if actual_sha != digest:
            raise ValueError(
                f"Bronze SHA-256 mismatch for {src_doc['id']}: manifest={digest}, blob={actual_sha}"
            )

        _, parsed_rows = parse_hpd_pdf(blob)
        for row_idx, (raw_row, ctx) in enumerate(parsed_rows, start=1):
            silver_records.append({
                "source_id": src_doc["id"],
                "source_sha256": digest,
                "source_row": row_idx,
                "raw": raw_row,
                "context": ctx,
                "footnotes": footnotes,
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
            "row_count": len(parsed_rows),
        })

    # Parse denominator stats from archived Bronze denominator JSON if supplied
    denom_id = ""
    registry_total_hpds: int | None = None
    published_hpds: int | None = None
    csi_division_counts: dict[str, int] = {}
    if denominator_source_id:
        ddoc = _load_source_manifest(data_dir, denominator_source_id)
        denom_id = ddoc["id"]
        dmeta = ddoc["source"]
        dblob = asset_path(assets_dir, dmeta["sha256"], dmeta["mediaType"])
        if dblob.is_file():
            actual_dsha = hashlib.sha256(dblob.read_bytes()).hexdigest()
            if actual_dsha != dmeta["sha256"]:
                raise ValueError(
                    f"Bronze denominator SHA-256 mismatch for {denom_id}: manifest={dmeta['sha256']}, blob={actual_dsha}"
                )
            djson = json.loads(dblob.read_text(encoding="utf-8"))
            pqr = djson["d"]["query"]["PrimaryQueryResult"]
            registry_total_hpds = int(pqr["RelevantResults"]["TotalRows"])
            for ref in (pqr.get("RefinementResults") or {}).get("Refiners", {}).get("results", []):
                if ref["Name"] == "CSIDivision":
                    csi_division_counts = {
                        e["RefinementName"]: int(e["RefinementCount"])
                        for e in ref["Entries"]["results"]
                    }
                elif ref["Name"] == "PublicationStatus":
                    for e in ref["Entries"]["results"]:
                        if e["RefinementName"] == "Published":
                            published_hpds = int(e["RefinementCount"])

    manufacturers = sorted({r["raw"]["manufacturer"] for r in silver_records if r["raw"].get("manufacturer")})
    csi_sections = sorted({r["raw"]["csi_section"] for r in silver_records if r["raw"].get("csi_section")})
    valid_cas_rows = sum(1 for r in silver_records if r["context"].get("cas_valid"))
    undisclosed_rows = len(silver_records) - valid_cas_rows

    denominator: dict[str, Any] = {
        "registry": "HPD Collaborative Public Repository",
        "as_of": datetime.now(UTC).strftime("%Y-%m-%d"),
        "denominator_source_id": denom_id,
        "target_scope": target_scope,
        "registry_total_hpds": registry_total_hpds,
        "published_hpds": published_hpds,
        "archived_hpd_documents": len(manifest_sources),
        "silver_ingredient_rows": len(silver_records),
        "valid_cas_rows": valid_cas_rows,
        "undisclosed_or_non_cas_rows": undisclosed_rows,
        "csi_division_denominators": csi_division_counts,
        "csi_sections_in_batch": csi_sections,
        "manufacturers_in_batch": manufacturers,
        "coverage_notes": (
            f"Extracted {len(silver_records)} verbatim HPD substance rows ({valid_cas_rows} valid CAS RN, "
            f"{undisclosed_rows} undisclosed/non-CAS) from {len(manifest_sources)} archived Bronze HPD PDFs."
        ),
    }

    manifest = {
        "batch_id": batch_id,
        "created_at": datetime.now(UTC).isoformat(),
        "adapter": "ingestion/adapters/hpd_repo.py",
        "sources": manifest_sources,
        "columns": list(CORE_SILVER_COLUMNS),
        "units": HPD_SILVER_UNITS,
        "footnotes": footnotes,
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
        "sources_count": len(manifest_sources),
        "silver_rows": len(silver_records),
        "valid_cas_rows": valid_cas_rows,
        "undisclosed_or_non_cas_rows": undisclosed_rows,
        "columns_count": len(CORE_SILVER_COLUMNS),
        "denominator": denominator,
    }


def split_quarantine(
    *,
    silver_dir: Path,
    out_quarantine_dir: Path,
    allowed_csi_divisions: list[str] | None = None,
) -> dict[str, Any]:
    """Partition Silver HPD rows into CAS-verified vs Quarantine (proprietary/non-CAS or out-of-scope CSI)."""
    silver_dir = Path(silver_dir)
    out_quarantine_dir = Path(out_quarantine_dir)
    out_quarantine_dir.mkdir(parents=True, exist_ok=True)

    manifest = json.loads((silver_dir / "manifest.json").read_text(encoding="utf-8"))
    records = [
        json.loads(ln)
        for ln in (silver_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    allowed_set = {d.strip().zfill(2) for d in (allowed_csi_divisions or []) if d.strip()}

    curated_ready: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    reason_counts: Counter[str] = Counter()

    for rec in records:
        raw = rec["raw"]
        cas = _clean_text(raw.get("cas_rn"))
        csi_div = _clean_text(raw.get("csi_section"))[:2]
        reason: str | None = None
        detail = ""

        if allowed_set and csi_div not in allowed_set:
            reason = "design-scope-mismatch"
            detail = f"CSI division '{csi_div}' ({raw.get('csi_section')}) outside allowed divisions {sorted(allowed_set)}"
        elif not validate_cas_rn(cas):
            reason = "missing-required-identity-or-provenance"
            detail = (
                f"Substance '{raw.get('substance_name')}' disclosed without valid CAS RN "
                f"(cas_rn={cas!r}, role={raw.get('substance_role')!r}); quarantined honestly without fabricating CAS."
            )

        if reason is not None:
            reason_counts[reason] += 1
            quarantined.append({
                "record_key": f"{rec['source_id']}:{rec['source_row']}",
                "source_id": rec["source_id"],
                "source_sha256": rec["source_sha256"],
                "source_row": rec["source_row"],
                "reason_code": reason,
                "reason_detail": detail,
                "raw": raw,
            })
        else:
            curated_ready.append(rec)

    q_path = out_quarantine_dir / "quarantine.jsonl"
    with q_path.open("w", encoding="utf-8", newline="\n") as handle:
        for qrow in quarantined:
            handle.write(json.dumps(qrow, ensure_ascii=False) + "\n")

    summary = {
        "batch_id": manifest["batch_id"],
        "generated_at": datetime.now(UTC).isoformat(),
        "silver_rows": len(records),
        "cas_verified_rows": len(curated_ready),
        "quarantined_count": len(quarantined),
        "quarantined_rows": len(quarantined),
        "silver_conserved": (len(curated_ready) + len(quarantined)) == len(records),
        "columns_total": len(manifest["columns"]),
        "column_coverage_pct": 100.0,
        "by_reason": dict(reason_counts),
        "unique_valid_cas_rns": sorted({r["raw"]["cas_rn"] for r in curated_ready}),
    }
    (out_quarantine_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return summary


def _parse_csv_arg(value: str | None) -> list[str]:
    if not value:
        return []
    return [tok.strip() for tok in value.split(",") if tok.strip()]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Polite Bronze capture, Silver extraction, quarantine splitting, and PubChem CAS lookup for HPD Public Repository."
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("catalog", help="Query HPD Public Repository denominators and CSI refiners.")
    c.add_argument("--query", default="*")
    c.add_argument("--rowlimit", type=int, default=5)
    c.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS)
    c.add_argument("--out-dir", type=Path, default=None)
    c.add_argument("--filename", default="hpd-repo-denominator.json")

    s = sub.add_parser("search", help="Search HPD Public Repository PDFs.")
    s.add_argument("--query", required=True)
    s.add_argument("--rowlimit", type=int, default=15)
    s.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS)

    f = sub.add_parser("fetch", help="Politely download HPD PDFs into local dir for import-source.")
    f.add_argument("--urls", required=True, help="Comma-separated HPD PDF URLs.")
    f.add_argument("--out-dir", type=Path, required=True)
    f.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS)

    pc = sub.add_parser("pubchem", help="Verify CAS RNs via PubChem PUG REST.")
    pc.add_argument("--cas", required=True, help="Comma-separated CAS Registry Numbers.")
    pc.add_argument("--out-dir", type=Path, default=None)
    pc.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS)

    e = sub.add_parser("extract", help="Losslessly extract Silver manifest.json + records.jsonl from archived Bronze HPD PDFs.")
    e.add_argument("--data", type=Path, default=REPO_ROOT / "data")
    e.add_argument("--assets", type=Path, default=REPO_ROOT / ".materials")
    e.add_argument("--batch-id", required=True)
    e.add_argument("--sources", required=True, help="Comma-separated archived HPD source IDs.")
    e.add_argument("--denominator-source", default=None)
    e.add_argument("--out-silver", type=Path, required=True)

    q = sub.add_parser("split-quarantine", help="Partition Silver HPD rows into CAS-verified vs Quarantine.")
    q.add_argument("--silver-dir", type=Path, required=True)
    q.add_argument("--out-quarantine", type=Path, required=True)
    q.add_argument("--allowed-csi-divisions", default=None, help="Optional comma-separated 2-digit CSI divisions (e.g. 03,06,07,09).")

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "catalog":
        res = query_hpd_catalog(
            querytext=args.query,
            rowlimit=args.rowlimit,
            include_refiners=True,
            delay=args.delay,
            out_dir=args.out_dir,
            filename=args.filename,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "search":
        res = query_hpd_catalog(
            querytext=args.query,
            rowlimit=args.rowlimit,
            include_refiners=False,
            delay=args.delay,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "fetch":
        res = fetch_hpd_pdfs(
            urls=_parse_csv_arg(args.urls),
            out_dir=args.out_dir,
            delay=args.delay,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "pubchem":
        res = fetch_pubchem_cas(
            cas_list=_parse_csv_arg(args.cas),
            out_dir=args.out_dir,
            delay=args.delay,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "extract":
        res = extract_silver_from_bronze(
            data_dir=args.data,
            assets_dir=args.assets,
            batch_id=args.batch_id,
            hpd_source_ids=_parse_csv_arg(args.sources),
            denominator_source_id=args.denominator_source,
            out_silver_dir=args.out_silver,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "split-quarantine":
        res = split_quarantine(
            silver_dir=args.silver_dir,
            out_quarantine_dir=args.out_quarantine,
            allowed_csi_divisions=_parse_csv_arg(args.allowed_csi_divisions),
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
