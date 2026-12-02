import { useMemo, useState } from "react";
import type { CohortVariant, VariantPropertyMeta } from "../api/client";
import { formatBandLabel, formatNumber } from "../ui/propertyMeta";

const PALETTE = [
  "#c93d24", // vermilion
  "#25573b", // pass green
  "#2b4c7e", // blueprint navy
  "#8c5a2b", // ochre/umber
  "#6d3b6e", // plum
  "#2a7b76", // teal
  "#9a7b2c", // brass
  "#52504a", // graphite
  "#b84a62", // rose
  "#476b36", // moss
];

type ColorMode = "brand" | "material" | "band";
type ExplorerTab = "chart" | "table";

interface CohortExplorerProps {
  title?: string;
  properties: VariantPropertyMeta[];
  variants: CohortVariant[];
  selectedId: string | null;
  onSelectSku: (skuId: string) => void;
  compact?: boolean;
}

function deterministicHash(str: string): number {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 1000) / 1000;
}

function primaryMaterialLabel(v: CohortVariant): string {
  // Prefer distinctive role (refrigerant, frame, insulation, membrane, binder) over generic glass/cabinet
  const preferred = v.materials.find((m) =>
    /refrigerant|frame|insulation|membrane|binder|core|heat-exchanger|tank|masonry/i.test(m.role)
  );
  return (preferred ?? v.materials[0])?.label ?? "Unspecified";
}

function getGroupValue(v: CohortVariant, mode: ColorMode, activePropKey: string): string {
  if (mode === "brand") return v.brandLabel ?? v.modelLabel ?? "Unknown";
  if (mode === "material") return primaryMaterialLabel(v);
  const b = v.metrics[activePropKey]?.band;
  return b ? formatBandLabel(b) : "Unbanded";
}

export function CohortExplorer({
  title,
  properties,
  variants,
  selectedId,
  onSelectSku,
  compact = false,
}: CohortExplorerProps) {
  const varyingProps = useMemo(
    () => properties.filter((p) => p.hasVariance),
    [properties]
  );
  const usableProps = varyingProps.length > 0 ? varyingProps : properties;

  const [xKey, setXKey] = useState<string>("");
  const [yKey, setYKey] = useState<string>("");
  const [colorMode, setColorMode] = useState<ColorMode>("brand");
  const [tab, setTab] = useState<ExplorerTab>("chart");
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState<string>("");
  const [sortAsc, setSortAsc] = useState(true);
  const [page, setPage] = useState(0);

  // Resolve effective axes dynamically whenever properties change
  const effectiveX = useMemo(() => {
    if (xKey && usableProps.some((p) => p.key === xKey)) return xKey;
    return usableProps[0]?.key ?? "";
  }, [xKey, usableProps]);

  const effectiveY = useMemo(() => {
    if (yKey === "__1d__") return "__1d__";
    if (yKey && usableProps.some((p) => p.key === yKey) && yKey !== effectiveX) return yKey;
    if (usableProps.length >= 2) {
      const second = usableProps.find((p) => p.key !== effectiveX);
      return second?.key ?? "__1d__";
    }
    return "__1d__";
  }, [yKey, usableProps, effectiveX]);

  const xProp = usableProps.find((p) => p.key === effectiveX) ?? null;
  const yProp = effectiveY !== "__1d__" ? usableProps.find((p) => p.key === effectiveY) ?? null : null;

  // Decide sensible default color mode (if single brand, color by material or band)
  const uniqueBrands = useMemo(
    () => new Set(variants.map((v) => v.brandLabel ?? v.modelLabel ?? "")).size,
    [variants]
  );
  const effectiveColorMode: ColorMode =
    colorMode === "brand" && uniqueBrands <= 1 ? "material" : colorMode;

  // Color legend map
  const { colorMap, legendItems, extraGroupCount } = useMemo(() => {
    const counts = new Map<string, number>();
    for (const v of variants) {
      const g = getGroupValue(v, effectiveColorMode, effectiveX);
      counts.set(g, (counts.get(g) ?? 0) + 1);
    }
    const sorted = [...counts.entries()].sort((a, b) => b[1] - a[1]);
    const cmap = new Map<string, string>();
    sorted.forEach(([label], idx) => {
      cmap.set(label, PALETTE[idx % PALETTE.length]);
    });
    return {
      colorMap: cmap,
      extraGroupCount: Math.max(0, sorted.length - 8),
      legendItems: sorted.slice(0, 8).map(([label, count]) => ({
        label,
        count,
        color: cmap.get(label) ?? PALETTE[0],
      })),
    };
  }, [variants, effectiveColorMode, effectiveX]);

  // Points for 2D scatter or 1D strip
  const plottedPoints = useMemo(() => {
    if (!xProp) return [];
    const pts: {
      v: CohortVariant;
      x: number;
      y: number | null;
      group: string;
      color: string;
    }[] = [];
    for (const v of variants) {
      const xm = v.metrics[xProp.key];
      if (!xm) continue;
      const ym = yProp ? v.metrics[yProp.key] : undefined;
      if (yProp && !ym) continue;
      const group = getGroupValue(v, effectiveColorMode, xProp.key);
      pts.push({
        v,
        x: xm.value,
        y: ym ? ym.value : null,
        group,
        color: colorMap.get(group) ?? PALETTE[0],
      });
    }
    return pts;
  }, [variants, xProp, yProp, effectiveColorMode, colorMap]);

  // Filtered & sorted rows for the SKU matrix
  const tableColumns = useMemo(() => properties.slice(0, compact ? 4 : 6), [properties, compact]);
  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    let rows = variants;
    if (q) {
      rows = rows.filter((v) => {
        const idStr = v.identifiers.map((i) => i.value).join(" ");
        const matStr = v.materials.map((m) => m.label).join(" ");
        return `${v.label} ${v.brandLabel ?? ""} ${idStr} ${matStr}`.toLowerCase().includes(q);
      });
    }
    const activeSort = sortKey || effectiveX;
    if (activeSort) {
      rows = [...rows].sort((a, b) => {
        const av = a.metrics[activeSort]?.value;
        const bv = b.metrics[activeSort]?.value;
        if (av === undefined && bv === undefined) return a.label.localeCompare(b.label);
        if (av === undefined) return 1;
        if (bv === undefined) return -1;
        return sortAsc ? av - bv : bv - av;
      });
    }
    return rows;
  }, [variants, search, sortKey, sortAsc, effectiveX]);

  const PAGE_SIZE = 20;
  const totalPages = Math.max(1, Math.ceil(filteredRows.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages - 1);
  const pageRows = filteredRows.slice(safePage * PAGE_SIZE, (safePage + 1) * PAGE_SIZE);

  if (variants.length === 0 || !xProp) return null;

  const hovered = hoveredId ? variants.find((v) => v.id === hoveredId) ?? null : null;
  const selected = selectedId ? variants.find((v) => v.id === selectedId) ?? null : null;
  const inspected = hovered ?? selected;

  // SVG Geometry
  const W = compact ? 440 : 580;
  const is2D = Boolean(yProp && plottedPoints.some((p) => p.y !== null));
  const H = is2D ? (compact ? 250 : 300) : Math.min(260, Math.max(140, legendItems.length * 28 + 64));
  const PAD = { top: 18, right: 20, bottom: 40, left: is2D ? 56 : 118 };
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;

  const xVals = plottedPoints.map((p) => p.x);
  const xRawMin = xVals.length ? Math.min(...xVals) : xProp.min;
  const xRawMax = xVals.length ? Math.max(...xVals) : xProp.max;
  const xSpan = xRawMax - xRawMin || Math.abs(xRawMin) * 0.2 || 1;
  const xMin = xRawMin - xSpan * 0.06;
  const xMax = xRawMax + xSpan * 0.06;
  const scaleX = (val: number) => PAD.left + ((val - xMin) / (xMax - xMin)) * plotW;

  const yVals = is2D ? plottedPoints.map((p) => p.y as number) : [];
  const yRawMin = yVals.length ? Math.min(...yVals) : 0;
  const yRawMax = yVals.length ? Math.max(...yVals) : 1;
  const ySpan = yRawMax - yRawMin || Math.abs(yRawMin) * 0.2 || 1;
  const yMin = yRawMin - ySpan * 0.08;
  const yMax = yRawMax + ySpan * 0.08;
  const scaleY = (val: number) => PAD.top + plotH - ((val - yMin) / (yMax - yMin)) * plotH;

  const xTicks = [xRawMin, xRawMin + (xRawMax - xRawMin) * 0.5, xRawMax];
  const yTicks = is2D ? [yRawMin, yRawMin + (yRawMax - yRawMin) * 0.5, yRawMax] : [];

  // 1D row groups (by brand or top legend items)
  const stripGroups = legendItems.map((l) => l.label);
  const groupY = (g: string) => {
    const idx = stripGroups.indexOf(g);
    const slot = idx >= 0 ? idx : stripGroups.length - 1;
    const step = plotH / Math.max(1, stripGroups.length);
    return PAD.top + step * (slot + 0.5);
  };

  return (
    <div className="cohort-explorer">
      <div className="cohort-head">
        <div>
          <div className="cohort-eyebrow">
            {title ?? "Programmatic Cohort Explorer"} · {variants.length.toLocaleString()} SKUs
          </div>
          <div className="cohort-sub">
            {is2D && yProp
              ? `${xProp.label} vs. ${yProp.label}`
              : `${xProp.label} distribution (${formatNumber(xProp.min)}–${formatNumber(xProp.max)}${xProp.unit && xProp.unit !== "1" ? ` ${xProp.unit}` : ""})`}
          </div>
        </div>
        <div className="cohort-tab-toggle">
          <button
            type="button"
            className={`cohort-tab-btn${tab === "chart" ? " active" : ""}`}
            onClick={() => setTab("chart")}
          >
            Plot
          </button>
          <button
            type="button"
            className={`cohort-tab-btn${tab === "table" ? " active" : ""}`}
            onClick={() => setTab("table")}
          >
            SKU Matrix ({variants.length})
          </button>
        </div>
      </div>

      {tab === "chart" ? (
        <>
          <div className="cohort-controls">
            <label className="cohort-select-wrap">
              <span>X</span>
              <select
                value={effectiveX}
                onChange={(e) => setXKey(e.target.value)}
              >
                {usableProps.map((p) => (
                  <option key={p.key} value={p.key}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>

            {usableProps.length >= 2 && (
              <label className="cohort-select-wrap">
                <span>Y</span>
                <select
                  value={effectiveY}
                  onChange={(e) => setYKey(e.target.value)}
                >
                  <option value="__1d__">1D Distribution</option>
                  {usableProps
                    .filter((p) => p.key !== effectiveX)
                    .map((p) => (
                      <option key={p.key} value={p.key}>
                        {p.label}
                      </option>
                    ))}
                </select>
              </label>
            )}

            <label className="cohort-select-wrap">
              <span>Color</span>
              <select
                value={effectiveColorMode}
                onChange={(e) => setColorMode(e.target.value as ColorMode)}
              >
                {uniqueBrands > 1 && <option value="brand">Brand</option>}
                <option value="material">Material</option>
                <option value="band">Band</option>
              </select>
            </label>
          </div>

          <div className="cohort-svg-wrap">
            <svg viewBox={`0 0 ${W} ${H}`} className="cohort-svg" role="img" aria-label="SKU performance plot">
              {/* Background gridlines */}
              {xTicks.map((t, i) => {
                const gx = scaleX(t);
                return (
                  <g key={`xt-${i}`}>
                    <line
                      x1={gx}
                      y1={PAD.top}
                      x2={gx}
                      y2={PAD.top + plotH}
                      stroke="var(--rule)"
                      strokeDasharray="2 3"
                      strokeWidth={0.75}
                    />
                    <text
                      x={gx}
                      y={PAD.top + plotH + 14}
                      textAnchor="middle"
                      className="cohort-axis-tick"
                    >
                      {formatNumber(t)}
                    </text>
                  </g>
                );
              })}

              {is2D &&
                yTicks.map((t, i) => {
                  const gy = scaleY(t);
                  return (
                    <g key={`yt-${i}`}>
                      <line
                        x1={PAD.left}
                        y1={gy}
                        x2={PAD.left + plotW}
                        y2={gy}
                        stroke="var(--rule)"
                        strokeDasharray="2 3"
                        strokeWidth={0.75}
                      />
                      <text
                        x={PAD.left - 8}
                        y={gy + 3}
                        textAnchor="end"
                        className="cohort-axis-tick"
                      >
                        {formatNumber(t)}
                      </text>
                    </g>
                  );
                })}

              {!is2D &&
                stripGroups.map((g) => {
                  const gy = groupY(g);
                  const shortG = g.length > 16 ? `${g.slice(0, 15)}…` : g;
                  return (
                    <g key={`sg-${g}`}>
                      <line
                        x1={PAD.left}
                        y1={gy}
                        x2={PAD.left + plotW}
                        y2={gy}
                        stroke="var(--rule)"
                        strokeWidth={0.75}
                      />
                      <text
                        x={PAD.left - 8}
                        y={gy + 3}
                        textAnchor="end"
                        className="cohort-axis-tick"
                      >
                        {shortG}
                      </text>
                    </g>
                  );
                })}

              {/* Median crosshair */}
              <line
                x1={scaleX(xProp.median)}
                y1={PAD.top}
                x2={scaleX(xProp.median)}
                y2={PAD.top + plotH}
                stroke="var(--ink-muted)"
                strokeWidth={0.9}
                strokeDasharray="4 3"
                opacity={0.55}
              />

              {/* Axes */}
              <line
                x1={PAD.left}
                y1={PAD.top + plotH}
                x2={PAD.left + plotW}
                y2={PAD.top + plotH}
                stroke="var(--ink)"
                strokeWidth={1}
              />
              <line
                x1={PAD.left}
                y1={PAD.top}
                x2={PAD.left}
                y2={PAD.top + plotH}
                stroke="var(--ink)"
                strokeWidth={1}
              />

              {/* Axis labels */}
              <text
                x={PAD.left + plotW / 2}
                y={H - 6}
                textAnchor="middle"
                className="cohort-axis-label"
              >
                {xProp.label}
                {xProp.unit && xProp.unit !== "1" ? ` (${xProp.unit})` : ""}
              </text>
              {is2D && yProp && (() => {
                const fullY = `${yProp.label}${yProp.unit && yProp.unit !== "1" ? ` (${yProp.unit})` : ""}`;
                const shortY = fullY.length > 26 ? `${fullY.slice(0, 25)}…` : fullY;
                return (
                  <text
                    x={13}
                    y={PAD.top + plotH / 2}
                    textAnchor="middle"
                    transform={`rotate(-90 13 ${PAD.top + plotH / 2})`}
                    className="cohort-axis-label"
                  >
                    <title>{fullY}</title>
                    {shortY}
                  </text>
                );
              })()}

              {/* Data points */}
              {plottedPoints.map((pt) => {
                const isSel = pt.v.id === selectedId;
                const isHov = pt.v.id === hoveredId;
                const cx = scaleX(pt.x);
                const jitter = (deterministicHash(pt.v.id) - 0.5) * (is2D ? 2.5 : 12);
                const cy = is2D
                  ? scaleY(pt.y as number) + jitter
                  : groupY(pt.group) + jitter;
                const r = isSel ? 5.5 : isHov ? 4.8 : plottedPoints.length > 300 ? 2.6 : 3.4;
                return (
                  <circle
                    key={pt.v.id}
                    cx={cx}
                    cy={cy}
                    r={r}
                    fill={pt.color}
                    fillOpacity={isSel || isHov ? 1 : plottedPoints.length > 300 ? 0.55 : 0.72}
                    stroke={isSel ? "var(--ink)" : isHov ? "var(--ink)" : "var(--paper)"}
                    strokeWidth={isSel ? 1.8 : 0.6}
                    style={{ cursor: "pointer" }}
                    onMouseEnter={() => setHoveredId(pt.v.id)}
                    onMouseLeave={() => setHoveredId(null)}
                    onClick={() => onSelectSku(pt.v.id)}
                  />
                );
              })}
            </svg>
          </div>

          {legendItems.length > 0 && (
            <div className="cohort-legend">
              {legendItems.map((item) => (
                <span key={item.label} className="cohort-legend-item">
                  <span className="cohort-legend-dot" style={{ backgroundColor: item.color }} />
                  <span>{item.label}</span>
                  <span className="cohort-legend-cnt">{item.count}</span>
                </span>
              ))}
              {extraGroupCount > 0 && (
                <span className="cohort-legend-item cohort-legend-cnt">
                  +{extraGroupCount} more
                </span>
              )}
            </div>
          )}

          {inspected && (
            <div className="cohort-inspect-bar">
              <div className="cohort-inspect-title">
                <strong>{inspected.label}</strong>
                {inspected.brandLabel && (
                  <span className="cohort-inspect-brand">{inspected.brandLabel}</span>
                )}
              </div>
              <div className="cohort-inspect-metrics">
                {xProp && inspected.metrics[xProp.key] && (
                  <span>
                    {xProp.label}:{" "}
                    <strong>
                      {formatNumber(inspected.metrics[xProp.key].value)}
                      {xProp.unit && xProp.unit !== "1" ? ` ${xProp.unit}` : ""}
                    </strong>
                  </span>
                )}
                {yProp && inspected.metrics[yProp.key] && (
                  <span>
                    {yProp.label}:{" "}
                    <strong>
                      {formatNumber(inspected.metrics[yProp.key].value)}
                      {yProp.unit && yProp.unit !== "1" ? ` ${yProp.unit}` : ""}
                    </strong>
                  </span>
                )}
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="cohort-table-panel">
          <div className="cohort-table-toolbar">
            <input
              type="text"
              className="cohort-search-input"
              placeholder="Filter SKUs by label, brand, ID, or material..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(0);
              }}
            />
            <span className="cohort-table-count">
              {filteredRows.length.toLocaleString()} matching
            </span>
          </div>

          <div className="cohort-table-scroll">
            <table className="cohort-matrix">
              <thead>
                <tr>
                  <th>SKU</th>
                  {uniqueBrands > 1 && <th>Brand</th>}
                  {tableColumns.map((col) => (
                    <th key={col.key}>
                      <button
                        type="button"
                        className="cohort-sort-btn"
                        onClick={() => {
                          if ((sortKey || effectiveX) === col.key) {
                            setSortAsc(!sortAsc);
                          } else {
                            setSortKey(col.key);
                            setSortAsc(true);
                          }
                        }}
                      >
                        {col.label}
                        {(sortKey || effectiveX) === col.key ? (sortAsc ? " ↑" : " ↓") : ""}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {pageRows.map((v) => {
                  const regId = v.identifiers[0]?.value;
                  return (
                    <tr
                      key={v.id}
                      className={v.id === selectedId ? "selected" : undefined}
                      onClick={() => onSelectSku(v.id)}
                    >
                      <td>
                        <div className="cohort-sku-name">{v.label}</div>
                        {regId && <div className="cohort-sku-id">{regId}</div>}
                      </td>
                      {uniqueBrands > 1 && <td>{v.brandLabel ?? "—"}</td>}
                      {tableColumns.map((col) => {
                        const cell = v.metrics[col.key];
                        return (
                          <td key={col.key} className="mono-num">
                            {cell
                              ? `${formatNumber(cell.value)}${cell.unit && cell.unit !== "1" ? ` ${cell.unit}` : ""}`
                              : "—"}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {totalPages > 1 && (
            <div className="cohort-pager">
              <button
                type="button"
                disabled={safePage <= 0}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
              >
                ← Prev
              </button>
              <span>
                Page {safePage + 1} / {totalPages}
              </span>
              <button
                type="button"
                disabled={safePage >= totalPages - 1}
                onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
              >
                Next →
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
