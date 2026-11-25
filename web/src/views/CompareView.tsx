import { useEffect, useMemo, useState } from "react";
import { api, type CompareResponse, type GraphNode, type Statement } from "../api/client";
import { formatBandLabel, formatFactValue, PROP_NAMES } from "../ui/propertyMeta";

interface CompareViewProps {
  onNavigateNode: (id: string) => void;
}

interface ComparePreset {
  id: string;
  label: string;
  leftId: string;
  rightId: string;
  profileId: string;
}

const COMPARE_PRESETS: ComparePreset[] = [
  {
    id: "windows",
    label: "Windows (100 vs 400)",
    leftId: "product.andersen.100.single-hung-smartsun",
    rightId: "product.andersen.400.casement-certified-sample",
    profileId: "req.iecc.cz5.fenestration",
  },
  {
    id: "flashing",
    label: "Flashing (FlexWrap vs FastFlash)",
    leftId: "product.dupont.flexwrap.standard",
    rightId: "product.prosoco.r-guard-fastflash.standard",
    profileId: "",
  },
  {
    id: "ci",
    label: "Ext. Insulation (Stone Wool vs XPS)",
    leftId: "product.rockwool.comfortboard-80.standard",
    rightId: "product.owenscorning.foamular-ngx-150.standard",
    profileId: "",
  },
  {
    id: "wood",
    label: "Framing (Lumber vs LVL)",
    leftId: "product.awc.softwood-lumber.standard",
    rightId: "product.awc.lvl.standard",
    profileId: "",
  },
  {
    id: "batt",
    label: "Cavity Batt (Fiberglass vs Stone Wool)",
    leftId: "product.owenscorning.ecotouch-fiberglass.r13",
    rightId: "product.rockwool.comfortbatt.r21",
    profileId: "",
  },
  {
    id: "roof",
    label: "Roofing (60-Mil TPO vs EPDM)",
    leftId: "product.jm.tpo-60mil.reinforced",
    rightId: "product.spri.epdm-60mil.reinforced",
    profileId: "",
  },
  {
    id: "concrete",
    label: "Concrete (OPC vs 50% SCM)",
    leftId: "product.nrmca.ready-mix-4000.opc",
    rightId: "product.nrmca.ready-mix-4000.scm-50",
    profileId: "",
  },
];

function classifyVariantGroup(id: string): string {
  if (id.startsWith("product.andersen.") || id.startsWith("product.winco.") || id.startsWith("product.vitro.")) {
    return "Ring 0 · Windows & Glazing";
  }
  if (id.includes("flexwrap") || id.includes("fastflash") || id.includes("zip-flashing") || id.includes("tyvek")) {
    return "Ring 1 · Flashing & WRB";
  }
  if (id.includes("osb") || id.includes("plywood") || id.includes("zip-sheathing") || id.includes("densglass")) {
    return "Ring 1 · Exterior Sheathing";
  }
  if (id.includes("comfortboard") || id.includes("foamular") || id.includes("polyiso")) {
    return "Ring 1 · Continuous Insulation";
  }
  if (id.includes("clay-brick") || id.includes("cmu")) {
    return "Ring 1 · Masonry Veneer";
  }
  if (id.includes("softwood-lumber") || id.includes("lvl") || id.includes("cfs-framing")) {
    return "Ring 2 · Structural Framing";
  }
  if (id.includes("ecotouch") || id.includes("comfortbatt")) {
    return "Ring 2 · Cavity Insulation";
  }
  if (id.includes("toughrock") || id.includes("ecospec") || id.includes("ultraspec")) {
    return "Ring 2 · Gypsum & Coatings";
  }
  if (id.includes("tpo") || id.includes("epdm")) {
    return "Ring 2 · Roofing Membranes";
  }
  if (id.includes("ready-mix") || id.includes("stego")) {
    return "Ring 2 · Foundation & Vapor Barrier";
  }
  return "Other Products";
}

function isWindowVariant(id: string): boolean {
  return (
    id.startsWith("product.andersen.") ||
    id.startsWith("product.winco.") ||
    id.startsWith("product.vitro.")
  );
}

function RangeDotPlot({
  val,
  stats,
  status,
}: {
  val?: number;
  stats: { min: number; median: number; max: number } | null;
  status?: string;
}) {
  if (val === undefined || !stats || stats.max <= stats.min) return null;
  const pct = (n: number) =>
    Math.max(4, Math.min(96, ((n - stats.min) / (stats.max - stats.min)) * 100));
  return (
    <span
      className="range-track"
      title={`Catalog range ${stats.min.toFixed(2)}–${stats.max.toFixed(2)}, median ${stats.median.toFixed(2)}`}
    >
      <span className="range-line" />
      <span className="range-median" style={{ left: `${pct(stats.median)}%` }} />
      <span
        className={`range-dot${status === "pass" ? " pass" : status === "fail" ? " fail" : ""}`}
        style={{ left: `${pct(val)}%` }}
      />
    </span>
  );
}

export function CompareView({ onNavigateNode }: CompareViewProps) {
  const [variants, setVariants] = useState<GraphNode[]>([]);
  const [profiles, setProfiles] = useState<GraphNode[]>([]);
  const [leftId, setLeftId] = useState(COMPARE_PRESETS[0].leftId);
  const [rightId, setRightId] = useState(COMPARE_PRESETS[0].rightId);
  const [profileId, setProfileId] = useState(COMPARE_PRESETS[0].profileId);
  const [data, setData] = useState<CompareResponse | null>(null);

  useEffect(() => {
    Promise.all([
      api.nodes({ kind: "productVariant", limit: 200 }),
      api.nodes({ kind: "requirement", limit: 50 }),
    ]).then(([v, p]) => {
      setVariants(v.items);
      setProfiles(p.items);
    });
  }, []);

  useEffect(() => {
    if (!leftId || !rightId) return;
    api.compare(leftId, rightId, profileId || undefined).then(setData).catch(() => {});
  }, [leftId, rightId, profileId]);

  const groupedVariants = useMemo(() => {
    const groups = new Map<string, GraphNode[]>();
    for (const v of variants) {
      const grp = classifyVariantGroup(v.id);
      const list = groups.get(grp) ?? [];
      list.push(v);
      groups.set(grp, list);
    }
    return Array.from(groups.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [variants]);

  const handleSelectLeft = (nextId: string) => {
    setLeftId(nextId);
    if (!isWindowVariant(nextId) && !isWindowVariant(rightId) && profileId.includes("fenestration")) {
      setProfileId("");
    }
  };

  const handleSelectRight = (nextId: string) => {
    setRightId(nextId);
    if (!isWindowVariant(leftId) && !isWindowVariant(nextId) && profileId.includes("fenestration")) {
      setProfileId("");
    }
  };

  const applyPreset = (preset: ComparePreset) => {
    setLeftId(preset.leftId);
    setRightId(preset.rightId);
    setProfileId(preset.profileId);
  };

  const statusFor = (side: "left" | "right", prop: string) =>
    data?.profileCheck?.[side].find((e) => e.property === prop)?.status;

  return (
    <main className="compare-main">
      <div className="compare-presets" role="group" aria-label="Ring 0–2 Comparison Presets">
        <span className="compare-col-label" style={{ marginBottom: 0 }}>
          Presets
        </span>
        <div className="compare-preset-list">
          {COMPARE_PRESETS.map((p) => {
            const active = leftId === p.leftId && rightId === p.rightId;
            return (
              <button
                key={p.id}
                type="button"
                className={`compare-preset-btn${active ? " active" : ""}`}
                onClick={() => applyPreset(p)}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="compare-controls">
        <div>
          <div className="compare-col-label">Climate Requirement Profile</div>
          <select
            className="sku-select"
            value={profileId}
            onChange={(e) => setProfileId(e.target.value)}
          >
            <option value="">None</option>
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <div className="compare-col-label">Left Specification</div>
          <select
            className="sku-select"
            value={leftId}
            onChange={(e) => handleSelectLeft(e.target.value)}
          >
            {groupedVariants.map(([groupLabel, items]) => (
              <optgroup key={groupLabel} label={groupLabel}>
                {items.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>
        <div>
          <div className="compare-col-label">Right Specification</div>
          <select
            className="sku-select"
            value={rightId}
            onChange={(e) => handleSelectRight(e.target.value)}
          >
            {groupedVariants.map(([groupLabel, items]) => (
              <optgroup key={groupLabel} label={groupLabel}>
                {items.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>
      </div>

      {data && (
        <>
          <table className="compare-table">
            <thead>
              <tr>
                <th style={{ width: "24%" }}>Property</th>
                <th style={{ width: "38%" }}>{data.left.label}</th>
                <th style={{ width: "38%" }}>{data.right.label}</th>
              </tr>
            </thead>
            <tbody>
              {data.facts.map((row) => {
                const lStatus = statusFor("left", row.property);
                const rStatus = statusFor("right", row.property);
                const unitsDiffer =
                  Boolean(row.left?.quantity?.unit) &&
                  Boolean(row.right?.quantity?.unit) &&
                  row.left?.quantity?.unit !== row.right?.quantity?.unit;
                const formatSiSub = (s: Statement | null) => {
                  if (!unitsDiffer || !s?.siQuantity || s.siQuantity.unit === s.quantity?.unit) {
                    return null;
                  }
                  const sq = s.siQuantity;
                  const v =
                    sq.value !== undefined
                      ? Number(sq.value.toPrecision(4))
                      : `${sq.min}–${sq.max}`;
                  return `≈ ${v} ${sq.unit}`;
                };
                return (
                  <tr key={`${row.property}-${row.scope ?? ""}`}>
                    <td style={{ fontFamily: "var(--font-mono)", fontSize: "11px" }}>
                      {PROP_NAMES[row.property] ?? row.property}
                      {row.scope && (
                        <div className="spec-basis-sub">{row.scope}</div>
                      )}
                    </td>
                    <td style={{ fontFamily: "var(--font-mono)", fontSize: "11.5px" }}>
                      <span className={row.left?.state ? "spec-unknown" : undefined}>
                        {formatFactValue(row.left)}
                      </span>
                      <RangeDotPlot
                        val={row.left?.siQuantity?.value}
                        stats={row.catalogStats}
                        status={lStatus}
                      />
                      {lStatus === "pass" && <span className="stamp stamp-pass">Pass</span>}
                      {lStatus === "fail" && <span className="stamp stamp-fail">Fail</span>}
                      {!lStatus && row.leftBand && (
                        <span className="stamp stamp-band" title={row.leftBand.meaning}>
                          {formatBandLabel(row.leftBand.label)}
                        </span>
                      )}
                      {(row.left?.quantity?.basis || formatSiSub(row.left)) && (
                        <div className="spec-basis-sub">
                          {[
                            formatSiSub(row.left),
                            row.left?.quantity?.basis ? `per ${row.left.quantity.basis}` : null,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </div>
                      )}
                    </td>
                    <td style={{ fontFamily: "var(--font-mono)", fontSize: "11.5px" }}>
                      <span className={row.right?.state ? "spec-unknown" : undefined}>
                        {formatFactValue(row.right)}
                      </span>
                      <RangeDotPlot
                        val={row.right?.siQuantity?.value}
                        stats={row.catalogStats}
                        status={rStatus}
                      />
                      {rStatus === "pass" && <span className="stamp stamp-pass">Pass</span>}
                      {rStatus === "fail" && <span className="stamp stamp-fail">Fail</span>}
                      {!rStatus && row.rightBand && (
                        <span className="stamp stamp-band" title={row.rightBand.meaning}>
                          {formatBandLabel(row.rightBand.label)}
                        </span>
                      )}
                      {(row.right?.quantity?.basis || formatSiSub(row.right)) && (
                        <div className="spec-basis-sub">
                          {[
                            formatSiSub(row.right),
                            row.right?.quantity?.basis ? `per ${row.right.quantity.basis}` : null,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>

          <div className="diff-grid">
            <div>
              <h3 className="dossier-section-title">Unique to {data.left.label}</h3>
              <div className="diff-tag-row">
                {data.materials.onlyLeft.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className="diff-item"
                    onClick={() => onNavigateNode(m.id)}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <h3 className="dossier-section-title">Unique to {data.right.label}</h3>
              <div className="diff-tag-row">
                {data.materials.onlyRight.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className="diff-item"
                    onClick={() => onNavigateNode(m.id)}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div>
            <h3 className="dossier-section-title">Shared Materials</h3>
            {data.materials.shared.length > 0 ? (
              <div className="diff-tag-row">
                {data.materials.shared.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className="diff-item"
                    onClick={() => onNavigateNode(m.id)}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            ) : (
              <p className="spec-unknown" style={{ margin: 0, fontSize: "11.5px" }}>
                None — completely distinct material compositions.
              </p>
            )}
          </div>
        </>
      )}
    </main>
  );
}
