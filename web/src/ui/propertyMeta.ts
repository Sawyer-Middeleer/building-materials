import type { PropertyBand, PropertyGuide, Statement } from "../api/client";

/**
 * Live runtime registry populated from `/api/guides/properties` (SQLite `property_guides`).
 * Eliminates hardcoded domain property names and band thresholds so any newly registered
 * building-science property visualizes automatically.
 */
let livePropertyGuides: Record<string, PropertyGuide> = {};

export function registerPropertyGuides(guides: Record<string, PropertyGuide>): void {
  livePropertyGuides = guides;
}

export function getPropertyGuide(propKey: string): PropertyGuide | undefined {
  return livePropertyGuides[propKey];
}

export function getAllPropertyGuides(): Record<string, PropertyGuide> {
  return livePropertyGuides;
}

export function getPropertyLabel(propKey: string): string {
  const title = livePropertyGuides[propKey]?.title;
  if (title) return title;
  // Clean human fallback from camelCase if guides haven't loaded yet
  return propKey
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/^./, (c) => c.toUpperCase());
}

/** Legacy proxy kept for compatibility with existing callers (SpecTable, CompareView). */
export const PROP_NAMES: Record<string, string> = new Proxy(
  {},
  {
    get(_target, prop) {
      if (typeof prop !== "string") return undefined;
      return getPropertyLabel(prop);
    },
  }
);

export const PROP_ORDER: string[] = [
  "uFactor",
  "solarHeatGainCoefficient",
  "visibleLightTransmittance",
  "structuralDesignPressure",
  "airInfiltration",
  "performanceClass",
  "seer2",
  "eer2",
  "hspf2",
  "cop",
  "afue",
  "uniformEnergyFactor",
  "coolingCapacity",
  "heatingCapacity",
  "firstHourRating",
  "storageVolume",
  "solarReflectanceIndex",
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

export interface SpecStamp {
  label: string;
  tone: "pass" | "fail" | "band";
}

export function formatNumber(val: number): string {
  if (!Number.isFinite(val)) return "—";
  const abs = Math.abs(val);
  if (abs === 0) return "0";
  if (abs >= 1000) return Math.round(val).toLocaleString();
  if (abs >= 100) return val.toFixed(1).replace(/\.0$/, "");
  if (abs >= 10) return val.toFixed(2).replace(/\.?0+$/, "");
  return val.toFixed(3).replace(/\.?0+$/, "");
}

export function formatFactValue(s: Statement | null): string {
  if (!s) return "—";
  if (s.state) return "Not published";
  if (s.value !== undefined) return String(s.value);
  if (s.quantity) {
    const q = s.quantity;
    const num =
      q.value !== undefined
        ? formatNumber(q.value)
        : q.min !== undefined && q.max !== undefined
          ? `${formatNumber(q.min)}–${formatNumber(q.max)}`
          : "—";
    return q.unit === "1" ? num : `${num} ${q.unit}`;
  }
  return "—";
}

export function formatBandLabel(raw: string): string {
  return raw
    .split(/[-_]+/)
    .filter(Boolean)
    .map((w) =>
      w.toLowerCase() === "voc" ||
      w.toLowerCase() === "sri" ||
      w.toLowerCase() === "hpwh" ||
      w.toLowerCase() === "uef" ||
      w.toLowerCase() === "afue"
        ? w.toUpperCase()
        : w.charAt(0).toUpperCase() + w.slice(1)
    )
    .join(" ");
}

function matchBand(bands: PropertyBand[] | undefined, siVal: number): PropertyBand | null {
  if (!bands || bands.length === 0) return null;
  for (const b of bands) {
    const minOk = b.min === undefined || siVal >= b.min;
    const maxOk = b.max === undefined || siVal <= b.max;
    if (minOk && maxOk) return b;
  }
  return null;
}

/**
 * Computes a qualitative band stamp directly from SQLite `property_guides.bands`
 * using the statement's canonical SI value. Works automatically for every registered property.
 */
export function inferSpecStamp(stmt: Statement): SpecStamp | null {
  const prop = stmt.property;
  if (!prop) return null;
  const siVal = stmt.siQuantity?.value ?? stmt.quantity?.value;
  if (siVal === undefined) return null;

  const guide = livePropertyGuides[prop];
  const matched = matchBand(guide?.bands, siVal);
  if (!matched) return null;

  const lbl = matched.label.toLowerCase();
  const isPositive =
    lbl.includes("high") ||
    lbl.includes("ultra") ||
    lbl.includes("zero") ||
    lbl.includes("class-a") ||
    lbl.includes("condensing") ||
    lbl.includes("cold-climate") ||
    lbl.includes("passive") ||
    lbl.includes("best") ||
    lbl.includes("cool");
  const isNegative = lbl.includes("poor") || lbl.includes("fail") || lbl.includes("very-high-gwp");

  return {
    label: formatBandLabel(matched.label),
    tone: isPositive ? "pass" : isNegative ? "fail" : "band",
  };
}
