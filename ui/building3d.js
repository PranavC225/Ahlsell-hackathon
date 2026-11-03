// 3D building viewer: a facade-textured building shell around a procedural installation model
// (heating, water, drainage, ventilation, vents), modelled after the elevation and installation
// images in ui/img/building/. Drag to rotate, scroll to zoom, right-drag (or two fingers) to move.
// Zooming in turns the shell to glass and reveals the installations ("what the building consists of").
import * as THREE from 'three';
import { OrbitControls } from './vendor/three/OrbitControls.js';

export const SYSTEMS = [
  { key: 'heating', name: 'Heating', color: '#e4337a', q: '' },
  { key: 'return', name: 'Heating return', color: '#f2c230', q: '' },
  { key: 'water', name: 'Cold water', color: '#2f6fe0', q: 'ventil' },
  { key: 'drain', name: 'Drainage', color: '#b8742a', q: 'rör' },
  { key: 'vent', name: 'Ventilation', color: '#5fc9c0', q: 'ventilation' },
  { key: 'stack', name: 'Vent pipes', color: '#6cc04a', q: '' },
  { key: 'units', name: 'Units & radiators', color: '#8c8f96', q: 'pump' },
];

const W = 10, H = 8, D = 6;                      // building width, height, depth (scene units)
const LEVELS = [0.3, 1.6, 3.2, 4.8, 6.4];         // basement + four storeys

function rng(seed) { return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646; }

function sideTexture() {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 410;
  const g = c.getContext('2d');
  g.fillStyle = '#f1e9cf'; g.fillRect(0, 0, 512, 410);
  g.fillStyle = '#a7a9ae'; g.fillRect(0, 330, 512, 80);            // basement band
  g.strokeStyle = '#d9d0b4'; g.lineWidth = 2;
  for (let y of [85, 165, 245, 325]) { g.beginPath(); g.moveTo(0, y); g.lineTo(512, y); g.stroke(); }
  g.fillStyle = '#9ea2a9';
  for (let f = 0; f < 4; f++) for (let i = 0; i < 4; i++) g.fillRect(50 + i * 120, 20 + f * 80, 44, 52);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function makeShell(facadeTex) {
  const group = new THREE.Group();
  const side = sideTexture();
  const mk = (map) => new THREE.MeshStandardMaterial({ map, roughness: 0.85, metalness: 0.0, transparent: true, opacity: 1 });
  // BoxGeometry face order: +x, -x, +y, -y, +z (front), -z (back)
  const roofMat = new THREE.MeshStandardMaterial({ color: '#c9ccd3', roughness: 0.7, transparent: true, opacity: 1 });
  const mats = [mk(side), mk(side), roofMat, roofMat.clone(), mk(facadeTex), mk(facadeTex)];
  const box = new THREE.Mesh(new THREE.BoxGeometry(W, H, D), mats);
  box.position.y = H / 2;
  box.castShadow = true;
  group.add(box);
  // roof slab, parapet and rooftop units, as on the elevation
  const roofish = new THREE.MeshStandardMaterial({ color: '#b6bac3', roughness: 0.6, transparent: true, opacity: 1 });
  const slab = new THREE.Mesh(new THREE.BoxGeometry(W + 0.3, 0.18, D + 0.3), roofish);
  slab.position.y = H + 0.09; group.add(slab);
  [[-3.6, 0.5, 0.55], [0.1, 0.6, 0.7], [0.95, 0.75, 0.3], [2.4, 0.55, 0.6], [4.2, 0.35, 0.3]].forEach(([x, h, w], i) => {
    const b = new THREE.Mesh(new THREE.BoxGeometry(w * 1.6, h, w * 1.6), roofish);
    b.position.set(x, H + 0.18 + h / 2, i % 2 ? -0.8 : 0.6); group.add(b);
  });
  // glass-like floor slabs, only visible when the shell turns to glass
  const floorMat = new THREE.MeshStandardMaterial({ color: '#dfe4ee', transparent: true, opacity: 0, depthWrite: false });
  LEVELS.slice(1).forEach((y) => { const s = new THREE.Mesh(new THREE.BoxGeometry(W - 0.1, 0.04, D - 0.1), floorMat); s.position.y = y; group.add(s); });
  group.userData = { faceMats: [...mats, roofish], floorMat };
  return group;
}

function makeInstallations() {
  const group = new THREE.Group();
  const bySystem = {};
  const mat = {};
  SYSTEMS.forEach((s) => {
    mat[s.key] = new THREE.MeshStandardMaterial({ color: s.color, roughness: 0.35, metalness: 0.25, transparent: true,
      opacity: s.key === 'vent' ? 0.55 : 1 });
    mat[s.key].userData.base = s.key === 'vent' ? 0.55 : 1;
    bySystem[s.key] = new THREE.Group(); bySystem[s.key].userData.system = s.key; group.add(bySystem[s.key]);
  });
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  function pipe(sys, pts, r) {
    const path = new THREE.CurvePath();
    for (let i = 0; i < pts.length - 1; i++) path.add(new THREE.LineCurve3(pts[i], pts[i + 1]));
    const segs = Math.max(8, pts.length * 6);
    const m = new THREE.Mesh(new THREE.TubeGeometry(path, segs, r, 10, false), mat[sys]);
    bySystem[sys].add(m);
    pts.slice(1, -1).forEach((p) => { const j = new THREE.Mesh(new THREE.SphereGeometry(r * 1.15, 12, 10), mat[sys]); j.position.copy(p); bySystem[sys].add(j); });
    return m;
  }
  function box(sys, [x, y, z], [w, h, d], color, opacity) {
    let material = mat[sys];
    if (color) { material = new THREE.MeshStandardMaterial({ color, roughness: 0.5, transparent: true, opacity: opacity ?? 1 }); material.userData.base = opacity ?? 1; }
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
    m.position.set(x, y, z); bySystem[sys].add(m); return m;
  }
  const rand = rng(7);
  // risers: two shafts with heating, return, cold water and vent pipe side by side
  for (const sx of [-3.4, 3.4]) {
    pipe('heating', [V(sx, 0.4, -1.2), V(sx, LEVELS[4] + 0.4, -1.2)], 0.06);
    pipe('return', [V(sx + 0.18, 0.4, -1.2), V(sx + 0.18, LEVELS[4] + 0.4, -1.2)], 0.06);
    pipe('water', [V(sx + 0.36, 0.2, -1.2), V(sx + 0.36, LEVELS[4] + 0.6, -1.2)], 0.05);
    pipe('stack', [V(sx - 0.2, 0.2, -1.0), V(sx - 0.2, H + 0.9, -1.0)], 0.06);
    pipe('stack', [V(sx - 0.45, 1.6, -0.8), V(sx - 0.45, H + 0.9, -0.8)], 0.05);
    [-0.2, -0.45].forEach((dx, i) => box('stack', [sx + dx, H + 0.95, i ? -0.8 : -1.0], [0.16, 0.12, 0.16]));
  }
  // main drainage stack through the stair core, out at the roof
  pipe('drain', [V(0.5, -0.4, -0.2), V(0.5, H + 0.6, -0.2)], 0.2);
  pipe('drain', [V(0.5, -0.4, -0.2), V(0.5, -0.4, 2.0), V(0.5, -0.9, 3.4)], 0.14);
  // per storey: heating loops along both facades with radiators under the windows, water branches, drains
  LEVELS.slice(1).forEach((y, fi) => {
    const hy = y + 0.25;
    for (const sx of [-1, 1]) {
      const x0 = sx * 3.4, xEnd = sx * 4.6, xIn = sx * 1.4;
      for (const zf of [2.55, -2.55]) {
        pipe('heating', [V(x0, hy, -1.2), V(x0, hy, zf), V(xEnd, hy, zf), V(xEnd, hy, zf * 0.92), V(xIn, hy, zf * 0.92)], 0.045);
        pipe('return', [V(x0 + 0.18 * sx, hy + 0.12, -1.2), V(x0 + 0.18 * sx, hy + 0.12, zf * 0.96), V(xIn, hy + 0.12, zf * 0.96)], 0.035);
        [1.9, 2.9, 4.1].forEach((rx) => box('units', [sx * rx, hy + 0.32, zf * 1.02], [0.7, 0.42, 0.08]));
      }
      pipe('water', [V(x0 + 0.36 * sx, y + 0.9, -1.2), V(sx * 2.2, y + 0.9, -1.2), V(sx * 2.2, y + 0.9, 0.9), V(sx * 1.3, y + 0.9, 0.9)], 0.04);
      pipe('drain', [V(sx * 2.0, y + 0.1, 1.2), V(0.7, y + 0.1, 1.2), V(0.7, y + 0.1, -0.2)], 0.08);
    }
    // ventilation duct under the ceiling, with branches to the rooms
    const vy = y + 1.25;
    pipe('vent', [V(-4.4, vy, 0.7), V(4.4, vy, 0.7)], 0.16);
    [-3.6, -2.2, 2.2, 3.6].forEach((bx) => pipe('vent', [V(bx, vy, 0.7), V(bx, vy, 1.9 + rand() * 0.4)], 0.09));
    box('units', [-1.6, vy, 0.7], [0.7, 0.32, 0.5]);   // dampers / silencers
    box('units', [1.6, vy, 0.7], [0.7, 0.32, 0.5]);
  });
  // ventilation shafts up to the roof hoods
  for (const vx of [-1.9, 1.9]) {
    pipe('vent', [V(vx, LEVELS[1] + 1.25, 0.7), V(vx, H + 0.6, 0.7)], 0.2);
    box('return', [vx, H + 0.85, 0.7], [0.55, 0.55, 0.55], '#e8b923');
  }
  // basement plant: heat exchanger, tank, air handling unit, pump
  box('units', [0.4, 0.75, 1.0], [1.4, 1.1, 1.0], '#9a9da5');
  box('units', [-3.4, 0.7, 1.4], [1.4, 1.0, 1.2], '#e9d86a', 0.55);
  box('water', [2.8, 0.85, 1.2], [1.8, 0.55, 0.8], '#3456d8');
  pipe('heating', [V(0.4, 1.3, 1.0), V(0.4, 1.3, -1.2), V(-3.4, 1.3, -1.2)], 0.11);
  pipe('return', [V(0.9, 1.1, 1.0), V(0.9, 1.1, -1.0), V(3.4, 1.1, -1.0), V(3.4, 0.4, -1.2)], 0.1);
  pipe('stack', [V(-0.2, 1.0, 1.0), V(-0.2, 1.0, 2.4), V(-2.6, 1.0, 2.4)], 0.1);
  pipe('water', [V(1.9, 0.85, 1.2), V(1.1, 0.85, 1.2)], 0.12);
  pipe('water', [V(-4.6, 0.2, 2.6), V(-4.6, 0.2, -1.2), V(3.76, 0.2, -1.2)], 0.06);
  return { group, bySystem, mats: Object.values(mat) };
}

export function mount(container, opts = {}) {
  const width = () => container.clientWidth, height = () => container.clientHeight;
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(width(), height());
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.shadowMap.enabled = true;
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, width() / height(), 0.1, 200);
  camera.position.set(17, 9, 22);
  scene.add(new THREE.HemisphereLight('#ffffff', '#c9ccd6', 1.6));
  const sun = new THREE.DirectionalLight('#ffffff', 1.7);
  sun.position.set(12, 20, 14); sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -12, right: 12, top: 12, bottom: -12 });
  scene.add(sun);
  // soft contact shadow on a floor that blends into the card
  const ground = new THREE.Mesh(new THREE.CircleGeometry(16, 64), new THREE.ShadowMaterial({ opacity: 0.18 }));
  ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);

  const facade = new THREE.TextureLoader().load(opts.facade || 'img/building/facade.jpg');
  facade.colorSpace = THREE.SRGBColorSpace;
  const shell = makeShell(facade);
  const inst = makeInstallations();
  scene.add(shell); scene.add(inst.group);
  inst.group.traverse((o) => { if (o.isMesh) o.castShadow = true; });

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 3.8, 0);
  controls.enableDamping = true;
  controls.minDistance = 11; controls.maxDistance = 45;
  controls.maxPolarAngle = Math.PI * 0.495;
  controls.autoRotate = true; controls.autoRotateSpeed = 0.8;
  controls.screenSpacePanning = true;
  controls.update();

  let mode = 'auto';            // auto (zoom reveals) | shell | inside
  let isolated = null;          // system key or null
  let reveal = 0;
  const onChange = opts.onChange || (() => {});
  controls.addEventListener('start', () => { if (controls.autoRotate) { controls.autoRotate = false; onChange({ playing: false }); } });

  function applyReveal(target) {
    reveal += (target - reveal) * 0.12;
    const shellOpacity = 1 - 0.88 * reveal;
    shell.userData.faceMats.forEach((m) => { m.opacity = shellOpacity; m.depthWrite = shellOpacity > 0.95; });
    shell.userData.floorMat.opacity = 0.18 * reveal;
    inst.group.visible = reveal > 0.02;
    Object.entries(inst.bySystem).forEach(([k, g]) => {
      const on = !isolated || isolated === k;
      g.traverse((o) => { if (o.isMesh) { o.material.opacity = (o.material.userData.base ?? 1) * reveal * (on ? 1 : 0.08); o.material.depthWrite = on && reveal > 0.95; } });
    });
  }
  let raf = 0, lastRevealState = null;
  function frame() {
    raf = requestAnimationFrame(frame);
    controls.update();
    const dist = camera.position.distanceTo(controls.target);
    const target = mode === 'shell' ? 0 : mode === 'inside' ? 1 : Math.min(1, Math.max(0, (26 - dist) / 8));
    applyReveal(target);
    const state = reveal > 0.5 ? 'inside' : 'shell';
    if (state !== lastRevealState) { lastRevealState = state; onChange({ reveal: state }); }
    renderer.render(scene, camera);
  }
  frame();
  const ro = new ResizeObserver(() => { camera.aspect = width() / height(); camera.updateProjectionMatrix(); renderer.setSize(width(), height()); });
  ro.observe(container);

  function flyTo(dist) {
    const dir = camera.position.clone().sub(controls.target).normalize();
    const from = camera.position.clone(), to = controls.target.clone().add(dir.multiplyScalar(dist));
    const t0 = performance.now();
    const step = (t) => { const k = Math.min(1, (t - t0) / 700); const e = 1 - Math.pow(1 - k, 3); camera.position.lerpVectors(from, to, e); if (k < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  }
  return {
    setMode(m) { mode = m; if (m === 'inside' && camera.position.distanceTo(controls.target) > 22) flyTo(18); if (m === 'shell') flyTo(28); },
    zoomInside() { mode = 'auto'; flyTo(16); },
    reset() { mode = 'auto'; isolated = null; controls.target.set(0, 3.8, 0); flyTo(30); },
    isolate(key) { isolated = isolated === key ? null : key; if (isolated && reveal < 0.5) { mode = 'inside'; flyTo(18); } return isolated; },
    togglePlay() { controls.autoRotate = !controls.autoRotate; onChange({ playing: controls.autoRotate }); return controls.autoRotate; },
    dispose() {
      cancelAnimationFrame(raf); ro.disconnect(); controls.dispose(); renderer.dispose();
      scene.traverse((o) => { if (o.geometry) o.geometry.dispose(); });
      renderer.domElement.remove();
    },
  };
}
