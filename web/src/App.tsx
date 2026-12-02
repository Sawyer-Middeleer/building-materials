import { useCallback, useEffect, useState } from "react";
import {
  api,
  type CatalogSummaryResponse,
  type GraphNode,
} from "./api/client";
import { IndexDrawer } from "./components/IndexDrawer";
import { PaperGround } from "./components/PaperGround";
import { useNodeDossier } from "./hooks/useNodeDossier";
import { FolioBar, inferKindTab, type KindTabId } from "./ui/FolioBar";
import { registerPropertyGuides } from "./ui/propertyMeta";
import { CatalogView, type CatalogKind } from "./views/CatalogView";
import { ChemistryView } from "./views/ChemistryView";
import { CompareView } from "./views/CompareView";
import { IngestionView } from "./views/IngestionView";
import { MaterialView } from "./views/MaterialView";
import { ProcessView } from "./views/ProcessView";
import { ProductView } from "./views/ProductView";
import { SystemView } from "./views/SystemView";

type ViewMode = "atlas" | "catalog" | "compare" | "ingestion";

const DEFAULT_NODE_ID = "building";

function parseHash(): { view: ViewMode; nodeId: string; catalogKind: CatalogKind } {
  const raw = window.location.hash.replace(/^#\/?/, "");
  if (raw.startsWith("ingestion")) {
    return { view: "ingestion", nodeId: DEFAULT_NODE_ID, catalogKind: "products" };
  }
  if (raw.startsWith("compare")) {
    return { view: "compare", nodeId: DEFAULT_NODE_ID, catalogKind: "products" };
  }
  if (raw.startsWith("catalog/")) {
    const kind = raw.slice("catalog/".length) as CatalogKind;
    if (kind === "products" || kind === "materials" || kind === "chemistry") {
      return { view: "catalog", nodeId: DEFAULT_NODE_ID, catalogKind: kind };
    }
  }
  if (raw.startsWith("node/")) {
    const id = decodeURIComponent(raw.slice("node/".length));
    if (id) return { view: "atlas", nodeId: id, catalogKind: "products" };
  }
  return { view: "atlas", nodeId: DEFAULT_NODE_ID, catalogKind: "products" };
}

export default function App() {
  const initial = parseHash();
  const [view, setView] = useState<ViewMode>(initial.view);
  const [activeId, setActiveId] = useState<string>(initial.nodeId);
  const [catalogKind, setCatalogKind] = useState<CatalogKind>(initial.catalogKind);
  const [indexOpen, setIndexOpen] = useState(false);

  // Global graph metadata loaded dynamically from SQLite (zero hardcoded limits or domain maps)
  const [sourcesMap, setSourcesMap] = useState<Record<string, GraphNode>>({});
  const [catalogSummary, setCatalogSummary] = useState<CatalogSummaryResponse | null>(null);
  const [, setGuidesLoaded] = useState(false);

  useEffect(() => {
    api
      .propertyGuides()
      .then((res) => {
        registerPropertyGuides(res.properties);
        setGuidesLoaded(true);
      })
      .catch(() => {});

    api
      .catalogSummary()
      .then((res) => setCatalogSummary(res))
      .catch(() => {});

    api
      .nodes({ kind: "source", limit: 1000 })
      .then((res) => {
        const m: Record<string, GraphNode> = {};
        res.items.forEach((s) => (m[s.id] = s));
        setSourcesMap(m);
      })
      .catch(() => {});
  }, []);

  // Sync browser Back/Forward hash navigation
  useEffect(() => {
    const onHashChange = () => {
      const next = parseHash();
      setView(next.view);
      setCatalogKind(next.catalogKind);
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

  const navigateToCatalog = useCallback((kind: CatalogKind) => {
    setView("catalog");
    setCatalogKind(kind);
    const nextHash = `#/catalog/${kind}`;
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

  const navigateToIngestion = useCallback(() => {
    setView("ingestion");
    if (window.location.hash !== "#/ingestion") {
      window.location.hash = "#/ingestion";
    }
  }, []);

  const dossier = useNodeDossier(activeId, sourcesMap);
  const activeTab = inferKindTab(view, dossier.node, catalogKind);

  const handleSelectTab = (tab: KindTabId) => {
    if (tab === "ingestion") {
      navigateToIngestion();
      return;
    }
    if (tab === "compare") {
      navigateToCompare();
      return;
    }
    if (tab === "systems") {
      navigateToNode("building");
      return;
    }
    navigateToCatalog(tab);
  };

  const renderKindView = () => {
    const kind = dossier.node?.kind;
    if (kind === "productModel" || kind === "productVariant") {
      return (
        <ProductView
          activeId={activeId}
          dossier={dossier}
          onNavigate={navigateToNode}
          onBackToCatalog={() => navigateToCatalog("products")}
        />
      );
    }
    if (kind === "material") {
      return (
        <MaterialView
          activeId={activeId}
          dossier={dossier}
          totalMaterials={catalogSummary?.materials.length ?? 0}
          onNavigate={navigateToNode}
          onBackToCatalog={() => navigateToCatalog("materials")}
        />
      );
    }
    if (kind === "chemicalEntity" || kind === "structureModel") {
      return (
        <ChemistryView
          activeId={activeId}
          dossier={dossier}
          totalChemicals={catalogSummary?.chemicals.length ?? 0}
          onNavigate={navigateToNode}
          onBackToCatalog={() => navigateToCatalog("chemistry")}
        />
      );
    }
    if (kind === "process" || kind === "actor" || kind === "requirement" || kind === "source") {
      return <ProcessView dossier={dossier} onNavigate={navigateToNode} />;
    }
    return <SystemView activeId={activeId} dossier={dossier} onNavigate={onNavigateSafe} />;
  };

  const onNavigateSafe = navigateToNode;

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

        {view === "ingestion" ? (
          <IngestionView
            catalogSummary={catalogSummary}
            onNavigateNode={navigateToNode}
          />
        ) : view === "compare" ? (
          <CompareView onNavigateNode={navigateToNode} />
        ) : view === "catalog" ? (
          <CatalogView
            kind={catalogKind}
            summary={catalogSummary}
            onSelectNode={navigateToNode}
          />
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
