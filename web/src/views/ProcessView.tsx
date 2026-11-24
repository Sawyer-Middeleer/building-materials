import type { NodeDossier } from "../hooks/useNodeDossier";
import { AtlasGrid } from "../ui/AtlasGrid";
import { DossierShell, SpreadLeftColumn } from "./SpreadLeftColumn";

interface ProcessViewProps {
  dossier: NodeDossier;
  onNavigate: (nodeId: string) => void;
}

export function ProcessView({ dossier, onNavigate }: ProcessViewProps) {
  const { node, partsWalk, usedByList } = dossier;

  const nodeMap = new Map((partsWalk?.nodes ?? []).map((n) => [n.id, n]));
  const inputs = (partsWalk?.statements ?? [])
    .filter((s) => s.subject === node?.id && s.predicate === "uses" && s.target)
    .map((s) => {
      const target = nodeMap.get(s.target!);
      return target
        ? {
            id: target.id,
            label: target.label,
            metaLeft: s.qualifiers?.role ?? target.kind,
            metaRight: "Input →",
          }
        : null;
    })
    .filter((x): x is NonNullable<typeof x> => x !== null);

  const outputs = (partsWalk?.statements ?? [])
    .filter((s) => s.subject === node?.id && s.predicate === "produces" && s.target)
    .map((s) => {
      const target = nodeMap.get(s.target!);
      return target
        ? {
            id: target.id,
            label: target.label,
            metaLeft: s.qualifiers?.role ?? target.kind,
            metaRight: "Output →",
          }
        : null;
    })
    .filter((x): x is NonNullable<typeof x> => x !== null);

  const related = usedByList.slice(0, 12).map((u) => ({
    id: u.node.id,
    label: u.node.label,
    metaLeft: u.predicate,
    metaRight: "Open →",
  }));

  return (
    <main className="spread-main">
      <SpreadLeftColumn dossier={dossier} plate={null} onNavigate={onNavigate} />

      <DossierShell
        headerLeft={node?.stage ? `Process · ${node.stage}` : node?.kind ?? "Entity"}
        footerLeft={node?.id ?? ""}
      >
        <AtlasGrid title="Inputs (Uses)" direction="down" items={inputs} onSelect={onNavigate} />
        <AtlasGrid title="Outputs (Produces)" direction="up" items={outputs} onSelect={onNavigate} />
        <AtlasGrid title="Referenced By" direction="up" items={related} onSelect={onNavigate} />

        {node?.guide?.howItWorks && (
          <div>
            <h3 className="dossier-section-title">Mechanism</h3>
            <p style={{ margin: 0, maxWidth: "62ch", color: "var(--ink-mid)" }}>
              {node.guide.howItWorks}
            </p>
          </div>
        )}
      </DossierShell>
    </main>
  );
}
