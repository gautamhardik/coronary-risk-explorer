// Ambient 3D layers shared by the landing stage and the explorer: a flowing colour field, a drifting particle
// volume, orbit rings and beat shockwaves. Pure decoration: none of it encodes data, and everything holds still
// when the visitor prefers reduced motion (the caller simply stops advancing uTime).
import * as THREE from 'three';

const NOISE = /* glsl */`
vec3 permute(vec3 x) { return mod(((x * 34.0) + 1.0) * x, 289.0); }
float snoise(vec2 v) {
  const vec4 C = vec4(0.211324865405187, 0.366025403784439, -0.577350269189626, 0.024390243902439);
  vec2 i = floor(v + dot(v, C.yy));
  vec2 x0 = v - i + dot(i, C.xx);
  vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod(i, 289.0);
  vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
  vec3 m = max(0.5 - vec3(dot(x0, x0), dot(x12.xy, x12.xy), dot(x12.zw, x12.zw)), 0.0);
  m = m * m; m = m * m;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 ox = floor(x + 0.5);
  vec3 a0 = x - ox;
  m *= 1.79284291400159 - 0.85373472095314 * (a0 * a0 + h * h);
  vec3 g;
  g.x = a0.x * x0.x + h.x * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}`;

/** Full-screen colour field drawn behind everything (ignores the camera). */
export function createBackdrop() {
  const uniforms = {
    uTime: { value: 0 }, uAspect: { value: 1 }, uScroll: { value: 0 }, uBeat: { value: 0 },
    uPointer: { value: new THREE.Vector2() }, uHeart: { value: new THREE.Vector2(0.3, 0) },
  };
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    uniforms, depthTest: false, depthWrite: false, toneMapped: false,
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: /* glsl */`
      precision highp float;
      uniform float uTime, uAspect, uScroll, uBeat;
      uniform vec2 uPointer, uHeart;
      varying vec2 vUv;
      ${NOISE}
      float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
      void main() {
        vec2 p = (vUv - 0.5) * vec2(uAspect, 1.0);
        float t = uTime * 0.045;
        vec2 q = p * 1.25 + vec2(0.0, uScroll * 0.35);
        float n1 = snoise(q + vec2(t, -t * 0.7));
        float n2 = snoise(q * 1.9 + n1 * 0.55 + vec2(-t * 1.3, t));
        float f = 0.5 + 0.5 * (n1 * 0.6 + n2 * 0.4);
        vec3 col = vec3(0.016, 0.018, 0.034);
        col += vec3(0.50, 0.04, 0.13) * smoothstep(0.50, 1.0, f) * 0.55;          // crimson currents
        col += vec3(0.13, 0.09, 0.40) * smoothstep(0.50, 0.0, f) * 0.42;          // indigo depths
        col += vec3(0.03, 0.20, 0.26) * smoothstep(0.86, 1.0, 0.5 + 0.5 * n2) * 0.35;   // rare teal glints
        vec2 hp = p - uHeart * vec2(uAspect, 1.0) * 0.5;
        col += vec3(0.85, 0.10, 0.16) * exp(-dot(hp, hp) * 3.2) * (0.20 + 0.16 * uBeat);   // warmth behind the heart
        vec2 pp = p - uPointer * vec2(uAspect, -1.0) * 0.5;
        col += vec3(0.95, 0.30, 0.38) * exp(-dot(pp, pp) * 9.0) * 0.07;           // light that follows the pointer
        col *= 1.0 - 0.8 * smoothstep(0.30, 1.15, length(p));
        col += (hash(gl_FragCoord.xy + fract(uTime)) - 0.5) / 96.0;               // dither: no banding in the dark
        gl_FragColor = vec4(max(col, 0.0), 1.0);
      }`,
  }));
  mesh.frustumCulled = false;
  mesh.renderOrder = -10;
  return { mesh, uniforms };
}

/** Soft drifting discs filling a box of `size` (x, y, z) centred on the origin. */
export function createParticles({ count = 1400, size = [20, 12, 12], color = '#ff5d6c', color2 = '#ffb37a', scale = 1, opacity = 1 } = {}) {
  const pos = new Float32Array(count * 3), seed = new Float32Array(count * 4);
  for (let i = 0; i < count; i++) {
    pos[i * 3] = (Math.random() - 0.5) * size[0];
    pos[i * 3 + 1] = (Math.random() - 0.5) * size[1];
    pos[i * 3 + 2] = (Math.random() - 0.5) * size[2];
    seed[i * 4] = Math.random(); seed[i * 4 + 1] = Math.random(); seed[i * 4 + 2] = Math.random(); seed[i * 4 + 3] = Math.random();
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('aSeed', new THREE.BufferAttribute(seed, 4));
  const uniforms = {
    uTime: { value: 0 }, uScroll: { value: 0 }, uKick: { value: 0 }, uPx: { value: 1 }, uScale: { value: scale }, uOpacity: { value: opacity },
    uBox: { value: new THREE.Vector3(...size) }, uHeart: { value: new THREE.Vector3() },
    uColor: { value: new THREE.Color(color) }, uColor2: { value: new THREE.Color(color2) },
  };
  const points = new THREE.Points(geo, new THREE.ShaderMaterial({
    uniforms, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false,
    vertexShader: /* glsl */`
      attribute vec4 aSeed;
      uniform float uTime, uScroll, uKick, uPx, uScale;
      uniform vec3 uBox, uHeart;
      varying float vAlpha; varying float vMix; varying float vSpin;
      void main() {
        vec3 p = position;
        float sp = 0.10 + aSeed.x * 0.28;
        p.y = mod(p.y + uTime * sp + uScroll * (0.6 + aSeed.y * 1.6) + uBox.y * 0.5, uBox.y) - uBox.y * 0.5;
        p.x += sin(uTime * (0.2 + aSeed.z * 0.4) + aSeed.w * 6.283) * 0.35;
        p.z += cos(uTime * (0.15 + aSeed.x * 0.3) + aSeed.y * 6.283) * 0.35;
        vec3 away = p - uHeart;
        float d = length(away);
        p += normalize(away + 0.0001) * uKick * 1.1 * exp(-d * 0.45);   // each beat pushes the nearby ones outwards
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        float s = 0.6 + aSeed.w * aSeed.w * 2.6;
        gl_PointSize = s * uScale * uPx * 34.0 / max(0.5, -mv.z);
        vAlpha = (0.25 + 0.75 * aSeed.z) * smoothstep(0.6, 2.2, -mv.z) * smoothstep(uBox.y * 0.5, uBox.y * 0.36, abs(p.y));
        vMix = aSeed.y; vSpin = aSeed.x * 6.283 + uTime * (aSeed.w - 0.5);
      }`,
    fragmentShader: /* glsl */`
      precision highp float;
      uniform vec3 uColor, uColor2; uniform float uOpacity;
      varying float vAlpha; varying float vMix; varying float vSpin;
      void main() {
        vec2 c = gl_PointCoord - 0.5;
        float cs = cos(vSpin), sn = sin(vSpin);
        c = vec2(c.x * cs - c.y * sn, (c.x * sn + c.y * cs) * (1.0 + vMix * 0.9));   // tilted discs, like cells seen at an angle
        float r = length(c) * 2.0;
        float disc = smoothstep(1.0, 0.55, r);
        float dimple = 1.0 - 0.55 * smoothstep(0.55, 0.0, r);                       // biconcave: darker centre
        gl_FragColor = vec4(mix(uColor, uColor2, vMix * vMix), disc * dimple * vAlpha * uOpacity * 0.55);
      }`,
  }));
  points.frustumCulled = false;
  return { points, uniforms };
}

/** Thin instrument rings around the heart: tick marks, a travelling arc and a dotted orbit. */
export function createRings(radius = 2) {
  const group = new THREE.Group();
  const uniforms = { uTime: { value: 0 }, uOpacity: { value: 1 } };
  const ring = (r, tube, mode, color, tilt) => {
    const m = new THREE.Mesh(new THREE.TorusGeometry(r, tube, 6, 220), new THREE.ShaderMaterial({
      uniforms: { ...uniforms, uMode: { value: mode }, uColor: { value: new THREE.Color(color) } },
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false,
      vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: /* glsl */`
        precision highp float;
        uniform float uTime, uMode, uOpacity; uniform vec3 uColor; varying vec2 vUv;
        void main() {
          float a;
          if (uMode < 0.5) { a = step(0.72, fract(vUv.x * 120.0)) * (0.35 + 0.65 * step(0.9, fract(vUv.x * 12.0 + 0.05))); }   // ticks
          else if (uMode < 1.5) { float h = fract(vUv.x - uTime * 0.07); a = 0.025 + pow(h, 9.0) * 1.3; }                          // comet arc
          else { a = smoothstep(0.35, 0.5, abs(fract(vUv.x * 64.0 + uTime * 0.05) - 0.5)) * 0.55; }                               // dots
          gl_FragColor = vec4(uColor, a * uOpacity);
        }`,
    }));
    m.rotation.set(...tilt);
    group.add(m);
    return m;
  };
  const meshes = [
    ring(radius, 0.006, 0, '#8fa3c9', [Math.PI / 2 - 0.25, 0.15, 0]),
    ring(radius * 1.13, 0.006, 1, '#ff5d6c', [Math.PI / 2 + 0.45, -0.4, 0]),
    ring(radius * 1.3, 0.005, 2, '#6fe3ff', [Math.PI / 2 - 0.05, 0.6, 0.2]),
  ];
  return {
    group, uniforms,
    update(t) {
      uniforms.uTime.value = t;
      meshes[0].rotation.z = t * 0.05;
      meshes[1].rotation.z = -t * 0.08;
      meshes[2].rotation.z = t * 0.03;
    },
  };
}

/** Camera-facing glow with up to four expanding rings (one per beat or click). */
export function createShockwaves(size = 7) {
  const waves = [new THREE.Vector2(-1, 0), new THREE.Vector2(-1, 0), new THREE.Vector2(-1, 0), new THREE.Vector2(-1, 0)];   // (progress, strength)
  const uniforms = { uWaves: { value: waves }, uGlow: { value: 0.3 }, uColor: { value: new THREE.Color('#ff4d5e') } };
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(size, size), new THREE.ShaderMaterial({
    uniforms, transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending, toneMapped: false,
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: /* glsl */`
      precision highp float;
      uniform vec2 uWaves[4]; uniform float uGlow; uniform vec3 uColor; varying vec2 vUv;
      void main() {
        float r = length(vUv - 0.5) * 2.0;
        float a = exp(-r * r * 7.0) * uGlow;
        for (int i = 0; i < 4; i++) {
          float p = uWaves[i].x;
          if (p >= 0.0) {
            float rr = 0.22 + p * 0.74;
            float w = 0.012 + p * 0.03;
            a += smoothstep(w, 0.0, abs(r - rr)) * (1.0 - p) * (1.0 - p) * uWaves[i].y;
          }
        }
        gl_FragColor = vec4(uColor, a * smoothstep(1.0, 0.85, r));
      }`,
  }));
  mesh.renderOrder = -5;
  let next = 0;
  return {
    mesh, uniforms,
    emit(strength = 1) { waves[next].set(0, strength); next = (next + 1) % waves.length; },
    update(dt) { for (const w of waves) if (w.x >= 0) { w.x += dt * 0.85; if (w.x >= 1) w.x = -1; } },
  };
}
