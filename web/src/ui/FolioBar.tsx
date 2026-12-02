import type { GraphNode } from "../api/client";

export type KindTabId = "systems" | "products" | "materials" | "chemistry" | "compare" | "ingestion";

export interface KindTabDef {
  id: KindTabId;
  label: string;
}

const KIND_TABS: KindTabDef[] = [
  { id: "systems", label: "Systems" },
  { id: "products", label: "Products" },
  { id: "materials", label: "Materials" },
  { id: "chemistry", label: "Chemistry" },
  { id: "compare", label: "Compare" },
  { id: "ingestion", label: "Ingestion" },
];

export function inferKindTab(
  view: "atlas" | "catalog" | "compare" | "ingestion",
  node: GraphNode | null,
  catalogKind?: "products" | "materials" | "chemistry"
): KindTabId {
  if (view === "ingestion") return "ingestion";
  if (view === "compare") return "compare";
  if (view === "catalog" && catalogKind) return catalogKind;
  if (!node) return "systems";
  if (node.kind === "productModel" || node.kind === "productVariant") return "products";
  if (node.kind === "material") return "materials";
  if (node.kind === "chemicalEntity" || node.kind === "structureModel") return "chemistry";
  return "systems";
}

interface FolioBarProps {
  activeTab: KindTabId;
  onSelectTab: (tab: KindTabId) => void;
  onBrandClick: () => void;
  onOpenSearch: () => void;
}

export function FolioBar({
  activeTab,
  onSelectTab,
  onBrandClick,
  onOpenSearch,
}: FolioBarProps) {
  return (
    <header className="folio-bar">
      <button type="button" className="folio-brand" onClick={onBrandClick}>
        <span>Anatomy of a Building</span>
      </button>

      <nav className="folio-scale-trail" aria-label="Graph kind navigation">
        {KIND_TABS.map((tab, idx) => (
          <span
            key={tab.id}
            style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}
          >
            {idx > 0 && <span className="scale-dot">·</span>}
            <button
              type="button"
              className={`scale-stop${activeTab === tab.id ? " active" : ""}`}
              onClick={() => onSelectTab(tab.id)}
            >
              {tab.label}
            </button>
          </span>
        ))}
      </nav>

      <div className="folio-actions">
        <button type="button" className="folio-link" onClick={onOpenSearch}>
          Search
        </button>
      </div>
    </header>
  );
}
