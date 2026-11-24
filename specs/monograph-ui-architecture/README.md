# Monograph UI Architecture Spec (Data-Mirrored Explorer)

## Problem Statement

The current `web/src/App.tsx` (~1,000 lines) proves the **Architectural Plotter Monograph** visual language, but couples navigation and rendering to hardcoded trades (`Envelope`, `Window`, `Flashing`, `WINDOW_SLOTS`, `VERIFIED_PLATES`). As the graph scales from Ring 0/1 to 12+ building systems and thousands of SKUs, the UI must mirror the **domain-agnostic BFO/IOF graph schema** directly—with zero trade-specific conditionals in the shell.

---

## 1. Navigation Contract (Graph-Driven, Zero Hardcoded Trades)

### Top Folio Bar
- **Left:** Brand mark (`Anatomy of a Building`) → resets to `Systems` root (`building`).
- **Center (Kind Tabs — mirrors `nodes.kind`):**
  1. **Systems** (`referenceDesign` Uniformat tree, rooted at `building`)
  2. **Products** (`productModel` / `productVariant` catalog)
  3. **Materials** (`material` catalog + incompatibilities)
  4. **Chemistry** (`chemicalEntity` & `structureModel` index)
  5. **Compare** (any 2 nodes + any `requirement` profile)
- **Right:** `Search` (opens spine-edge `IndexDrawer`) + live `Gaps` badge (optional toggle).

### Dynamic Ancestry Breadcrumb (Computed From Graph, Never Hardcoded)
- Every node computes its live parent chain by walking incoming `hasPart` / `realizesDesign` / `isVariantOf` links (e.g., `Building › Envelope › Openings › Flashing › DuPont FlexWrap`).
- Every link on a page explicitly indicates **direction**:
  - **Contains / Composed Of (↓)** — `hasPart`, `madeOf`, `hasComposition`, `includesChemical`
  - **Used In / Realizes (↑)** — `used-by` (`isVariantOf`, `realizesDesign`, `madeOf`, `hasComposition`)
  - **Mates / Conflicts (↔)** — `compatibleWith` (by registered `interface`) and `incompatibleWith` (vermilion warning banner)

---

## 2. Directory & Component Architecture (`web/src/`)

```text
web/src/
├── api/
│   └── client.ts                 # Typed wrapper over /api/* + /assets/*
├── ui/                           # Shared Monograph Design System (domain-agnostic)
│   ├── tokens.css                # Paper (#F5F2EA), Ink (#181715), Vermilion (#C93D24), hairlines, type scale
│   ├── PaperGround.tsx           # @paper-design/shaders-react Flat cotton-paper + SVG tooth
│   ├── FolioBar.tsx              # Top running folio + Kind tabs + Search
│   ├── AncestryTrail.tsx         # Live graph-computed breadcrumb
│   ├── SpecTable.tsx             # Dotted-rule key/value facts + live /api/explain tooltips + PASS/FAIL stamps
│   ├── AtlasGrid.tsx             # Hairline-ruled card grid for Parts / Products / Materials / Used-In
│   ├── SourceLinks.tsx           # Direct clickable archived PDF page links (/assets/<sha256>.pdf#page=N)
│   ├── IncompatibilityBanner.tsx # Vermilion warning banner for incompatibleWith dispositions
│   ├── SkuRadarChart.tsx         # Normalized spider chart comparing sibling SKUs of any productModel
│   └── IndexDrawer.tsx           # Spine-edge vertical INDEX tab & full-text search drawer
├── plates/                       # Pluggable visual plate registry (optional per nodeId)
│   ├── registry.ts               # Maps nodeId -> optional 3D/SVG plate + verified PDF figure
│   ├── WindowPlotter3D.tsx       # Interactive extruded 3D window cutaway (0-100% explode, archetype palettes)
│   ├── SilicateNetwork3D.tsx     # Interactive 3D amorphous SiO4 tetrahedral network
│   └── LocatorSvg.tsx            # Minimalist architectural locator diagram
├── views/                        # One clean view component per graph `kind`
│   ├── SystemView.tsx            # referenceDesign: Sub-parts, Realized Products, Interfaces, expectedProfile
│   ├── ProductView.tsx           # productModel / productVariant: Manufacturer, SKU switcher, Radar, Specs, Materials
│   ├── MaterialView.tsx          # material: Incompatibilities, Composition & CAS, Used In, Fabrication
│   ├── ChemistryView.tsx         # chemicalEntity / structureModel: Formula/CAS, 3D plate (if any), Used In
│   ├── ProcessView.tsx           # process: Stage, Actor, Inputs (uses), Outputs (produces)
│   └── CompareView.tsx           # Side-by-side /api/compare + Requirement profile PASS/FAIL
└── App.tsx                       # Thin router (~100 lines): URL/state -> Kind View + IndexDrawer
```

---

## 3. Pluggable Plate Registry (`web/src/plates/registry.ts`)

Instead of `if (nodeId.startsWith("product.andersen."))` in `App.tsx`, flagship visual plates and verified PDF figures register declaratively:

```ts
export interface PlateRegistration {
  plateComponent?: ComponentType<PlateProps>;
  scaleLabel?: string;
  verifiedFigure?: { src: string; caption: string; sourceId: string; page: number };
  locatorMode?: "building" | "window";
}
```

- Nodes **with** a registered plate (e.g., `envelope.openings.window`, `material.soda-lime-glass`) render the interactive 3D plotter plate + top component selector + bottom additive deep-dive strip.
- Nodes **without** a custom plate automatically render the clean, hairline-ruled **Monograph Dossier** for their `kind` (`SystemView`, `ProductView`, `MaterialView`, `ChemistryView`, `ProcessView`)—scaling seamlessly to 10,000+ nodes.

---

## 4. Planned Refactor Slices (Execute After Discovery Approval)

1. **Slice 1 — Extract `web/src/ui/` tokens & primitives:** Move `SpecTable` (with `/api/explain` tooltips), `AtlasGrid`, `SourceLinks`, `IncompatibilityBanner`, `FolioBar`, and `AncestryTrail` out of `App.tsx` with zero visual regression.
2. **Slice 2 — Introduce Kind Views + `plates/registry.ts`:** Split `App.tsx` into `SystemView`, `ProductView`, `MaterialView`, `ChemistryView`, `ProcessView`, and `CompareView`; remove all hardcoded trade navigation (`SCALE_STOPS`, `isFlashingContext`).
3. **Slice 3 — Dynamic Ancestry & URL Hash Routing:** Sync selected `nodeId` and `view` to URL hash (`#/node/envelope.openings.flashing`, `#/compare?left=...&right=...`) so browser Back/Forward works naturally and every spread is linkable.
