import { CohortExplorer } from "../components/CohortExplorer";
import type { NodeDossier } from "../hooks/useNodeDossier";
import { InteractivePlatePanel } from "../plates/InteractivePlatePanel";
import { resolvePlate, resolveVerifiedFigure } from "../plates/registry";
import { StructuralBlueprint } from "../plates/StructuralBlueprint";
import { AtlasGrid } from "../ui/AtlasGrid";
import { CatalogSwitcher } from "../ui/CatalogSwitcher";
import { IncompatibilityBanner } from "../ui/IncompatibilityBanner";
import { DossierShell, SpreadLeftColumn, ValueChainSection } from "./SpreadLeftColumn";

interface SystemViewProps {
  activeId: string;
  dossier: NodeDossier;
  onNavigate: (nodeId: string) => void;
}

export function SystemView({ activeId, dossier, onNavigate }: SystemViewProps) {
  const {
    node,
    partsWalk,
    directParts,
    realizedProducts,
    cohortVariants,
    cohortProperties,
    directCompositions,
    interfaces,
    incompatibilities,
    processes,
  } = dossier;
  const plate = resolvePlate(node, null);
  const verifiedFigure = resolveVerifiedFigure(node?.id);

  const switcher =
    realizedProducts.length > 0 && node ? (
      <CatalogSwitcher
        label="Product Line"
        value={node.id}
        options={[
          { value: node.id, label: `Generic ${node.label} (${realizedProducts.length} lines)` },
          ...realizedProducts.map((p) => ({ value: p.id, label: p.label })),
        ]}
        onChange={onNavigate}
      />
    ) : plate && directParts.length > 0 ? (
      <div className="system-index-block">
        <div className="sku-strip-head">
          <span>{node?.id === "building" ? "Building Divisions" : "Sub-Systems"}</span>
          <span>{directParts.length}</span>
        </div>
        <div className="system-index-list">
          {directParts.map(({ node: child }) => {
            const code = child.identifiers?.find((i) => i.namespace === "uniformat2")?.value;
            return (
              <button
                key={child.id}
                type="button"
                className="system-index-row"
                onClick={() => onNavigate(child.id)}
              >
                <span className="system-index-label">
                  {code && <span className="system-index-code">{code}</span>}
                  {child.label}
                </span>
                <span className="system-index-arrow">→</span>
              </button>
            );
          })}
        </div>
      </div>
    ) : undefined;

  // Cross-brand programmatic cohort chart on any realized referenceDesign!
  const visualBand =
    cohortVariants.length > 1 && cohortProperties.length > 0 ? (
      <CohortExplorer
        title={`Cross-Brand Cohort · ${node?.label ?? ""}`}
        properties={cohortProperties}
        variants={cohortVariants}
        selectedId={null}
        onSelectSku={(skuId) => onNavigate(skuId)}
        compact
      />
    ) : undefined;

  return (
    <main className="spread-main">
      <SpreadLeftColumn
        dossier={dossier}
        plate={plate}
        verifiedFigure={verifiedFigure}
        switcher={switcher}
        visualBand={visualBand}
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
          headerLeft="Reference System"
          headerRight={node?.scale ?? ""}
          footerLeft={node?.id ?? ""}
        >
          <StructuralBlueprint dossier={dossier} onNavigate={onNavigate} />

          <IncompatibilityBanner items={incompatibilities} onNavigate={onNavigate} />

          <AtlasGrid
            title="Sub-Assemblies & Physical Parts"
            direction="down"
            items={directParts.map(({ node: child, role }) => ({
              id: child.id,
              label: child.label,
              metaLeft:
                child.identifiers?.find((i) => i.namespace === "uniformat2")?.value ??
                role ??
                child.kind,
              metaRight: "Open →",
            }))}
            onSelect={onNavigate}
          />

          <AtlasGrid
            title="Verified Product Lines"
            direction="up"
            items={realizedProducts.map((prod) => ({
              id: prod.id,
              label: prod.label,
              metaLeft: "Product Line",
              metaRight: "Inspect →",
            }))}
            onSelect={onNavigate}
          />

          <AtlasGrid
            title="Registered Physical Interfaces"
            direction="lateral"
            items={interfaces.map((iface) => ({
              id: iface.node.id,
              label: iface.node.label,
              metaLeft: iface.interfaceName,
              metaRight: "Mates →",
            }))}
            onSelect={onNavigate}
          />

          <AtlasGrid
            title="Material Composition"
            direction="down"
            items={directCompositions.map((c) => ({
              id: c.node.id,
              label: c.node.label,
              metaLeft: c.cas ? `CAS ${c.cas}` : c.node.kind,
              metaRight: c.share ?? "Open →",
              description: c.role,
            }))}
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
