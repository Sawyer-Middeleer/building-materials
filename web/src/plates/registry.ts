import type { GraphNode } from "../api/client";
import type { LocatorZone } from "../components/LocatorDiagram";
import type { MaterialArchetype, PlateMode } from "./plateTypes";

export interface PlateSlotDef {
  partId: string;
  label: string;
  nodeId: string;
  roleMatchers?: string[];
}

export interface VerifiedFigure {
  src: string;
  caption: string;
}

export interface PlateRegistration {
  mode: PlateMode;
  materialArchetype: MaterialArchetype;
  scaleLabel: string;
  scaleBarLabel: string;
  locatorZone: LocatorZone;
  locatorCaption: string;
  defaultSelectedPartId: string;
  slots: PlateSlotDef[];
}

const BUILDING_SLOTS: PlateSlotDef[] = [
  { partId: "window", label: "Window & Opening", nodeId: "envelope.openings.window" },
  { partId: "interior", label: "Interior Gypsum", nodeId: "interiors.walls.gypsum-board" },
  { partId: "roof", label: "Roof Membrane", nodeId: "envelope.roofing.membrane" },
  { partId: "foundation", label: "Foundation & Slab", nodeId: "substructure.foundations.concrete" },
  { partId: "wall", label: "Wall Envelope", nodeId: "envelope.walls" },
];

const WINDOW_SLOTS: PlateSlotDef[] = [
  {
    partId: "frame",
    label: "Frame",
    nodeId: "envelope.openings.window.frame",
    roleMatchers: ["frame", "cladding", "thermal break"],
  },
  {
    partId: "sash",
    label: "Sash",
    nodeId: "envelope.openings.window.sash",
    roleMatchers: ["sash", "frame"],
  },
  {
    partId: "outer-pane",
    label: "Outer Pane",
    nodeId: "envelope.openings.window.outer-pane",
    roleMatchers: ["glazing substrate", "coating", "substrate"],
  },
  {
    partId: "spacer",
    label: "IGU Spacer",
    nodeId: "envelope.openings.window.spacer",
    roleMatchers: ["spacer", "cavity gas", "primary seal", "secondary seal"],
  },
  {
    partId: "inner-pane",
    label: "Inner Pane",
    nodeId: "envelope.openings.window.inner-pane",
    roleMatchers: ["glazing substrate", "substrate"],
  },
  {
    partId: "weatherstripping",
    label: "Weatherstrip",
    nodeId: "envelope.openings.window.weatherstripping",
    roleMatchers: ["weatherstrip"],
  },
  {
    partId: "hardware",
    label: "Hardware",
    nodeId: "envelope.openings.window.hardware",
    roleMatchers: ["hardware", "lock", "hinge"],
  },
];

const FLASHING_SLOTS: PlateSlotDef[] = [
  { partId: "jamb-flashing", label: "Jamb Flashing", nodeId: "envelope.openings.flashing.jamb-flashing" },
  { partId: "head-flashing", label: "Head Drip & Flashing", nodeId: "envelope.openings.flashing.head-flashing" },
  { partId: "sill-pan", label: "Sill Pan Flashing", nodeId: "envelope.openings.flashing.sill-pan" },
];

function wallSlotsFor(isSteel: boolean, isCmu: boolean): PlateSlotDef[] {
  return [
    { partId: "masonry-veneer", label: isCmu ? "CMU Block" : "Masonry", nodeId: "envelope.walls.masonry-veneer" },
    { partId: "continuous-insulation", label: "Ext. Insul.", nodeId: "envelope.walls.continuous-insulation" },
    { partId: "wrb", label: "WRB", nodeId: "envelope.walls.wrb" },
    { partId: "sheathing", label: "Sheathing", nodeId: "envelope.walls.sheathing" },
    { partId: "cavity-insulation", label: "Cavity Batt", nodeId: "envelope.walls.cavity-insulation" },
    {
      partId: "framing",
      label: isSteel ? "Steel C-Studs" : "Wood Framing",
      nodeId: isSteel ? "envelope.walls.steel-framing" : "envelope.walls.wood-framing",
    },
    { partId: "gypsum", label: "Type X Gypsum", nodeId: "interiors.walls.gypsum-board" },
    { partId: "coatings", label: "Interior Paint", nodeId: "interiors.finishes.architectural-coatings" },
  ];
}

function roofSlotsFor(isEpdm: boolean): PlateSlotDef[] {
  return [
    { partId: "deck", label: "Structural Deck", nodeId: "envelope.walls.steel-framing" },
    { partId: "insulation", label: "Tapered Insulation", nodeId: "envelope.walls.continuous-insulation" },
    { partId: "membrane", label: isEpdm ? "60-Mil EPDM" : "60-Mil TPO", nodeId: "envelope.roofing.membrane" },
    { partId: "parapet-wrb", label: "Parapet & WRB", nodeId: "envelope.walls.wrb" },
  ];
}

function foundationSlotsFor(isScm: boolean): PlateSlotDef[] {
  return [
    { partId: "vapor-barrier", label: "15-Mil Vapor Barrier", nodeId: "product.stego.stego-wrap-15mil" },
    { partId: "granular-fill", label: "Granular Capillary Base", nodeId: "substructure.foundations.concrete" },
    {
      partId: "concrete-slab",
      label: isScm ? "50% SCM Concrete" : "4,000 psi Concrete",
      nodeId: "substructure.foundations.concrete",
    },
    { partId: "sill-framing", label: "Framing Bearing", nodeId: "envelope.walls.wood-framing" },
  ];
}

const ATOMIC_SLOTS: PlateSlotDef[] = [
  { partId: "chem.si", label: "Silicon (Si)", nodeId: "chem.si" },
  { partId: "chem.o", label: "Bridging Oxygen (O)", nodeId: "chem.o" },
  { partId: "chem.na-ion", label: "Alkali Modifier (Na+)", nodeId: "chem.na-ion" },
  { partId: "chem.ca-ion", label: "Stabilizer (Ca2+)", nodeId: "chem.ca-ion" },
];

const ATOMIC_PLATE_IDS = new Set([
  "material.soda-lime-glass",
  "structure.amorphous-silicate-network",
  "chem.si",
  "chem.o",
  "chem.na-ion",
  "chem.ca-ion",
  "chem.sio2",
]);

const BUILDING_HUB_IDS: Record<string, string> = {
  building: "window",
  envelope: "wall",
  "envelope.openings": "window",
  "envelope.roofing": "roof",
  interiors: "interior",
  "interiors.walls": "interior",
  "interiors.finishes": "interior",
  substructure: "foundation",
  "substructure.foundations": "foundation",
  superstructure: "wall",
};

const WALL_SYSTEM_TO_PART: Record<string, string> = {
  "envelope.walls": "masonry-veneer",
  "envelope.walls.masonry-veneer": "masonry-veneer",
  "envelope.walls.continuous-insulation": "continuous-insulation",
  "envelope.walls.wrb": "wrb",
  "envelope.walls.sheathing": "sheathing",
  "envelope.walls.cavity-insulation": "cavity-insulation",
  "envelope.walls.wood-framing": "framing",
  "envelope.walls.steel-framing": "framing",
  "interiors.walls.gypsum-board": "gypsum",
  "interiors.finishes.architectural-coatings": "coatings",
};

const VERIFIED_FIGURES: Record<string, VerifiedFigure> = {
  "product.andersen.100-series": {
    src: "/plates/andersen-fibrex.png",
    caption: "Fibrex extruded corner cutaway · Andersen 100 Series Guide, p. 6",
  },
  "material.fibrex-composite": {
    src: "/plates/andersen-fibrex.png",
    caption: "Fibrex composite profile · Andersen 100 Series Guide, p. 6",
  },
  "product.vitro.solarban-70": {
    src: "/plates/vitro-solarban70.png",
    caption: "Solarban 70 architectural glazing · Vitro Datasheet, p. 1",
  },
};

function inferWindowArchetype(nodeId: string, materialIds: string[] = []): MaterialArchetype {
  const joined = `${nodeId} ${materialIds.join(" ")}`.toLowerCase();
  if (joined.includes("fibrex")) return "fibrex";
  if (joined.includes("aluminum-6063") && !joined.includes("softwood")) return "aluminum";
  if (joined.includes("softwood") || joined.includes("wood-frame") || joined.includes("andersen.400")) return "clad-wood";
  if (nodeId.startsWith("product.winco.")) return "aluminum";
  return "generic";
}

function inferFlashingArchetype(nodeId: string, materialIds: string[] = []): MaterialArchetype {
  const joined = `${nodeId} ${materialIds.join(" ")}`.toLowerCase();
  if (joined.includes("stpe") || joined.includes("prosoco")) return "fluid-stpe";
  if (joined.includes("acrylic") || joined.includes("zip-flashing") || joined.includes("pro-clima")) return "acrylic-tape";
  if (joined.includes("butyl") || joined.includes("flexwrap")) return "butyl-creped";
  return "generic";
}

function inferWallArchetype(nodeId: string, designId?: string | null, materialIds: string[] = []): MaterialArchetype {
  const joined = `${nodeId} ${materialIds.join(" ")}`.toLowerCase();
  if (nodeId === "envelope.walls.steel-framing" || designId === "envelope.walls.steel-framing" || joined.includes("cfs") || joined.includes("steel-profile")) {
    return "steel-stud";
  }
  if (joined.includes("cmu")) return "cmu-block";
  if (joined.includes("brick")) return "clay-brick";
  if (joined.includes("zip-sheathing")) return "zip-sheathing";
  if (joined.includes("densglass") || joined.includes("glass-mat")) return "densglass";
  if (joined.includes("plywood")) return "plywood-sheathing";
  if (joined.includes("osb")) return "osb-sheathing";
  if (joined.includes("xps") || joined.includes("foamular")) return "xps-ci";
  if (joined.includes("polyiso")) return "polyiso-ci";
  if (joined.includes("stone-wool") || joined.includes("mineral-wool") || joined.includes("paroc")) {
    return designId === "envelope.walls.cavity-insulation" ? "stone-wool-batt" : "stone-wool-ci";
  }
  if (joined.includes("fiberglass") || joined.includes("glass-wool") || joined.includes("ecotouch")) return "fiberglass-batt";
  return "wood-stud";
}

export function resolveVerifiedFigure(nodeId: string | undefined): VerifiedFigure | undefined {
  if (!nodeId) return undefined;
  return VERIFIED_FIGURES[nodeId];
}

export function resolveLocatorZone(
  node: GraphNode | null,
  realizedDesignId?: string | null
): LocatorZone {
  if (!node) return "building";
  const id = node.id;
  const design = realizedDesignId ?? "";

  if (ATOMIC_PLATE_IDS.has(id)) return "window-glass";
  if (id === "building") return "building";

  if (id.startsWith("envelope.roofing") || design.startsWith("envelope.roofing") || id.includes("tpo") || id.includes("epdm")) {
    return "roof";
  }
  if (id.startsWith("substructure") || design.startsWith("substructure") || id.includes("concrete") || id.includes("stego") || id.includes("vapor-barrier")) {
    return "foundation";
  }
  if (id.startsWith("interiors") || design.startsWith("interiors") || id.includes("gypsum") || id.includes("paint") || id.includes("latex") || id.includes("ecospec") || id.includes("ultraspec")) {
    return "interior";
  }
  if (id.startsWith("envelope.openings") || design.startsWith("envelope.openings") || id.includes("andersen") || id.includes("winco") || id.includes("vitro") || id.includes("flexwrap") || id.includes("fastflash") || id.includes("flashing")) {
    return "opening";
  }
  if (id.startsWith("envelope.walls") || design.startsWith("envelope.walls")) {
    return "wall";
  }
  return "wall";
}

export function resolvePlate(
  node: GraphNode | null,
  realizedDesignId?: string | null,
  materialIds: string[] = []
): PlateRegistration | null {
  if (!node) return null;
  const id = node.id;

  // 1. Atomic Silicate Microstructure
  if (ATOMIC_PLATE_IDS.has(id)) {
    return {
      mode: "atomic",
      materialArchetype: "generic",
      scaleLabel: "Scale 1 nm",
      scaleBarLabel: "0 — 1.0 nm",
      locatorZone: "window-glass",
      locatorCaption: "Outer pane of window IGU",
      defaultSelectedPartId: node.kind === "chemicalEntity" ? id : "chem.na-ion",
      slots: ATOMIC_SLOTS,
    };
  }

  // 2. Whole Building & Top-Level Taxonomy Hubs
  if (id in BUILDING_HUB_IDS) {
    return {
      mode: "building",
      materialArchetype: "generic",
      scaleLabel: "Scale 1:50",
      scaleBarLabel: "1:50 · 0 — 2.0 m",
      locatorZone: resolveLocatorZone(node, realizedDesignId),
      locatorCaption: node.label,
      defaultSelectedPartId: BUILDING_HUB_IDS[id],
      slots: BUILDING_SLOTS,
    };
  }

  // 3. Window Assembly
  const isWindow =
    id === "envelope.openings.window" ||
    id.startsWith("envelope.openings.window.") ||
    realizedDesignId === "envelope.openings.window";
  if (isWindow) {
    const partSuffix = id.startsWith("envelope.openings.window.")
      ? id.slice("envelope.openings.window.".length)
      : "frame";
    const matchedSlot = WINDOW_SLOTS.find((s) => s.partId === partSuffix)?.partId ?? "frame";
    return {
      mode: "window",
      materialArchetype: inferWindowArchetype(id, materialIds),
      scaleLabel: "Scale 1:5",
      scaleBarLabel: "1:5 · 0 — 100 mm",
      locatorZone: "opening",
      locatorCaption: "Envelope window opening",
      defaultSelectedPartId: matchedSlot,
      slots: WINDOW_SLOTS,
    };
  }

  // 4. Rough-Opening Flashing
  const isFlashing =
    id === "envelope.openings.flashing" ||
    id.startsWith("envelope.openings.flashing.") ||
    realizedDesignId === "envelope.openings.flashing";
  if (isFlashing) {
    const suffix = id.startsWith("envelope.openings.flashing.")
      ? id.slice("envelope.openings.flashing.".length)
      : "sill-pan";
    const matched = FLASHING_SLOTS.find((s) => s.partId === suffix)?.partId ?? "sill-pan";
    return {
      mode: "flashing",
      materialArchetype: inferFlashingArchetype(id, materialIds),
      scaleLabel: "Scale 1:5",
      scaleBarLabel: "1:5 · 0 — 100 mm",
      locatorZone: "opening",
      locatorCaption: "Rough-opening sill & jamb flashing",
      defaultSelectedPartId: matched,
      slots: FLASHING_SLOTS,
    };
  }

  // 5. Unified 8-Layer Wall Section
  const wallSystemKey =
    id in WALL_SYSTEM_TO_PART
      ? id
      : realizedDesignId && realizedDesignId in WALL_SYSTEM_TO_PART
        ? realizedDesignId
        : null;
  if (wallSystemKey) {
    const arch = inferWallArchetype(id, realizedDesignId, materialIds);
    const isSteel = arch === "steel-stud";
    const isCmu = arch === "cmu-block";
    return {
      mode: "wall",
      materialArchetype: arch,
      scaleLabel: "Scale 1:10",
      scaleBarLabel: "1:10 · 0 — 200 mm",
      locatorZone: wallSystemKey.startsWith("interiors.") ? "interior" : "wall",
      locatorCaption: wallSystemKey.startsWith("interiors.")
        ? "Interior wallboard & finish plane"
        : "Exterior wall assembly section",
      defaultSelectedPartId: WALL_SYSTEM_TO_PART[wallSystemKey],
      slots: wallSlotsFor(isSteel, isCmu),
    };
  }

  // 6. Low-Slope Roofing Membrane & Parapet
  const isRoof =
    id === "envelope.roofing.membrane" || realizedDesignId === "envelope.roofing.membrane";
  if (isRoof) {
    const isEpdm = id.includes("epdm");
    return {
      mode: "roof",
      materialArchetype: isEpdm ? "epdm-black" : "tpo-white",
      scaleLabel: "Scale 1:10",
      scaleBarLabel: "1:10 · 0 — 250 mm",
      locatorZone: "roof",
      locatorCaption: "Low-slope roof membrane & parapet",
      defaultSelectedPartId: "membrane",
      slots: roofSlotsFor(isEpdm),
    };
  }

  // 7. Foundation Concrete & Under-Slab Vapor Barrier
  const isFoundation =
    id === "substructure.foundations.concrete" ||
    realizedDesignId === "substructure.foundations.concrete";
  if (isFoundation) {
    const isVapor = id.includes("stego");
    const isScm = id.includes("scm");
    return {
      mode: "foundation",
      materialArchetype: isVapor ? "vapor-barrier" : isScm ? "scm-concrete" : "opc-concrete",
      scaleLabel: "Scale 1:15",
      scaleBarLabel: "1:15 · 0 — 300 mm",
      locatorZone: "foundation",
      locatorCaption: "Foundation footing, slab & sub-slab barrier",
      defaultSelectedPartId: isVapor ? "vapor-barrier" : "concrete-slab",
      slots: foundationSlotsFor(isScm),
    };
  }

  return null;
}
