export interface Identifier {
  namespace: string;
  value: string;
}

export interface EvidenceRef {
  source: string;
  locator: Record<string, string | number>;
}

export interface Quantity {
  value?: number;
  min?: number;
  max?: number;
  unit: string;
  basis?: string;
}

export interface Statement {
  id: string;
  subject: string;
  basis: string;
  predicate?: string;
  target?: string;
  property?: string;
  value?: string | boolean;
  quantity?: Quantity;
  siQuantity?: Quantity;
  state?: "unknown" | "withheld";
  scope?: string;
  method?: string;
  conditions?: string;
  geography?: string;
  pcr?: string;
  validUntil?: string;
  plantActor?: string;
  inheritedFrom?: string;
  qualifiers?: {
    role?: string;
    position?: string;
    interface?: string;
    sequence?: number;
    quantity?: Quantity;
  };
  evidence: EvidenceRef[];
}

export interface NodeGuide {
  summary: string;
  howItWorks?: string;
  tradeoffs?: string;
  chemistry?: Record<string, string | number>;
  firm?: Record<string, string>;
}

export interface GraphNode {
  id: string;
  kind:
    | "referenceDesign"
    | "productModel"
    | "productVariant"
    | "material"
    | "structureModel"
    | "chemicalEntity"
    | "process"
    | "requirement"
    | "actor"
    | "source";
  label: string;
  description?: string;
  revision?: string;
  scale?: string;
  stage?: string;
  identifiers?: Identifier[];
  parameters?: Record<
    string,
    {
      values?: (string | number)[];
      min?: number;
      max?: number;
      step?: number;
      unit?: string;
      evidence: EvidenceRef[];
    }
  >;
  source?: {
    origin: string;
    mediaType: string;
    issuer?: string;
    sha256?: string;
    retrievedAt?: string;
  };
  guide?: NodeGuide;
}

export interface NodesResponse {
  total: number;
  limit: number;
  offset: number;
  items: GraphNode[];
}

export interface WalkResponse {
  root: GraphNode;
  nodes: GraphNode[];
  statements: Statement[];
}

export interface FactsResponse {
  node: GraphNode;
  statements: Statement[];
}

export interface CompareFactRow {
  property: string;
  scope: string | null;
  left: Statement | null;
  right: Statement | null;
  leftBand: { label: string; meaning: string } | null;
  rightBand: { label: string; meaning: string } | null;
  catalogStats: {
    count: number;
    unit: string;
    min: number;
    median: number;
    max: number;
  } | null;
}

export interface ProfileCheckEntry {
  property: string;
  scope: string | null;
  status: "pass" | "fail" | "unknown" | "missing";
  limit?: Quantity;
  actual?: Quantity;
}

export interface CompareResponse {
  left: GraphNode;
  right: GraphNode;
  facts: CompareFactRow[];
  materials: { shared: GraphNode[]; onlyLeft: GraphNode[]; onlyRight: GraphNode[] };
  parts: { shared: GraphNode[]; onlyLeft: GraphNode[]; onlyRight: GraphNode[] };
  processes: { shared: GraphNode[]; onlyLeft: GraphNode[]; onlyRight: GraphNode[] };
  profileCheck?: {
    profile: GraphNode;
    left: ProfileCheckEntry[];
    right: ProfileCheckEntry[];
  };
}

export interface HealthResponse {
  ok: boolean;
  nodes: number;
  statements: number;
  citations: number;
}

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export interface PropertyBand {
  label: string;
  min?: number;
  max?: number;
  meaning: string;
}

export interface PropertyGuide {
  property?: string;
  title?: string;
  summary: string;
  betterDirection?: string;
  whyItMatters?: string;
  typicalRange?: string;
  ucumUnit?: string;
  externalRefs?: Record<string, string>;
  bands?: PropertyBand[];
}

export interface PropertyGuidesResponse {
  properties: Record<string, PropertyGuide>;
}

export interface CatalogDivisionEntry {
  id: string;
  label: string;
  parentId: string | null;
  children: string[];
  uniformat2: string | null;
  masterformat: string | null;
  expectedProfile: {
    properties?: string[];
    parameters?: string[];
    interfaces?: string[];
    materialRoles?: string[];
  } | null;
  directModelCount: number;
  directVariantCount: number;
  totalModelCount: number;
  totalVariantCount: number;
  brandCount: number;
  isRealized: boolean;
}

export interface CatalogMetricRange {
  property: string;
  label: string;
  unit: string;
  min: number;
  max: number;
  count: number;
}

export interface CatalogProductEntry {
  id: string;
  kind: "productModel";
  label: string;
  description?: string;
  identifiers: Identifier[];
  guide: { summary: string } | null;
  designId: string | null;
  designLabel: string;
  divisionId: string | null;
  divisionLabel: string;
  manufacturerId: string | null;
  manufacturerLabel: string | null;
  variantCount: number;
  primaryMetrics: CatalogMetricRange[];
}

export interface CatalogMaterialEntry {
  id: string;
  kind: "material";
  label: string;
  category: string;
  guide: { summary: string } | null;
  usedByCount: number;
  chemicalCount: number;
  incompatibilityCount: number;
}

export interface CatalogChemicalEntry {
  id: string;
  kind: "chemicalEntity";
  label: string;
  category: string;
  identifiers: Identifier[];
  guide: { summary: string } | null;
  usedByCount: number;
}

export interface CatalogSummaryResponse {
  counts: {
    nodes: number;
    statements: number;
    citations: number;
    guideNodes: number;
    guideProperties: number;
    realizedDesigns: number;
    byKind: Record<string, number>;
  };
  divisions: CatalogDivisionEntry[];
  products: CatalogProductEntry[];
  materials: CatalogMaterialEntry[];
  chemicals: CatalogChemicalEntry[];
}

export interface VariantPropertyMeta {
  key: string;
  property: string;
  scope: string | null;
  label: string;
  unit: string;
  siUnit: string | null;
  ucumUnit?: string;
  betterDirection?: string;
  bands: PropertyBand[];
  count: number;
  min: number;
  median: number;
  max: number;
  siMin: number | null;
  siMedian: number | null;
  siMax: number | null;
  hasVariance: boolean;
  isExpected: boolean;
}

export interface VariantMetricCell {
  value: number;
  unit: string;
  siValue: number | null;
  siUnit: string | null;
  conditions: string | null;
  basis: string;
  band: string | null;
}

export interface CohortVariant {
  id: string;
  label: string;
  modelId: string | null;
  modelLabel: string | null;
  brandId: string | null;
  brandLabel: string | null;
  identifiers: Identifier[];
  materials: { id: string; label: string; role: string }[];
  metrics: Record<string, VariantMetricCell>;
}

export interface NodeVariantsResponse {
  node: {
    id: string;
    kind: string;
    label: string;
    designId?: string | null;
    expectedProfile?: {
      properties?: string[];
      parameters?: string[];
      interfaces?: string[];
      materialRoles?: string[];
    } | null;
  };
  properties: VariantPropertyMeta[];
  variants: CohortVariant[];
}

export interface IngestionBatchSummary {
  reportId: string;
  batchId: string;
  specId: string;
  targetDesign: string;
  registry: string;
  isPromo: boolean;
  passed: boolean;
  generatedAt: string;
  bronzeRows: number;
  silverRows: number;
  goldMapped: number;
  quarantined: number;
  deduplicated: number;
  columnCoveragePct: number;
  mappedCols: number;
  residualCols: number;
  ignoredCols: number;
  boundsViolations: number;
  peerOutliers: number;
  spotSampled: number;
  spotPassed: boolean;
  denominator: Record<string, unknown>;
}

export interface IngestionOverviewResponse {
  summary: {
    totalBatches: number;
    primaryBatches: number;
    promoBatches: number;
    passedBatches: number;
    primaryBronzeRows: number;
    primarySilverRows: number;
    primaryGoldMapped: number;
    promoGoldMapped: number;
    totalGoldMapped: number;
    primaryQuarantined: number;
    totalBoundsViolations: number;
    totalPeerOutliers: number;
    totalSpotSampled: number;
    spotPassedBatches: number;
  };
  quarantineByReason: Record<string, number>;
  quarantineBatches: {
    batchId: string;
    quarantinedCount: number;
    byReason: Record<string, number>;
  }[];
  coverageRegistries: Record<string, unknown>;
  batches: IngestionBatchSummary[];
}

export interface ExplainResponse {
  kind: string;
  property?: string;
  guide: PropertyGuide;
}

export const api = {
  health: () => fetchJson<HealthResponse>("/api/health"),
  propertyGuides: () => fetchJson<PropertyGuidesResponse>("/api/guides/properties"),
  catalogSummary: () => fetchJson<CatalogSummaryResponse>("/api/catalog/summary"),
  ingestionOverview: () => fetchJson<IngestionOverviewResponse>("/api/ingestion/overview"),
  variants: (id: string) =>
    fetchJson<NodeVariantsResponse>(`/api/nodes/${encodeURIComponent(id)}/variants`),
  explain: (key: string) => fetchJson<ExplainResponse>(`/api/explain/${encodeURIComponent(key)}`),
  nodes: (params: Record<string, string | number | undefined> = {}) => {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    }
    const query = qs.toString();
    return fetchJson<NodesResponse>(`/api/nodes${query ? `?${query}` : ""}`);
  },
  node: (id: string) => fetchJson<GraphNode>(`/api/nodes/${encodeURIComponent(id)}`),
  parts: (id: string) => fetchJson<WalkResponse>(`/api/nodes/${encodeURIComponent(id)}/parts`),
  trace: (id: string) => fetchJson<WalkResponse>(`/api/nodes/${encodeURIComponent(id)}/trace`),
  facts: (id: string) => fetchJson<FactsResponse>(`/api/nodes/${encodeURIComponent(id)}/facts`),
  usedBy: (id: string) => fetchJson<WalkResponse>(`/api/nodes/${encodeURIComponent(id)}/used-by`),
  statements: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    }
    return fetchJson<{ total: number; items: Statement[] }>(`/api/statements?${qs.toString()}`);
  },
  compare: (left: string, right: string, profile?: string) => {
    const qs = new URLSearchParams({ left, right });
    if (profile) qs.set("profile", profile);
    return fetchJson<CompareResponse>(`/api/compare?${qs.toString()}`);
  },
};

export function sourcePdfUrl(sourceNode: GraphNode | undefined, page?: string | number): string | null {
  if (!sourceNode?.source) return null;
  const { sha256, mediaType, origin } = sourceNode.source;
  const ext = mediaType === "application/pdf" ? ".pdf" : "";
  const base = sha256 && ext ? `/assets/${sha256}${ext}` : origin;
  return page ? `${base}#page=${page}` : base;
}
