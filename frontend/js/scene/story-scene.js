// Cinematic, non-interactive heart for the landing page. Scroll code drives `pose` (position/scale/rotation)
// and `focus` (which artery is emphasised); the scene eases towards them every frame.
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { SYSTEM_ORDER } from '../config/anatomy.js';
import { heatColor } from '../ui/colors.js';
import { isLite } from '../ui/lite.js';
import { loadAnatomy } from './anatomy-loader.js';
import { installVesselFx } from './vessel-fx.js';
import { createBackdrop, createParticles, createRings, createShockwaves } from './ambient.js';

const DIM = new THREE.Color('#5e5052');
const yieldToMain = () => new Promise(r => setTimeout(r, 0));
const TARGET_RADIUS = 1.55;

export class StoryScene {
  constructor(canvas) {
    this.canvas = canvas;
    this.pose = { x: 0.42, y: 0, scale: 1, rotY: 0, rotX: 0.08, spin: 1 };
    this.focus = null;
    this.probs = {};
    this.bpm = 72;
    this.reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.pointer = new THREE.Vector2();
    this.tilt = new THREE.Vector2();
    this.spinAngle = 0;
    this.scroll = 0;        // page scroll in viewport heights (parallax)
    this.kick = 0;          // decaying impulse from a click
    this.lastPhase = 0;

    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;

    this.scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environmentIntensity = 0.32;
    const key = new THREE.DirectionalLight('#ffe6d6', 2.1);
    key.position.set(4, 5, 6);
    const rim = new THREE.DirectionalLight('#ff5a36', 3.2);
    rim.position.set(-5, 1.5, -4);
    const back = new THREE.DirectionalLight('#ff8a5c', 1.2);
    back.position.set(3, -2, -6);
    const fill = new THREE.DirectionalLight('#9db6ff', 0.35);
    fill.position.set(-6, 1, 5);
    this.scene.add(key, rim, back, fill);

    this.camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
    this.camera.position.set(0, 0, 9.5);
    this.pivot = new THREE.Group();
    this.scene.add(this.pivot);

    // Ambient layers (decoration only): colour field, drifting cells, instrument rings, beat shockwaves.
    const small = window.innerWidth < 800;
    this.backdrop = createBackdrop();
    this.cells = createParticles({ count: small ? 500 : 1300, size: [17, 10, 12] });
    this.cells.points.position.z = -1;
    this.rings = createRings(TARGET_RADIUS * 0.98);
    this.waves = createShockwaves(TARGET_RADIUS * 5.2);
    this.halo = new THREE.Group();
    this.halo.add(this.waves.mesh, this.rings.group);
    this.scene.add(this.backdrop.mesh, this.cells.points, this.halo);

    this.materials = Object.fromEntries(SYSTEM_ORDER.map(s => [s, new THREE.MeshPhysicalMaterial({
      color: heatColor(0.5), roughness: 0.28, clearcoat: 0.6, clearcoatRoughness: 0.3, emissive: new THREE.Color(0),
    })]));
    this.targetColors = Object.fromEntries(SYSTEM_ORDER.map(s => [s, new THREE.Color(heatColor(0.5))]));
    this.emphasis = Object.fromEntries(SYSTEM_ORDER.map(s => [s, 1]));

    window.addEventListener('pointermove', e => {
      this.pointer.set((e.clientX / window.innerWidth) * 2 - 1, (e.clientY / window.innerHeight) * 2 - 1);
    }, { passive: true });
    window.addEventListener('resize', () => this._resize());
    this._resize();
    this.clock = new THREE.Clock();
    this.renderer.setAnimationLoop(() => this._tick());
  }

  async load() {
    const a = await loadAnatomy();
    await yieldToMain();
    this.anatomy = a;
    const holder = new THREE.Group();
    holder.add(a.root);
    const sphere = new THREE.Box3().setFromObject(a.root).getBoundingSphere(new THREE.Sphere());
    a.root.position.sub(sphere.center);
    holder.scale.setScalar(TARGET_RADIUS / sphere.radius);
    for (const sys of SYSTEM_ORDER) for (const m of a.vessels[sys] || []) m.material = this.materials[sys];
    await yieldToMain();
    this.fx = installVesselFx(a, this.materials, { haloWidth: sphere.radius * 0.018 });
    await yieldToMain();
    this.pivot.add(holder);
    this.paused = true;
    try {
      await Promise.race([this.renderer.compileAsync(this.scene, this.camera), new Promise(r => setTimeout(r, 3000))]);
    } catch { /* compile on first render instead */ }
    this.paused = false;
    return a;
  }

  setProbabilities(probs) {
    this.probs = { ...probs };
    for (const sys of SYSTEM_ORDER) if (probs[sys] !== undefined) this.targetColors[sys].set(heatColor(probs[sys]));
  }

  setFocus(sys) { this.focus = sys; }

  /** Page scroll in viewport heights: drives the parallax of the ambient layers. */
  setScroll(v) { this.scroll = v; }

  /** A playful extra beat: shockwave, a push through the cells and a quick squeeze of the heart. */
  pulse() {
    if (this.reduced || this.paused) return;
    this.kick = 1;
    this.waves.emit(1);
  }

  /** Draw an artery from its ostium: f = 0 (hidden) .. 1 (complete). */
  setReveal(sys, f) { this.fx?.setReveal(sys, f); }

  _resize() {
    const w = window.innerWidth, h = window.innerHeight;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.backdrop.uniforms.uAspect.value = w / h;
    this.cells.uniforms.uPx.value = this.renderer.getPixelRatio() * Math.min(1.4, h / 900);
  }

  /** Beat timing for the heartbeat sound (scene seconds and rate). */
  beatClock() { return this.paused ? null : { t: this.clock.elapsedTime, bpm: this.bpm }; }

  /** Slow machine? Step the quality down (sharpness first, then the ambient layers) instead of stuttering. */
  _adapt(raw) {
    if (isLite() || document.hidden || raw > 0.5) { this.slowFrames = 0; this.frames = 0; return; }   // a paused tab is not a slow one
    this.frames = (this.frames || 0) + 1;
    this.slowFrames = (this.slowFrames || 0) + (raw > 0.04 ? 1 : 0);
    if (this.frames < 90) return;
    const slow = this.slowFrames > 55;
    this.frames = 0; this.slowFrames = 0;
    if (!slow || (this.quality ?? 2) === 0) return;
    this.quality = (this.quality ?? 2) - 1;
    if (this.quality === 1) { this.renderer.setPixelRatio(1); this._resize(); }
    else { this.cells.points.geometry.setDrawRange(0, 350); this.rings.group.visible = false; }
  }

  _ambient(dt, t, beat) {
    const p = this.pose, time = this.reduced ? 0 : t;
    const ph = (t * this.bpm / 60) % 1;
    if (!this.reduced && this.lastPhase < 0.1 && ph >= 0.1) this.waves.emit(0.32);
    this.lastPhase = ph;
    this.halo.position.copy(this.pivot.position);
    this.halo.scale.setScalar(p.scale);
    this.halo.rotation.set(this.tilt.y * 0.1, this.tilt.x * 0.16, 0);
    this.waves.update(dt);
    this.waves.uniforms.uGlow.value = 0.22 + 0.16 * beat + 0.3 * this.kick;
    this.rings.update(time);
    const b = this.backdrop.uniforms;
    b.uTime.value = time; b.uScroll.value = this.scroll; b.uBeat.value = beat + this.kick;
    b.uPointer.value.copy(this.tilt);
    b.uHeart.value.set(p.x, p.y);
    const c = this.cells.uniforms;
    c.uTime.value = time; c.uScroll.value = this.scroll; c.uKick.value = 0.12 * beat + this.kick;
    c.uHeart.value.copy(this.pivot.position).sub(this.cells.points.position);
    this.cells.points.rotation.set(this.tilt.y * 0.03, this.tilt.x * 0.05, 0);
  }

  _tick() {
    if (this.paused) return;
    if (isLite()) {   // no graphics card: the heart only, a few frames a second
      if (this.ambientOn !== false) {
        this.ambientOn = false;
        for (const o of [this.backdrop.mesh, this.cells.points, this.halo]) o.visible = false;
        this.renderer.setPixelRatio(0.75);
        this._resize();
      }
      const now = performance.now();
      if (now - (this.lastDraw || 0) < 250) return;
      this.lastDraw = now;
    }
    const raw = this.clock.getDelta();
    this._adapt(raw);
    const dt = Math.min(0.05, raw);
    const t = this.clock.elapsedTime;
    const p = this.pose;
    // Horizontal offset is expressed as a fraction of the visible half-width at the heart's depth.
    const halfW = Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)) * this.camera.position.z * this.camera.aspect;
    this.pivot.position.set(p.x * halfW, p.y * halfW / this.camera.aspect, 0);
    if (!this.reduced) {
      this.spinAngle += dt * 0.16 * p.spin;
      this.tilt.lerp(this.pointer, 0.04);
    }
    const beat = this.reduced ? 0 : (() => {
      const ph = (t * this.bpm / 60) % 1;
      return 0.022 * Math.exp(-(((ph - 0.1) / 0.06) ** 2)) + 0.01 * Math.exp(-(((ph - 0.38) / 0.08) ** 2));
    })();
    this.kick = Math.max(0, this.kick - dt * 2.4);
    this.pivot.scale.setScalar(p.scale * (1 + beat + 0.05 * this.kick * this.kick));
    this._ambient(dt, t, beat / 0.022);
    this.pivot.rotation.set(p.rotX + this.tilt.y * 0.12, p.rotY + this.spinAngle + this.tilt.x * 0.2, 0);

    const k = 1 - Math.exp(-dt * 6);
    for (const sys of SYSTEM_ORDER) {
      const want = this.focus && this.focus !== sys ? 0 : 1;
      this.emphasis[sys] += (want - this.emphasis[sys]) * k;
      const m = this.materials[sys];
      m.color.copy(DIM).lerp(this.targetColors[sys], this.emphasis[sys]);
      const glow = this.focus === sys ? 0.3 + 0.25 * beat / 0.022 : 0.06;
      m.emissive.copy(m.color).multiplyScalar(glow * this.emphasis[sys]);
      if (this.fx?.own[sys]) {
        const risk = THREE.MathUtils.smoothstep(this.probs[sys] ?? 0, 0.35, 0.95);
        this.fx.own[sys].uPulse.value = this.reduced ? 0 : 0.5 * this.emphasis[sys];
        this.fx.own[sys].uGlow.value = 0.25 * risk * this.emphasis[sys];
        this.fx.halos[sys].uniforms.uIntensity.value = (0.35 + 0.75 * risk) * this.emphasis[sys];
      }
    }
    if (this.fx) {
      this.fx.shared.uBeat.value = this.bpm / 60;
      this.fx.update(t);
    }
    this.renderer.render(this.scene, this.camera);
  }
}
