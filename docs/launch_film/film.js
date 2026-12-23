// Launch film. One paused GSAP timeline holds every camera move, title and transition; `seek(t)` draws any moment of it,
// so the renderer can photograph the frames one by one (and several browsers can share the work).
// The heart, its arteries and their effects are the app's own modules; the app footage is on glass panels in the same 3D scene.
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import gsap from 'gsap';
import { loadAnatomy } from '../js/scene/anatomy-loader.js';
import { installVesselFx } from '../js/scene/vessel-fx.js';
import { createBackdrop, createParticles, createRings } from '../js/scene/ambient.js';
import { heatColor } from '../js/ui/colors.js';
import { LABELS, formatValue } from '../js/config/features.js';

const W = 1920, H = 1080, SYS = ['LAD', 'LCX', 'RCA'];
const FACING = { LAD: 0, LCX: -1.33, RCA: 0.67 };
const { clamp, smoothstep, lerp } = THREE.MathUtils;
const [TL, DATA] = await Promise.all(['film/timeline.json', 'film/data.json'].map(u => fetch(u).then(r => r.json())));
const T = TL.scenes, P = DATA.probabilities;
const pct = p => `${Math.round(p * 100)}%`;

// ------------------------------------------------------------------ everything the timeline may move
const S = {
  cam: { x: 0, y: 0, z: 9.5, roll: 0, fov: 30, shake: 0 },
  heart: { x: 0, y: 0, z: 0, s: 0, ry: 0, rx: 0.08, light: 1, rim: 1, form: 1, pts: 0, solid: 1, beat: 1, halo: 0 },
  art: Object.fromEntries(SYS.map(s => [s, { reveal: 1, on: 1, p: P[s], wave: -1 }])),
  bg: { amt: 1 }, cells: { a: 1, speed: 1 }, rings: { a: 0, s: 1 },
  chips: { a: 0, tunnel: 0, fly: 0, suck: 0, spin: 0 }, orbs: { a: 0, k: 0 }, dots: { a: 0, lit: 0, spread: 0 },
  post: { zoom: 0, bx: 0, by: 0, ca: 0.6, bloom: 0.75, fade: 1, vig: 1, glitch: 0, streak: 0.5 },
  flash: { a: 0 }, bars: { k: 1 }, safety: { a: 0 },
};
const panel = () => ({ x: 0, y: 0, z: 0, rx: 0, ry: 0, rz: 0, w: 9.05, a: 0, cx: 0.5, cy: 0.5, cw: 1, ct: 0, edge: 0.6, r: 0.022, sheen: -1 });
const PANELS = { reveal: panel(), views: panel(), whatif: panel(), explain: panel(), threshold: panel(), warning: panel(), landing: panel(), theme: panel(), phone: panel() };

// ------------------------------------------------------------------ renderer and scene
const renderer = new THREE.WebGLRenderer({ canvas: document.getElementById('gl'), antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setSize(W, H, false);
renderer.toneMapping = THREE.NoToneMapping;
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(30, W / H, 0.05, 200);
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
const light = (c, i, x, y, z) => { const l = new THREE.DirectionalLight(c, i); l.position.set(x, y, z); l.userData.i = i; scene.add(l); return l; };
const keyLights = [light('#ffe9dc', 1.75, 4, 5, 6), light('#9db6ff', 0.3, -6, 1, 5)];
const rimLights = [light('#ff4a2a', 2.6, -5, 1.5, -4), light('#ff4f86', 1.3, 5, 0.5, -5)];
// The app's ambient shaders write display colours; this film works in linear light until the last pass.
const linear = m => { m.fragmentShader = m.fragmentShader.replace(/}\s*$/, 'gl_FragColor.rgb = pow(max(gl_FragColor.rgb, 0.0), vec3(2.2));\n}'); m.needsUpdate = true; };

const backdrop = createBackdrop();
linear(backdrop.mesh.material);
backdrop.uniforms.uAspect.value = W / H;
backdrop.uniforms.uAmt = { value: 1 };
backdrop.mesh.material.fragmentShader = backdrop.mesh.material.fragmentShader.replace('uniform vec2 uPointer', 'uniform float uAmt; uniform vec2 uPointer').replace(/}\s*$/, 'gl_FragColor.rgb *= uAmt;\n}');
scene.add(backdrop.mesh);
gsap.ticker.sleep?.();
const seeded = (() => { let s = 11; return () => (s = (s * 16807) % 2147483647) / 2147483647; })();
Math.random = seeded;   // every browser must build the same particles
const cells = createParticles({ count: 1500, size: [19, 11, 16] });
cells.points.position.z = -1;
const rings = createRings(1.55);
rings.group.children.forEach(m => linear(m.material));
scene.add(cells.points, rings.group);

// ------------------------------------------------------------------ the heart
const pivot = new THREE.Group();
scene.add(pivot);
const mats = Object.fromEntries(SYS.map(s => [s, new THREE.MeshPhysicalMaterial({ roughness: 0.28, clearcoat: 0.6, clearcoatRoughness: 0.3 })]));
const anatomy = await loadAnatomy();
const holder = new THREE.Group();
holder.add(anatomy.root);
const ball = new THREE.Box3().setFromObject(anatomy.root).getBoundingSphere(new THREE.Sphere());
anatomy.root.position.sub(ball.center);
holder.scale.setScalar(1.55 / ball.radius);
for (const s of SYS) for (const m of anatomy.vessels[s]) m.material = mats[s];
const fx = installVesselFx(anatomy, mats, { haloWidth: ball.radius * 0.018 });
pivot.add(holder);
const DIM = new THREE.Color('#4a3f42');

// The same heart as a cloud of points: each one waits in a swirling shell and flies to its place on the surface.
const heartPoints = (() => {
  const src = [];
  holder.updateMatrixWorld(true);
  const inv = holder.matrixWorld.clone().invert(), v = new THREE.Vector3(), m4 = new THREE.Matrix4();
  anatomy.root.traverse(o => {
    if (!o.isMesh || !/tissue|artery_great|vein_great|vessel_/.test(o.name)) return;
    m4.multiplyMatrices(inv, o.matrixWorld);
    const hot = o.name.startsWith('vessel_'), pos = o.geometry.attributes.position;
    for (let i = 0; i < pos.count; i++) { v.fromBufferAttribute(pos, i).applyMatrix4(m4); src.push([v.x, v.y, v.z, hot ? 1 : 0]); }
  });
  const n = 42000, a = new Float32Array(n * 3), b = new Float32Array(n * 3), k = new Float32Array(n * 2), R = ball.radius;
  for (let i = 0; i < n; i++) {
    const p = src[Math.floor(seeded() * src.length)];
    a.set(p.slice(0, 3), i * 3);
    const th = seeded() * Math.PI * 2, u = seeded() * 2 - 1, r = R * (2.2 + 3.2 * seeded()), q = Math.sqrt(1 - u * u);
    b.set([Math.cos(th) * q * r * 1.5, u * r * 0.8, Math.sin(th) * q * r], i * 3);
    k.set([seeded(), p[3]], i * 2);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(a, 3)); g.setAttribute('aFrom', new THREE.BufferAttribute(b, 3)); g.setAttribute('aK', new THREE.BufferAttribute(k, 2));
  const mat = new THREE.ShaderMaterial({
    uniforms: { uForm: { value: 0 }, uA: { value: 0 }, uT: { value: 0 } }, transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
    vertexShader: `attribute vec3 aFrom; attribute vec2 aK; uniform float uForm, uT; varying float vHot, vF;
      void main() { float f = clamp(uForm * 1.7 - aK.x * 0.7, 0.0, 1.0); f = f * f * (3.0 - 2.0 * f);
        float an = uT * (0.35 + aK.x * 0.5) + (1.0 - f) * 1.4 * f * 6.0; mat2 r = mat2(cos(an), -sin(an), sin(an), cos(an));
        vec3 q = aFrom; q.xz = r * q.xz; vec3 p = mix(q, position, f); p += 0.12 * (1.0 - f) * sin(uT * 2.0 + aK.x * 40.0);
        vHot = aK.y; vF = f; vec4 mv = modelViewMatrix * vec4(p, 1.0); gl_Position = projectionMatrix * mv; gl_PointSize = (1.3 + aK.x * 2.0 + vHot * 1.0) * 11.0 / max(1.0, -mv.z); }`,
    fragmentShader: `uniform float uA; varying float vHot, vF; void main() { float d = length(gl_PointCoord - 0.5) * 2.0; float a = exp(-d * d * 4.0);
        vec3 c = mix(mix(vec3(0.16, 0.30, 0.9), vec3(0.95, 0.10, 0.16), vF), vec3(1.0, 0.55, 0.18), vHot); gl_FragColor = vec4(c * a * uA * 0.85, 1.0); }`,
  });
  const pts = new THREE.Points(g, mat);
  pts.frustumCulled = false;
  holder.add(pts);
  return mat.uniforms;
})();
const tissue = [];
anatomy.root.traverse(o => { if (o.isMesh && !heartPoints.isPrototypeOf(o)) tissue.push(o); });

// a soft glow and a ring that spreads with each beat
const glow = new THREE.Mesh(new THREE.PlaneGeometry(9, 9), new THREE.ShaderMaterial({
  uniforms: { uG: { value: 0 }, uR: { value: -1 }, uS: { value: 1 } }, transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
  vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `uniform float uG, uR, uS; varying vec2 vUv; void main() { float r = length(vUv - 0.5) * 2.0; float a = exp(-r * r * 6.0) * uG;
    if (uR >= 0.0) { float rr = 0.14 + uR * 0.8, w = 0.008 + uR * 0.03; a += smoothstep(w, 0.0, abs(r - rr)) * (1.0 - uR) * (1.0 - uR) * uS; } gl_FragColor = vec4(vec3(1.0, 0.09, 0.14) * a * smoothstep(1.0, 0.8, r), 1.0); }`,
}));
glow.renderOrder = -5;
scene.add(glow);
const BEATS = TL.sfx.filter(e => e.type === 'heartbeat').map(e => e.t);
const RINGS = [...BEATS.map(t => [t, 0.5]), [T.drop, 2.2], [19.5, 1.6], [28, 0.8], [41, 0.7], [60, 0.8], [63, 1.2], [T.end, 2.2]];

// ------------------------------------------------------------------ the 54 measurements as floating labels
const chips = Object.keys(LABELS).map((key, i, all) => {
  const c = Object.assign(document.createElement('canvas'), { width: 640, height: 104 }), g = c.getContext('2d');
  const val = DATA.features[key] === undefined ? '' : formatValue(key, DATA.features[key]);
  g.font = '500 38px Geist, sans-serif';
  const name = LABELS[key], w = Math.min(628, g.measureText(name).width + (val ? g.measureText(val).width + 24 : 0) + 76);
  g.fillStyle = 'rgba(14,16,30,.78)'; g.strokeStyle = 'rgba(190,204,255,.55)'; g.lineWidth = 2;
  g.beginPath(); g.roundRect((640 - w) / 2, 14, w, 76, 38); g.fill(); g.stroke();
  g.textBaseline = 'middle'; g.fillStyle = '#eef1ff'; g.fillText(name, (640 - w) / 2 + 38, 54);
  if (val) { g.fillStyle = '#ff8a94'; g.textAlign = 'right'; g.fillText(val, (640 + w) / 2 - 38, 54); }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
  s.userData = { i, n: all.length, r: seeded(), q: seeded() };
  scene.add(s);
  return s;
});

// ------------------------------------------------------------------ 303 patients: a field of dots, 61 of them set aside
const dots = (() => {
  const n = 303, pos = new Float32Array(n * 3), k = new Float32Array(n * 2);
  const order = Array.from({ length: n }, (_, i) => i).sort(() => seeded() - 0.5), held = new Set(order.slice(0, 61));
  for (let i = 0; i < n; i++) { const c = i % 25, r = Math.floor(i / 25); pos.set([(c - 12) * 0.31, (6 - r) * 0.31, 0], i * 3); k.set([held.has(i) ? 1 : 0, seeded()], i * 2); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('aK', new THREE.BufferAttribute(k, 2));
  const m = new THREE.ShaderMaterial({ uniforms: { uA: { value: 0 }, uLit: { value: 0 }, uSp: { value: 0 }, uT: { value: 0 } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `attribute vec2 aK; uniform float uLit, uSp, uT; varying float vL; void main() { vL = aK.x * smoothstep(aK.y * 0.6, aK.y * 0.6 + 0.4, uLit); vec3 p = position;
      p.z += (1.0 - aK.x) * -uSp * 9.0 * (0.4 + aK.y) + aK.x * uSp * 1.2; p.x += (1.0 - aK.x) * uSp * (aK.y - 0.5) * 9.0; p.y += 0.03 * sin(uT * 1.6 + aK.y * 30.0);
      vec4 mv = modelViewMatrix * vec4(p, 1.0); gl_Position = projectionMatrix * mv; gl_PointSize = (150.0 + 90.0 * vL) / -mv.z; }`,
    fragmentShader: 'uniform float uA; varying float vL; void main() { float d = length(gl_PointCoord - 0.5) * 2.0; float a = smoothstep(0.62, 0.5, d) + 0.55 * vL * exp(-d * d * 3.0); gl_FragColor = vec4(mix(vec3(0.13, 0.16, 0.30), vec3(1.0, 0.12, 0.17), vL) * a * uA, 1.0); }' });
  const pts = new THREE.Points(g, m);
  pts.frustumCulled = false;
  pts.position.y = -0.62; pts.scale.setScalar(0.9);
  scene.add(pts);
  return { pts, u: m.uniforms };
})();

// ------------------------------------------------------------------ app footage on glass
const texCache = new Map();
for (const [name, p] of Object.entries(PANELS)) {
  const info = await fetch(`clips/${name}/info.json`).then(r => r.json()), ph = name === 'phone', asp = ph ? 390 / 844 : 16 / 9;
  const tex = new THREE.Texture();
  Object.assign(tex, { colorSpace: THREE.SRGBColorSpace, anisotropy: 16, flipY: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { map: { value: tex }, uC: { value: new THREE.Vector3(0.5, 0.5, 1) }, uAsp: { value: asp }, uA: { value: 0 }, uE: { value: 0 }, uRad: { value: 0.02 }, uSh: { value: -1 } },
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform sampler2D map; uniform vec3 uC; uniform float uAsp, uA, uE, uRad, uSh; varying vec2 vUv;
      void main() { vec2 q = (vUv - 0.5) * vec2(uAsp, 1.0), h = vec2(uAsp, 1.0) * 0.5 - uRad * uAsp; float d = length(max(abs(q) - h, 0.0)) - uRad * uAsp; float aa = fwidth(d);
        float inside = smoothstep(aa, -aa, d); vec2 uv = uC.xy + (vUv - 0.5) * vec2(1.0, -1.0) * uC.z;
        vec3 c = texture2D(map, uv).rgb; float edge = smoothstep(0.006, 0.0, abs(d + 0.003)); float band = exp(-pow((vUv.x + vUv.y * 0.35 - uSh) * 7.0, 2.0));
        c += band * vec3(0.55, 0.6, 0.8) * 0.16 + edge * uE * mix(vec3(1.0, 0.16, 0.25), vec3(0.35, 0.5, 1.0), vUv.x) * 1.3; gl_FragColor = vec4(c, inside * uA); }` });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(asp, 1), m);
  mesh.renderOrder = 10;
  scene.add(mesh);
  Object.assign(p, { mesh, tex, frames: info.frames, name, shown: -1, asp });
}
async function footage(p) {
  const i = clamp(Math.floor(p.ct * 60 + 1e-4), 0, p.frames - 1);
  if (i === p.shown) return;
  const blob = await fetch(`clips/${p.name}/${String(i).padStart(5, '0')}.jpg`, { cache: 'no-store' }).then(r => r.blob());
  p.tex.image?.close?.();
  p.tex.image = await createImageBitmap(blob);
  p.tex.needsUpdate = true;
  p.shown = i;
}

// ------------------------------------------------------------------ finishing: bloom, anamorphic streaks, motion smears, lens, grain
const rt = (k, samples = 0) => new THREE.WebGLRenderTarget(Math.round(W / k), Math.round(H / k), { type: THREE.HalfFloatType, samples });
const main = rt(1, 4), b1 = [rt(2), rt(2)], b2 = [rt(4), rt(4)], b3 = [rt(8), rt(8)], b4 = [rt(16), rt(16)], st = [rt(8), rt(8)];
const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)), qs = new THREE.Scene(), qc = new THREE.Camera();
quad.frustumCulled = false; qs.add(quad);
const pass = (fs, uniforms) => new THREE.ShaderMaterial({ uniforms, depthTest: false, depthWrite: false, vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }', fragmentShader: `precision highp float; varying vec2 vUv;\n${fs}` });
const bright = pass('uniform sampler2D t; uniform float th; void main() { vec3 c = min(texture2D(t, vUv).rgb, 8.0); float l = max(c.r, max(c.g, c.b)); gl_FragColor = vec4(c * smoothstep(th, th + 0.6, l), 1.0); }', { t: { value: null }, th: { value: 0.5 } });
const blur = pass('uniform sampler2D t; uniform vec2 d; void main() { vec3 c = vec3(0.0); float s = 0.0; for (int i = -7; i <= 7; i++) { float w = exp(-float(i * i) / 22.0); c += texture2D(t, vUv + d * float(i)).rgb * w; s += w; } gl_FragColor = vec4(c / s, 1.0); }', { t: { value: null }, d: { value: new THREE.Vector2() } });
const final = pass(`uniform sampler2D t, a, b, c, e, s; uniform float bloom, zoom, ca, fade, vig, time, glitch, streak; uniform vec2 dir;
  float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
  vec3 get(vec2 u) { return texture2D(t, clamp(u, 0.001, 0.999)).rgb; }
  void main() {
    vec2 u = vUv, m = u - 0.5;
    float row = floor(u.y * 34.0), g = step(1.0 - glitch * 0.55, hash(vec2(row, floor(time * 24.0)))) * glitch;
    u.x += g * (hash(vec2(row + 3.0, floor(time * 24.0))) - 0.5) * 0.16;
    vec3 col = vec3(0.0); float jit = hash(gl_FragCoord.xy + time) - 0.5;
    vec2 v = dir - m * zoom; float len = length(v); int n = len > 0.0008 ? 16 : 1; float k = ca * 0.0022 * (0.35 + 2.6 * dot(m, m)) + g * 0.012;
    for (int i = 0; i < 16; i++) { if (i >= n) break; float f = n == 1 ? 0.0 : (float(i) + jit) / 15.0 - 0.5; vec2 p = u + v * f;
      col += vec3(get(p + m * k * 4.0).r, get(p).g, get(p - m * k * 4.0).b); }
    col /= float(n);
    col += bloom * (texture2D(a, u).rgb * 0.30 + texture2D(b, u).rgb * 0.34 + texture2D(c, u).rgb * 0.36 + texture2D(e, u).rgb * 0.42);
    col += streak * texture2D(s, u).rgb * vec3(0.9, 0.42, 0.55);
    col *= mix(1.0, 1.0 - 0.62 * smoothstep(0.25, 0.95, length(m * vec2(1.15, 1.0)) * 1.25), vig);
    col = mix(col, 1.0 - exp(-(col - 0.62) / 0.38) * 0.38, step(0.62, col));            // shoulder: highlights roll off, the rest is untouched
    col = mix(12.92 * col, 1.055 * pow(max(col, 0.0), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, col));
    col += (hash(gl_FragCoord.xy * 0.7 + fract(time) * 91.0) - 0.5) * (0.017 + 0.05 * glitch);
    gl_FragColor = vec4(col * fade, 1.0);
  }`, Object.fromEntries(['t', 'a', 'b', 'c', 'e', 's', 'bloom', 'zoom', 'ca', 'fade', 'vig', 'time', 'glitch', 'streak'].map(k => [k, { value: 0 }]).concat([['dir', { value: new THREE.Vector2() }]])));
function run(mat, target) { quad.material = mat; renderer.setRenderTarget(target); renderer.render(qs, qc); }
function soften(src, [x, y], k, wide = 1) {
  blur.uniforms.t.value = src; blur.uniforms.d.value.set(wide * k / W, 0); run(blur, x);
  if (wide === 1) { blur.uniforms.t.value = x.texture; blur.uniforms.d.value.set(0, k / H); run(blur, y); return y.texture; }
  blur.uniforms.t.value = x.texture; blur.uniforms.d.value.set(wide * 2.6 * k / W, 0); run(blur, y); return y.texture;
}

// ------------------------------------------------------------------ typography
const typeRoot = document.getElementById('type');
const el = (tag, cls, html, style = {}) => { const e = Object.assign(document.createElement(tag), { className: cls, innerHTML: html ?? '' }); Object.assign(e.style, style); return e; };
const scenes = {};
const box = name => scenes[name] ||= typeRoot.appendChild(el('div', 's'));
const GRAD = gsap.utils.interpolate(['#ff9a5c', '#ff4d5e', '#ff3d9a']);
function split(node) {
  const out = [];
  const walk = n => { for (const c of [...n.childNodes]) { if (c.nodeType !== 3) { walk(c); continue; }
    const f = document.createDocumentFragment();
    for (const w of c.textContent.split(/(\s+)/)) { if (!w) continue; if (/^\s+$/.test(w)) { f.append(' '); continue; }
      const wd = el('span', 'mask'); for (const ch of w) { const s = el('span', 'ch', ch); wd.append(s); out.push(s); } f.append(wd); }
    c.replaceWith(f); } };
  walk(node);
  const g = out.filter(c => c.closest('.g'));
  g.forEach((c, i) => { c.style.color = GRAD(g.length > 1 ? i / (g.length - 1) : 0.5); });
  return out;
}
const tl = gsap.timeline({ paused: true, defaults: { ease: 'power3.out', immediateRender: false } });
/** A headline: letters rise out of their mask (or fly in from depth), hold, and leave. */
function title(sc, html, { x, y, size, at, out, cls = '', from = 'rise', stagger = 0.022, dur = 0.8, to = 'up', c = x === undefined }) {
  const n = box(sc).appendChild(el('h2', `h ${c ? 'c' : ''} ${cls}`, html, { top: `${y}px`, fontSize: `${size}px`, ...(c ? {} : { left: `${x}px` }) }));
  const ch = split(n);
  if (from === 'rise') tl.fromTo(ch, { yPercent: 125, rotate: 9 }, { yPercent: 0, rotate: 0, duration: dur, stagger, ease: 'expo.out' }, at);
  if (from === 'depth') { n.querySelectorAll('.mask').forEach(m => { m.style.overflow = 'visible'; });
    tl.fromTo(ch, { z: 900, opacity: 0, rotateY: i => (i % 2 ? 50 : -50), filter: 'blur(14px)' }, { z: 0, opacity: 1, rotateY: 0, filter: 'blur(0px)', duration: dur, stagger: { each: stagger, from: 'center' }, ease: 'expo.out' }, at); }
  if (from === 'slam') { n.querySelectorAll('.mask').forEach(m => { m.style.overflow = 'visible'; }); tl.fromTo(n, { scale: 2.6, opacity: 0, filter: 'blur(22px)' }, { scale: 1, opacity: 1, filter: 'blur(0px)', duration: dur, ease: 'expo.out' }, at); }
  if (from !== 'slam') tl.fromTo(n, { opacity: 0 }, { opacity: 1, duration: 0.02 }, at);
  tl.set(n, { opacity: 0 }, 0);
  if (out !== undefined) {
    if (to === 'up') { tl.to(ch, { yPercent: -125, duration: 0.42, stagger: 0.008, ease: 'power3.in' }, out - 0.45); tl.set(n, { opacity: 0 }, out + 0.35); }
    if (to === 'zoom') tl.to(n, { scale: 3.4, opacity: 0, filter: 'blur(26px)', duration: 0.5, ease: 'power3.in' }, out - 0.5);
    if (to === 'fade') tl.to(n, { opacity: 0, filter: 'blur(16px)', duration: 0.5, ease: 'power2.in' }, out - 0.5);
  }
  return n;
}
function small(sc, text, { x, y, at, out, c = x === undefined, style = {} }) {
  const n = box(sc).appendChild(el('p', `k ${c ? 'c' : ''}`, text, { top: `${y}px`, ...(c ? {} : { left: `${x}px` }), ...style }));
  tl.fromTo(n, { letterSpacing: '.7em' }, { letterSpacing: '.3em', duration: 0.9, ease: 'expo.out' }, at); tl.fromTo(n, { opacity: 0 }, { opacity: 1, duration: 0.25 }, at);
  tl.set(n, { opacity: 0 }, 0);
  if (out !== undefined) tl.to(n, { opacity: 0, duration: 0.3 }, out - 0.3);
  return n;
}
const show = (name, a, b) => { tl.set(box(name), { visibility: 'visible' }, Math.max(0.0001, a)); tl.set(box(name), { visibility: 'hidden' }, b); };
const to = (o, v, at, duration = 1, ease = 'power3.inOut') => tl.to(o, { ...v, duration, ease }, at);
const set = (o, v, at) => tl.set(o, v, at);
const hit = (at, { zoom = 0.16, flash = 0.5, ca = 5, shake = 0.09, bloom = 1.7 } = {}) => {
  tl.fromTo(S.post, { zoom }, { zoom: 0, duration: 0.7, ease: 'expo.out' }, at); tl.fromTo(S.post, { ca }, { ca: 0.6, duration: 1.1, ease: 'expo.out' }, at);
  tl.fromTo(S.flash, { a: flash }, { a: 0, duration: 0.6, ease: 'power2.out' }, at); tl.fromTo(S.cam, { shake }, { shake: 0, duration: 0.8, ease: 'power2.out' }, at); tl.fromTo(S.post, { bloom }, { bloom: 0.75, duration: 1.2 }, at);
};
/** A whip between two shots: the picture smears along (x, y), peaking exactly on the cut. */
const whip = (at, x = 0.3, y = 0, d = 0.34) => { tl.fromTo(S.post, { bx: 0, by: 0 }, { bx: x, by: y, duration: d, ease: 'power3.in' }, at - d); tl.fromTo(S.post, { bx: x, by: y }, { bx: 0, by: 0, duration: d * 1.35, ease: 'expo.out' }, at); };

// ================================================================== 1  PULSE
{
  const s = 'pulse', a = T.pulse, b = T.question;
  show(s, 0, b);
  set(S.heart, { s: 1.55, light: 0, rim: 0, ry: -0.5, x: 0, y: -0.02, form: 1, solid: 1 }, 0);
  set(S.bg, { amt: 0 }, 0); set(S.cells, { a: 0 }, 0); set(S.post, { fade: 1, vig: 1 }, 0); set(S.cam, { z: 11 }, 0);
  for (const k of SYS) set(S.art[k], { reveal: 0, p: 0.02, on: 1 }, 0);
  to(S.heart, { rim: 0.55, light: 0.05 }, 1.0, 2.4, 'power2.inOut');
  to(S.heart, { ry: 0.32 }, 0.8, 7.2, 'none');
  to(S.cam, { z: 8.6 }, 0.2, 5, 'power1.inOut');
  to(S.cells, { a: 0.35 }, 2, 3, 'none');
  SYS.forEach((k, i) => tl.to(S.art[k], { reveal: 1, duration: 1.25, ease: 'power2.inOut' }, 2.45 + i * 0.28));
  // one of them narrows: its colour climbs, the others fall back, the camera leans in
  to(S.art.LAD, { p: 0.86 }, 5.0, 1.5, 'power2.inOut');
  to(S.art.LCX, { on: 0.12 }, 5.0, 1.0); to(S.art.RCA, { on: 0.12 }, 5.0, 1.0);
  to(S.cam, { z: 5.6, x: 0.32, y: -0.25 }, 4.9, 2.9, 'power2.inOut');
  to(S.heart, { ry: 0.05 }, 4.9, 2.9, 'power2.inOut');
  title(s, 'Unnoticed.', { y: 838, size: 118, at: 6.3, out: 7.9, to: 'fade', stagger: 0.05, dur: 1.2 });
  small(s, 'Three small arteries', { y: 900, at: 2.7, out: 4.5 });
  tl.to(S.post, { fade: 0, duration: 0.3, ease: 'power2.in' }, 7.68);
}
// ================================================================== 2  QUESTION
{
  const s = 'question', a = T.question, b = T.drop;
  show(s, a, b);
  set(S.post, { fade: 1 }, a); set(S.heart, { s: 0 }, a); set(S.cam, { z: 9.5, x: 0, y: 0 }, a); set(S.cells, { a: 0.9 }, a); set(S.bg, { amt: 0.55 }, a);
  set(S.chips, { tunnel: 1, fly: 0 }, a); tl.fromTo(S.chips, { a: 0 }, { a: 0.85, duration: 0.5 }, a);
  tl.to(S.chips, { fly: 1, duration: b - a, ease: 'power1.in' }, a);
  title(s, 'What if', { y: 400, size: 250, at: a + 0.35, out: a + 1.32, from: 'depth', to: 'zoom', stagger: 0.03 });
  title(s, 'an <em class="g">ordinary</em> visit', { y: 410, size: 220, at: a + 1.18, out: a + 2.32, from: 'depth', to: 'zoom', stagger: 0.018, dur: 0.7 });
  title(s, 'could tell you <em class="g">more?</em>', { y: 410, size: 220, at: a + 2.18, out: b, from: 'depth', to: 'zoom', stagger: 0.018, dur: 0.7 });
  to(S.cam, { roll: 0.14 }, a, b - a, 'power2.in');
  tl.to(S.post, { zoom: 0.24, ca: 5, duration: 0.7, ease: 'power3.in' }, b - 0.7);
}
// ================================================================== 3  DROP
{
  const s = 'drop', a = T.drop, b = T.data;
  show(s, a, b + 0.1);
  set(S.chips, { a: 0, tunnel: 0 }, a); set(S.cam, { roll: 0, z: 9.5 }, a); set(S.bg, { amt: 1.15 }, a); set(S.cells, { a: 1 }, a);
  set(S.heart, { s: 1.75, light: 0.42, rim: 1.0, ry: -0.9, x: 0, y: -0.05, halo: 0.55 }, a);
  for (const k of SYS) set(S.art[k], { reveal: 1, on: 1, p: P[k] }, a);
  hit(a, { zoom: 0.36, flash: 1, ca: 10, shake: 0.22, bloom: 2.6 });
  tl.fromTo(S.heart, { s: 2.6 }, { s: 1.7, duration: 1.3, ease: 'expo.out' }, a);
  to(S.heart, { ry: 0.5 }, a, 4, 'none');
  tl.fromTo(S.rings, { a: 0, s: 0.4 }, { a: 1, s: 1.75, duration: 1.5, ease: 'expo.out' }, a);
  title(s, 'Coronary Risk', { y: 292, size: 236, at: a + 0.75, from: 'depth', stagger: 0.03, dur: 1.1, out: b, to: 'zoom' });
  title(s, '<em class="g">Explorer</em>', { y: 492, size: 296, at: a + 1.3, from: 'depth', stagger: 0.045, dur: 1.2, out: b + 0.04, to: 'zoom' });
  small(s, 'See coronary risk, artery by artery', { y: 830, at: a + 1.7, out: b - 0.1 });
  to(S.bars, { k: 0 }, a, 0.9, 'expo.out');
  to(S.safety, { a: 1 }, a + 1.6, 0.6);
}
// ================================================================== 4  DATA
{
  const s = 'data', a = T.data, b = T.paint, join = 19.5;
  show(s, a, b + 0.1);
  whip(a, 0, 0.32);
  set(S.heart, { solid: 0, pts: 1, form: 0, s: 1.35, x: 0.55, y: 0, ry: -0.6, light: 1, rim: 1, halo: 0 }, a);
  to(S.rings, { a: 0.5, s: 1.35 }, a, 0.8);
  set(S.chips, { suck: 0, spin: 0, tunnel: 0 }, a); tl.fromTo(S.chips, { a: 0 }, { a: 1, duration: 0.5 }, a + 0.02);
  tl.to(S.chips, { spin: 1, duration: 4, ease: 'none' }, a);
  tl.to(S.chips, { suck: 1, duration: 1.75, ease: 'power2.in' }, join - 1.75);
  tl.to(S.heart, { form: 1, duration: 1.9, ease: 'power2.inOut' }, join - 1.85);
  title(s, '54', { x: 118, y: 236, size: 500, at: a + 0.3, out: a + 2.25, stagger: 0.07 });
  small(s, 'routine measurements', { x: 146, y: 742, at: a + 0.6, out: a + 2.1 });
  title(s, '<span class="g">4</span>', { x: 128, y: 236, size: 500, at: a + 2.2, out: join + 0.1 });
  small(s, 'models', { x: 146, y: 742, at: a + 2.35, out: join });
  title(s, 'One heart.', { x: 118, y: 390, size: 200, at: join + 0.1, out: b - 0.05 });
  title(s, '<em class="g">Three dimensions.</em>', { x: 118, y: 575, size: 132, at: join + 0.55, out: b, stagger: 0.016 });
  set(S.heart, { solid: 1 }, join); tl.to(S.heart, { pts: 0, duration: 0.9 }, join); set(S.heart, { halo: 0.45 }, join);
  hit(join, { zoom: 0.14, flash: 0.75, ca: 6, shake: 0.12, bloom: 2.2 });
  tl.fromTo(S.heart, { s: 1.55 }, { s: 1.4, duration: 1.1, ease: 'expo.out' }, join);
  to(S.heart, { ry: 0.4 }, a, b - a, 'none');
  tl.to(S.heart, { x: 2.0, duration: 1.4, ease: 'expo.out' }, join + 0.02);
  tl.to(S.cam, { z: 8.6, duration: 3.5, ease: 'power2.inOut' }, a);
}
// ================================================================== 5  PAINT
const TAGS = {};
{
  const s = 'paint', a = T.paint, b = T.explore;
  show(s, a, b);
  whip(a, 0.34);
  set(S.heart, { x: 0, y: -0.12, s: 1.5, ry: -0.7, halo: 0.4 }, a); set(S.cam, { z: 9.2 }, a); set(S.bg, { amt: 0.72 }, a);
  for (const k of SYS) set(S.art[k], { p: 0.0, on: 1, reveal: 0 }, a);
  const at = { LAD: a + 1, LCX: a + 2, RCA: a + 3 };
  const NAMES = { LAD: 'Left anterior descending', LCX: 'Left circumflex', RCA: 'Right coronary' };
  const lead = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  lead.setAttribute('class', 'lead');
  box(s).append(lead);
  tl.to(S.heart, { ry: FACING.LAD, duration: 0.9, ease: 'power3.inOut' }, a + 0.1);
  tl.to(S.heart, { ry: FACING.LCX, duration: 0.75, ease: 'power3.inOut' }, a + 1.55);
  tl.to(S.heart, { ry: FACING.RCA, duration: 0.85, ease: 'power3.inOut' }, a + 2.55);
  tl.to(S.heart, { ry: 0.12, duration: 1.3, ease: 'power3.inOut' }, a + 3.9);
  for (const [i, k] of SYS.entries()) {
    tl.to(S.art[k], { reveal: 1, duration: 0.9, ease: 'power2.inOut' }, at[k] - 0.75);
    tl.to(S.art[k], { p: P[k], duration: 0.7, ease: 'power2.inOut' }, at[k] - 0.2);
    tl.fromTo(S.art[k], { wave: 0 }, { wave: 1.5, duration: 1.1, ease: 'none' }, at[k] - 0.1); set(S.art[k], { wave: -1 }, at[k] + 1.05);
    const right = k === 'LAD', col = heatColor(P[k]);
    const n = box(s).appendChild(el('div', 'tag', `<i style="color:${col}"></i><b>${pct(P[k])}</b><span>${k}<small>${NAMES[k]}</small></span>`, right ? { left: '1330px', top: '640px' } : { left: '170px', top: k === 'LCX' ? '300px' : '640px' }));
    const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    g.innerHTML = '<line/><circle r="9"/>';
    lead.append(g);
    const o = TAGS[k] = { a: 0, k: 0, n, g, right, x: right ? 1310 : 640, y: k === 'LCX' ? 344 : 684 };
    tl.to(o, { k: 1, duration: 0.45, ease: 'power3.out' }, at[k]);
    tl.fromTo(n, { opacity: 0, x: right ? 70 : -70 }, { opacity: 1, x: 0, duration: 0.6, ease: 'expo.out' }, at[k] + 0.12); tl.set(n, { opacity: 0 }, 0);
  }
  small(s, 'Example patient · real estimates', { y: 84, at: a + 0.5, out: b - 0.2 });
  tl.to(S.cam, { z: 8.2, duration: b - a, ease: 'none' }, a);
  tl.to(box(s), { opacity: 0, duration: 0.3 }, b - 0.35);
  tl.to(S.heart, { z: 7.4, duration: 0.55, ease: 'power3.in' }, b - 0.55);
  tl.to(S.post, { zoom: 0.3, duration: 0.4, ease: 'power3.in' }, b - 0.4);
}
// ================================================================== 6  EXPLORE
{
  const s = 'explore', a = T.explore, b = T.whatif, R = PANELS.reveal, V = PANELS.views, cut = 30;
  show(s, a, b);
  hit(a, { zoom: 0.26, flash: 0.35, ca: 5, shake: 0.06, bloom: 1.4 });
  set(S.heart, { s: 0, z: 0, halo: 0 }, a); set(S.rings, { a: 0 }, a); set(S.cam, { z: 9.5, x: 0, y: 0 }, a); set(S.bg, { amt: 0.9 }, a);
  for (const k of SYS) set(S.art[k], { on: 1, p: P[k], reveal: 1 }, a);
  set(R, { a: 1, z: -7, ry: -0.95, rx: 0.4, w: 8.2, ct: 0, edge: 1 }, a);
  tl.to(R, { z: 0, ry: -0.16, rx: 0.05, duration: 1.25, ease: 'expo.out' }, a); tl.to(R, { ct: 3.4, duration: 2, ease: 'none' }, a); tl.fromTo(R, { sheen: -0.4 }, { sheen: 1.8, duration: 1.4, ease: 'power1.inOut' }, a + 0.35);
  tl.to(R, { z: 2.4, ry: 0.1, duration: 0.7, ease: 'power3.in' }, cut - 0.7);
  whip(cut, -0.3); set(R, { a: 0 }, cut);
  set(V, { a: 1, w: 9.4, cx: 0.5, cy: 0.53, cw: 0.8, ct: 0, ry: 0.05, edge: 0 }, cut);
  tl.to(V, { ct: 4, duration: 2.5, ease: 'none' }, cut); tl.to(V, { ct: 7.4, duration: 3.5, ease: 'none' }, cut + 2.5);
  tl.to(V, { cw: 0.66, duration: 2.5, ease: 'power1.inOut' }, cut); tl.fromTo(V, { cw: 0.5 }, { cw: 0.86, duration: 2.6, ease: 'expo.out' }, cut + 2.5);
  tl.fromTo(V, { ry: 0.12 }, { ry: -0.12, duration: 5.6, ease: 'sine.inOut' }, cut);
  hit(32.5, { zoom: 0.2, flash: 0.3, ca: 5, shake: 0.07, bloom: 1.5 });
  title(s, 'Turn it.', { x: 110, y: 800, size: 150, at: cut + 0.08, out: cut + 1.12 });
  title(s, 'Move in.', { x: 110, y: 800, size: 150, at: cut + 1.0, out: cut + 2.42 });
  title(s, 'Look <em class="g">through.</em>', { x: 110, y: 800, size: 150, at: cut + 2.5, out: b - 0.2 });
}
// ================================================================== 7  WHAT IF
{
  const s = 'whatif', a = T.whatif, b = T.why, X = PANELS.whatif;
  show(s, a, b);
  whip(a, 0.34); set(PANELS.views, { a: 0 }, a);
  set(X, { a: 1, w: 9.0, cx: 0.5, cy: 0.5, cw: 1, ct: 0, ry: 0.2, rx: 0.06, z: -0.6, edge: 0.9 }, a);
  // the input ... the answer ... the second input ... the second answer
  tl.to(X, { cx: 0.113, cy: 0.47, cw: 0.226, ry: 0.2, z: 0, x: -1.82, w: 5.35, duration: 0.95, ease: 'power3.inOut' }, a + 0.1);
  tl.to(X, { ct: 1.2, duration: 1.45, ease: 'none' }, a); set(X, { ct: 1.28 }, 37.6);
  tl.to(X, { cx: 0.83, cy: 0.31, cw: 0.34, ry: -0.2, x: 2.2, w: 6.0, duration: 0.55, ease: 'power4.inOut' }, 37.75); whip(38.02, 0.24, 0, 0.24);
  tl.to(X, { ct: 3.0, duration: 1.5, ease: 'none' }, 38.05);
  tl.to(X, { cx: 0.113, cy: 0.35, cw: 0.226, ry: 0.2, x: -1.82, w: 5.35, duration: 0.55, ease: 'power4.inOut' }, 39.3); whip(39.58, -0.24, 0, 0.24);
  tl.to(X, { ct: 4.12, duration: 0.6, ease: 'none' }, 39.55); set(X, { ct: 4.16 }, 40.2);
  tl.to(X, { cx: 0.5, cy: 0.5, cw: 1, ry: 0, rx: 0, x: 0, w: 8.6, duration: 0.8, ease: 'power4.inOut' }, 40.4);
  tl.to(X, { ct: 7.6, duration: 2.9, ease: 'none' }, 41.0); hit(41, { zoom: 0.12, flash: 0.25, ca: 4, shake: 0.05, bloom: 1.3 });
  tl.to(X, { x: -1.7, w: 6.6, ry: 0.32, duration: 1.1, ease: 'expo.out' }, 41.15);
  title(s, 'One value.', { x: 1190, y: 400, size: 150, at: a + 0.95, out: 37.9, stagger: 0.025 });
  small(s, 'Ejection fraction 40 → 60', { x: 1200, y: 590, at: a + 1.2, out: 37.8, style: { fontSize: '20px' } });
  title(s, '95% <em class="g">→ 81%</em>', { x: 96, y: 410, size: 160, at: 38.1, out: 39.5, stagger: 0.03 });
  small(s, 'Overall estimate', { x: 104, y: 610, at: 38.2, out: 39.4 });
  title(s, 'Then another.', { x: 1190, y: 420, size: 124, at: 39.62, out: 40.85, stagger: 0.016 });
  title(s, '<span class="g">7%</span>', { x: 1370, y: 270, size: 400, at: 41.15, from: 'slam', dur: 0.7, out: b, to: 'fade' });
  small(s, 'Non-anginal chest pain', { x: 1392, y: 700, at: 41.4, out: b - 0.15 }); small(s, 'instead of typical angina', { x: 1392, y: 742, at: 41.55, out: b - 0.15, style: { opacity: 0 } });
}
// ================================================================== 8  WHY
{
  const s = 'why', a = T.why, b = T.careful, X = PANELS.explain;
  show(s, a, b);
  whip(a, 0, -0.32); set(PANELS.whatif, { a: 0, x: 0 }, a);
  set(X, { a: 1, w: 9, cx: 0.5, cy: 0.5, cw: 1, ct: 0.4, ry: -0.3, rx: 0.12, z: -1, x: 0, edge: 0.9 }, a);
  tl.to(X, { cx: 0.862, cy: 0.52, cw: 0.275, ry: -0.2, rx: 0.03, z: 0, x: 2.2, w: 6.2, duration: 1.35, ease: 'power3.inOut' }, a + 0.15);
  tl.to(X, { ct: 5.4, duration: 5.4, ease: 'none' }, a);
  title(s, 'Not just', { x: 120, y: 330, size: 150, at: a + 0.45, out: a + 2.35 }); title(s, 'a number.', { x: 120, y: 470, size: 150, at: a + 0.75, out: a + 2.4 });
  tl.to(X, { w: 5.0, x: -2.5, ry: 0.34, cw: 0.275, edge: 1, duration: 1.0, ease: 'power4.inOut' }, a + 2.1);
  const max = DATA.why[0].relative_contribution_pct;
  title(s, 'It shows you <em class="g">why.</em>', { x: 1006, y: 168, size: 128, at: a + 2.45, out: b, stagger: 0.02 });
  small(s, 'What drove this LAD estimate', { x: 1014, y: 316, at: a + 2.7, out: b - 0.1 });
  DATA.why.forEach((w, i) => {
    const up = w.attribution > 0, px = 640 * w.relative_contribution_pct / max, t0 = a + 2.7 + i * 0.15;
    const n = box(s).appendChild(el('div', `bar ${up ? '' : 'low'}`, `<div class="n">${LABELS[w.feature]}<small>${formatValue(w.feature, w.value)}</small></div><div class="b" style="width:${px}px"></div><div class="v" style="left:${px + 18}px">${w.relative_contribution_pct.toFixed(0)}%</div>`, { top: `${386 + i * 104}px` }));
    tl.set(n, { opacity: 0 }, 0); tl.fromTo(n, { opacity: 0, x: 120 }, { opacity: 1, x: 0, duration: 0.6, ease: 'expo.out' }, t0);
    tl.fromTo(n.querySelector('.b'), { scaleX: 0 }, { scaleX: 1, duration: 0.8, ease: 'expo.out' }, t0 + 0.05); tl.fromTo(n.querySelector('.v'), { opacity: 0 }, { opacity: 1, duration: 0.3 }, t0 + 0.45); tl.set(n.querySelector('.v'), { opacity: 0 }, 0);
    tl.to(n, { opacity: 0, x: -60, duration: 0.3, ease: 'power2.in' }, b - 0.42 + i * 0.03);
  });
}
// ================================================================== 9  CAREFUL
{
  const s = 'careful', a = T.careful, b = T.honest, X = PANELS.threshold;
  show(s, a, b);
  whip(a, -0.34); set(PANELS.explain, { a: 0, x: 0 }, a);
  set(X, { a: 1, w: 6.3, cx: 0.86, cy: 0.62, cw: 0.36, ct: 0.3, ry: 0.1, rx: 0.1, z: -1.4, x: 2.25, edge: 0.8 }, a);
  tl.to(X, { ry: -0.26, rx: 0.02, z: 0.1, cw: 0.275, duration: 3.9, ease: 'sine.inOut' }, a); tl.to(X, { ct: 4.4, duration: 3.9, ease: 'none' }, a);
  title(s, 'How careful?', { x: 96, y: 372, size: 146, at: a + 0.4, out: b - 0.1 }); title(s, '<em class="g">You decide.</em>', { x: 96, y: 526, size: 146, at: a + 1.35, out: b - 0.05 });
}
// ================================================================== 10  HONEST
{
  const s = 'honest', a = T.honest, b = T.proof, X = PANELS.warning;
  show(s, a, b);
  set(PANELS.threshold, { a: 0, x: 0 }, a);
  tl.fromTo(S.post, { glitch: 1 }, { glitch: 0, duration: 0.85, ease: 'steps(9)' }, a); tl.fromTo(S.flash, { a: 0.35 }, { a: 0, duration: 0.4 }, a);
  set(S.bg, { amt: 0.35 }, a); set(S.cells, { a: 0.5 }, a);
  set(X, { a: 0.5, w: 9.2, cx: 0.5, cy: 0.5, cw: 1, ct: 0.2, ry: 0.24, rx: 0.1, z: -1.4, x: 0, edge: 0.2 }, a);
  tl.to(X, { ct: 5.3, duration: 4.6, ease: 'none' }, a); tl.to(X, { cx: 0.862, cy: 0.3, cw: 0.275, x: 2.2, w: 6.2, ry: -0.22, a: 1, duration: 1.5, ease: 'power3.inOut' }, a + 0.2); tl.to(X, { z: -0.5, duration: 5.5, ease: 'none' }, a + 0.3); tl.to(X, { cy: 0.635, duration: 1.3, ease: 'power3.inOut' }, a + 1.9);
  title(s, 'It knows', { x: 96, y: 214, size: 160, at: a + 1.0, out: b - 0.12 }); title(s, 'its <em class="g">limits.</em>', { x: 96, y: 376, size: 160, at: a + 1.25, out: b - 0.08 });
  const c = box(s).appendChild(el('div', 'card', '<p class="k2">Unreliable from age 60</p><p>For these patients the RCA model was<br>not clearly better than chance:<br>ROC-AUC 0.56, 95% CI 0.46–0.68.</p>', { left: '96px', top: '620px' }));
  tl.set(c, { opacity: 0 }, 0); tl.fromTo(c, { opacity: 0, y: 90, rotateX: -35 }, { opacity: 1, y: 0, rotateX: 0, duration: 0.9, ease: 'expo.out' }, a + 1.6); tl.to(c, { opacity: 0, y: -40, duration: 0.35, ease: 'power2.in' }, b - 0.4);
  tl.to(X, { a: 0, duration: 0.4 }, b - 0.4);
}
// ================================================================== 11  PROOF
{
  const s = 'proof', a = T.proof, b = T.everywhere;
  show(s, a, b);
  hit(a, { zoom: 0.12, flash: 0.25, ca: 4, shake: 0.05, bloom: 1.4 }); set(S.bg, { amt: 0.6 }, a); set(S.cells, { a: 0.6 }, a);
  set(S.dots, { lit: 0, spread: 0 }, a); tl.fromTo(S.dots, { a: 0 }, { a: 1, duration: 0.5 }, a + 0.02); tl.to(S.dots, { lit: 1, duration: 1.2, ease: 'none' }, a + 0.9); tl.to(S.dots, { spread: 1, duration: 1.7, ease: 'power3.in' }, a + 1.55);
  tl.fromTo(S.cam, { z: 13, y: -0.4 }, { z: 9.3, y: 0, duration: 3, ease: 'power2.inOut' }, a);
  title(s, '303 patients.', { y: 120, size: 130, at: a + 0.2, out: a + 1.45 }); title(s, '<em class="g">61</em> set aside first.', { y: 120, size: 130, at: a + 1.66, out: a + 2.95 });
  hit(a + 3, { zoom: 0.2, flash: 0.45, ca: 6, shake: 0.1, bloom: 1.8 }); tl.to(S.dots, { a: 0.0, duration: 0.5 }, a + 2.85);
  title(s, '0.85', { y: 190, size: 470, at: a + 3.0, from: 'slam', dur: 0.8, out: b, to: 'zoom' });
  small(s, 'ROC-AUC, overall disease', { y: 700, at: a + 3.2, out: b - 0.2 }); small(s, '95% CI 0.74–0.94 · 61 unseen patients, scored once', { y: 744, at: a + 3.35, out: b - 0.2, style: { textTransform: 'none', fontSize: '23px' } });
  [['LAD', '0.79'], ['LCX', '0.73'], ['RCA', '0.70']].forEach(([k, v], i) => { const n = box(s).appendChild(el('div', 'auc', `<b>${v}</b><span>${k}</span>`, { left: `${640 + i * 240}px`, top: '820px', width: '160px' }));
    tl.set(n, { opacity: 0 }, 0); tl.fromTo(n, { opacity: 0, y: 50 }, { opacity: 1, y: 0, duration: 0.6, ease: 'expo.out' }, a + 3.7 + i * 0.12); tl.to(n, { opacity: 0, duration: 0.25 }, b - 0.4); });
}
// ================================================================== 12  EVERYWHERE
{
  const s = 'everywhere', a = T.everywhere, b = T.end, L = PANELS.landing, M = PANELS.theme, F = PANELS.phone;
  show(s, a, b);
  hit(a, { zoom: 0.26, flash: 0.3, ca: 5, shake: 0.08, bloom: 1.6 }); set(S.bg, { amt: 1.1 }, a); set(S.cells, { a: 1 }, a); set(S.cam, { z: 9.5, x: 0, y: 0 }, a);
  const row = (txt, y, dir, cls) => { const n = box(s).appendChild(el('div', `row ${cls}`, `${txt} `.repeat(5), { top: `${y}px`, left: '0px' })); tl.fromTo(n, { x: dir < 0 ? 0 : -2600 }, { x: dir < 0 ? -2600 : 0, duration: b - a, ease: 'none' }, a); return n; };
  row('CALIBRATED · EXPLAINED ·', 70, -1, 'outline'); row('OFFLINE · OPEN TO SEE ·'.replace('OFFLINE · OPEN TO SEE ·', 'REAL ANATOMY · REAL ANSWERS ·'), 770, 1, 'outline');
  // desk
  set(L, { a: 1, w: 6.7, x: 0, y: 0.38, ry: 0.6, rx: 0.1, z: -9, ct: 0.2, edge: 1 }, a); tl.to(L, { z: 0, ry: 0.1, rx: 0.02, duration: 1.0, ease: 'expo.out' }, a); tl.to(L, { ct: 5.2, duration: 4.4, ease: 'none' }, a + 0.2);
  title(s, 'On your desk.', { y: 872, size: 112, at: a + 0.4, out: a + 1.75 });
  // phone
  tl.to(L, { x: -1.9, z: -1.6, ry: 0.5, duration: 0.95, ease: 'power3.inOut' }, a + 1.3);
  set(F, { a: 1, w: 2.1, x: 6.5, y: -5, ry: -1.2, rz: 0.3, z: 1, ct: 0, edge: 1, r: 0.055 }, a + 1.3); tl.to(F, { x: 2.35, y: 0.1, ry: -0.32, rz: 0.03, duration: 1.0, ease: 'expo.out' }, a + 1.45); tl.to(F, { ct: 4.3, duration: 3.6, ease: 'none' }, a + 1.9);
  title(s, 'On your phone.', { x: 330, y: 872, size: 112, at: a + 1.75, out: a + 3.45 });
  // day and night
  tl.to(L, { x: -9, ry: 1.2, duration: 0.7, ease: 'power3.in' }, a + 3.0); set(L, { a: 0 }, a + 3.8); tl.to(F, { x: 8, ry: -1.4, duration: 0.7, ease: 'power3.in' }, a + 3.0); set(F, { a: 0 }, a + 3.8);
  whip(a + 3.6, 0.28); set(M, { a: 1, w: 7.0, y: 0.34, ct: 0.35, z: -0.4, ry: -0.1, edge: 1 }, a + 3.6); tl.to(M, { ct: 3.4, duration: 3.2, ease: 'none' }, a + 3.95); tl.to(M, { ry: 0.12, z: 0.35, duration: 3.4, ease: 'sine.inOut' }, a + 3.6);
  title(s, 'By day.', { y: 876, size: 112, at: a + 4.55, out: a + 5.95 }); title(s, 'Or by <em class="g">night.</em>', { y: 876, size: 112, at: a + 6.0, out: b - 0.25 });
  tl.to(M, { z: -22, rz: 1.6, a: 0, duration: 0.8, ease: 'power3.in' }, b - 0.8); tl.to(box(s), { opacity: 0, duration: 0.3 }, b - 0.35); tl.to(S.post, { zoom: -0.3, ca: 6, duration: 0.7, ease: 'power3.in' }, b - 0.7);
  tl.to(S.safety, { a: 0, duration: 0.3 }, b - 0.4);
}
// ================================================================== 13  END
{
  const s = 'end', a = T.end, b = TL.total;
  show(s, a, b + 1);
  hit(a, { zoom: 0.4, flash: 1, ca: 10, shake: 0.2, bloom: 2.8 });
  set(S.heart, { s: 1.7, x: 0, y: 1.0, z: -1.4, ry: -0.7, rx: 0.08, light: 0.8, rim: 1.0, solid: 1, pts: 0, form: 1, halo: 0.5 }, a); set(S.bg, { amt: 0.8 }, a); set(S.cells, { a: 1 }, a); set(S.cam, { z: 9.5, x: 0, y: 0 }, a);
  for (const k of SYS) set(S.art[k], { reveal: 1, on: 1, p: P[k], wave: -1 }, a);
  tl.fromTo(S.rings, { a: 0, s: 0.3 }, { a: 0.9, s: 1.9, duration: 1.8, ease: 'expo.out' }, a);
  tl.fromTo(S.heart, { s: 2.8 }, { s: 1.3, duration: 1.6, ease: 'expo.out' }, a); to(S.heart, { ry: 0.75 }, a, b - a, 'none');
  to(S.heart, { light: 0.6 }, a + 1, 2);
  title(s, 'Coronary Risk <em class="g">Explorer</em>', { y: 560, size: 186, at: a + 1.0, from: 'depth', stagger: 0.022, dur: 1.2 });
  title(s, 'See coronary risk, artery by artery.', { y: 764, size: 62, at: a + 3.0, stagger: 0.012 });
  small(s, 'For decision support and education only', { y: 878, at: a + 4.2, style: { color: '#dfe3f2' } });
  small(s, 'Not a diagnostic device or a substitute for clinical assessment or coronary angiography.', { y: 918, at: a + 4.4, style: { textTransform: 'none' } }).style.fontSize = '21px';
  small(s, 'Multimodal AI Hackathon 2026 · Track A  |  Anatomy: BodyParts3D © DBCLS, CC BY 4.0  |  Data: Z-Alizadeh Sani, UCI', { y: 986, at: a + 5.2, style: { textTransform: 'none' } }).style.fontSize = '17px';
  tl.to(S.cam, { z: 8.7, duration: b - a, ease: 'none' }, a);
  tl.to(S.post, { fade: 0, duration: 1.3, ease: 'power2.inOut' }, b - 1.5); tl.to(box(s), { opacity: 0, duration: 1.1, ease: 'power2.inOut' }, b - 1.5);
}
// letter-spacing of the long lines must not end at the wide setting used for short labels
for (const n of document.querySelectorAll('.k')) if (n.style.textTransform === 'none') { n.style.letterSpacing = '0'; gsap.getTweensOf(n).forEach(t => { if (t.vars.letterSpacing) { t.vars.letterSpacing = '.01em'; t.vars.startAt && (t.vars.startAt.letterSpacing = '.12em'); } }); }

// ------------------------------------------------------------------ the electrocardiogram of the opening: its head stays in view while the trace runs past
const ecg = (() => {
  const v = 560, base = 540, end = T.question * v, pts = ['M-2400,540'];
  for (const t of BEATS.filter(t => t < T.question)) for (const [dx, dy] of [[-96, 0], [-78, -13], [-60, 0], [-30, 0], [-18, 16], [0, -230], [17, 92], [30, 0], [84, 0], [112, -34], [146, 0]]) pts.push(`L${t * v + dx},${base + dy}`);
  pts.push(`L${end},${base}`);
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'ecg');
  svg.innerHTML = `<g><path d="${pts.join(' ')}"/><circle r="6"/></g>`;
  box('pulse').prepend(svg);
  const g = svg.firstChild, p = g.firstChild, c = g.lastChild, L = p.getTotalLength(), at = [];
  for (let i = 0; i <= 6000; i++) { const q = p.getPointAtLength(L * i / 6000); at.push([q.x, q.y, L * i / 6000]); }
  p.style.strokeDasharray = L;
  return t => {
    if (t > T.question) return;
    const x = t * v; let q = at.find(a => a[0] >= x) || at[at.length - 1];
    p.style.strokeDashoffset = L - q[2];
    c.setAttribute('cx', q[0]); c.setAttribute('cy', q[1]);
    const k = smoothstep(t, 2.2, 3.6);
    g.setAttribute('transform', `translate(${lerp(960, 1500, k) - x} ${k * 330}) `);
    svg.style.opacity = (1 - 0.35 * k) * (1 - smoothstep(t, 5.0, 6.0));
  };
})();

// Visit the whole film once in order, so that every tween has read its starting values before anyone jumps around.
for (let t = 0; t <= TL.total; t += 1 / 30) tl.time(t, true);

// ------------------------------------------------------------------ draw one moment
const v3 = new THREE.Vector3(), v4 = new THREE.Vector3(), col = new THREE.Color();
const flashEl = document.getElementById('flash'), [barA, barB] = document.querySelectorAll('#bars i'), safety = document.getElementById('safety');
export async function seek(t) {
  tl.time(Math.min(t, TL.total - 1e-3), true);
  const { cam, heart: h, post } = S, bpm = 100 / 60;
  // camera
  const sh = cam.shake;
  camera.fov = cam.fov; camera.updateProjectionMatrix();
  camera.position.set(cam.x + sh * Math.sin(t * 71), cam.y + sh * Math.cos(t * 83), cam.z);
  camera.rotation.set(0, 0, cam.roll + sh * 0.06 * Math.sin(t * 57));
  // the heart beats on the film's heartbeats, or on every second beat of the music
  const inScore = t > T.question && t < 78, last = inScore ? Math.floor(t) : Math.max(-9, ...BEATS.filter(b => b <= t)), since = t - last;
  const beat = Math.exp(-(((since - 0.07) / 0.06) ** 2)) + 0.45 * Math.exp(-(((since - 0.31) / 0.08) ** 2));
  pivot.visible = h.s > 0.001;
  pivot.position.set(h.x, h.y, h.z);
  pivot.scale.setScalar(Math.max(1e-4, h.s * (1 + 0.026 * beat * h.beat)));
  pivot.rotation.set(h.rx, h.ry, 0);
  tissue.forEach(o => { o.visible = h.solid > 0.5; });
  heartPoints.uForm.value = h.form; heartPoints.uA.value = h.pts; heartPoints.uT.value = t;
  keyLights.forEach(l => { l.intensity = l.userData.i * h.light; }); rimLights.forEach(l => { l.intensity = l.userData.i * h.rim; }); scene.environmentIntensity = 0.14 * h.light;
  for (const s of SYS) {
    const a = S.art[s], m = mats[s], risk = smoothstep(a.p, 0.35, 0.95);
    m.color.copy(DIM).lerp(col.set(heatColor(a.p)), a.on);
    m.emissive.copy(m.color).multiplyScalar((0.16 + 0.12 * beat) * a.on * (h.light < 0.2 ? 3.2 : 1));
    fx.own[s].uPulse.value = 0.55 * a.on; fx.own[s].uGlow.value = 0.35 * risk * a.on; fx.own[s].uWave.value = a.wave;
    fx.halos[s].uniforms.uIntensity.value = (0.25 + 0.95 * risk) * a.on;
    fx.setReveal(s, a.reveal);
  }
  fx.shared.uBeat.value = bpm;
  fx.update(t);
  glow.position.set(h.x, h.y, h.z - 1.2); glow.scale.setScalar(Math.max(0.6, h.s || 1)); glow.quaternion.copy(camera.quaternion);
  const ring = RINGS.filter(r => r[0] <= t && t - r[0] < 1.5).pop();
  glow.material.uniforms.uG.value = h.halo * (0.34 + 0.4 * beat) * (h.s > 0 ? 1 : 0); glow.material.uniforms.uR.value = ring ? (t - ring[0]) / 1.5 : -1; glow.material.uniforms.uS.value = ring ? ring[1] : 0;
  // surroundings
  const b = backdrop.uniforms;
  b.uTime.value = t * 1.8 + 20; b.uBeat.value = beat * 0.7; b.uAmt.value = S.bg.amt; b.uHeart.value.set(h.x / 4.5, h.y / 2.5);
  cells.uniforms.uTime.value = t * 1.4 + 9; cells.uniforms.uOpacity.value = S.cells.a * 0.8; cells.uniforms.uKick.value = ring ? ring[1] * 0.5 * Math.exp(-(t - ring[0]) * 3) : 0; cells.uniforms.uHeart.value.set(h.x, h.y, h.z + 1); cells.uniforms.uPx.value = 1.1;
  rings.group.visible = S.rings.a > 0.01; rings.group.position.copy(pivot.position); rings.group.scale.setScalar(S.rings.s); rings.uniforms.uOpacity.value = S.rings.a; rings.update(t * 1.6);
  rings.group.children.forEach(m => { m.material.uniforms.uTime.value = t * 2.4; m.material.uniforms.uOpacity.value = S.rings.a; });
  dots.pts.visible = S.dots.a > 0.01; dots.u.uA.value = S.dots.a; dots.u.uLit.value = S.dots.lit; dots.u.uSp.value = S.dots.spread; dots.u.uT.value = t;
  // measurement labels: a tunnel to fly through, or a helix that is drawn into the heart
  for (const s of chips) {
    const { i, n, r, q } = s.userData;
    s.visible = S.chips.a > 0.01;
    if (!s.visible) continue;
    if (S.chips.tunnel) {
      const depth = -34 + ((i / n) * 44 + S.chips.fly * 62) % 44, an = i * 2.4, R = 2.5 + 2.3 * r;
      s.position.set(Math.cos(an) * R * 1.5, Math.sin(an) * R, depth);
      s.material.opacity = S.chips.a * smoothstep(depth, -34, -20) * (1 - smoothstep(depth, 5.5, 8.5)); s.scale.set(2.3, 0.374, 1);
    } else {
      const k = clamp(S.chips.suck * 1.6 - r * 0.6, 0, 1), e = k * k * (3 - 2 * k), an = i * 2.4 + S.chips.spin * 3.2 + e * 5, R = (2.35 + 0.9 * q) * (1 - e), y = ((i + 0.5) / n - 0.5) * 4.7 * (1 - e);
      const z = Math.sin(an) * R;
      s.position.set(h.x + Math.cos(an) * R * 1.12, h.y + y, z);
      s.material.opacity = S.chips.a * (0.35 + 0.65 * smoothstep(z, -3, 2.4)) * lerp(smoothstep(s.position.x, -3.1, -1.2), 1, e) * (1 - smoothstep(e, 0.86, 1)); const w = 1.7 * (1 - 0.75 * e); s.scale.set(w, w * 0.1625, 1);
    }
  }
  // panels
  const live = Object.values(PANELS).filter(p => { p.mesh.visible = p.a > 0.004; return p.mesh.visible; });
  await Promise.all(live.map(footage));
  for (const p of live) {
    const hgt = p.w / p.asp;
    p.mesh.position.set(p.x, p.y, p.z); p.mesh.rotation.set(p.rx, p.ry, p.rz); p.mesh.scale.set(hgt, hgt, 1);
    const u = p.mesh.material.uniforms, half = p.cw / 2;
    u.uC.value.set(clamp(p.cx, half, 1 - half), clamp(p.cy, half, 1 - half), p.cw); u.uA.value = p.a; u.uE.value = p.edge; u.uRad.value = p.r; u.uSh.value = p.sheen;
  }
  // picture
  renderer.setRenderTarget(main); renderer.render(scene, camera);
  bright.uniforms.t.value = main.texture; bright.uniforms.th.value = live.length ? 0.8 : 0.66; run(bright, b1[1]);
  const A = soften(b1[1].texture, b1, 2 * 0.8), B = soften(A, b2, 4), C = soften(B, b3, 8), E = soften(C, b4, 16), St = soften(B, st, 8, 3.2);
  const f = final.uniforms;
  Object.assign(f.t, { value: main.texture }); f.a.value = A; f.b.value = B; f.c.value = C; f.e.value = E; f.s.value = St;
  f.bloom.value = post.bloom * (live.length ? 0.4 : 0.72); f.streak.value = post.streak * (live.length ? 0.35 : 1); f.zoom.value = post.zoom; f.dir.value.set(post.bx, post.by); f.ca.value = live.length ? Math.max(0.05, post.ca - 0.55) : post.ca; f.fade.value = post.fade; f.vig.value = post.vig; f.glitch.value = post.glitch; f.time.value = t;
  run(final, null);
  // page layer
  ecg(t);
  camera.updateMatrixWorld(); pivot.updateMatrixWorld(true);
  if (t >= T.paint && t < T.explore) for (const [k, o] of Object.entries(TAGS)) {
    v3.copy(anatomy.anchors[k].position).applyMatrix4(anatomy.root.matrixWorld).project(camera);
    const x = (v3.x + 1) * W / 2, y = (1 - v3.y) * H / 2, ln = o.g.firstChild, c = o.g.lastChild;
    const facing = v4.copy(anatomy.anchors[k].normal).transformDirection(anatomy.root.matrixWorld).z;
    o.g.style.opacity = Math.min(1, o.k * 1.5) * smoothstep(facing, 0.0, 0.35);
    for (const [n, val] of Object.entries({ x1: x, y1: y, x2: lerp(x, o.x, o.k), y2: lerp(y, o.y, o.k) })) ln.setAttribute(n, val);
    c.setAttribute('cx', x); c.setAttribute('cy', y);
  }
  flashEl.style.opacity = S.flash.a; barA.style.transform = barB.style.transform = `scaleY(${S.bars.k})`; safety.style.opacity = S.safety.a;
}
await document.fonts.ready;
await seek(0);
window.film = { seek, total: TL.total, S, PANELS };
if (new URLSearchParams(location.search).has('play')) { const t0 = performance.now(); const go = async () => { await seek(((performance.now() - t0) / 1000) % TL.total); requestAnimationFrame(go); }; go(); }
document.documentElement.dataset.ready = '1';
