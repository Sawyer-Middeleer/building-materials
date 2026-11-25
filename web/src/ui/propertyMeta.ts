import type { Statement } from "../api/client";

export const PROP_ORDER = [
  "uFactor",
  "solarHeatGainCoefficient",
  "visibleLightTransmittance",
  "structuralDesignPressure",
  "airInfiltration",
  "performanceClass",
  "rValue",
  "thermalConductivity",
  "waterVaporPermeance",
  "waterPenetrationResistance",
  "peelAdhesion",
  "uvExposureLimit",
  "compressiveStrength",
  "tensileStrength",
  "flexuralStrength",
  "flameSpreadIndex",
  "smokeDevelopedIndex",
  "fireResistanceRating",
  "vocContent",
  "density",
  "arealMass",
  "gwp",
  "gwpBiogenic",
  "recycledContent",
  "serviceLife",
  "installedCostPerArea",
];

export const PROP_NAMES: Record<string, string> = {
  uFactor: "U-Factor",
  solarHeatGainCoefficient: "SHGC",
  visibleLightTransmittance: "Visible Light",
  structuralDesignPressure: "Design Pressure",
  airInfiltration: "Air Infiltration",
  performanceClass: "Performance Class",
  waterVaporPermeance: "Vapor Permeance",
  waterPenetrationResistance: "Water Penetration",
  peelAdhesion: "Peel Adhesion",
  uvExposureLimit: "UV Exposure Limit",
  waterAbsorption: "Water Absorption",
  rValue: "R-Value",
  gwp: "Embodied Carbon",
  gwpBiogenic: "Biogenic Carbon",
  recycledContent: "Recycled Content",
  vocContent: "VOC Content",
  installedCostPerArea: "Installed Cost",
  serviceLife: "Service Life",
  maintenanceLevel: "Maintenance",
  correctedEmissivity: "Emissivity",
  solarReflectanceIndex: "SRI",
  thermalConductivity: "Thermal Cond.",
  density: "Density",
  arealMass: "Areal Mass",
  fireResistanceRating: "Fire Rating",
  flameSpreadIndex: "Flame Spread",
  smokeDevelopedIndex: "Smoke Developed",
  soundTransmissionClass: "STC",
  noiseReductionCoefficient: "NRC",
  compressiveStrength: "Compressive Str.",
  flexuralStrength: "Flexural Str.",
  tensileStrength: "Tensile Str.",
  elasticModulus: "Elastic Modulus",
  thermalExpansionCoefficient: "Thermal Exp.",
  condensationResistanceFactor: "CRF",
};

export interface SpecStamp {
  label: string;
  tone: "pass" | "fail" | "band";
}

export function formatFactValue(s: Statement | null): string {
  if (!s) return "—";
  if (s.state) return "Not published";
  if (s.value !== undefined) return String(s.value);
  if (s.quantity) {
    const q = s.quantity;
    const num = q.value !== undefined ? String(q.value) : `${q.min}–${q.max}`;
    return q.unit === "1" ? num : `${num} ${q.unit}`;
  }
  return "—";
}

export function formatBandLabel(raw: string): string {
  const MAP: Record<string, string> = {
    "vapor-impermeable": "Class I Vapor Barrier",
    "semi-impermeable": "Class II Retarder",
    "semi-permeable": "Semi-Permeable",
    "vapor-open": "Vapor-Open",
    "class-a": "Class A",
    "class-b": "Class B",
    "class-c": "Class C",
    "zero-voc": "Zero-VOC",
    "low-voc": "Low-VOC",
    standard: "Standard VOC",
    high: "High Recycled",
    moderate: "Moderate Recycled",
    low: "Low Recycled",
  };
  return MAP[raw] ?? raw;
}

/**
 * Computes a concise qualitative band or code stamp from a statement's canonical SI value.
 * Thresholds mirror `data/guides/properties/*.yaml` exactly.
 */
export function inferSpecStamp(stmt: Statement): SpecStamp | null {
  const prop = stmt.property;
  const val = stmt.quantity?.value;
  const siVal = stmt.siQuantity?.value;
  if (!prop || (val === undefined && siVal === undefined)) return null;

  if (prop === "uFactor" && val !== undefined) {
    return val <= 0.25
      ? { label: "CZ5 Pass", tone: "pass" }
      : { label: "CZ5 Fail", tone: "fail" };
  }
  if (prop === "flameSpreadIndex" && val !== undefined) {
    if (val <= 25) return { label: "Class A", tone: "pass" };
    if (val <= 75) return { label: "Class B", tone: "band" };
    if (val <= 200) return { label: "Class C", tone: "band" };
  }
  if (prop === "vocContent" && val !== undefined) {
    if (val <= 5) return { label: "Zero-VOC", tone: "pass" };
    if (val <= 50) return { label: "Low-VOC", tone: "band" };
  }
  if (prop === "waterVaporPermeance") {
    const ng = siVal ?? (stmt.quantity?.unit === "perm" && val !== undefined ? val * 57.2135 : val);
    if (ng === undefined) return null;
    if (ng <= 5.73) return { label: "Vapor-Impermeable", tone: "band" };
    if (ng <= 57.22) return { label: "Semi-Impermeable", tone: "band" };
    if (ng <= 572.14) return { label: "Semi-Permeable", tone: "band" };
    return { label: "Vapor-Open", tone: "band" };
  }
  if (prop === "recycledContent") {
    const frac = siVal ?? (stmt.quantity?.unit === "%" && val !== undefined ? val * 0.01 : val);
    if (frac === undefined) return null;
    if (frac >= 0.6) return { label: "High Recycled", tone: "pass" };
    if (frac >= 0.25) return { label: "Moderate Recycled", tone: "band" };
  }
  return null;
}
