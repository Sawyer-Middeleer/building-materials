# Component & Primary-Source Discovery Registry (Pre-Ingestion)

> [!NOTE]
> This registry is a **preparation and vetting layer** (`docs/discovery/`). Nothing here is compiled into `.materials/materials.db` until a system's `expectedProfile` is approved, primary PDFs are archived via `import-source`, and data is authored under `data/`.

## Ontology & Vocabulary Provenance

Every category, declared unit, and core performance property in `data/guides/` and this registry is derived from a single citable upstream reference rather than invented ad hoc:

- **Primary Product & Performance Ontology — [openEPD (`cchangelabs/openepd`)](https://github.com/cchangelabs/openepd)** (pinned snapshot `eb7427c93376c4a5306a73818ba6105b842091ad`, 2026-11-24):
  - **Category tree, MasterFormat crosswalk & declared units:** `src/openepd/category/generated.py` (`CATEGORY_TREE`).
  - **Universal lifecycle fields:** `src/openepd/model/lcia.py` (`impacts.gwp`), `src/openepd/model/declaration.py` (`product_service_life_years`, `kg_per_declared_unit`, `declared_unit`).
  - **Category-specific performance specs:** `src/openepd/model/specs/singular/` (`openings.py`, `thermal_moisture_protection.py`, `sheathing.py`, `finishes.py`, `masonry.py`, `cmu.py`, `wood.py`, `steel.py`, `cladding.py`, `concrete.py`).
  - Every mapped property in `data/guides/properties/*.yaml` carries its exact `externalRefs.openepd` path (23 of 35 registered properties).
- **Spatial Assembly Hierarchy — Uniformat II + IFC 4.3 (`IfcElement`):** Governs `hasPart` physical decomposition (`building` → `envelope` → `openings` → `window`).
- **Building-Science Extensions (Outside EPD Scope):** Where openEPD does not model hygrothermal, optical, adhesion, or cost physics (`waterVaporPermeance`, `peelAdhesion`, `waterPenetrationResistance`, `uvExposureLimit`, `visibleLightTransmittance`, `correctedEmissivity`, `condensationResistanceFactor`, `soundTransmissionClass`, `flexuralStrength`, `waterAbsorption`, `installedCostPerArea`, `maintenanceLevel`), each property in `data/guides/properties/*.yaml` cites its governing primary test standard (`ASTM`, `NFRC`, `AAMA`, `ISO 15686`, `RSMeans`) in `externalRefs.standard` and its IFC 4.3 `Pset` where applicable.

## Primary Registry Channels (Authoritative Sources Only)

| Layer | Primary Registries & Standards Bodies | What They Provide |
|---|---|---|
| **Thermal / Fenestration** | NFRC Certified Products Directory (`search.nfrc.org`), AHRI Directory | Certified U-factor, SHGC, VLT, Air Leakage |
| **Code Evaluation & Flashing / WRB / Sheathing** | ICC-ES Evaluation Reports (`icc-es.org`), IAPMO UES, APA (`apawood.org`), Gypsum Association (`gypsum.org`) | IBC/IRC code recognition, AAMA 711, ASTM E119/E84/E2112/C1396 |
| **Embodied Carbon (EPD)** | Building Transparency EC3 / openEPD (`buildingtransparency.org`), SCS Global Services (`scsglobalservices.com`), UL SPOT (`spot.ul.com`), NSF International | Verified EN 15804 / ISO 21930 GWP (`A1-A3`), PCR, plant, declared unit, BOM |
| **Material Health & Chemistry (CAS)** | HPD Collaborative Public Repository (`hpdrepository.hpd-collaborative.org`), Declare (`declare.living-future.org`), Manufacturer SDS | 100–1,000 ppm ingredient disclosure with CAS Registry Numbers |
| **Raw Materials & Cost/Life Baselines** | USGS Mineral Commodity Summaries, NREL Life Cycle Inventory, RSMeans / DOE Building America | Extraction chemistry, reference service life, ballpark installed cost bands |

---

## Ring 1 — Window & Exterior Envelope Boundary (Immediate Priority)

### 1. Window & Rough-Opening Flashing (`envelope.openings.flashing`) — *In Progress*
- **openEPD Category:** `FlashingAndSheetMetal` (`ThermalMoistureProtection >> FlashingAndSheetMetal`) · Declared Unit: `1.0 m^2` · MasterFormat `07 60 00` (`07 65 00`)
- **Spatial Codes:** Uniformat `B2020` · IFC `IfcCovering`
- **Full `expectedProfile`:**
  - `properties`: `performanceClass`, `airInfiltration`, `waterVaporPermeance`, `gwp`, `installedCostPerArea`, `serviceLife`
  - `parameters`: `nominalWidth`, `thickness`
  - `interfaces`: `rough-opening`, `drainage-plane`
  - `materialRoles`: `flashing`
- **Archetypes to Complete:**
  1. Butyl elastomer on micro-creped HDPE — *DuPont FlexWrap* (archived; needs EPD)
  2. Acrylic PSA on polyolefin film — *Huber ZIP System Flashing Tape* (archived ESR-2227; needs TDS perm/air + EPD)
  3. Fluid-applied silyl-terminated polyether (STPE) — *Prosoco R-Guard FastFlash* (TDS + HPD + EPD)
  4. Rigid metal head drip cap / sill pan — *Painted Aluminum / Stainless Steel 304 Drip Flashing* (SMACNA / ASTM A240)
- **Key Incompatibilities to Verify:** Bitumen/asphalt ↔ uPVC vinyl flanges (verified); bare aluminum drip cap ↔ ACQ pressure-treated lumber or alkaline mortar (verify via ASTM / AWPA).

### 2. Weather-Resistive & Air Barriers (`envelope.walls.wrb`)
- **openEPD Category:** `WeatherBarriers` / `AirBarriers` (`ThermalMoistureProtection >> WeatherBarriers`) · Declared Unit: `1.0 m^2` · MasterFormat `07 25 00` / `07 27 00`
- **Spatial Codes:** Uniformat `B2010` · IFC `IfcCovering`
- **Proposed `expectedProfile`:**
  - `properties`: `waterVaporPermeance`, `airInfiltration`, `waterPenetrationResistance`, `uvExposureLimit`, `flameSpreadIndex`, `gwp`, `installedCostPerArea`, `serviceLife`
  - `parameters`: `nominalWidth`, `nominalLength`, `thickness`, `adhesiveChemistry`
  - `interfaces`: `drainage-plane`, `sheathing-seam`, `rough-opening`
  - `materialRoles`: `membrane`
- **Archetypes & Primary Sources:**
  1. Mechanically fastened spunbonded HDPE — *DuPont Tyvek HomeWrap / CommercialWrap* (ICC-ES ESR-2375, TDS, SCS EPD)
  2. Self-adhered vapor-permeable membrane — *Henry Blueskin VP100* or *3M Air & Vapor Barrier 3015VP* (ICC-ES ESR, TDS, HPD/EPD)
  3. Fluid-applied vapor-permeable STPE/acrylic — *Prosoco R-Guard Cat 5* or *StoGuard Gold Coat* (ICC-ES ESR, TDS, UL EPD, HPD)

### 3. Structural & Exterior Wall Sheathing (`envelope.walls.sheathing`)
- **openEPD Category:** `SheathingPanels` (`Wood >> SheathingPanels`, `1.0 m^3`) & `GypsumSheathingBoard` (`Sheathing >> GypsumSheathingBoard`, `1.0 m^2`) · MasterFormat `06 16 00` / `06 16 43`
- **Spatial Codes:** Uniformat `B2010` · IFC `IfcPlate`
- **Proposed `expectedProfile`:**
  - `properties`: `waterVaporPermeance`, `flameSpreadIndex`, `flexuralStrength`, `rValue`, `arealMass`, `gwp`, `gwpBiogenic`, `installedCostPerArea`, `serviceLife`
  - `parameters`: `thickness`, `nominalWidth`, `nominalLength`, `exposureRating`, `edgeProfile`
  - `interfaces`: `sheathing-seam`, `framing-bearing`, `drainage-plane`
  - `materialRoles`: `core`, `facing`
- **Archetypes & Primary Sources:**
  1. Oriented Strand Board (OSB) — *APA Industry-Wide North American OSB EPD* (AWC/CWC UL EPD + APA PS 2)
  2. Structural CDX Plywood — *APA Industry-Wide Softwood Plywood EPD* (AWC/CWC UL EPD + APA PS 1)
  3. Integrated WRB-faced OSB — *Huber ZIP System Wall Sheathing* (ICC-ES ESR-1474, TDS, EPD)
  4. Exterior Glass-Mat Gypsum Sheathing — *Georgia-Pacific DensGlass* (ASTM C1177, UL EPD, HPD)

### 4. Continuous Exterior Insulation (`envelope.walls.continuous-insulation`)
- **openEPD Category:** `BoardInsulation` (`ThermalMoistureProtection >> Insulation >> BoardInsulation`) · Declared Unit: `1.0 m^2` · MasterFormat `07 21 13` · Spec fields: `r_value`, `compressive_strength`, `material`, `thickness_per_declared_unit`
- **Spatial Codes:** Uniformat `B2010` · IFC `IfcCovering`
- **Proposed `expectedProfile`:**
  - `properties`: `rValue`, `thermalConductivity`, `waterVaporPermeance`, `compressiveStrength`, `waterAbsorption`, `flameSpreadIndex`, `smokeDevelopedIndex`, `gwp`, `installedCostPerArea`, `serviceLife`
  - `parameters`: `thickness`, `nominalRValue`, `facingType`, `edgeProfile`
  - `interfaces`: `thermal-envelope-continuity`, `cladding-attachment`, `drainage-plane`
  - `materialRoles`: `insulation`, `facing`
- **Archetypes & Primary Sources:**
  1. Rigid Mineral Wool (stone wool) — *ROCKWOOL Comfortboard 80 / Cavityrock* (TDS, UL EPD, HPD)
  2. Foil- or Glass-Mat-Faced Polyiso — *PIMA Industry-Wide Polyiso EPD* + *Johns Manville / Hunter Xci* (ASTM C1289, UL EPD, HPD)
  3. Extruded Polystyrene (XPS, low-GWP HFO blown) — *Owens Corning FOAMULAR NGX* (ASTM C578, UL EPD, HPD)
  4. Rigid Wood-Fiber Board — *TimberHP TimberBoard* or *STEICO* (TDS, EPD)
- **Key Incompatibilities to Verify:** Solvents / certain solvent-based adhesives dissolving XPS/EPS polystyrene; foam plastics requiring 15-min thermal barrier (IBC 2603.4).

### 5. Masonry Veneer, Mortar & Ties (`envelope.walls.masonry-veneer`)
- **openEPD Category:** `Brick` (`Masonry >> Brick`, `1.0 t`, `04 21 00`), `CMU` (`CMU`, `1.0 m^3`, `04 22 00`, `strength_28d`), `Mortar` (`Accessories >> Mortar`, `1.0 t`, `04 05 13`)
- **Spatial Codes:** Uniformat `B2010` · IFC `IfcWall`
- **Proposed `expectedProfile`:**
  - `properties`: `compressiveStrength`, `waterAbsorption`, `density`, `thermalConductivity`, `gwp`, `installedCostPerArea`, `serviceLife`
  - `parameters`: `nominalWidth`, `nominalHeight`, `thickness`, `finishColor`
  - `interfaces`: `cladding-attachment`, `drainage-plane`, `rough-opening`
  - `materialRoles`: `masonry-unit`, `mortar`, `anchor-tie`
- **Archetypes & Primary Sources:**
  1. Fired Clay Face Brick — *BIA Industry-Wide Clay Brick EPD* + ASTM C216 + *Glen-Gery / Belden* TDS
  2. Architectural CMU — *NCMA Industry-Wide Concrete Masonry EPD* + ASTM C90
  3. Type N / Type S Portland-Lime Mortar — *SPEC MIX* (already archived) + ASTM C270 + NRMCA/PCA EPD
  4. Stainless Steel 304 vs. Hot-Dip Galvanized Veneer Ties — *Hohmann & Barnard* TDS (ASTM A240 / A153)
- **Key Incompatibilities to Verify:** Alkaline Portland mortar ↔ bare aluminum (already verified via FHWA-HRT-04-150!); electro-galvanized ties in coastal zones.

---

## Ring 2 — Wall Structure, Cavity, Interior Finishes, Roof & Foundation

### 6. Wood Wall Framing (`envelope.walls.wood-framing`)
- **openEPD Category:** `WoodFraming` (`Wood >> DimensionLumber >> WoodFraming`) · Declared Unit: `1.0 m^3` · MasterFormat `06 11 00`
- **Spatial Codes:** Uniformat `B1010` / `B2010` · IFC `IfcMember`
- **Proposed `expectedProfile`:** `elasticModulus`, `compressiveStrength`, `density`, `thermalConductivity`, `gwp`, `gwpBiogenic`, `installedCostPerArea`, `serviceLife` | `nominalWidth`, `nominalLength`, `exposureRating` | `framing-bearing` | `stud`, `plate`
- **Archetypes & Primary Sources:** SPF No. 2 Dimensional Lumber (*AWC/CWC North American Softwood Lumber EPD*, NDS), LVL Engineered Headers (*Weyerhaeuser Microllam* UL EPD), ACQ/CA-C Pressure-Treated Sill Plates (AWPA U1).
- **Key Incompatibilities:** Copper-based preservatives (ACQ/CA-C) ↔ bare aluminum flashing & non-G185/stainless fasteners.

### 7. Cold-Formed Steel Framing (`envelope.walls.steel-framing`)
- **openEPD Category:** `ColdFormedFraming` (`Steel >> ColdFormedSteel >> ColdFormedFraming`) · Declared Unit: `1.0 t` · MasterFormat `05 40 00` · Spec fields: `yield_tensile_str`, `modulus_of_elasticity`, `thermal_expansion`, `thermal_conductivity`
- **Spatial Codes:** Uniformat `B1010` / `C1010` · IFC `IfcMember`
- **Proposed `expectedProfile`:** `elasticModulus`, `tensileStrength`, `thermalConductivity`, `recycledContent`, `gwp`, `installedCostPerArea`, `serviceLife` | `thickness`, `nominalWidth`, `nominalLength` | `framing-bearing`, `cladding-attachment` | `stud`
- **Archetypes & Primary Sources:** SFIA Industry-Wide Cold-Formed Steel Studs EPD (UL EPD), ClarkDietrich Technical Submittals (ASTM C955 / C645).

### 8. Framing Cavity Insulation (`envelope.walls.cavity-insulation`)
- **openEPD Category:** `BlanketInsulation` (`ThermalMoistureProtection >> Insulation >> BlanketInsulation`, `1.0 m^2`, `07 21 16`) & `FoamedInPlace` (`07 21 19`) · Spec fields: `r_value`, `material`, `thickness_per_declared_unit`
- **Spatial Codes:** Uniformat `B2010` · IFC `IfcCovering`
- **Proposed `expectedProfile`:** `rValue`, `thermalConductivity`, `waterVaporPermeance`, `soundTransmissionClass`, `noiseReductionCoefficient`, `flameSpreadIndex`, `smokeDevelopedIndex`, `recycledContent`, `gwp`, `installedCostPerArea`, `serviceLife` | `thickness`, `nominalRValue`, `facingType` | `vapor-control-layer`, `thermal-envelope-continuity` | `insulation`
- **Archetypes & Primary Sources:** Unfaced Fiberglass Batts (*Owens Corning EcoTouch* UL EPD + HPD), Mineral Wool Batts (*ROCKWOOL Comfortbatt* UL EPD + HPD), Dense-Pack Cellulose (*CIMA Industry EPD* + HPD), HFO Closed-Cell Spray Polyurethane Foam (*SPFA Industry EPD* + HPD).

### 9. Interior Gypsum Wallboard (`interiors.walls.gypsum-board`)
- **openEPD Category:** `Gypsum` (`Finishes >> Gypsum`) · Declared Unit: `1000.0 sqft` · MasterFormat `09 29 00` · Spec fields: `fire_rating`, `thickness`, `facing`, `r_factor`, `flame_spread_astm_e84`, `smoke_production_astm_e84`, `mold_resistant`
- **Spatial Codes:** Uniformat `C1010` · IFC `IfcCovering`
- **Proposed `expectedProfile`:** `fireResistanceRating`, `flameSpreadIndex`, `smokeDevelopedIndex`, `soundTransmissionClass`, `flexuralStrength`, `waterVaporPermeance`, `arealMass`, `gwp`, `installedCostPerArea`, `serviceLife` | `thickness`, `nominalWidth`, `nominalLength`, `fireRatingClass`, `edgeProfile`, `exposureRating` | `interior-finish-return`, `vapor-control-layer` | `core`, `facing`
- **Archetypes & Primary Sources:** 1/2" Regular, 5/8" Type X Firecode, and Mold-Tough Gypsum Board (*USG Sheetrock* UL EPDs + HPDs, *National Gypsum Gold Bond* UL EPDs, Gypsum Association GA-216 / ASTM C1396).

### 10. Architectural Coatings & Paints (`interiors.finishes.architectural-coatings`)
- **openEPD Category:** `PaintingAndCoating` (`Finishes >> PaintingAndCoating`) · MasterFormat `09 90 00` (`09 91 00`) · Sub-specs: `PaintByArea`, `PaintByVolume`, `PaintByMass`
- **Spatial Codes:** Uniformat `C3010` · IFC `IfcCovering`
- **Proposed `expectedProfile`:** `waterVaporPermeance`, `flameSpreadIndex`, `vocContent`, `gwp`, `installedCostPerArea`, `serviceLife` | `finishColor`, `exposureRating` | `interior-finish-return`, `vapor-control-layer` | `binder`, `pigment`
- **Archetypes & Primary Sources:** Zero-VOC Interior Acrylic Latex (*Benjamin Moore Eco Spec* / *Sherwin-Williams ProMar 200 Zero VOC* UL EPD + HPD), Breathable Mineral Silicate Coating (*KEIM* EPD + HPD).

### 11. Roofing Membranes & Cladding (`envelope.roofing.membrane`)
- **openEPD Category:** `MembraneRoofing` (`ThermalMoistureProtection >> MembraneRoofing >> SinglePlyTPO` / `SinglePlyEPDM`) · Declared Unit: `1.0 m^2` · MasterFormat `07 50 00` (`07 54 00`) · Spec fields: `thickness`, `sri`, `reinforcement`, `total_recycled_content`
- **Spatial Codes:** Uniformat `B3010` · IFC `IfcRoof`
- **Proposed `expectedProfile`:** `tensileStrength`, `waterVaporPermeance`, `flameSpreadIndex`, `solarReflectanceIndex`, `recycledContent`, `arealMass`, `gwp`, `installedCostPerArea`, `serviceLife` | `thickness`, `finishColor`, `exposureRating` | `drainage-plane`, `thermal-envelope-continuity` | `membrane`
- **Archetypes & Primary Sources:** 60-mil TPO Single-Ply (*Carlisle Sure-Weld* UL EPD + HPD), 60-mil EPDM Single-Ply (*Carlisle Sure-Seal* EPDM Roofing Association EPD), Standing-Seam Galvalume Steel (*MCA Industry EPD*).

### 12. Foundation Concrete & Dampproofing (`substructure.foundations.concrete`)
- **openEPD Category:** `ReadyMix` (`Concrete >> ReadyMix`, `1.0 m^3`, `03 30 00`, `strength_28d`) & `DampproofingAndWaterproofing` (`ThermalMoistureProtection >> DampproofingAndWaterproofing`, `1.0 m^2`, `07 10 00`)
- **Spatial Codes:** Uniformat `A1010` · IFC `IfcFooting`
- **Proposed `expectedProfile`:** `compressiveStrength`, `density`, `waterVaporPermeance`, `gwp`, `installedCostPerArea`, `serviceLife` | `exposureRating` | `framing-bearing`, `drainage-plane` | `binder`, `aggregate`, `reinforcement`
- **Archetypes & Primary Sources:** NRMCA Regional Benchmark Ready-Mix Concrete EPDs (3,000–5,000 psi, OPC vs. Type IL / Slag / Fly Ash SCMs), Stego Wrap 15-mil Under-Slab Vapor Barrier (ASTM E1745 Class A, TDS, HPD).
