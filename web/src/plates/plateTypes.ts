import * as THREE from "three";

export type PlateMode = "window" | "atomic";
export type CameraPreset = "axon" | "section" | "plan";
export type MaterialArchetype = "generic" | "fibrex" | "clad-wood" | "aluminum";

export interface PlatePartSpec {
  id: string;
  label: string;
  nodeId: string;
  basePos: [number, number, number];
  explodeVec: [number, number, number];
  anchorLocal: [number, number, number];
}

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
    isPickableMesh: partId !== "wall",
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
