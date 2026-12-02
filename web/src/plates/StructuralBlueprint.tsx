import type { NodeDossier } from "../hooks/useNodeDossier";

interface StructuralBlueprintProps {
  dossier: NodeDossier;
  onNavigate: (nodeId: string) => void;
}

function truncate(s: string, max: number): string {
  return s.length > max ? `${s.slice(0, max - 1)}…` : s;
}

/**
 * Universal programmatic SVG architectural & system blueprint rendered directly from the
 * graph (`hasPart`, `madeOf`, `compatibleWith`, `incompatibleWith`, `process`, `expectedProfile`).
 * Guarantees any newly ingested system (MEP, doors, curtain walls, roofing coatings, future waves)
 * gets a live interactive technical plate with zero per-domain frontend code.
 */
export function StructuralBlueprint({ dossier, onNavigate }: StructuralBlueprintProps) {
  const {
    node,
    realizedDesign,
    directParts,
    directCompositions,
    interfaces,
    incompatibilities,
    processes,
  } = dossier;

  if (!node) return null;

  const uniformat = node.identifiers?.find((i) => i.namespace === "uniformat2")?.value;
  const masterformat = node.identifiers?.find((i) => i.namespace === "masterformat")?.value;
  const ifc = node.identifiers?.find((i) => i.namespace === "ifc")?.value;

  const parts = directParts.slice(0, 6);
  const mats = directCompositions.slice(0, 6);
  const ifaces = interfaces.slice(0, 6);
  const incompats = incompatibilities.slice(0, 3);
  const procs = processes.slice(0, 5);

  const W = 640;
  const H = 430;
  const centerX = 205;
  const centerW = 230;
  const centerY = 58;
  const centerH = 196;

  const leftIfaces = ifaces.filter((_, idx) => idx % 2 === 0);
  const rightIfaces = ifaces.filter((_, idx) => idx % 2 === 1);

  return (
    <div className="blueprint-plate">
      <div className="blueprint-plate-head">
        <span className="blueprint-eyebrow">
          Programmatic System Schematic · {node.kind}
        </span>
        <span className="blueprint-codes">
          {[uniformat, masterformat, ifc].filter(Boolean).join(" · ") || node.id}
        </span>
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="blueprint-svg"
        role="img"
        aria-label={`Structural schematic for ${node.label}`}
      >
        {/* Subtle drafting grid */}
        <defs>
          <pattern id="bp-grid" width="20" height="20" patternUnits="userSpaceOnUse">
            <path
              d="M 20 0 L 0 0 0 20"
              fill="none"
              stroke="var(--rule)"
              strokeWidth="0.45"
              opacity="0.55"
            />
          </pattern>
        </defs>
        <rect x={0} y={0} width={W} height={H} fill="url(#bp-grid)" />

        {/* Outer drafting border */}
        <rect
          x={10}
          y={10}
          width={W - 20}
          height={H - 20}
          fill="none"
          stroke="var(--rule-strong)"
          strokeWidth={0.9}
        />

        {/* Header title bar inside plate */}
        <text x={24} y={32} className="bp-title">
          {truncate(node.label, 48)}
        </text>
        {realizedDesign && realizedDesign.id !== node.id && (
          <text
            x={W - 24}
            y={32}
            textAnchor="end"
            className="bp-subtitle bp-clickable"
            onClick={() => onNavigate(realizedDesign.id)}
          >
            Design: {truncate(realizedDesign.label, 30)} →
          </text>
        )}
        <line x1={20} y1={42} x2={W - 20} y2={42} stroke="var(--rule)" strokeWidth={0.75} />

        {/* Left Interface Ports (compatibleWith) */}
        {leftIfaces.map((iface, idx) => {
          const y = centerY + 34 + idx * 54;
          return (
            <g
              key={`li-${iface.interfaceName}-${idx}`}
              className="bp-clickable"
              onClick={() => onNavigate(iface.node.id)}
            >
              <line
                x1={170}
                y1={y}
                x2={centerX}
                y2={y}
                stroke="var(--ink)"
                strokeWidth={1.1}
                strokeDasharray="3 2"
              />
              <circle cx={centerX} cy={y} r={3.5} fill="var(--paper)" stroke="var(--ink)" strokeWidth={1.2} />
              <rect
                x={22}
                y={y - 18}
                width={148}
                height={36}
                rx={2}
                fill="var(--paper)"
                stroke="var(--rule-strong)"
                strokeWidth={0.85}
              />
              <text x={30} y={y - 4} className="bp-port-tag">
                PORT · {truncate(iface.interfaceName, 20)}
              </text>
              <text x={30} y={y + 10} className="bp-port-label">
                {truncate(iface.node.label, 22)}
              </text>
            </g>
          );
        })}

        {/* Right Interface Ports + Incompatibility Hazards */}
        {rightIfaces.map((iface, idx) => {
          const y = centerY + 34 + idx * 54;
          return (
            <g
              key={`ri-${iface.interfaceName}-${idx}`}
              className="bp-clickable"
              onClick={() => onNavigate(iface.node.id)}
            >
              <line
                x1={centerX + centerW}
                y1={y}
                x2={470}
                y2={y}
                stroke="var(--ink)"
                strokeWidth={1.1}
                strokeDasharray="3 2"
              />
              <circle
                cx={centerX + centerW}
                cy={y}
                r={3.5}
                fill="var(--paper)"
                stroke="var(--ink)"
                strokeWidth={1.2}
              />
              <rect
                x={470}
                y={y - 18}
                width={148}
                height={36}
                rx={2}
                fill="var(--paper)"
                stroke="var(--rule-strong)"
                strokeWidth={0.85}
              />
              <text x={478} y={y - 4} className="bp-port-tag">
                PORT · {truncate(iface.interfaceName, 20)}
              </text>
              <text x={478} y={y + 10} className="bp-port-label">
                {truncate(iface.node.label, 22)}
              </text>
            </g>
          );
        })}

        {/* Incompatibility Hazard Callout */}
        {incompats.length > 0 && (
          <g
            className="bp-clickable"
            onClick={() => onNavigate(incompats[0].other.id)}
          >
            <rect
              x={470}
              y={centerY + centerH - 36}
              width={148}
              height={36}
              rx={2}
              fill="var(--vermilion-soft)"
              stroke="var(--vermilion)"
              strokeWidth={1}
            />
            <line
              x1={centerX + centerW}
              y1={centerY + centerH - 18}
              x2={470}
              y2={centerY + centerH - 18}
              stroke="var(--vermilion)"
              strokeWidth={1.2}
            />
            <text x={478} y={centerY + centerH - 22} className="bp-hazard-tag">
              INCOMPATIBLE ({incompats.length})
            </text>
            <text x={478} y={centerY + centerH - 8} className="bp-hazard-label">
              {truncate(incompats[0].other.label, 22)}
            </text>
          </g>
        )}

        {/* Central Physical Assembly Box */}
        <rect
          x={centerX}
          y={centerY}
          width={centerW}
          height={centerH}
          rx={2}
          fill="var(--paper-plate)"
          stroke="var(--ink)"
          strokeWidth={1.4}
        />
        <rect
          x={centerX}
          y={centerY}
          width={centerW}
          height={22}
          fill="var(--paper-warm)"
          stroke="var(--ink)"
          strokeWidth={1}
        />
        <text x={centerX + 10} y={centerY + 14} className="bp-box-header">
          {parts.length > 0
            ? `PHYSICAL SUB-ASSEMBLIES (${directParts.length})`
            : `MATERIAL COMPOSITION (${directCompositions.length})`}
        </text>

        {/* Sub-assemblies or Materials inside Central Box */}
        {parts.length > 0 ? (
          parts.map((part, idx) => {
            const cols = parts.length > 3 ? 2 : 1;
            const col = cols === 2 ? idx % 2 : 0;
            const row = cols === 2 ? Math.floor(idx / 2) : idx;
            const bw = cols === 2 ? 102 : 210;
            const bh = cols === 2 ? 44 : 46;
            const bx = centerX + 10 + col * 108;
            const by = centerY + 32 + row * 52;
            return (
              <g
                key={part.node.id}
                className="bp-clickable"
                onClick={() => onNavigate(part.node.id)}
              >
                <rect
                  x={bx}
                  y={by}
                  width={bw}
                  height={bh}
                  rx={2}
                  fill="var(--paper)"
                  stroke="var(--rule-strong)"
                  strokeWidth={0.8}
                />
                <text x={bx + 7} y={by + 16} className="bp-part-label">
                  {truncate(part.node.label, cols === 2 ? 15 : 30)}
                </text>
                {part.role && (
                  <text x={bx + 7} y={by + 30} className="bp-part-role">
                    {truncate(part.role, cols === 2 ? 16 : 32)}
                  </text>
                )}
              </g>
            );
          })
        ) : mats.length > 0 ? (
          mats.slice(0, 4).map((m, idx) => {
            const bh = 36;
            const by = centerY + 30 + idx * 40;
            return (
              <g
                key={`${m.node.id}-${idx}`}
                className="bp-clickable"
                onClick={() => onNavigate(m.node.id)}
              >
                <rect
                  x={centerX + 10}
                  y={by}
                  width={centerW - 20}
                  height={bh}
                  rx={2}
                  fill="var(--paper)"
                  stroke="var(--rule-strong)"
                  strokeWidth={0.75}
                />
                <text x={centerX + 18} y={by + 15} className="bp-part-label">
                  {truncate(m.node.label, 30)}
                </text>
                <text x={centerX + 18} y={by + 29} className="bp-part-role">
                  {truncate(m.cas ? `CAS ${m.cas}` : m.role ?? m.node.kind, 32)}
                </text>
              </g>
            );
          })
        ) : (
          <text x={centerX + centerW / 2} y={centerY + 110} textAnchor="middle" className="bp-part-role">
            Atomic / Leaf Graph Node
          </text>
        )}

        {/* Bottom Material Stack (when central box showed sub-assemblies) */}
        {parts.length > 0 && mats.length > 0 && (
          <g>
            <text x={24} y={278} className="bp-section-tag">
              MATERIALS & CHEMISTRY ({directCompositions.length})
            </text>
            {mats.slice(0, 4).map((m, idx) => {
              const bx = 24 + idx * 149;
              return (
                <g
                  key={`bm-${m.node.id}-${idx}`}
                  className="bp-clickable"
                  onClick={() => onNavigate(m.node.id)}
                >
                  <rect
                    x={bx}
                    y={286}
                    width={142}
                    height={40}
                    rx={2}
                    fill="var(--paper)"
                    stroke="var(--rule-strong)"
                    strokeWidth={0.75}
                  />
                  <text x={bx + 8} y={303} className="bp-part-label">
                    {truncate(m.node.label, 20)}
                  </text>
                  <text x={bx + 8} y={317} className="bp-part-role">
                    {truncate(m.cas ? `CAS ${m.cas}` : m.role ?? m.node.kind, 20)}
                  </text>
                </g>
              );
            })}
          </g>
        )}

        {/* Value-Chain Process Rail */}
        <g>
          <text x={24} y={352} className="bp-section-tag">
            VALUE CHAIN PROCESSES ({processes.length})
          </text>
          {procs.length > 0 ? (
            procs.map((p, idx) => {
              const stepW = Math.min(140, (W - 60) / Math.max(1, procs.length) - 10);
              const bx = 24 + idx * (stepW + 14);
              return (
                <g
                  key={p.id}
                  className="bp-clickable"
                  onClick={() => onNavigate(p.id)}
                >
                  {idx > 0 && (
                    <line
                      x1={bx - 12}
                      y1={382}
                      x2={bx - 2}
                      y2={382}
                      stroke="var(--ink-muted)"
                      strokeWidth={1}
                    />
                  )}
                  <rect
                    x={bx}
                    y={360}
                    width={stepW}
                    height={42}
                    rx={2}
                    fill="var(--paper-warm)"
                    stroke="var(--rule-strong)"
                    strokeWidth={0.75}
                  />
                  <text x={bx + 7} y={375} className="bp-port-tag">
                    {(p.stage ?? "process").toUpperCase()}
                  </text>
                  <text x={bx + 7} y={391} className="bp-part-label">
                    {truncate(p.label, Math.floor(stepW / 6.5))}
                  </text>
                </g>
              );
            })
          ) : (
            <text x={24} y={378} className="bp-part-role">
              Inspect product lines below for fabrication processes
            </text>
          )}
        </g>
      </svg>
    </div>
  );
}
