import * as THREE from "three";

export type PlateMode =
  | "building"
  | "window"
  | "flashing"
  | "wall"
  | "roof"
  | "foundation"
  | "atomic";

export type CameraPreset = "axon" | "section" | "plan";

export type MaterialArchetype =
  | "generic"
  // Window archetypes
  | "fibrex"
  | "clad-wood"
  | "aluminum"
  // Flashing archetypes
  | "butyl-creped"
  | "acrylic-tape"
  | "fluid-stpe"
  // Wall section archetypes
  | "wood-stud"
  | "steel-stud"
  | "osb-sheathing"
  | "plywood-sheathing"
  | "zip-sheathing"
  | "densglass"
  | "stone-wool-ci"
  | "xps-ci"
  | "polyiso-ci"
  | "clay-brick"
  | "cmu-block"
  | "fiberglass-batt"
  | "stone-wool-batt"
  // Roof archetypes
  | "tpo-white"
  | "epdm-black"
  // Foundation archetypes
  | "opc-concrete"
  | "scm-concrete"
  | "vapor-barrier";

export interface PlatePartSpec {
  id: string;
  label: string;
  nodeId: string;
  basePos: [number, number, number];
  explodeVec: [number, number, number];
  anchorLocal: [number, number, number];
}

export interface PlateBuildResult {
  groups: Map<string, THREE.Group>;
  specs: PlatePartSpec[];
}

// Core Lars Müller ink-plotter palette (monochrome paper + charcoal ink + surgical vermilion)
export const INK = 0x181715;
export const INK_LIGHT = 0x5c574f;
export const VERMILION = 0xc93d24;
export const VERMILION_HOVER = 0xe38f7e;
export const PAPER_FILL = 0xf7f4ed;
export const GLASS_TINT = 0xd7e6e5;
export const COATING_TINT = 0xc6dada;
export const METAL_TINT = 0xdad7cf;
export const DARK_SEAL = 0x45413b;
export const WALL_SHEATH = 0xe6e0d2;
export const WALL_STUD = 0xf1ece1;

// Low-saturation architectural drafting material tints (envelope, structure, interiors & foundations)
export const BRICK_TINT = 0xd8c3b2;
export const CMU_TINT = 0xd4d2cc;
export const INSUL_WOOL = 0xddd8c8;
export const INSUL_FIBER = 0xeadcd5;
export const INSUL_XPS = 0xebd7d3;
export const INSUL_FOIL = 0xdbe0e2;
export const ZIP_GREEN = 0xd2dccf;
export const DENS_GOLD = 0xe8ddba;
export const GYPSUM_TINT = 0xf4f1ea;
export const PAINT_TINT = 0xfaf8f3;
export const CONCRETE_OPC = 0xd5d2ca;
export const CONCRETE_SCM = 0xdfe0dc;
export const GRAVEL_TINT = 0xe5e0d4;
export const VAPOR_YELLOW = 0xebe0b5;
export const MEMBRANE_WHITE = 0xf6f5f0;
export const MEMBRANE_DARK = 0x59554f;
export const FLASH_STPE = 0x998e82;

export function addInkMesh(
  parent: THREE.Object3D,
  geo: THREE.BufferGeometry,
  color: number,
  partId: string,
  opts?: {
    opacity?: number;
    transparent?: boolean;
    pos?: [number, number, number];
    rot?: [number, number, number];
    edgeColor?: number;
    edgeAngle?: number;
    pickable?: boolean;
  }
): THREE.Mesh {
  const mat = new THREE.MeshLambertMaterial({
    color,
    transparent: opts?.transparent ?? false,
    opacity: opts?.opacity ?? 1,
    side: THREE.DoubleSide,
    polygonOffset: true,
    polygonOffsetFactor: 1,
    polygonOffsetUnits: 1,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.userData = {
    isPickableMesh: opts?.pickable ?? (partId !== "wall" && partId !== "context"),
    partId,
    baseColor: color,
    baseOpacity: opts?.opacity ?? 1,
  };
  if (opts?.pos) mesh.position.set(...opts.pos);
  if (opts?.rot) mesh.rotation.set(...opts.rot);

  const edges = new THREE.EdgesGeometry(geo, opts?.edgeAngle ?? 24);
  const line = new THREE.LineSegments(
    edges,
    new THREE.LineBasicMaterial({ color: opts?.edgeColor ?? INK })
  );
  line.userData = { isEdge: true };
  mesh.add(line);
  parent.add(mesh);
  return mesh;
}

export function extrudeProfile(
  points: [number, number][],
  depth: number,
  bevel = 0
): THREE.ExtrudeGeometry {
  const shape = new THREE.Shape();
  points.forEach(([x, y], idx) => {
    if (idx === 0) shape.moveTo(x, y);
    else shape.lineTo(x, y);
  });
  shape.closePath();
  return new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: bevel > 0,
    bevelThickness: bevel,
    bevelSize: bevel,
    bevelSegments: 1,
  });
}

export function createPartGroupFactory(root: THREE.Group) {
  const groups = new Map<string, THREE.Group>();
  const makeGroup = (id: string) => {
    const g = new THREE.Group();
    g.userData = { partId: id };
    root.add(g);
    groups.set(id, g);
    return g;
  };
  return { groups, makeGroup };
}
