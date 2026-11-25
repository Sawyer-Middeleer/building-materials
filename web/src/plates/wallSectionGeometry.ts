import * as THREE from "three";
import {
  addInkMesh,
  BRICK_TINT,
  CMU_TINT,
  createPartGroupFactory,
  DENS_GOLD,
  extrudeProfile,
  GYPSUM_TINT,
  INK_LIGHT,
  INSUL_FIBER,
  INSUL_FOIL,
  INSUL_WOOL,
  INSUL_XPS,
  METAL_TINT,
  PAINT_TINT,
  PAPER_FILL,
  WALL_SHEATH,
  WALL_STUD,
  ZIP_GREEN,
  type MaterialArchetype,
  type PlateBuildResult,
  type PlatePartSpec,
} from "./plateTypes";

/**
 * Unified 8-Layer Exterior Wall Section Cutaway (Interior -Z -> Exterior +Z).
 * Serves all wall-plane and interior-finish systems:
 * Coatings -> Gypsum -> Wood/Steel Framing + Cavity Batt -> Sheathing -> WRB -> Continuous Insulation -> Masonry Veneer.
 */
export function buildWallSection(
  root: THREE.Group,
  archetype: MaterialArchetype = "wood-stud"
): PlateBuildResult {
  const { groups, makeGroup } = createPartGroupFactory(root);

  const isSteel = archetype === "steel-stud";
  const isCmu = archetype === "cmu-block";
  const isStoneBatt = archetype === "stone-wool-batt";

  const sheathColor =
    archetype === "zip-sheathing"
      ? ZIP_GREEN
      : archetype === "densglass"
        ? DENS_GOLD
        : WALL_SHEATH;

  const ciColor =
    archetype === "xps-ci"
      ? INSUL_XPS
      : archetype === "polyiso-ci"
        ? INSUL_FOIL
        : INSUL_WOOL;

  const battColor = isStoneBatt ? INSUL_WOOL : INSUL_FIBER;
  const framingNodeId = isSteel ? "envelope.walls.steel-framing" : "envelope.walls.wood-framing";

  // --- 1. INTERIOR ARCHITECTURAL COATING (Z = -0.63) ---
  const paintG = makeGroup("coatings");
  addInkMesh(paintG, new THREE.BoxGeometry(1.78, 2.08, 0.024), PAINT_TINT, "coatings", {
    pos: [0, 0.04, -0.63],
    edgeColor: INK_LIGHT,
  });

  // --- 2. 5/8-IN TYPE X INTERIOR GYPSUM WALLBOARD (Z = -0.55) ---
  const gypG = makeGroup("gypsum");
  addInkMesh(gypG, new THREE.BoxGeometry(1.88, 2.14, 0.1), GYPSUM_TINT, "gypsum", {
    pos: [0, 0.02, -0.55],
  });
  // Tapered vertical panel seam line
  addInkMesh(gypG, new THREE.BoxGeometry(0.02, 2.14, 0.105), PAPER_FILL, "gypsum", {
    pos: [0.22, 0.02, -0.55],
    edgeColor: INK_LIGHT,
  });

  // --- 3. STRUCTURAL WALL FRAMING: WOOD STUDS OR COLD-FORMED STEEL C-STUDS (Z = -0.28) ---
  const frameG = makeGroup("framing");
  const studXs = [-0.74, 0.0, 0.74];
  if (isSteel) {
    // Bottom & top galvanized steel track channels
    addInkMesh(frameG, new THREE.BoxGeometry(1.9, 0.09, 0.36), METAL_TINT, "framing", {
      pos: [0, -0.99, -0.28],
    });
    addInkMesh(frameG, new THREE.BoxGeometry(1.9, 0.09, 0.36), METAL_TINT, "framing", {
      pos: [0, 0.99, -0.28],
    });
    // Roll-formed C-stud channels with return lips
    for (const sx of studXs) {
      const cProfile = extrudeProfile(
        [
          [-0.08, -0.18],
          [0.08, -0.18],
          [0.08, -0.12],
          [0.055, -0.12],
          [0.055, -0.155],
          [-0.055, -0.155],
          [-0.055, 0.155],
          [0.055, 0.155],
          [0.055, 0.12],
          [0.08, 0.12],
          [0.08, 0.18],
          [-0.08, 0.18],
        ],
        1.9
      );
      cProfile.rotateX(-Math.PI / 2);
      addInkMesh(frameG, cProfile, METAL_TINT, "framing", { pos: [sx, -0.95, -0.28] });
    }
  } else {
    // Solid-sawn wood bottom plate + double top plate / LVL header
    addInkMesh(frameG, new THREE.BoxGeometry(1.9, 0.11, 0.36), WALL_STUD, "framing", {
      pos: [0, -0.99, -0.28],
    });
    addInkMesh(frameG, new THREE.BoxGeometry(1.9, 0.18, 0.36), WALL_STUD, "framing", {
      pos: [0, 0.96, -0.28],
    });
    // Vertical 2x6 studs
    for (const sx of studXs) {
      addInkMesh(frameG, new THREE.BoxGeometry(0.11, 1.84, 0.36), WALL_STUD, "framing", {
        pos: [sx, -0.02, -0.28],
      });
    }
  }

  // --- 4. FRAMING CAVITY BATT INSULATION (Z = -0.28, nested in stud bays) ---
  const battG = makeGroup("cavity-insulation");
  for (const bx of [-0.37, 0.37]) {
    addInkMesh(battG, new THREE.BoxGeometry(0.58, 1.78, 0.3), battColor, "cavity-insulation", {
      pos: [bx, -0.02, -0.28],
      edgeColor: INK_LIGHT,
    });
  }

  // --- 5. EXTERIOR STRUCTURAL SHEATHING (Z = -0.03) ---
  const sheathG = makeGroup("sheathing");
  addInkMesh(sheathG, new THREE.BoxGeometry(1.9, 2.02, 0.095), sheathColor, "sheathing", {
    pos: [0, -0.04, -0.03],
  });
  // Horizontal panel joint tape (especially expressive on ZIP sheathing)
  addInkMesh(
    sheathG,
    new THREE.BoxGeometry(1.9, 0.075, 0.015),
    archetype === "zip-sheathing" ? 0x2e2c29 : PAPER_FILL,
    "sheathing",
    { pos: [0, 0.12, 0.024], edgeColor: INK_LIGHT }
  );

  // --- 6. WEATHER-RESISTIVE BARRIER (WRB) MEMBRANE (Z = +0.07) ---
  const wrbG = makeGroup("wrb");
  addInkMesh(wrbG, new THREE.BoxGeometry(1.88, 1.12, 0.022), PAPER_FILL, "wrb", {
    pos: [0, 0.32, 0.08],
  });
  // Lower shingled horizontal lap course
  addInkMesh(wrbG, new THREE.BoxGeometry(1.88, 0.92, 0.022), PAPER_FILL, "wrb", {
    pos: [0, -0.52, 0.062],
  });

  // --- 7. CONTINUOUS EXTERIOR INSULATION (Z = +0.23) ---
  const ciG = makeGroup("continuous-insulation");
  addInkMesh(ciG, new THREE.BoxGeometry(1.86, 1.84, 0.2), ciColor, "continuous-insulation", {
    pos: [0, -0.1, 0.23],
  });
  if (archetype === "polyiso-ci") {
    // Reflective aluminum foil facer lamina
    addInkMesh(ciG, new THREE.BoxGeometry(1.86, 1.84, 0.014), METAL_TINT, "continuous-insulation", {
      pos: [0, -0.1, 0.338],
      edgeColor: INK_LIGHT,
    });
  }

  // --- 8. DRAINED CAVITY + MASONRY VENEER & WALL TIES (Z = +0.58) ---
  const masG = makeGroup("masonry-veneer");
  // Corrugated metal masonry veneer anchor ties seated strictly inside brick courses
  for (const ty of [-0.62, -0.22]) {
    for (const tx of [-0.55, 0.05]) {
      addInkMesh(masG, new THREE.BoxGeometry(0.05, 0.025, 0.24), METAL_TINT, "masonry-veneer", {
        pos: [tx, ty, 0.42],
        edgeColor: INK_LIGHT,
      });
    }
  }
  if (isCmu) {
    // Running-bond normal-weight CMU courses (3 courses stepped cleanly)
    const rows = 4;
    const h = 0.34;
    for (let r = 0; r < rows; r++) {
      const y = -0.84 + r * (h + 0.03);
      const offset = r % 2 === 0 ? 0 : 0.22;
      const count = r === rows - 1 ? 2 : 3;
      for (let c = 0; c < count; c++) {
        const x = -0.62 + c * 0.62 + offset * (c < 2 ? 0.4 : -0.35);
        addInkMesh(masG, new THREE.BoxGeometry(0.58, h, 0.24), CMU_TINT, "masonry-veneer", {
          pos: [Math.max(-0.62, Math.min(0.62, x)), y, 0.62],
        });
      }
    }
  } else {
    // Running-bond fired clay face brick courses (stepped architectural cutaway)
    const rows = 7;
    const bh = 0.175;
    for (let r = 0; r < rows; r++) {
      const y = -0.92 + r * (bh + 0.025);
      const cols = r < 4 ? 4 : r < 6 ? 3 : 2;
      const stagger = (r % 2) * 0.18;
      for (let c = 0; c < cols; c++) {
        const bw = 0.41;
        const x = -0.7 + c * (bw + 0.03) + stagger;
        if (x > 0.78) continue;
        addInkMesh(masG, new THREE.BoxGeometry(bw, bh, 0.21), BRICK_TINT, "masonry-veneer", {
          pos: [x, y, 0.6],
        });
      }
    }
  }

  // Ordered left-to-right in default axonometric projection (exterior +Z sits left-front, interior -Z sits right-back)
  const specs: PlatePartSpec[] = [
    {
      id: "masonry-veneer",
      label: isCmu ? "CMU Block" : "Masonry",
      nodeId: "envelope.walls.masonry-veneer",
      basePos: [0, 0, 0],
      explodeVec: [0, 0, 0.92],
      anchorLocal: [-0.52, 0.36, 0.62],
    },
    {
      id: "continuous-insulation",
      label: "Ext. Insul.",
      nodeId: "envelope.walls.continuous-insulation",
      basePos: [0, 0, 0],
      explodeVec: [0, 0, 0.56],
      anchorLocal: [-0.28, 0.82, 0.23],
    },
    {
      id: "wrb",
      label: "WRB",
      nodeId: "envelope.walls.wrb",
      basePos: [0, 0, 0],
      explodeVec: [0, 0, 0.32],
      anchorLocal: [-0.08, 0.88, 0.08],
    },
    {
      id: "sheathing",
      label: "Sheathing",
      nodeId: "envelope.walls.sheathing",
      basePos: [0, 0, 0],
      explodeVec: [0, 0, 0.12],
      anchorLocal: [0.1, 0.96, -0.03],
    },
    {
      id: "cavity-insulation",
      label: "Cavity Batt",
      nodeId: "envelope.walls.cavity-insulation",
      basePos: [0, 0, 0],
      explodeVec: [0, 0.22, -0.14],
      anchorLocal: [0.37, 0.76, -0.13],
    },
    {
      id: "framing",
      label: isSteel ? "Steel C-Studs" : "Wood Framing",
      nodeId: framingNodeId,
      basePos: [0, 0, 0],
      explodeVec: [0, 0, -0.32],
      anchorLocal: [0.68, 1.02, -0.28],
    },
    {
      id: "gypsum",
      label: "Type X Gypsum",
      nodeId: "interiors.walls.gypsum-board",
      basePos: [0, 0, 0],
      explodeVec: [0, 0, -0.66],
      anchorLocal: [0.76, 1.08, -0.55],
    },
    {
      id: "coatings",
      label: "Interior Paint",
      nodeId: "interiors.finishes.architectural-coatings",
      basePos: [0, 0, 0],
      explodeVec: [0, 0, -0.94],
      anchorLocal: [0.84, 1.08, -0.64],
    },
  ];

  return { groups, specs };
}
