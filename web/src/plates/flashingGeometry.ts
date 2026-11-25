import * as THREE from "three";
import {
  addInkMesh,
  createPartGroupFactory,
  DARK_SEAL,
  extrudeProfile,
  FLASH_STPE,
  INK_LIGHT,
  METAL_TINT,
  PAPER_FILL,
  WALL_SHEATH,
  WALL_STUD,
  ZIP_GREEN,
  type MaterialArchetype,
  type PlateBuildResult,
  type PlatePartSpec,
} from "./plateTypes";

/**
 * Rough-opening perimeter flashing cutaway:
 * Sill pan dam & flexible sill wrap, shingled jamb flashing, and head tape + metal drip cap.
 */
export function buildFlashingAssembly(
  root: THREE.Group,
  archetype: MaterialArchetype = "generic"
): PlateBuildResult {
  const { groups, makeGroup } = createPartGroupFactory(root);

  const isFluid = archetype === "fluid-stpe";
  const isAcrylic = archetype === "acrylic-tape";
  const membraneColor = isFluid ? FLASH_STPE : isAcrylic ? DARK_SEAL : PAPER_FILL;
  const sheathingColor = isAcrylic ? ZIP_GREEN : WALL_SHEATH;

  // --- ROUGH-OPENING FRAMING & SHEATHING CONTEXT (non-pickable) ---
  const ctxG = makeGroup("context");
  // Rough sill framing plate
  addInkMesh(ctxG, new THREE.BoxGeometry(2.1, 0.22, 0.72), WALL_STUD, "context", {
    pos: [0, -0.96, -0.1],
    edgeColor: INK_LIGHT,
    pickable: false,
  });
  // Left & right jack/king studs
  addInkMesh(ctxG, new THREE.BoxGeometry(0.24, 1.98, 0.72), WALL_STUD, "context", {
    pos: [-0.93, 0.14, -0.1],
    edgeColor: INK_LIGHT,
    pickable: false,
  });
  addInkMesh(ctxG, new THREE.BoxGeometry(0.24, 1.98, 0.72), WALL_STUD, "context", {
    pos: [0.93, 0.14, -0.1],
    edgeColor: INK_LIGHT,
    pickable: false,
  });
  // Header beam
  addInkMesh(ctxG, new THREE.BoxGeometry(2.1, 0.28, 0.72), WALL_STUD, "context", {
    pos: [0, 1.0, -0.1],
    edgeColor: INK_LIGHT,
    pickable: false,
  });
  // Exterior structural sheathing surround
  addInkMesh(ctxG, new THREE.BoxGeometry(0.38, 2.34, 0.1), sheathingColor, "context", {
    pos: [-0.99, 0.05, 0.31],
    edgeColor: INK_LIGHT,
    pickable: false,
  });
  addInkMesh(ctxG, new THREE.BoxGeometry(0.38, 2.34, 0.1), sheathingColor, "context", {
    pos: [0.99, 0.05, 0.31],
    edgeColor: INK_LIGHT,
    pickable: false,
  });
  addInkMesh(ctxG, new THREE.BoxGeometry(1.62, 0.38, 0.1), sheathingColor, "context", {
    pos: [0, -0.94, 0.31],
    edgeColor: INK_LIGHT,
    pickable: false,
  });
  addInkMesh(ctxG, new THREE.BoxGeometry(1.62, 0.38, 0.1), sheathingColor, "context", {
    pos: [0, 1.04, 0.31],
    edgeColor: INK_LIGHT,
    pickable: false,
  });

  // --- 1. SILL PAN FLASHING (BACK DAM + SLOPED SILL WRAP + CORNER FLARES) ---
  const sillG = makeGroup("sill-pan");
  const sillPanGeo = extrudeProfile(
    [
      [-0.45, 0.0],
      [0.37, 0.0],
      [0.37, -0.26],
      [0.33, -0.26],
      [0.33, -0.04],
      [-0.41, -0.04],
      [-0.41, 0.12],
      [-0.45, 0.12],
    ],
    1.62
  );
  sillPanGeo.rotateY(Math.PI / 2);
  addInkMesh(sillG, sillPanGeo, membraneColor, "sill-pan", { pos: [-0.81, -0.82, 0.02] });

  // Turned-up end dams along lower jambs (creped flare for FlexWrap / troweled fillet for FastFlash)
  const flareHeight = isFluid ? 0.32 : 0.28;
  addInkMesh(sillG, new THREE.BoxGeometry(0.035, flareHeight, 0.72), membraneColor, "sill-pan", {
    pos: [-0.79, -0.82 + flareHeight / 2, -0.03],
  });
  addInkMesh(sillG, new THREE.BoxGeometry(0.035, flareHeight, 0.72), membraneColor, "sill-pan", {
    pos: [0.79, -0.82 + flareHeight / 2, -0.03],
  });
  // Exterior corner skirt wrap seated cleanly flush with sill bottom flange
  addInkMesh(sillG, new THREE.BoxGeometry(0.18, 0.18, 0.03), membraneColor, "sill-pan", {
    pos: [-0.88, -0.94, 0.38],
  });
  addInkMesh(sillG, new THREE.BoxGeometry(0.18, 0.18, 0.03), membraneColor, "sill-pan", {
    pos: [0.88, -0.94, 0.38],
  });

  // --- 2. JAMB FLASHING STRIPS (SHINGLED OVER SILL SKIRT) ---
  const jambG = makeGroup("jamb-flashing");
  const jambColor = isFluid ? FLASH_STPE : isAcrylic ? DARK_SEAL : METAL_TINT;
  // Left jamb return + exterior flange strip
  addInkMesh(jambG, new THREE.BoxGeometry(0.24, 1.78, 0.03), jambColor, "jamb-flashing", {
    pos: [-0.92, 0.08, 0.415],
  });
  addInkMesh(jambG, new THREE.BoxGeometry(0.03, 1.66, 0.42), jambColor, "jamb-flashing", {
    pos: [-0.78, 0.08, 0.19],
  });
  // Right jamb return + exterior flange strip
  addInkMesh(jambG, new THREE.BoxGeometry(0.24, 1.78, 0.03), jambColor, "jamb-flashing", {
    pos: [0.92, 0.08, 0.415],
  });
  addInkMesh(jambG, new THREE.BoxGeometry(0.03, 1.66, 0.42), jambColor, "jamb-flashing", {
    pos: [0.78, 0.08, 0.19],
  });

  // --- 3. HEAD FLASHING & RIGID DRIP CAP (SHINGLED OVER JAMBS) ---
  const headG = makeGroup("head-flashing");
  // Self-adhered head flashing membrane across header sheathing
  addInkMesh(headG, new THREE.BoxGeometry(2.14, 0.26, 0.032), membraneColor, "head-flashing", {
    pos: [0, 0.99, 0.45],
  });
  // Rigid metal Z-profile head drip cap with downward hemmed drip edge
  const dripGeo = extrudeProfile(
    [
      [0.0, 0.16],
      [0.03, 0.16],
      [0.03, 0.02],
      [0.18, -0.02],
      [0.18, -0.08],
      [0.15, -0.08],
      [0.15, -0.04],
      [0.0, 0.0],
    ],
    1.76
  );
  dripGeo.rotateY(Math.PI / 2);
  addInkMesh(headG, dripGeo, METAL_TINT, "head-flashing", { pos: [-0.88, 0.87, 0.37] });

  const specs: PlatePartSpec[] = [
    {
      id: "jamb-flashing",
      label: "Jamb Flashing",
      nodeId: "envelope.openings.flashing.jamb-flashing",
      basePos: [0, 0, 0],
      explodeVec: [-0.46, 0.04, 0.28],
      anchorLocal: [-0.92, 0.72, 0.43],
    },
    {
      id: "head-flashing",
      label: "Head Drip & Flashing",
      nodeId: "envelope.openings.flashing.head-flashing",
      basePos: [0, 0, 0],
      explodeVec: [0, 0.42, 0.72],
      anchorLocal: [0.0, 1.08, 0.47],
    },
    {
      id: "sill-pan",
      label: "Sill Pan Flashing",
      nodeId: "envelope.openings.flashing.sill-pan",
      basePos: [0, 0, 0],
      explodeVec: [0, -0.22, 0.78],
      anchorLocal: [0.35, -0.86, 0.4],
    },
  ];

  return { groups, specs };
}
