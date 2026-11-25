import * as THREE from "three";
import {
  addInkMesh,
  GLASS_TINT,
  INK,
  METAL_TINT,
  PAPER_FILL,
  VERMILION,
  type PlatePartSpec,
} from "./plateTypes";

export function buildAtomicNetwork(root: THREE.Group): {
  groups: Map<string, THREE.Group>;
  specs: PlatePartSpec[];
} {
  const groups = new Map<string, THREE.Group>();
  const makeGroup = (id: string) => {
    const g = new THREE.Group();
    g.userData = { partId: id };
    root.add(g);
    groups.set(id, g);
    return g;
  };

  const siG = makeGroup("chem.si");
  const oG = makeGroup("chem.o");
  const naG = makeGroup("chem.na-ion");
  const caG = makeGroup("chem.ca-ion");

  const tetraCenters: [number, number, number][] = [
    [-0.95, 0.25, 0.2],
    [-0.15, 0.65, -0.25],
    [0.72, 0.3, 0.18],
    [-0.55, -0.58, -0.15],
    [0.25, -0.32, 0.42],
    [0.95, -0.52, -0.22],
    [-0.08, -0.02, -0.68],
  ];

  tetraCenters.forEach(([x, y, z], idx) => {
    addInkMesh(siG, new THREE.TetrahedronGeometry(0.46, 0), PAPER_FILL, "chem.si", {
      pos: [x, y, z],
      rot: [idx * 0.45, idx * 0.7, 0.2],
      transparent: true,
      opacity: 0.72,
    });
    addInkMesh(siG, new THREE.SphereGeometry(0.08, 12, 12), INK, "chem.si", { pos: [x, y, z] });
  });

  const bridges: [number, number, number][] = [
    [-0.55, 0.45, -0.02],
    [0.28, 0.48, -0.03],
    [-0.75, -0.16, 0.02],
    [-0.15, -0.45, 0.14],
    [0.58, -0.42, 0.1],
    [0.48, 0.0, 0.3],
    [-0.12, 0.32, -0.46],
  ];
  bridges.forEach((pos) => {
    addInkMesh(oG, new THREE.OctahedronGeometry(0.095, 0), GLASS_TINT, "chem.o", { pos });
  });

  const naPositions: [number, number, number][] = [
    [-0.32, 0.08, 0.56],
    [0.52, 0.02, -0.34],
    [-0.02, -0.82, -0.05],
  ];
  naPositions.forEach((pos) => {
    addInkMesh(naG, new THREE.SphereGeometry(0.125, 16, 16), VERMILION, "chem.na-ion", { pos });
  });

  const caPositions: [number, number, number][] = [
    [0.18, 0.16, 0.08],
    [-0.78, -0.78, 0.32],
  ];
  caPositions.forEach((pos) => {
    addInkMesh(caG, new THREE.SphereGeometry(0.14, 16, 16), METAL_TINT, "chem.ca-ion", { pos });
  });

  const specs: PlatePartSpec[] = [
    {
      id: "chem.si",
      label: "Silicon (Si)",
      nodeId: "chem.si",
      basePos: [0, 0, 0],
      explodeVec: [-0.35, 0.25, 0],
      anchorLocal: [-0.95, 0.68, 0.2],
    },
    {
      id: "chem.o",
      label: "Bridging Oxygen (O)",
      nodeId: "chem.o",
      basePos: [0, 0, 0],
      explodeVec: [0, 0.48, 0],
      anchorLocal: [-0.15, 0.58, -0.02],
    },
    {
      id: "chem.na-ion",
      label: "Alkali Modifier (Na+)",
      nodeId: "chem.na-ion",
      basePos: [0, 0, 0],
      explodeVec: [0.35, 0.22, 0.45],
      anchorLocal: [0.52, 0.14, -0.34],
    },
    {
      id: "chem.ca-ion",
      label: "Stabilizer (Ca2+)",
      nodeId: "chem.ca-ion",
      basePos: [0, 0, 0],
      explodeVec: [0.42, -0.32, 0.25],
      anchorLocal: [0.18, 0.3, 0.08],
    },
  ];

  return { groups, specs };
}
