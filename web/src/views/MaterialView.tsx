import type { GraphNode } from "../api/client";
import type { NodeDossier } from "../hooks/useNodeDossier";
import { InteractivePlatePanel } from "../plates/InteractivePlatePanel";
import { resolvePlate, resolveVerifiedFigure } from "../plates/registry";
import { AtlasGrid } from "../ui/AtlasGrid";
import { CatalogSwitcher } from "../ui/CatalogSwitcher";
import { IncompatibilityBanner } from "../ui/IncompatibilityBanner";
import { DossierShell, SpreadLeftColumn, ValueChainSection } from "./SpreadLeftColumn";

interface MaterialViewProps {
  activeId: string;
  dossier: NodeDossier;
  allMaterials: GraphNode[];
  onNavigate: (nodeId: string) => void;
}

export function MaterialView({
  activeId,
  dossier,
  allMaterials,
  onNavigate,
}: MaterialViewProps) {
  const { node, partsWalk, directCompositions, usedByList, incompatibilities, processes } = dossier;
  const plate = resolvePlate(node, null);
  const verifiedFigure = resolveVerifiedFigure(node?.id);

  const switcher =
    allMaterials.length > 0 ? (
      <CatalogSwitcher
        label={`Material Catalog (${allMaterials.length} materials)`}
        value={activeId}
        options={allMaterials.map((m) => ({ value: m.id, label: m.label }))}
        onChange={onNavigate}
      />
    ) : undefined;

  const usedInItems = usedByList
    .filter(
      (u) =>
        u.predicate === "madeOf" ||
        u.predicate === "hasComposition" ||
        u.predicate === "includesChemical"
    )
    .slice(0, 12)
    .map((u) => ({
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
        verifiedFigure={verifiedFigure}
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
          headerLeft="Material Dossier"
          headerRight={node?.scale ?? "micro"}
          footerLeft={node?.id ?? ""}
        >
          <IncompatibilityBanner items={incompatibilities} onNavigate={onNavigate} />

          <AtlasGrid
            title="Chemical Composition & CAS"
            direction="down"
            items={directCompositions.map((c) => ({
              id: c.node.id,
              label: c.node.label,
              metaLeft: c.cas ? `CAS ${c.cas}` : c.node.kind,
              metaRight: c.share ?? "Inspect →",
              description: c.role,
            }))}
            onSelect={onNavigate}
          />

          <AtlasGrid
            title="Used In"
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
