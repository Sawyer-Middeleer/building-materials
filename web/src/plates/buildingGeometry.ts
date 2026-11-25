import * as THREE from "three";
import {
  addInkMesh,
  BRICK_TINT,
  CONCRETE_OPC,
  createPartGroupFactory,
  GLASS_TINT,
  GRAVEL_TINT,
  GYPSUM_TINT,
  INK_LIGHT,
  INSUL_WOOL,
  MEMBRANE_WHITE,
  METAL_TINT,
  PAPER_FILL,
  VAPOR_YELLOW,
  WALL_SHEATH,
  WALL_STUD,
  type PlateBuildResult,
  type PlatePartSpec,
} from "./plateTypes";

/**
 * Architectural two-story corner cutaway showing core building zones:
 * Foundation & Vapor Barrier -> Exterior Wall Envelope -> Window & Flashing -> Interior Partitions -> Roof Membrane.
 */
export function buildBuildingCutaway(root: THREE.Group): PlateBuildResult {
  const { groups, makeGroup } = createPartGroupFactory(root);

  // Subtle architectural ground datum plate (non-pickable context)
  const ctxG = makeGroup("context");
  addInkMesh(ctxG, new THREE.BoxGeometry(3.2, 0.04, 2.7), PAPER_FILL, "context", {
    pos: [0, -1.04, 0],
    edgeColor: INK_LIGHT,
    pickable: false,
  });

  // --- 1. FOUNDATION CONCRETE & SUB-SLAB VAPOR BARRIER ---
  const foundG = makeGroup("foundation");
  // Crushed gravel bed
  addInkMesh(foundG, new THREE.BoxGeometry(2.52, 0.12, 2.02), GRAVEL_TINT, "foundation", {
    pos: [0, -0.96, 0],
    edgeColor: INK_LIGHT,
  });
  // Perimeter continuous concrete footing (clean non-overlapping L-joint)
  addInkMesh(foundG, new THREE.BoxGeometry(2.68, 0.22, 0.42), CONCRETE_OPC, "foundation", {
    pos: [0, -0.92, 0.86],
  });
  addInkMesh(foundG, new THREE.BoxGeometry(0.42, 0.22, 1.72), CONCRETE_OPC, "foundation", {
    pos: [1.13, -0.92, -0.21],
  });
  // 15-mil under-slab vapor barrier sheet
  addInkMesh(foundG, new THREE.BoxGeometry(2.38, 0.03, 1.88), VAPOR_YELLOW, "foundation", {
    pos: [-0.04, -0.88, -0.04],
  });
  // Cast-in-place slab-on-grade & stem wall
  addInkMesh(foundG, new THREE.BoxGeometry(2.44, 0.22, 1.94), CONCRETE_OPC, "foundation", {
    pos: [-0.02, -0.74, -0.02],
  });

  // --- 2. EXTERIOR WALL ENVELOPE (FRAMING + SHEATHING + CI + MASONRY) ---
  const wallG = makeGroup("wall");
  // Front wall (+Z face) split around window opening: left pier, right pier, spandrel below, header above
  addInkMesh(wallG, new THREE.BoxGeometry(0.68, 1.62, 0.24), BRICK_TINT, "wall", {
    pos: [-0.88, 0.18, 0.84],
  });
  addInkMesh(wallG, new THREE.BoxGeometry(0.86, 1.62, 0.24), BRICK_TINT, "wall", {
    pos: [0.76, 0.18, 0.84],
  });
  addInkMesh(wallG, new THREE.BoxGeometry(0.92, 0.44, 0.24), BRICK_TINT, "wall", {
    pos: [-0.08, -0.41, 0.84],
  });
  addInkMesh(wallG, new THREE.BoxGeometry(0.92, 0.34, 0.24), BRICK_TINT, "wall", {
    pos: [-0.08, 0.82, 0.84],
  });
  // Continuous insulation & sheathing backing visible in cutaway section on -X edge
  addInkMesh(wallG, new THREE.BoxGeometry(0.08, 1.62, 0.14), INSUL_WOOL, "wall", {
    pos: [-1.24, 0.18, 0.72],
  });
  addInkMesh(wallG, new THREE.BoxGeometry(0.08, 1.62, 0.12), WALL_SHEATH, "wall", {
    pos: [-1.24, 0.18, 0.6],
  });
  // Right return wall (+X face) stepped cutaway revealing layered framing + insulation + masonry
  addInkMesh(wallG, new THREE.BoxGeometry(0.14, 1.62, 1.88), BRICK_TINT, "wall", {
    pos: [1.14, 0.18, -0.02],
  });
  addInkMesh(wallG, new THREE.BoxGeometry(0.09, 1.56, 1.68), INSUL_WOOL, "wall", {
    pos: [1.02, 0.15, -0.08],
  });
  addInkMesh(wallG, new THREE.BoxGeometry(0.12, 1.54, 1.54), WALL_STUD, "wall", {
    pos: [0.91, 0.14, -0.12],
  });

  // --- 3. WINDOW & ROUGH-OPENING FLASHING ---
  const winG = makeGroup("window");
  // Perimeter frame
  addInkMesh(winG, new THREE.BoxGeometry(0.9, 0.08, 0.26), PAPER_FILL, "window", {
    pos: [-0.08, 0.61, 0.84],
  });
  addInkMesh(winG, new THREE.BoxGeometry(0.9, 0.09, 0.28), METAL_TINT, "window", {
    pos: [-0.08, -0.15, 0.84],
  });
  addInkMesh(winG, new THREE.BoxGeometry(0.08, 0.78, 0.26), PAPER_FILL, "window", {
    pos: [-0.49, 0.23, 0.84],
  });
  addInkMesh(winG, new THREE.BoxGeometry(0.08, 0.78, 0.26), PAPER_FILL, "window", {
    pos: [0.33, 0.23, 0.84],
  });
  // Dual-pane IGU
  addInkMesh(winG, new THREE.BoxGeometry(0.74, 0.68, 0.06), GLASS_TINT, "window", {
    pos: [-0.08, 0.23, 0.86],
    transparent: true,
    opacity: 0.68,
  });
  // Mullion bar
  addInkMesh(winG, new THREE.BoxGeometry(0.74, 0.045, 0.09), PAPER_FILL, "window", {
    pos: [-0.08, 0.24, 0.86],
  });

  // --- 4. INTERIOR GYPSUM PARTITIONS & FLOOR PLATE ---
  const intG = makeGroup("interior");
  // Mid-level interior floor deck
  addInkMesh(intG, new THREE.BoxGeometry(1.94, 0.1, 1.52), WALL_STUD, "interior", {
    pos: [-0.14, 0.14, -0.08],
  });
  // Upper-floor gypsum partition wall
  addInkMesh(intG, new THREE.BoxGeometry(0.11, 0.74, 1.38), GYPSUM_TINT, "interior", {
    pos: [-0.12, 0.56, -0.14],
  });
  // Lower-floor gypsum partition wall
  addInkMesh(intG, new THREE.BoxGeometry(1.42, 0.74, 0.11), GYPSUM_TINT, "interior", {
    pos: [0.12, -0.26, -0.18],
  });
  // Back interior lining wall (-Z cutaway)
  addInkMesh(intG, new THREE.BoxGeometry(1.94, 1.52, 0.1), GYPSUM_TINT, "interior", {
    pos: [-0.14, 0.16, -0.82],
  });

  // --- 5. LOW-SLOPE SINGLE-PLY ROOF & PARAPET ---
  const roofG = makeGroup("roof");
  // Structural roof deck + rigid roof insulation
  addInkMesh(roofG, new THREE.BoxGeometry(2.38, 0.14, 1.88), INSUL_WOOL, "roof", {
    pos: [-0.02, 1.04, -0.02],
  });
  // Single-ply membrane sheet
  addInkMesh(roofG, new THREE.BoxGeometry(2.34, 0.04, 1.84), MEMBRANE_WHITE, "roof", {
    pos: [-0.02, 1.13, -0.02],
  });
  // Front & right parapet walls with clean non-overlapping L-miter coping
  addInkMesh(roofG, new THREE.BoxGeometry(2.44, 0.22, 0.18), PAPER_FILL, "roof", {
    pos: [0.0, 1.12, 0.87],
  });
  addInkMesh(roofG, new THREE.BoxGeometry(0.18, 0.22, 1.74), PAPER_FILL, "roof", {
    pos: [1.13, 1.12, -0.09],
  });
  addInkMesh(roofG, new THREE.BoxGeometry(2.48, 0.04, 0.22), METAL_TINT, "roof", {
    pos: [0.0, 1.24, 0.87],
  });
  addInkMesh(roofG, new THREE.BoxGeometry(0.22, 0.04, 1.74), METAL_TINT, "roof", {
    pos: [1.13, 1.24, -0.11],
  });

  // Ordered left-to-right in default axonometric projection (5.4, 3.6, 6.2)
  const specs: PlatePartSpec[] = [
    {
      id: "window",
      label: "Window & Opening",
      nodeId: "envelope.openings.window",
      basePos: [0, 0, 0],
      explodeVec: [-0.12, 0.04, 0.72],
      anchorLocal: [-0.28, 0.62, 0.96],
    },
    {
      id: "interior",
      label: "Interior Gypsum",
      nodeId: "interiors.walls.gypsum-board",
      basePos: [0, 0, 0],
      explodeVec: [-0.62, 0.04, -0.45],
      anchorLocal: [-0.95, 0.48, -0.78],
    },
    {
      id: "roof",
      label: "Roof Membrane",
      nodeId: "envelope.roofing.membrane",
      basePos: [0, 0, 0],
      explodeVec: [0, 0.68, 0],
      anchorLocal: [0.15, 1.16, 0.05],
    },
    {
      id: "foundation",
      label: "Foundation & Slab",
      nodeId: "substructure.foundations.concrete",
      basePos: [0, 0, 0],
      explodeVec: [0, -0.58, 0],
      anchorLocal: [1.12, -0.82, 0.94],
    },
    {
      id: "wall",
      label: "Wall Envelope",
      nodeId: "envelope.walls",
      basePos: [0, 0, 0],
      explodeVec: [0.58, 0.02, 0.34],
      anchorLocal: [1.16, 0.45, -0.35],
    },
  ];

  return { groups, specs };
}
