# Quarantine Census & Schema-Promotion Triage (Waves 1–4)

> **Status:** Complete programmatic census and governance disposition of **100% of quarantined records** across all 49 `ingestion/quarantine/*/` batches (Waves 1–4, post-commit `d80b86d`).  
> **Zero-Rescrape Invariant:** Every record promoted in Stage 2 already lives verbatim in archived Bronze (`.materials/blobs/`) and Silver (`ingestion/silver/`). No external website re-scraping is required or permitted.  
> **Schema Discipline:** `graph.schema.json`, `guide.schema.json`, and `schema.sql` remain 100% untouched and domain-agnostic. Every Bucket A split satisfies **all 3 criteria** of the 3-Question Split Rule (`docs/catalog-ingestion-workflow.md` §5.4) plus real multi-SKU volume in Silver.

---

## 1. Executive Summary & Conservation Ledger

A programmatic scan of all **49** directories under `ingestion/quarantine/` (26 non-empty, 23 with `0` quarantined rows) reconciles **348 total quarantined rows** (`quarantine.jsonl` matches `summary.json` 1:1 across every batch):

| Disposition Bucket | Rows | Share | Action |
|---|---:|---:|---|
| **Bucket A — Promote to 6 New Conservative `referenceDesign`s** | **225** | **64.7%** | Register 6 CSI MasterFormat / IFC / openEPD-aligned `referenceDesign`s (`envelope.openings.glazed-door`, `envelope.openings.curtain-wall`, `envelope.roofing.coating`, `envelope.roofing.asphaltic-membrane`, `envelope.roofing.metal-panel`, `envelope.roofing.asphalt-shingle`) and promote Silver → Gold |
| **Bucket B — Re-map into Existing `referenceDesign`s (Zero Schema Bloat)** | **72** | **20.7%** | Re-map cleanly into existing `mep.hvac.furnace` (43), `mep.plumbing.water-heater` (23), and `mep.hvac.heat-pump` (6) with zero new `referenceDesign`s |
| **Bucket C — Keep Permanently Quarantined (Honest Governance Ledger)** | **51** | **14.7%** | Retain in Quarantine: upstream EPD defects/templates/unit-mismatches/stray singletons (23), non-CAS proprietary HPD substances (23), and low-volume legacy solar water heaters (5) |
| **Total Quarantined Rows (Conservation Check)** | **348** | **100.0%** | **297 SKUs (85.3%) unlocked for zero-rescrape Silver → Gold promotion; 51 rows (14.7%) retained honestly** |

### Global Breakdown by Canonical `reason_code`

| `reason_code` | Rows | Bucket A | Bucket B | Bucket C |
|---|---:|---:|---:|---:|
| `design-scope-mismatch` | 319 | 225 | 72 | 22 |
| `missing-required-identity-or-provenance` | 23 | 0 | 0 | 23 |
| `standard-or-scope-conflict` | 4 | 0 | 0 | 4 |
| `bounds-hard-violation` | 2 | 0 | 0 | 2 |
| **Total** | **348** | **225** | **72** | **51** |

---

## 2. Complete Batch-by-Batch Census (All 49 Directories)

### 2.1 Non-Empty Quarantine Batches (26 Batches, 348 Rows)

| Wave | Batch Directory | Brand / Scope | Rows | `reason_code` | Cluster / Trigger | Bucket | Target Design / Disposition |
|---|---|---|---:|---|---|---|---|
| W1 | `nfrc-alpen-pilot` | Alpen HPP (`ALP-M-28`) | 25 | `design-scope-mismatch` | `operator_type = 'DDSG'` (Sliding Glass Door) | **A** | `envelope.openings.glazed-door` |
| W1 | `nfrc-graham-gap-a-104` | Graham (`GAP-A-105`) | 14 | `design-scope-mismatch` | `operator_type = 'DDSG'` (Sliding Glass Door) | **A** | `envelope.openings.glazed-door` |
| W1 | `nfrc-oldcastle-via-k-90` | Oldcastle (`VIA-K-26`) | 25 | `design-scope-mismatch` | `operator_type = 'GWCW'` (Curtain Wall) | **A** | `envelope.openings.curtain-wall` |
| W2 | `epd-architectural-coatings-dulux` | Dulux | 2 | `design-scope-mismatch` | Thermoset powder coat ranges (`Duralloy`, `Fluoroset`) | **C** | Keep quarantined (industrial powder coat) |
| W2 | `epd-architectural-coatings-jotun` | Jotun | 3 | `standard-or-scope-conflict` (2), `design-scope-mismatch` (1) | Blank `en15804_scope`/GWP (1); `1 m²` vs `1 kg` unit mismatch (1); `Baltoflake Ecolife` marine coating (1) | **C** | Keep quarantined (defect / unit mismatch / marine) |
| W2 | `epd-cavity-insulation-isover` | Isover | 1 | `design-scope-mismatch` | `Isover CLIMCOVER CR Alu2` HVAC duct wrap | **C** | Keep quarantined (out-of-domain singleton) |
| W2 | `epd-concrete-cemex` | Cemex | 2 | `design-scope-mismatch` | Prestressed Concrete T-beams (`1.0 m`, 3-wire & 5-wire) | **C** | Keep quarantined (precast structural beams) |
| W2 | `epd-continuous-insulation-ursa` | URSA | 1 | `design-scope-mismatch` | `URSA PUREONE Pure Floc` loose-fill blowing wool (`1 m²`) | **C** | Keep quarantined (cross-system singleton in board batch) |
| W2 | `epd-flashing-pro-clima` | Pro Clima | 2 | `design-scope-mismatch` | `CONTEGA HF` joint adhesive cartridge & foil tube (`1 kg` vs `1 m²`) | **C** | Keep quarantined (adhesive sealant / unit mismatch) |
| W2 | `epd-gypsum-board-siniat` | Siniat | 2 | `standard-or-scope-conflict` | `sub_type = 'template dataset'` (`Plank`, `WAB`) | **C** | Keep quarantined (unpublished EPD template) |
| W2 | `epd-roofing-sika` | Sika | 2 | `design-scope-mismatch` | `Unterspannbahn` wet-room membrane w/ blank GWP (1); `SikaRapid-500 HX` concrete accelerator `1 kg` (1) | **C** | Keep quarantined (blank GWP / concrete admixture) |
| W2 | `epd-sheathing-swiss-krono` | Swiss Krono | 1 | `design-scope-mismatch` | Coated particleboard (`1 m²` vs `1 m³`, negative GWP `-14.4`) | **C** | Keep quarantined (unit mismatch / unsplit biogenic) |
| W2 | `epd-steel-framing-arcelormittal` | ArcelorMittal | 2 | `design-scope-mismatch` | `Wall & Facade profile` `0.9 m²` (1); XCarb mineral wool sandwich panel (1) | **C** | Keep quarantined (non-standard unit / sandwich panel) |
| W2 | `epd-wood-framing-stora-enso` | Stora Enso | 4 | `bounds-hard-violation` (2), `design-scope-mismatch` (2) | Glulam & ThermoWood negative total GWP `-806.6`/`-743.0` (2); Sylva CLT/LVL Rib `1 m²` w/ negative GWP (2) | **C** | Keep quarantined (unsplit biogenic GWP / unit mismatch) |
| W2 | `epd-wrb-walki` | Walki | 1 | `design-scope-mismatch` | `Walki Wall Tight FR Tape` seam tape singleton | **C** | Keep quarantined (tape singleton in WRB sheet batch) |
| W3 | `crrc-roofing-duro-last` | Duro-Last | 1 | `design-scope-mismatch` | `Coating` (1 Silicone) | **A** | `envelope.roofing.coating` |
| W3 | `crrc-roofing-elevate` | Elevate (Amrize) | 71 | `design-scope-mismatch` | `Coating` (32), `Asphaltic Membrane` (20), `Metal` (19) | **A** | `coating` (32), `asphaltic-membrane` (20), `metal-panel` (19) |
| W3 | `crrc-roofing-gaf` | GAF | 59 | `design-scope-mismatch` | `Coating` (28) + `Liquid-Applied Roof Covering` (1), `Asphalt Shingle` (16), `Asphaltic Membrane` (7), `Metal` (7) | **A** | `coating` (29), `asphalt-shingle` (16), `asphaltic-membrane` (7), `metal-panel` (7) |
| W3 | `crrc-roofing-ib-roof` | IB Roof Systems | 8 | `design-scope-mismatch` | `Coating` (8: 5 Acrylic, 2 Silicone, 1 Polyurethane) | **A** | `envelope.roofing.coating` |
| W3 | `crrc-roofing-mule-hide` | Mule-Hide | 19 | `design-scope-mismatch` | `Asphaltic Membrane` (11 Mod-Bit), `Coating` (8: 6 Acrylic, 2 Silicone) | **A** | `asphaltic-membrane` (11), `coating` (8) |
| W3 | `crrc-roofing-versico` | Versico | 3 | `design-scope-mismatch` | `Coating` (3: 2 Acrylic, 1 Silicone) | **A** | `envelope.roofing.coating` |
| W3 | `hpd-envelope-chemistry` | 7 HPD PDFs | 23 | `missing-required-identity-or-provenance` | 22 `Undisclosed` + 1 `Not Registered` non-CAS substances | **C** | Keep quarantined (proprietary / non-CAS HPD rows) |
| W4 | `energystar-furnace-york-2026-12-01` | Granby Furnaces (30) + Thermo Products (13) | 43 | `design-scope-mismatch` | `fuel_class = 'oil'` (100% of U.S./Canada ENERGY STAR oil furnaces, 87% AFUE) | **B** | `mep.hvac.furnace` (new actors: `actor.granby-furnaces`, `actor.thermo-products`) |
| W4 | `energystar-heat-pump-trane-2026-12-01` | Trane (`5WCZ5`, `5DCZ5`) | 6 | `design-scope-mismatch` | `configuration_class = 'single-package'` (R-454B packaged heat pumps) | **B** | `mep.hvac.heat-pump` (`equipmentConfiguration: ["Single Package"]`) |
| W4 | `energystar-water-heater-ao-smith` | A. O. Smith | 6 | `design-scope-mismatch` | `equipment_class = 'residential-duty-commercial'` (Gas storage w/ UEF) | **B** | `mep.plumbing.water-heater` |
| W4 | `energystar-water-heater-rheem` | Rheem | 22 | `design-scope-mismatch` | `residential-duty-commercial` gas storage w/ UEF (17); `solar` SOLPAK w/ blank UEF (5) | **B (17) / C (5)** | `mep.plumbing.water-heater` (17); keep 5 Solar quarantined |

### 2.2 Zero-Quarantine Batches (23 Batches, 0 Rows)

All 23 remaining batches have `quarantined_count: 0`:
- **Wave 1 NFRC (6):** `nfrc-jeld-wen-jel-a-977`, `nfrc-kolbe-kkm-n-5`, `nfrc-marvin-mar-n-375`, `nfrc-milgard-mil-a-319`, `nfrc-pella-pel-n-35`, `nfrc-ply-gem-pwg-m-4`.
- **Wave 2 openEPD (12):** `epd-cavity-insulation-knauf-insulation`, `epd-concrete-holcim`, `epd-continuous-insulation-paroc`, `epd-flashing-velux`, `epd-gypsum-board-certainteed`, `epd-masonry-veneer-brickworks`, `epd-masonry-veneer-marlon`, `epd-roofing-carlisle`, `epd-sheathing-moelven`, `epd-steel-framing-europrofil`, `epd-wood-framing-derome`, `epd-wrb-watermann`.
- **Wave 4 ENERGY STAR (5):** `energystar-furnace-carrier-2026-12-01`, `energystar-furnace-lennox-2026-12-01`, `energystar-heat-pump-daikin-2026-12-01`, `energystar-heat-pump-mitsubishi-electric-2026-12-01`, `energystar-water-heater-noritz`.

*(Note: `26 + 23 = 49` quarantine directories verified.)*

---

## 3. Bucket A — 6 Promoted Conservative `referenceDesign`s (225 Rows)

Every Bucket A promotion passes **all 3 conditions** of the 3-Question Split Rule (`docs/catalog-ingestion-workflow.md` §5.4) and carries multi-SKU Silver volume:

| # | New `referenceDesign` ID | Uniformat II / MasterFormat / IFC | openEPD Category | Silver Rows (OEMs) | Q1–Q3 Split Rationale |
|---|---|---|---|---:|---|
| 1 | `envelope.openings.glazed-door` | `B2030` / `08 32 13` / `IfcDoor` | `Openings >> Doors` | **39** (Alpen 25, Graham 14) | **Q1:** Exterior Doors (`B2030`, `IfcDoor`) vs Windows (`B2020`, `IfcWindow`). **Q2:** Floor-level structural `threshold-floor-bearing` sill track on subfloor/slab, heavy tandem rollers, egress latch, CPSC 16 CFR 1201 safety glazing. **Q3:** NAFS Sliding Door (`SD`) class & NFRC 100/200/400 standard door size (2000×2000 mm). |
| 2 | `envelope.openings.curtain-wall` | `B2020` / `08 44 13` / `IfcCurtainWall` | `Openings >> CurtainWalls` | **25** (Oldcastle 25) | **Q1:** Glazed Curtain Wall (`08 44 13`, `IfcCurtainWall`) vs punched `IfcWindow`. **Q2:** Multi-story mullion/transom grid hung outboard of floor slabs via `slab-edge-curtain-wall-anchor` clips & perimeter firestop safing (never mounted in a punched rough opening). **Q3:** ASTM E330/E331/E283, AAMA 501.1/501.4/501.6 dynamic water & seismic drift, NFRC 100 Site-Built Curtain Wall baseline. |
| 3 | `envelope.roofing.coating` | `B3010` / `07 56 00` / `IfcCovering` | `ThermalMoistureProtection >> FluidAppliedRoofing` | **81** (Elevate 32, GAF 29*, IB Roof 8, Mule-Hide 8, Versico 3, Duro-Last 1) | **Q1:** Fluid-Applied Roofing (`07 56 00`) vs Single-Ply Membrane (`07 54 00`). **Q2:** Roller/spray-applied liquid elastomer (acrylic, silicone, polyurethane, STPE) adhered monolithically to aged roof substrates (`roof-deck-substrate`) with zero factory sheet seams. **Q3:** ASTM D6083 (acrylic), D6694 (silicone), D7311 (urethane), EPA Method 24 VOC, ANSI/CRRC S100 / ASTM E1980 SRI. *Unifies 80 `Coating` + 1 `Liquid-Applied Roof Covering` (GAF HydroStop STP Roof Coating) to avoid fragmenting a 1-row CRRC alias.* |
| 4 | `envelope.roofing.asphaltic-membrane` | `B3010` / `07 52 00` / `IfcRoof` | `ThermalMoistureProtection >> BituminousRoofing` | **38** (Elevate 20, Mule-Hide 11, GAF 7) | **Q1:** Modified Bituminous (`07 52 00`) & Built-Up (`07 51 00`) Roofing vs Thermoplastic/Thermoset Single-Ply (`07 54 00`). **Q2:** Multi-ply polymer-modified bitumen base/cap sheets with polyester/glass mat & mineral granules, torch/hot-mop/cold-adhered, and **chemically incompatible with PVC single-ply (`material.pvc-roofing-membrane`)**. **Q3:** ASTM D6162/D6163/D6164 (SBS), D6222/D6223 (APP), D2178 (BUR), ANSI/CRRC S100 SRI. *Unifies 35 Mod-Bit + 3 BUR rows cleanly.* |
| 5 | `envelope.roofing.metal-panel` | `B3010` / `07 41 13` / `IfcRoof` | `ThermalMoistureProtection >> MetalRoofPanels` | **26** (Elevate 19, GAF 7) | **Q1:** Metal Roof Panels (`07 41 13`) vs Single-Ply (`07 54 00`) and Asphalt Shingles (`07 31 13`). **Q2:** Roll-formed PVDF/SMP-coated Galvalume steel or aluminum interlocking standing-seam / through-fastened panels with concealed thermal-expansion sliding clips — **25 of 26 Silver rows (96%) are rated `Both Low and Steep`** (hydrostatic down to 1/4:12), proving Metal cannot be lumped into a steep-slope-only shingle design. **Q3:** ASTM E1592 / UL 580 / UL 1897 uplift, ASTM A792 / AAMA 2605 coil coating, ANSI/CRRC S100 SRI. |
| 6 | `envelope.roofing.asphalt-shingle` | `B3010` / `07 31 13` / `IfcRoof` | `ThermalMoistureProtection >> SteepSlopeRoofing >> AsphaltShingles` | **16** (GAF 16) | **Q1:** Asphalt Shingles (`07 31 13`) vs Metal Panels (`07 41 13`) and Low-Slope Membranes (`07 54 00`). **Q2:** Hydro-kinetic overlapping fiberglass-mat oxidized-bitumen tabs surfaced with ceramic mineral granules, nailed over steep-slope underlayment (`>= 2:12` pitch; 100% of Silver rows are `Steep`). **Q3:** ASTM D3462 (fiberglass shingle), ASTM D3161/D7158 wind resistance, UL 2218 impact, ANSI/CRRC S100 SRI. |

### Minimal Controlled-Vocabulary & Shared Material Additions Supporting Bucket A & B
- **New `propertyGuide`s:** **0** (100% of performance metrics already exist in `data/guides/properties/`).
- **New `parameterGuide`s (1):** `roofSlopeClass` (`data/guides/parameters/envelope-interior.yaml` — `Low`, `Steep`, `Both Low and Steep` per ANSI/CRRC S100).
- **New `interfaceGuide`s (4):** `threshold-floor-bearing`, `slab-edge-curtain-wall-anchor`, `roof-deck-substrate` (`data/guides/interfaces/envelope.yaml`); `fuel-oil-piping` (`data/guides/interfaces/mep.yaml`).
- **New Shared Materials (7, all linked to existing CAS-backed `chem.*` + upstream fabrication processes):**
  - `material.acrylic-roof-coating`, `material.silicone-roof-coating`, `material.polyurethane-roof-coating` (STPE fluid-applied reuses existing `material.stpe-liquid-flashing`)
  - `material.sbs-modified-bitumen-membrane` (with `incompatibleWith: material.pvc-roofing-membrane`), `material.asphalt-bur-felt`, `material.fiberglass-asphalt-shingle`
  - `material.prepainted-metal-roof-sheet`

---

## 4. Bucket B — Zero-Bloat Re-Mapping into Existing `referenceDesign`s (72 Rows)

Applying the 3-Question Split Rule rigorously prevents minting redundant MEP `referenceDesign`s when existing Wave 4 designs already span the exact Uniformat/MasterFormat/IFC class and federal test standard:

1. **43 Oil-Fired Warm-Air Furnaces → `mep.hvac.furnace`** (`energystar-furnace-york-2026-12-01` Silver batch):
   - **Provenance:** 100% of oil furnaces in the federal ENERGY STAR Certified Furnaces directory (`i97v-e8au`): **30 SKUs** from `Granby Furnaces Inc.` (Airco 10, Olsen 10, CONFORTO 10) + **13 SKUs** from `Thermo Products, LLC` (Thermo Pride 9, Spirit 2, Airtemp 1, ECOPLUS 1), all rated at `87% AFUE`.
   - **Why Bucket B (not A):** `mep.hvac.furnace` (`D3020` / `23 54 16` / `IfcSpaceHeater`) ALREADY defines itself as *"Fuel-fired warm-air furnace (condensing & non-condensing)... burning natural gas, propane, or fuel oil... rated for AFUE per 10 CFR 430 Appendix N / ASHRAE 103"*, and `parameterGuides.fuelType` already lists `Oil`. Fails Q1 & Q3 of the split rule.
   - **Clean interface refinement:** Register `fuel-oil-piping` in `data/guides/interfaces/mep.yaml` and keep `mep.hvac.furnace.expectedProfile.interfaces` focused on the universal furnace interfaces (`ductwork-supply-return`, `flue-venting`, `electrical-branch-circuit`), while gas condensing models continue linking `fuel-gas-piping` + `condensate-drain` and oil models link `fuel-oil-piping`.

2. **23 Residential-Duty Commercial Gas Storage Water Heaters → `mep.plumbing.water-heater`** (`energystar-water-heater-rheem` 17 + `energystar-water-heater-ao-smith` 6):
   - **Provenance:** A. O. Smith (`GDHE`/`HDHE`/`GSP`, 6 SKUs, UEF `0.86–0.90`, 33–74 gal, 100k Btu/h) and Rheem (`ECE`/`XP`/`XG`/`PROP`, 17 SKUs, UEF `0.89`, 50 gal, 76k–100k Btu/h).
   - **Why Bucket B (not A):** `mep.plumbing.water-heater` (`D2020` / `22 34 00` / `IfcBoiler`) ALREADY defines itself as *"Residential and light-commercial domestic hot water generator... rated for UEF per 10 CFR 430 Appendix E"*. Every single row carries `uniform_energy_factor_uef`, `first_hour_rating_gallons`, `storage_volume_gallons`, `input_rate_for_gas_thousand_btu_per_hour`, `draw_pattern`, and `vent_type` (`Power Vent` / `Power Direct Vent`) — 100% schema parity with existing gas storage models. Fails Q1, Q2, and Q3 of the split rule.

3. **6 Trane Single-Package Air-Source Heat Pumps → `mep.hvac.heat-pump`** (`energystar-heat-pump-trane-2026-12-01`):
   - **Provenance:** Trane `5WCZ5` (3 SKUs) & `5DCZ5` (3 SKUs), R-454B, `HP - Single Package`, SEER2 `15.20`, EER2 `11.50`, HSPF2 `7.20–8.10`, COP@5°F `2.00`.
   - **Why Bucket B (not A):** `mep.hvac.heat-pump` (`D3030` / `23 81 26` / `IfcUnitaryEquipment`) ALREADY labels itself *"Air-source heat pump system (split, mini-split & packaged)"* and `parameterGuides.equipmentConfiguration` already lists `"Single Package"`. Identical AHRI 210/240 / 10 CFR 430 Appendix M1 metrics. Refine `mep.hvac.heat-pump.expectedProfile.interfaces` to universal interfaces (`ductwork-supply-return`, `electrical-branch-circuit`, `condensate-drain`) so factory-charged single-package units do not falsely require a field-brazed `refrigerant-line-set` link (split models keep linking `refrigerant-line-set`).

---

## 5. Bucket C — Permanently Quarantined Honest Governance Ledger (51 Rows)

These 51 rows **must remain quarantined** to protect data integrity, unit comparability, CAS chemical rigor, and conservative schema governance:

| Sub-Category | Rows | Exact Batches & Justification |
|---|---:|---|
| **HPD Non-CAS / Proprietary Substances** | **23** | `hpd-envelope-chemistry` (7 HPD PDFs: CertainTeed 7, Owens Corning 6, Soprema 5, Insuwrap 2, Carlisle 1, ROCKWOOL 1, Poly-America 1). 22 `Undisclosed` + 1 `Not Registered` (`FOIL FACER`). Cannot be minted as CAS-backed `chemicalEntity` nodes. |
| **Upstream EPD Defects & Templates** | **6** | `epd-wood-framing-stora-enso` (2 `bounds-hard-violation`: negative total GWP `-806.6` & `-743.0` from unsplit biogenic carbon); `epd-gypsum-board-siniat` (2 `template dataset` unpublished templates); `epd-architectural-coatings-jotun` (1 blank `en15804_scope`/GWP `Majestic Sense`); `epd-roofing-sika` (1 blank GWP `Unterspannbahn` wet-room membrane). |
| **EPD Unit-Mismatch Singletons** | **7** | `epd-architectural-coatings-jotun` (1 `LADY New Era m2` `1 m²` vs `1 kg`); `epd-flashing-pro-clima` (2 `CONTEGA HF` joint adhesive `1 kg` vs `1 m²`); `epd-sheathing-swiss-krono` (1 coated particleboard `1 m²` vs `1 m³`, `-14.4`); `epd-steel-framing-arcelormittal` (1 `Wall & Facade profile` `0.9 m²` non-standard unit); `epd-wood-framing-stora-enso` (2 Sylva CLT/LVL Rib `1 m²` vs `1 m³`, negative GWP). |
| **EPD Out-of-Domain Stray Singletons** | **10** | `epd-architectural-coatings-dulux` (2 factory-baked thermoset powder coats); `epd-architectural-coatings-jotun` (1 `Baltoflake Ecolife` marine/offshore coating); `epd-cavity-insulation-isover` (1 `CLIMCOVER CR Alu2` HVAC duct wrap); `epd-concrete-cemex` (2 prestressed concrete T-beams `1.0 m`); `epd-continuous-insulation-ursa` (1 loose-fill blowing wool floc in rigid board batch); `epd-roofing-sika` (1 `SikaRapid-500 HX` concrete accelerator admixture); `epd-steel-framing-arcelormittal` (1 insulated mineral-wool sandwich panel); `epd-wrb-walki` (1 `Walki Wall Tight FR Tape` seam tape singleton). |
| **Low-Volume Legacy Solar Water Heaters** | **5** | `energystar-water-heater-rheem` (5 Rheem `SOLPAK` 2011 legacy solar thermal water heaters). Blank DOE `UEF`; rated under distinct SRCC OG-300 `SUEF` with roof-mounted flat-plate solar collector loops; only 5 SKUs from 1 OEM — defer unless a multi-OEM solar thermal sweep is prioritized. |
| **Bucket C Total** | **51** | **14.7% of original 348 quarantined rows — 100% honest, auditable, zero fabricated values or singleton schema boxes.** |

---

## 6. Stage 2 Disjoint Promotion Worker Slices (Zero-Rescrape Silver → Gold)

Once Stage 1 (`docs/discovery/quarantine-triage.md` + 6 Bucket A `referenceDesign`s + guides/materials/processes) is verified by `@q-verifier`, **4 completely file- and directory-disjoint promotion workers** can run in parallel with zero lock or `processes.yaml` contention:

| Worker | Silver Batches Consumed | Disjoint Gold Ownership (`data/products/...`, `ingestion/mappings/...`) | Target `referenceDesign`s | SKUs Promoted |
|---|---|---|---|---:|
| **`q-openings`** | `nfrc-alpen-pilot`, `nfrc-graham-gap-a-104`, `nfrc-oldcastle-via-k-90` | `data/products/alpen/`, `data/products/graham/`, `data/products/oldcastle/` | `envelope.openings.glazed-door` (39), `envelope.openings.curtain-wall` (25) | **64** |
| **`q-roofing-gaf-mulehide`** | `crrc-roofing-gaf`, `crrc-roofing-mule-hide` | `data/products/gaf/`, `data/products/mule-hide/` | `envelope.roofing.coating` (37), `envelope.roofing.asphaltic-membrane` (18), `envelope.roofing.metal-panel` (7), `envelope.roofing.asphalt-shingle` (16) | **78** |
| **`q-roofing-elevate-others`** | `crrc-roofing-elevate`, `crrc-roofing-ib-roof`, `crrc-roofing-versico`, `crrc-roofing-duro-last` | `data/products/elevate/`, `data/products/ib-roof/`, `data/products/versico/`, `data/products/duro-last/` | `envelope.roofing.coating` (44), `envelope.roofing.asphaltic-membrane` (20), `envelope.roofing.metal-panel` (19) | **83** |
| **`q-mep`** | `energystar-furnace-york-2026-12-01`, `energystar-heat-pump-trane-2026-12-01`, `energystar-water-heater-ao-smith`, `energystar-water-heater-rheem` | `data/actors/manufacturers/{granby-furnaces,thermo-products}.yaml`, `data/products/{granby-furnaces,thermo-products,trane,ao-smith,rheem}/` | `mep.hvac.furnace` (43), `mep.plumbing.water-heater` (23), `mep.hvac.heat-pump` (6) | **72** |
| **Total Stage 2 Yield** | **13 Silver batches** | **100% disjoint vendor directories** | **6 Bucket A + 3 Bucket B designs** | **297** |

---

## 7. Verified Stage 2 Execution Ledger & Post-Promotion Corpus Summary

All **20** zero-rescrape promotion batches across the 4 disjoint workers were executed and independently verified by `@q-verifier` (`ingest-verify --spot-check 10`, `validate`, `build`, `audit`, `gaps`, `compare`, `unittest`, and 48/48 zero-regression check on all prior batches):

| Batch ID | Bucket | Target `referenceDesign` | Promoted `productModel` ID | Gold SKUs | Spot Checks | Verification |
|---|---|---|---|---:|---:|---|
| `promo-nfrc-alpen-alp-m-28-door` | A | `envelope.openings.glazed-door` | `product.alpen.zenith-narrowline-alp-m-28` | 25 | 10/10 | **PASS** |
| `promo-nfrc-graham-gap-a-105-door` | A | `envelope.openings.glazed-door` | `product.graham.gt0900-gap-a-105` | 14 | 10/10 | **PASS** |
| `promo-nfrc-oldcastle-via-k-26-cw` | A | `envelope.openings.curtain-wall` | `product.oldcastle.reliance-via-k-26` | 25 | 10/10 | **PASS** |
| `promo-crrc-gaf-coating` | A | `envelope.roofing.coating` | `product.gaf.roof-coatings` | 29 | 10/10 | **PASS** |
| `promo-crrc-gaf-asphaltic-membrane` | A | `envelope.roofing.asphaltic-membrane` | `product.gaf.asphaltic-membranes` | 7 | 7/7 | **PASS** |
| `promo-crrc-gaf-metal-panel` | A | `envelope.roofing.metal-panel` | `product.gaf.timbersteel-metal-panels` | 7 | 7/7 | **PASS** |
| `promo-crrc-gaf-asphalt-shingle` | A | `envelope.roofing.asphalt-shingle` | `product.gaf.asphalt-shingles` | 16 | 10/10 | **PASS** |
| `promo-crrc-mule-hide-coating` | A | `envelope.roofing.coating` | `product.mule-hide.roof-coatings` | 8 | 8/8 | **PASS** |
| `promo-crrc-mule-hide-asphaltic-membrane` | A | `envelope.roofing.asphaltic-membrane` | `product.mule-hide.asphaltic-membranes` | 11 | 10/10 | **PASS** |
| `promo-crrc-elevate-coating` | A | `envelope.roofing.coating` | `product.elevate.roof-coatings` | 32 | 10/10 | **PASS** |
| `promo-crrc-elevate-asphaltic-membrane` | A | `envelope.roofing.asphaltic-membrane` | `product.elevate.asphaltic-membranes` | 20 | 10/10 | **PASS** |
| `promo-crrc-elevate-metal-panel` | A | `envelope.roofing.metal-panel` | `product.elevate.una-clad-metal-panels` | 19 | 10/10 | **PASS** |
| `promo-crrc-ib-roof-coating` | A | `envelope.roofing.coating` | `product.ib-roof.roof-coatings` | 8 | 8/8 | **PASS** |
| `promo-crrc-versico-coating` | A | `envelope.roofing.coating` | `product.versico.x-tenda-coat-roof-coatings` | 3 | 3/3 | **PASS** |
| `promo-crrc-duro-last-coating` | A | `envelope.roofing.coating` | `product.duro-last.duro-shield-silicone-coating` | 1 | 1/1 | **PASS** |
| `promo-energystar-furnace-granby-oil` | B | `mep.hvac.furnace` | `product.granby-furnaces.oil-furnaces` | 30 | 10/10 | **PASS** |
| `promo-energystar-furnace-thermo-oil` | B | `mep.hvac.furnace` | `product.thermo-products.oil-furnaces` | 13 | 10/10 | **PASS** |
| `promo-energystar-water-heater-rheem-rdc` | B | `mep.plumbing.water-heater` | `product.rheem.rdc-gas-storage-water-heaters` | 17 | 10/10 | **PASS** |
| `promo-energystar-water-heater-ao-smith-rdc` | B | `mep.plumbing.water-heater` | `product.ao-smith.rdc-gas-storage-water-heaters` | 6 | 6/6 | **PASS** |
| `promo-energystar-heat-pump-trane-packaged` | B | `mep.hvac.heat-pump` | `product.trane.r454b-packaged-heat-pump` | 6 | 6/6 | **PASS** |
| **Total Promoted (20/20 PASS)** | **A+B** | **9 designs (6 new + 3 existing)** | **20 new `productModel`s (+2 OEM actors)** | **297** | **166/166** | **PASS** |

### Final Verified Corpus Snapshot (Fingerprint `ba572da222adf334ec36e3d959ac5f9286748cc35550722d3d8cd3a390fd4600`)
- **Graph totals:** `3,935` nodes (`2,998` `productVariant`, `97` `productModel`, `67` `referenceDesign` with **`23` realized**, `62` `material`, `59` `chemicalEntity`, `131` `process`, `81` `actor`, `436` `source`, `3` `requirement`, `1` `structureModel`), `36,654` statements, `36,676` citations, `331` guideNodes, `45` guideProperties.
- **Quality gates:** `validate` PASS, `build` PASS, `audit` `errors: 0`, `gaps --tier assembly` & `--tier atomic` `valueChain: 0` / `evidence: 0`, `compare` 7/7 PASS, `tests/test_e2e.py` `4/4` PASS, `48/48` prior non-promo reports zero-regression.
- **Honest quarantine retention:** All `51` Bucket C rows remain permanently quarantined (`23` non-CAS HPD rows, `23` EPD defects/templates/unit-mismatches/singletons, `5` legacy Rheem SOLPAK solar water heaters).
