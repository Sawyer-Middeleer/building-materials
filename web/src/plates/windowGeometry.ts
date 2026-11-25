import * as THREE from "three";
import {
  addInkMesh,
  COATING_TINT,
  DARK_SEAL,
  extrudeProfile,
  GLASS_TINT,
  INK_LIGHT,
  METAL_TINT,
  PAPER_FILL,
  WALL_SHEATH,
  WALL_STUD,
  type MaterialArchetype,
  type PlatePartSpec,
} from "./plateTypes";

const ARCHETYPE_PALETTE: Record<
  string,
  { frame: number; sash: number; fin: number; thermalBreak?: number }
> = {
  generic: { frame: 0xeae3d6, sash: 0xf2ede3, fin: 0xeae3d6 },
  fibrex: { frame: 0x7b6b5d, sash: 0x918071, fin: 0xe5dfd3 },
  "clad-wood": { frame: 0xf4f3ee, sash: 0xdfb982, fin: 0xf4f3ee },
  aluminum: { frame: 0xc5ccd1, sash: 0xd0d6da, fin: 0xb8c0c6, thermalBreak: 0x2d2b28 },
};

export function buildWindowAssembly(
  root: THREE.Group,
  archetype: MaterialArchetype = "generic"
): {
  groups: Map<string, THREE.Group>;
  specs: PlatePartSpec[];
} {
  const pal = ARCHETYPE_PALETTE[archetype] ?? ARCHETYPE_PALETTE.generic;
  const groups = new Map<string, THREE.Group>();
  const makeGroup = (id: string) => {
    const g = new THREE.Group();
    g.userData = { partId: id };
    root.add(g);
    groups.set(id, g);
    return g;
  };

  // --- WALL ROUGH-OPENING CUTAWAY (architectural context, non-pickable) ---
  const wallG = makeGroup("wall");
  addInkMesh(wallG, new THREE.BoxGeometry(2.55, 0.24, 1.02), WALL_STUD, "wall", {
    pos: [0.06, -1.24, -0.04],
    edgeColor: INK_LIGHT,
  });
  addInkMesh(wallG, new THREE.BoxGeometry(0.28, 2.38, 1.02), WALL_STUD, "wall", {
    pos: [1.2, -0.05, -0.04],
    edgeColor: INK_LIGHT,
  });
  addInkMesh(wallG, new THREE.BoxGeometry(0.32, 2.52, 0.14), WALL_SHEATH, "wall", {
    pos: [1.22, -0.05, 0.54],
    edgeColor: INK_LIGHT,
  });
  const panGeo = extrudeProfile(
    [
      [-0.48, 0.0],
      [0.46, 0.0],
      [0.46, -0.09],
      [0.42, -0.09],
      [0.42, -0.03],
      [-0.45, -0.03],
      [-0.45, 0.08],
      [-0.48, 0.08],
    ],
    2.24
  );
  panGeo.rotateY(Math.PI / 2);
  addInkMesh(wallG, panGeo, METAL_TINT, "wall", {
    pos: [-1.14, -1.09, 0.0],
    edgeColor: INK_LIGHT,
  });
  addInkMesh(wallG, new THREE.BoxGeometry(0.1, 2.36, 0.16), PAPER_FILL, "wall", {
    pos: [1.04, -0.05, -0.6],
    edgeColor: INK_LIGHT,
  });

  // --- 1. PERIMETER FRAME ---
  const frameG = makeGroup("frame");
  const jambProfile = extrudeProfile(
    [
      [-0.42, 0.0],
      [0.36, 0.0],
      [0.36, 0.18],
      [0.14, 0.18],
      [0.14, 0.25],
      [-0.12, 0.25],
      [-0.12, 0.16],
      [-0.36, 0.16],
      [-0.36, 0.22],
      [-0.42, 0.22],
    ],
    2.18
  );
  jambProfile.rotateX(-Math.PI / 2);
  jambProfile.rotateY(Math.PI / 2);
  addInkMesh(frameG, jambProfile, pal.frame, "frame", { pos: [-1.05, -1.06, 0.0] });

  const rightJamb = extrudeProfile(
    [
      [-0.42, 0.0],
      [0.36, 0.0],
      [0.36, 0.16],
      [0.12, 0.16],
      [0.12, 0.22],
      [-0.14, 0.22],
      [-0.14, 0.14],
      [-0.42, 0.14],
    ],
    2.18
  );
  rightJamb.rotateX(-Math.PI / 2);
  rightJamb.rotateY(-Math.PI / 2);
  addInkMesh(frameG, rightJamb, pal.frame, "frame", { pos: [1.02, -1.06, 0.0] });

  const sillProfile = extrudeProfile(
    [
      [-0.44, -0.04],
      [0.38, -0.04],
      [0.38, 0.2],
      [0.12, 0.2],
      [0.12, 0.13],
      [-0.14, 0.11],
      [-0.44, 0.06],
    ],
    2.07
  );
  sillProfile.rotateY(Math.PI / 2);
  addInkMesh(frameG, sillProfile, pal.frame, "frame", { pos: [-1.05, -1.04, 0.0] });

  if (pal.thermalBreak !== undefined) {
    addInkMesh(frameG, new THREE.BoxGeometry(0.16, 2.18, 0.09), pal.thermalBreak, "frame", {
      pos: [-0.95, 0.03, 0.02],
    });
    addInkMesh(frameG, new THREE.BoxGeometry(2.07, 0.14, 0.09), pal.thermalBreak, "frame", {
      pos: [-0.015, -0.97, 0.02],
    });
  }

  addInkMesh(frameG, new THREE.BoxGeometry(0.11, 2.34, 0.03), pal.fin, "frame", {
    pos: [-1.1, 0.02, 0.42],
  });
  addInkMesh(frameG, new THREE.BoxGeometry(2.26, 0.11, 0.03), pal.fin, "frame", {
    pos: [-0.02, -1.11, 0.42],
  });

  // --- 2. OPERABLE SASH ---
  const sashG = makeGroup("sash");
  const sashStile = extrudeProfile(
    [
      [-0.2, 0.0],
      [0.22, 0.0],
      [0.22, 0.15],
      [0.1, 0.15],
      [0.1, 0.08],
      [-0.11, 0.08],
      [-0.11, 0.16],
      [-0.2, 0.16],
    ],
    1.84
  );
  sashStile.rotateX(-Math.PI / 2);
  sashStile.rotateY(Math.PI / 2);
  addInkMesh(sashG, sashStile, pal.sash, "sash", { pos: [-0.82, -0.84, 0.04] });

  const sashRight = extrudeProfile(
    [
      [-0.2, 0.0],
      [0.22, 0.0],
      [0.22, 0.15],
      [0.1, 0.15],
      [0.1, 0.08],
      [-0.11, 0.08],
      [-0.11, 0.16],
      [-0.2, 0.16],
    ],
    1.84
  );
  sashRight.rotateX(-Math.PI / 2);
  sashRight.rotateY(-Math.PI / 2);
  addInkMesh(sashG, sashRight, pal.sash, "sash", { pos: [0.8, -0.84, 0.04] });

  const sashRail = extrudeProfile(
    [
      [-0.2, 0.0],
      [0.22, 0.0],
      [0.22, 0.16],
      [0.09, 0.16],
      [0.09, 0.09],
      [-0.11, 0.09],
      [-0.11, 0.17],
      [-0.2, 0.17],
    ],
    1.62
  );
  sashRail.rotateY(Math.PI / 2);
  addInkMesh(sashG, sashRail, pal.sash, "sash", { pos: [-0.82, -0.84, 0.04] });

  addInkMesh(sashG, new THREE.BoxGeometry(1.42, 0.055, 0.045), pal.sash, "sash", {
    pos: [-0.01, -0.68, -0.15],
  });

  // --- 3. COATED OUTER GLASS PANE ---
  const outerG = makeGroup("outer-pane");
  addInkMesh(outerG, new THREE.BoxGeometry(1.42, 1.68, 0.036), GLASS_TINT, "outer-pane", {
    pos: [-0.01, 0.12, 0.125],
    transparent: true,
    opacity: 0.62,
  });
  addInkMesh(outerG, new THREE.BoxGeometry(1.38, 1.64, 0.008), COATING_TINT, "outer-pane", {
    pos: [-0.01, 0.12, 0.102],
    transparent: true,
    opacity: 0.45,
    edgeColor: INK_LIGHT,
  });

  // --- 4. WARM-EDGE STAINLESS SPACER BAR + DUAL PERIMETER SEAL ---
  const spacerG = makeGroup("spacer");
  addInkMesh(spacerG, new THREE.BoxGeometry(0.048, 1.64, 0.13), METAL_TINT, "spacer", {
    pos: [-0.69, 0.12, 0.02],
  });
  addInkMesh(spacerG, new THREE.BoxGeometry(1.42, 0.048, 0.13), METAL_TINT, "spacer", {
    pos: [-0.01, -0.69, 0.02],
  });
  addInkMesh(spacerG, new THREE.BoxGeometry(0.048, 1.64, 0.13), METAL_TINT, "spacer", {
    pos: [0.67, 0.12, 0.02],
  });
  addInkMesh(spacerG, new THREE.BoxGeometry(1.46, 0.032, 0.155), DARK_SEAL, "spacer", {
    pos: [-0.01, -0.73, 0.02],
  });
  addInkMesh(spacerG, new THREE.BoxGeometry(0.032, 1.68, 0.155), DARK_SEAL, "spacer", {
    pos: [-0.73, 0.12, 0.02],
  });

  // --- 5. CLEAR INNER GLASS PANE ---
  const innerG = makeGroup("inner-pane");
  addInkMesh(innerG, new THREE.BoxGeometry(1.42, 1.68, 0.036), GLASS_TINT, "inner-pane", {
    pos: [-0.01, 0.12, -0.085],
    transparent: true,
    opacity: 0.48,
  });

  // --- 6. DUAL WEATHERSTRIPPING ---
  const weatherG = makeGroup("weatherstripping");
  addInkMesh(
    weatherG,
    new THREE.CylinderGeometry(0.026, 0.026, 1.88, 10),
    DARK_SEAL,
    "weatherstripping",
    { pos: [-0.85, 0.08, -0.17] }
  );
  addInkMesh(weatherG, new THREE.BoxGeometry(0.045, 1.88, 0.022), DARK_SEAL, "weatherstripping", {
    pos: [-0.89, 0.08, -0.17],
  });
  const sillBulb = new THREE.CylinderGeometry(0.026, 0.026, 1.68, 10);
  sillBulb.rotateZ(Math.PI / 2);
  addInkMesh(weatherG, sillBulb, DARK_SEAL, "weatherstripping", {
    pos: [-0.01, -0.87, -0.17],
  });

  // --- 7. OPERATING HARDWARE ---
  const hwG = makeGroup("hardware");
  addInkMesh(hwG, new THREE.BoxGeometry(0.76, 0.028, 0.09), METAL_TINT, "hardware", {
    pos: [-0.24, -0.89, 0.06],
  });
  addInkMesh(hwG, new THREE.BoxGeometry(0.11, 0.34, 0.045), METAL_TINT, "hardware", {
    pos: [-0.79, 0.02, -0.26],
  });
  const leverGeo = extrudeProfile(
    [
      [0, 0],
      [0.055, 0],
      [0.07, -0.22],
      [0.02, -0.24],
    ],
    0.04
  );
  addInkMesh(hwG, leverGeo, METAL_TINT, "hardware", {
    pos: [-0.82, 0.06, -0.32],
  });
  addInkMesh(hwG, new THREE.BoxGeometry(0.32, 0.085, 0.11), METAL_TINT, "hardware", {
    pos: [0.06, -0.86, -0.31],
  });

  const specs: PlatePartSpec[] = [
    {
      id: "frame",
      label: "Frame",
      nodeId: "envelope.openings.window.frame",
      basePos: [0, 0, 0],
      explodeVec: [-0.62, -0.06, 0.18],
      anchorLocal: [-1.05, 1.12, 0.0],
    },
    {
      id: "sash",
      label: "Sash",
      nodeId: "envelope.openings.window.sash",
      basePos: [0, 0, 0],
      explodeVec: [-0.22, 0.04, 0.25],
      anchorLocal: [-0.82, 1.0, 0.04],
    },
    {
      id: "outer-pane",
      label: "Outer Pane",
      nodeId: "envelope.openings.window.outer-pane",
      basePos: [0, 0, 0],
      explodeVec: [0, 0.08, 1.02],
      anchorLocal: [-0.22, 0.96, 0.125],
    },
    {
      id: "spacer",
      label: "IGU Spacer",
      nodeId: "envelope.openings.window.spacer",
      basePos: [0, 0, 0],
      explodeVec: [0, 0.04, 0.52],
      anchorLocal: [0.12, 0.94, 0.02],
    },
    {
      id: "inner-pane",
      label: "Inner Pane",
      nodeId: "envelope.openings.window.inner-pane",
      basePos: [0, 0, 0],
      explodeVec: [0, 0, -0.26],
      anchorLocal: [0.46, 0.96, -0.085],
    },
    {
      id: "weatherstripping",
      label: "Weatherstrip",
      nodeId: "envelope.openings.window.weatherstripping",
      basePos: [0, 0, 0],
      explodeVec: [-0.36, -0.14, -0.66],
      anchorLocal: [-0.85, 1.02, -0.17],
    },
    {
      id: "hardware",
      label: "Hardware",
      nodeId: "envelope.openings.window.hardware",
      basePos: [0, 0, 0],
      explodeVec: [0.16, -0.32, -0.96],
      anchorLocal: [-0.79, 0.2, -0.26],
    },
  ];

  return { groups, specs };
}
