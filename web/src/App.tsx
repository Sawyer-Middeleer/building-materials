import { useCallback, useEffect, useState } from "react";
import { api, type GraphNode } from "./api/client";
import { CompareView } from "./components/CompareView";
import { IndexDrawer } from "./components/IndexDrawer";
import { PaperGround } from "./components/PaperGround";
import { useNodeDossier } from "./hooks/useNodeDossier";
import { FolioBar, inferKindTab, type KindTabId } from "./ui/FolioBar";
import { ChemistryView } from "./views/ChemistryView";
import { MaterialView } from "./views/MaterialView";
import { ProcessView } from "./views/ProcessView";
import { ProductView } from "./views/ProductView";
import { SystemView } from "./views/SystemView";

type ViewMode = "atlas" | "compare";

const DEFAULT_NODE_ID = "envelope.openings.window";

function parseHash(): { view: ViewMode; nodeId: string } {
  const raw = window.location.hash.replace(/^#\/?/, "");
  if (raw.startsWith("compare")) {
    return { view: "compare", nodeId: DEFAULT_NODE_ID };
  }
  if (raw.startsWith("node/")) {
    const id = decodeURIComponent(raw.slice("node/".length));
    if (id) return { view: "atlas", nodeId: id };
  }
  return { view: "atlas", nodeId: DEFAULT_NODE_ID };
}

export default function App() {
  const initial = parseHash();
  const [view, setView] = useState<ViewMode>(initial.view);
  const [activeId, setActiveId] = useState<string>(initial.nodeId);
  const [indexOpen, setIndexOpen] = useState(false);

  // Global catalogs loaded once (domain-agnostic by graph `kind`)
  const [sourcesMap, setSourcesMap] = useState<Record<string, GraphNode>>({});
  const [allProducts, setAllProducts] = useState<GraphNode[]>([]);
  const [allMaterials, setAllMaterials] = useState<GraphNode[]>([]);
  const [allChemicals, setAllChemicals] = useState<GraphNode[]>([]);

  useEffect(() => {
    api
      .nodes({ kind: "source", limit: 150 })
      .then((res) => {
        const m: Record<string, GraphNode> = {};
        res.items.forEach((s) => (m[s.id] = s));
        setSourcesMap(m);
      })
      .catch(() => {});

    api
      .nodes({ kind: "productModel", limit: 150 })
      .then((res) => setAllProducts(res.items))
      .catch(() => {});

    api
      .nodes({ kind: "material", limit: 150 })
      .then((res) => setAllMaterials(res.items))
      .catch(() => {});

    api
      .nodes({ kind: "chemicalEntity", limit: 150 })
      .then((res) => setAllChemicals(res.items))
      .catch(() => {});
  }, []);

  // Sync browser Back/Forward hash navigation
  useEffect(() => {
    const onHashChange = () => {
      const next = parseHash();
      setView(next.view);
      if (next.view === "atlas") setActiveId(next.nodeId);
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigateToNode = useCallback((nodeId: string) => {
    setView("atlas");
    setActiveId(nodeId);
    const nextHash = `#/node/${encodeURIComponent(nodeId)}`;
    if (window.location.hash !== nextHash) {
      window.location.hash = nextHash;
    }
  }, []);

  const navigateToCompare = useCallback(() => {
    setView("compare");
    if (window.location.hash !== "#/compare") {
      window.location.hash = "#/compare";
    }
  }, []);

  const dossier = useNodeDossier(activeId, sourcesMap);
  const activeTab = inferKindTab(view, dossier.node);

  const handleSelectTab = (tab: KindTabId) => {
    if (tab === "compare") {
      navigateToCompare();
      return;
    }
    if (tab === "systems") {
      navigateToNode("building");
      return;
    }
    if (tab === "products") {
      navigateToNode(allProducts[0]?.id ?? "product.andersen.100-series");
      return;
    }
    if (tab === "materials") {
      navigateToNode(allMaterials[0]?.id ?? "material.fibrex-composite");
      return;
    }
    if (tab === "chemistry") {
      navigateToNode(allChemicals[0]?.id ?? "chem.sio2");
      return;
    }
  };

  const renderKindView = () => {
    const kind = dossier.node?.kind;
    if (kind === "productModel" || kind === "productVariant") {
      return (
        <ProductView activeId={activeId} dossier={dossier} onNavigate={navigateToNode} />
      );
    }
    if (kind === "material") {
      return (
        <MaterialView
          activeId={activeId}
          dossier={dossier}
          allMaterials={allMaterials}
          onNavigate={navigateToNode}
        />
      );
    }
    if (kind === "chemicalEntity" || kind === "structureModel") {
      return (
        <ChemistryView
          activeId={activeId}
          dossier={dossier}
          allChemicals={allChemicals}
          onNavigate={navigateToNode}
        />
      );
    }
    if (kind === "process" || kind === "actor" || kind === "requirement" || kind === "source") {
      return <ProcessView dossier={dossier} onNavigate={navigateToNode} />;
    }
    return <SystemView activeId={activeId} dossier={dossier} onNavigate={navigateToNode} />;
  };

  return (
    <>
      <PaperGround />
      <div className="app-shell">
        <FolioBar
          activeTab={activeTab}
          onSelectTab={handleSelectTab}
          onBrandClick={() => navigateToNode(DEFAULT_NODE_ID)}
          onOpenSearch={() => setIndexOpen(true)}
        />

        <aside className="spine-rail">
          <button
            type="button"
            className="spine-tab-btn"
            onClick={() => setIndexOpen(true)}
          >
            <span className="spine-tick" />
            <span>Index</span>
          </button>
        </aside>

        {view === "compare" ? (
          <CompareView onNavigateNode={navigateToNode} />
        ) : (
          renderKindView()
        )}
      </div>

      <IndexDrawer
        open={indexOpen}
        activeId={activeId}
        onClose={() => setIndexOpen(false)}
        onSelect={navigateToNode}
      />
    </>
  );
}
