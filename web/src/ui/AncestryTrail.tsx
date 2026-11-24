import type { GraphNode } from "../api/client";

interface AncestryTrailProps {
  ancestry: GraphNode[];
  onNavigate: (nodeId: string) => void;
}

export function AncestryTrail({ ancestry, onNavigate }: AncestryTrailProps) {
  if (ancestry.length === 0) return null;

  return (
    <nav className="locator-breadcrumb" aria-label="Node ancestry">
      {ancestry.map((crumb, idx) => {
        const isLast = idx === ancestry.length - 1;
        return (
          <span
            key={crumb.id}
            style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}
          >
            {idx > 0 && <span aria-hidden="true">›</span>}
            {isLast ? (
              <span style={{ color: "var(--ink)", fontWeight: 500 }}>{crumb.label}</span>
            ) : (
              <button
                type="button"
                className="crumb-btn"
                onClick={() => onNavigate(crumb.id)}
              >
                {crumb.label}
              </button>
            )}
          </span>
        );
      })}
    </nav>
  );
}
