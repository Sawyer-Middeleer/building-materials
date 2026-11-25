import { useMemo, useState } from "react";
import type { GraphNode } from "../api/client";

export type CatalogKind = "products" | "materials" | "chemistry";

interface CatalogViewProps {
  kind: CatalogKind;
  items: GraphNode[];
  onSelectNode: (nodeId: string) => void;
}

function classifyProductGroup(id: string): string {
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
    return "Ring 2 · Interior Gypsum & Coatings";
  }
  if (id.includes("tpo") || id.includes("epdm")) {
    return "Ring 2 · Roofing Membranes";
  }
  if (id.includes("ready-mix") || id.includes("stego")) {
    return "Ring 2 · Foundation & Vapor Barrier";
  }
  return "Other Products";
}

function classifyMaterialGroup(n: GraphNode): string {
  const id = n.id;
  if (id.includes("glass") || id.includes("low-e") || id.includes("argon")) {
    return "Glazing, Coatings & Cavity Gases";
  }
  if (id.includes("steel") || id.includes("aluminum") || id.includes("cfs") || id.includes("hardware")) {
    return "Metals & Alloys";
  }
  if (
    id.includes("lumber") ||
    id.includes("wood") ||
    id.includes("osb") ||
    id.includes("plywood") ||
    id.includes("lvl") ||
    id.includes("fibrex")
  ) {
    return "Wood & Engineered Composites";
  }
  if (
    id.includes("brick") ||
    id.includes("cmu") ||
    id.includes("mortar") ||
    id.includes("concrete") ||
    id.includes("gypsum") ||
    id.includes("stone-wool") ||
    id.includes("fiberglass") ||
    id.includes("silica") ||
    id.includes("limestone") ||
    id.includes("soda-ash")
  ) {
    return "Minerals, Masonry, Gypsum & Concrete";
  }
  return "Polymers, Membranes, Foams & Sealants";
}

function classifyChemGroup(n: GraphNode): string {
  const id = n.id;
  if (id === "chem.ar" || id === "chem.n2") return "Inert Gases";
  if (
    id === "chem.si" ||
    id === "chem.o" ||
    id === "chem.na-ion" ||
    id === "chem.ca-ion" ||
    id === "chem.ag" ||
    id === "chem.al" ||
    id === "chem.cr" ||
    id === "chem.fe" ||
    id === "chem.ni" ||
    id === "chem.zn"
  ) {
    return "Elements & Ions";
  }
  if (
    id.includes("sio2") ||
    id.includes("cao") ||
    id.includes("caco3") ||
    id.includes("na2") ||
    id.includes("b2o3") ||
    id.includes("tio2") ||
    id.includes("gypsum") ||
    id.includes("basalt") ||
    id.includes("kaolin") ||
    id.includes("portland")
  ) {
    return "Minerals, Oxides & Hydraulic Binders";
  }
  return "Polymers, Elastomers & Resins";
}

const META_BY_KIND: Record<
  CatalogKind,
  { eyebrow: string; title: string; subtitle: string; placeholder: string }
> = {
  products: {
    eyebrow: "Verified Product Directory",
    title: "Product Lines",
    subtitle: "Source-backed commercial & residential building products across Rings 0–2.",
    placeholder: "Filter products by name, brand, or MasterFormat...",
  },
  materials: {
    eyebrow: "Material Taxonomy",
    title: "Building Materials",
    subtitle: "Physical materials with chemical composition, upstream processes, and incompatibilities.",
    placeholder: "Filter materials by name or composition...",
  },
  chemistry: {
    eyebrow: "Atomic & Molecular Index",
    title: "Chemical Entities & CAS",
    subtitle: "Elements, ions, mineral oxides, polymers, and gases traceable to CAS registry numbers.",
    placeholder: "Filter by chemical name or CAS number...",
  },
};

export function CatalogView({ kind, items, onSelectNode }: CatalogViewProps) {
  const [query, setQuery] = useState("");
  const [selectedGroup, setSelectedGroup] = useState<string>("ALL");

  const meta = META_BY_KIND[kind];

  const grouped = useMemo(() => {
    const q = query.trim().toLowerCase();
    const map = new Map<string, GraphNode[]>();
    for (const item of items) {
      if (q) {
        const cas = item.identifiers?.map((i) => i.value).join(" ") ?? "";
        const hay = `${item.label} ${item.id} ${cas} ${item.guide?.summary ?? ""}`.toLowerCase();
        if (!hay.includes(q)) continue;
      }
      const grp =
        kind === "products"
          ? classifyProductGroup(item.id)
          : kind === "materials"
            ? classifyMaterialGroup(item)
            : classifyChemGroup(item);
      const list = map.get(grp) ?? [];
      list.push(item);
      map.set(grp, list);
    }
    return Array.from(map.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [items, kind, query]);

  const groupNames = useMemo(() => grouped.map(([name]) => name), [grouped]);
  const visibleGroups =
    selectedGroup === "ALL"
      ? grouped
      : grouped.filter(([name]) => name === selectedGroup);

  return (
    <main className="catalog-main">
      <div className="catalog-head">
        <div>
          <div className="manufacturer-eyebrow" style={{ marginBottom: "2px" }}>
            <span>{meta.eyebrow}</span>
            <span>{items.length} entries</span>
          </div>
          <h1 className="display-title" style={{ borderBottom: "none", paddingBottom: 0 }}>
            <span className="display-title-name">{meta.title}</span>
          </h1>
          <p className="catalog-subtitle">{meta.subtitle}</p>
        </div>

        <input
          type="search"
          className="drawer-search catalog-search"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setSelectedGroup("ALL");
          }}
          placeholder={meta.placeholder}
        />
      </div>

      {kind === "chemistry" && !query && (
        <button
          type="button"
          className="catalog-feature-bar"
          onClick={() => onSelectNode("material.soda-lime-glass")}
        >
          <span>
            <strong style={{ color: "var(--vermilion)", fontWeight: 500 }}>3D Atomic Plate · </strong>
            Soda-Lime Glass — Amorphous Silicate Network (SiO₂ · Na⁺ · Ca²⁺)
          </span>
          <span className="catalog-feature-cta">Open 3D Network →</span>
        </button>
      )}

      {groupNames.length > 1 && (
        <div className="compare-preset-list" role="group" aria-label="Filter by category">
          <button
            type="button"
            className={`compare-preset-btn${selectedGroup === "ALL" ? " active" : ""}`}
            onClick={() => setSelectedGroup("ALL")}
          >
            All ({items.length})
          </button>
          {groupNames.map((gName) => {
            const count = grouped.find(([n]) => n === gName)?.[1].length ?? 0;
            return (
              <button
                key={gName}
                type="button"
                className={`compare-preset-btn${selectedGroup === gName ? " active" : ""}`}
                onClick={() => setSelectedGroup(gName)}
              >
                {gName} ({count})
              </button>
            );
          })}
        </div>
      )}

      <div className="catalog-sections">
        {visibleGroups.map(([groupName, groupItems]) => (
          <section key={groupName}>
            <h2 className="dossier-section-title">
              {groupName} · {groupItems.length}
            </h2>
            <div className="atlas-grid catalog-grid">
              {groupItems.map((node) => {
                const badge =
                  node.identifiers?.find((i) => i.namespace === "cas")?.value
                    ? `CAS ${node.identifiers.find((i) => i.namespace === "cas")!.value}`
                    : node.identifiers?.find((i) => i.namespace === "masterformat")?.value
                      ? `CSI ${node.identifiers.find((i) => i.namespace === "masterformat")!.value}`
                      : node.scale ?? node.kind;
                return (
                  <button
                    key={node.id}
                    type="button"
                    className="atlas-card"
                    onClick={() => onSelectNode(node.id)}
                  >
                    <div className="atlas-card-meta">
                      <span>{badge}</span>
                      <span>Open →</span>
                    </div>
                    <div className="atlas-card-title">{node.label}</div>
                    {node.guide?.summary && (
                      <div className="atlas-card-desc">
                        {node.guide.summary.length > 115
                          ? `${node.guide.summary.slice(0, 112)}…`
                          : node.guide.summary}
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          </section>
        ))}

        {visibleGroups.length === 0 && (
          <p className="spec-unknown">No entries match “{query}”.</p>
        )}
      </div>
    </main>
  );
}
