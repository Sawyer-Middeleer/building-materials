import { useState } from "react";
import { api, type PropertyGuide, type Statement } from "../api/client";
import { formatFactValue, getPropertyGuide, inferSpecStamp, PROP_NAMES, PROP_ORDER } from "./propertyMeta";

export { formatFactValue };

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
          const propKey = f.property ?? "";
          const guide = getPropertyGuide(propKey) ?? propGuides[propKey];
          const stamp = inferSpecStamp(f);
          const basis = f.quantity?.basis;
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
                <div>
                  {formatFactValue(f)}
                  {stamp && (
                    <span
                      className={`stamp ${
                        stamp.tone === "pass"
                          ? "stamp-pass"
                          : stamp.tone === "fail"
                            ? "stamp-fail"
                            : "stamp-band"
                      }`}
                    >
                      {stamp.label}
                    </span>
                  )}
                </div>
                {basis && <div className="spec-basis-sub">per {basis}</div>}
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
