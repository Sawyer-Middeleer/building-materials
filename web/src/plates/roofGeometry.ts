import * as THREE from "three";
import {
  addInkMesh,
  createPartGroupFactory,
  extrudeProfile,
  INK_LIGHT,
  INSUL_WOOL,
  MEMBRANE_DARK,
  MEMBRANE_WHITE,
  METAL_TINT,
  PAPER_FILL,
  WALL_SHEATH,
  type MaterialArchetype,
  type PlateBuildResult,
  type PlatePartSpec,
} from "./plateTypes";

/**
 * Low-slope single-ply roofing & parapet wall corner section:
 * Structural Deck -> Tapered Roof Insulation & Cover Board -> Single-Ply TPO/EPDM Membrane -> Parapet WRB & Coping.
 */
export function buildRoofAssembly(
  root: THREE.Group,
  archetype: MaterialArchetype = "tpo-white"
): PlateBuildResult {
  const { groups, makeGroup } = createPartGroupFactory(root);

  const isEpdm = archetype === "epdm-black";
  const membraneColor = isEpdm ? MEMBRANE_DARK : MEMBRANE_WHITE;

  // --- 1. STRUCTURAL CORRUGATED STEEL ROOF DECK ---
  const deckG = makeGroup("deck");
  addInkMesh(deckG, new THREE.BoxGeometry(2.15, 0.1, 1.85), METAL_TINT, "deck", {
    pos: [-0.08, -0.62, 0.08],
  });
  // Structural deck flutes
  for (let i = -3; i <= 3; i++) {
    addInkMesh(deckG, new THREE.BoxGeometry(0.14, 0.08, 1.85), METAL_TINT, "deck", {
      pos: [-0.08 + i * 0.28, -0.53, 0.08],
      edgeColor: INK_LIGHT,
    });
  }
  // Parapet framing stub on +X / -Z corner
  addInkMesh(deckG, new THREE.BoxGeometry(0.28, 1.38, 1.85), WALL_SHEATH, "deck", {
    pos: [1.08, 0.02, 0.08],
    edgeColor: INK_LIGHT,
  });

  // --- 2. TAPERED RIGID ROOF INSULATION & COVER BOARD ---
  const insulG = makeGroup("insulation");
  // Tapered polyiso/mineral-wool wedge sloping toward roof drain (-X)
  const taperGeo = extrudeProfile(
    [
      [-1.08, 0.0],
      [0.92, 0.0],
      [0.92, 0.42],
      [-1.08, 0.24],
    ],
    1.76
  );
  addInkMesh(insulG, taperGeo, INSUL_WOOL, "insulation", {
    pos: [-0.02, -0.45, -0.8],
  });
  // 1/2-in high-density gypsum cover board
  const coverGeo = extrudeProfile(
    [
      [-1.08, 0.24],
      [0.92, 0.42],
      [0.92, 0.48],
      [-1.08, 0.3],
    ],
    1.76
  );
  addInkMesh(insulG, coverGeo, PAPER_FILL, "insulation", {
    pos: [-0.02, -0.45, -0.8],
    edgeColor: INK_LIGHT,
  });
  // Angled 45-degree cant strip at parapet transition
  const cantGeo = extrudeProfile(
    [
      [0.72, 0.48],
      [0.92, 0.48],
      [0.92, 0.68],
    ],
    1.76
  );
  addInkMesh(insulG, cantGeo, INSUL_WOOL, "insulation", {
    pos: [-0.02, -0.45, -0.8],
    edgeColor: INK_LIGHT,
  });

  // --- 3. 60-MIL SINGLE-PLY ROOFING MEMBRANE (TPO OR EPDM) ---
  // Terminates cleanly under the parapet coping cap (zero interpenetration)
  const memG = makeGroup("membrane");
  const sheetGeo = extrudeProfile(
    [
      [-1.08, 0.31],
      [0.72, 0.48],
      [0.91, 0.67],
      [0.91, 1.03],
      [0.95, 1.03],
      [0.95, 0.65],
      [0.74, 0.44],
      [-1.08, 0.27],
    ],
    1.78
  );
  addInkMesh(memG, sheetGeo, membraneColor, "membrane", {
    pos: [-0.02, -0.43, -0.81],
  });
  // Longitudinal hot-air welded lap seam (TPO) or tape splice seam (EPDM)
  addInkMesh(
    memG,
    new THREE.BoxGeometry(1.76, 0.024, 0.08),
    isEpdm ? 0x302e2b : METAL_TINT,
    "membrane",
    { pos: [-0.2, -0.04, 0.14], rot: [0, 0, 0.09] }
  );

  // --- 4. PARAPET EXTERIOR WRB TIE-IN & METAL COPING ---
  const paraG = makeGroup("parapet-wrb");
  // Exterior parapet WRB membrane lapped under metal coping
  addInkMesh(paraG, new THREE.BoxGeometry(0.035, 1.36, 1.84), PAPER_FILL, "parapet-wrb", {
    pos: [1.24, 0.02, 0.08],
  });
  // Snap-on aluminum parapet coping cap sitting cleanly ABOVE membrane turn-up
  const copingGeo = extrudeProfile(
    [
      [0.86, 1.05],
      [0.86, 1.19],
      [1.28, 1.25],
      [1.28, 1.07],
      [1.24, 1.07],
      [1.24, 1.21],
      [0.9, 1.15],
      [0.9, 1.05],
    ],
    1.88
  );
  addInkMesh(paraG, copingGeo, METAL_TINT, "parapet-wrb", {
    pos: [0.0, -0.42, -0.86],
  });

  const specs: PlatePartSpec[] = [
    {
      id: "deck",
      label: "Structural Deck",
      nodeId: "envelope.walls.steel-framing",
      basePos: [0, 0, 0],
      explodeVec: [0, -0.52, 0],
      anchorLocal: [-0.95, -0.56, 0.6],
    },
    {
      id: "insulation",
      label: "Tapered Insulation",
      nodeId: "envelope.walls.continuous-insulation",
      basePos: [0, 0, 0],
      explodeVec: [0, 0.06, 0],
      anchorLocal: [-0.45, -0.25, 0.96],
    },
    {
      id: "membrane",
      label: isEpdm ? "60-Mil EPDM" : "60-Mil TPO",
      nodeId: "envelope.roofing.membrane",
      basePos: [0, 0, 0],
      explodeVec: [0, 0.56, 0],
      anchorLocal: [0.15, 0.04, -0.1],
    },
    {
      id: "parapet-wrb",
      label: "Parapet & WRB",
      nodeId: "envelope.walls.wrb",
      basePos: [0, 0, 0],
      explodeVec: [0.56, 0.34, 0],
      anchorLocal: [1.14, 0.82, -0.15],
    },
  ];

  return { groups, specs };
}
