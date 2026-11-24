import type { ReactNode } from "react";
import type { GraphNode } from "../api/client";
import { LocatorDiagram } from "../components/LocatorDiagram";
import { AncestryTrail } from "../ui/AncestryTrail";
import { SourceLinks } from "../ui/SourceLinks";
import { SpecTable } from "../ui/SpecTable";
import type { NodeDossier } from "../hooks/useNodeDossier";
import type { PlateRegistration, VerifiedFigure } from "../plates/registry";

const ID_LABELS: Record<string, string> = {
  masterformat: "MasterFormat",
  uniformat2: "Uniformat",
  epd: "EPD",
  nfrc: "NFRC",
  cas: "CAS",
  ifc: "IFC",
  openepd: "openEPD",
};

interface SpreadLeftColumnProps {
  dossier: NodeDossier;
  plate: PlateRegistration | null;
  verifiedFigure?: VerifiedFigure;
  switcher?: ReactNode;
  visualBand?: ReactNode;
  onNavigate: (nodeId: string) => void;
}

export function SpreadLeftColumn({
  dossier,
  plate,
  verifiedFigure,
  switcher,
  visualBand,
  onNavigate,
}: SpreadLeftColumnProps) {
  const { node, manufacturer, facts, citedSources, ancestry } = dossier;

  const uniformatCode = node?.identifiers?.find((i) => i.namespace === "uniformat2")?.value;
  const visibleIds = (node?.identifiers ?? []).filter((i) => i.namespace !== "uniformat2");
  const jambDepth = node?.parameters?.jambDepth?.values?.[0];

  const displayName = (() => {
    if (!node) return "";
    if (
      manufacturer &&
      node.label.toLowerCase().startsWith(manufacturer.label.split(" ")[0].toLowerCase())
    ) {
      return node.label.slice(manufacturer.label.split(" ")[0].length).trim();
    }
    return node.label;
  })();

  const eyebrowText = manufacturer
    ? manufacturer.label
    : node?.kind === "referenceDesign"
      ? "Generic Reference System"
      : node?.kind ?? "";

  return (
    <section className="spread-left">
      <div className="title-block">
        <div className="manufacturer-eyebrow">
          <span className="manufacturer-name">{eyebrowText}</span>
          {jambDepth !== undefined && <span>Jamb {jambDepth} in</span>}
        </div>

        <h1 className="display-title">
          {uniformatCode && <span className="display-title-code">{uniformatCode} /</span>}
          <span className="display-title-name">{displayName}</span>
        </h1>

        {visibleIds.length > 0 && (
          <div className="meta-strip">
            {visibleIds.map((ident) => (
              <span key={`${ident.namespace}:${ident.value}`}>
                <span className="meta-item-label">
                  {ID_LABELS[ident.namespace] ?? ident.namespace}
                </span>
                {ident.value}
              </span>
            ))}
          </div>
        )}
      </div>

      {switcher}

      <div className="editorial-spec-grid">
        <p className="vermilion-quote">
          {node?.guide?.tradeoffs ?? node?.guide?.summary ?? node?.description ?? ""}
        </p>
        <SpecTable facts={facts} chemistry={node?.guide?.chemistry} />
      </div>

      {(visualBand || verifiedFigure) && (
        <div className="visual-summary-band">
          {visualBand}
          {verifiedFigure && (
            <figure className="verified-plate-figure">
              <img
                className="verified-plate-img"
                src={verifiedFigure.src}
                alt={verifiedFigure.caption}
              />
              <figcaption className="verified-plate-cap">{verifiedFigure.caption}</figcaption>
            </figure>
          )}
        </div>
      )}

      <SourceLinks sources={citedSources} />

      <div className="locator-block">
        <LocatorDiagram
          mode={plate?.locatorMode ?? "building"}
          caption={plate?.locatorCaption ?? (node?.label ?? "Building system")}
        />
        <AncestryTrail ancestry={ancestry} onNavigate={onNavigate} />
      </div>
    </section>
  );
}

export function DossierShell({
  headerLeft,
  headerRight,
  footerLeft,
  children,
}: {
  headerLeft: string;
  headerRight?: string;
  footerLeft: string;
  children: ReactNode;
}) {
  return (
    <section className="spread-right">
      <div className="plate-frame">
        <div className="plate-header">
          <span>{headerLeft}</span>
          <span>{headerRight ?? ""}</span>
        </div>
        <div className="dossier-plate-body">{children}</div>
      </div>
      <div className="plate-footer">
        <span>{footerLeft}</span>
      </div>
    </section>
  );
}

export function ValueChainSection({
  processes,
  onNavigate,
}: {
  processes: GraphNode[];
  onNavigate: (id: string) => void;
}) {
  if (processes.length === 0) return null;
  return (
    <div>
      <h3 className="dossier-section-title">Upstream Value Chain</h3>
      <div className="chain-list">
        {processes.map((proc) => (
          <button
            key={proc.id}
            type="button"
            className="chain-step"
            onClick={() => onNavigate(proc.id)}
          >
            <div className="chain-stage">{proc.stage}</div>
            <div className="chain-label">{proc.label}</div>
          </button>
        ))}
      </div>
    </div>
  );
}
