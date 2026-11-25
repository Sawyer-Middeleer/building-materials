import type { NodeDossier } from "../hooks/useNodeDossier";
import { InteractivePlatePanel } from "../plates/InteractivePlatePanel";
import { resolvePlate } from "../plates/registry";
import { AtlasGrid } from "../ui/AtlasGrid";
import { DossierShell, SpreadLeftColumn, ValueChainSection } from "./SpreadLeftColumn";

interface ChemistryViewProps {
  activeId: string;
  dossier: NodeDossier;
  totalChemicals: number;
  onNavigate: (nodeId: string) => void;
  onBackToCatalog: () => void;
}

export function ChemistryView({
  activeId,
  dossier,
  totalChemicals,
  onNavigate,
  onBackToCatalog,
}: ChemistryViewProps) {
  const { node, partsWalk, usedByList, processes } = dossier;
  const plate = resolvePlate(node, null);

  const switcher = (
    <button type="button" className="catalog-back-btn" onClick={onBackToCatalog}>
      ← All Chemistry ({totalChemicals})
    </button>
  );

  const usedInItems = usedByList.slice(0, 12).map((u) => ({
    id: u.node.id,
    label: u.node.label,
    metaLeft: u.role ?? u.node.kind,
    metaRight: "Open →",
  }));

  return (
    <main className="spread-main">
      <SpreadLeftColumn
        dossier={dossier}
        plate={plate}
        switcher={switcher}
        onNavigate={onNavigate}
      />

      {plate ? (
        <section className="spread-right">
          <InteractivePlatePanel
            activeId={activeId}
            plate={plate}
            partsWalk={partsWalk}
            onNavigate={onNavigate}
          />
        </section>
      ) : (
        <DossierShell
          headerLeft={node?.kind === "structureModel" ? "Atomic Structure" : "Chemical Entity"}
          headerRight="Scale 1 nm"
          footerLeft={node?.id ?? ""}
        >
          <AtlasGrid
            title="Found In Materials & Assemblies"
            direction="up"
            items={usedInItems}
            onSelect={onNavigate}
          />

          {node?.guide?.howItWorks && (
            <div>
              <h3 className="dossier-section-title">Mechanism</h3>
              <p style={{ margin: 0, maxWidth: "62ch", color: "var(--ink-mid)" }}>
                {node.guide.howItWorks}
              </p>
            </div>
          )}

          <ValueChainSection processes={processes} onNavigate={onNavigate} />
        </DossierShell>
      )}
    </main>
  );
}
