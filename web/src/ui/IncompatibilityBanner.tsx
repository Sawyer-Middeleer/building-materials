import type { GraphNode } from "../api/client";

export interface IncompatibilityEntry {
  other: GraphNode;
  reason: string;
}

interface IncompatibilityBannerProps {
  items: IncompatibilityEntry[];
  onNavigate?: (nodeId: string) => void;
}

export function IncompatibilityBanner({ items, onNavigate }: IncompatibilityBannerProps) {
  if (items.length === 0) return null;

  return (
    <div className="incompat-banner">
      <div className="incompat-title">↔ Material Incompatibility Warning</div>
      {items.map((inc, idx) => (
        <div key={`${inc.other.id}-${idx}`} className="incompat-item">
          {onNavigate ? (
            <button
              type="button"
              className="crumb-btn"
              style={{ color: "var(--accent)", fontWeight: 600 }}
              onClick={() => onNavigate(inc.other.id)}
            >
              {inc.other.label}
            </button>
          ) : (
            <strong>{inc.other.label}</strong>
          )}{" "}
          — {inc.reason}
        </div>
      ))}
    </div>
  );
}
