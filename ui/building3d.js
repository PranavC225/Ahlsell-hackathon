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


// ------------------------------------------------------------------ the room (click the building to enter)
// A sunny, minimal living room. Fittings Ahlsell sells are clickable (userData.item); decor items that
// Ahlsell does not sell point to a related fitting (e.g. floor protectors for the chair).
function canvasTex(w, h, draw) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
function makeRoom() {
  const g = new THREE.Group();
  const clickables = [];
  const RW = 6, RD = 5, RH = 2.8;
  const std = (color, extra) => new THREE.MeshStandardMaterial({ color, roughness: 0.8, ...(extra || {}) });
  const add = (mesh, item, pos, rot) => {
    if (pos) mesh.position.set(...pos);
    if (rot) mesh.rotation.set(...rot);
    mesh.castShadow = true; mesh.receiveShadow = true;
    if (item) { mesh.userData.item = item; clickables.push(mesh); }
    g.add(mesh); return mesh;
  };
  const box = (w, h, d, mat, pos, item, rot) => add(new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat), item, pos, rot);
  const tube = (pts, r, mat, item) => {
    const path = new THREE.CurvePath();
    for (let i = 0; i < pts.length - 1; i++) path.add(new THREE.LineCurve3(new THREE.Vector3(...pts[i]), new THREE.Vector3(...pts[i + 1])));
    add(new THREE.Mesh(new THREE.TubeGeometry(path, pts.length * 8, r, 10, false), mat), item);
    pts.slice(1, -1).forEach((q) => add(new THREE.Mesh(new THREE.SphereGeometry(r, 10, 8), mat), item, q));
  };
  const cyl = (rt, rb, h, mat, pos, item, rot, seg) => add(new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, seg || 24), mat), item, pos, rot);
  // floor (warm planks), rug, walls, ceiling
  const floorTex = canvasTex(512, 512, (x, w, h) => {
    x.fillStyle = '#c99f72'; x.fillRect(0, 0, w, h);
    for (let i = 0; i < 16; i++) { x.fillStyle = i % 2 ? '#c4976a' : '#cfa679'; x.fillRect(0, i * 32, w, 31); x.fillStyle = 'rgba(80,50,20,.25)'; x.fillRect(((i * 197) % w), i * 32, 2, 32); }
  });
  floorTex.wrapS = floorTex.wrapT = THREE.RepeatWrapping; floorTex.repeat.set(2, 2);
  const floor = add(new THREE.Mesh(new THREE.PlaneGeometry(RW, RD), new THREE.MeshStandardMaterial({ map: floorTex, roughness: 0.7 })), null, [0, 0, 0], [-Math.PI / 2, 0, 0]);
  floor.castShadow = false;
  const rugTex = canvasTex(256, 256, (x, w, h) => {
    x.fillStyle = '#e8dcc6'; x.fillRect(0, 0, w, h);
    for (let i = 0; i < 2500; i++) { x.fillStyle = `rgba(150,120,90,${Math.random() * 0.12})`; x.fillRect(Math.random() * w, Math.random() * h, 2, 2); }
    x.strokeStyle = '#d6c6aa'; x.lineWidth = 6; x.strokeRect(8, 8, w - 16, h - 16);
  });
  const rug = add(new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.02, 1.8), new THREE.MeshStandardMaterial({ map: rugTex, roughness: 1 })), 'rug', [0.1, 0.012, 0.3]);
  rug.castShadow = false;
  const wallMat = std('#f3eee6', { roughness: 0.95 });
  box(RW, RH, 0.1, wallMat, [0, RH / 2, -RD / 2]).castShadow = false;           // back wall (window wall)
  box(0.1, RH, RD, wallMat, [-RW / 2, RH / 2, 0]).castShadow = false;           // left wall
  box(0.1, RH, RD, wallMat, [RW / 2, RH / 2, 0]).castShadow = false;            // right wall
  box(RW, 0.08, RD, std('#f7f4ef'), [0, RH + 0.04, 0]).castShadow = false;      // ceiling
  box(RW, 0.08, 0.04, std('#e9e2d6'), [0, 0.04, -RD / 2 + 0.07]);              // skirting
  // window with bright daylight, frame and handle
  const win = { x0: -2.1, x1: 0.7, y0: 0.55, y1: 2.45 };
  const wx = (win.x0 + win.x1) / 2, wy = (win.y0 + win.y1) / 2;
  add(new THREE.Mesh(new THREE.PlaneGeometry(win.x1 - win.x0, win.y1 - win.y0), new THREE.MeshBasicMaterial({ color: '#fffaf0' })), null, [wx, wy, -RD / 2 + 0.06]);
  const frameMat = std('#ffffff', { roughness: 0.5 });
  [[wx, win.y1, win.x1 - win.x0 + 0.1, 0.06], [wx, win.y0, win.x1 - win.x0 + 0.1, 0.06], [wx, wy, win.x1 - win.x0, 0.04]].forEach(([x, y, w, h]) => box(w, h, 0.06, frameMat, [x, y, -RD / 2 + 0.09]));
  [win.x0, wx, win.x1].forEach((x) => box(0.05, win.y1 - win.y0, 0.06, frameMat, [x, wy, -RD / 2 + 0.09]));
  const whiteGloss = std('#fbfbfb', { roughness: 0.35 });
  box(0.05, 0.1, 0.012, whiteGloss, [wx + 0.09, wy - 0.15, -RD / 2 + 0.125], 'window_handle');     // base plate
  box(0.022, 0.022, 0.05, whiteGloss, [wx + 0.09, wy - 0.15, -RD / 2 + 0.15], 'window_handle');    // neck
  box(0.03, 0.12, 0.022, whiteGloss, [wx + 0.09, wy - 0.15, -RD / 2 + 0.18], 'window_handle');     // T grip
  // curtain rail + sheer curtains (wavy, translucent)
  const railMat = std('#f7f7f7', { roughness: 0.3, metalness: 0.1 });
  const zr = -RD / 2 + 0.22, zw = -RD / 2 + 0.06, xl = wx - 1.8, xr = wx + 1.6;
  tube([[xl, 2.62, zw], [xl, 2.62, zr], [xr, 2.62, zr], [xr, 2.62, zw]], 0.014, railMat, 'curtain_rail');
  [xl + 0.25, wx - 0.1, xr - 0.25].forEach((x) => box(0.035, 0.05, 0.03, std('#c9ccd1', { metalness: 0.6, roughness: 0.35 }), [x, 2.64, zw + 0.02], 'curtain_rail'));  // wall brackets
  const sheer = new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 1, transparent: true, opacity: 0.62, side: THREE.DoubleSide, emissive: '#fff6e6', emissiveIntensity: 0.25 });
  [[-2.2, -1.0], [-0.5, 1.1]].forEach(([a, b]) => {
    const geo = new THREE.PlaneGeometry(b - a, 2.55, 48, 1);
    const p = geo.attributes.position;
    for (let i = 0; i < p.count; i++) p.setZ(i, Math.sin((p.getX(i) + 5) * 11) * 0.05);
    geo.computeVertexNormals();
    add(new THREE.Mesh(geo, sheer), 'curtain_rail', [(a + b) / 2, 1.33, -RD / 2 + 0.24]).castShadow = false;
  });
  // wall shelves (oak) with brackets, vase with dry grass, small plant, frames
  const oak = std('#b98b5e', { roughness: 0.6 });
  [[1.65, 2.05], [1.65, 1.45]].forEach(([x, y]) => {
    box(1.0, 0.03, 0.25, std('#f6f6f3', { roughness: 0.55 }), [x + 0.35, y, -RD / 2 + 0.175], 'shelf');
    [x - 0.05, x + 0.75].forEach((bx) => {
      const bm = std('#f2f2f2', { roughness: 0.4 });
      box(0.018, 0.2, 0.012, bm, [bx, y - 0.115, -RD / 2 + 0.06], 'shelf_bracket');                  // vertical arm on the wall
      box(0.018, 0.012, 0.2, bm, [bx, y - 0.021, -RD / 2 + 0.15], 'shelf_bracket');                  // horizontal arm under the shelf
      box(0.014, 0.012, 0.2, bm, [bx, y - 0.09, -RD / 2 + 0.11], 'shelf_bracket', [Math.PI / 4.2, 0, 0]);  // diagonal brace
    });
  });
  cyl(0.05, 0.07, 0.18, std('#d8c3a5'), [1.75, 2.16, -RD / 2 + 0.17], null);
  for (let i = 0; i < 9; i++) cyl(0.004, 0.004, 0.45, std('#d9c08a'), [1.75 + (i - 4) * 0.012, 2.45, -RD / 2 + 0.17], null, [0, 0, (i - 4) * 0.06], 4);
  cyl(0.06, 0.05, 0.1, std('#e8e2d8'), [2.25, 2.12, -RD / 2 + 0.17]);
  for (let i = 0; i < 7; i++) add(new THREE.Mesh(new THREE.SphereGeometry(0.06, 8, 6), std('#5f7f4a')), null, [2.25 + Math.sin(i) * 0.08, 2.24 + (i % 3) * 0.04, -RD / 2 + 0.17 + Math.cos(i) * 0.05]).scale.set(1.4, 0.5, 0.8);
  box(0.36, 0.28, 0.02, std('#f4efe6'), [1.75, 1.62, -RD / 2 + 0.12]);
  box(0.3, 0.22, 0.015, std('#e3d6c2'), [1.75, 1.62, -RD / 2 + 0.135]);
  box(0.26, 0.3, 0.02, std('#efefef'), [2.2, 1.63, -RD / 2 + 0.12]);
  // framed picture on the right wall
  box(0.02, 0.05, 0.035, std('#fbfaf6'), [RW / 2 - 0.06, 2.3, -1.2], 'picture_hook');               // the hook
  tube([[RW / 2 - 0.08, 2.17, -1.48], [RW / 2 - 0.075, 2.29, -1.2], [RW / 2 - 0.08, 2.17, -0.92]], 0.003, std('#9aa0a8', { metalness: 0.6 }), 'picture_hook');
  box(0.03, 0.85, 0.62, std('#a27a52'), [RW / 2 - 0.07, 1.75, -1.2], 'picture_hook');
  box(0.02, 0.75, 0.52, std('#f6f3ee'), [RW / 2 - 0.09, 1.75, -1.2], 'picture_hook');
  box(0.01, 0.5, 0.3, std('#d4c7b3'), [RW / 2 - 0.1, 1.78, -1.2], 'picture_hook');
  // round mirror on the left wall
  box(0.008, 0.6, 0.6, new THREE.MeshStandardMaterial({ color: '#e9eff5', metalness: 0.15, roughness: 0.1, emissive: '#cfd8e2', emissiveIntensity: 0.35 }), [-RW / 2 + 0.06, 1.75, -1.55], 'mirror');
  [[0.31, 0.2], [0.31, -0.2], [-0.31, 0.2], [-0.31, -0.2]].forEach(([dy, dz]) => box(0.016, 0.03, 0.05, std('#c4c8ce', { metalness: 0.7, roughness: 0.3 }), [-RW / 2 + 0.065, 1.75 + dy, -1.55 + dz], 'mirror'));
  // low sideboard on the left with drawer handles, plant on it
  const dark = std('#6b4a2e', { roughness: 0.6 });
  box(0.42, 0.5, 1.8, dark, [-RW / 2 + 0.27, 0.25, -0.6]);
  const nickel = std('#c9ccd0', { metalness: 0.75, roughness: 0.3 });
  [-1.15, -0.6, -0.05].forEach((z) => tube([[-RW / 2 + 0.48, 0.38, z - 0.065], [-RW / 2 + 0.52, 0.38, z - 0.045], [-RW / 2 + 0.52, 0.38, z + 0.045], [-RW / 2 + 0.48, 0.38, z + 0.065]], 0.007, nickel, 'drawer_handle'));
  cyl(0.13, 0.1, 0.22, std('#c0703f'), [-RW / 2 + 0.3, 0.61, -0.25]);
  for (let i = 0; i < 9; i++) {
    const leaf = add(new THREE.Mesh(new THREE.SphereGeometry(0.16, 10, 8), std(i % 2 ? '#3f6b3a' : '#557f45')), null, [-RW / 2 + 0.3 + Math.sin(i * 1.7) * 0.18, 0.95 + i * 0.07, -0.25 + Math.cos(i * 1.7) * 0.18]);
    leaf.scale.set(0.35, 1.3, 0.12); leaf.rotation.set(Math.sin(i) * 0.6, i, Math.cos(i) * 0.5);
  }
  // plant on a small stool by the window
  cyl(0.2, 0.2, 0.03, oak, [-2.35, 0.55, -1.7]);
  [[-0.1, -0.1], [0.1, -0.1], [-0.1, 0.1], [0.1, 0.1]].forEach(([dx, dz]) => cyl(0.012, 0.012, 0.55, oak, [-2.35 + dx, 0.27, -1.7 + dz]));
  cyl(0.1, 0.08, 0.2, std('#f1ece4'), [-2.35, 0.67, -1.7]);
  for (let i = 0; i < 7; i++) { const l = add(new THREE.Mesh(new THREE.SphereGeometry(0.12, 8, 6), std('#4d7a40')), null, [-2.35 + Math.sin(i * 2.1) * 0.15, 0.95 + (i % 3) * 0.12, -1.7 + Math.cos(i * 2.1) * 0.15]); l.scale.set(0.4, 1.2, 0.15); l.rotation.set(0.4, i, 0.3); }
  // wooden chair with cane seat
  const chair = new THREE.Group(); chair.position.set(0.95, 0, -1.25); chair.rotation.y = -0.45; g.add(chair);
  const ch = (w, h, d, mat, pos, rot) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat); m.position.set(...pos); if (rot) m.rotation.set(...rot); m.castShadow = true; m.userData.item = 'chair'; clickables.push(m); chair.add(m); };
  const cane = std('#d9b98a', { roughness: 0.9 });
  [[-0.25, -0.22], [0.25, -0.22], [-0.25, 0.22], [0.25, 0.22]].forEach(([x, z]) => ch(0.04, 0.42, 0.04, oak, [x, 0.21, z]));
  ch(0.56, 0.05, 0.5, cane, [0, 0.43, 0]);
  ch(0.04, 0.42, 0.04, oak, [-0.25, 0.66, -0.22], [-0.2, 0, 0]); ch(0.04, 0.42, 0.04, oak, [0.25, 0.66, -0.22], [-0.2, 0, 0]);
  ch(0.5, 0.26, 0.03, cane, [0, 0.72, -0.26], [-0.2, 0, 0]);
  [-0.29, 0.29].forEach((x) => ch(0.05, 0.03, 0.5, oak, [x, 0.62, 0]));
  // white sofa along the right wall
  const linen = std('#f4f1ec', { roughness: 1 });
  box(0.9, 0.42, 2.3, linen, [RW / 2 - 0.55, 0.21, 0.6], 'sofa');
  box(0.25, 0.45, 2.3, linen, [RW / 2 - 0.22, 0.62, 0.6], 'sofa');
  [-0.45, 1.65].forEach((z) => box(0.9, 0.3, 0.2, linen, [RW / 2 - 0.55, 0.55, z], 'sofa'));
  box(0.7, 0.14, 1.0, std('#faf8f4', { roughness: 1 }), [RW / 2 - 0.55, 0.49, 0.2], 'sofa');
  box(0.7, 0.14, 1.0, std('#faf8f4', { roughness: 1 }), [RW / 2 - 0.55, 0.49, 1.15], 'sofa');
  // door on the left wall near the front, with handle, door stop and a hook rail
  box(0.06, 2.05, 0.9, std('#efe9df'), [-RW / 2 + 0.06, 1.025, 1.65]);
  box(0.03, 0.03, 0.14, std('#cfcfcf', { metalness: 0.8, roughness: 0.25 }), [-RW / 2 + 0.12, 1.0, 1.3], 'door_handle');
  cyl(0.025, 0.025, 0.08, std('#cfcfcf', { metalness: 0.8, roughness: 0.25 }), [-RW / 2 + 0.11, 1.0, 1.24], 'door_handle', [0, 0, Math.PI / 2]);
  cyl(0.024, 0.032, 0.05, std('#8f8fa3', { roughness: 0.9 }), [-RW / 2 + 0.6, 0.025, 0.95], 'door_stop');
  box(0.03, 0.08, 0.6, std('#e4c99d', { roughness: 0.7 }), [-RW / 2 + 0.07, 1.6, 0.55], 'hook_rail');
  [0.33, 0.48, 0.63, 0.78].forEach((z) => tube([[-RW / 2 + 0.09, 1.6, z], [-RW / 2 + 0.15, 1.6, z], [-RW / 2 + 0.17, 1.64, z]], 0.006, std('#d6d9dd', { metalness: 0.85, roughness: 0.25 }), 'hook_rail'));
  // warm daylight through the window
  const lights = new THREE.Group();
  lights.add(new THREE.HemisphereLight('#fff8ee', '#d8c3a5', 1.4));
  const sun = new THREE.DirectionalLight('#fff1d6', 2.4);
  sun.position.set(-1.5, 4.5, -6); sun.target.position.set(0.5, 0, 0.8); sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: 0.5, far: 15 });
  lights.add(sun, sun.target);
  const fill = new THREE.PointLight('#ffffff', 6, 8); fill.position.set(0, 2.4, 1.2); lights.add(fill);
  g.add(lights);
  return { group: g, clickables };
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

  const room = makeRoom();
  room.group.visible = false;
  scene.add(room.group);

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
  // ---------------- view switching: building <-> room
  let view = 'building', saved = null, hovered = null, selected = null;
  const onItem = opts.onItem || (() => {});
  const raycaster = new THREE.Raycaster(), ndc = new THREE.Vector2();
  function pick(ev, objects) {
    const r = renderer.domElement.getBoundingClientRect();
    ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    raycaster.setFromCamera(ndc, camera);
    return raycaster.intersectObjects(objects, true)[0] || null;
  }
  function glow(mesh, on, strong) {
    if (!mesh) return;
    const targets = mesh.userData.item ? room.clickables.filter((m) => m.userData.item === mesh.userData.item) : [mesh];
    targets.forEach((m) => {
      if (!m.material.emissive) return;
      if (m.userData.baseEmissive === undefined) m.userData.baseEmissive = m.material.emissive.getHex();
      if (!m.material.userData.cloned) { m.material = m.material.clone(); m.material.userData.cloned = true; }
      m.material.emissive.setHex(on ? (strong ? 0x3d5afe : 0x8ea2ff) : m.userData.baseEmissive);
      m.material.emissiveIntensity = on ? (strong ? 0.55 : 0.35) : 1;
    });
  }
  function enterRoom() {
    if (view === 'room') return;
    saved = { pos: camera.position.clone(), target: controls.target.clone(), auto: controls.autoRotate, min: controls.minDistance, max: controls.maxDistance, maxPolar: controls.maxPolarAngle, fov: camera.fov };
    view = 'room';
    shell.visible = false; inst.group.visible = false; ground.visible = false; sun.visible = false;
    room.group.visible = true;
    controls.autoRotate = false;
    controls.minDistance = 0.6; controls.maxDistance = 3.2;
    controls.minPolarAngle = Math.PI * 0.3; controls.maxPolarAngle = Math.PI * 0.62;
    controls.minAzimuthAngle = -Math.PI * 0.42; controls.maxAzimuthAngle = Math.PI * 0.42;
    controls.target.set(0, 1.25, -0.6);
    camera.fov = 55; camera.updateProjectionMatrix();
    camera.position.set(0.2, 1.5, 2.3);
    controls.update();
    onChange({ view: 'room', playing: false });
  }
  function exitRoom() {
    if (view !== 'room') return;
    view = 'building';
    glow(selected, false); glow(hovered, false); selected = hovered = null;
    room.group.visible = false; shell.visible = true; ground.visible = true; sun.visible = true;
    controls.minPolarAngle = 0; controls.minAzimuthAngle = -Infinity; controls.maxAzimuthAngle = Infinity;
    controls.minDistance = saved.min; controls.maxDistance = saved.max; controls.maxPolarAngle = saved.maxPolar;
    camera.fov = saved.fov; camera.updateProjectionMatrix();
    camera.position.copy(saved.pos); controls.target.copy(saved.target);
    controls.update();
    onChange({ view: 'building' });
  }
  let down = null;
  renderer.domElement.addEventListener('pointerdown', (e) => { down = { x: e.clientX, y: e.clientY }; });
  renderer.domElement.addEventListener('pointerup', (e) => {
    if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5) { down = null; return; }  // a drag, not a click
    down = null;
    if (view === 'building') {
      if (reveal < 0.5 && pick(e, [shell])) enterRoom();
      return;
    }
    const hit = pick(e, room.clickables);
    glow(selected, false);
    selected = hit ? hit.object : null;
    if (selected) { glow(selected, true, true); onItem(selected.userData.item); } else onItem(null);
  });
  renderer.domElement.addEventListener('pointermove', (e) => {
    if (e.buttons) return;
    let target = null;
    if (view === 'room') { const hit = pick(e, room.clickables); target = hit ? hit.object : null; }
    else if (reveal < 0.5) { target = pick(e, [shell]) ? shell : null; }
    renderer.domElement.style.cursor = target ? 'pointer' : '';
    if (view === 'room') {
      const same = target && hovered && target.userData.item === hovered.userData.item;
      if (!same) { if (hovered && (!selected || hovered.userData.item !== selected.userData.item)) glow(hovered, false); hovered = target; if (hovered && (!selected || hovered.userData.item !== selected.userData.item)) glow(hovered, true, false); }
      onChange({ hover: target ? target.userData.item : null });
    }
  });

  let raf = 0, lastRevealState = null;
  function frame() {
    raf = requestAnimationFrame(frame);
    controls.update();
    if (view === 'room') { renderer.render(scene, camera); return; }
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
    enterRoom, exitRoom,
    get view() { return view; },
    setMode(m) { exitRoom(); mode = m; if (m === 'inside' && camera.position.distanceTo(controls.target) > 22) flyTo(18); if (m === 'shell') flyTo(28); },
    zoomInside() { exitRoom(); mode = 'auto'; flyTo(16); },
    reset() { exitRoom(); mode = 'auto'; isolated = null; controls.target.set(0, 3.8, 0); flyTo(30); },
    isolate(key) { isolated = isolated === key ? null : key; if (isolated && reveal < 0.5) { mode = 'inside'; flyTo(18); } return isolated; },
    togglePlay() { controls.autoRotate = !controls.autoRotate; onChange({ playing: controls.autoRotate }); return controls.autoRotate; },
    dispose() {
      cancelAnimationFrame(raf); ro.disconnect(); controls.dispose(); renderer.dispose();
      scene.traverse((o) => { if (o.geometry) o.geometry.dispose(); });
      renderer.domElement.remove();
    },
  };
}
