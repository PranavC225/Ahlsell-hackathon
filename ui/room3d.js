// Builds a clickable 3D room from a layout (see ui/library/library.js): walls with doors and windows,
// furniture from simple shapes, and a "dollhouse" camera. Walls facing the camera hide themselves so the
// room stays visible from any angle. Items with a `key` are clickable (onItem(key, label)).
import * as THREE from 'three';
import { OrbitControls } from './vendor/three/OrbitControls.js';

function canvasTex(w, h, draw) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
const std = (color, extra) => new THREE.MeshStandardMaterial({ color, roughness: 0.8, ...(extra || {}) });

export function buildRoom(layout) {
  const { width: W, depth: D, height: H } = layout.room;
  const g = new THREE.Group();
  g.position.set(-W / 2, 0, -D / 2);               // centre the room on the origin
  const clickables = [];
  const walls = [];
  const wallGroup = {};
  const add = (mesh, item, label) => {
    mesh.castShadow = true; mesh.receiveShadow = true;
    if (item) { mesh.userData.item = item; mesh.userData.label = label; clickables.push(mesh); }
    g.add(mesh); return mesh;
  };
  const box = (w, h, d, mat, x, y, z, item, label, ry) => {
    const m = add(new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat), item, label);
    m.position.set(x, y, z); if (ry) m.rotation.y = ry; return m;
  };
  const cyl = (r1, r2, h, mat, x, y, z, item, label) => {
    const m = add(new THREE.Mesh(new THREE.CylinderGeometry(r1, r2, h, 32), mat), item, label);
    m.position.set(x, y, z); return m;
  };

  // floor and walls --------------------------------------------------------------------------
  const floorTex = canvasTex(512, 512, (x, w, h) => {
    x.fillStyle = '#d2ad82'; x.fillRect(0, 0, w, h);
    for (let i = 0; i < 16; i++) { x.fillStyle = i % 2 ? '#cba57a' : '#d8b58b'; x.fillRect(0, i * 32, w, 31); x.fillStyle = 'rgba(80,50,20,.2)'; x.fillRect((i * 173) % w, i * 32, 2, 32); }
  });
  floorTex.wrapS = floorTex.wrapT = THREE.RepeatWrapping; floorTex.repeat.set(W / 2.5, D / 2.5);
  const floor = add(new THREE.Mesh(new THREE.PlaneGeometry(W, D), new THREE.MeshStandardMaterial({ map: floorTex, roughness: 0.75 })));
  floor.rotation.x = -Math.PI / 2; floor.position.set(W / 2, 0, D / 2); floor.castShadow = false;
  const wallMat = std('#f4efe7', { roughness: 0.95, transparent: true });
  const T = 0.1;
  // each wall: axis along which it runs, its length, and its outward normal (for the dollhouse fade)
  const WALLS = {
    top: { len: W, pos: (a, w) => [a + w / 2, 0, -T / 2], rot: 0, normal: new THREE.Vector3(0, 0, -1) },
    bottom: { len: W, pos: (a, w) => [a + w / 2, 0, D + T / 2], rot: 0, normal: new THREE.Vector3(0, 0, 1) },
    left: { len: D, pos: (a, w) => [-T / 2, 0, a + w / 2], rot: Math.PI / 2, normal: new THREE.Vector3(-1, 0, 0) },
    right: { len: D, pos: (a, w) => [W + T / 2, 0, a + w / 2], rot: Math.PI / 2, normal: new THREE.Vector3(1, 0, 0) },
  };
  const openings = (wall) => [...(layout.doors || []).filter((o) => o.wall === wall).map((o) => ({ ...o, kind: 'door' })),
    ...(layout.windows || []).filter((o) => o.wall === wall).map((o) => ({ ...o, kind: 'window' }))].sort((a, b) => a.from - b.from);
  Object.entries(WALLS).forEach(([name, wd]) => {
    const parts = new THREE.Group(); parts.userData.normal = wd.normal; parts.userData.mat = wallMat.clone(); g.add(parts); walls.push(parts); wallGroup[name] = parts;
    const seg = (a, b, y0, y1) => {
      if (b - a < 0.01 || y1 - y0 < 0.01) return;
      const m = new THREE.Mesh(new THREE.BoxGeometry(b - a, y1 - y0, T), parts.userData.mat);
      const [x, , z] = wd.pos(a, b - a);
      m.position.set(x, (y0 + y1) / 2, z); m.rotation.y = wd.rot; m.castShadow = true; m.receiveShadow = true; parts.add(m);
    };
    let cur = 0;
    for (const o of openings(name)) {
      seg(cur, o.from, 0, H);
      if (o.kind === 'door') {
        seg(o.from, o.to, 2.1, H);
        // door leaf, opened 70 degrees into the room, with a handle
        const leafW = o.to - o.from;
        const pivot = new THREE.Group(); const [px, , pz] = wd.pos(o.from, 0); pivot.position.set(px, 0, pz);
        const along = name === 'top' || name === 'bottom' ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 0, 1);
        const dir = along.multiplyScalar(Math.cos(1.2)).add(wd.normal.clone().multiplyScalar(-Math.sin(1.2)));   // opened 70 deg into the room
        pivot.rotation.y = Math.atan2(-dir.z, dir.x);
        const leaf = new THREE.Mesh(new THREE.BoxGeometry(leafW, 2.05, 0.04), std('#efe9df')); leaf.position.set(leafW / 2, 1.025, 0); leaf.castShadow = true; pivot.add(leaf);
        const handle = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.025, 0.05), std('#cfd2d6', { metalness: 0.8, roughness: 0.25 }));
        handle.position.set(leafW - 0.08, 1.0, 0.04); handle.userData.item = 'door_handle'; handle.userData.label = 'Door handle'; clickables.push(handle); pivot.add(handle);
        g.add(pivot);
        const stop = cyl(0.024, 0.032, 0.05, std('#8f8fa3', { roughness: 0.9 }), 0, 0.025, 0, 'door_stop', 'Door stop');
        const [sx, , sz] = wd.pos(o.from + leafW * 0.95, 0); const inward = wd.normal.clone().multiplyScalar(-0.6); stop.position.set(sx + inward.x, 0.025, sz + inward.z);
      } else {
        seg(o.from, o.to, 0, 0.85); seg(o.from, o.to, 2.2, H);
        const glass = new THREE.Mesh(new THREE.PlaneGeometry(o.to - o.from, 1.35), new THREE.MeshBasicMaterial({ color: '#fffaf0', side: THREE.DoubleSide, transparent: true, opacity: 0.85 }));
        const [gx, , gz] = wd.pos(o.from, o.to - o.from); glass.position.set(gx, 1.525, gz); glass.rotation.y = wd.rot; parts.add(glass);
        const hx = wd.pos(o.from + (o.to - o.from) * 0.5, 0); const inward = wd.normal.clone().multiplyScalar(-0.07);
        const wh = box(0.03, 0.12, 0.03, std('#fbfbfb', { roughness: 0.35 }), hx[0] + inward.x, 1.45, hx[2] + inward.z, 'window_handle', 'Window handle');
        parts.add(wh);
      }
      cur = o.to;
    }
    seg(cur, wd.len, 0, H);
  });

  // furniture --------------------------------------------------------------------------------
  const linen = std('#f1eee8', { roughness: 1 }), oak = std('#b98b5e', { roughness: 0.6 }), dark = std('#5d4630', { roughness: 0.6 });
  const fabric = std('#d9d2c6', { roughness: 1 }), metal = std('#2b2d31', { metalness: 0.6, roughness: 0.4 });
  const tables = [];
  const onWall = (it, depth) => {   // centre point just inside the given wall
    if (it.wall === 'top') return [it.at, depth];
    if (it.wall === 'bottom') return [it.at, D - depth];
    if (it.wall === 'left') return [depth, it.at];
    return [W - depth, it.at];
  };
  const wallRot = (wall) => (wall === 'left' || wall === 'right' ? Math.PI / 2 : 0);
  for (const it of layout.items) {
    const k = it.key, lb = it.label;
    const before = g.children.length;
    const cx = it.cx ?? it.x + (it.w || 0) / 2, cz = it.cz ?? it.z + (it.d || 0) / 2;
    switch (it.type) {
      case 'rug': {
        const tex = canvasTex(256, 256, (x, w, h) => {
          x.fillStyle = '#c9c3b8'; x.fillRect(0, 0, w, h);
          for (let i = 0; i < 3000; i++) { x.fillStyle = `rgba(90,80,70,${Math.random() * 0.12})`; x.fillRect(Math.random() * w, Math.random() * h, 2, 2); }
          x.strokeStyle = '#b3ab9e'; x.lineWidth = 8; x.strokeRect(10, 10, w - 20, h - 20);
        });
        const m = box(it.w, 0.015, it.d, new THREE.MeshStandardMaterial({ map: tex, roughness: 1 }), cx, 0.008, cz, k, lb); m.castShadow = false; break;
      }
      case 'sofa': {
        const along = it.facing === 'left' || it.facing === 'right';
        const L = along ? it.d : it.w, Dp = along ? it.w : it.d, ry = along ? Math.PI / 2 : 0;
        const grp = new THREE.Group(); grp.position.set(cx, 0, cz); grp.rotation.y = ry + (it.facing === 'left' ? Math.PI : 0); g.add(grp);
        const part = (w, h, d, x, y, z) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), linen); m.position.set(x, y, z); m.castShadow = true; m.userData.item = k; m.userData.label = lb; clickables.push(m); grp.add(m); };
        part(L, 0.4, Dp, 0, 0.2, 0); part(L, 0.45, 0.18, 0, 0.62, -Dp / 2 + 0.09);
        part(0.16, 0.25, Dp, -L / 2 + 0.08, 0.52, 0); part(0.16, 0.25, Dp, L / 2 - 0.08, 0.52, 0);
        part(L / 2 - 0.18, 0.12, Dp - 0.22, -L / 4 + 0.04, 0.46, 0.05); part(L / 2 - 0.18, 0.12, Dp - 0.22, L / 4 - 0.04, 0.46, 0.05);
        break;
      }
      case 'armchair': {
        const grp = new THREE.Group(); grp.position.set(cx, 0, cz); grp.rotation.y = it.facing === 'down' ? 0 : Math.PI; g.add(grp);
        const part = (w, h, d, x, y, z, mat) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat); m.position.set(x, y, z); m.castShadow = true; m.userData.item = k; m.userData.label = lb; clickables.push(m); grp.add(m); };
        part(it.w, 0.18, it.d, 0, 0.36, 0, linen); part(it.w, 0.5, 0.12, 0, 0.62, -it.d / 2 + 0.06, linen);
        part(0.08, 0.22, it.d, -it.w / 2 + 0.04, 0.55, 0, linen); part(0.08, 0.22, it.d, it.w / 2 - 0.04, 0.55, 0, linen);
        [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) => part(0.04, 0.27, 0.04, sx * (it.w / 2 - 0.06), 0.135, sz * (it.d / 2 - 0.06), dark));
        break;
      }
      case 'side_table': {
        if (it.square) { box(it.w, 0.03, it.d, oak, cx, 0.55, cz, k, lb); [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) => box(0.03, 0.54, 0.03, oak, cx + sx * (it.w / 2 - 0.03), 0.27, cz + sz * (it.d / 2 - 0.03), k, lb)); }
        else { cyl(it.r, it.r, 0.03, oak, cx, 0.52, cz, k, lb); cyl(0.025, 0.025, 0.5, dark, cx, 0.26, cz, k, lb); cyl(it.r * 0.6, it.r * 0.6, 0.02, dark, cx, 0.01, cz, k, lb); }
        tables.push({ x: cx, z: cz, top: 0.565 });
        break;
      }
      case 'coffee_table': {
        box(it.w, 0.04, it.d, std('#e8e4dc', { roughness: 0.4 }), cx, 0.42, cz, k, lb);
        [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) => box(0.04, 0.4, 0.04, metal, cx + sx * (it.w / 2 - 0.05), 0.2, cz + sz * (it.d / 2 - 0.05), k, lb));
        box(0.18, 0.03, 0.24, std('#3d5afe'), cx + 0.15, 0.455, cz + 0.35, null);         // a book
        for (let i = 0; i < 6; i++) { const l = add(new THREE.Mesh(new THREE.SphereGeometry(0.07, 8, 6), std('#4d7a40'))); l.position.set(cx - 0.1 + Math.sin(i) * 0.08, 0.5, cz - 0.25 + Math.cos(i) * 0.08); l.scale.set(1.3, 0.5, 0.6); }
        break;
      }
      case 'pouf': cyl(Math.min(it.w, it.d) / 2, Math.min(it.w, it.d) / 2, 0.4, fabric, cx, 0.2, cz, k, lb); break;
      case 'bench': {
        box(it.w, 0.1, it.d, fabric, cx, 0.42, cz, k, lb);
        [-1, 1].forEach((sx) => box(0.05, 0.37, it.d - 0.06, dark, cx + sx * (it.w / 2 - 0.06), 0.185, cz, k, lb));
        break;
      }
      case 'floor_lamp': {
        cyl(it.r, it.r, 0.03, metal, cx, 0.015, cz, k, lb); cyl(0.012, 0.012, 1.5, metal, cx, 0.77, cz, k, lb);
        const shade = cyl(0.16, 0.22, 0.28, std('#fbf6ec', { emissive: '#fff1d6', emissiveIntensity: 0.5 }), cx, 1.6, cz, k, lb); shade.castShadow = false;
        break;
      }
      case 'table_lamp': {
        const t = tables.find((tb) => Math.hypot(tb.x - cx, tb.z - cz) < 0.4); const base = t ? t.top : 0;
        cyl(0.07, 0.09, 0.22, std('#c7b8a3'), cx, base + 0.11, cz, k, lb);
        const sh = cyl(it.r, it.r * 1.3, 0.18, std('#fbf6ec', { emissive: '#fff1d6', emissiveIntensity: 0.5 }), cx, base + 0.31, cz, k, lb); sh.castShadow = false;
        break;
      }
      case 'media_console': {
        box(it.w, 0.55, it.d, dark, cx, 0.275, cz, k, lb);
        for (let i = 0; i < 3; i++) box(0.02, 0.4, it.d / 3 - 0.04, std('#6b5038'), it.x + it.w + 0.002, 0.28, it.z + (i + 0.5) * it.d / 3, k, lb);
        const tv = box(0.05, 0.62, 1.1, std('#111317', { roughness: 0.3, metalness: 0.4 }), it.x + 0.15, 0.93, cz, k, lb); tv.castShadow = true;
        break;
      }
      case 'fireplace': {
        const stone = std('#e3ded6', { roughness: 0.9 });
        box(it.w, 1.1, it.d, stone, cx, 0.55, it.z + it.d / 2, null);
        box(it.w * 0.5, 0.5, 0.05, std('#2a2522'), cx, 0.35, it.z + it.d + 0.001, null);
        box(it.w + 0.15, 0.06, it.d + 0.08, std('#d6cfc4'), cx, 1.13, it.z + it.d / 2, null);
        break;
      }
      case 'art': {
        const [ax, az] = onWall(it, 0.03), ry = wallRot(it.wall);
        box(it.w, it.h, 0.03, std('#a27a52'), ax, it.y, az, k, lb, ry);
        const [ix, iz] = onWall(it, 0.05);
        box(it.w - 0.08, it.h - 0.08, 0.01, std('#d9cbb5'), ix, it.y, iz, k, lb, ry);
        const [hx, hz] = onWall(it, 0.02); box(0.03, 0.05, 0.02, std('#fbfaf6'), hx, it.y + it.h / 2 + 0.08, hz, k, lb, ry);
        break;
      }
      case 'mirror': {
        const [mx, mz] = onWall(it, 0.015), ry = wallRot(it.wall);
        box(it.w, it.h, 0.008, new THREE.MeshStandardMaterial({ color: '#e9eff5', metalness: 0.15, roughness: 0.1, emissive: '#cfd8e2', emissiveIntensity: 0.35 }), mx, it.y, mz, k, lb, ry);
        [[1, 1], [1, -1], [-1, 1], [-1, -1]].forEach(([sy, sw]) => {
          const [cxw, czw] = onWall({ ...it, at: it.at + sw * (it.w / 2 - 0.08) }, 0.02);
          box(it.wall === 'left' || it.wall === 'right' ? 0.016 : 0.05, 0.03, it.wall === 'left' || it.wall === 'right' ? 0.05 : 0.016, std('#c4c8ce', { metalness: 0.7, roughness: 0.3 }), cxw, it.y + sy * (it.h / 2 + 0.005), czw, k, lb);
        });
        break;
      }
      default: break;
    }
    if (it.wall && wallGroup[it.wall]) g.children.slice(before).forEach((c) => wallGroup[it.wall].attach(c));
  }
  return { group: g, clickables, walls, wallMat, size: { W, D, H } };
}

export function mountRoom(container, layout, opts = {}) {
  const width = () => container.clientWidth, height = () => container.clientHeight;
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(width(), height());
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.shadowMap.enabled = true;
  container.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, width() / height(), 0.1, 100);
  const room = buildRoom(layout);
  scene.add(room.group);
  const { W, D } = room.size;
  scene.add(new THREE.HemisphereLight('#fff8ee', '#cdbfa8', 1.5));
  const sun = new THREE.DirectionalLight('#fff1d6', 2.0);
  sun.position.set(-4, 8, 5); sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -5, right: 5, top: 5, bottom: -5, near: 0.5, far: 25 });
  scene.add(sun);
  camera.position.set(W * 0.9, 5.2, D * 1.25);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 0.6, 0); controls.enableDamping = true;
  controls.minDistance = 2; controls.maxDistance = 14; controls.maxPolarAngle = Math.PI * 0.48;
  controls.autoRotate = !!opts.autoRotate; controls.autoRotateSpeed = 0.6;
  controls.addEventListener('start', () => { controls.autoRotate = false; });
  controls.update();

  const raycaster = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let hovered = null, selected = null;
  function pick(e) {
    const r = renderer.domElement.getBoundingClientRect();
    ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    raycaster.setFromCamera(ndc, camera);
    const hit = raycaster.intersectObjects(room.clickables.filter((m) => m.visible && (!m.parent || m.parent.visible !== false)), false)[0];
    return hit ? hit.object : null;
  }
  function glow(mesh, on, strong) {
    if (!mesh) return;
    room.clickables.filter((m) => m.userData.item === mesh.userData.item && m.userData.label === mesh.userData.label).forEach((m) => {
      if (!m.material.emissive) return;
      if (!m.material.userData.cloned) { m.userData.baseEmissive = m.material.emissive.getHex(); m.userData.baseI = m.material.emissiveIntensity; m.material = m.material.clone(); m.material.userData.cloned = true; }
      m.material.emissive.setHex(on ? (strong ? 0x3d5afe : 0x8ea2ff) : m.userData.baseEmissive);
      m.material.emissiveIntensity = on ? (strong ? 0.55 : 0.35) : m.userData.baseI;
    });
  }
  let down = null;
  renderer.domElement.addEventListener('pointerdown', (e) => { down = { x: e.clientX, y: e.clientY }; });
  renderer.domElement.addEventListener('pointerup', (e) => {
    if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5) { down = null; return; }
    down = null;
    const hit = pick(e);
    glow(selected, false); selected = hit;
    if (hit) { glow(hit, true, true); (opts.onItem || (() => {}))(hit.userData.item, hit.userData.label); } else (opts.onItem || (() => {}))(null);
  });
  renderer.domElement.addEventListener('pointermove', (e) => {
    if (e.buttons) return;
    const hit = pick(e);
    renderer.domElement.style.cursor = hit ? 'pointer' : '';
    const same = hit && hovered && hit.userData.label === hovered.userData.label && hit.userData.item === hovered.userData.item;
    if (!same) {
      if (hovered && (!selected || hovered.userData.label !== selected.userData.label)) glow(hovered, false);
      hovered = hit;
      if (hovered && (!selected || hovered.userData.label !== selected.userData.label)) glow(hovered, true, false);
      (opts.onHover || (() => {}))(hit ? hit.userData.label : null);
    }
  });

  let raf = 0;
  const camDir = new THREE.Vector3();
  function frame() {
    raf = requestAnimationFrame(frame);
    if (!renderer.domElement.isConnected) return;              // detached chat message: pause
    controls.update();
    // dollhouse: hide walls between the camera and the room
    camDir.copy(camera.position).sub(controls.target).setY(0).normalize();
    // walls between the camera and the room turn to faint glass; what hangs on them (mirror, art) stays visible and clickable
    room.walls.forEach((w) => { const front = w.userData.normal.dot(camDir) >= 0.25; const m = w.userData.mat;
      m.opacity += ((front ? 0.07 : 1) - m.opacity) * 0.2; m.depthWrite = m.opacity > 0.95; });
    renderer.render(scene, camera);
  }
  frame();
  const ro = new ResizeObserver(() => { if (!width()) return; camera.aspect = width() / height(); camera.updateProjectionMatrix(); renderer.setSize(width(), height()); });
  ro.observe(container);
  return {
    togglePlay() { controls.autoRotate = !controls.autoRotate; return controls.autoRotate; },
    reset() { camera.position.set(W * 0.9, 5.2, D * 1.25); controls.target.set(0, 0.6, 0); },
    topView() { camera.position.set(0.001, 8, 0.01); controls.target.set(0, 0, 0); },
    dispose() { cancelAnimationFrame(raf); ro.disconnect(); controls.dispose(); renderer.dispose(); renderer.domElement.remove(); },
  };
}
