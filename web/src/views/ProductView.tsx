import { CohortExplorer } from "../components/CohortExplorer";
import type { NodeDossier } from "../hooks/useNodeDossier";
import { InteractivePlatePanel } from "../plates/InteractivePlatePanel";
import { resolvePlate, resolveVerifiedFigure } from "../plates/registry";
import { StructuralBlueprint } from "../plates/StructuralBlueprint";
import { AtlasGrid } from "../ui/AtlasGrid";
import { CatalogSwitcher } from "../ui/CatalogSwitcher";
import { IncompatibilityBanner } from "../ui/IncompatibilityBanner";
import { DossierShell, SpreadLeftColumn, ValueChainSection } from "./SpreadLeftColumn";

const SWATCH_HEX: Record<string, string> = {
  White: "#f4f3ee",
  Sandtone: "#c7bca9",
  Terratone: "#6f6457",
  "Dark Bronze": "#3a322c",
  Black: "#1c1b1a",
};

interface ProductViewProps {
  activeId: string;
  dossier: NodeDossier;
  onNavigate: (nodeId: string) => void;
  onBackToCatalog: () => void;
}

export function ProductView({
  activeId,
  dossier,
  onNavigate,
  onBackToCatalog,
}: ProductViewProps) {
  const {
    node,
    partsWalk,
    realizedDesign,
    siblingProducts,
    variants,
    cohortVariants,
    cohortProperties,
    selectedVariantId,
    setSelectedVariantId,
    directCompositions,
    interfaces,
    incompatibilities,
    processes,
  } = dossier;

  const materialIds = directCompositions.map((c) => c.node.id);
  const plateNode =
    node && selectedVariantId ? { ...node, id: selectedVariantId } : node;
  const plate = resolvePlate(plateNode, realizedDesign?.id, materialIds);
  const verifiedFigure = resolveVerifiedFigure(node?.id);
  const finishColors = (node?.parameters?.finishColor?.values ?? []).map(String);

  const productOptions = [
    ...(realizedDesign
      ? [{ value: realizedDesign.id, label: `Generic ${realizedDesign.label}` }]
      : []),
    ...siblingProducts.map((p) => ({ value: p.id, label: p.label })),
  ];

  const switcher = (
    <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <button type="button" className="catalog-back-btn" onClick={onBackToCatalog}>
        ← All Products
      </button>
      {(productOptions.length > 0 || variants.length > 0) && (
        <CatalogSwitcher
          label="Product Line"
          value={node?.id ?? activeId}
          options={
            productOptions.length > 0
              ? productOptions
              : node
                ? [{ value: node.id, label: node.label }]
                : []
          }
          onChange={onNavigate}
          secondary={
            variants.length > 0
              ? {
                  label: `SKU (${variants.length})`,
                  value: selectedVariantId ?? "",
                  options: variants.map((v) => ({ value: v.id, label: v.label })),
                  onChange: (id) => setSelectedVariantId(id),
                }
              : undefined
          }
          footer={
            finishColors.length > 0 ? (
              <div className="swatch-row">
                {finishColors.slice(0, 12).map((c) => (
                  <span key={c} className="swatch-item">
                    <span
                      className="swatch-chip"
                      style={{ backgroundColor: SWATCH_HEX[c] ?? "#d8d3c8" }}
                    />
                    {c}
                  </span>
                ))}
                {finishColors.length > 12 && (
                  <span className="swatch-item">+{finishColors.length - 12} more</span>
                )}
              </div>
            ) : undefined
          }
        />
      )}
    </div>
  );

  // Programmatic multi-SKU chart automatically adapts to ANY numeric property set
  const visualBand =
    cohortVariants.length > 1 && cohortProperties.length > 0 ? (
      <CohortExplorer
        title={node?.label ?? "Product Line Cohort"}
        properties={cohortProperties}
        variants={cohortVariants}
        selectedId={selectedVariantId}
        onSelectSku={(id) => setSelectedVariantId(id)}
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
          headerLeft={node?.kind === "productVariant" ? "Product SKU" : "Product Line"}
          headerRight={realizedDesign?.label ?? ""}
          footerLeft={node?.id ?? ""}
        >
          <StructuralBlueprint dossier={dossier} onNavigate={onNavigate} />

          <IncompatibilityBanner items={incompatibilities} onNavigate={onNavigate} />

          <AtlasGrid
            title="Material & Chemical Composition"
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
