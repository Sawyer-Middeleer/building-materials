import type { SkuMetricPoint } from "./SkuRadarChart";

interface VariantComparisonBarProps {
  skus: SkuMetricPoint[];
  selectedId: string | null;
  onSelectSku: (id: string) => void;
}

export function VariantComparisonBar({
  skus,
  selectedId,
  onSelectSku,
}: VariantComparisonBarProps) {
  const withGwp = skus.filter((s) => s.gwp !== undefined);
  if (withGwp.length < 2) return null;

  const maxVal = Math.max(...withGwp.map((s) => s.gwp ?? 0), 1);
  const unit = withGwp[0]?.gwpUnit ?? "kg CO2e";

  return (
    <div className="variant-bar-wrap">
      <div className="radar-caption">SKU Embodied Carbon ({unit})</div>
      <div className="variant-bar-list">
        {withGwp.map((sku) => {
          const active = sku.id === selectedId;
          const pct = Math.max(8, Math.round(((sku.gwp ?? 0) / maxVal) * 100));
          const shortLabel = sku.label.replace(/^NRMCA\s+4,000\s+psi\s+/i, "");
          return (
            <button
              key={sku.id}
              type="button"
              className={`variant-bar-row${active ? " active" : ""}`}
              onClick={() => onSelectSku(sku.id)}
            >
              <div className="variant-bar-head">
                <span className="variant-bar-name">{shortLabel}</span>
                <span className="variant-bar-val">{(sku.gwp ?? 0).toFixed(2)}</span>
              </div>
              <div className="variant-bar-track">
                <div className="variant-bar-fill" style={{ width: `${pct}%` }} />
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
