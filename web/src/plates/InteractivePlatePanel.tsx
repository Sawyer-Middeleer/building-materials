import { useEffect, useMemo, useState } from "react";
import { api, type GraphNode, type Statement, type WalkResponse } from "../api/client";
import { PlotterPlate3D, type CameraPreset } from "./PlotterPlate3D";
import type { PlateRegistration } from "./registry";

interface ResolvedSlot {
  partId: string;
  label: string;
  targetNodeId: string;
  partNode?: GraphNode;
  materialNode?: GraphNode;
  cas?: string;
  summary: string;
  drillId?: string;
  drillLabel: string;
}

interface InteractivePlatePanelProps {
  activeId: string;
  plate: PlateRegistration;
  partsWalk: WalkResponse | null;
  onNavigate: (nodeId: string) => void;
}

export function InteractivePlatePanel({
  activeId,
  plate,
  partsWalk,
  onNavigate,
}: InteractivePlatePanelProps) {
  const [explode, setExplode] = useState(0);
  const [preset, setPreset] = useState<CameraPreset>("axon");
  const [presetTick, setPresetTick] = useState(0);
  const [selectedPartId, setSelectedPartId] = useState<string | null>(
    plate.defaultSelectedPartId
  );

  useEffect(() => {
    setSelectedPartId(plate.defaultSelectedPartId);
  }, [activeId, plate.defaultSelectedPartId]);

  const resolvedSlots: ResolvedSlot[] = useMemo(() => {
    const nodeMap = new Map((partsWalk?.nodes ?? []).map((n) => [n.id, n]));
    const stmts = partsWalk?.statements ?? [];

    if (plate.mode === "atomic") {
      return plate.slots.map((slot) => {
        const chem = nodeMap.get(slot.nodeId);
        const cas = chem?.identifiers?.find((i) => i.namespace === "cas")?.value;
        return {
          partId: slot.partId,
          label: slot.label,
          targetNodeId: slot.nodeId,
          materialNode: chem,
          cas,
          summary:
            chem?.guide?.summary ??
            "Atomic species in the disordered silicate glass network.",
          drillId: chem?.id ?? slot.nodeId,
          drillLabel: "Open Species →",
        };
      });
    }

    if (plate.mode === "window") {
      const madeOfStmts = stmts.filter((s) => s.predicate === "madeOf" && s.target);
      return plate.slots.map((slot) => {
        const partNode = nodeMap.get(slot.nodeId);
        let matchedStmt: Statement | undefined;
        for (const matcher of slot.roleMatchers ?? []) {
          const hits = madeOfStmts.filter((s) => {
            const role = (s.qualifiers?.role ?? "").toLowerCase();
            return s.subject === slot.nodeId || role.includes(matcher);
          });
          if (hits.length > 0) {
            matchedStmt =
              hits.find((h) => h.subject.startsWith("product.")) ??
              hits.find((h) => h.subject === slot.nodeId) ??
              hits[0];
            break;
          }
        }
        const mat = matchedStmt?.target ? nodeMap.get(matchedStmt.target) : undefined;
        const cas = mat?.identifiers?.find((i) => i.namespace === "cas")?.value;
        return {
          partId: slot.partId,
          label: slot.label,
          targetNodeId: mat?.id ?? slot.nodeId,
          partNode,
          materialNode: mat,
          cas,
          summary:
            mat?.guide?.summary ??
            partNode?.guide?.summary ??
            "Material varies by product archetype; choose a product line on the left to inspect.",
          drillId: mat?.id,
          drillLabel: "Inspect Material →",
        };
      });
    }

    // Multi-system architectural plates: building, flashing, wall, roof, foundation
    const isProductActive = activeId.startsWith("product.");
    const activeMadeOf = isProductActive
      ? stmts.find(
          (s) =>
            s.predicate === "madeOf" &&
            (s.subject === activeId || s.subject.startsWith(`${activeId}.`)) &&
            s.target &&
            nodeMap.has(s.target)
        ) ??
        stmts.find(
          (s) =>
            s.predicate === "madeOf" &&
            s.subject.startsWith("product.") &&
            s.target &&
            nodeMap.has(s.target)
        )
      : undefined;
    const activeMaterial = activeMadeOf?.target ? nodeMap.get(activeMadeOf.target) : undefined;

    return plate.slots.map((slot) => {
      const isCurrentLayer = slot.partId === plate.defaultSelectedPartId;
      const mat = isCurrentLayer ? activeMaterial : undefined;
      const partNode = nodeMap.get(slot.nodeId);
      const cas = mat?.identifiers?.find((i) => i.namespace === "cas")?.value;
      const drillTarget =
        mat && mat.id !== activeId
          ? mat.id
          : slot.nodeId !== activeId
            ? slot.nodeId
            : undefined;
      return {
        partId: slot.partId,
        label: slot.label,
        targetNodeId: mat?.id ?? slot.nodeId,
        partNode,
        materialNode: mat,
        cas,
        summary:
          mat?.guide?.summary ??
          partNode?.guide?.summary ??
          "Click to inspect this assembly layer in the building graph.",
        drillId: drillTarget,
        drillLabel: mat && drillTarget === mat.id ? "Inspect Material →" : "Open System →",
      };
    });
  }, [partsWalk, plate, activeId]);

  const activeSlot = useMemo(
    () => resolvedSlots.find((s) => s.partId === selectedPartId) ?? null,
    [resolvedSlots, selectedPartId]
  );

  // Hydrate full node guide + chemistry/process detail for the currently selected plate layer
  const [selectedDetail, setSelectedDetail] = useState<GraphNode | null>(null);
  const [selectedChems, setSelectedChems] = useState<
    { id: string; label: string; cas?: string; share?: string }[]
  >([]);
  const [selectedProcess, setSelectedProcess] = useState<string | null>(null);
  const [selectedProducts, setSelectedProducts] = useState<string[]>([]);

  useEffect(() => {
    const targetId = activeSlot?.targetNodeId;
    if (!targetId) {
      setSelectedDetail(null);
      setSelectedChems([]);
      setSelectedProcess(null);
      setSelectedProducts([]);
      return;
    }
    let cancelled = false;
    Promise.all([
      api.node(targetId),
      api.parts(targetId),
      api.trace(targetId),
      api.statements({ target: targetId, predicate: "realizesDesign", limit: 12 }),
    ])
      .then(async ([n, p, t, rStmts]) => {
        if (cancelled) return;
        setSelectedDetail(n);
        const nmap = new Map(p.nodes.map((x) => [x.id, x]));
        const chems: { id: string; label: string; cas?: string; share?: string }[] = [];
        const seen = new Set<string>();
        for (const s of p.statements) {
          if (
            (s.predicate === "hasComposition" || s.predicate === "includesChemical") &&
            s.target &&
            !seen.has(s.target)
          ) {
            const cn = nmap.get(s.target);
            if (!cn) continue;
            seen.add(cn.id);
            const cas = cn.identifiers?.find((i) => i.namespace === "cas")?.value;
            const qty = s.qualifiers?.quantity;
            const share = qty?.value !== undefined ? `${qty.value}${qty.unit}` : undefined;
            chems.push({ id: cn.id, label: cn.label, cas, share });
          }
        }
        setSelectedChems(chems.slice(0, 4));
        const prodProc = t.nodes.find((x) => x.kind === "process" && x.stage === "fabrication");
        setSelectedProcess(prodProc?.label ?? null);

        if (n.kind === "referenceDesign" && rStmts.items.length > 0) {
          const modelIds = Array.from(new Set(rStmts.items.map((s) => s.subject))).slice(0, 4);
          const modelNodes = await Promise.all(modelIds.map((id) => api.node(id)));
          if (!cancelled) {
            setSelectedProducts(
              modelNodes.filter((x) => x.kind === "productModel").map((x) => x.label)
            );
          }
        } else {
          setSelectedProducts([]);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [activeSlot?.targetNodeId]);

  const detailHeading =
    activeSlot?.materialNode?.label ??
    selectedDetail?.label ??
    activeSlot?.partNode?.label ??
    "Varies by product line";

  return (
    <>
      <div className="plate-frame">
        <div className="plate-header">
          <div className="plate-controls">
            {(["axon", "section", "plan"] as CameraPreset[]).map((p) => (
              <button
                key={p}
                type="button"
                className={`plate-ctrl-btn${preset === p ? " active" : ""}`}
                onClick={() => {
                  setPreset(p);
                  setPresetTick((t) => t + 1);
                }}
              >
                {p === "axon" ? "Axonometric" : p === "section" ? "Section" : "Plan"}
              </button>
            ))}
          </div>
          <label className="explode-control">
            <span>Explode</span>
            <input
              className="explode-slider"
              type="range"
              min={0}
              max={1}
              step={0.01}
              value={explode}
              onChange={(e) => setExplode(parseFloat(e.target.value))}
            />
            <span>{Math.round(explode * 100)}%</span>
          </label>
          <span>{plate.scaleLabel}</span>
        </div>

        <PlotterPlate3D
          mode={plate.mode}
          materialArchetype={plate.materialArchetype}
          selectedPartId={selectedPartId}
          onSelectPart={(partId) => setSelectedPartId(partId)}
          explode={explode}
          preset={preset}
          presetTick={presetTick}
        />

        {activeSlot && (
          <div className="plate-detail-strip">
            <div>
              <div className="plate-detail-eyebrow">{activeSlot.label}</div>
              <h2 className="plate-detail-title">{detailHeading}</h2>
              <p className="plate-detail-summary">
                {selectedDetail?.guide?.summary ?? activeSlot.summary}
              </p>
            </div>

            <div className="plate-detail-chem">
              {selectedChems.length > 0 ? (
                <>
                  <div className="plate-detail-chem-label">Composition &amp; CAS</div>
                  <div className="plate-detail-chem-list">
                    {selectedChems.map((c) => (
                      <span key={c.id}>
                        {c.label}
                        {c.share ? ` (${c.share})` : ""}
                        {c.cas ? ` · ${c.cas}` : ""}
                      </span>
                    ))}
                  </div>
                </>
              ) : selectedProducts.length > 0 ? (
                <>
                  <div className="plate-detail-chem-label">Verified Product Lines</div>
                  <div className="plate-detail-chem-list">
                    {selectedProducts.slice(0, 3).map((lbl) => (
                      <span key={lbl}>{lbl}</span>
                    ))}
                  </div>
                </>
              ) : activeSlot.cas ? (
                <>
                  <div className="plate-detail-chem-label">Identifier</div>
                  <div className="plate-detail-chem-list">
                    <span>CAS {activeSlot.cas}</span>
                  </div>
                </>
              ) : selectedProcess ? (
                <>
                  <div className="plate-detail-chem-label">Fabrication</div>
                  <div className="plate-detail-chem-list">
                    <span>{selectedProcess}</span>
                  </div>
                </>
              ) : (
                <>
                  <div className="plate-detail-chem-label">Specification</div>
                  <div className="plate-detail-chem-list">
                    <span>Select a product line on the left to resolve material &amp; CAS</span>
                  </div>
                </>
              )}
            </div>

            <div>
              {activeSlot.drillId && activeSlot.drillId !== activeId ? (
                <button
                  type="button"
                  className="plate-drill-btn"
                  onClick={() => onNavigate(activeSlot.drillId!)}
                >
                  {activeSlot.drillLabel}
                </button>
              ) : (
                <button type="button" className="plate-drill-btn" disabled>
                  Active Layer
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      <div className="plate-footer">
        <span>Drag to rotate · Scroll to zoom · Click any layer or label to inspect</span>
        <div className="scale-bar-wrap">
          <span>{plate.scaleBarLabel}</span>
          <div className="scale-bar" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
          </div>
        </div>
      </div>
    </>
  );
}
