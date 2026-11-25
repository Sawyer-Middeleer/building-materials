export type LocatorZone =
  | "building"
  | "roof"
  | "wall"
  | "opening"
  | "interior"
  | "foundation"
  | "window-glass";

interface LocatorDiagramProps {
  zone: LocatorZone;
  caption?: string;
}

const ZONE_COORDS: Record<Exclude<LocatorZone, "building" | "window-glass">, [number, number]> = {
  roof: [74, 15.5],
  wall: [126, 27],
  opening: [22, 26.5],
  interior: [68, 28],
  foundation: [74, 65.5],
};

export function LocatorDiagram({ zone, caption }: LocatorDiagramProps) {
  if (zone === "window-glass") {
    return (
      <div className="locator-svg-wrap" title={caption}>
        <svg width="116" height="84" viewBox="0 0 116 84" fill="none" aria-label="Window section locator">
          <path
            d="M20 12 L52 4 L52 62 L20 70 Z"
            stroke="#181715"
            strokeWidth="1.2"
            fill="#ebe6da"
          />
          <path
            d="M20 70 L52 62 L94 74 L62 82 Z"
            stroke="#181715"
            strokeWidth="1.2"
            fill="#f5f2ea"
          />
          <line x1="36" y1="16" x2="36" y2="66" stroke="#181715" strokeWidth="0.9" />
          <line x1="42" y1="14" x2="42" y2="64" stroke="#181715" strokeWidth="0.9" />
          <path d="M52 16 L88 26 L88 70 L52 60" stroke="#181715" strokeWidth="0.9" />
          <circle cx="66" cy="36" r="10" stroke="#c93d24" strokeWidth="1.6" fill="rgba(201,61,36,0.10)" />
          <circle cx="66" cy="36" r="2.2" fill="#c93d24" />
        </svg>
      </div>
    );
  }

  const target = zone === "building" ? null : ZONE_COORDS[zone];

  return (
    <div className="locator-svg-wrap" title={caption}>
      <svg width="210" height="78" viewBox="0 0 210 78" fill="none" aria-label="Building section locator">
        {/* Ground datum line */}
        <line x1="2" y1="64" x2="208" y2="64" stroke="#181715" strokeWidth="1.2" />
        {/* Below-grade concrete slab & strip footings */}
        <path
          d="M17 64 L17 72 L30 72 L30 68 L166 68 L166 72 L179 72 L179 64"
          stroke={zone === "foundation" ? "#c93d24" : "#78736a"}
          strokeWidth={zone === "foundation" ? "1.4" : "1"}
          fill={zone === "foundation" ? "rgba(201,61,36,0.10)" : "#ebe6da"}
        />
        {/* Main two-story section silhouette */}
        <path
          d="M22 64 L22 14 L126 14 L126 38 L174 38 L174 64"
          stroke={zone === "building" ? "#c93d24" : "#181715"}
          strokeWidth="1.5"
          fill="#f7f4ed"
        />
        {/* Floor slab */}
        <rect x="22" y="38" width="104" height="4" fill="#181715" />
        {/* Roof slab */}
        <rect
          x="22"
          y="14"
          width="104"
          height="3.5"
          fill={zone === "roof" ? "#c93d24" : "#181715"}
        />
        {/* Interior partitions & stair */}
        <line
          x1="68"
          y1="17"
          x2="68"
          y2="38"
          stroke={zone === "interior" ? "#c93d24" : "#181715"}
          strokeWidth={zone === "interior" ? "1.6" : "1"}
        />
        <line x1="94" y1="42" x2="94" y2="64" stroke="#181715" strokeWidth="1" />
        <path d="M98 46 H112 M98 50 H112 M98 54 H112 M98 58 H112" stroke="#78736a" strokeWidth="0.8" />
        {/* Window opening on upper-left envelope */}
        <rect
          x="20"
          y="21"
          width="5"
          height="11"
          fill="#f5f2ea"
          stroke={zone === "opening" ? "#c93d24" : "#181715"}
          strokeWidth="1.2"
        />
        {/* Surgical vermilion target locator */}
        {target && (
          <>
            <circle
              cx={target[0]}
              cy={target[1]}
              r="8.5"
              stroke="#c93d24"
              strokeWidth="1.3"
              fill="rgba(201,61,36,0.12)"
            />
            <circle cx={target[0]} cy={target[1]} r="2.8" fill="#c93d24" />
          </>
        )}
      </svg>
    </div>
  );
}
