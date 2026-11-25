import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { buildBuildingCutaway } from "./buildingGeometry";
import { buildFlashingAssembly } from "./flashingGeometry";
import { buildFoundationAssembly } from "./foundationGeometry";
import {
  VERMILION,
  VERMILION_HOVER,
  type CameraPreset,
  type MaterialArchetype,
  type PlateBuildResult,
  type PlateMode,
} from "./plateTypes";
import { buildRoofAssembly } from "./roofGeometry";
import { buildAtomicNetwork } from "./silicateGeometry";
import { buildWallSection } from "./wallSectionGeometry";
import { buildWindowAssembly } from "./windowGeometry";

export type { CameraPreset, MaterialArchetype, PlateMode };

interface ProjectedCallout {
  id: string;
  label: string;
  nodeId: string;
  x: number;
  y: number;
  labelX: number;
}

interface PlotterPlate3DProps {
  mode: PlateMode;
  materialArchetype?: MaterialArchetype;
  selectedPartId: string | null;
  onSelectPart: (partId: string, nodeId: string) => void;
  explode: number;
  preset: CameraPreset;
  presetTick: number;
}

function buildPlateScene(
  root: THREE.Group,
  mode: PlateMode,
  archetype: MaterialArchetype
): PlateBuildResult {
  switch (mode) {
    case "building":
      return buildBuildingCutaway(root);
    case "flashing":
      return buildFlashingAssembly(root, archetype);
    case "wall":
      return buildWallSection(root, archetype);
    case "roof":
      return buildRoofAssembly(root, archetype);
    case "foundation":
      return buildFoundationAssembly(root, archetype);
    case "atomic":
      return buildAtomicNetwork(root);
    case "window":
    default:
      return buildWindowAssembly(root, archetype);
  }
}

function frustumForMode(mode: PlateMode): number {
  switch (mode) {
    case "building":
      return 4.75;
    case "wall":
      return 4.6;
    case "roof":
    case "foundation":
    case "flashing":
      return 4.35;
    case "atomic":
      return 3.5;
    case "window":
    default:
      return 4.25;
  }
}

export function PlotterPlate3D({
  mode,
  materialArchetype = "generic",
  selectedPartId,
  onSelectPart,
  explode,
  preset,
  presetTick,
}: PlotterPlate3DProps) {
  const stageRef = useRef<HTMLDivElement>(null);
  const [callouts, setCallouts] = useState<ProjectedCallout[]>([]);
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  const stateRef = useRef({
    selectedPartId,
    hoveredId,
    explode,
    onSelectPart,
  });
  stateRef.current = { selectedPartId, hoveredId, explode, onSelectPart };

  const cameraCtrlRef = useRef<{
    setPreset: (p: CameraPreset) => void;
  } | null>(null);

  useEffect(() => {
    cameraCtrlRef.current?.setPreset(preset);
  }, [preset, presetTick]);

  useEffect(() => {
    const container = stageRef.current;
    if (!container) return;

    const scene = new THREE.Scene();
    const root = new THREE.Group();
    scene.add(root);

    const { groups, specs } = buildPlateScene(root, mode, materialArchetype);

    const pickableMeshes: THREE.Mesh[] = [];
    root.traverse((obj) => {
      if (obj instanceof THREE.Mesh && obj.userData?.isPickableMesh) {
        pickableMeshes.push(obj);
      }
    });

    const hemi = new THREE.HemisphereLight(0xffffff, 0xede8dc, 1.05);
    scene.add(hemi);
    const key = new THREE.DirectionalLight(0xfffdf8, 0.34);
    key.position.set(5, 9, 7);
    scene.add(key);

    const width = container.clientWidth || 720;
    const height = container.clientHeight || 420;
    const aspect = width / height;
    const frustum = frustumForMode(mode);

    const camera = new THREE.OrthographicCamera(
      (-frustum * aspect) / 2,
      (frustum * aspect) / 2,
      frustum / 2,
      -frustum / 2,
      0.1,
      50
    );

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.enablePan = false;
    controls.minZoom = 0.7;
    controls.maxZoom = 2.4;

    const applyPreset = (p: CameraPreset) => {
      if (p === "section") {
        if (mode === "wall") {
          camera.position.set(8, 0.05, 0.01);
        } else {
          camera.position.set(0.01, 0.05, 8);
        }
      } else if (p === "plan") {
        camera.position.set(0.01, 8, 0.01);
      } else {
        camera.position.set(5.4, 3.6, 6.2);
      }
      camera.lookAt(0, 0, 0);
      controls.target.set(0, 0, 0);
      controls.update();
    };
    applyPreset(preset);
    cameraCtrlRef.current = { setPreset: applyPreset };

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let pointerDownPos = { x: 0, y: 0 };

    const getHitPart = (e: PointerEvent): string | null => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(pickableMeshes, false);
      if (hits.length === 0) return null;
      return (hits[0].object.userData?.partId as string) ?? null;
    };

    const onPointerDown = (e: PointerEvent) => {
      pointerDownPos = { x: e.clientX, y: e.clientY };
    };
    const onPointerUp = (e: PointerEvent) => {
      const dist = Math.hypot(e.clientX - pointerDownPos.x, e.clientY - pointerDownPos.y);
      if (dist > 6) return;
      const pid = getHitPart(e);
      if (pid) {
        const spec = specs.find((s) => s.id === pid);
        if (spec) stateRef.current.onSelectPart(spec.id, spec.nodeId);
      }
    };
    const onPointerMove = (e: PointerEvent) => {
      if (e.buttons !== 0) return;
      const pid = getHitPart(e);
      setHoveredId(pid);
      renderer.domElement.style.cursor = pid ? "pointer" : "grab";
    };
    const onPointerLeave = () => {
      setHoveredId(null);
    };

    renderer.domElement.addEventListener("pointerdown", onPointerDown);
    renderer.domElement.addEventListener("pointerup", onPointerUp);
    renderer.domElement.addEventListener("pointermove", onPointerMove);
    renderer.domElement.addEventListener("pointerleave", onPointerLeave);

    const onResize = () => {
      const w = container.clientWidth || 720;
      const h = container.clientHeight || 420;
      const a = w / h;
      camera.left = (-frustum * a) / 2;
      camera.right = (frustum * a) / 2;
      camera.top = frustum / 2;
      camera.bottom = -frustum / 2;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
      renderer.render(scene, camera);
    };
    const ro = new ResizeObserver(onResize);
    ro.observe(container);
    renderer.render(scene, camera);

    let rafId = 0;
    let lastProjectionTime = 0;

    const animate = (now: number) => {
      rafId = requestAnimationFrame(animate);
      controls.update();

      const { explode: targetExplode, selectedPartId: sel, hoveredId: hov } = stateRef.current;

      for (const spec of specs) {
        const g = groups.get(spec.id);
        if (!g) continue;
        const tx = spec.basePos[0] + spec.explodeVec[0] * targetExplode;
        const ty = spec.basePos[1] + spec.explodeVec[1] * targetExplode;
        const tz = spec.basePos[2] + spec.explodeVec[2] * targetExplode;
        g.position.lerp(new THREE.Vector3(tx, ty, tz), 0.15);

        const isSel = sel === spec.id;
        const isHov = hov === spec.id;
        g.traverse((obj) => {
          if (obj instanceof THREE.Mesh && obj.material instanceof THREE.MeshLambertMaterial) {
            const baseColor = obj.userData.baseColor as number;
            const baseOpacity = obj.userData.baseOpacity as number;
            if (isSel) {
              obj.material.color.setHex(VERMILION);
              obj.material.opacity = Math.max(baseOpacity, 0.88);
            } else if (isHov) {
              obj.material.color.setHex(VERMILION_HOVER);
              obj.material.opacity = Math.max(baseOpacity, 0.84);
            } else {
              obj.material.color.setHex(baseColor);
              obj.material.opacity = baseOpacity;
            }
          }
        });
      }

      renderer.render(scene, camera);

      if (now - lastProjectionTime > 48) {
        lastProjectionTime = now;
        const w = container.clientWidth || 720;
        const h = container.clientHeight || 420;
        const pad =
          specs.length <= 4
            ? Math.min(112, Math.max(88, w * 0.13))
            : specs.length <= 5
              ? Math.min(96, Math.max(76, w * 0.11))
              : Math.min(72, Math.max(58, w * 0.08));
        const span = Math.max(120, w - pad * 2);
        const projected = specs.map((spec, idx) => {
          const g = groups.get(spec.id);
          const world = new THREE.Vector3(...spec.anchorLocal);
          if (g) world.add(g.position);
          world.project(camera);
          const x = ((world.x + 1) / 2) * w;
          const y = ((-world.y + 1) / 2) * h;
          const labelX = specs.length > 1 ? pad + (idx / (specs.length - 1)) * span : w / 2;
          return { id: spec.id, label: spec.label, nodeId: spec.nodeId, x, y, labelX };
        });
        setCallouts(projected);
      }
    };
    rafId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
      renderer.domElement.removeEventListener("pointerdown", onPointerDown);
      renderer.domElement.removeEventListener("pointerup", onPointerUp);
      renderer.domElement.removeEventListener("pointermove", onPointerMove);
      renderer.domElement.removeEventListener("pointerleave", onPointerLeave);
      controls.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [mode, materialArchetype]);

  return (
    <div className="plate-canvas-stage" ref={stageRef}>
      <svg className="callout-layer" width="100%" height="100%" aria-hidden="true">
        {callouts.map((c) => {
          const active = selectedPartId === c.id;
          const hov = hoveredId === c.id;
          return (
            <g key={c.id}>
              <line
                x1={c.labelX}
                y1={34}
                x2={c.x}
                y2={c.y}
                stroke={active ? "#c93d24" : hov ? "#c93d24" : "#787268"}
                strokeWidth={active ? 1.25 : 0.9}
                strokeDasharray="2.5 3"
              />
              <circle
                cx={c.x}
                cy={c.y}
                r={active ? 3.8 : 2.6}
                fill={active ? "#c93d24" : "#181715"}
                stroke="#f7f4ed"
                strokeWidth={1.6}
              />
            </g>
          );
        })}
      </svg>

      <div className="callout-layer">
        {callouts.map((c) => (
          <button
            key={c.id}
            type="button"
            className={`callout-tag${selectedPartId === c.id ? " active" : ""}`}
            style={{ left: `${c.labelX}px`, top: "10px" }}
            onMouseEnter={() => setHoveredId(c.id)}
            onMouseLeave={() => setHoveredId(null)}
            onClick={() => onSelectPart(c.id, c.nodeId)}
          >
            {c.label}
          </button>
        ))}
      </div>
    </div>
  );
}
