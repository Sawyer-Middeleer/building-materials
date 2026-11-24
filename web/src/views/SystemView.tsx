import type { NodeDossier } from "../hooks/useNodeDossier";
import { InteractivePlatePanel } from "../plates/InteractivePlatePanel";
import { resolvePlate, resolveVerifiedFigure } from "../plates/registry";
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
  const { node, partsWalk, directParts, realizedProducts, directCompositions, interfaces, incompatibilities, processes } = dossier;
  const plate = resolvePlate(node, null);
  const verifiedFigure = resolveVerifiedFigure(node?.id);

  const switcher =
    realizedProducts.length > 0 && node ? (
      <CatalogSwitcher
        label="Product Line"
        value={node.id}
        options={[
          { value: node.id, label: `Generic ${node.label}` },
          ...realizedProducts.map((p) => ({ value: p.id, label: p.label })),
        ]}
        onChange={onNavigate}
      />
    ) : undefined;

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
          headerLeft="Reference System"
          headerRight={node?.scale ?? ""}
          footerLeft={node?.id ?? ""}
        >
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
