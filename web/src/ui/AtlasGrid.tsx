export interface AtlasCardItem {
  id: string;
  label: string;
  metaLeft: string;
  metaRight?: string;
  description?: string;
}

interface AtlasGridProps {
  title: string;
  direction?: "down" | "up" | "lateral";
  items: AtlasCardItem[];
  onSelect: (id: string) => void;
}

const DIR_GLYPH: Record<"down" | "up" | "lateral", string> = {
  down: "↓",
  up: "↑",
  lateral: "↔",
};

export function AtlasGrid({ title, direction, items, onSelect }: AtlasGridProps) {
  if (items.length === 0) return null;

  return (
    <div>
      <h3 className="dossier-section-title">
        {direction && (
          <span style={{ marginRight: "6px", color: "var(--accent)" }}>
            {DIR_GLYPH[direction]}
          </span>
        )}
        {title} ({items.length})
      </h3>
      <div className="atlas-grid">
        {items.map((item, idx) => (
          <button
            key={`${item.id}-${idx}`}
            type="button"
            className="atlas-card"
            onClick={() => onSelect(item.id)}
          >
            <div className="atlas-card-meta">
              <span>{item.metaLeft}</span>
              <span>{item.metaRight ?? "Open →"}</span>
            </div>
            <div className="atlas-card-title">{item.label}</div>
            {item.description && <div className="atlas-card-desc">{item.description}</div>}
          </button>
        ))}
      </div>
    </div>
  );
}
