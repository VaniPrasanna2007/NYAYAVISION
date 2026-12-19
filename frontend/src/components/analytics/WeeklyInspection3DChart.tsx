import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  CheckCircle2,
  FolderPlus,
  History,
  Info,
  Layers,
  Send,
  Sparkles,
} from 'lucide-react';
import * as THREE from 'three';
import type { WeeklyActivityBucket, WeeklyInspectionActivityResponse } from '../../types/analytics';

type MetricKey = 'created' | 'submitted' | 'completed';

interface MetricSpec {
  key: MetricKey;
  label: string;
  shortLabel: string;
  bodyHex: number;
  edgeHex: number;
  emissiveHex: number;
  cssColor: string;
  badgeBg: string;
  badgeBorder: string;
  textAccent: string;
  icon: React.ComponentType<{ className?: string }>;
}

const METRICS: MetricSpec[] = [
  {
    key: 'created',
    label: 'Inspections Created',
    shortLabel: 'Created',
    bodyHex: 0x38bdf8,
    edgeHex: 0x8dbbe8,
    emissiveHex: 0x0284c7,
    cssColor: '#8DBBE8',
    badgeBg: 'rgba(56, 189, 248, 0.14)',
    badgeBorder: 'rgba(141, 187, 232, 0.45)',
    textAccent: 'text-[#8DBBE8]',
    icon: FolderPlus,
  },
  {
    key: 'submitted',
    label: 'Inspections Submitted',
    shortLabel: 'Submitted',
    bodyHex: 0xa78bfa,
    edgeHex: 0xc4b5fd,
    emissiveHex: 0x6d28d9,
    cssColor: '#A78BFA',
    badgeBg: 'rgba(167, 139, 250, 0.14)',
    badgeBorder: 'rgba(196, 181, 253, 0.45)',
    textAccent: 'text-[#C4B5FD]',
    icon: Send,
  },
  {
    key: 'completed',
    label: 'Inspections Completed',
    shortLabel: 'Completed',
    bodyHex: 0x34d399,
    edgeHex: 0x6ee7b7,
    emissiveHex: 0x059669,
    cssColor: '#34D399',
    badgeBg: 'rgba(52, 211, 153, 0.14)',
    badgeBorder: 'rgba(110, 231, 183, 0.45)',
    textAccent: 'text-[#6EE7B7]',
    icon: CheckCircle2,
  },
];

interface BarMeta {
  weekIndex: number;
  weekLabel: string;
  rangeLabel: string;
  metricKey: MetricKey;
  metricLabel: string;
  value: number;
  targetHeight: number;
  x: number;
  z: number;
  barMesh: THREE.Mesh;
  barMat: THREE.MeshPhysicalMaterial;
  edgeLines: THREE.LineSegments;
  edgeMat: THREE.LineBasicMaterial;
  capMesh: THREE.Mesh;
  capMat: THREE.MeshBasicMaterial;
  staggerMs: number;
}

interface ProjectedBarLabel {
  id: string;
  weekIndex: number;
  metricKey: MetricKey;
  value: number;
  leftPct: number;
  topPct: number;
  color: string;
  visible: boolean;
}

interface ProjectedWeekLabel {
  weekIndex: number;
  label: string;
  rangeLabel: string;
  leftPct: number;
  topPct: number;
  hasActivity: boolean;
}

interface ProjectedYTick {
  value: number;
  topPct: number;
  leftPct: number;
}

interface HoveredBarTooltip {
  weekIndex: number;
  weekLabel: string;
  rangeLabel: string;
  metricKey: MetricKey;
  metricLabel: string;
  value: number;
  color: string;
  clientX: number;
  clientY: number;
}

interface Props {
  activity?: WeeklyInspectionActivityResponse | null;
  loading?: boolean;
  windowWeeks: 4 | 8;
  onChangeWindowWeeks: (weeks: 4 | 8) => void;
  switchingWindow?: boolean;
}

function computeNiceAxisMax(maxVal: number): number {
  if (maxVal <= 0) return 4;
  if (maxVal <= 4) return 4;
  if (maxVal <= 8) return 8;
  if (maxVal <= 12) return 12;
  const magnitude = Math.pow(10, Math.floor(Math.log10(maxVal)));
  const scaled = maxVal / magnitude;
  if (scaled <= 2) return 2 * magnitude;
  if (scaled <= 4) return 4 * magnitude;
  if (scaled <= 6) return 6 * magnitude;
  if (scaled <= 8) return 8 * magnitude;
  return 10 * magnitude;
}

export const WeeklyInspection3DChart: React.FC<Props> = ({
  activity,
  loading = false,
  windowWeeks,
  onChangeWindowWeeks,
  switchingWindow = false,
}) => {
  const stageRef = useRef<HTMLDivElement | null>(null);
  const canvasHostRef = useRef<HTMLDivElement | null>(null);

  const [selectedWeekIndex, setSelectedWeekIndex] = useState<number | null>(null);
  const selectedWeekRef = useRef<number | null>(null);
  selectedWeekRef.current = selectedWeekIndex;

  const [hoveredBar, setHoveredBar] = useState<HoveredBarTooltip | null>(null);
  const hoveredIdRef = useRef<string | null>(null);

  const [webglUnsupported, setWebglUnsupported] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(() =>
    typeof window !== 'undefined' && window.matchMedia
      ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
      : false,
  );

  const [projectedBars, setProjectedBars] = useState<ProjectedBarLabel[]>([]);
  const [projectedWeeks, setProjectedWeeks] = useState<ProjectedWeekLabel[]>([]);
  const [projectedYTicks, setProjectedYTicks] = useState<ProjectedYTick[]>([]);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  const weeks: WeeklyActivityBucket[] = useMemo(() => activity?.weeks || [], [activity]);

  useEffect(() => {
    if (selectedWeekIndex !== null && !weeks.some((w) => w.week_index === selectedWeekIndex)) {
      setSelectedWeekIndex(null);
    }
  }, [weeks, selectedWeekIndex]);

  const rawMaxValue = useMemo(() => {
    let m = 0;
    weeks.forEach((w) => {
      m = Math.max(m, w.created, w.submitted, w.completed);
    });
    return m;
  }, [weeks]);

  const yAxisMax = useMemo(() => computeNiceAxisMax(rawMaxValue), [rawMaxValue]);

  const selectedWeekData = useMemo(
    () => (selectedWeekIndex !== null ? weeks.find((w) => w.week_index === selectedWeekIndex) || null : null),
    [weeks, selectedWeekIndex],
  );

  // Totals always aggregated from the displayed weekly dataset (never hardcoded or double-counted)
  const displayTotals = useMemo(() => {
    if (activity?.totals) return activity.totals;
    return weeks.reduce(
      (acc, w) => ({
        created: acc.created + w.created,
        submitted: acc.submitted + w.submitted,
        completed: acc.completed + w.completed,
      }),
      { created: 0, submitted: 0, completed: 0 },
    );
  }, [activity, weeks]);

  useEffect(() => {
    const host = canvasHostRef.current;
    const stageEl = stageRef.current;
    if (!host || !stageEl || weeks.length === 0) return;

    let disposed = false;
    let renderer: THREE.WebGLRenderer | null = null;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance',
      });
    } catch {
      setWebglUnsupported(true);
      return;
    }

    if (!renderer.getContext()) {
      renderer.dispose();
      setWebglUnsupported(true);
      return;
    }
    setWebglUnsupported(false);

    const disposables: Array<{ dispose: () => void }> = [];
    const track = <T extends { dispose: () => void }>(obj: T): T => {
      disposables.push(obj);
      return obj;
    };

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;
    renderer.domElement.style.display = 'block';
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    host.innerHTML = '';
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();

    const width = Math.max(280, host.clientWidth || 720);
    const height = Math.max(220, host.clientHeight || 340);
    const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 100);

    const applyCameraLayout = (w: number, h: number) => {
      const aspect = Math.max(0.75, w / h);
      const isNarrow = w < 520;
      const distFactor = weeks.length > 4 ? 1.18 : 1.0;
      camera.fov = isNarrow ? 42 : 34;
      camera.aspect = aspect;
      camera.position.set(
        isNarrow ? -0.1 : 0.12,
        (isNarrow ? 4.55 : 3.95) * distFactor,
        (isNarrow ? 12.1 : 8.95) * distFactor,
      );
      camera.lookAt(isNarrow ? -0.1 : 0, 1.38, 0);
      camera.updateProjectionMatrix();
      camera.updateMatrixWorld();
    };
    applyCameraLayout(width, height);
    renderer.setSize(width, height, false);

    // Subtle deep-navy lighting + reflections
    const ambient = new THREE.AmbientLight(0x8dbbe8, 1.05);
    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight(0xf2f5f8, 1.55);
    keyLight.position.set(4.5, 9.0, 6.5);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x38bdf8, 1.2);
    rimLight.position.set(-6.0, 5.5, -5.0);
    scene.add(rimLight);

    const fillViolet = new THREE.PointLight(0xa78bfa, 1.1, 18);
    fillViolet.position.set(0, 4.5, 4.5);
    scene.add(fillViolet);

    // Subtle travelling specular light across the bars
    const sweepLight = new THREE.PointLight(0x8dbbe8, 1.8, 12);
    sweepLight.position.set(-4.5, 3.2, 2.2);
    scene.add(sweepLight);

    // Circular holographic platform beneath the bars
    const platformGroup = new THREE.Group();
    scene.add(platformGroup);

    const platformRadius = weeks.length > 4 ? 6.25 : 5.35;
    const baseCylGeom = track(new THREE.CylinderGeometry(platformRadius * 0.94, platformRadius, 0.16, 72));
    const baseCylMat = track(
      new THREE.MeshStandardMaterial({
        color: 0x0b172b,
        emissive: 0x102445,
        emissiveIntensity: 0.65,
        metalness: 0.55,
        roughness: 0.35,
      }),
    );
    const baseCyl = new THREE.Mesh(baseCylGeom, baseCylMat);
    baseCyl.position.y = -0.09;
    platformGroup.add(baseCyl);

    const topPlateGeom = track(new THREE.CylinderGeometry(platformRadius * 0.88, platformRadius * 0.88, 0.02, 72));
    const topPlateMat = track(
      new THREE.MeshPhysicalMaterial({
        color: 0x132645,
        emissive: 0x172b49,
        emissiveIntensity: 0.55,
        transparent: true,
        opacity: 0.85,
        roughness: 0.22,
        metalness: 0.3,
      }),
    );
    const topPlate = new THREE.Mesh(topPlateGeom, topPlateMat);
    topPlate.position.y = 0.0;
    platformGroup.add(topPlate);

    // Multiple thin concentric glowing rings around the circular platform
    const ringRadii = [
      platformRadius * 0.64,
      platformRadius * 0.78,
      platformRadius * 0.92,
      platformRadius * 1.03,
    ];
    const ringMats: THREE.MeshBasicMaterial[] = [];
    ringRadii.forEach((rad, i) => {
      const ringGeom = track(new THREE.TorusGeometry(rad, i === 2 ? 0.024 : 0.014, 12, 96));
      const ringMat = track(
        new THREE.MeshBasicMaterial({
          color: i % 2 === 0 ? 0x38bdf8 : 0x8dbbe8,
          transparent: true,
          opacity: i === 2 ? 0.78 : 0.42,
        }),
      );
      ringMats.push(ringMat);
      const ringMesh = new THREE.Mesh(ringGeom, ringMat);
      ringMesh.rotation.x = Math.PI / 2;
      ringMesh.position.y = 0.015 + i * 0.002;
      platformGroup.add(ringMesh);
    });

    // Subtle radial lines on holographic disc
    const radialPoints: THREE.Vector3[] = [];
    for (let a = 0; a < 16; a++) {
      const theta = (a / 16) * Math.PI * 2;
      radialPoints.push(
        new THREE.Vector3(Math.cos(theta) * (platformRadius * 0.3), 0.014, Math.sin(theta) * (platformRadius * 0.3)),
        new THREE.Vector3(Math.cos(theta) * (platformRadius * 0.92), 0.014, Math.sin(theta) * (platformRadius * 0.92)),
      );
    }
    const radialGeom = track(new THREE.BufferGeometry().setFromPoints(radialPoints));
    const radialMat = track(
      new THREE.LineBasicMaterial({ color: 0x8dbbe8, transparent: true, opacity: 0.16 }),
    );
    platformGroup.add(new THREE.LineSegments(radialGeom, radialMat));

    // Orbiting blue light + subtle glowing arc node around the platform
    const orbitRadius = platformRadius * 0.92;
    const orbitNodeGeom = track(new THREE.SphereGeometry(0.085, 16, 16));
    const orbitNodeMat = track(
      new THREE.MeshBasicMaterial({ color: 0x7dd3fc, transparent: true, opacity: 0.95 }),
    );
    const orbitNode = new THREE.Mesh(orbitNodeGeom, orbitNodeMat);
    orbitNode.position.set(orbitRadius, 0.04, 0);
    platformGroup.add(orbitNode);

    const orbitTrailGeom = track(new THREE.TorusGeometry(orbitRadius, 0.032, 10, 48, Math.PI * 0.38));
    const orbitTrailMat = track(
      new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.88 }),
    );
    const orbitTrail = new THREE.Mesh(orbitTrailGeom, orbitTrailMat);
    orbitTrail.rotation.x = Math.PI / 2;
    orbitTrail.position.y = 0.028;
    platformGroup.add(orbitTrail);

    const orbitPointLight = new THREE.PointLight(0x38bdf8, 2.4, 9);
    orbitPointLight.position.set(orbitRadius, 0.38, 0);
    platformGroup.add(orbitPointLight);

    // Vertical 3D stage height scale
    const maxBarHeight = 3.05;
    const groupSpacing = weeks.length > 4 ? 1.48 : 2.38;
    const barWidth = weeks.length > 4 ? 0.31 : 0.44;
    const barDepth = weeks.length > 4 ? 0.34 : 0.48;
    const barGap = weeks.length > 4 ? 0.39 : 0.56;
    const totalSpan = (weeks.length - 1) * groupSpacing;

    // Subtle 3D backdrop reference lines at Y axis ticks
    const tickValues = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * yAxisMax));
    const gridPts: THREE.Vector3[] = [];
    const gridHalfX = totalSpan * 0.5 + 1.85;
    tickValues.forEach((tv) => {
      const yPos = (tv / yAxisMax) * maxBarHeight + 0.02;
      gridPts.push(new THREE.Vector3(-gridHalfX, yPos, -0.92), new THREE.Vector3(gridHalfX, yPos, -0.92));
    });
    const gridGeom = track(new THREE.BufferGeometry().setFromPoints(gridPts));
    const gridMat = track(
      new THREE.LineBasicMaterial({ color: 0x8dbbe8, transparent: true, opacity: 0.17 }),
    );
    scene.add(new THREE.LineSegments(gridGeom, gridMat));

    // Anchor unit box geometry cleanly at y=0 (so scale.y grows upwards from circular platform)
    const unitBoxGeom = track(new THREE.BoxGeometry(barWidth, 1, barDepth));
    unitBoxGeom.translate(0, 0.5, 0);
    const unitEdgesGeom = track(new THREE.EdgesGeometry(unitBoxGeom));
    const capGeom = track(new THREE.BoxGeometry(barWidth * 0.92, 0.045, barDepth * 0.92));

    const barMetas: BarMeta[] = [];
    const interactiveMeshes: THREE.Mesh[] = [];
    const weekCenters: Array<{ weekIndex: number; label: string; rangeLabel: string; x: number; hasActivity: boolean }> = [];

    weeks.forEach((week, wIdx) => {
      const groupCenterX = -totalSpan / 2 + wIdx * groupSpacing;
      const hasActivity = week.created > 0 || week.submitted > 0 || week.completed > 0;
      weekCenters.push({
        weekIndex: week.week_index,
        label: week.label,
        rangeLabel: week.range_label,
        x: groupCenterX,
        hasActivity,
      });

      // Subtle glowing halo pad under each week group
      const padGeom = track(new THREE.RingGeometry(barWidth * 1.4, barWidth * 1.7, 32));
      const padMat = track(
        new THREE.MeshBasicMaterial({
          color: hasActivity ? 0x8dbbe8 : 0x475569,
          side: THREE.DoubleSide,
          transparent: true,
          opacity: hasActivity ? 0.28 : 0.14,
        }),
      );
      const padMesh = new THREE.Mesh(padGeom, padMat);
      padMesh.rotation.x = -Math.PI / 2;
      padMesh.position.set(groupCenterX, 0.018, 0.08);
      scene.add(padMesh);

      METRICS.forEach((spec, mIdx) => {
        const val = week[spec.key];
        const targetHeight = val > 0 ? Math.max(0.24, (val / yAxisMax) * maxBarHeight) : 0.055;
        const xPos = groupCenterX + (mIdx - 1) * barGap;
        const zPos = (mIdx - 1) * 0.06;

        const barMat = track(
          new THREE.MeshPhysicalMaterial({
            color: spec.bodyHex,
            emissive: spec.emissiveHex,
            emissiveIntensity: val > 0 ? 0.36 : 0.12,
            transparent: true,
            opacity: val > 0 ? 0.72 : 0.32,
            roughness: 0.15,
            metalness: 0.16,
            clearcoat: 0.9,
            clearcoatRoughness: 0.12,
          }),
        );

        const barMesh = new THREE.Mesh(unitBoxGeom, barMat);
        barMesh.position.set(xPos, 0.02, zPos);
        barMesh.scale.y = reducedMotion ? targetHeight : 0.015;
        barMesh.userData = { barId: `${week.week_index}-${spec.key}`, weekIndex: week.week_index, metricKey: spec.key };
        scene.add(barMesh);
        interactiveMeshes.push(barMesh);

        const edgeMat = track(
          new THREE.LineBasicMaterial({
            color: spec.edgeHex,
            transparent: true,
            opacity: val > 0 ? 0.94 : 0.38,
          }),
        );
        const edgeLines = new THREE.LineSegments(unitEdgesGeom, edgeMat);
        edgeLines.position.copy(barMesh.position);
        edgeLines.scale.y = barMesh.scale.y;
        scene.add(edgeLines);

        const capMat = track(
          new THREE.MeshBasicMaterial({
            color: spec.edgeHex,
            transparent: true,
            opacity: val > 0 ? 0.85 : 0.25,
          }),
        );
        const capMesh = new THREE.Mesh(capGeom, capMat);
        capMesh.position.set(xPos, 0.02 + barMesh.scale.y, zPos);
        scene.add(capMesh);

        barMetas.push({
          weekIndex: week.week_index,
          weekLabel: week.label,
          rangeLabel: week.range_label,
          metricKey: spec.key,
          metricLabel: spec.label,
          value: val,
          targetHeight,
          x: xPos,
          z: zPos,
          barMesh,
          barMat,
          edgeLines,
          edgeMat,
          capMesh,
          capMat,
          staggerMs: wIdx * 135,
        });
      });
    });

    const projectLabels = () => {
      if (disposed || !renderer) return;
      const cw = renderer.domElement.clientWidth || width;
      const ch = renderer.domElement.clientHeight || height;
      if (cw <= 0 || ch <= 0) return;

      const tmp = new THREE.Vector3();
      const nextBars: ProjectedBarLabel[] = barMetas.map((meta) => {
        const currentH = meta.barMesh.scale.y;
        tmp.set(meta.x, 0.02 + currentH + 0.2, meta.z);
        tmp.project(camera);
        const leftPct = ((tmp.x + 1) * 0.5) * 100;
        const topPct = ((-tmp.y + 1) * 0.5) * 100;
        const spec = METRICS.find((m) => m.key === meta.metricKey)!;
        return {
          id: `${meta.weekIndex}-${meta.metricKey}`,
          weekIndex: meta.weekIndex,
          metricKey: meta.metricKey,
          value: meta.value,
          leftPct: Math.max(4, Math.min(96, leftPct)),
          topPct: Math.max(5, Math.min(86, topPct)),
          color: spec.cssColor,
          visible: currentH > meta.targetHeight * 0.45 || meta.value === 0,
        };
      });

      const nextWeeks: ProjectedWeekLabel[] = weekCenters.map((wc) => {
        tmp.set(wc.x, -0.34, 0.72);
        tmp.project(camera);
        return {
          weekIndex: wc.weekIndex,
          label: wc.label,
          rangeLabel: wc.rangeLabel,
          leftPct: Math.max(6, Math.min(94, ((tmp.x + 1) * 0.5) * 100)),
          topPct: Math.max(68, Math.min(95, ((-tmp.y + 1) * 0.5) * 100)),
          hasActivity: wc.hasActivity,
        };
      });

      const nextTicks: ProjectedYTick[] = tickValues.map((tv) => {
        const yPos = (tv / yAxisMax) * maxBarHeight + 0.02;
        tmp.set(-gridHalfX - 0.18, yPos, -0.92);
        tmp.project(camera);
        return {
          value: tv,
          leftPct: Math.max(1.5, Math.min(18, ((tmp.x + 1) * 0.5) * 100)),
          topPct: Math.max(6, Math.min(84, ((-tmp.y + 1) * 0.5) * 100)),
        };
      });

      setProjectedBars(nextBars);
      setProjectedWeeks(nextWeeks);
      setProjectedYTicks(nextTicks);
    };

    // Raycasting for mouse hover & click/tap interaction
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2(-99, -99);

    const updateHitTest = (clientX: number, clientY: number): BarMeta | null => {
      if (!renderer) return null;
      const rect = renderer.domElement.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return null;
      pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(interactiveMeshes, false);
      if (hits.length === 0) return null;
      const hitId = hits[0].object.userData?.barId;
      return barMetas.find((m) => `${m.weekIndex}-${m.metricKey}` === hitId) || null;
    };

    const handlePointerMove = (e: PointerEvent) => {
      const hit = updateHitTest(e.clientX, e.clientY);
      if (hit && renderer) {
        renderer.domElement.style.cursor = 'pointer';
        const bid = `${hit.weekIndex}-${hit.metricKey}`;
        hoveredIdRef.current = bid;
        const spec = METRICS.find((m) => m.key === hit.metricKey)!;
        const stageRect = stageEl.getBoundingClientRect();
        setHoveredBar({
          weekIndex: hit.weekIndex,
          weekLabel: hit.weekLabel,
          rangeLabel: hit.rangeLabel,
          metricKey: hit.metricKey,
          metricLabel: hit.metricLabel,
          value: hit.value,
          color: spec.cssColor,
          clientX: e.clientX - stageRect.left,
          clientY: e.clientY - stageRect.top,
        });
      } else {
        if (renderer) renderer.domElement.style.cursor = 'default';
        hoveredIdRef.current = null;
        setHoveredBar(null);
      }
    };

    const handlePointerLeave = () => {
      if (renderer) renderer.domElement.style.cursor = 'default';
      hoveredIdRef.current = null;
      setHoveredBar(null);
    };

    const handleClick = (e: MouseEvent) => {
      const hit = updateHitTest(e.clientX, e.clientY);
      if (hit) {
        setSelectedWeekIndex((prev) => (prev === hit.weekIndex ? null : hit.weekIndex));
      }
    };

    renderer.domElement.addEventListener('pointermove', handlePointerMove);
    renderer.domElement.addEventListener('pointerleave', handlePointerLeave);
    renderer.domElement.addEventListener('click', handleClick);

    let isVisible = true;
    let rafId = 0;
    const startTime = performance.now();
    let labelFrameCounter = 0;

    const renderFrame = (now: number) => {
      if (disposed || !renderer) return;
      const elapsed = now - startTime;
      const selectedW = selectedWeekRef.current;
      const hoveredId = hoveredIdRef.current;

      // 1. Sequential bar rise animation + focus glow
      let stillRising = false;
      barMetas.forEach((meta) => {
        let h = meta.targetHeight;
        if (!reducedMotion) {
          const localT = Math.max(0, Math.min(1, (elapsed - meta.staggerMs) / 620));
          if (localT < 1) stillRising = true;
          const eased = 1 - Math.pow(1 - localT, 3);
          h = Math.max(0.015, meta.targetHeight * eased);
        }
        meta.barMesh.scale.y = h;
        meta.edgeLines.scale.y = h;
        meta.capMesh.position.y = 0.02 + h;

        const bid = `${meta.weekIndex}-${meta.metricKey}`;
        const isHovered = hoveredId === bid;
        const isSelected = selectedW === null || selectedW === meta.weekIndex;
        const baseOpacity = meta.value > 0 ? 0.72 : 0.32;
        meta.barMat.opacity = isHovered ? 0.92 : isSelected ? baseOpacity : 0.25;
        meta.barMat.emissiveIntensity = isHovered
          ? 0.85
          : (meta.value > 0 ? 0.38 : 0.12) * (isSelected ? 1.0 : 0.45);
        meta.edgeMat.opacity = isHovered ? 1.0 : isSelected ? (meta.value > 0 ? 0.94 : 0.38) : 0.25;
        meta.capMat.opacity = isHovered ? 1.0 : isSelected ? (meta.value > 0 ? 0.88 : 0.25) : 0.2;
      });

      // 2. Orbiting platform light + gentle light reflections across the bars
      if (!reducedMotion) {
        const angle = elapsed * 0.00085;
        orbitNode.position.set(Math.cos(angle) * orbitRadius, 0.04, Math.sin(angle) * orbitRadius);
        orbitTrail.rotation.z = -angle;
        orbitPointLight.position.set(Math.cos(angle) * orbitRadius, 0.42, Math.sin(angle) * orbitRadius);

        const sweepX = Math.sin(elapsed * 0.00065) * (totalSpan * 0.55 + 1.4);
        sweepLight.position.set(sweepX, 3.1, 2.3);

        ringMats.forEach((rm, idx) => {
          rm.opacity = (idx === 2 ? 0.72 : 0.38) + 0.12 * Math.sin(elapsed * 0.002 + idx * 0.9);
        });
      }

      renderer.render(scene, camera);

      if (stillRising || labelFrameCounter % 15 === 0) {
        projectLabels();
      }
      labelFrameCounter++;

      if (isVisible && !document.hidden) {
        rafId = requestAnimationFrame(renderFrame);
      } else {
        rafId = 0;
      }
    };

    projectLabels();
    if (reducedMotion) {
      renderer.render(scene, camera);
    } else {
      rafId = requestAnimationFrame(renderFrame);
    }

    const startOrResumeLoop = () => {
      if (disposed || !isVisible || document.hidden) return;
      if (reducedMotion) {
        renderer?.render(scene, camera);
        projectLabels();
      } else if (!rafId) {
        rafId = requestAnimationFrame(renderFrame);
      }
    };

    const resizeObserver = new ResizeObserver((entries) => {
      if (disposed || !renderer) return;
      const entry = entries[0];
      if (!entry) return;
      const nw = Math.max(280, Math.floor(entry.contentRect.width));
      const nh = Math.max(220, Math.floor(entry.contentRect.height));
      applyCameraLayout(nw, nh);
      renderer.setSize(nw, nh, false);
      renderer.render(scene, camera);
      projectLabels();
    });
    resizeObserver.observe(host);

    const intersectionObserver = new IntersectionObserver(
      (entries) => {
        isVisible = entries[0]?.isIntersecting ?? true;
        if (isVisible) {
          startOrResumeLoop();
        } else if (rafId) {
          cancelAnimationFrame(rafId);
          rafId = 0;
        }
      },
      { threshold: 0.05 },
    );
    intersectionObserver.observe(stageEl);

    const handleVisibility = () => {
      if (document.hidden && rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      } else if (!document.hidden) {
        startOrResumeLoop();
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      disposed = true;
      if (rafId) cancelAnimationFrame(rafId);
      resizeObserver.disconnect();
      intersectionObserver.disconnect();
      document.removeEventListener('visibilitychange', handleVisibility);
      renderer?.domElement.removeEventListener('pointermove', handlePointerMove);
      renderer?.domElement.removeEventListener('pointerleave', handlePointerLeave);
      renderer?.domElement.removeEventListener('click', handleClick);
      disposables.forEach((d) => d.dispose());
      renderer?.dispose();
      if (host && renderer?.domElement.parentNode === host) {
        host.removeChild(renderer.domElement);
      }
    };
  }, [weeks, yAxisMax, reducedMotion]);

  return (
    <section
      aria-label="Weekly Inspection Activity 3D Chart"
      className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl p-1.5 sm:p-2 shadow-sm overflow-hidden"
    >
      <div
        className="relative rounded-xl overflow-hidden text-[#F2F5F8] border border-[#8DBBE8]/30"
        style={{
          background:
            'radial-gradient(ellipse at 36% 78%, rgba(56, 189, 248, 0.16) 0%, rgba(23, 43, 73, 0.96) 44%, #101D35 100%)',
        }}
      >
        {/* Top Header Bar */}
        <div className="px-4 sm:px-6 pt-4 pb-3 border-b border-[#8DBBE8]/18 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#8DBBE8]" />
              <h3 className="text-xs sm:text-sm font-extrabold uppercase tracking-[0.12em] text-[#F2F5F8]">
                WEEKLY INSPECTION ACTIVITY
              </h3>
            </div>
            <p className="text-[11px] sm:text-xs text-[#B9C9D9] mt-0.5">
              Inspection workflow over the last {windowWeeks} weeks
              {activity?.date_range_label ? (
                <span className="text-[#8DBBE8] font-medium"> • {activity.date_range_label}</span>
              ) : null}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div
              className="inline-flex rounded-lg bg-[#0B172B]/80 border border-[#8DBBE8]/30 p-0.5 text-[11px] font-semibold"
              role="group"
              aria-label="Week window range"
            >
              <button
                type="button"
                disabled={switchingWindow}
                onClick={() => onChangeWindowWeeks(4)}
                className={`px-2.5 py-1 rounded-md transition cursor-pointer ${
                  windowWeeks === 4
                    ? 'bg-[#8DBBE8] text-[#101D35] font-bold shadow-xs'
                    : 'text-[#B9C9D9] hover:text-[#F2F5F8]'
                }`}
              >
                4 Weeks
              </button>
              <button
                type="button"
                disabled={switchingWindow || (activity != null && !activity.supports_eight_weeks)}
                title={
                  activity && !activity.supports_eight_weeks
                    ? '8-week view enables automatically once recorded history exceeds 4 weeks'
                    : 'View last 8 weeks'
                }
                onClick={() => onChangeWindowWeeks(8)}
                className={`px-2.5 py-1 rounded-md transition ${
                  activity && !activity.supports_eight_weeks
                    ? 'text-[#B9C9D9]/45 cursor-not-allowed'
                    : windowWeeks === 8
                    ? 'bg-[#8DBBE8] text-[#101D35] font-bold shadow-xs cursor-pointer'
                    : 'text-[#B9C9D9] hover:text-[#F2F5F8] cursor-pointer'
                }`}
              >
                8 Weeks
              </button>
            </div>

            {selectedWeekIndex !== null && (
              <button
                type="button"
                onClick={() => setSelectedWeekIndex(null)}
                className="px-2.5 py-1 rounded-lg border border-[#8DBBE8]/45 bg-[#172B49]/90 hover:bg-[#1E3557] text-[11px] font-semibold text-[#8DBBE8] cursor-pointer transition"
              >
                Clear Week Filter
              </button>
            )}
          </div>
        </div>

        {/* Honest History Notice (shown whenever available history < requested window) */}
        {activity?.history_notice && (
          <div className="mx-4 sm:mx-6 mt-3 px-3 py-2 rounded-lg bg-[#172B49]/80 border border-[#8DBBE8]/30 flex items-center gap-2 text-[11px] text-[#B9C9D9]">
            <History className="w-3.5 h-3.5 text-[#8DBBE8] shrink-0" />
            <span>{activity.history_notice}</span>
          </div>
        )}

        {/* Main Body: Left Interactive 3D Stage + Right Floating Metric Panels */}
        <div className="px-4 sm:px-6 pt-3 pb-4 grid grid-cols-1 lg:grid-cols-12 gap-4 items-center">
          {/* LEFT: Interactive Three.js 3D Stage */}
          <div className="lg:col-span-8 xl:col-span-9 min-w-0">
            {loading && !activity ? (
              <div className="h-[300px] sm:h-[340px] rounded-xl border border-[#8DBBE8]/20 bg-[#0B172B]/55 flex items-center justify-center text-xs text-[#B9C9D9]">
                Loading 3D Inspection Telemetry...
              </div>
            ) : webglUnsupported ? (
              /* Graceful CSS Isometric Fallback only when browser lacks WebGL */
              <div className="h-[300px] rounded-xl border border-[#8DBBE8]/25 bg-[#0B172B]/70 p-4 flex flex-col justify-between">
                <div className="text-[11px] text-[#8DBBE8] flex items-center gap-1.5">
                  <Info className="w-3.5 h-3.5" />
                  <span>WebGL unavailable — displaying compact 2.5D fallback view</span>
                </div>
                <div className="flex items-end justify-around gap-3 h-48 pt-4">
                  {weeks.map((w) => (
                    <button
                      key={w.week_index}
                      type="button"
                      onClick={() =>
                        setSelectedWeekIndex((prev) => (prev === w.week_index ? null : w.week_index))
                      }
                      className="flex flex-col items-center gap-1.5 cursor-pointer"
                    >
                      <div className="flex items-end gap-1.5 h-32">
                        {METRICS.map((m) => {
                          const v = w[m.key];
                          const hPct = yAxisMax > 0 ? Math.max(4, Math.round((v / yAxisMax) * 100)) : 4;
                          return (
                            <div key={m.key} className="flex flex-col items-center justify-end h-full">
                              <span className="text-[10px] font-bold mb-1" style={{ color: m.cssColor }}>
                                {v}
                              </span>
                              <div
                                className="w-4 rounded-t border"
                                style={{
                                  height: `${hPct}%`,
                                  background: m.badgeBg,
                                  borderColor: m.cssColor,
                                }}
                              />
                            </div>
                          );
                        })}
                      </div>
                      <div className="text-[11px] font-bold text-[#F2F5F8]">{w.label}</div>
                      <div className="text-[10px] text-[#B9C9D9]">{w.range_label}</div>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div
                ref={stageRef}
                className="relative w-full h-[290px] sm:h-[330px] lg:h-[348px] select-none overflow-hidden rounded-xl"
              >
                {/* Three.js Canvas Mount */}
                <div ref={canvasHostRef} className="w-full h-full" />

                {/* Clean Numerical Y-Axis Overlay */}
                <div className="pointer-events-none absolute inset-0">
                  {projectedYTicks.map((tick) => (
                    <div
                      key={tick.value}
                      className="absolute -translate-y-1/2 text-[10px] sm:text-[11px] font-semibold text-[#B9C9D9]/85 font-mono tabular-nums"
                      style={{ left: `${tick.leftPct}%`, top: `${tick.topPct}%` }}
                    >
                      {tick.value}
                    </div>
                  ))}

                  {/* Floating Crisp Actual Values Above Each 3D Glass Bar */}
                  {projectedBars.map((pb) => {
                    const dimmed = selectedWeekIndex !== null && selectedWeekIndex !== pb.weekIndex;
                    return (
                      <div
                        key={pb.id}
                        className="absolute -translate-x-1/2 -translate-y-1/2 font-mono font-extrabold text-[11px] sm:text-xs tabular-nums transition-opacity duration-200"
                        style={{
                          left: `${pb.leftPct}%`,
                          top: `${pb.topPct}%`,
                          color: pb.value > 0 ? pb.color : 'rgba(185,201,217,0.52)',
                          opacity: pb.visible ? (dimmed ? 0.32 : 1) : 0,
                          textShadow: '0 1px 8px rgba(16, 29, 53, 0.95)',
                        }}
                      >
                        {pb.value}
                      </div>
                    );
                  })}
                </div>

                {/* Clickable Week Labels Projected Beneath Each Group */}
                {projectedWeeks.map((pw) => {
                  const isSelected = selectedWeekIndex === pw.weekIndex;
                  return (
                    <button
                      key={pw.weekIndex}
                      type="button"
                      onClick={() =>
                        setSelectedWeekIndex((prev) => (prev === pw.weekIndex ? null : pw.weekIndex))
                      }
                      className={`absolute -translate-x-1/2 -translate-y-1/2 px-2 py-0.5 rounded-md text-center transition cursor-pointer ${
                        isSelected
                          ? 'bg-[#8DBBE8]/25 border border-[#8DBBE8]/70 text-[#F2F5F8]'
                          : 'hover:bg-[#172B49]/80 text-[#F2F5F8]/90 border border-transparent'
                      }`}
                      style={{ left: `${pw.leftPct}%`, top: `${pw.topPct}%` }}
                    >
                      <div className="text-[10px] sm:text-[11px] font-bold leading-tight whitespace-nowrap">
                        {pw.label}
                      </div>
                      <div className="text-[9px] text-[#B9C9D9]/80 leading-tight whitespace-nowrap hidden sm:block">
                        {pw.rangeLabel}
                      </div>
                    </button>
                  );
                })}

                {/* Interactive Floating Glass Hover Tooltip */}
                {hoveredBar && (
                  <div
                    role="status"
                    className="pointer-events-none absolute z-20 px-3 py-2 rounded-xl border border-[#8DBBE8]/55 bg-[#101D35]/92 backdrop-blur-md shadow-[0_10px_28px_rgba(0,0,0,0.45)] text-xs min-w-[175px]"
                    style={{
                      left: Math.min(
                        Math.max(12, hoveredBar.clientX + 14),
                        Math.max(12, (stageRef.current?.clientWidth || 320) - 195),
                      ),
                      top: Math.max(10, hoveredBar.clientY - 78),
                    }}
                  >
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#8DBBE8]">
                      {hoveredBar.weekLabel} • {hoveredBar.rangeLabel}
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-3">
                      <span className="text-[#F2F5F8]/90 font-medium">{hoveredBar.metricLabel}</span>
                      <span className="font-mono font-extrabold text-sm" style={{ color: hoveredBar.color }}>
                        {hoveredBar.value}
                      </span>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* RIGHT: Three Compact Floating Glass Summary Panels */}
          <div className="lg:col-span-4 xl:col-span-3 min-w-0 grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-1 gap-2.5">
            {METRICS.map((spec) => {
              const Icon = spec.icon;
              const totalVal = displayTotals[spec.key];
              const weekVal = selectedWeekData ? selectedWeekData[spec.key] : null;

              return (
                <div
                  key={spec.key}
                  className="rounded-xl px-3.5 py-3 border backdrop-blur-md flex items-center justify-between gap-3 transition"
                  style={{
                    background: 'linear-gradient(135deg, rgba(23, 43, 73, 0.86) 0%, rgba(16, 29, 53, 0.92) 100%)',
                    borderColor: spec.badgeBorder,
                    boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.06), 0 6px 20px rgba(6, 12, 24, 0.32)',
                  }}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div
                      className="w-9 h-9 rounded-lg border flex items-center justify-center shrink-0"
                      style={{
                        backgroundColor: spec.badgeBg,
                        borderColor: spec.badgeBorder,
                      }}
                    >
                      <Icon className={`w-4 h-4 ${spec.textAccent}`} />
                    </div>
                    <div className="min-w-0">
                      <div className="text-[11px] font-bold text-[#F2F5F8] leading-snug">
                        Total {spec.label}
                      </div>
                      <div className="text-[10px] text-[#B9C9D9]/80 leading-tight">
                        Last {windowWeeks} weeks total
                        {selectedWeekData && weekVal !== null ? (
                          <span className={`ml-1.5 font-semibold ${spec.textAccent}`}>
                            • {selectedWeekData.label}: {weekVal}
                          </span>
                        ) : null}
                      </div>
                    </div>
                  </div>
                  <div className={`text-xl font-extrabold font-mono tabular-nums shrink-0 ${spec.textAccent}`}>
                    {totalVal}
                  </div>
                </div>
              );
            })}

            {/* Compact Week Quick-Selector Pills on Mobile/Tablet */}
            <div className="sm:col-span-3 lg:col-span-1 flex flex-wrap items-center gap-1 pt-0.5">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[#B9C9D9]/75 inline-flex items-center gap-1 mr-0.5">
                <Layers className="w-3 h-3 text-[#8DBBE8]" /> Focus:
              </span>
              {weeks.map((w) => {
                const active = selectedWeekIndex === w.week_index;
                return (
                  <button
                    key={w.week_index}
                    type="button"
                    onClick={() => setSelectedWeekIndex((prev) => (prev === w.week_index ? null : w.week_index))}
                    className={`px-1.5 py-0.5 rounded-md text-[10px] font-semibold border transition cursor-pointer whitespace-nowrap ${
                      active
                        ? 'bg-[#8DBBE8] text-[#101D35] border-[#8DBBE8] font-bold'
                        : 'bg-[#172B49]/75 text-[#B9C9D9] border-[#8DBBE8]/25 hover:border-[#8DBBE8]/60 hover:text-[#F2F5F8]'
                    }`}
                  >
                    {w.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Bottom Compact Legend */}
        <div className="px-4 sm:px-6 py-2.5 border-t border-[#8DBBE8]/15 bg-[#0B172B]/55 flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <div className="flex flex-wrap items-center gap-4 sm:gap-6">
            {METRICS.map((spec) => (
              <div key={spec.key} className="inline-flex items-center gap-2 text-[#F2F5F8]/90 font-medium">
                <span
                  className="w-2.5 h-2.5 rounded-xs border inline-block"
                  style={{
                    backgroundColor: spec.cssColor,
                    borderColor: '#F2F5F8',
                    boxShadow: `0 0 8px ${spec.cssColor}`,
                  }}
                />
                <span>{spec.label}</span>
              </div>
            ))}
          </div>
          <div className="text-[10px] text-[#B9C9D9]/75">
            {reducedMotion
              ? 'Reduced motion active • Hover or tap a week to inspect counts'
              : 'Hover bars for details • Click a week to filter totals'}
          </div>
        </div>
      </div>
    </section>
  );
};
