import * as THREE from "three";
import {
  addInkMesh,
  CONCRETE_OPC,
  CONCRETE_SCM,
  createPartGroupFactory,
  DARK_SEAL,
  GRAVEL_TINT,
  INK_LIGHT,
  METAL_TINT,
  VAPOR_YELLOW,
  WALL_STUD,
  type MaterialArchetype,
  type PlateBuildResult,
  type PlatePartSpec,
} from "./plateTypes";

/**
 * Cast-in-place foundation footing, slab-on-grade & 15-mil under-slab vapor barrier cutaway:
 * Compacted Granular Fill -> 15-Mil Polyolefin Vapor Barrier -> 4,000 psi Concrete Footing & Slab -> Sill Plate Framing Bearing.
 */
export function buildFoundationAssembly(
  root: THREE.Group,
  archetype: MaterialArchetype = "opc-concrete"
): PlateBuildResult {
  const { groups, makeGroup } = createPartGroupFactory(root);

  const concreteColor = archetype === "scm-concrete" ? CONCRETE_SCM : CONCRETE_OPC;

  // --- 1. COMPACTED GRANULAR FILL / CAPILLARY BREAK ---
  const gravG = makeGroup("granular-fill");
  addInkMesh(gravG, new THREE.BoxGeometry(2.48, 0.24, 1.94), GRAVEL_TINT, "granular-fill", {
    pos: [0.02, -0.94, 0.0],
    edgeColor: INK_LIGHT,
  });

  // --- 2. 15-MIL POLYOLEFIN UNDER-SLAB VAPOR BARRIER (STEGO WRAP) ---
  const vapG = makeGroup("vapor-barrier");
  // Main horizontal sub-slab barrier sheet
  addInkMesh(vapG, new THREE.BoxGeometry(1.94, 0.032, 1.88), VAPOR_YELLOW, "vapor-barrier", {
    pos: [-0.24, -0.34, 0.0],
  });
  // Turned-up vertical seal skirt offset cleanly from interior stem-wall face
  addInkMesh(vapG, new THREE.BoxGeometry(0.028, 0.36, 1.84), VAPOR_YELLOW, "vapor-barrier", {
    pos: [0.71, -0.17, 0.0],
  });
  // 6-inch overlapped seam with Stego Red/Charcoal seam tape
  addInkMesh(vapG, new THREE.BoxGeometry(1.94, 0.018, 0.14), DARK_SEAL, "vapor-barrier", {
    pos: [-0.24, -0.316, 0.28],
    edgeColor: INK_LIGHT,
  });

  // --- 3. 4,000 PSI CAST-IN-PLACE CONCRETE FOOTING, STEM WALL & SLAB ---
  const concG = makeGroup("concrete-slab");
  // Continuous strip footing below frost line
  addInkMesh(concG, new THREE.BoxGeometry(0.76, 0.34, 1.92), concreteColor, "concrete-slab", {
    pos: [0.92, -0.66, 0.0],
  });
  // Poured concrete stem wall
  addInkMesh(concG, new THREE.BoxGeometry(0.36, 0.86, 1.9), concreteColor, "concrete-slab", {
    pos: [0.92, -0.06, 0.0],
  });
  // 4-inch interior slab-on-grade
  addInkMesh(concG, new THREE.BoxGeometry(1.9, 0.24, 1.84), concreteColor, "concrete-slab", {
    pos: [-0.25, -0.14, 0.0],
  });
  // Reinforcing steel rebar bars protruding slightly at cutaway face (+Z)
  for (const rx of [-0.9, -0.45, 0.0, 0.45]) {
    const bar = new THREE.CylinderGeometry(0.022, 0.022, 1.98, 8);
    bar.rotateX(Math.PI / 2);
    addInkMesh(concG, bar, METAL_TINT, "concrete-slab", {
      pos: [rx, -0.14, 0.04],
      edgeColor: INK_LIGHT,
    });
  }
  for (const fx of [0.72, 1.12]) {
    const fbar = new THREE.CylinderGeometry(0.026, 0.026, 2.02, 8);
    fbar.rotateX(Math.PI / 2);
    addInkMesh(concG, fbar, METAL_TINT, "concrete-slab", {
      pos: [fx, -0.66, 0.04],
      edgeColor: INK_LIGHT,
    });
  }

  // --- 4. SILL PLATE & WALL FRAMING BEARING INTERFACE ---
  const sillG = makeGroup("sill-framing");
  // Capillary sill gasket
  addInkMesh(sillG, new THREE.BoxGeometry(0.34, 0.03, 1.86), DARK_SEAL, "sill-framing", {
    pos: [0.92, 0.385, 0.0],
  });
  // Pressure-treated bottom sill plate
  addInkMesh(sillG, new THREE.BoxGeometry(0.34, 0.11, 1.86), WALL_STUD, "sill-framing", {
    pos: [0.92, 0.455, 0.0],
  });
  // Anchor bolts + nuts
  for (const bz of [-0.52, 0.52]) {
    addInkMesh(sillG, new THREE.CylinderGeometry(0.024, 0.024, 0.22, 8), METAL_TINT, "sill-framing", {
      pos: [0.92, 0.48, bz],
    });
  }
  // Wall stud stubs rising from sill plate
  for (const sz of [-0.66, 0.0, 0.66]) {
    addInkMesh(sillG, new THREE.BoxGeometry(0.32, 0.58, 0.11), WALL_STUD, "sill-framing", {
      pos: [0.92, 0.8, sz],
    });
  }

  const specs: PlatePartSpec[] = [
    {
      id: "vapor-barrier",
      label: "15-Mil Vapor Barrier",
      nodeId: "product.stego.stego-wrap-15mil",
      basePos: [0, 0, 0],
      explodeVec: [-0.26, -0.34, 0.28],
      anchorLocal: [-0.95, -0.34, 0.65],
    },
    {
      id: "granular-fill",
      label: "Granular Capillary Base",
      nodeId: "substructure.foundations.concrete",
      basePos: [0, 0, 0],
      explodeVec: [0, -0.64, 0],
      anchorLocal: [-0.25, -0.92, 0.82],
    },
    {
      id: "concrete-slab",
      label: archetype === "scm-concrete" ? "50% SCM Concrete" : "4,000 psi Concrete",
      nodeId: "substructure.foundations.concrete",
      basePos: [0, 0, 0],
      explodeVec: [0, 0.16, 0],
      anchorLocal: [0.22, 0.0, 0.3],
    },
    {
      id: "sill-framing",
      label: "Framing Bearing",
      nodeId: "envelope.walls.wood-framing",
      basePos: [0, 0, 0],
      explodeVec: [0.28, 0.58, 0],
      anchorLocal: [0.92, 1.06, 0.0],
    },
  ];

  return { groups, specs };
}
