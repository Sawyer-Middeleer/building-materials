import { useEffect, useMemo, useState } from "react";
import {
  api,
  type CatalogSummaryResponse,
  type IngestionOverviewResponse,
} from "../api/client";

interface IngestionViewProps {
  catalogSummary: CatalogSummaryResponse | null;
  onNavigateNode: (nodeId: string) => void;
}

export function IngestionView({ catalogSummary, onNavigateNode }: IngestionViewProps) {
  const [data, setData] = useState<IngestionOverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [registryFilter, setRegistryFilter] = useState<string>("ALL");
  const [batchType, setBatchType] = useState<"all" | "primary" | "promo">("all");
  const [search, setSearch] = useState("");

  useEffect(() => {
    api
      .ingestionOverview()
      .then(setData)
      .catch((err) => setError(String(err)));
  }, []);

  const realizedDesigns = useMemo(() => {
    if (!catalogSummary) return [];
    const byId = new Map(catalogSummary.divisions.map((d) => [d.id, d]));
    return catalogSummary.divisions
      .filter((d) => d.isRealized)
      .map((d) => {
        // Walk up to top-level division under 'building'
        let cur = d;
        let guard = 0;
        while (cur.parentId && cur.parentId !== "building" && byId.has(cur.parentId) && guard < 8) {
          cur = byId.get(cur.parentId)!;
          guard++;
        }
        return {
          ...d,
          topDivision: cur.label,
        };
      })
      .sort((a, b) => b.directVariantCount - a.directVariantCount);
  }, [catalogSummary]);

  const maxVariants = useMemo(
    () => Math.max(1, ...realizedDesigns.map((d) => d.directVariantCount)),
    [realizedDesigns]
  );

  const registries = useMemo(() => {
    if (!data) return [];
    const set = new Set(data.batches.map((b) => b.registry || "Unknown"));
    return [...set].sort();
  }, [data]);

  const filteredBatches = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return data.batches.filter((b) => {
      if (batchType === "primary" && b.isPromo) return false;
      if (batchType === "promo" && !b.isPromo) return false;
      if (registryFilter !== "ALL" && b.registry !== registryFilter) return false;
      if (q) {
        const hay = `${b.reportId} ${b.batchId} ${b.targetDesign} ${b.registry} ${b.specId}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [data, batchType, registryFilter, search]);

  if (error) {
    return (
      <main className="ingestion-page">
        <div className="ingestion-error">Failed to load ingestion telemetry: {error}</div>
      </main>
    );
  }

  if (!data) {
    return (
      <main className="ingestion-page">
        <div className="ingestion-loading">Loading Bronze → Silver → Gold telemetry…</div>
      </main>
    );
  }

  const s = data.summary;
  const totalPrimary = Math.max(1, s.primarySilverRows);
  const goldPct = (s.primaryGoldMapped / totalPrimary) * 100;
  const promoPct = (s.promoGoldMapped / totalPrimary) * 100;
  const permQuar = Math.max(0, s.primaryQuarantined - s.promoGoldMapped);
  const permPct = (permQuar / totalPrimary) * 100;

  return (
    <main className="ingestion-page">
      <header className="ingestion-header">
        <div>
          <div className="catalog-eyebrow">Live Pipeline Observatory · Bronze → Silver → Quarantine → Gold</div>
          <h1 className="catalog-title">Corpus &amp; Ingestion Telemetry</h1>
          <p className="catalog-subtitle">
            Automatically aggregated from SQLite, verified ingestion reports, quarantine summaries, and registry denominators.
          </p>
        </div>
      </header>

      {/* Top KPI Strip */}
      <section className="kpi-strip">
        <div className="kpi-card">
          <div className="kpi-label">Verified Graph</div>
          <div className="kpi-value">
            {(catalogSummary?.counts.nodes ?? 0).toLocaleString()}
          </div>
          <div className="kpi-sub">
            {(catalogSummary?.counts.statements ?? 0).toLocaleString()} statements ·{" "}
            {catalogSummary?.counts.realizedDesigns ?? 0} systems
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Verified SKUs</div>
          <div className="kpi-value">
            {(catalogSummary?.counts.byKind?.productVariant ?? 0).toLocaleString()}
          </div>
          <div className="kpi-sub">
            {catalogSummary?.counts.byKind?.productModel ?? 0} product lines ·{" "}
            {catalogSummary?.counts.byKind?.source ?? 0} primary sources
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Batch Gate Pass Rate</div>
          <div className="kpi-value kpi-pass">
            {s.passedBatches} / {s.totalBatches}
          </div>
          <div className="kpi-sub">
            {s.primaryBatches} primary · {s.promoBatches} zero-rescrape promo
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">3-Hop Spot Checks</div>
          <div className="kpi-value kpi-pass">{s.totalSpotSampled.toLocaleString()}</div>
          <div className="kpi-sub">
            {s.totalBoundsViolations} bounds errors · {s.totalPeerOutliers} peer flags
          </div>
        </div>
      </section>

      {/* Funnel + Quarantine Conservation */}
      <section className="obs-two-col">
        <div className="obs-card">
          <div className="obs-card-head">
            <h2>Row Conservation &amp; Quarantine Yield</h2>
            <span className="obs-mono">
              Bronze {s.primaryBronzeRows.toLocaleString()} == Silver{" "}
              {s.primarySilverRows.toLocaleString()}
            </span>
          </div>

          <div className="funnel-bar" role="img" aria-label="Row conservation funnel">
            <div
              className="funnel-seg funnel-gold"
              style={{ width: `${goldPct}%` }}
              title={`Primary Gold mapped: ${s.primaryGoldMapped}`}
            />
            <div
              className="funnel-seg funnel-promo"
              style={{ width: `${promoPct}%` }}
              title={`Zero-rescrape promoted from quarantine: ${s.promoGoldMapped}`}
            />
            <div
              className="funnel-seg funnel-quar"
              style={{ width: `${permPct}%` }}
              title={`Permanently quarantined (defects/non-CAS): ${permQuar}`}
            />
          </div>

          <div className="funnel-legend">
            <div>
              <span className="cohort-legend-dot" style={{ backgroundColor: "#25573b" }} />
              <strong>{s.primaryGoldMapped.toLocaleString()}</strong> Primary Gold ({goldPct.toFixed(1)}%)
            </div>
            <div>
              <span className="cohort-legend-dot" style={{ backgroundColor: "#2b4c7e" }} />
              <strong>{s.promoGoldMapped.toLocaleString()}</strong> Promoted from Quarantine ({promoPct.toFixed(1)}%)
            </div>
            <div>
              <span className="cohort-legend-dot" style={{ backgroundColor: "#c93d24" }} />
              <strong>{permQuar.toLocaleString()}</strong> Permanent Quarantine ({permPct.toFixed(1)}%)
            </div>
          </div>

          <div className="quar-reason-block">
            <div className="obs-subhead">Primary Quarantine Reasons ({s.primaryQuarantined} rows triaged)</div>
            <div className="quar-reason-list">
              {Object.entries(data.quarantineByReason).map(([code, count]) => (
                <div key={code} className="quar-reason-pill">
                  <span className="quar-code">{code}</span>
                  <span className="quar-cnt">{count}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Realized Building Systems Coverage Bars */}
        <div className="obs-card">
          <div className="obs-card-head">
            <h2>Coverage by Modeled Building System</h2>
            <span className="obs-mono">{realizedDesigns.length} realized designs</span>
          </div>
          <div className="system-bars">
            {realizedDesigns.map((d) => {
              const pct = Math.max(2, (Math.log10(d.directVariantCount + 1) / Math.log10(maxVariants + 1)) * 100);
              return (
                <button
                  key={d.id}
                  type="button"
                  className="sys-bar-row"
                  onClick={() => onNavigateNode(d.id)}
                >
                  <div className="sys-bar-meta">
                    <span className="sys-bar-name">
                      {d.uniformat2 && <span className="sys-bar-code">{d.uniformat2}</span>}
                      {d.label}
                    </span>
                    <span className="sys-bar-stats">
                      {d.directModelCount} lines · <strong>{d.directVariantCount.toLocaleString()}</strong> SKUs
                    </span>
                  </div>
                  <div className="sys-bar-track">
                    <div className="sys-bar-fill" style={{ width: `${pct}%` }} />
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {/* Interactive Verification Batch Ledger */}
      <section className="obs-card obs-ledger">
        <div className="obs-card-head">
          <h2>Verified Ingestion Batches ({filteredBatches.length})</h2>
          <div className="obs-filters">
            <input
              type="text"
              className="cohort-search-input"
              placeholder="Filter batches..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select
              value={batchType}
              onChange={(e) => setBatchType(e.target.value as "all" | "primary" | "promo")}
            >
              <option value="all">All Batches ({s.totalBatches})</option>
              <option value="primary">Primary ({s.primaryBatches})</option>
              <option value="promo">Zero-Rescrape Promo ({s.promoBatches})</option>
            </select>
            <select
              value={registryFilter}
              onChange={(e) => setRegistryFilter(e.target.value)}
            >
              <option value="ALL">All Registries</option>
              {registries.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="cohort-table-scroll">
          <table className="cohort-matrix">
            <thead>
              <tr>
                <th>Batch Report</th>
                <th>Registry</th>
                <th>Target Design</th>
                <th>Silver</th>
                <th>Gold</th>
                <th>Quar.</th>
                <th>Cols</th>
                <th>Spots</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filteredBatches.map((b) => (
                <tr key={b.reportId}>
                  <td>
                    <div className="cohort-sku-name">{b.reportId}</div>
                    <div className="cohort-sku-id">
                      {b.isPromo ? "zero-rescrape promo" : "primary"} · {b.specId}
                    </div>
                  </td>
                  <td>{b.registry}</td>
                  <td>
                    {b.targetDesign && b.targetDesign !== "materials-chemistry" ? (
                      <button
                        type="button"
                        className="obs-design-link"
                        onClick={() => onNavigateNode(b.targetDesign)}
                      >
                        {b.targetDesign} →
                      </button>
                    ) : (
                      <span className="obs-mono">{b.targetDesign || "—"}</span>
                    )}
                  </td>
                  <td className="mono-num">{b.silverRows}</td>
                  <td className="mono-num">
                    <strong>{b.goldMapped}</strong>
                  </td>
                  <td className="mono-num">{b.quarantined}</td>
                  <td className="mono-num">
                    {b.columnCoveragePct.toFixed(0)}% ({b.mappedCols}/{b.mappedCols + b.residualCols + b.ignoredCols})
                  </td>
                  <td className="mono-num">
                    {b.spotSampled} {b.spotPassed ? "✓" : "✗"}
                  </td>
                  <td>
                    <span className={`stamp ${b.passed ? "stamp-pass" : "stamp-fail"}`}>
                      {b.passed ? "PASS" : "FAIL"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
