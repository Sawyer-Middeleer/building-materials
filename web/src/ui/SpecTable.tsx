import { useState } from "react";
import { api, type PropertyGuide, type Statement } from "../api/client";

const PROP_ORDER = [
  "uFactor",
  "solarHeatGainCoefficient",
  "visibleLightTransmittance",
  "structuralDesignPressure",
  "airInfiltration",
  "performanceClass",
  "waterVaporPermeance",
  "rValue",
  "gwp",
  "gwpBiogenic",
  "recycledContent",
  "serviceLife",
  "installedCostPerArea",
];

const PROP_NAMES: Record<string, string> = {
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

export function formatFactValue(s: Statement): string {
  if (s.state) return "Not published";
  if (s.value !== undefined) return String(s.value);
  if (s.quantity) {
    const q = s.quantity;
    const num = q.value !== undefined ? String(q.value) : `${q.min}–${q.max}`;
    return q.unit === "1" ? num : `${num} ${q.unit}`;
  }
  return "—";
}

interface SpecTableProps {
  facts: Statement[];
  chemistry?: Record<string, string | number>;
  maxRows?: number;
}

export function SpecTable({ facts, chemistry, maxRows = 7 }: SpecTableProps) {
  const [propGuides, setPropGuides] = useState<Record<string, PropertyGuide>>({});
  const [hoveredProp, setHoveredProp] = useState<string | null>(null);

  const byProp = new Map<string, Statement>();
  for (const f of facts) {
    if (f.property && !byProp.has(f.property)) byProp.set(f.property, f);
  }
  const ordered: Statement[] = [];
  for (const k of PROP_ORDER) {
    const hit = byProp.get(k);
    if (hit) {
      ordered.push(hit);
      byProp.delete(k);
    }
  }
  for (const rest of byProp.values()) ordered.push(rest);
  const displayFacts = ordered.slice(0, maxRows);

  const ensurePropGuide = (propKey: string) => {
    if (!propKey || propGuides[propKey]) return;
    api
      .explain(propKey)
      .then((res) => {
        if (res.guide) {
          setPropGuides((prev) => ({ ...prev, [propKey]: res.guide }));
        }
      })
      .catch(() => {});
  };

  return (
    <table className="spec-table">
      <tbody>
        {displayFacts.map((f) => {
          const uPass =
            f.property === "uFactor" &&
            f.quantity?.value !== undefined &&
            f.quantity.value <= 0.25;
          const uFail =
            f.property === "uFactor" &&
            f.quantity?.value !== undefined &&
            f.quantity.value > 0.25;
          const propKey = f.property ?? "";
          const guide = propGuides[propKey];
          return (
            <tr key={f.id}>
              <th>
                <span
                  className="prop-tip-wrap"
                  tabIndex={0}
                  onMouseEnter={() => {
                    setHoveredProp(propKey);
                    ensurePropGuide(propKey);
                  }}
                  onMouseLeave={() => setHoveredProp(null)}
                  onFocus={() => {
                    setHoveredProp(propKey);
                    ensurePropGuide(propKey);
                  }}
                  onBlur={() => setHoveredProp(null)}
                >
                  {PROP_NAMES[propKey] ?? propKey}
                  {hoveredProp === propKey && guide && (
                    <span className="prop-tip-card" role="tooltip">
                      <div className="prop-tip-title">
                        {guide.title ?? PROP_NAMES[propKey] ?? propKey}
                      </div>
                      <p className="prop-tip-body">{guide.summary}</p>
                      {guide.betterDirection && (
                        <p className="prop-tip-dir">{guide.betterDirection}</p>
                      )}
                    </span>
                  )}
                </span>
              </th>
              <td className={f.state ? "spec-unknown" : undefined}>
                {formatFactValue(f)}
                {uPass && <span className="stamp stamp-pass">CZ5 Pass</span>}
                {uFail && <span className="stamp stamp-fail">CZ5 Fail</span>}
              </td>
            </tr>
          );
        })}
        {chemistry &&
          Object.entries(chemistry).map(([k, v]) => (
            <tr key={k}>
              <th>{k}</th>
              <td>{String(v)}</td>
            </tr>
          ))}
      </tbody>
    </table>
  );
}
