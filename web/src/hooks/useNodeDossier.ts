import { useEffect, useMemo, useState } from "react";
import {
  api,
  type CohortVariant,
  type GraphNode,
  type Statement,
  type VariantPropertyMeta,
  type WalkResponse,
} from "../api/client";
import type { SkuMetricPoint } from "../components/SkuRadarChart";
import type { CitedSourceEntry } from "../ui/SourceLinks";
import type { IncompatibilityEntry } from "../ui/IncompatibilityBanner";

export interface UsedByEntry {
  node: GraphNode;
  predicate: string;
  role?: string;
}

export interface CompositionEntry {
  node: GraphNode;
  role?: string;
  share?: string;
  cas?: string;
}

export interface InterfaceEntry {
  node: GraphNode;
  interfaceName: string;
}

export interface NodeDossier {
  node: GraphNode | null;
  partsWalk: WalkResponse | null;
  traceWalk: WalkResponse | null;
  facts: Statement[];
  manufacturer: GraphNode | null;
  realizedDesign: GraphNode | null;
  siblingProducts: GraphNode[];
  variants: GraphNode[];
  cohortVariants: CohortVariant[];
  cohortProperties: VariantPropertyMeta[];
  selectedVariantId: string | null;
  setSelectedVariantId: (id: string | null) => void;
  skuMetrics: SkuMetricPoint[];
  usedByList: UsedByEntry[];
  realizedProducts: GraphNode[];
  incompatibilities: IncompatibilityEntry[];
  ancestry: GraphNode[];
  directParts: { node: GraphNode; role?: string }[];
  directCompositions: CompositionEntry[];
  interfaces: InterfaceEntry[];
  processes: GraphNode[];
  citedSources: CitedSourceEntry[];
}

/**
 * Walks incoming structural edges (`isVariantOf`, `realizesDesign`, `hasPart`) up to the root
 * to build a live graph-computed ancestry trail (e.g., Building > Envelope > Openings > Flashing > FlexWrap).
 */
async function computeAncestry(
  startNode: GraphNode,
  partsWalk: WalkResponse,
  usedByWalk: WalkResponse
): Promise<GraphNode[]> {
  const chain: GraphNode[] = [startNode];
  const visited = new Set<string>([startNode.id]);

  // First hop can use outgoing `isVariantOf` or `realizesDesign` from partsWalk/traceWalk,
  // or incoming `hasPart` from usedByWalk.
  const findParentId = (
    currentId: string,
    outgoingStmts: Statement[],
    incomingStmts: Statement[]
  ): string | null => {
    const varParent = outgoingStmts.find(
      (s) => s.subject === currentId && s.predicate === "isVariantOf" && s.target
    );
    if (varParent?.target) return varParent.target;

    const designParent = outgoingStmts.find(
      (s) => s.subject === currentId && s.predicate === "realizesDesign" && s.target
    );
    if (designParent?.target) return designParent.target;

    const partParent = incomingStmts.find(
      (s) => s.target === currentId && s.predicate === "hasPart" && s.subject
    );
    if (partParent?.subject) return partParent.subject;

    return null;
  };

  let curId = startNode.id;
  let curOut = partsWalk.statements;
  let curIn = usedByWalk.statements;
  const knownNodes = new Map<string, GraphNode>([
    ...partsWalk.nodes.map((n) => [n.id, n] as const),
    ...usedByWalk.nodes.map((n) => [n.id, n] as const),
  ]);

  for (let depth = 0; depth < 6; depth++) {
    const parentId = findParentId(curId, curOut, curIn);
    if (!parentId || visited.has(parentId)) break;
    visited.add(parentId);
    let parentNode = knownNodes.get(parentId);
    if (!parentNode) {
      try {
        parentNode = await api.node(parentId);
        knownNodes.set(parentId, parentNode);
      } catch {
        break;
      }
    }
    chain.unshift(parentNode);
    curId = parentId;

    // Fetch next level incoming/outgoing if not at root `building`
    if (curId === "building") break;
    try {
      const [nextOut, nextIn] = await Promise.all([
        api.statements({ subject: curId, limit: 30 }),
        api.statements({ target: curId, predicate: "hasPart", limit: 10 }),
      ]);
      curOut = nextOut.items;
      curIn = nextIn.items;
    } catch {
      break;
    }
  }

  return chain;
}

export function useNodeDossier(
  activeId: string,
  sourcesMap: Record<string, GraphNode>
): NodeDossier {
  const [node, setNode] = useState<GraphNode | null>(null);
  const [partsWalk, setPartsWalk] = useState<WalkResponse | null>(null);
  const [traceWalk, setTraceWalk] = useState<WalkResponse | null>(null);
  const [facts, setFacts] = useState<Statement[]>([]);
  const [manufacturer, setManufacturer] = useState<GraphNode | null>(null);
  const [realizedDesign, setRealizedDesign] = useState<GraphNode | null>(null);
  const [siblingProducts, setSiblingProducts] = useState<GraphNode[]>([]);
  const [variants, setVariants] = useState<GraphNode[]>([]);
  const [cohortVariants, setCohortVariants] = useState<CohortVariant[]>([]);
  const [cohortProperties, setCohortProperties] = useState<VariantPropertyMeta[]>([]);
  const [selectedVariantId, setSelectedVariantId] = useState<string | null>(null);
  const [skuMetrics, setSkuMetrics] = useState<SkuMetricPoint[]>([]);
  const [usedByList, setUsedByList] = useState<UsedByEntry[]>([]);
  const [realizedProducts, setRealizedProducts] = useState<GraphNode[]>([]);
  const [incompatibilities, setIncompatibilities] = useState<IncompatibilityEntry[]>([]);
  const [ancestry, setAncestry] = useState<GraphNode[]>([]);

  useEffect(() => {
    let cancelled = false;
    setSelectedVariantId(null);
    setManufacturer(null);
    setRealizedDesign(null);
    setSiblingProducts([]);
    setVariants([]);
    setCohortVariants([]);
    setCohortProperties([]);
    setSkuMetrics([]);

    Promise.all([
      api.node(activeId),
      api.parts(activeId),
      api.trace(activeId),
      api.facts(activeId),
      api.variants(activeId).catch(() => null),
      api.usedBy(activeId),
      api.statements({ subject: activeId, predicate: "incompatibleWith", limit: 20 }),
      api.statements({ target: activeId, predicate: "incompatibleWith", limit: 20 }),
    ])
      .then(async ([n, p, t, f, varBulk, ub, incOut, incIn]) => {
        if (cancelled) return;
        setNode(n);
        setPartsWalk(p);
        setTraceWalk(t);
        setFacts(f.statements);

        // Parse usedBy WalkResponse
        const ubNodeMap = new Map(ub.nodes.map((x) => [x.id, x]));
        const ubItems: UsedByEntry[] = [];
        const ubSeen = new Set<string>();
        for (const s of ub.statements) {
          if (
            s.target === activeId &&
            s.predicate &&
            !ubSeen.has(`${s.subject}:${s.predicate}`)
          ) {
            const subj = ubNodeMap.get(s.subject);
            if (subj && subj.id !== activeId) {
              ubSeen.add(`${s.subject}:${s.predicate}`);
              ubItems.push({ node: subj, predicate: s.predicate, role: s.qualifiers?.role });
            }
          }
        }
        setUsedByList(ubItems);
        setRealizedProducts(
          ubItems
            .filter(
              (entry) =>
                entry.predicate === "realizesDesign" && entry.node.kind === "productModel"
            )
            .map((entry) => entry.node)
        );

        // Bidirectional incompatibilities
        const incAll = [...incOut.items, ...incIn.items];
        const incResolved = await Promise.all(
          incAll.map(async (s) => {
            const otherId = s.subject === activeId ? s.target : s.subject;
            if (!otherId) return null;
            const other = await api.node(otherId);
            return {
              other,
              reason: s.qualifiers?.role ?? "Chemical or physical incompatibility",
            };
          })
        );
        if (!cancelled) {
          setIncompatibilities(
            incResolved.filter((x): x is IncompatibilityEntry => x !== null)
          );
        }

        // Compute live graph ancestry
        computeAncestry(n, p, ub).then((chain) => {
          if (!cancelled) setAncestry(chain);
        });

        // Resolve realizedDesign + sibling product lines dynamically (zero hardcoded trade lists!)
        const designStmt = p.statements.find(
          (s) => s.subject === n.id && s.predicate === "realizesDesign" && s.target
        );
        if (designStmt?.target) {
          const designNode =
            p.nodes.find((x) => x.id === designStmt.target) ??
            (await api.node(designStmt.target));
          if (!cancelled) setRealizedDesign(designNode);

          const sibStmts = await api.statements({
            target: designStmt.target,
            predicate: "realizesDesign",
            limit: 100,
          });
          const sibIds = Array.from(new Set(sibStmts.items.map((s) => s.subject)));
          const sibNodes = await Promise.all(sibIds.map((id) => api.node(id)));
          if (!cancelled) {
            setSiblingProducts(sibNodes.filter((x) => x.kind === "productModel"));
          }
        }

        // Manufacturer
        const mfgStmt = t.statements.find(
          (s) => s.predicate === "manufacturedBy" && s.subject === n.id
        );
        if (mfgStmt?.target) {
          const mNode =
            t.nodes.find((x) => x.id === mfgStmt.target) ??
            (await api.node(mfgStmt.target));
          if (!cancelled) setManufacturer(mNode);
        }

        // Bulk-hydrated SKU variants + programmatic cohort properties (zero 24-SKU cap!)
        if (varBulk && varBulk.variants.length > 0 && !cancelled) {
          setCohortVariants(varBulk.variants);
          setCohortProperties(varBulk.properties);
          const vNodes: GraphNode[] = varBulk.variants.map((cv) => ({
            id: cv.id,
            kind: "productVariant",
            label: cv.label,
            identifiers: cv.identifiers,
          }));
          setVariants(vNodes);
          if (n.kind === "productModel") {
            setSelectedVariantId(vNodes[0]?.id ?? null);
          }
          const pts: SkuMetricPoint[] = varBulk.variants.map((cv) => ({
            id: cv.id,
            label: cv.label,
            uFactor: cv.metrics.uFactor?.value,
            shgc: cv.metrics.solarHeatGainCoefficient?.value,
            vlt: cv.metrics.visibleLightTransmittance?.value,
            dp: cv.metrics.structuralDesignPressure?.value,
            gwp: cv.metrics.gwp?.value,
            gwpUnit: cv.metrics.gwp?.unit,
          }));
          setSkuMetrics(pts);
        }
      })
      .catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [activeId]);

  // Overlay selected SKU variant's exact facts & madeOf links
  useEffect(() => {
    if (!selectedVariantId) return;
    let cancelled = false;
    Promise.all([api.facts(selectedVariantId), api.parts(selectedVariantId)])
      .then(([f, p]) => {
        if (!cancelled) {
          setFacts(f.statements);
          setPartsWalk(p);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [selectedVariantId]);

  const directParts = useMemo(() => {
    if (!partsWalk || !node) return [];
    const nmap = new Map(partsWalk.nodes.map((x) => [x.id, x]));
    const out: { node: GraphNode; role?: string }[] = [];
    const seen = new Set<string>();
    for (const s of partsWalk.statements) {
      if (s.subject === node.id && s.predicate === "hasPart" && s.target && !seen.has(s.target)) {
        const target = nmap.get(s.target);
        if (target) {
          seen.add(target.id);
          out.push({ node: target, role: s.qualifiers?.role });
        }
      }
    }
    return out;
  }, [partsWalk, node]);

  const directCompositions = useMemo(() => {
    if (!partsWalk || !node) return [];
    const nmap = new Map(partsWalk.nodes.map((x) => [x.id, x]));
    const out: CompositionEntry[] = [];
    const seen = new Set<string>();
    for (const s of partsWalk.statements) {
      if (
        (s.subject === node.id || s.subject === selectedVariantId) &&
        (s.predicate === "hasComposition" ||
          s.predicate === "madeOf" ||
          s.predicate === "includesChemical") &&
        s.target &&
        !seen.has(s.target)
      ) {
        const target = nmap.get(s.target);
        if (target) {
          seen.add(target.id);
          const qty = s.qualifiers?.quantity;
          out.push({
            node: target,
            role: s.qualifiers?.role,
            share: qty?.value !== undefined ? `${qty.value}${qty.unit}` : undefined,
            cas: target.identifiers?.find((i) => i.namespace === "cas")?.value,
          });
        }
      }
    }
    return out;
  }, [partsWalk, node, selectedVariantId]);

  const interfaces = useMemo(() => {
    if (!partsWalk || !node) return [];
    const nmap = new Map(partsWalk.nodes.map((x) => [x.id, x]));
    const out: InterfaceEntry[] = [];
    const seen = new Set<string>();
    for (const s of partsWalk.statements) {
      if (
        s.subject === node.id &&
        s.predicate === "compatibleWith" &&
        s.target &&
        s.qualifiers?.interface
      ) {
        const key = `${s.target}:${s.qualifiers.interface}`;
        if (!seen.has(key)) {
          const target = nmap.get(s.target);
          if (target) {
            seen.add(key);
            out.push({ node: target, interfaceName: s.qualifiers.interface });
          }
        }
      }
    }
    return out;
  }, [partsWalk, node]);

  const processes = useMemo(() => {
    if (!traceWalk) return [];
    return traceWalk.nodes.filter((n) => n.kind === "process");
  }, [traceWalk]);

  const citedSources = useMemo(() => {
    const seen = new Map<string, CitedSourceEntry>();
    const collect = (ev?: { source: string; locator: Record<string, string | number> }[]) => {
      for (const e of ev ?? []) {
        const sNode = sourcesMap[e.source];
        if (sNode && !seen.has(sNode.id)) {
          seen.set(sNode.id, { source: sNode, page: e.locator?.page });
        }
      }
    };
    facts.forEach((f) => collect(f.evidence));
    partsWalk?.statements.forEach((s) => {
      if (s.subject === node?.id || (selectedVariantId && s.subject === selectedVariantId)) {
        collect(s.evidence);
      }
    });
    if (node?.parameters) {
      Object.values(node.parameters).forEach((p) => collect(p.evidence));
    }
    return Array.from(seen.values()).slice(0, 4);
  }, [facts, partsWalk, node, selectedVariantId, sourcesMap]);

  return {
    node,
    partsWalk,
    traceWalk,
    facts,
    manufacturer,
    realizedDesign,
    siblingProducts,
    variants,
    cohortVariants,
    cohortProperties,
    selectedVariantId,
    setSelectedVariantId,
    skuMetrics,
    usedByList,
    realizedProducts,
    incompatibilities,
    ancestry,
    directParts,
    directCompositions,
    interfaces,
    processes,
    citedSources,
  };
}
