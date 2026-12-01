"""Polite Bronze primary capture and lossless Bronze-to-Silver extractor for public EPD / openEPD registries.

Supported unauthenticated primary channels:
1. ILCD+EPD / soda4LCA REST JSON APIs (EN 15804+A2 / A1):
   - EPD International / Environdec (https://data.environdec.com/resource)
   - ÖKOBAUDAT (https://oekobaudat.de/OEKOBAU.DAT/resource, default datastock OBD_2024_III)
   - IBU.data (https://ibudata.lca-data.com/resource, default datastock PUBLIC)
   - EPD Norge (https://epdnorway.lca-data.com/resource, default datastock PUBLIC)
   - Kiwa (https://kiwa.lca-data.com/resource, default datastock PUBLIC)
2. Smart EPD public library (North American ISO 21930 / openEPD-categorized v1 HTML + JSON-LD):
   - https://app.smartepd.com/epd-library/all and https://app.smartepd.com/epd-library/<24-hex>
3. Native openEPD JSON documents (cchangelabs/openepd schema, single object or list/bundle).
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from building_materials.model import EN15804_SCOPE_RE, MAX_ASSET_BYTES
from building_materials.sources import asset_path

USER_AGENT = (
    "BuildingMaterialsGraph/2.0 "
    "(openEPD-Catalog-Ingestion; polite-rate-limited-capture)"
)

MIN_DELAY_SECONDS = 1.0
DEFAULT_DELAY_SECONDS = 1.5
DEFAULT_TIMEOUT_SECONDS = 25.0
DEFAULT_RETRIES = 3

# Hard chunk cap safely below building_materials.model.MAX_ASSET_BYTES (32 MiB)
MAX_BUNDLE_BYTES = 24 * 1024 * 1024

SMART_EPD_LIBRARY_URL = "https://app.smartepd.com/epd-library/all"
SMART_EPD_DETAIL_TEMPLATE = "https://app.smartepd.com/epd-library/{epd_id}"
SMART_EPD_V1_ID_RE = re.compile(r"/epd-library/([0-9a-f]{24})$")
SMART_EPD_V2_ID_RE = re.compile(r"/v2/epd-library/([0-9a-f-]{36})$")

ILCD_REGISTRIES: dict[str, dict[str, Any]] = {
    "environdec": {
        "name": "EPD International (Environdec)",
        "issuer": "EPD International AB",
        "base_url": "https://data.environdec.com/resource",
        "default_datastock": None,
        "slug_prefix": "environdec",
    },
    "oekobaudat": {
        "name": "ÖKOBAUDAT (BMWSB)",
        "issuer": "German Federal Ministry for Housing, Urban Development and Building (BMWSB)",
        "base_url": "https://oekobaudat.de/OEKOBAU.DAT/resource",
        "default_datastock": "bca3670a-8dcf-44d0-be1f-0633d9ba1a75",  # OBD_2024_III
        "default_datastock_name": "OBD_2024_III",
        "slug_prefix": "oekobaudat",
    },
    "ibu": {
        "name": "IBU.data (Institut Bauen und Umwelt)",
        "issuer": "Institut Bauen und Umwelt e.V. (IBU)",
        "base_url": "https://ibudata.lca-data.com/resource",
        "default_datastock": "7f92c48a-07c6-4a0c-91fd-4166e6138402",  # PUBLIC
        "default_datastock_name": "PUBLIC",
        "slug_prefix": "ibu",
    },
    "epdnorway": {
        "name": "EPD-Norway (EPD Norge)",
        "issuer": "EPD-Norway",
        "base_url": "https://epdnorway.lca-data.com/resource",
        "default_datastock": "91413340-7bf0-4f88-a952-0f91cba685df",  # PUBLIC
        "default_datastock_name": "PUBLIC",
        "slug_prefix": "epdnorway",
    },
    "kiwa": {
        "name": "Kiwa-Ecobility Experts",
        "issuer": "Kiwa-Ecobility Experts",
        "base_url": "https://kiwa.lca-data.com/resource",
        "default_datastock": "8d78d1a5-b2bf-43df-87dd-138b397f9fb0",  # PUBLIC
        "default_datastock_name": "PUBLIC",
        "slug_prefix": "kiwa",
    },
}

CORE_SILVER_COLUMNS: tuple[str, ...] = (
    "epd_id",
    "source_uuid",
    "product_name",
    "manufacturer",
    "plant",
    "category",
    "sub_type",
    "declared_unit",
    "declared_unit_value",
    "declared_unit_unit",
    "pcr",
    "compliance_standard",
    "program_operator",
    "geography",
    "reference_year",
    "valid_until",
    "service_life",
    "gwp_a1_a3",
    "gwp_fossil_a1_a3",
    "gwp_biogenic_a1_a3",
    "gwp_luluc_a1_a3",
    "gwp_a4",
    "gwp_a5",
    "gwp_c1",
    "gwp_c2",
    "gwp_c3",
    "gwp_c4",
    "gwp_d",
    "gwp_unit",
    "density",
    "areal_mass",
    "thickness",
    "thermal_conductivity",
    "r_value",
    "compressive_strength",
    "sri",
    "voc_content",
    "recycled_content",
    "mass_per_declared_unit",
)

MONTH_DATE_RE = re.compile(
    r"^(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s+(\d{4})$",
    re.I,
)
ISO_DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
YEAR_ONLY_RE = re.compile(r"^(\d{4})$")
NUM_UNIT_RE = re.compile(r"^([+-]?\d[\d,]*(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*(.*)$")


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return re.sub(r"-{2,}", "-", cleaned)


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\xa0", " ")).strip()


def _pick_lang(items: Any, preferred: tuple[str, ...] = ("en", "de")) -> str:
    """Extract preferred language string verbatim from ILCD multilingual list/dict."""
    if items is None:
        return ""
    if isinstance(items, str):
        return items.strip()
    if isinstance(items, dict):
        if "value" in items and isinstance(items["value"], str):
            return items["value"].strip()
        if "lstrings" in items and isinstance(items["lstrings"], list):
            return _pick_lang(items["lstrings"], preferred)
        return ""
    if isinstance(items, list):
        by_lang: dict[str, str] = {}
        first_non_empty = ""
        for entry in items:
            if isinstance(entry, dict):
                val = entry.get("value")
                if isinstance(val, str) and val.strip():
                    lang = str(entry.get("lang") or "").lower()
                    if not first_non_empty:
                        first_non_empty = val.strip()
                    if lang and lang not in by_lang:
                        by_lang[lang] = val.strip()
            elif isinstance(entry, str) and entry.strip() and not first_non_empty:
                first_non_empty = entry.strip()
        for lang in preferred:
            if lang in by_lang:
                return by_lang[lang]
        return first_non_empty
    return str(items).strip()


def _normalize_date_iso(raw_val: str) -> str:
    """Convert raw valid_until string (YYYY, YYYY-MM-DD*, Month D, YYYY) into YYYY-MM-DD for context."""
    s = _clean_text(raw_val)
    if not s:
        return ""
    m_iso = ISO_DATE_PREFIX_RE.match(s)
    if m_iso:
        return m_iso.group(1)
    m_yr = YEAR_ONLY_RE.match(s)
    if m_yr:
        return f"{m_yr.group(1)}-12-31"
    m_mon = MONTH_DATE_RE.match(s)
    if m_mon:
        try:
            dt = datetime.strptime(f"{m_mon.group(1)} {int(m_mon.group(2))}, {m_mon.group(3)}", "%B %d, %Y")
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            return ""
    return ""


KG_CO2E_UNIT_RE = re.compile(r"^\s*kg\s*(?:co\s*_?\(?2\)?|carbon\s+dioxide)", re.I)


def _is_kg_co2e_unit(gwp_unit_raw: str) -> bool:
    s = _clean_text(gwp_unit_raw)
    if not s:
        return False
    return bool(KG_CO2E_UNIT_RE.search(s))


def _normalize_module_header(header_cell: str) -> str:
    s = _clean_text(header_cell).upper()
    s = re.sub(r"[\u2010-\u2015\u2212]", "-", s)
    s = re.sub(r"\s*-\s*", "-", s)
    if s in {"A1A2A3", "A1-A2-A3", "A1,A2,A3", "A1+A2+A3"}:
        return "A1-A3"
    return s


def _infer_declared_unit_and_gwp_unit(
    declared_unit_raw: str,
    val_raw: str,
    unit_raw: str,
    gwp_unit_raw: str = "",
) -> tuple[str, str, bool]:
    """Return (declared_unit_norm, gwp_si_unit, gwp_unit_is_kg_co2e).

    gwp_si_unit is an exact SI_CONVERSIONS key when gwp_unit_raw is compatible with kg CO2e
    (or blank); if gwp_unit_raw explicitly specifies a non-kg unit (e.g. 't CO2e' or 'g CO2e'),
    gwp_si_unit is cleared to '' so mapping standardPredicates/contextPredicates quarantine it.
    """
    u_low = _clean_text(unit_raw).lower().replace("²", "2").replace("³", "3").replace("^", "")
    du_low = _clean_text(declared_unit_raw).lower().replace("²", "2").replace("³", "3").replace("^", "")
    try:
        v_num = float(val_raw.replace(",", "")) if _clean_text(val_raw) else None
    except ValueError:
        v_num = None

    gwp_u_clean = _clean_text(gwp_unit_raw)
    is_kg_co2e = _is_kg_co2e_unit(gwp_u_clean)
    non_kg_explicit = bool(gwp_u_clean) and not is_kg_co2e

    def _finish(norm: str, si_unit: str) -> tuple[str, str, bool]:
        return norm, ("" if non_kg_explicit else si_unit), is_kg_co2e

    # Area: 1 m2 / 1 qm
    if u_low in {"m2", "qm", "sq m", "sqm"} or re.match(r"^1(?:\.0+)?\s*(?:m2|qm)\b", du_low):
        if v_num is None or abs(v_num - 1.0) < 1e-6:
            return _finish("1 m²", "kg CO2e/m²")
        return _finish(f"{val_raw} m²", "kg CO2e")

    # Volume: 1 m3
    if u_low in {"m3", "cbm"} or re.match(r"^1(?:\.0+)?\s*m3\b", du_low):
        if v_num is None or abs(v_num - 1.0) < 1e-6:
            return _finish("1 m³", "kg CO2e/m³")
        return _finish(f"{val_raw} m³", "kg CO2e")

    # Mass: 1 metric tonne (excluding bare US short "ton") / 1000 kg / 1 kg
    if u_low in {"t", "tonne", "metric ton", "mt"} or re.match(r"^1(?:\.0+)?\s*(?:t|tonne|metric ton)\b", du_low):
        if v_num is None or abs(v_num - 1.0) < 1e-6:
            return _finish("1 t", "kg CO2e/t")
        return _finish(f"{val_raw} t", "kg CO2e")
    if u_low == "kg" or re.match(r"^(?:1000|1,000|1)(?:\.0+)?\s*kg\b", du_low):
        if v_num is not None and abs(v_num - 1000.0) < 1e-6:
            return _finish("1 t", "kg CO2e/t")
        if v_num is None or abs(v_num - 1.0) < 1e-6:
            if "1000 kg" in du_low or "1,000 kg" in du_low:
                return _finish("1 t", "kg CO2e/t")
            return _finish("1 kg", "kg CO2e/kg")
        return _finish(f"{val_raw} kg", "kg CO2e")

    # North American gypsum / sheathing 1,000 ft2 (MSF) or 1000 sqft
    if re.search(r"1[,.]?000\s*(?:ft2|sqft|sq\.?\s*ft)", du_low):
        return _finish("1,000 ft²", "kg CO2e")

    # North American ready-mix 1 yd3 / 1 cy
    if re.search(r"\b1(?:\.0+)?\s*(?:yd3|cy|cubic yard)", du_low):
        return _finish("1 yd³", "kg CO2e")

    # Linear / piece / short-ton / generic declared unit -> kg CO2e with explicit quantity.basis
    norm = _clean_text(declared_unit_raw) or (f"{val_raw} {unit_raw}".strip() if val_raw or unit_raw else "1 declared unit")
    return _finish(norm, "kg CO2e")


def _extract_geo_from_plant(plant: str) -> str:
    low = plant.lower()
    if not low:
        return ""
    if "usa" in low or "united states" in low or re.search(r",\s*(?:al|ak|az|ar|ca|co|ct|de|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)\s+\d{5}", low):
        return "US"
    if "canada" in low or re.search(r",\s*(?:ab|bc|mb|nb|nl|ns|nt|nu|on|pe|qc|sk|yt)\b", low):
        return "CA"
    if "mexico" in low:
        return "MX"
    return ""


class PoliteHttpSession:
    """Rate-limited HTTP client enforcing >= 1.0 s delay per host with exponential backoff."""

    def __init__(
        self,
        *,
        delay: float = DEFAULT_DELAY_SECONDS,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        retries: int = DEFAULT_RETRIES,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.delay = max(MIN_DELAY_SECONDS, float(delay))
        self.timeout = float(timeout)
        self.retries = max(1, int(retries))
        self.user_agent = user_agent
        self._last_request_at: float | None = None

    def _throttle(self) -> None:
        if self._last_request_at is not None:
            elapsed = time.monotonic() - self._last_request_at
            remaining = self.delay - elapsed
            if remaining > 0:
                time.sleep(remaining)

    def get(self, url: str, *, accept: str = "application/json, text/html, */*;q=0.8") -> tuple[bytes, str, dict[str, str]]:
        headers = {
            "User-Agent": self.user_agent,
            "Accept": accept,
            "Accept-Language": "en-US,en;q=0.9",
        }
        last_exc: Exception | None = None
        for attempt in range(1, self.retries + 1):
            self._throttle()
            req = Request(url, headers=headers, method="GET")
            try:
                self._last_request_at = time.monotonic()
                with urlopen(req, timeout=self.timeout) as resp:
                    payload = resp.read(MAX_ASSET_BYTES + 1)
                    if len(payload) > MAX_ASSET_BYTES:
                        raise ValueError(f"Response from {url} exceeded MAX_ASSET_BYTES ({MAX_ASSET_BYTES})")
                    final_url = resp.geturl()
                    resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                return payload, final_url, resp_headers
            except (HTTPError, URLError, TimeoutError, ValueError) as exc:
                last_exc = exc
                if isinstance(exc, HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                    raise
                if isinstance(exc, ValueError):
                    raise
                if attempt < self.retries:
                    backoff = min(16.0, 2.0 ** attempt)
                    time.sleep(backoff)
        assert last_exc is not None
        raise last_exc


# ---------------------------------------------------------------------------
# Bronze Discovery & Capture (ILCD+EPD soda4LCA + Smart EPD + openEPD URL)
# ---------------------------------------------------------------------------

def _ilcd_processes_endpoint(registry_key: str, datastock: str | None) -> tuple[dict[str, Any], str]:
    if registry_key not in ILCD_REGISTRIES:
        raise ValueError(f"Unknown ILCD registry '{registry_key}'. Choose from: {', '.join(sorted(ILCD_REGISTRIES))}")
    cfg = ILCD_REGISTRIES[registry_key]
    ds = cfg["default_datastock"] if datastock is None else (datastock.strip() or None)
    base = cfg["base_url"]
    if ds:
        return cfg, f"{base}/datastocks/{ds}/processes"
    return cfg, f"{base}/processes"


def query_ilcd_catalog(
    *,
    registry: str,
    datastock: str | None = None,
    query: str | None = None,
    classific: str | None = None,
    owner: str | None = None,
    geo: str | None = None,
    sub_type: str | None = None,
    limit: int = 50,
    page_size: int = 200,
    max_scan: int = 2000,
    delay: float = DEFAULT_DELAY_SECONDS,
    out_dir: Path | None = None,
    batch_slug: str | None = None,
) -> dict[str, Any]:
    """Query a public ILCD+EPD soda4LCA registry and optionally save verbatim Bronze search JSON."""
    cfg, list_endpoint = _ilcd_processes_endpoint(registry, datastock)
    session = PoliteHttpSession(delay=delay)

    params: dict[str, Any] = {"format": "json", "pageSize": min(200, max(1, int(page_size)))}
    if query:
        params["search"] = "true"
        params["name"] = query
    elif owner or geo or classific:
        params["search"] = "true"
    if geo and len(geo) <= 5:
        params["location"] = geo

    # Total denominator for the datastock/registry (unfiltered)
    tot_url = f"{list_endpoint}?format=json&pageSize=1"
    tot_bytes, _, _ = session.get(tot_url, accept="application/json")
    registry_total = int(json.loads(tot_bytes.decode("utf-8", errors="replace")).get("totalCount") or 0)

    scanned: list[dict[str, Any]] = []
    matched: list[dict[str, Any]] = []
    saved_pages: list[dict[str, Any]] = []
    total_query_count = 0
    start_index = 0
    page_num = 0

    owner_low = (owner or "").strip().lower()
    cls_low = (classific or "").strip().lower()
    geo_low = (geo or "").strip().lower()
    sub_low = (sub_type or "").strip().lower()

    while len(scanned) < max_scan:
        page_params = {**params, "startIndex": start_index}
        url = f"{list_endpoint}?{urlencode(page_params)}"
        payload, _, _ = session.get(url, accept="application/json")
        page_obj = json.loads(payload.decode("utf-8", errors="replace"))
        page_num += 1
        if page_num == 1:
            total_query_count = int(page_obj.get("totalCount") or 0)
        rows = page_obj.get("data") or []
        if not rows:
            break

        if out_dir is not None and page_num == 1:
            out_dir.mkdir(parents=True, exist_ok=True)
            slug_part = _slugify(batch_slug or query or classific or owner or "catalog") or "catalog"
            fname = f"{cfg['slug_prefix']}_{slug_part}_search_p{page_num}.json"
            fpath = out_dir / fname
            fpath.write_bytes(payload)
            saved_pages.append({
                "role": "denominator_catalog",
                "suggested_id": f"{cfg['slug_prefix']}.{slug_part}-search-p{page_num}",
                "file": str(fpath),
                "url": url,
                "title": f"{cfg['name']} Catalog Search ({query or classific or owner or 'all'}) Page {page_num}",
                "issuer": cfg["issuer"],
                "bytes": len(payload),
                "total_count": total_query_count,
            })

        scanned.extend(rows)
        for row in rows:
            if owner_low and owner_low not in str(row.get("owner") or "").lower():
                continue
            if cls_low and cls_low not in str(row.get("classific") or "").lower():
                continue
            if geo_low and geo_low not in str(row.get("geo") or "").lower():
                continue
            if sub_low and sub_low not in str(row.get("subType") or "").lower():
                continue
            matched.append({
                "uuid": row.get("uuid"),
                "name": row.get("name"),
                "owner": row.get("owner"),
                "geo": row.get("geo"),
                "classific": row.get("classific"),
                "sub_type": row.get("subType"),
                "valid_until": row.get("validUntil"),
                "reg_no": row.get("regNo"),
                "detail_url": f"{cfg['base_url']}/processes/{row.get('uuid')}?format=json&view=extended",
            })
            if len(matched) >= limit and not (owner_low or cls_low or sub_low):
                break

        if len(matched) >= limit and not (owner_low or cls_low or sub_low):
            break
        start_index += len(rows)
        if start_index >= total_query_count:
            break

    owner_counts = Counter(m["owner"] or "Unknown" for m in matched)
    return {
        "registry": cfg["name"],
        "registry_key": registry,
        "datastock": datastock if datastock is not None else cfg["default_datastock"],
        "registry_total_epds": registry_total,
        "query_total_count": total_query_count,
        "scanned_count": len(scanned),
        "matched_count": len(matched),
        "top_owners": owner_counts.most_common(20),
        "items": matched[:limit],
        "saved_denominator_artifacts": saved_pages,
    }


def query_smartepd_catalog(
    *,
    owner: str | None = None,
    query: str | None = None,
    limit: int = 50,
    delay: float = DEFAULT_DELAY_SECONDS,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Query the public Smart EPD library (/epd-library/all) and optionally archive it for denominator proof."""
    session = PoliteHttpSession(delay=delay)
    payload, _, _ = session.get(SMART_EPD_LIBRARY_URL, accept="text/html,application/xhtml+xml,*/*;q=0.8")
    html_text = payload.decode("utf-8", errors="replace")

    saved_artifacts: list[dict[str, Any]] = []
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        fpath = out_dir / "smartepd_epd_library_all.html"
        fpath.write_bytes(payload)
        saved_artifacts.append({
            "role": "denominator_catalog",
            "suggested_id": "smartepd.epd-library-all",
            "file": str(fpath),
            "url": SMART_EPD_LIBRARY_URL,
            "title": "Smart EPD Public EPD Library Index",
            "issuer": "Smart EPD",
            "bytes": len(payload),
        })

    items = _parse_smartepd_index_html(html_text)
    owner_low = (owner or "").strip().lower()
    query_low = (query or "").strip().lower()

    matched = [
        it for it in items
        if (not owner_low or owner_low in it["manufacturer"].lower())
        and (not query_low or query_low in f"{it['manufacturer']} {it['name']}".lower())
    ]
    v1_count = sum(1 for it in items if it["version"] == "v1")
    v2_count = sum(1 for it in items if it["version"] == "v2")
    owner_counts = Counter(it["manufacturer"] for it in matched)

    return {
        "registry": "Smart EPD",
        "registry_key": "smartepd",
        "registry_total_epds": len(items),
        "v1_structured_html_count": v1_count,
        "v2_spa_count": v2_count,
        "total_manufacturers": len({it["manufacturer"] for it in items}),
        "matched_count": len(matched),
        "top_owners": owner_counts.most_common(25),
        "items": matched[:limit],
        "saved_denominator_artifacts": saved_artifacts,
    }


def _parse_smartepd_index_html(html_text: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html_text, "lxml")
    items: list[dict[str, Any]] = []
    cur_mfr = "Unknown"
    seen_hrefs: set[str] = set()
    for el in soup.find_all(["h2", "h3", "a"]):
        if el.name in ("h2", "h3"):
            txt = _clean_text(el.get_text(" ", strip=True))
            if txt and txt.lower() not in {"manufacturers", "smart epd", "epd library"}:
                cur_mfr = txt
        elif el.name == "a" and el.get("href"):
            href = el["href"].strip()
            if href in seen_hrefs:
                continue
            m1 = SMART_EPD_V1_ID_RE.search(href)
            m2 = SMART_EPD_V2_ID_RE.search(href)
            if m1:
                seen_hrefs.add(href)
                items.append({
                    "id": m1.group(1),
                    "version": "v1",
                    "manufacturer": cur_mfr,
                    "name": _clean_text(el.get_text(" ", strip=True)),
                    "detail_url": href if href.startswith("http") else f"https://app.smartepd.com{href}",
                })
            elif m2:
                seen_hrefs.add(href)
                items.append({
                    "id": m2.group(1),
                    "version": "v2",
                    "manufacturer": cur_mfr,
                    "name": _clean_text(el.get_text(" ", strip=True)),
                    "detail_url": href if href.startswith("http") else f"https://app.smartepd.com{href}",
                })
    return items


def fetch_ilcd_epds(
    *,
    registry: str,
    out_dir: Path,
    batch_slug: str,
    uuids: list[str] | None = None,
    datastock: str | None = None,
    query: str | None = None,
    classific: str | None = None,
    owner: str | None = None,
    geo: str | None = None,
    sub_type: str | None = None,
    max_epds: int = 20,
    delay: float = DEFAULT_DELAY_SECONDS,
    include_denominator: bool = True,
) -> dict[str, Any]:
    """Politely capture verbatim ILCD+EPD extended JSON Bronze artifacts (<= 32 MiB each)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg, _ = _ilcd_processes_endpoint(registry, datastock)
    batch_clean = _slugify(batch_slug)
    artifacts: list[dict[str, Any]] = []
    registry_total: int | None = None
    query_total: int | None = None

    target_uuids = [u.strip() for u in (uuids or []) if u.strip()]
    if not target_uuids:
        cat = query_ilcd_catalog(
            registry=registry,
            datastock=datastock,
            query=query,
            classific=classific,
            owner=owner,
            geo=geo,
            sub_type=sub_type,
            limit=max_epds,
            delay=delay,
            out_dir=out_dir if include_denominator else None,
            batch_slug=batch_clean,
        )
        registry_total = cat["registry_total_epds"]
        query_total = cat["query_total_count"]
        artifacts.extend(cat["saved_denominator_artifacts"])
        target_uuids = [it["uuid"] for it in cat["items"] if it.get("uuid")]

    if not target_uuids:
        raise ValueError("No ILCD+EPD UUIDs provided or matched by query filters.")

    session = PoliteHttpSession(delay=delay)
    for uuid in target_uuids[:max_epds]:
        url = f"{cfg['base_url']}/processes/{uuid}?format=json&view=extended"
        payload, _, _ = session.get(url, accept="application/json")
        if not payload or len(payload) > MAX_ASSET_BYTES:
            raise ValueError(f"Captured EPD {uuid} has invalid size {len(payload)} bytes")
        doc = json.loads(payload.decode("utf-8", errors="replace"))
        pi = doc.get("processInformation", {})
        base_name = _pick_lang(pi.get("dataSetInformation", {}).get("name", {}).get("baseName")) or uuid
        pub = doc.get("administrativeInformation", {}).get("publicationAndOwnership", {})
        reg_no = _clean_text(pub.get("registrationNumber"))
        owner_name = _pick_lang(pub.get("referenceToOwnershipOfDataSet", {}).get("shortDescription"))
        short_uuid = _slugify(uuid)[:8]

        fpath = out_dir / f"{cfg['slug_prefix']}_{batch_clean}_{short_uuid}.json"
        fpath.write_bytes(payload)
        artifacts.append({
            "role": "epd_record",
            "uuid": uuid,
            "reg_no": reg_no,
            "owner": owner_name,
            "product_name": base_name,
            "suggested_id": f"{cfg['slug_prefix']}.{batch_clean}-{short_uuid}",
            "file": str(fpath),
            "url": url,
            "title": f"{cfg['name']} EPD — {base_name}" + (f" ({reg_no})" if reg_no else ""),
            "issuer": cfg["issuer"],
            "revision": str(pi.get("time", {}).get("referenceYear") or ""),
            "bytes": len(payload),
        })

    index = {
        "captured_at": datetime.now(UTC).isoformat(),
        "registry": cfg["name"],
        "registry_key": registry,
        "datastock": datastock if datastock is not None else cfg["default_datastock"],
        "batch_slug": batch_clean,
        "registry_total_epds": registry_total,
        "query_total_count": query_total,
        "captured_epds": sum(1 for a in artifacts if a["role"] == "epd_record"),
        "artifacts": artifacts,
    }
    (out_dir / "capture_index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return index


def fetch_smartepd_epds(
    *,
    out_dir: Path,
    batch_slug: str,
    ids: list[str] | None = None,
    owner: str | None = None,
    query: str | None = None,
    max_epds: int = 20,
    delay: float = DEFAULT_DELAY_SECONDS,
    include_denominator: bool = True,
) -> dict[str, Any]:
    """Politely capture verbatim Smart EPD v1 detail HTML pages (<= 32 MiB each)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    batch_clean = _slugify(batch_slug)
    artifacts: list[dict[str, Any]] = []
    skipped_v2: list[dict[str, Any]] = []
    registry_total: int | None = None
    matched_count: int | None = None

    target_ids = [i.strip() for i in (ids or []) if i.strip()]
    if not target_ids:
        cat = query_smartepd_catalog(
            owner=owner,
            query=query,
            limit=max_epds * 2,
            delay=delay,
            out_dir=out_dir if include_denominator else None,
        )
        registry_total = cat["registry_total_epds"]
        matched_count = cat["matched_count"]
        artifacts.extend(cat["saved_denominator_artifacts"])
        for it in cat["items"]:
            if it["version"] == "v2":
                skipped_v2.append(it)
            else:
                target_ids.append(it["id"])

    if not target_ids:
        raise ValueError("No Smart EPD v1 24-hex IDs provided or matched (v2 SPA pages are skipped).")

    session = PoliteHttpSession(delay=delay)
    for eid in target_ids[:max_epds]:
        url = SMART_EPD_DETAIL_TEMPLATE.format(epd_id=eid)
        payload, _, _ = session.get(url, accept="text/html,application/xhtml+xml,*/*;q=0.8")
        if not payload or len(payload) > MAX_ASSET_BYTES:
            raise ValueError(f"Captured Smart EPD {eid} has invalid size {len(payload)} bytes")
        html_text = payload.decode("utf-8", errors="replace")
        parsed_raw, _ = _parse_smartepd_html(html_text)
        short_id = eid[-8:].lower()
        fpath = out_dir / f"smartepd_{batch_clean}_{short_id}.html"
        fpath.write_bytes(payload)
        title = parsed_raw.get("product_name") or eid
        decl_no = parsed_raw.get("epd_id") or eid
        artifacts.append({
            "role": "epd_record",
            "id": eid,
            "epd_id": decl_no,
            "owner": parsed_raw.get("manufacturer", ""),
            "product_name": title,
            "suggested_id": f"smartepd.{batch_clean}-{short_id}",
            "file": str(fpath),
            "url": url,
            "title": f"Smart EPD — {title} ({decl_no})",
            "issuer": "Smart EPD",
            "revision": parsed_raw.get("reference_year", ""),
            "bytes": len(payload),
        })

    index = {
        "captured_at": datetime.now(UTC).isoformat(),
        "registry": "Smart EPD",
        "registry_key": "smartepd",
        "batch_slug": batch_clean,
        "registry_total_epds": registry_total,
        "matched_count": matched_count,
        "captured_epds": sum(1 for a in artifacts if a["role"] == "epd_record"),
        "skipped_v2_spa": skipped_v2,
        "artifacts": artifacts,
    }
    (out_dir / "capture_index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return index


# ---------------------------------------------------------------------------
# Lossless Bronze Parsers (ILCD+EPD JSON, openEPD JSON, Smart EPD HTML)
# ---------------------------------------------------------------------------

def _extract_lcia_modules(lcia_entry: dict[str, Any], default_scenario: str | None) -> dict[str, str]:
    """Extract module -> verbatim string map from an ILCD+EPD LCIAResult entry."""
    anies = (lcia_entry.get("other") or {}).get("anies") or []
    by_mod_plain: dict[str, str] = {}
    by_mod_default: dict[str, str] = {}
    by_mod_any: dict[str, str] = {}

    for item in anies:
        if not isinstance(item, dict) or "module" not in item:
            continue
        mod = str(item.get("module") or "").strip().upper()
        val = item.get("value")
        if not mod or val is None:
            continue
        val_str = str(val).strip()
        if not val_str:
            continue
        scen = item.get("scenario")
        if scen is None or scen == "":
            by_mod_plain.setdefault(mod, val_str)
        elif default_scenario and str(scen) == default_scenario:
            by_mod_default.setdefault(mod, val_str)
        else:
            by_mod_any.setdefault(mod, val_str)

    merged: dict[str, str] = {}
    for mod in set(by_mod_any) | set(by_mod_default) | set(by_mod_plain):
        merged[mod] = by_mod_plain.get(mod) or by_mod_default.get(mod) or by_mod_any[mod]
    return merged


def _extract_lcia_unit(lcia_entry: dict[str, Any]) -> str:
    anies = (lcia_entry.get("other") or {}).get("anies") or []
    for item in anies:
        if isinstance(item, dict) and item.get("name") == "referenceToUnitGroupDataSet":
            val = item.get("value")
            if isinstance(val, dict):
                return _pick_lang(val.get("shortDescription"))
    return ""


def _parse_ilcd_process_dict(doc: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
    """Losslessly parse one ILCD+EPD extended process JSON object into (raw, context)."""
    pi = doc.get("processInformation") or {}
    dsi = pi.get("dataSetInformation") or {}
    name_obj = dsi.get("name") or {}
    base_name = _pick_lang(name_obj.get("baseName"))
    func_props = _pick_lang(name_obj.get("functionalUnitFlowProperties"))
    product_name = base_name or _clean_text(doc.get("name"))

    source_uuid = _clean_text(dsi.get("UUID") or doc.get("uuid"))
    ai = doc.get("administrativeInformation") or {}
    pub = ai.get("publicationAndOwnership") or {}
    reg_no = _clean_text(pub.get("registrationNumber"))
    epd_id = reg_no or source_uuid

    manufacturer = _pick_lang((pub.get("referenceToOwnershipOfDataSet") or {}).get("shortDescription"))
    reg_auth = _pick_lang((pub.get("referenceToRegistrationAuthority") or {}).get("shortDescription"))
    publisher = ""
    for an in (pub.get("other") or {}).get("anies") or []:
        if isinstance(an, dict) and an.get("name") == "referenceToPublisher":
            publisher = _pick_lang((an.get("value") or {}).get("shortDescription"))
            break
    program_operator = reg_auth or publisher

    # Classifications
    cls_paths: list[str] = []
    for cl in (dsi.get("classificationInformation") or {}).get("classification") or []:
        parts = [
            _clean_text(c.get("value"))
            for c in sorted(cl.get("class") or [], key=lambda x: int(x.get("level", 0)))
            if _clean_text(c.get("value"))
        ]
        if parts:
            cls_paths.append(" / ".join(parts))
    category = cls_paths[0] if cls_paths else ""

    # Default scenario (if scenarios are declared)
    default_scenario: str | None = None
    for an in (dsi.get("other") or {}).get("anies") or []:
        if isinstance(an, dict) and isinstance(an.get("scenario"), list):
            for sc in an["scenario"]:
                if isinstance(sc, dict) and sc.get("default") is True and sc.get("name"):
                    default_scenario = str(sc["name"])
                    break

    # Time & geography
    time_obj = pi.get("time") or {}
    ref_year = str(time_obj.get("referenceYear")) if time_obj.get("referenceYear") is not None else ""
    valid_until = str(time_obj.get("dataSetValidUntil")) if time_obj.get("dataSetValidUntil") is not None else ""
    geo_obj = (pi.get("geography") or {}).get("locationOfOperationSupplyOrProduction") or {}
    geography = _clean_text(geo_obj.get("location"))
    geo_desc = _pick_lang(geo_obj.get("descriptionOfRestrictions"))

    # Modelling, subType, PCR, compliance
    mv = doc.get("modellingAndValidation") or {}
    lci_m = mv.get("LCIMethodAndAllocation") or {}
    sub_type = ""
    for an in (lci_m.get("other") or {}).get("anies") or []:
        if isinstance(an, dict) and an.get("name") == "subType" and an.get("value"):
            sub_type = _clean_text(an["value"])
            break

    pcr_parts: list[str] = []
    for ref in lci_m.get("referenceToLCAMethodDetails") or []:
        sd = _pick_lang(ref.get("shortDescription"))
        if sd and sd not in pcr_parts:
            pcr_parts.append(sd)
    pcr = pcr_parts[0] if pcr_parts else ""

    comp_parts: list[str] = []
    for comp in (mv.get("complianceDeclarations") or {}).get("compliance") or []:
        sd = _pick_lang((comp.get("referenceToComplianceSystem") or {}).get("shortDescription"))
        if sd and sd not in comp_parts:
            comp_parts.append(sd)
    compliance_standard = comp_parts[0] if comp_parts else ""

    # Reference flow, declared unit, and materialProperties
    qref_ids = set((pi.get("quantitativeReference") or {}).get("referenceToReferenceFlow") or [])
    ref_ex: dict[str, Any] = {}
    for ex in (doc.get("exchanges") or {}).get("exchange") or []:
        if ex.get("referenceFlow") is True or ex.get("dataSetInternalID") in qref_ids:
            ref_ex = ex
            break

    ref_flow_name = _pick_lang((ref_ex.get("referenceToFlowDataSet") or {}).get("shortDescription"))
    declared_unit_val = ""
    declared_unit_unit = ""
    mass_per_du = ""
    flow_props = ref_ex.get("flowProperties") or []
    for fp in flow_props:
        if fp.get("referenceFlowProperty") is True:
            if fp.get("meanValue") is not None:
                declared_unit_val = str(fp["meanValue"]).strip()
            declared_unit_unit = _clean_text(fp.get("referenceUnit"))
        fp_name = _pick_lang(fp.get("name")).lower()
        if fp_name in {"mass", "masse"} and fp.get("meanValue") is not None and not mass_per_du:
            mass_per_du = str(fp["meanValue"]).strip()

    if not declared_unit_val and ref_ex.get("meanAmount") is not None:
        declared_unit_val = str(ref_ex["meanAmount"]).strip()

    declared_unit = f"{declared_unit_val} {declared_unit_unit}".strip() or func_props

    # Physical specs from materialProperties (verbatim raw values!)
    spec_fields: dict[str, str] = {
        "density": "",
        "areal_mass": "",
        "thickness": "",
        "thermal_conductivity": "",
        "r_value": "",
        "compressive_strength": "",
        "sri": "",
        "voc_content": "",
        "recycled_content": "",
        "mass_per_declared_unit": mass_per_du,
    }
    mat_prop_units: dict[str, str] = {}
    extra_raw: dict[str, str] = {}
    for mp in ref_ex.get("materialProperties") or []:
        mname = _clean_text(mp.get("name"))
        mval = _clean_text(mp.get("value"))
        munit = _clean_text(mp.get("unit"))
        if not mname or not mval:
            continue
        low = mname.lower()
        if "density" in low or "rohdichte" in low:
            spec_fields["density"] = spec_fields["density"] or mval
            mat_prop_units.setdefault("density", munit)
        elif "grammage" in low or "flächengewicht" in low or "areal" in low or "basis weight" in low:
            spec_fields["areal_mass"] = spec_fields["areal_mass"] or mval
            mat_prop_units.setdefault("areal_mass", munit)
        elif "thickness" in low or "dicke" in low:
            spec_fields["thickness"] = spec_fields["thickness"] or mval
            mat_prop_units.setdefault("thickness", munit)
        elif "conductivity" in low or "lambda" in low or "wärmeleitfähigkeit" in low:
            spec_fields["thermal_conductivity"] = spec_fields["thermal_conductivity"] or mval
            mat_prop_units.setdefault("thermal_conductivity", munit)
        elif "r-value" in low or "thermal resistance" in low or "wärmedurchlasswiderstand" in low:
            spec_fields["r_value"] = spec_fields["r_value"] or mval
            mat_prop_units.setdefault("r_value", munit)
        elif "compressive" in low or "druckfestigkeit" in low:
            spec_fields["compressive_strength"] = spec_fields["compressive_strength"] or mval
            mat_prop_units.setdefault("compressive_strength", munit)
        elif "conversion factor to 1 kg" in low or "weight per piece" in low:
            spec_fields["mass_per_declared_unit"] = spec_fields["mass_per_declared_unit"] or mval
            mat_prop_units.setdefault("mass_per_declared_unit", munit)
        else:
            extra_key = f"spec_{_slugify(mname).replace('-', '_')}"
            if extra_key not in CORE_SILVER_COLUMNS:
                extra_raw[extra_key] = mval
                if munit:
                    mat_prop_units[extra_key] = munit

    # Reference Service Life (RSL) if declared in technology.other.anies
    service_life = ""
    for an in ((pi.get("technology") or {}).get("other") or {}).get("anies") or []:
        if isinstance(an, dict) and "servicelife" in str(an.get("name") or "").lower():
            val = an.get("value")
            if isinstance(val, dict):
                service_life = _clean_text(val.get("referenceServiceLife") or val.get("value"))
            elif val is not None:
                service_life = _clean_text(val)
            if service_life:
                break

    # LCIA GWP extraction (verbatim strings!)
    gwp_total_mods: dict[str, str] = {}
    gwp_fossil_mods: dict[str, str] = {}
    gwp_biogenic_mods: dict[str, str] = {}
    gwp_luluc_mods: dict[str, str] = {}
    gwp_legacy_mods: dict[str, str] = {}
    gwp_unit = ""
    gwp_indicator_name = ""

    for res in (doc.get("LCIAResults") or {}).get("LCIAResult") or []:
        sname = _pick_lang((res.get("referenceToLCIAMethodDataSet") or {}).get("shortDescription"))
        slow = sname.lower()
        if "gwp" not in slow and "global warming" not in slow and "treibhauspotenzial" not in slow:
            continue
        mods = _extract_lcia_modules(res, default_scenario)
        unit_str = _extract_lcia_unit(res)
        if "fossil" in slow:
            if not gwp_fossil_mods:
                gwp_fossil_mods = mods
                gwp_unit = gwp_unit or unit_str
        elif ("biogenic" in slow or "biogen" in slow) and "excl" not in slow and "iobc" not in slow:
            if not gwp_biogenic_mods:
                gwp_biogenic_mods = mods
                gwp_unit = gwp_unit or unit_str
        elif "luluc" in slow or "land use" in slow:
            if not gwp_luluc_mods:
                gwp_luluc_mods = mods
                gwp_unit = gwp_unit or unit_str
        elif "total" in slow:
            if not gwp_total_mods:
                gwp_total_mods = mods
                gwp_unit = unit_str or gwp_unit
                gwp_indicator_name = sname
        elif "ghg" not in slow and "iobc" not in slow and "excl" not in slow:
            if not gwp_legacy_mods:
                gwp_legacy_mods = mods
                gwp_unit = gwp_unit or unit_str
                if not gwp_indicator_name:
                    gwp_indicator_name = sname

    primary_gwp = gwp_total_mods or gwp_legacy_mods or gwp_fossil_mods
    if not gwp_indicator_name and primary_gwp is gwp_fossil_mods and gwp_fossil_mods:
        gwp_indicator_name = "GWP-fossil"

    raw: dict[str, str] = {
        "epd_id": epd_id,
        "source_uuid": source_uuid,
        "product_name": product_name,
        "manufacturer": manufacturer,
        "plant": "",
        "category": category,
        "sub_type": sub_type,
        "declared_unit": declared_unit,
        "declared_unit_value": declared_unit_val,
        "declared_unit_unit": declared_unit_unit,
        "pcr": pcr,
        "compliance_standard": compliance_standard,
        "program_operator": program_operator,
        "geography": geography,
        "reference_year": ref_year,
        "valid_until": valid_until,
        "service_life": service_life,
        "gwp_a1_a3": primary_gwp.get("A1-A3", ""),
        "gwp_fossil_a1_a3": gwp_fossil_mods.get("A1-A3", ""),
        "gwp_biogenic_a1_a3": gwp_biogenic_mods.get("A1-A3", ""),
        "gwp_luluc_a1_a3": gwp_luluc_mods.get("A1-A3", ""),
        "gwp_a4": primary_gwp.get("A4", ""),
        "gwp_a5": primary_gwp.get("A5", ""),
        "gwp_c1": primary_gwp.get("C1", ""),
        "gwp_c2": primary_gwp.get("C2", ""),
        "gwp_c3": primary_gwp.get("C3", ""),
        "gwp_c4": primary_gwp.get("C4", ""),
        "gwp_d": primary_gwp.get("D", ""),
        "gwp_unit": gwp_unit,
        **spec_fields,
        **extra_raw,
    }

    du_norm, gwp_si_unit, gwp_unit_is_kg_co2e = _infer_declared_unit_and_gwp_unit(
        declared_unit, declared_unit_val, declared_unit_unit, gwp_unit
    )
    qty_basis_target = ref_flow_name or product_name
    quantity_basis = f"{du_norm} of {qty_basis_target}".strip() if qty_basis_target else du_norm
    en15804_scope = "A1-A3" if raw["gwp_a1_a3"] and raw["gwp_a1_a3"].upper() not in {"ND", "MND", "INA"} else ""

    context: dict[str, Any] = {
        "source_format": "ilcd_epd_json",
        "epd_id_slug": _slugify(epd_id or source_uuid),
        "manufacturer_slug": _slugify(manufacturer),
        "product_name_slug": _slugify(product_name)[:64],
        "sub_type": sub_type,
        "all_classifications": cls_paths,
        "all_compliance": comp_parts,
        "all_pcr": pcr_parts,
        "geography_code": geography,
        "geography_description": geo_desc,
        "pcr_summary": pcr or compliance_standard,
        "valid_until_iso": _normalize_date_iso(valid_until),
        "declared_unit_norm": du_norm,
        "gwp_si_unit": gwp_si_unit,
        "gwp_unit_is_kg_co2e": gwp_unit_is_kg_co2e,
        "quantity_basis": quantity_basis,
        "en15804_scope": en15804_scope,
        "gwp_indicator_name": gwp_indicator_name,
        "has_gwp_a1_a3": bool(en15804_scope),
        "has_gwp_biogenic": bool(raw["gwp_biogenic_a1_a3"] and raw["gwp_biogenic_a1_a3"].upper() not in {"ND", "MND", "INA"}),
        "material_property_units": mat_prop_units,
    }
    return raw, context


def _parse_openepd_dict(doc: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
    """Losslessly parse a native openEPD JSON document (cchangelabs/openepd schema)."""
    alt_ids = doc.get("alt_ids")
    fallback_alt = alt_ids[0] if isinstance(alt_ids, list) and alt_ids else ""
    epd_id = _clean_text(doc.get("id") or fallback_alt)
    product_name = _clean_text(doc.get("name"))
    mfr_obj = doc.get("manufacturer") or {}
    manufacturer = _clean_text(mfr_obj.get("name") if isinstance(mfr_obj, dict) else mfr_obj)
    plant_obj = doc.get("plant_or_group") or {}
    plant = _clean_text(plant_obj.get("name") or plant_obj.get("address") if isinstance(plant_obj, dict) else plant_obj)

    pcr_obj = doc.get("pcr") or {}
    pcr = _clean_text(pcr_obj.get("name") or pcr_obj.get("short_name") if isinstance(pcr_obj, dict) else pcr_obj)
    po_obj = doc.get("program_operator") or {}
    program_operator = _clean_text(po_obj.get("name") if isinstance(po_obj, dict) else po_obj)

    du = doc.get("declared_unit")
    if isinstance(du, dict):
        du_val = str(du.get("qty", "")).strip()
        du_unit = _clean_text(du.get("unit"))
        declared_unit = f"{du_val} {du_unit}".strip()
    else:
        declared_unit = _clean_text(du)
        m = NUM_UNIT_RE.match(declared_unit)
        du_val, du_unit = (m.group(1), m.group(2).strip()) if m else ("", declared_unit)

    valid_until = _clean_text(doc.get("valid_until"))
    date_issue = _clean_text(doc.get("date_of_issue"))
    ref_year = date_issue[:4] if len(date_issue) >= 4 and date_issue[:4].isdigit() else ""
    geographies = doc.get("applicable_in") or []
    geography = _clean_text(geographies[0] if isinstance(geographies, list) and geographies else geographies)
    service_life = str(doc.get("product_service_life_years")).strip() if doc.get("product_service_life_years") is not None else ""

    # Impacts
    impacts = doc.get("impacts") or {}
    def _impact_val(ind_key: str, mod: str) -> tuple[str, str]:
        ind = impacts.get(ind_key) or {}
        if not isinstance(ind, dict):
            return "", ""
        cell = ind.get(mod)
        if isinstance(cell, dict):
            val = cell.get("mean") if cell.get("mean") is not None else cell.get("value")
            unit = _clean_text(cell.get("unit"))
            return ("" if val is None else str(val).strip()), unit
        return ("" if cell is None else str(cell).strip()), ""

    gwp_a1_a3, gwp_unit = _impact_val("gwp", "A1A2A3")
    if not gwp_a1_a3:
        gwp_a1_a3, gwp_unit = _impact_val("gwp", "A1-A3")
    gwp_fossil, _ = _impact_val("gwp-fossil", "A1A2A3")
    gwp_biogenic, _ = _impact_val("gwp-biogenic", "A1A2A3")
    gwp_luluc, _ = _impact_val("gwp-luluc", "A1A2A3")

    # Flatten category & specs.*
    specs = doc.get("specs") or {}
    category = ""
    flat_specs: dict[str, tuple[str, str]] = {}

    def _walk_specs(obj: Any, path: list[str]) -> None:
        nonlocal category
        if not isinstance(obj, dict):
            return
        for k, v in obj.items():
            if v is None:
                continue
            if isinstance(v, dict) and ("qty" in v or "value" in v) and "unit" in v:
                val = v.get("qty") if "qty" in v else v.get("value")
                if val is not None:
                    flat_specs[k] = (str(val).strip(), _clean_text(v.get("unit")))
            elif isinstance(v, dict):
                if k[:1].isupper():
                    category = " >> ".join(path + [k])
                _walk_specs(v, path + [k])
            elif isinstance(v, (str, int, float, bool)):
                flat_specs[k] = (str(v).strip(), "")

    _walk_specs(specs, [])

    def _pop_spec(*keys: str) -> tuple[str, str]:
        for k in keys:
            if k in flat_specs:
                return flat_specs[k]
        return "", ""

    density_v, density_u = _pop_spec("density")
    thick_v, thick_u = _pop_spec("thickness", "thickness_per_declared_unit")
    rval_v, rval_u = _pop_spec("r_value", "r_factor")
    comp_v, comp_u = _pop_spec("compressive_strength", "strength_28d")
    sri_v, sri_u = _pop_spec("sri")
    voc_v, voc_u = _pop_spec("voc_emissions", "voc_content")
    rec_v, rec_u = _pop_spec("recycled_content", "total_recycled_content")
    cond_v, cond_u = _pop_spec("thermal_conductivity")
    kg_du = doc.get("kg_per_declared_unit")
    mass_v = str(kg_du.get("qty")).strip() if isinstance(kg_du, dict) and kg_du.get("qty") is not None else (_clean_text(kg_du) if kg_du is not None else "")

    du_norm, gwp_si_unit, gwp_unit_is_kg_co2e = _infer_declared_unit_and_gwp_unit(
        declared_unit, du_val, du_unit, gwp_unit
    )
    areal_v = mass_v if du_norm == "1 m²" else ""

    raw: dict[str, str] = {
        "epd_id": epd_id,
        "source_uuid": epd_id,
        "product_name": product_name,
        "manufacturer": manufacturer,
        "plant": plant,
        "category": category,
        "sub_type": _clean_text(doc.get("declaration_type") or ("product-specific" if doc.get("product_specific") else "")),
        "declared_unit": declared_unit,
        "declared_unit_value": du_val,
        "declared_unit_unit": du_unit,
        "pcr": pcr,
        "compliance_standard": ", ".join(_clean_text(s.get("short_name") or s.get("name")) for s in (doc.get("compliance") or []) if isinstance(s, dict)),
        "program_operator": program_operator,
        "geography": geography,
        "reference_year": ref_year,
        "valid_until": valid_until,
        "service_life": service_life,
        "gwp_a1_a3": gwp_a1_a3,
        "gwp_fossil_a1_a3": gwp_fossil,
        "gwp_biogenic_a1_a3": gwp_biogenic,
        "gwp_luluc_a1_a3": gwp_luluc,
        "gwp_a4": _impact_val("gwp", "A4")[0],
        "gwp_a5": _impact_val("gwp", "A5")[0],
        "gwp_c1": _impact_val("gwp", "C1")[0],
        "gwp_c2": _impact_val("gwp", "C2")[0],
        "gwp_c3": _impact_val("gwp", "C3")[0],
        "gwp_c4": _impact_val("gwp", "C4")[0],
        "gwp_d": _impact_val("gwp", "D")[0],
        "gwp_unit": gwp_unit,
        "density": density_v,
        "areal_mass": areal_v,
        "thickness": thick_v,
        "thermal_conductivity": cond_v,
        "r_value": rval_v,
        "compressive_strength": comp_v,
        "sri": sri_v,
        "voc_content": voc_v,
        "recycled_content": rec_v,
        "mass_per_declared_unit": mass_v,
    }

    mat_units = {
        k: u for k, u in (
            ("density", density_u),
            ("thickness", thick_u),
            ("r_value", rval_u),
            ("compressive_strength", comp_u),
            ("thermal_conductivity", cond_u),
            ("sri", sri_u),
            ("voc_content", voc_u),
            ("recycled_content", rec_u),
        ) if u
    }
    en15804_scope = "A1-A3" if gwp_a1_a3 else ""
    context: dict[str, Any] = {
        "source_format": "openepd_json",
        "epd_id_slug": _slugify(epd_id),
        "manufacturer_slug": _slugify(manufacturer),
        "product_name_slug": _slugify(product_name)[:64],
        "geography_code": geography,
        "pcr_summary": pcr or raw["compliance_standard"],
        "valid_until_iso": _normalize_date_iso(valid_until),
        "declared_unit_norm": du_norm,
        "gwp_si_unit": gwp_si_unit,
        "gwp_unit_is_kg_co2e": gwp_unit_is_kg_co2e,
        "quantity_basis": f"{du_norm} of {product_name}".strip() if product_name else du_norm,
        "en15804_scope": en15804_scope,
        "gwp_indicator_name": "impacts.gwp",
        "has_gwp_a1_a3": bool(en15804_scope),
        "has_gwp_biogenic": bool(gwp_biogenic),
        "material_property_units": mat_units,
    }
    return raw, context


def _parse_smartepd_html(html_text: str) -> tuple[dict[str, str], dict[str, Any]]:
    """Losslessly parse a Smart EPD v1 server-rendered HTML detail page."""
    soup = BeautifulSoup(html_text, "lxml")

    ld_doc: dict[str, Any] = {}
    for sc in soup.find_all("script", type="application/ld+json"):
        if sc.string:
            try:
                parsed = json.loads(sc.string)
                if isinstance(parsed, dict) and parsed.get("@type") == "DigitalDocument":
                    ld_doc = parsed
                    break
            except json.JSONDecodeError:
                continue

    dl_map: dict[str, str] = {}
    for dl in soup.find_all("dl"):
        cur_dt: str | None = None
        cur_dds: list[str] = []
        for child in dl.find_all(["dt", "dd"]):
            if child.name == "dt":
                if cur_dt and cur_dds and cur_dt not in dl_map:
                    dl_map[cur_dt] = "; ".join(cur_dds)
                cur_dt = _clean_text(child.get_text(" ", strip=True))
                cur_dds = []
            elif child.name == "dd" and cur_dt:
                val_txt = _clean_text(child.get_text(" ", strip=True))
                if val_txt:
                    cur_dds.append(val_txt)
        if cur_dt and cur_dds and cur_dt not in dl_map:
            dl_map[cur_dt] = "; ".join(cur_dds)

    h1 = soup.find("h1")
    product_name = _clean_text(h1.get_text(" ", strip=True)) if h1 else _clean_text(ld_doc.get("name"))
    epd_id = dl_map.get("Declaration number") or _clean_text(ld_doc.get("identifier"))
    source_uuid = ""
    ld_url = _clean_text(ld_doc.get("url") or ld_doc.get("@id"))
    m_id = SMART_EPD_V1_ID_RE.search(ld_url)
    if m_id:
        source_uuid = m_id.group(1)
    if not epd_id:
        epd_id = source_uuid

    manufacturer = dl_map.get("Manufacturer") or _clean_text((ld_doc.get("author") or {}).get("name") if isinstance(ld_doc.get("author"), dict) else "")
    plant = dl_map.get("Manufacturing plant") or dl_map.get("Manufacturing plants") or ""
    category = dl_map.get("Product category") or ""
    sub_type = dl_map.get("Product specificity") or ""
    declared_unit = dl_map.get("Declared unit") or dl_map.get("Functional unit") or ""
    pcr = dl_map.get("Product category rules (PCR)") or dl_map.get("PCR") or ""
    compliance = dl_map.get("Standard") or ""
    program_operator = dl_map.get("Program operator") or "Smart EPD"
    date_issue = dl_map.get("Date of issue") or _clean_text(ld_doc.get("datePublished"))
    valid_until = dl_map.get("Valid until") or _clean_text(ld_doc.get("expires"))
    valid_iso = _normalize_date_iso(_clean_text(ld_doc.get("expires")) or valid_until)
    ref_year = _normalize_date_iso(date_issue)[:4] if _normalize_date_iso(date_issue) else ""
    service_life = dl_map.get("Reference service life") or dl_map.get("Reference Service Life") or ""

    m_du = NUM_UNIT_RE.match(declared_unit)
    du_val = m_du.group(1) if m_du else ""
    du_unit = m_du.group(2).strip() if m_du else declared_unit

    # Parse LCA result tables (GWP-total, GWP-excl-biogenic, BCRP, etc.)
    gwp_total_mods: dict[str, str] = {}
    gwp_excl_bio_mods: dict[str, str] = {}
    gwp_incl_bio_mods: dict[str, str] = {}
    gwp_biogenic_mods: dict[str, str] = {}
    gwp_unit = ""
    gwp_indicator_name = ""

    for table in soup.find_all("table"):
        rows = [[_clean_text(c.get_text(" ", strip=True)) for c in tr.find_all(["th", "td"])] for tr in table.find_all("tr")]
        if len(rows) < 2:
            continue
        header = [_normalize_module_header(h) for h in rows[0]]
        if "INDICATOR" not in header[0]:
            continue
        for row in rows[1:]:
            if len(row) < 3:
                continue
            ind = row[0]
            ind_low = ind.lower()
            unit_cell = row[1]
            mod_map = {
                header[i]: row[i]
                for i in range(2, min(len(header), len(row)))
                if row[i]
            }
            if ind_low == "gwp-total" or ind_low.startswith("gwp-total [") or ind_low == "gwp":
                if not gwp_total_mods:
                    gwp_total_mods = mod_map
                    gwp_unit = unit_cell or gwp_unit
                    gwp_indicator_name = ind
            elif "gwp" in ind_low and "excl" in ind_low:
                if not gwp_excl_bio_mods:
                    gwp_excl_bio_mods = mod_map
                    gwp_unit = gwp_unit or unit_cell
            elif "gwp" in ind_low and "incl" in ind_low:
                if not gwp_incl_bio_mods:
                    gwp_incl_bio_mods = mod_map
                    gwp_unit = gwp_unit or unit_cell
            elif "gwp-fossil" in ind_low:
                if not gwp_excl_bio_mods:
                    gwp_excl_bio_mods = mod_map
                    gwp_unit = gwp_unit or unit_cell
            elif "gwp-biogenic" in ind_low or ind_low == "bcrp":
                if not gwp_biogenic_mods:
                    gwp_biogenic_mods = mod_map

    primary_gwp = gwp_total_mods or gwp_incl_bio_mods or gwp_excl_bio_mods
    if not gwp_indicator_name and primary_gwp:
        gwp_indicator_name = "GWP-total"

    raw_geo = dl_map.get("Geography") or dl_map.get("Region") or ""
    geo_code = raw_geo or _extract_geo_from_plant(plant)
    du_norm, gwp_si_unit, gwp_unit_is_kg_co2e = _infer_declared_unit_and_gwp_unit(
        declared_unit, du_val, du_unit, gwp_unit
    )
    en15804_scope = "A1-A3" if primary_gwp.get("A1-A3") and primary_gwp["A1-A3"].upper() not in {"ND", "MND", "INA"} else ""

    raw: dict[str, str] = {
        "epd_id": epd_id,
        "source_uuid": source_uuid,
        "product_name": product_name,
        "manufacturer": manufacturer,
        "plant": plant,
        "category": category,
        "sub_type": sub_type,
        "declared_unit": declared_unit,
        "declared_unit_value": du_val,
        "declared_unit_unit": du_unit,
        "pcr": pcr,
        "compliance_standard": compliance,
        "program_operator": program_operator,
        "geography": raw_geo,
        "reference_year": ref_year,
        "valid_until": valid_until,
        "service_life": service_life,
        "gwp_a1_a3": primary_gwp.get("A1-A3", ""),
        "gwp_fossil_a1_a3": gwp_excl_bio_mods.get("A1-A3", ""),
        "gwp_biogenic_a1_a3": gwp_biogenic_mods.get("A1-A3", ""),
        "gwp_luluc_a1_a3": "",
        "gwp_a4": primary_gwp.get("A4", ""),
        "gwp_a5": primary_gwp.get("A5", ""),
        "gwp_c1": primary_gwp.get("C1", ""),
        "gwp_c2": primary_gwp.get("C2", ""),
        "gwp_c3": primary_gwp.get("C3", ""),
        "gwp_c4": primary_gwp.get("C4", ""),
        "gwp_d": primary_gwp.get("D", ""),
        "gwp_unit": gwp_unit,
        "density": "",
        "areal_mass": "",
        "thickness": "",
        "thermal_conductivity": "",
        "r_value": "",
        "compressive_strength": "",
        "sri": "",
        "voc_content": "",
        "recycled_content": "",
        "mass_per_declared_unit": "",
    }
    if dl_map.get("Product SKU"):
        raw["product_sku"] = dl_map["Product SKU"]
    if dl_map.get("System boundary"):
        raw["system_boundary"] = dl_map["System boundary"]

    context: dict[str, Any] = {
        "source_format": "smartepd_html",
        "epd_id_slug": _slugify(epd_id or source_uuid),
        "manufacturer_slug": _slugify(manufacturer),
        "product_name_slug": _slugify(product_name)[:64],
        "geography_code": geo_code or "US",
        "pcr_summary": pcr or compliance,
        "valid_until_iso": valid_iso,
        "declared_unit_norm": du_norm,
        "gwp_si_unit": gwp_si_unit,
        "gwp_unit_is_kg_co2e": gwp_unit_is_kg_co2e,
        "quantity_basis": f"{declared_unit} ({product_name})".strip() if declared_unit else product_name,
        "en15804_scope": en15804_scope,
        "gwp_indicator_name": gwp_indicator_name,
        "has_gwp_a1_a3": bool(en15804_scope),
        "has_gwp_biogenic": bool(raw["gwp_biogenic_a1_a3"] and raw["gwp_biogenic_a1_a3"].upper() not in {"ND", "MND", "INA"}),
        "material_property_units": {},
        "dl_metadata": dl_map,
    }
    return raw, context


def _parse_bronze_blob(blob_path: Path, media_type: str) -> list[tuple[dict[str, str], dict[str, Any]]]:
    """Auto-detect Bronze EPD payload format and extract 1..N lossless (raw, context) records."""
    text = blob_path.read_text(encoding="utf-8", errors="replace")
    if media_type == "text/html" or text.lstrip()[:30].lower().startswith(("<!doctype html", "<html")):
        return [_parse_smartepd_html(text)]

    doc = json.loads(text)
    if isinstance(doc, list):
        items = doc
    elif isinstance(doc, dict):
        if "processInformation" in doc:
            return [_parse_ilcd_process_dict(doc)]
        if doc.get("doctype") == "OpenEPD" or "impacts" in doc:
            return [_parse_openepd_dict(doc)]
        if isinstance(doc.get("epds"), list):
            items = doc["epds"]
        elif isinstance(doc.get("data"), list):
            items = doc["data"]
        else:
            raise ValueError(f"Unrecognized EPD JSON structure in {blob_path}")
    else:
        raise ValueError(f"Unsupported JSON root type in {blob_path}: {type(doc).__name__}")

    records: list[tuple[dict[str, str], dict[str, Any]]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if "processInformation" in item:
            records.append(_parse_ilcd_process_dict(item))
        elif item.get("doctype") == "OpenEPD" or "impacts" in item:
            records.append(_parse_openepd_dict(item))
        else:
            raise ValueError(f"Unrecognized EPD record item in bundle {blob_path}")
    return records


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
    epd_source_ids: list[str],
    out_silver_dir: Path,
    denominator_source_ids: list[str] | None = None,
    registry_name: str = "ILCD+EPD / openEPD",
    registry_total_epds: int | None = None,
    category_total_epds: int | None = None,
    target_category: str = "",
) -> dict[str, Any]:
    """Extract lossless Silver manifest.json + records.jsonl strictly from archived Bronze blobs."""
    data_dir = Path(data_dir)
    assets_dir = Path(assets_dir)
    out_silver_dir = Path(out_silver_dir)
    out_silver_dir.mkdir(parents=True, exist_ok=True)
    denominator_source_ids = denominator_source_ids or []

    manifest_sources: list[dict[str, Any]] = []
    silver_records: list[dict[str, Any]] = []
    ordered_columns: list[str] = list(CORE_SILVER_COLUMNS)
    observed_units: dict[str, str] = {}
    footnotes: list[str] = [
        "All numeric GWP and physical property strings in Silver 'raw' are preserved verbatim from archived Bronze JSON/HTML.",
        "'ND', 'MND', or 'INA' indicate Module Not Declared / Indicator Not Assessed in EN 15804 / ISO 21930.",
        "Normalized ISO validUntil dates, SI GWP unit keys, and quantity.basis strings live in record 'context' for declarative mapping.",
    ]

    for sid in epd_source_ids:
        src_doc = _load_source_manifest(data_dir, sid)
        src_meta = src_doc["source"]
        digest = src_meta["sha256"]
        mtype = src_meta["mediaType"]
        blob = asset_path(assets_dir, digest, mtype)
        if not blob.is_file():
            raise FileNotFoundError(f"Archived Bronze blob missing for {src_doc['id']}: {blob}")

        parsed_rows = _parse_bronze_blob(blob, mtype)
        for row_idx, (raw_row, ctx) in enumerate(parsed_rows, start=1):
            for col in raw_row.keys():
                if col not in ordered_columns:
                    ordered_columns.append(col)
            if raw_row.get("gwp_unit") and "gwp_a1_a3" not in observed_units:
                observed_units["gwp_a1_a3"] = raw_row["gwp_unit"]
            for mk, mu in (ctx.get("material_property_units") or {}).items():
                if mu and mk not in observed_units:
                    observed_units[mk] = mu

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

    # Normalize all rows to carry the full union of ordered_columns (empty string for absent optional extras)
    for rec in silver_records:
        for col in ordered_columns:
            rec["raw"].setdefault(col, "")

    # Denominator inspection from archived denominator Bronze artifacts (if provided)
    norm_denom_ids: list[str] = []
    inferred_category_total = category_total_epds
    inferred_registry_total = registry_total_epds
    for dsid in denominator_source_ids:
        ddoc = _load_source_manifest(data_dir, dsid)
        norm_denom_ids.append(ddoc["id"])
        dmeta = ddoc["source"]
        dblob = asset_path(assets_dir, dmeta["sha256"], dmeta["mediaType"])
        if dblob.is_file():
            dtext = dblob.read_text(encoding="utf-8", errors="replace")
            if dmeta["mediaType"] == "application/json":
                try:
                    djson = json.loads(dtext)
                    if isinstance(djson, dict) and isinstance(djson.get("totalCount"), int):
                        if inferred_category_total is None:
                            inferred_category_total = djson["totalCount"]
                except json.JSONDecodeError:
                    pass
            elif dmeta["mediaType"] == "text/html":
                parsed_idx = _parse_smartepd_index_html(dtext)
                if parsed_idx and inferred_registry_total is None:
                    inferred_registry_total = len(parsed_idx)

    manufacturers = sorted({r["raw"]["manufacturer"] for r in silver_records if r["raw"].get("manufacturer")})
    denominator: dict[str, Any] = {
        "registry": registry_name,
        "as_of": datetime.now(UTC).strftime("%Y-%m-%d"),
        "denominator_source_id": norm_denom_ids[0] if norm_denom_ids else "",
        "denominator_source_ids": norm_denom_ids,
        "target_category": target_category,
        "registry_total_epds": inferred_registry_total,
        "category_total_epds": inferred_category_total,
        "total_certified_skus_in_scope": inferred_category_total if inferred_category_total is not None else len(silver_records),
        "manufacturers_in_batch": manufacturers,
        "target_brand": manufacturers[0] if len(manufacturers) == 1 else ", ".join(manufacturers[:5]),
        "coverage_notes": (
            f"Extracted {len(silver_records)} verbatim EPD record(s) from {len(manifest_sources)} archived Bronze source(s) "
            f"({registry_name})."
        ),
    }

    manifest = {
        "batch_id": batch_id,
        "created_at": datetime.now(UTC).isoformat(),
        "adapter": "ingestion/adapters/openepd.py",
        "sources": manifest_sources,
        "columns": ordered_columns,
        "units": observed_units,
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
        "columns_count": len(ordered_columns),
        "denominator": denominator,
    }


def _parse_csv_arg(value: str | None) -> list[str]:
    if not value:
        return []
    return [tok.strip() for tok in value.split(",") if tok.strip()]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Polite Bronze capture and lossless Silver extractor for public EPD / openEPD registries.")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("catalog", help="Search a public EPD registry and inspect category/brand denominators.")
    c.add_argument("--registry", required=True, choices=[*sorted(ILCD_REGISTRIES), "smartepd"])
    c.add_argument("--datastock", default=None, help="Override ILCD datastock UUID (use empty string for root).")
    c.add_argument("--query", default=None, help="Product name search string.")
    c.add_argument("--classific", default=None, help="Classification substring filter (e.g. 'Dämmstoffe / Mineralwolle').")
    c.add_argument("--owner", default=None, help="Manufacturer/owner substring filter.")
    c.add_argument("--geo", default=None, help="Geography/country code filter (e.g. US, DE, RER).")
    c.add_argument("--subtype", default=None, help="Dataset subtype filter (e.g. specific, average).")
    c.add_argument("--limit", type=int, default=30)
    c.add_argument("--max-scan", type=int, default=2000)
    c.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS)
    c.add_argument("--out-dir", type=Path, default=None, help="Optional dir to save denominator Bronze artifact.")
    c.add_argument("--batch-slug", default=None)

    f = sub.add_parser("fetch", help="Politely capture verbatim EPD Bronze artifacts (<= 32 MiB) for import-source.")
    f.add_argument("--registry", required=True, choices=[*sorted(ILCD_REGISTRIES), "smartepd"])
    f.add_argument("--out-dir", type=Path, required=True)
    f.add_argument("--batch-slug", required=True)
    f.add_argument("--uuids", "--ids", dest="uuids", default=None, help="Comma-separated ILCD UUIDs or Smart EPD 24-hex IDs.")
    f.add_argument("--datastock", default=None)
    f.add_argument("--query", default=None)
    f.add_argument("--classific", default=None)
    f.add_argument("--owner", default=None)
    f.add_argument("--geo", default=None)
    f.add_argument("--subtype", default=None)
    f.add_argument("--max-epds", type=int, default=15)
    f.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS)
    f.add_argument("--skip-denominator", action="store_true")

    e = sub.add_parser("extract", help="Losslessly extract Silver manifest.json + records.jsonl from archived Bronze sources.")
    e.add_argument("--data", type=Path, default=REPO_ROOT / "data")
    e.add_argument("--assets", type=Path, default=REPO_ROOT / ".materials")
    e.add_argument("--batch-id", required=True)
    e.add_argument("--sources", required=True, help="Comma-separated archived EPD source IDs.")
    e.add_argument("--denominator-sources", default=None, help="Comma-separated archived denominator source IDs.")
    e.add_argument("--registry-name", default="ILCD+EPD / openEPD")
    e.add_argument("--registry-total", type=int, default=None)
    e.add_argument("--category-total", type=int, default=None)
    e.add_argument("--target-category", default="")
    e.add_argument("--out-silver", type=Path, required=True)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "catalog":
        if args.registry == "smartepd":
            res = query_smartepd_catalog(
                owner=args.owner,
                query=args.query,
                limit=args.limit,
                delay=args.delay,
                out_dir=args.out_dir,
            )
        else:
            res = query_ilcd_catalog(
                registry=args.registry,
                datastock=args.datastock,
                query=args.query,
                classific=args.classific,
                owner=args.owner,
                geo=args.geo,
                sub_type=args.subtype,
                limit=args.limit,
                max_scan=args.max_scan,
                delay=args.delay,
                out_dir=args.out_dir,
                batch_slug=args.batch_slug,
            )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "fetch":
        if args.registry == "smartepd":
            res = fetch_smartepd_epds(
                out_dir=args.out_dir,
                batch_slug=args.batch_slug,
                ids=_parse_csv_arg(args.uuids),
                owner=args.owner,
                query=args.query,
                max_epds=args.max_epds,
                delay=args.delay,
                include_denominator=not args.skip_denominator,
            )
        else:
            res = fetch_ilcd_epds(
                registry=args.registry,
                out_dir=args.out_dir,
                batch_slug=args.batch_slug,
                uuids=_parse_csv_arg(args.uuids),
                datastock=args.datastock,
                query=args.query,
                classific=args.classific,
                owner=args.owner,
                geo=args.geo,
                sub_type=args.subtype,
                max_epds=args.max_epds,
                delay=args.delay,
                include_denominator=not args.skip_denominator,
            )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "extract":
        res = extract_silver_from_bronze(
            data_dir=args.data,
            assets_dir=args.assets,
            batch_id=args.batch_id,
            epd_source_ids=_parse_csv_arg(args.sources),
            denominator_source_ids=_parse_csv_arg(args.denominator_sources),
            registry_name=args.registry_name,
            registry_total_epds=args.registry_total,
            category_total_epds=args.category_total,
            target_category=args.target_category,
            out_silver_dir=args.out_silver,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
