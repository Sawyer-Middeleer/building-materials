import { useMemo, useState } from "react";
import type {
  CatalogChemicalEntry,
  CatalogMaterialEntry,
  CatalogProductEntry,
  CatalogSummaryResponse,
} from "../api/client";
import { formatNumber } from "../ui/propertyMeta";

export type CatalogKind = "products" | "materials" | "chemistry";

interface CatalogViewProps {
  kind: CatalogKind;
  summary: CatalogSummaryResponse | null;
  onSelectNode: (nodeId: string) => void;
}

const META_BY_KIND: Record<
  CatalogKind,
  { eyebrow: string; title: string; subtitle: string; placeholder: string }
> = {
  products: {
    eyebrow: "Graph-Driven Product Directory",
    title: "Product Lines",
    subtitle:
      "Automatically grouped by Uniformat II division and realized referenceDesign across all ingested registries.",
    placeholder: "Filter products, brands, systems...",
  },
  materials: {
    eyebrow: "Material Taxonomy",
    title: "Building Materials",
    subtitle:
      "Physical materials with verified CAS composition, upstream processes, and incompatibility rules.",
    placeholder: "Filter materials by name, family, or composition...",
  },
  chemistry: {
    eyebrow: "Atomic & Molecular Index",
    title: "Chemical Entities & CAS",
    subtitle:
      "Elements, ions, mineral oxides, refrigerants, polymers, and gases traceable to CAS registry numbers.",
    placeholder: "Filter by chemical name or CAS number...",
  },
};

export function CatalogView({ kind, summary, onSelectNode }: CatalogViewProps) {
  const [query, setQuery] = useState("");
  const [selectedGroup, setSelectedGroup] = useState<string>("ALL");

  const meta = META_BY_KIND[kind];

  const items = useMemo(() => {
    if (!summary) return [];
    if (kind === "products") return summary.products;
    if (kind === "materials") return summary.materials;
    return summary.chemicals;
  }, [kind, summary]);

  // All group names computed strictly from the graph (zero hardcoded brand prefixes)
  const groupNameFor = (
    item: CatalogProductEntry | CatalogMaterialEntry | CatalogChemicalEntry
  ): string => {
    if (item.kind === "productModel") return item.designLabel || item.divisionLabel || "Unclassified";
    return item.category || "General";
  };

  const allGroups = useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of items) {
      const g = groupNameFor(item);
      counts.set(g, (counts.get(g) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  }, [items]);

  const grouped = useMemo(() => {
    const q = query.trim().toLowerCase();
    const map = new Map<string, (CatalogProductEntry | CatalogMaterialEntry | CatalogChemicalEntry)[]>();
    for (const item of items) {
      const grp = groupNameFor(item);
      if (selectedGroup !== "ALL" && grp !== selectedGroup) continue;
      if (q) {
        const extra =
          item.kind === "productModel"
            ? `${item.manufacturerLabel ?? ""} ${item.designLabel} ${item.divisionLabel} ${item.identifiers.map((i) => i.value).join(" ")}`
            : item.kind === "chemicalEntity"
              ? item.identifiers.map((i) => i.value).join(" ")
              : item.category;
        const hay = `${item.label} ${item.id} ${extra} ${item.guide?.summary ?? ""}`.toLowerCase();
        if (!hay.includes(q)) continue;
      }
      const list = map.get(grp) ?? [];
      list.push(item);
      map.set(grp, list);
    }
    return [...map.entries()].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
  }, [items, query, selectedGroup]);

  const visibleCount = grouped.reduce((acc, [, arr]) => acc + arr.length, 0);

  return (
    <main className="catalog-page">
      <header className="catalog-header">
        <div>
          <div className="catalog-eyebrow">{meta.eyebrow}</div>
          <h1 className="catalog-title">
            {meta.title} <span className="catalog-count">{visibleCount}</span>
          </h1>
          <p className="catalog-subtitle">{meta.subtitle}</p>
        </div>

        <div className="catalog-search-box">
          <input
            type="text"
            className="catalog-search-input"
            placeholder={meta.placeholder}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </header>

      {allGroups.length > 1 && (
        <div className="catalog-filter-bar" role="tablist" aria-label="Filter by group">
          <button
            type="button"
            className={`catalog-pill${selectedGroup === "ALL" ? " active" : ""}`}
            onClick={() => setSelectedGroup("ALL")}
          >
            All ({items.length})
          </button>
          {allGroups.map(([grp, cnt]) => (
            <button
              key={grp}
              type="button"
              className={`catalog-pill${selectedGroup === grp ? " active" : ""}`}
              onClick={() => setSelectedGroup(grp)}
            >
              {grp} ({cnt})
            </button>
          ))}
        </div>
      )}

      {grouped.length === 0 ? (
        <div className="catalog-empty">No matching {meta.title.toLowerCase()}.</div>
      ) : (
        <div className="catalog-groups">
          {grouped.map(([groupName, groupItems]) => {
            const firstDesignId =
              kind === "products"
                ? (groupItems[0] as CatalogProductEntry).designId
                : null;
            const groupSkuTotal =
              kind === "products"
                ? groupItems.reduce((acc, it) => acc + (it as CatalogProductEntry).variantCount, 0)
                : 0;
            return (
              <section key={groupName} className="catalog-group-section">
                <div className="catalog-group-head">
                  <h2>{groupName}</h2>
                  <div className="catalog-group-head-right">
                    <span>
                      {groupItems.length} {kind === "products" ? `lines · ${groupSkuTotal.toLocaleString()} SKUs` : "items"}
                    </span>
                    {firstDesignId && (
                      <button
                        type="button"
                        className="catalog-system-jump"
                        onClick={() => onSelectNode(firstDesignId)}
                      >
                        Cohort Plot →
                      </button>
                    )}
                  </div>
                </div>

                <div className="catalog-card-grid">
                  {groupItems.map((item) => {
                    if (item.kind === "productModel") {
                      return (
                        <button
                          key={item.id}
                          type="button"
                          className="catalog-card"
                          onClick={() => onSelectNode(item.id)}
                        >
                          <div className="catalog-card-meta">
                            <span>{item.manufacturerLabel ?? item.divisionLabel}</span>
                            <span className="catalog-card-badge">
                              {item.variantCount} SKU{item.variantCount === 1 ? "" : "s"}
                            </span>
                          </div>
                          <div className="catalog-card-title">{item.label}</div>
                          {item.guide?.summary && (
                            <p className="catalog-card-desc">{item.guide.summary}</p>
                          )}
                          {item.primaryMetrics.length > 0 && (
                            <div className="catalog-card-metrics">
                              {item.primaryMetrics.map((m) => (
                                <span key={m.property} className="catalog-metric-chip">
                                  {m.label}:{" "}
                                  <strong>
                                    {m.min === m.max
                                      ? formatNumber(m.min)
                                      : `${formatNumber(m.min)}–${formatNumber(m.max)}`}
                                    {m.unit && m.unit !== "1" ? ` ${m.unit}` : ""}
                                  </strong>
                                </span>
                              ))}
                            </div>
                          )}
                        </button>
                      );
                    }

                    if (item.kind === "material") {
                      return (
                        <button
                          key={item.id}
                          type="button"
                          className="catalog-card"
                          onClick={() => onSelectNode(item.id)}
                        >
                          <div className="catalog-card-meta">
                            <span>{item.category}</span>
                            <span>
                              {item.chemicalCount} CAS · {item.usedByCount} uses
                              {item.incompatibilityCount > 0 ? ` · ⚠ ${item.incompatibilityCount}` : ""}
                            </span>
                          </div>
                          <div className="catalog-card-title">{item.label}</div>
                          {item.guide?.summary && (
                            <p className="catalog-card-desc">{item.guide.summary}</p>
                          )}
                        </button>
                      );
                    }

                    const cas = item.identifiers.find((i) => i.namespace === "cas")?.value;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        className="catalog-card"
                        onClick={() => onSelectNode(item.id)}
                      >
                        <div className="catalog-card-meta">
                          <span>{cas ? `CAS ${cas}` : item.category}</span>
                          <span>{item.usedByCount} materials</span>
                        </div>
                        <div className="catalog-card-title">{item.label}</div>
                        {item.guide?.summary && (
                          <p className="catalog-card-desc">{item.guide.summary}</p>
                        )}
                      </button>
                    );
                  })}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </main>
  );
}
