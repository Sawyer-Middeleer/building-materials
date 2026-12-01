# Catalog Ingestion & Schema-Governance Workflow

> **Status:** Authoritative architecture, schema-governance, mapping, verification, and ad-hoc operating specification for `building-materials`.  
> **Scope Boundary:** This specification governs structured ad-hoc manual or agent-invoked catalog ingestion. **ReviOps workflow automation** (background daemons, job queues, schedulers, webhooks, or automated orchestration UIs) is **explicitly out of scope**.

---

## 1. Purpose, Scope & Non-Goals

### 1.1 Purpose
The `building-materials` graph explains what goes into a building—from Uniformat II / IFC assemblies down to chemical entities—and how each component is designed, manufactured, certified, and installed (`AGENTS.md`). Expanding manufacturer catalogs across windows, insulation, sheathing, WRBs, flashing, masonry, concrete, framing, roofing, and coatings requires ingesting large, heterogeneous primary registries (NFRC CPD, openEPD/EC3, HPD Collaborative, ICC-ES, UL, manufacturer datasheets) without:
1. Corrupting the compiled Gold graph (`data/`) with raw vendor formatting or unverified claims;
2. Silently dropping source columns or misreading sentinels (`"-"`, `"≤ 0.3"`);
3. Causing schema bloat by minting one-off `referenceDesign` types or ad-hoc `data/guides/` terms for minor vendor attributes;
4. Violating the **Pragmatic BFO / IOF 3-tier split** (`AGENTS.md`) that keeps `graph.schema.json`, `guide.schema.json`, `schema.sql`, and `building_materials/` domain-agnostic.

This document establishes a **Bronze → Silver → Quarantine → Gold** ingestion architecture, a conservative 4-way schema-fit policy, deterministic mapping rules, objective verification and denominator-coverage accounting, a 7-stage ad-hoc execution runbook, and component-specific scaling playbooks.

### 1.2 Alignment with BFO / IOF 3-Tier Modeling Discipline
Per `AGENTS.md`:
- **Tier 1 (Domain-Agnostic Core):** `graph.schema.json`, `guide.schema.json`, `schema.sql`, and `building_materials/` carry zero trade- or product-specific columns. `hasPart` models physical Uniformat II / IFC 4.3 composition only.
- **Tier 2 (Controlled Vocabulary & Profiles):** Every `property`, `parameter`, and `qualifiers.interface` is registered once in `data/guides/` with SI `ucumUnit`, `SI_CONVERSIONS` support (when banded), and `externalRefs` (`openepd`, `standard`, `ifcPset`, `bsdd`). Every realized `referenceDesign` declares a 4-bucket `expectedProfile` (`properties`, `parameters`, `interfaces`, `materialRoles`) including `UNIVERSAL_PROFILE_PROPERTIES` (`gwp`, `serviceLife`, `installedCostPerArea`).
- **Tier 3 (Catalog & Provenance Separation):** `productModel` and `productVariant` nodes realize `referenceDesign` slots, cite archived primary `source` nodes, keep compatibility in three places only (`material.incompatibleWith`, registered `qualifiers.interface` links, and `requirement` profiles), and remain strictly separate from building-instance graphs and pre-ingestion vetting (`docs/discovery/`).

### 1.3 Explicit Non-Goals
- **No ReviOps Workflow Automation:** Stages 0–6 run via explicit CLI commands (`import-source`, adapter scripts, `ingest-map`, `ingest-verify`, `validate`, `build`, `audit`, `gaps`, `unittest`) invoked ad hoc by a human or agent. Do not build cron schedulers, message queues, polling workers, or SaaS connectors.
- **No Trade-Specific Core Code:** `building_materials/ingest.py` and `building_materials/cli.py` must remain 100% domain-agnostic; all component/registry specifics live in `ingestion/adapters/*.py` and `ingestion/mappings/*.yaml`.
- **No Multi-Tier Synthetic Test Pyramids:** Per `AGENTS.md`, keep tests minimal and end-to-end in `tests/test_e2e.py`.
- **No Secondary Aggregators or Fabricated Values:** Never scrape third-party aggregators or invent missing metrics/IDs to silence `gaps --tier catalog`.

---

## 2. Layer Architecture & Repository Layout

### 2.1 Four-Layer Data Flow

```text
  Primary Registry / Datasheet (NFRC CPD, openEPD, HPD, ICC-ES, Manufacturer PDF/HTML/CSV)
        │
        │  Stage 1: python -m building_materials import-source
        ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │ BRONZE (.materials/blobs/<sha256>.<ext> + data/sources/<issuer>/*.yaml) │
  │ Immutable SHA-256 primary captures + origin/mediaType/retrievedAt       │
  └─────────────────────────────────────────────────────────────────────────┘
        │
        │  Stage 2: ingestion/adapters/<channel>.py  (lossless extraction)
        ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │ SILVER (ingestion/silver/<batch_id>/manifest.json + records.jsonl)      │
  │ 1:1 row parity, verbatim raw strings, sentinels, units, footnotes       │
  └─────────────────────────────────────────────────────────────────────────┘
        │
        │  Stage 4: python -m building_materials ingest-map  (declarative YAML)
        ├───────────────────────────────────────┐
        ▼                                       ▼
  ┌──────────────────────────────┐     ┌────────────────────────────────────┐
  │ GOLD (data/ -> materials.db) │     │ QUARANTINE                         │
  │ data/actors/, data/products/ │     │ ingestion/quarantine/<batch_id>/   │
  │ Clean CSV + YAML compiled by │     │ quarantine.jsonl + summary.json    │
  │ compiler.py & tables.py      │     │ Explicit 6-code conflict isolation │
  └──────────────────────────────┘     └────────────────────────────────────┘
        │                                       │
        └───────────────┬───────────────────────┘
                        │  Stage 5–6: ingest-verify + validate/build/audit/unittest
                        ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │ VERIFICATION REPORTS (ingestion/reports/<batch_id>-report.{json,md})    │
  │ Row/column conservation, bounds & peer outliers, denominator, 3-hop SC  │
  └─────────────────────────────────────────────────────────────────────────┘
```

### 2.2 Directory Ownership & Separation Rules

| Path | Layer / Role | Compiled by `compiler.py`? | Git-Tracked? | Ownership & Rules |
|---|---|---|---|---|
| `data/sources/<issuer>/<slug>.yaml` | Bronze metadata (Gold-referenced) | Yes | Yes | Written **only** by `import-source`. Immutable per `(origin, sha256)`. |
| `.materials/blobs/<sha256>.<ext>` | Bronze raw bytes | No (hashed on `audit`) | No (`.gitignore`) | Immutable content-addressed primary captures (`<= 32 MiB` per file). |
| `.materials/materials.db` | Compiled runtime SQLite v2 + FTS5 | Output of `build_db` | No (`.gitignore`) | Never edited directly; rebuilt from `data/` via `build` / `ensure_db()`. |
| `ingestion/adapters/<channel>.py` | Bronze → Silver extractors | No | Yes | Source-channel parsers (e.g., `nfrc_cpd.py`); lossless extraction only. |
| `ingestion/mappings/<spec>.yaml` | Declarative Silver → Gold rules | No | Yes | Schema-fit classification of 100% of Silver columns, transforms, bounds, quarantine rules. |
| `ingestion/silver/<batch_id>/` | Silver (`manifest.json`, `records.jsonl`) | No | Yes (small/pilot) or batch-managed | Lossless source-native records; retains `unmapped_residual` attributes. |
| `ingestion/quarantine/<batch_id>/` | Quarantine (`quarantine.jsonl`, `summary.json`) | No | Yes | Non-conforming or conflicting rows isolated with canonical `reason_code`. |
| `ingestion/reports/<batch_id>-report.{json,md}` | Verification reports | No | Yes | Reconciled row/column accounting, bounds/outliers, denominator coverage, spot checks. |
| `data/actors/`, `data/products/` | Gold catalog entities | Yes | Yes | Clean `productModel` YAML + `<line>-skus.csv` + minimal `actor` YAML. |
| `data/guides/`, `data/systems/`, `data/materials/`, `data/chemistry/` | Gold ontology & shared matter | Yes | Yes | Controlled vocabularies, `referenceDesign` profiles, shared materials/chemistry. |
| `docs/discovery/` | Pre-ingestion vetting | No | Yes | `queue.yaml` & `component-source-registry.md` (openEPD alignment before promotion). |
| `building_materials/` | Core engine & CLI | N/A | Yes | Domain-agnostic compiler, validator, auditor, store, and `ingest.py`. |

### 2.3 Hard Codebase Invariants (Must Never Be Violated)
1. **Recursive Gold Scan (`building_materials/compiler.py:compile_dir`):** `compile_dir()` recursively reads **every** `*.yaml` and `*.yml` file under `data/`. Every YAML under `data/` must be a mapping containing `'entities'`, a single entity with `'id'`, or guide blocks (`propertyGuides`, `parameterGuides`, `interfaceGuides`). Any unknown key on an entity (outside `ENTITY_CONTAINER_FIELDS`) raises `CompileError`. **Consequence:** Silver, Quarantine, Mapping specs, and Reports must **never** live inside `data/`.
2. **Data Fingerprint (`building_materials/compiler.py:compute_data_fingerprint`):** Hashes every `.yaml`, `.yml`, and `.csv` file under `data/` to trigger SQLite rebuilds (`ensure_db()`).
3. **Domain-Agnostic Core (`graph.schema.json`, `guide.schema.json`, `schema.sql`):** No trade- or vendor-specific columns or predicates may be added to schemas or `building_materials/*.py`.
4. **Silent CSV Column Omission (`building_materials/tables.py:expand_variants_table`):** `expand_variants_table()` only reads CSV columns explicitly listed in `variantsTable.columns` or `{placeholder}` templates; any extra CSV columns are silently ignored. `float(raw_val)` is called on every non-blank, non-`unknown`/`withheld` numeric cell, crashing with `CompileError` on `"-"` or `"≤ 0.3"`. **Consequence:** Declarative mapping specs in `ingestion/mappings/` must account for 100% of Silver columns and emit clean Gold CSVs.

---

## 3. Bronze Layer Specification (Primary Source Archival)

All primary evidence enters through `python -m building_materials import-source` (`building_materials/sources.py:import_source`, wired in `building_materials/cli.py`):

```powershell
python -m building_materials import-source <location> `
  --id <issuer.slug> `
  [--url <origin-http-url>] `
  [--title "<Human-Readable Title>"] `
  [--issuer "<Issuing Organization>"] `
  [--revision "<Revision or Date>"] `
  [--expect-sha256 <64-hex>]
```

### 3.1 Hard Constraints & Rules
1. **32 MiB Asset Cap (`MAX_ASSET_BYTES = 32 * 1024 * 1024` in `building_materials/model.py`):**
   - `read_asset()` rejects empty files (`0` bytes) and files exceeding `32 MiB`.
   - **Partitioning Rule:** Bulk registry dumps exceeding `32 MiB` (e.g., full multi-brand NFRC CPD exports or large openEPD dumps) **must** be partitioned before archival by manufacturer, product line, or category (for NFRC CPD: per-brand `Product_Lines` export + per-line paginated detail HTML/XLS captures) so every archived primary artifact is `<= 32 MiB`.
2. **Origin URL Requirement (`sources.py`):**
   - Local file captures **must** supply `--url <https://...>` with their original public HTTP(S) URL (no embedded username/password credentials).
3. **Slug Syntax, Immutability & Deduplication (`model.py:ID_RE`, `sources.py`):**
   - `--id` (`slug`) must match `ID_RE = ^[a-z0-9]+([.-][a-z0-9]+)*$` (lowercase alphanumeric, dots, and hyphens only; dots map to subdirectories under `data/sources/`).
   - **Immutability Firewall:** `import_source()` refuses to overwrite an existing `data/sources/<parts>.yaml` if `origin` or `sha256` differs. When an upstream registry or datasheet updates, mint a versioned slug (e.g., `nfrc.cpd-alpen-alp-a-42-p1-2026-12` or `...-v2`).
   - **Content Deduplication:** `import_source()` scans `data/sources/**/*.yaml` and returns `status: "duplicate"` if another manifest already archives the identical `(origin, sha256)` pair.
4. **Media-Type Sniffing & Windows Export Caveats (`sources.py:read_asset`, `asset_path`):**
   - `read_asset()` sniffs magic bytes: `%PDF-` → `application/pdf` (`.pdf`), leading `<!doctype html` or `<html` → `text/html` (`.html`).
   - **ASP.NET `.xls` Exports (e.g., NFRC CPD `btnExport`):** Web portals often serve HTML `<table>` payloads with a `.xls` filename. `read_asset()` sniffs `<html` and archives them cleanly as `text/html` (`.html`).
   - **Windows `.xlsx` Caveat:** On Windows Python 3.12, `mimetypes.guess_type("file.xlsx")` returns `(None, None)`, causing `read_asset()` to fall back to `application/octet-stream` and `asset_path()` to write a `.bin` blob (`<sha256>.bin` via `mimetypes.guess_extension("application/octet-stream")`) instead of `.xlsx`. Prefer `.csv`, `.html`, `.json`, or `.pdf` captures; if an `.xlsx` is the sole primary artifact, convert or export to `.csv` alongside the archived `.xlsx` or note the `.bin` blob when parsing.
5. **PDF vs. Non-PDF `locator` Contract (`graph.schema.json`, `validator.py`):**
   - Every `evidence[].locator` requires `>= 1` key from `{page, section, table, row, column, figure, anchor, quote}` (`additionalProperties: false`).
   - `locator.page` (`integer >= 1`) is required **only** when `source.mediaType == "application/pdf"` (`validator.py`).
   - Non-PDF sources (`text/html`, `text/csv`, `application/json`, `application/vnd.ms-excel`) **must** use structural locators (e.g., `{ table: "gvResults", row: "<cpd_id>" }`, `{ section: "...", anchor: "..." }`, or `{ column: "..." }`) and **must not** fabricate synthetic `page` integers.
6. **`unused-source` Awareness (`audit.py`):**
   - `run_audit()` emits an `unused-source` warning (`exit 0`, non-blocking) for any `source.*` node not cited by a statement or `productModel.parameters` entry.
   - Reference-only Bronze artifacts (e.g., an NFRC CPD code-decoding PDF or a brand denominator export) should either be cited on the `productModel` / `parameters` / `material` claims they inform, or explicitly documented as accepted reference-only Bronze sources in Gate 6.

---

## 4. Silver Layer Specification (Lossless Source-Native Records)

Silver lives at `ingestion/silver/<batch_id>/`, completely outside `data/`, and serves as the immutable, lossless record of what was extracted from Bronze before any ontology mapping, filtering, or unit conversion.

### 4.1 Directory & File Schemas

Every Silver batch directory `ingestion/silver/<batch_id>/` contains exactly two files:

#### A. `manifest.json`
```json
{
  "batch_id": "nfrc-alpen-2026-12",
  "created_at": "2026-12-01T18:30:00Z",
  "adapter": "ingestion/adapters/nfrc_cpd.py",
  "sources": [
    {
      "source_id": "source.nfrc.cpd-alpen-alp-a-42-p1",
      "origin": "https://search.nfrc.org/search/cpd/cpd_search_detail.aspx?cpdnum=ALP-A-42",
      "media_type": "text/html",
      "sha256": "<64-hex-sha256>",
      "asset_path": ".materials/blobs/<64-hex-sha256>.html",
      "row_count": 25
    }
  ],
  "columns": [
    "CPD #",
    "Manufacturer Product Code",
    "U-factor",
    "SHGC",
    "VT",
    "Condensation Resistance",
    "Air Leakage",
    "Product Description"
  ],
  "units": {
    "U-factor": "Btu/(h·ft²·°F)",
    "SHGC": "1",
    "VT": "1",
    "Air Leakage": "cfm/ft²"
  },
  "footnotes": [
    "'-' indicates no NFRC certified value for that SKU",
    "Air Leakage values prefixed with '<=' or '≤' denote NFRC 400 upper-bound test threshold"
  ],
  "denominator": {
    "registry": "NFRC CPD",
    "denominator_source_id": "source.nfrc.cpd-alpen-product-lines",
    "total_brands": 761,
    "target_brand": "Alpen HPP, LLC",
    "target_brand_lines": 27,
    "target_brand_window_lines": 23,
    "line_declared_products": {
      "ALP-A-42": 93
    }
  }
}
```
Required top-level keys (`PROJECT.md` Interface Contracts): `batch_id`, `created_at`, `adapter`, `sources` (each with `source_id`, `origin`, `media_type`, `sha256`, `asset_path`, `row_count`), `columns`, `units`, `footnotes`, `denominator`.

#### B. `records.jsonl`
One UTF-8 JSON object per Bronze data row, preserving raw string values (or `null`) verbatim:
```json
{
  "source_id": "source.nfrc.cpd-alpen-alp-a-42-p1",
  "source_sha256": "<64-hex-sha256>",
  "source_row": 1,
  "raw": {
    "CPD #": "ALP-A-42-00609-00001",
    "Manufacturer Product Code": "ZR7-AW-304-ARG",
    "U-factor": "0.17",
    "SHGC": "-",
    "VT": "0.42",
    "Condensation Resistance": "71",
    "Air Leakage": "≤ 0.3",
    "Product Description": "..."
  },
  "context": {
    "manufacturer": "Alpen HPP, LLC",
    "series": "ALP-A-42",
    "operator_type": "PRAW",
    "frame_sash_material": "Fiberglass",
    "page_index": 1
  },
  "footnotes": [
    "'-' indicates no NFRC certified value for that SKU"
  ]
}
```
Required keys per line (`PROJECT.md` Interface Contracts): `source_id`, `source_sha256`, `source_row`, `raw` (mapping exact source column header → verbatim string or `null`), `context`, `footnotes`.

### 4.2 Adapter Discipline (`ingestion/adapters/*.py`)
Adapters convert archived Bronze blobs (`.materials/blobs/...`) into `ingestion/silver/<batch_id>/`:
1. **Read from Archived Bronze Only (during extraction):** Once Bronze files are fetched and archived via `import-source`, adapters parse the local `.materials/blobs/<sha256>.<ext>` referenced by `data/sources/**/*.yaml`—never reading unarchived scratch files.
2. **Polite Acquisition Rate-Limiting:** Any capture script fetching public web directories (e.g., NFRC CPD paginated ASP.NET tables) **must** enforce `>= 1.0–2.0 s` delay between requests, use a descriptive `User-Agent`, and respect server errors/timeouts cleanly.
3. **Zero Ontology Loss & Zero Filtering:** Do **not** drop out-of-scope rows (e.g., `ALP-M-28` sliding glass doors), do **not** drop minor vendor columns (e.g., `Spacer`, `Grid`, `Gap Widths`), do **not** strip `"≤ "` or convert `"-"`, and do **not** convert units in Silver. Filtering and normalization happen deterministically in Silver → Gold (`ingest-map`) so every row and column can be reconciled 100% by `ingest-verify`.
4. **Header, Unit & Footnote Preservation:** Extract header-row unit strings into `manifest.json["units"]` and table/page footnotes into `manifest.json["footnotes"]` and per-row `footnotes` when applicable.
5. **Denominator Capture:** Record registry/brand/line denominator counts (e.g., brand count, product-line count, line declared SKU count) in `manifest.json["denominator"]`.

---

## 5. Conservative Schema-Fit, Quarantine & Schema-Split Governance (R2)

Ingested records must never cause pedantic false-positive quarantines or schema bloat (`data/guides/` or `data/systems/` explosion). Every source attribute and source record is governed by a calibrated **4-way disposition policy**.

### 5.1 Four-Way Disposition Decision Matrix

| Disposition | Decision Rule / Trigger | Fenestration / NFRC CPD Examples | Non-Window Component Examples |
|---|---|---|---|
| **1. Fit to Existing Gold Schema (`mapped`)** | Physical form, Uniformat II / IFC class, `expectedProfile.interfaces`, and governing test standard match an existing `referenceDesign`; attributes map cleanly to registered `data/guides/` terms (`SI_CONVERSIONS` supported) or `IDENTIFIER_NAMESPACES`. | `ALP-A-42` Awning (`PRAW`), Casement, Hung, Picture, Gliding, Transom → `envelope.openings.window` (`B2020`, `IfcWindow`). Map `U-factor` (`Btu/(h·ft²·°F)`), `SHGC`, `VT`, `Air Leakage` (`"≤ 0.3"` → `0.3 cfm/ft²` + `"<= 0.3"` in `conditions`), `CPD #` → `nfrc` identifier, verified cavity gas (`ARG`/`AIR`) → `madeOf`. | XPS/Polyiso/Mineral Wool boards (`ASTM C578`/`C1289`/`C612`) → `envelope.walls.continuous-insulation`; TPO/EPDM single-ply (`ASTM D6878`/`D4637`) → `envelope.roofing.membrane`; Clay brick/CMU (`ASTM C216`/`C90`) → `envelope.walls.masonry-veneer`; Acrylic latex (`EPA Method 24`) → `interiors.finishes.architectural-coatings`. |
| **2. Retain in Silver `unmapped_residual` (or `ignored` with reason)** | Benign vendor/registry attributes **not** in `expectedProfile`, OR metrics whose governing test standard differs from an existing `propertyGuide` (preventing silent conflation), OR internal marketing/option descriptors, OR UI/formatting columns (`ignored` with reason). **Do NOT quarantine and do NOT mint new schema terms.** | `Condensation Resistance` (**NFRC 500**, distinct from `condensationResistanceFactor` which cites **AAMA 1503** in `data/guides/properties/structural-envelope.yaml`), `Manufacturer Product Code`, `Group ID`, `Ventilation Rating`, `Spacer` code (`SS-D`), `Grid` (`N`), `Divider`, `Tint` (`CL`), `Low-E` coating code, `Gap Widths`, raw `Product Description`, modal `VT of Glass (%)` when whole-window `VT` is mapped. | Insulation pallet/bundle counts, R-value at secondary mean temp (`40 °F` when `75 °F` is mapped), ink-marking color; Roofing roll dimensions or seam-weld temperature window; Masonry IRA / modular size nickname; Paint dry-to-touch time, 60° gloss, or can SKU suffix; UI link/checkbox columns (`ignored`). |
| **3. Route to Quarantine (`quarantine.jsonl`)** | Record violates core `referenceDesign`/interface compatibility, governing standard/measurement boundary, required identity/provenance, core metric parseability, unique ID consistency, or hard physical impossibility bounds. **Never enters Gold.** | `ALP-M-28` Sliding Glass Door (`DDSG`), Swinging Doors (`DRSW`), Skylights (`SKFX`/`SKOP`/`SKDM`/`TDDY`), Curtain/Window Wall (`GWCW`/`GWWW`/`GWSP`), Garage Doors (`VAGD`) in a window batch; missing `CPD #`; blank/sentinel/non-numeric required `U-factor`; differing metrics on duplicate `CPD #`; `U <= 0` or `SHGC > 1.0`. | Spray polyurethane foam (`FoamedInPlace`) in `continuous-insulation` board batch; Asphalt shingles in `envelope.roofing.membrane`; Mortar bag in `brick`/`CMU` unit batch; EPD missing EN 15804 `scope` or `CO2e` `quantity.basis`; Center-of-glass IGU row mixed into `whole-window` batch without `envelope.openings.window.igu` target. |
| **4. Propose Schema Split / Guide Addition (`docs/discovery/` → `add-building-component`)** | High-bar governance gate ONLY when an entire component family or cross-vendor standard metric fails Fit and cannot responsibly sit in `unmapped_residual`. Must be vetted in `docs/discovery/` first. | Splitting out `envelope.openings.door` (`08 10 00` / `IfcDoor` — ADA threshold, egress hardware, door `NAFS`) or `envelope.openings.skylight` (`08 60 00` — sloped roof-curb drainage, snow/hail loads). **Never** split by window `operationType` (already unified via `data/guides/parameters/fenestration.yaml`). | Splitting `envelope.roofing.steep-slope-shingle` (`07 31 00`) from `envelope.roofing.membrane` (`07 54 00`), or adding a cross-vendor `propertyGuide` backed by primary standards + `SI_CONVERSIONS` + `openEPD` (e.g., if NFRC 500 `condensationResistance` is later promoted as a separate guide term from AAMA 1503 `condensationResistanceFactor`). |

### 5.2 Calibrated Quarantine `reason_code` Taxonomy
Every record routed to `ingestion/quarantine/<batch_id>/quarantine.jsonl` **must** carry one of these 6 canonical `reason_code` values:

1. **`design-scope-mismatch`** — Record's physical product category, operator type, Uniformat II / IFC class, or `expectedProfile.interfaces` conflict with `mapping.targetDesign` (e.g., `DDSG` sliding glass door `ALP-M-28` in an `envelope.openings.window` batch).
2. **`standard-or-scope-conflict`** — Test standard or measurement boundary conflicts with the mapping target and cannot be disambiguated (e.g., a `center-of-glass` IGU row in a `whole-window` batch, or an EPD property lacking EN 15804 `scope` or `"CO2e"` + `quantity.basis` required by `validator.py`).
3. **`missing-required-identity-or-provenance`** — Missing or un-sluggable primary key (`idTemplate` placeholder blank, violates `ID_RE`), missing `label`, or missing `source_id` / `source_sha256`.
4. **`missing-or-unparseable-core-metric`** — Any column listed in `mapping.quarantineRules.requiredMetrics` is blank or sentinel (`"-"`), **OR** any mapped numeric column contains unparseable non-sentinel text (which would raise `CompileError` in `tables.py:expand_variants_table`).
   - *Sentinel Calibration Rule:* Sentinels (`"-"`, `"N/A"`, `"NR"`, `"TBD"`) on **optional/nullable** columns listed in `sentinelToUnknownColumns` (for example, `SHGC` or `VT` or `Air Leakage` when core `U-factor` is certified) convert deterministically to Gold `state: "unknown"` rather than causing pedantic quarantine. Only columns explicitly marked in `requiredMetrics` trigger quarantine on sentinels.
5. **`duplicate-id-conflict`** — Two records share a registry identifier in `UNIQUE_IDENTIFIER_NAMESPACES` (`cas`, `nfrc`, `openepd`, `epd`, `gtin`, enforced unique per `(kind, namespace, value.lower())` by `validator.py`)—either within the Silver batch or against existing Gold `data/`—with **differing** normalized core properties or differing `productModel` / `realizesDesign`. (Exact-metric duplicates deduplicate cleanly into `deduplicated_rows` instead of quarantining.)
6. **`bounds-hard-violation`** — Numeric value violates physical or mathematical impossibility bounds (`bounds[prop].hardMin` / `hardMax`, e.g., `uFactor <= 0`, `SHGC < 0` or `> 1.0`, `VLT < 0` or `> 1.0`, `airInfiltration < 0`, `density <= 0`). Plausible extremes outside `softMin` / `softMax` emit non-blocking review flags in Verification (Section 7), never quarantine.

### 5.3 Quarantine Output Contract (`ingestion/quarantine/<batch_id>/`)
Matched verbatim to `PROJECT.md` Interface Contracts:
- **`quarantine.jsonl`** (one JSON object per quarantined record):
  ```json
  {
    "source_id": "source.nfrc.cpd-alpen-alp-m-28",
    "source_row": 1,
    "record_key": "ALP-M-28-00001-00001",
    "reason_code": "design-scope-mismatch",
    "reason_detail": "operator_type 'DDSG' (Sliding Glass Door) excluded from targetDesign 'envelope.openings.window'",
    "raw": { "...": "..." }
  }
  ```
- **`summary.json`**:
  ```json
  {
    "batch_id": "nfrc-alpen-2026-12",
    "quarantined_count": 12,
    "by_reason": {
      "design-scope-mismatch": 12
    }
  }
  ```

### 5.4 High-Bar Schema Split & `data/guides/` Addition Criteria
Per `AGENTS.md` and `.agents/skills/add-building-component/SKILL.md`:

- **New `referenceDesign` split requires ALL 3 conditions:**
  1. Distinct **Uniformat II / IFC 4.3 / openEPD** category (`MasterFormat` / `CATEGORY_TREE`);
  2. Distinct physical `interfaces` or `materialRoles` in `expectedProfile` (not merely different `operationType`, `finishColor`, or `nominalRValue` parameter values);
  3. Distinct governing test standards or core decision metrics that cannot be represented cleanly via `statement.scope` or `productModel.parameters`.
- **New `data/guides/` term (`propertyGuide`, `parameterGuide`, `interfaceGuide`) requires ALL 4 conditions:**
  1. Multi-vendor reusability across catalogs (never single-vendor column names);
  2. Authoritative primary standard (`ASTM`, `NFRC`, `AAMA`, `ISO`, `RSMeans`) or `openEPD` field in `externalRefs`;
  3. Canonical SI `ucumUnit` + matching `SI_CONVERSIONS` key (`building_materials/model.py`) + SI-aligned `bands` (if banded, `validator.py`);
  4. Prior vetting in `docs/discovery/queue.yaml` and `docs/discovery/component-source-registry.md` before promotion into `data/`.

---

## 6. Deterministic Silver-to-Gold Mapping Specification (R1)

Silver-to-Gold transformation is driven declaratively by YAML mapping specs under `ingestion/mappings/<spec>.yaml` and executed by the domain-agnostic mapper `building_materials/ingest.py` (`ingest-map`).

### 6.1 Declarative Mapping Spec Format (`ingestion/mappings/<spec>.yaml`)
Aligned with `PROJECT.md` Interface Contracts (refining `bounds` into two-tier `hardMin`/`hardMax`/`softMin`/`softMax` and supporting both `sourceRef.sourceId` and `sourceRef.sourceIdColumn`):

```yaml
schemaVersion: 1
specId: nfrc-window-v1
targetDesign: envelope.openings.window

productModel:
  id: product.alpen.zenith-alp-a-42
  label: "Alpen Zenith ALP-A-42 Awning Window"
  manufacturedBy: actor.alpen
  masterformat: "08 53 13"
  uniformat2: B2020
  variantIdTemplate: "product.alpen.zenith-alp-a-42.{sku_slug}"
  variantLabelTemplate: "Alpen Zenith ALP-A-42 ({nfrc_id})"
  csvFile: zenith-alp-a-42-skus.csv
  identifiers:
    - namespace: nfrc
      value: "{nfrc_id}"
  # Static model-wide variantDefaults ONLY (tables.py:apply_model_inheritance does NOT
  # interpolate {placeholder} links here, and requires evidence on variantDefaults.defaults
  # or productModel.defaults).
  variantDefaults:
    defaults:
      basis: simulated
      scope: whole-window
      method: NFRC 100 / 200 / 400
      evidence:
        - source: source.nfrc.cpd-alpen-alp-a-42-p1
          locator: { table: gvResults, section: "Series Summary" }
    links:
      - predicate: realizesDesign
        target: envelope.openings.window

# Row-parameterized links emitted by ingest-map into Gold variantsTable.links
# (where tables.py:expand_variants_table interpolates {placeholder} targets per row).
variantLinks:
  - predicate: madeOf
    target: "{frame_material}"
    qualifiers: { role: frame and sash }

# Explicit derived CSV columns referenced by templates or variantLinks
# (every {placeholder} must match tables.PLACEHOLDER_RE = \{([A-Za-z0-9_.-]+)\}).
derivedColumns:
  sku_slug:
    from: "CPD #"
    transforms: [strip, slugify]
  frame_material:
    fromContext: frame_sash_material
    valueMap:
      Fiberglass: material.fiberglass-pultruded   # target material.* IDs verified via search
      Vinyl: material.upvc-frame
      Aluminum: material.aluminum-6063-t6

# Supports either `sourceId` (single-source) or `sourceIdColumn` (multi-source Silver batch).
# When `sourceIdColumn` is used, ingest-map emits `source_id` into the Gold CSV and sets
# `variantsTable.defaults.evidence[0].source: "{source_id}"` for per-row interpolation.
sourceRef:
  sourceIdColumn: source_id
  locatorTemplate:
    table: gvResults
    row: "{nfrc_id}"

# 100% of Silver columns from manifest.json["columns"] / records.jsonl must be classified:
columns:
  "CPD #":
    disposition: mapped
    target: identifier
    namespace: nfrc
    csvColumn: nfrc_id
    transforms: [strip]
  "Manufacturer Product Code":
    disposition: unmapped_residual
    reason: "Vendor internal catalog code; NFRC CPD # is the canonical unique variant identifier."
  "U-factor":
    disposition: mapped
    target: property
    property: uFactor
    csvColumn: u_factor
    unit: "Btu/(h·ft²·°F)"
    scope: whole-window
    basis: simulated
    method: NFRC 100
    transforms: [strip, sentinel_to_unknown, parse_float]
  "SHGC":
    disposition: mapped
    target: property
    property: solarHeatGainCoefficient
    csvColumn: shgc
    unit: "1"
    scope: whole-window
    basis: simulated
    method: NFRC 200
    transforms: [strip, sentinel_to_unknown, parse_float]
  "VT":
    disposition: mapped
    target: property
    property: visibleLightTransmittance
    csvColumn: vt
    unit: "1"
    scope: whole-window
    basis: simulated
    method: NFRC 200
    transforms: [strip, sentinel_to_unknown, parse_float]
  "Condensation Resistance":
    disposition: unmapped_residual
    reason: "NFRC 500 Condensation Resistance (1-100) uses a different standard than registered condensationResistanceFactor (AAMA 1503); retained in Silver without conflation."
  "Air Leakage":
    disposition: mapped
    target: property
    property: airInfiltration
    csvColumn: air_infiltration
    unit: "cfm/ft²"
    scope: whole-window
    basis: measured
    method: NFRC 400
    # Translated by ingest-map into Gold variantsTable.columns.air_infiltration.conditions: "{air_conditions}"
    # with a non-empty string emitted on EVERY row of `air_conditions` in the Gold CSV.
    conditionsColumn: air_conditions
    transforms: [strip, sentinel_to_unknown, strip_inequality_with_condition, parse_float]
  "Product Description":
    disposition: unmapped_residual
    reason: "Free-text NFRC glazing/spacer/gap configuration summary; structured material links derive from vetted context/model rules."
  # Any UI-only columns extracted by an adapter (e.g., portal action links) must be declared as:
  # "View Details": { disposition: ignored, reason: "HTML portal UI action link with no product data." }

quarantineRules:
  contextPredicates:
    operator_type_not_in: ["AW", "PRAW", "CA", "PRCA", "SH", "DH", "HS", "FX", "PC", "TR"]
  requiredMetrics: ["U-factor"]
  sentinelToUnknownColumns: ["SHGC", "VT", "Air Leakage"]
  sentinelTokens: ["-", "N/A", "NA", "NR", "TBD"]
  deduplicateExactDuplicates: false

bounds:
  uFactor: { hardMin: 0.01, hardMax: 17.0, softMin: 0.45, softMax: 8.52, unit: "W/(m²·K)" }
  solarHeatGainCoefficient: { hardMin: 0.0, hardMax: 1.0, softMin: 0.05, softMax: 0.85, unit: "1" }
  visibleLightTransmittance: { hardMin: 0.0, hardMax: 1.0, softMin: 0.05, softMax: 0.85, unit: "1" }
  airInfiltration: { hardMin: 0.0, hardMax: 25.4, softMin: 0.0, softMax: 2.54, unit: "L/(s·m²)" }

outlierZThreshold: 3.5
outlierIqrFactor: 1.5
```

**Mandatory Rules:**
- Every column present in Silver `manifest.json["columns"]` and `records.jsonl` `raw` dicts **must** appear in `columns` with `disposition` in `{mapped, ignored, unmapped_residual}` (`ignored` requires non-empty `reason`; `mapped` declares target `property | identifier | locator | label | link | conditions` and transforms).
- Every `{placeholder}` used in `variantIdTemplate`, `variantLabelTemplate`, `identifiers`, `variantLinks`, or `locatorTemplate` must match `tables.PLACEHOLDER_RE` (`\{([A-Za-z0-9_.-]+)\}`) and resolve to an emitted Gold CSV column (either a `mapped` column's `csvColumn`, a `derivedColumns` entry, or `sourceRef.sourceIdColumn`).
- **`bounds` Reconciliation with `PROJECT.md`:** `PROJECT.md` summarizes `bounds` as `{ <property>: { min, max, unit } }`. This specification refines `bounds` into two tiers: `hardMin`/`hardMax` (Quarantine on physical impossibility) and `softMin`/`softMax` (non-blocking review warnings); `ingest.py` may also accept bare `min`/`max` aliases as `hardMin`/`hardMax`.

### 6.2 Deterministic Silver-to-Gold Transform Catalog

All transforms run purely deterministically on Silver `raw` + `context` strings to guarantee compatibility with `compiler.py`, `tables.py`, `validator.py`, and `audit.py`:

1. **`ID_RE` Slug Normalization (`building_materials/model.py:ID_RE`, `validator.py`):**
   - `slugify`: lowercase, replace runs of `[^a-z0-9-]+` with `-`, collapse `--+` to `-`, strip leading/trailing `.` and `-`.
   - Assert result matches `^[a-z0-9]+([.-][a-z0-9]+)*$`; if empty or invalid, route row to Quarantine (`missing-required-identity-or-provenance`).
2. **Sentinel-to-State vs. Blank Omission & Short-Circuit (`building_materials/tables.py:expand_variants_table`):**
   - If the column is in `requiredMetrics` and value is blank or in `sentinelTokens` (`"-"`, `"N/A"`, `"NA"`, `"NR"`, `"TBD"`), route to Quarantine (`missing-or-unparseable-core-metric`).
   - If the column is in `sentinelToUnknownColumns` and value matches `sentinelTokens`, `sentinel_to_unknown` emits `"unknown"` (or `"withheld"` when explicitly flagged) and **immediately short-circuits** any subsequent numeric transforms in that column's pipeline (`strip_inequality_with_condition`, `parse_float`), passing `"unknown"` / `"withheld"` directly to the Gold CSV so `tables.py` lowers it to `state: unknown` / `state: withheld` instead of calling `float("-")` (`CompileError`).
   - If an optional cell is genuinely blank (`""` or `null`) and not a sentinel, emit `""` (short-circuiting numeric transforms) so `tables.py` cleanly omits the statement (`tables.py:155–156`).
3. **Inequality & Formatting Stripping with Condition Preservation (`tables.py`, `graph.schema.json`):**
   - **Important `tables.py` / Schema Constraint:** `building_materials/tables.py:expand_variants_table()` supports `conditions` (interpolated via `_interpolate_obj()`) and `locatorColumn`—it does **NOT** implement a `conditionsColumn` key—and `graph.schema.json` requires `statement.conditions` to have `minLength: 1`.
   - Therefore, when a mapping column specifies `conditionsColumn: <csv_col>`, `ingest-map`:
     1. Translates `conditionsColumn: <csv_col>` into Gold `variantsTable.columns.<col>.conditions: "{<csv_col>}"` (never emitting `conditionsColumn` into Gold YAML);
     2. Short-circuits immediately on `"unknown"` / `"withheld"` (from `sentinel_to_unknown`) or blank `""`, while still populating a **non-empty string** in `<csv_col>` on every row (e.g., `"Reported as sentinel '-' in primary NFRC record"` for `"unknown"` rows because `tables.py:159–161` still interpolates `conditions` onto `state: unknown` statements; blank `""` metric cells skip the property branch entirely);
     3. For numeric cells carrying leading inequality glyphs (`"≤ 0.3"`, `"<= 0.3"`, `"< 0.3"`, `">= 65"`, `"> 10"`): strips the operator to emit clean numeric `"0.3"` for `float(raw_val)` and writes a non-empty qualifier string to `<csv_col>` (e.g., `"Reported as '≤ 0.3 cfm/ft²' in primary NFRC record"`);
     4. For exact numeric rows without inequality glyphs: writes a **non-empty** baseline condition string to `<csv_col>` (e.g., `"Certified per NFRC 400"` or `"Reported verbatim in primary NFRC record"`) so `tables.py` never writes `conditions: ""` (which fails `graph.schema.json` `minLength: 1`).
   - Strip thousands separators (`"1,200"` → `"1200"`) and trailing `"%"` when `unit: "%"` (`"42%"` → `"42"`, because `SI_CONVERSIONS["%"] = (0.01, "1")` scales `42` → `0.42`).
   - Any remaining non-numeric text on a numeric-mapped column routes to Quarantine (`missing-or-unparseable-core-metric`).
4. **Verbatim `SI_CONVERSIONS` Unit Strings (`model.py:SI_CONVERSIONS`, `validator.py`):**
   - Mapping `unit` **must** match a key in `building_materials/model.py:SI_CONVERSIONS` verbatim (e.g., `"Btu/(h·ft²·°F)"`, `"cfm/ft²"`, `"psf"`, `"psi"`, `"ksi"`, `"MPa"`, `"mil"`, `"perm"`, `"h·ft²·°F/Btu"`, `"kg/m³"`, `"kg/m²"`, `"g/L"`, `"USD/ft²"`, `"a"`/`"years"`, `"1"`, `"%"`).
   - Note that `data/guides/properties/*.yaml` uses ASCII UCUM strings in `ucumUnit` (e.g., `W/(m2.K)`, `L/(s.m2)`), whereas `SI_CONVERSIONS` keys use `W/(m²·K)` / `W/(m2*K)` and `L/(s·m²)`. Mapping specs must always emit exact `SI_CONVERSIONS` keys—never rounded parenthetical conversions (`ingest-vendor-catalog/SKILL.md`).
5. **EPD Property Guardrails (`model.py:EPD_PROPERTIES`, `EN15804_SCOPE_RE`, `validator.py`):**
   - For `gwp`, `gwpFossil`, `gwpBiogenic`, `gwpLuluc`, and `embodiedCarbon`: mapping **must** specify a valid EN 15804 `scope` matching `EN15804_SCOPE_RE` (e.g., `A1-A3`, `A1-A3+C1-C4+D`), `unit` containing `"CO2e"` (e.g., `"kg CO2e"`, `"kg CO2e/m²"`, `"kg CO2e/m³"`, `"kg CO2e/t"`), and a non-empty `quantityBasis` (`quantity.basis`, e.g., `"1 m² fenestration assembly"`). Missing any of these triggers Quarantine (`standard-or-scope-conflict`).
6. **`locatorTemplate` Compliance (`graph.schema.json`, `validator.py`):**
   - PDF sources (`application/pdf`): template must resolve integer `page >= 1` plus `>= 1` structural key (`table`, `row`, `section`, `figure`, `quote`).
   - Non-PDF sources (`text/html`, `text/csv`, `application/json`): template must resolve `>= 1` key from `{table, row, column, section, anchor, quote}` and must **not** emit `page`.
7. **Explicit `scope` & `basis` (`compiler.py`, `audit.py`):**
   - Every mapped property statement sets explicit `basis` (`measured`, `simulated`, `manufacturer-declared`, `specification`, `typical-reference`, `inferred`) and explicit `scope` (`whole-window`, `center-of-glass`, `whole-assembly`, `material`, or EN 15804 module) so `audit.py` emits zero `property-missing-scope` warnings.
8. **Duplicate-Variant Mitigation & Accounting (`audit.py`):**
   - `run_audit()` computes `possible-duplicate-variant` signatures from `(model, sorted madeOf targets, sorted direct non-inherited (property, scope, quantity/value/state))`—**excluding `identifiers`, `label`, `conditions`, and `evidence`**.
   - Therefore, mapping specs should:
     - (a) Populate per-row `madeOf` links (via `variantLinks` → Gold `variantsTable.links`) when Silver encodes real material differences (e.g., `argon-fill` vs. `air-fill` or `stainless-steel-304` vs. `aluminum-spacer`, matching `data/products/vitro/solarban-70.yaml`);
     - (b) Optionally enable `deduplicateExactDuplicates: true` to collapse identical metric+material rows to a canonical SKU while logging every dropped row in `deduplicated_rows`; or
     - (c) Retain all distinct certified IDs (`nfrc`) when required for registry completeness and explicitly reconcile the resulting `possible-duplicate-variant` count in `ingestion/reports/<batch_id>-report.{json,md}` (never inventing fake Gold properties to silence the warning).

### 6.3 Gold Emission Contract & `ingest-map` CLI
`ingest-map` emits **only** canonical Gold YAML + CSV under `--out-data` (never writing directly to SQLite):
- `data/actors/manufacturers/<vendor>.yaml`: minimal `actor` (`id`, `kind: actor`, `label`, `guide.summary`, `guide.firm: { segment, website }`) authored after `search` confirms no duplicate exists.
- `data/products/<vendor>/<line>.yaml`: `productModel` (`manufacturedBy`, `realizesDesign`, `identifiers`, `parameters` with archived `evidence`, `compatibleWith` interfaces, static-only `variantDefaults` with `evidence` on `variantDefaults.defaults`, and `variantsTable` pointing to `<line>-skus.csv`). Inside `variantsTable`:
  - `defaults.evidence[0].source` is either the static `sourceRef.sourceId` or `"{source_id}"` (when `sourceRef.sourceIdColumn` is configured), with `locator` rendered from `sourceRef.locatorTemplate` (e.g., `{ table: gvResults, row: "{nfrc_id}" }`), which `tables.py:expand_variants_table()` interpolates per row;
  - `links` holds row-templated links emitted from mapping `variantLinks` (e.g., `target: "{frame_material}"`), never placed in `variantDefaults.links`;
  - `columns.<col>.conditions` holds `"{<csv_col>}"` translated from mapping `conditionsColumn` (never emitting a `conditionsColumn` key into Gold YAML).
- `data/products/<vendor>/<line>-skus.csv`: UTF-8 CSV containing **only** the columns referenced by Gold `variantsTable` (`sku_slug` / `idTemplate` placeholders, `nfrc_id` / `labelTemplate` & `identifiers` placeholders, `source_id` when `sourceRef.sourceIdColumn` is used, `variantLinks` placeholders such as `frame_material`, mapped metric columns such as `u_factor`/`shgc`/`vt`/`air_infiltration`, `locatorTemplate` placeholders, and non-empty `conditions` columns such as `air_conditions`).

**CLI Contract (`building_materials/cli.py` → `building_materials/ingest.py`):**
```powershell
python -m building_materials ingest-map `
  --silver ingestion/silver/<batch_id> `
  --mapping ingestion/mappings/<spec>.yaml `
  --out-data data `
  --quarantine ingestion/quarantine/<batch_id> `
  [--dry-run]
```
`--dry-run` evaluates classification, transforms, quarantine routing, and deduplication counts without mutating `data/` or `ingestion/quarantine/`.

---

## 7. Verification, Accounting & Registry-Denominator Coverage (R3)

Verification is executed ad hoc via `building_materials/ingest.py` (`ingest-verify`) and writes `ingestion/reports/<batch_id>-report.json` and `<batch_id>-report.md`.

### 7.1 `ingest-verify` CLI & Report Contract
```powershell
python -m building_materials ingest-verify `
  --silver ingestion/silver/<batch_id> `
  --mapping ingestion/mappings/<spec>.yaml `
  --data data `
  --quarantine ingestion/quarantine/<batch_id> `
  --out ingestion/reports/<batch_id> `
  [--spot-check 10]
```
Notice `--out` is a report prefix writing `<prefix>-report.json` and `<prefix>-report.md` (matching `ingestion/reports/<batch_id>-report.{json,md}` in `PROJECT.md`).

Top-level JSON keys in `<batch_id>-report.json` (`PROJECT.md` Interface Contracts):
- `batch_id`, `spec_id`, `target_design`, `generated_at`
- `row_accounting`
- `column_accounting`
- `bounds_and_outliers`
- `denominator_coverage`
- `spot_checks`
- `audit_alignment` (optional summary of `possible-duplicate-variant` / `unused-source` expectations)

### 7.2 Exact Conservation Invariants (Zero Silent Drops)
1. **Bronze → Silver Lossless Conservation:**
   $$\text{bronze\_rows} = \text{silver\_rows} \quad (\texttt{bronze\_equals\_silver == true})$$
   Checked by summing `row_count` across `manifest.json["sources"]` and comparing against the exact line count of `records.jsonl`.
2. **Silver Partition Conservation:**
   $$\text{silver\_rows} = \text{gold\_mapped\_rows} + \text{quarantined\_rows} + \text{deduplicated\_rows} \quad (\texttt{silver\_conserved == true})$$
   - `gold_mapped_rows`, `quarantined_rows`, and `deduplicated_rows` must represent **pairwise-disjoint** sets of Silver `record_key`s ($\text{Gold} \cap \text{Quarantine} = \emptyset$, $\text{Gold} \cap \text{Dedup} = \emptyset$, $\text{Quarantine} \cap \text{Dedup} = \emptyset$).
   - Every collapsed entry in `deduplicated_rows` logs `{dropped_record_key, kept_record_key, unique_id, reason: "exact-duplicate"}`.
3. **100% Column / Field Disposition Accounting:**
   Let $C_{\text{silver}}$ be the union of `manifest.json["columns"]` and all keys appearing in `records.jsonl` `raw` dicts. Every $c \in C_{\text{silver}}$ must appear in **exactly one** disposition bucket in `mapping.columns`:
   $$\text{unaccounted} = C_{\text{silver}} \setminus (\text{mapped} \cup \text{ignored} \cup \text{unmapped\_residual}) = \emptyset, \quad \text{overlaps} = \emptyset, \quad \text{coverage\_pct} = 100.0$$
   Every entry in `ignored` must carry a non-empty `reason`.

### 7.3 Two-Tier Physical Bounds, Sentinels & Robust Peer-Group Outliers
All numeric verification checks operate on canonical SI values (`to_si_quantity` in `building_materials/model.py`), never raw imperial strings:
1. **Sentinels & Inequalities:**
   - Gold `state: "unknown"` / `"withheld"` statements are excluded from numeric bounds/outlier math and tallied in `sentinel_counts` (never silently dropped).
   - Inequality-stripped values (e.g., `"≤ 0.3"` → `0.3 cfm/ft²`) are evaluated at the bound `0.3` (converted to SI) and tagged `is_upper_bound: true`.
2. **Two-Tier Bounds (`bounds_violations`):**
   - **Hard Bounds (`hardMin` / `hardMax`):** Physical/mathematical impossibilities (e.g., `uFactor <= 0`, `SHGC` or `VLT` outside `[0, 1]`, `airInfiltration < 0`, `density <= 0`). Pre-Gold mapper routes these to Quarantine (`bounds-hard-violation`); `ingest-verify` fails if any Gold row violates `hardMin`/`hardMax`. Note: `gwpBiogenic` legitimately permits negative uptake values (e.g., `-843.66 kg CO2e/m³` in `data/products/awc/wood-framing.yaml`), so `hardMin` is unset or appropriately negative for biogenic carbon.
   - **Soft Bounds (`softMin` / `softMax`):** Plausible engineering extremes (e.g., `uFactor` outside `[0.45, 8.52] W/(m²·K)` / `[0.08, 1.50] Btu/(h·ft²·°F)`, `SHGC` outside `[0.05, 0.85]`, `VLT` outside `[0.05, 0.85]`, `airInfiltration > 2.54 L/(s·m²)` / `0.50 cfm/ft²`). Emit non-blocking `severity: "warning"` review flags—never silent drops or auto-quarantine.
3. **Dual Robust Peer-Group Outlier Detection (`peer_outliers`):**
   - **Peer Group:** All numeric (`si_value IS NOT NULL`) `productVariant` statements sharing `(realizesDesign, property, scope)` across existing Gold SQLite + newly mapped variants (aligned with `building_materials/compare.py:catalog_stats`). Require `n >= 5`; smaller groups log `skipped_small_peer_group` rather than noisy flags.
   - **Detector 1 — Tukey IQR Fence:** Flag if $x < Q_1 - k \cdot \text{IQR}$ or $x > Q_3 + k \cdot \text{IQR}$ (`k = outlierIqrFactor`, default `1.5`). Skip IQR fence when $\text{IQR} = 0$ (e.g., clustered air-leakage ceilings).
   - **Detector 2 — Modified Z-Score (MAD):** Compute $\text{MAD} = \text{median}(|x - \tilde{x}|)$ and $M_i = \frac{0.6745 (x_i - \tilde{x})}{\text{MAD}}$. Flag if $|M_i| > Z_{\text{thresh}}$ (`outlierZThreshold`, default `3.5`). If $\text{MAD} = 0$ (common when `>50%` of SKUs share `"<= 0.3 cfm/ft²"`), avoid division by zero and flag only values $x_i \neq \tilde{x}$ as `mad_zero_deviation`.
   - Outliers are **human/agent review flags**, never automated deletions.

### 7.4 Three-Hop Spot-Check Protocol (`--spot-check N`)
Because `building_materials/audit.py` only parses and cross-checks text/numbers on `application/pdf` blobs (`run_audit()` skips `text/html`, `text/csv`, `application/json`), `ingest-verify` closes this gap with a mandatory 3-hop verification on `N` sampled Gold SKUs (default `min(10, gold_mapped_rows)`, stratified across min/max/median of the primary metric, first/last rows, inequality/sentinel rows, and deterministic random fill):
1. **Hop 1 (Gold ↔ SQLite `MaterialStore`):** Confirm `productVariant` exists in `.materials/materials.db`, `identifiers` match, `quantity` and `siQuantity` (`to_si_quantity`) match, and every `evidence[].source` resolves to an archived `source.*` node.
2. **Hop 2 (Gold ↔ Silver `records.jsonl`):** Join by `record_key` / `(source_id, source_row)` / unique identifier. Confirm Gold values equal Silver `raw` values after declared deterministic transforms (`"-"` → `unknown`, `"≤ X"` → `X` + `conditions`), units match `mapping.columns[col].unit`, and `locator` matches `source_row`.
3. **Hop 3 (Silver ↔ Bronze `.materials/blobs/<sha256>.<ext>`):** Confirm the Bronze blob exists on disk, its SHA-256 matches `manifest.json` and `data/sources/**/*.yaml`, and the raw identifier (`CPD #`) and raw metric strings exist verbatim inside the archived Bronze bytes/text.
Any discrepancy across any hop fails `ingest-verify` (`spot_checks.passed == false`).

### 7.5 Registry-Denominator Coverage Schema (`denominator_coverage`)
Every verification report records known registry scope vs. archived Bronze vs. extracted Silver vs. mapped Gold (`PROJECT.md`):
```json
{
  "denominator_coverage": {
    "registry": "NFRC CPD",
    "as_of": "2026-12-01",
    "denominator_source_id": "source.nfrc.cpd-alpen-product-lines",
    "scope_filter": "realizesDesign == envelope.openings.window",
    "total_brands": 761,
    "total_lines": 27,
    "target_brand_lines": 27,
    "target_brand_window_lines": 23,
    "ingested_lines": 1,
    "quarantined_lines": 1,
    "total_certified_skus_in_scope": 93,
    "silver_extracted_skus": 93,
    "ingested_skus": 93,
    "quarantined_skus": 0,
    "coverage_notes": "Archived 1 in-scope window line (ALP-A-42, 93/93 SKUs) plus 1 out-of-scope door line (ALP-M-28) verified in Quarantine."
  }
}
```
(`total_lines` records total lines in the scoped brand/registry denominator; `ingested_skus` reflects `gold_mapped_rows` within the target scope.)

### 7.6 Mandatory Repository Gates
After `ingest-verify` passes, every ingestion batch must pass all canonical repository commands:
```powershell
python -m building_materials validate
python -m building_materials build
python -m building_materials audit
python -m building_materials gaps <targetDesign> --tier catalog
python -m building_materials compare <new-sku> <baseline-sku>
python -m unittest discover -s tests -v
```

---

## 8. Structured Ad-Hoc Execution Workflow (Stages 0–6 & Gates)

This runbook governs manual or agent-invoked execution with **zero workflow automation**:

| Stage | Name | Actor | Concrete Actions & Commands | Artifacts Produced | Review / Check Gate |
|---|---|---|---|---|---|
| **Stage 0** | **Discovery, Slot Check & Lookup-Before-Mint** | Human / Agent | Verify `targetDesign` exists in `data/systems/` with 4-bucket `expectedProfile` and openEPD `declared_unit` in `docs/discovery/queue.yaml` (if missing, run `add-building-component` first). Run `python -m building_materials search "<vendor\|material\|id>"` to reuse existing `actor.*`, `material.*`, and `chem.*` IDs. Confirm capture chunks are `<= 32 MiB` (`MAX_ASSET_BYTES`). | Selected `targetDesign`, reused entity IDs, capture partition plan | **Gate 0:** Target slot & `expectedProfile` verified; zero duplicate `actor`/`material` planned; capture files `<= 32 MiB`. |
| **Stage 1** | **Bronze Primary Capture** | Human / Agent | Fetch primary registries/datasheets (rate-limit `>= 1–2 s` between web directory requests) and archive immediately via `python -m building_materials import-source <loc> --id <issuer.slug> [--url <origin>] --issuer "<Issuer>" --title "<Title>" --revision "<Rev>"`. | `.materials/blobs/<sha256>.<ext>`, `data/sources/<issuer>/<slug>.yaml` | **Gate 1:** All primary bytes archived with SHA-256; `mediaType` verified (`text/html`, `text/csv`, `application/json`, `application/pdf`); zero slug-immutability errors. |
| **Stage 2** | **Lossless Silver Extraction** | Adapter (`ingestion/adapters/<channel>.py`) | Parse archived Bronze blobs verbatim into `manifest.json` + `records.jsonl`. Preserve all headers, raw strings, sentinels, units, footnotes, `source_row`, and denominator counts without filtering or converting units. | `ingestion/silver/<batch_id>/manifest.json`, `records.jsonl` | **Gate 2:** `bronze_rows == silver_rows`; every source column & footnote appears in `manifest.json`; denominator metadata populated. |
| **Stage 3** | **Mapping Spec & Schema-Fit Review** | Human / Agent | Author `ingestion/mappings/<spec>.yaml`. Classify 100% of Silver columns (`mapped`, `ignored` + reason, or `unmapped_residual`), configure `SI_CONVERSIONS` units, `quarantineRules`, and `bounds`. Run `--dry-run`: `python -m building_materials ingest-map --silver ... --mapping ... --out-data data --quarantine ... --dry-run`. | `ingestion/mappings/<spec>.yaml` | **Gate 3 (Schema Governance Gate):** Zero unaccounted columns; no uncalibrated `data/guides/` bloat; quarantine rules match Section 5; `--dry-run` counts reviewed. |
| **Stage 4** | **Deterministic Gold & Quarantine Emission** | CLI (`ingest-map`) + Human/Agent | Run `python -m building_materials ingest-map --silver ingestion/silver/<batch_id> --mapping ingestion/mappings/<spec>.yaml --out-data data --quarantine ingestion/quarantine/<batch_id>`. Author minimal `data/actors/manufacturers/<vendor>.yaml` (and any new `material.*` with primary citations). | `data/products/<vendor>/<line>.yaml`, `<line>-skus.csv`, `data/actors/...`, `ingestion/quarantine/<batch_id>/{quarantine.jsonl,summary.json}` | **Gate 4:** Quarantined rows carry valid `reason_code`s and never touch `data/`; Gold CSV has zero raw sentinels or inequality glyphs. |
| **Stage 5** | **Ingestion Verification & 3-Hop Spot-Checks** | CLI (`ingest-verify`) + Human/Agent | Run `python -m building_materials ingest-verify --silver ... --mapping ... --data data --quarantine ... --out ingestion/reports/<batch_id> --spot-check 10`. Inspect `bounds_violations`, `peer_outliers`, `denominator_coverage`, and spot-check results. | `ingestion/reports/<batch_id>-report.{json,md}` | **Gate 5:** `bronze_equals_silver == true`, `silver_conserved == true`, `coverage_pct == 100.0` (`unaccounted == []`), bounds/outlier flags triaged, `N` spot checks pass with `0` discrepancies. |
| **Stage 6** | **Gold Graph & Repo Integrity Gates** | CLI + `unittest` | Run `validate`, `build`, `audit`, `gaps <targetDesign> --tier catalog`, `compare`, and `python -m unittest discover -s tests -v`. | Updated `.materials/materials.db` | **Gate 6:** `validate` valid (`exit 0`), `build` succeeds, `audit` reports `errors: 0` (warnings reviewed), `unittest` passes `100%`. |

---

## 9. Multi-Component Scaling Playbooks

Every building component family uses the same domain-agnostic `ingest-map` / `ingest-verify` engine and `schemaVersion: 1` mapping contract. Only the Bronze capture channel, Silver adapter (`ingestion/adapters/*.py`), and declarative mapping spec (`ingestion/mappings/*.yaml`) change:

| Component Family | Existing `targetDesign` (`data/systems/`) | Authoritative Bronze Channels (`docs/discovery/`) | Key `identifiers` & `SI_CONVERSIONS` Units | Core Mapped Properties (`expectedProfile`) | Typical `quarantineRules` Triggers | Typical `unmapped_residual` (Retain in Silver) |
|---|---|---|---|---|---|---|
| **1. Fenestration / Windows** | `envelope.openings.window` (`B2020`, `08 50 00`, `IfcWindow`), `.igu` | NFRC CPD (`search.nfrc.org`), NFRC Code Listing PDF, Manufacturer NAFS/Sizing PDFs, openEPD `NAFSFenestration` | `nfrc` (unique per variant), `epd`, `openepd`; `Btu/(h·ft²·°F)`, `1`, `cfm/ft²`, `psf` | `uFactor`, `solarHeatGainCoefficient`, `visibleLightTransmittance`, `airInfiltration`, `structuralDesignPressure`, `gwp`, `installedCostPerArea`, `serviceLife` | `operator_type_not_in` (`DDSG` doors, `DRSW`, `SKFX`/`SKOP` skylights, `GWCW` curtain wall); `scope != whole-window`; missing/non-numeric `uFactor` | `Condensation Resistance` (NFRC 500 vs. AAMA 1503), `Manufacturer Product Code`, `Spacer`, `Grid`, `Gap Widths`, `Group ID`, `Tint`, `Divider` |
| **2. openEPD / HPD Product Batches** | Any of the realized `referenceDesign` slots | Building Transparency EC3 / openEPD JSON/API (`cchangelabs/openepd`), UL SPOT / SCS EPDs, HPDC Public Repository | `openepd`, `epd`, `hpd`, `cas`; `kg CO2e*` + `quantity.basis`, `kg/m³`, `kg/m²`, `a`, `1`/`%` | `gwp` (`EN15804_SCOPE_RE`, e.g. `A1-A3`), `gwpBiogenic`, `serviceLife`, `density`, `arealMass`, `recycledContent` | Missing EN 15804 `scope` or `"CO2e"` + `quantity.basis` on `gwp`; `declared_unit` incompatible with `targetDesign`; duplicate `openepd`/`epd` ID with differing GWP | PCR sub-clauses, LCIA uncertainty/`gwp_z_score`, background LCA software version, non-CAS proprietary HPD residuals |
| **3. Insulation, Sheathing, WRB & Flashing** | `envelope.walls.{continuous-insulation,cavity-insulation,sheathing,wrb}`, `envelope.openings.flashing` | ICC-ES ESRs, ASTM C518/C578/C1289/C1177/E96/E84 TDSs, APA PS 1/2, openEPD `BoardInsulation`/`BlanketInsulation`/`SheathingPanels`/`WeatherBarriers`/`FlashingAndSheetMetal` | `epd`, `openepd`, `astm`; `h·ft²·°F/Btu`, `perm`, `psi`, `psf`, `lb/ft²`, `lb/in`, `d`, `1` | `rValue`, `waterVaporPermeance`, `compressiveStrength`, `flexuralStrength`, `flameSpreadIndex`, `smokeDevelopedIndex`, `airInfiltration`, `peelAdhesion`, `uvExposureLimit`, `gwp` | Mixing un-normalized per-inch vs. whole-board R-values without thickness/conditions; missing ASTM E84/E96 method; spray foam (`FoamedInPlace`) in rigid board batch | Packaging roll/pallet counts, secondary-temp R-values (`40 °F` when `75 °F` mapped), fastener spacing tables, warranty text |
| **4. Masonry & Concrete** | `envelope.walls.masonry-veneer` (`04 21 00`), `substructure.foundations.concrete` (`A1010`, `03 30 00`) | NRMCA Regional Benchmark EPDs, BIA/NCMA/CCMPA EPDs, ASTM C39/C67/C90/C140/C270 TDSs, ASTM E1745 vapor barrier TDS | `epd`, `openepd`; `psi`/`MPa`, `lb/ft³`/`kg/m³`, `%`, `kg CO2e/m³`/`kg CO2e/t`, `perm` | `compressiveStrength`, `density`, `arealMass`, `waterAbsorption`, `waterVaporPermeance`, `gwp`, `installedCostPerArea`, `serviceLife` | Mixing mortar (`04 05 13`), masonry unit (`04 21 00`/`04 22 00`), and ready-mix (`03 30 00`) under wrong `targetDesign`; missing `quantity.basis` (`1 m³` vs. `1 t`) | Slump, max aggregate nominal size, air-entrainment % (unless needed in `conditions`), regional plant mix codes, brick modular nicknames |
| **5. Structural Framing (Wood & CFS)** | `envelope.walls.wood-framing` (`06 11 00`), `envelope.walls.steel-framing` (`05 40 00`) | AWC/CWC NDS & EPDs, AWPA U1, SFIA EPDs, ClarkDietrich / ASTM C955/C645 submittals | `epd`, `openepd`; `ksi`/`psi`/`MPa`, `lb/ft³`, `in`/`mil`, `1`/`%`, `kg CO2e/m³`/`kg CO2e/t` | `elasticModulus`, `compressiveStrength`, `tensileStrength`, `density`, `recycledContent`, `gwp`, `gwpBiogenic`, `serviceLife` | Mixing CFS (`05 40 00`) with wood framing (`06 11 00`); missing `gwpBiogenic` context or structural grade (`No. 2` vs. `LVL` vs. `50 ksi`) | Punchout spacing, flange knurling, bundle counts, preservative retention sub-codes (`UC3B` retained in `conditions`) |
| **6. Roofing Membranes** | `envelope.roofing.membrane` (`B3010`, `07 54 00`, `IfcRoof`) | CRRC Rated Products Directory, SPRI/UL/JM EPDs, ASTM D6878 (TPO) / D4637 (EPDM) / E1980 (SRI) TDSs | `epd`, `openepd`, `gtin`; `1` (SRI), `psi`, `perm`, `lb/ft²`/`kg/m²`, `mil` | `solarReflectanceIndex`, `tensileStrength`, `waterVaporPermeance`, `flameSpreadIndex`, `recycledContent`, `arealMass`, `gwp`, `serviceLife` | Liquid-applied coatings or steep-slope shingles mixed into single-ply `membrane`; ambiguous initial vs. aged SRI without `conditions` | Seam-welding temperature window, roll width/weight, fastener plate spacing notes |
| **7. Architectural Coatings** | `interiors.finishes.architectural-coatings` (`C3010`, `09 91 00`, `IfcCovering`) | UL/SCS Coating EPDs (`PaintByArea`/`Volume`/`Mass`), HPDs/SDSs, EPA Method 24 / SCAQMD 1113 / CDPH v1.2 | `epd`, `openepd`, `hpd`, `cas`; `g/L`, `perm`, `1`, `a`/`years`, `kg CO2e/m²` | `vocContent`, `waterVaporPermeance`, `flameSpreadIndex`, `gwp`, `serviceLife`, `installedCostPerArea` | Solvent industrial exterior coatings or intumescent fireproofing mixed into `interiors.finishes.architectural-coatings`; missing `quantity.basis` (e.g. `1 m² covered substrate`) | Sheen/gloss 60° angle, tint base SKU codes, scrub resistance cycles, dry-to-touch hours |
