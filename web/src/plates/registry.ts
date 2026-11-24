import type { GraphNode } from "../api/client";
import type { MaterialArchetype, PlateMode } from "../components/PlotterPlate3D";

export interface WindowSlotDef {
  partId: string;
  label: string;
  partNodeId: string;
  roleMatchers: string[];
}

export interface AtomicSlotDef {
  partId: string;
  label: string;
  nodeId: string;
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
  locatorMode: "building" | "window";
  locatorCaption: string;
  defaultSelectedPartId: string;
  windowSlots?: WindowSlotDef[];
  atomicSlots?: AtomicSlotDef[];
}

const WINDOW_SLOTS: WindowSlotDef[] = [
  {
    partId: "frame",
    label: "Frame",
    partNodeId: "envelope.openings.window.frame",
    roleMatchers: ["frame", "cladding", "thermal break"],
  },
  {
    partId: "sash",
    label: "Sash",
    partNodeId: "envelope.openings.window.sash",
    roleMatchers: ["sash", "frame"],
  },
  {
    partId: "outer-pane",
    label: "Outer Pane",
    partNodeId: "envelope.openings.window.outer-pane",
    roleMatchers: ["glazing substrate", "coating", "substrate"],
  },
  {
    partId: "spacer",
    label: "IGU Spacer",
    partNodeId: "envelope.openings.window.spacer",
    roleMatchers: ["spacer", "cavity gas", "primary seal", "secondary seal"],
  },
  {
    partId: "inner-pane",
    label: "Inner Pane",
    partNodeId: "envelope.openings.window.inner-pane",
    roleMatchers: ["glazing substrate", "substrate"],
  },
  {
    partId: "weatherstripping",
    label: "Weatherstrip",
    partNodeId: "envelope.openings.window.weatherstripping",
    roleMatchers: ["weatherstrip"],
  },
  {
    partId: "hardware",
    label: "Hardware",
    partNodeId: "envelope.openings.window.hardware",
    roleMatchers: ["hardware", "lock", "hinge"],
  },
];

const ATOMIC_SLOTS: AtomicSlotDef[] = [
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

function inferMaterialArchetype(nodeId: string): MaterialArchetype {
  if (nodeId.startsWith("product.andersen.100")) return "fibrex";
  if (nodeId.startsWith("product.andersen.400")) return "clad-wood";
  if (nodeId.startsWith("product.winco.")) return "aluminum";
  return "generic";
}

export function resolveVerifiedFigure(nodeId: string | undefined): VerifiedFigure | undefined {
  if (!nodeId) return undefined;
  return VERIFIED_FIGURES[nodeId];
}

export function resolvePlate(
  node: GraphNode | null,
  realizedDesignId?: string | null
): PlateRegistration | null {
  if (!node) return null;

  if (ATOMIC_PLATE_IDS.has(node.id)) {
    return {
      mode: "atomic",
      materialArchetype: "generic",
      scaleLabel: "Scale 1 nm",
      scaleBarLabel: "0 — 1.0 nm",
      locatorMode: "window",
      locatorCaption: "Outer pane of window IGU",
      defaultSelectedPartId: node.kind === "chemicalEntity" ? node.id : "chem.na-ion",
      atomicSlots: ATOMIC_SLOTS,
    };
  }

  const isWindowAssembly =
    node.id === "envelope.openings.window" ||
    node.id.startsWith("envelope.openings.window.") ||
    realizedDesignId === "envelope.openings.window";

  if (isWindowAssembly) {
    return {
      mode: "window",
      materialArchetype: inferMaterialArchetype(node.id),
      scaleLabel: "Scale 1:5",
      scaleBarLabel: "1:5 · 0 — 100 mm",
      locatorMode: "building",
      locatorCaption: "Envelope window opening",
      defaultSelectedPartId: "frame",
      windowSlots: WINDOW_SLOTS,
    };
  }

  return null;
}
