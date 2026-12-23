// Landing page: scroll story around the 3D heart. All numbers come from the API (example development patient,
// one-time holdout metrics), so the page never shows invented values.
import { isLite } from './ui/lite.js';   // first: decides whether the effects run at all
import { api } from './api.js';
import { SYSTEMS, SYSTEM_ORDER } from './config/anatomy.js';
import { LABELS, formatValue } from './config/features.js';
import { heatColor, pct } from './ui/colors.js';
import { h, clear } from './ui/dom.js';
import { HeartbeatSound, soundButton } from './ui/heartbeat.js';

const $ = sel => document.querySelector(sel);
const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const narrow = () => window.matchMedia('(max-width: 980px)').matches;
const TAU = Math.PI * 2;
// Rotation (about the vertical axis) that turns each artery towards the viewer; matches the explorer's camera presets.
const FACING = { LAD: 0, LCX: -1.33, RCA: 0.67 };
const STEP_COPY = {
  LAD: 'Left anterior descending',
  LCX: 'Left circumflex',
  RCA: 'Right coronary',
};

let gsap = null, ScrollTrigger = null, scene = null;
const state = { perf: null, example: null, pred: null, section: 'top' };

async function loadMotion() {
  if (reduced) return;
  // Content stays hidden until the intro runs, so never wait long for the library.
  const timeout = new Promise((_, reject) => setTimeout(() => reject(new Error('motion timeout')), 4000));
  try {
    const [core, st] = await Promise.race([Promise.all([import('gsap'), import('gsap/ScrollTrigger.js')]), timeout]);
    gsap = core.gsap;
    ScrollTrigger = st.ScrollTrigger;
    gsap.registerPlugin(ScrollTrigger);
  } catch {
    gsap = null;
    ScrollTrigger = null;
  }
}

function tween(target, vars) {
  if (gsap) return gsap.to(target, { duration: 1.3, ease: 'power3.inOut', overwrite: 'auto', ...vars });
  const { duration, ease, delay, stagger, onComplete, ...rest } = vars;
  Object.assign(target, rest);
  return null;
}

// ---------------------------------------------------------------- 3D stage
async function initStage() {
  try {
    const { StoryScene } = await import('./scene/story-scene.js');
    scene = new StoryScene($('#stage'));
    await scene.load();
    applySection(state.section, true);
    if (gsap) gsap.from(scene.pose, { scale: scene.pose.scale * 0.6, duration: 1.8, ease: 'expo.out' });
    if (state.pred) paintHeart();
  } catch (e) {
    console.warn('3D stage unavailable', e);
    $('#stage').remove();
  }
}

function faceSystem(sys) {
  if (!scene) return;
  scene.pose.spin = 0;
  let a = scene.spinAngle % TAU;
  if (a > Math.PI) a -= TAU;
  if (a < -Math.PI) a += TAU;
  scene.spinAngle = a;
  tween(scene, { spinAngle: 0 });
  if (!ScrollTrigger) tween(scene.pose, { rotY: FACING[sys] ?? 0 });
}

const POSES = {
  top: { stage: '', pose: { x: 0.3, y: 0.03, scale: 1.5, rotX: 0.08, rotY: 0 }, spin: 1 },   // right of the copy, behind the example card's edge
  anatomy: { stage: '', pose: { x: 0.42, y: 0, scale: 1.5, rotX: 0.05 }, spin: 0 },
  method: { stage: 'dim', pose: { x: 0.98, y: -0.1, scale: 2.0, rotX: 0.1, rotY: 0 }, spin: 0.6 },      // peeks in from the right edge
  explain: { stage: 'dim', pose: { x: -0.98, y: -0.25, scale: 2.0, rotX: 0.1 }, spin: 0.4 },            // and from the left
  evidence: { stage: 'hidden', pose: { x: 0, y: -1.0, scale: 2.5 }, spin: 0.3 },                        // rises from below as a backdrop
  closing: { stage: 'dim', pose: { x: 0, y: 0.02, scale: 1.55, rotX: 0.05, rotY: 0 }, spin: 1 },
};

// Hero: the heart is sized from the window height (its on-screen width is about 0.35 x viewport height x scale), so
// on narrower desktop windows it shrinks rather than covering the copy.
function heroPose() {
  const base = POSES.top.pose;
  const w = window.innerWidth, h = window.innerHeight;
  const scale = Math.max(0.95, Math.min(base.scale, (w * 0.36) / (0.35 * h)));
  // Clear of the headline (measured, since the copy column is centred on wide screens), but not lost behind the card.
  const copyRight = Math.max(0, ...[...document.querySelectorAll('.hero .display .line > *')].map(el => el.getBoundingClientRect().right));
  const clear = ((copyRight + 0.24 * h * scale) / w) * 2 - 1;
  return { x: Math.max(base.x, Math.min(0.37, clear)), scale };
}

function applySection(id, instant = false) {
  state.section = id;
  document.querySelectorAll('.nav nav a').forEach(a => a.classList.toggle('active', a.getAttribute('href') === `#${id}`));
  const cfg = POSES[id] || POSES.top;
  document.body.dataset.stage = narrow() && !cfg.stage ? 'soft' : cfg.stage;   // phones: text sits over the heart
  if (!scene) return;
  const pose = { ...cfg.pose };
  if (id === 'top' && !narrow()) Object.assign(pose, heroPose());
  if (narrow()) { pose.x = 0; pose.y = id === 'top' ? 0.12 : 0; pose.scale = Math.min(1.05, (pose.scale || 1) * 0.7); }
  if (id !== 'anatomy') scene.setFocus(null);
  scene.pose.spin = reduced ? 0 : cfg.spin;
  if (instant) Object.assign(scene.pose, pose); else tween(scene.pose, pose);
}

function paintHeart() {
  if (!scene || !state.pred) return;
  const v = state.pred.vessels;
  scene.setProbabilities({ LAD: v.LAD.probability, LCX: v.LCX.probability, RCA: v.RCA.probability });
  const bpm = Number(state.example?.features?.PR);
  if (bpm >= 40 && bpm <= 150) scene.bpm = bpm;
}

// ---------------------------------------------------------------- ECG trace (period follows the example's pulse rate)
function drawEcg(bpm = 72) {
  const svg = $('#ecg-svg'), path = $('#ecg-path');
  const beatW = 190, H = 64, base = 42;
  const n = Math.ceil(window.innerWidth / beatW) + 1;
  const pts = [];
  for (let b = 0; b < 2 * n; b++) {
    const o = b * beatW, x = f => (o + f * beatW).toFixed(1);
    pts.push(`${b ? 'L' : 'M'}${x(0)},${base}`, `L${x(0.16)},${base}`,
      `C${x(0.19)},${base - 7} ${x(0.25)},${base - 7} ${x(0.28)},${base}`, `L${x(0.36)},${base}`, `L${x(0.385)},${base + 5}`,
      `L${x(0.415)},${base - 34}`, `L${x(0.445)},${base + 12}`, `L${x(0.47)},${base}`, `L${x(0.58)},${base}`,
      `C${x(0.63)},${base - 12} ${x(0.71)},${base - 12} ${x(0.76)},${base}`, `L${x(1)},${base}`);
  }
  path.setAttribute('d', pts.join(' '));
  svg.setAttribute('viewBox', `0 0 ${2 * n * beatW} ${H}`);
  svg.style.width = `${2 * n * beatW}px`;
  svg.parentElement.style.setProperty('--ecg-period', `${(n * 60) / bpm}s`);
  svg.parentElement.style.setProperty('--beat', `${60 / bpm}s`);
  $('#bpm').textContent = Math.round(bpm);
}

// ---------------------------------------------------------------- content from the API
function renderReadout() {
  const p = state.pred;
  $('#readout-cad').textContent = pct(p.overall_cad.probability);
  const rows = clear($('#readout-rows'));
  for (const sys of SYSTEM_ORDER) {
    const v = p.vessels[sys].probability;
    rows.append(h('li', {},
      h('span', { class: 'nm' }, sys),
      h('span', { class: 'bar' }, h('i', { style: { width: pct(v, 1), background: heatColor(v) } })),
      h('span', { class: 'v' }, pct(v))));
  }
  // The same cautions the explorer shows. Group-level ones are spelled out; those about single inputs can be opened.
  const box = clear($('#readout-warnings'));
  box.hidden = !p.reliability_warnings.length && !p.input_warnings.length;
  for (const w of p.reliability_warnings) box.append(h('p', {}, w));
  if (p.input_warnings.length) {
    box.append(h('details', {}, h('summary', {}, `${p.input_warnings.length} caution${p.input_warnings.length > 1 ? 's' : ''} about the inputs`),
      p.input_warnings.map(w => h('p', {}, w))));
  }
  if (gsap) gsap.from('#readout-rows .bar i', { scaleX: 0, duration: 1.2, stagger: 0.12, ease: 'power3.out', delay: 0.4 });
}

const CHEST = [
  ['none', 'None', { 'Typical Chest Pain': 0, Atypical: 'N', Nonanginal: 'N' }],
  ['typical', 'Typical', { 'Typical Chest Pain': 1, Atypical: 'N', Nonanginal: 'N' }],
  ['atypical', 'Atypical', { 'Typical Chest Pain': 0, Atypical: 'Y', Nonanginal: 'N' }],
  ['nonanginal', 'Non-anginal', { 'Typical Chest Pain': 0, Atypical: 'N', Nonanginal: 'Y' }],
];
let whatIf = null, whatIfTimer = null, whatIfCtl = null, whatIfDirty = false, whatIfStaleTimer = null;

function renderTryIt() {
  const base = state.example.features;
  const cur = CHEST.find(([, , f]) => Object.entries(f).every(([k, v]) => base[k] === v)) || CHEST[0];
  whatIf = { chest: cur[0], ef: Number(base['EF-TTE']) || 50 };
  const box = clear($('#tryit'));
  const chips = CHEST.map(([id, label]) => h('button', {
    type: 'button', class: 'try-chip', 'aria-pressed': String(id === whatIf.chest),
    onclick: () => { whatIf.chest = id; chips.forEach(c => c.setAttribute('aria-pressed', String(c.dataset.id === id))); runWhatIf(); },
    dataset: { id },
  }, label));
  const out = h('output', { class: 'try-val' }, `${whatIf.ef}%`);
  const range = h('input', { type: 'range', min: 15, max: 70, step: 1, value: whatIf.ef, class: 'try-range', 'aria-label': 'Ejection fraction' });
  range.addEventListener('input', () => { whatIf.ef = Number(range.value); out.textContent = `${whatIf.ef}%`; runWhatIf(); });
  const body = h('div', { class: 'try-body', id: 'try-body', hidden: true },
    h('div', { class: 'try-label' }, 'Chest pain'), h('div', { class: 'try-chips', role: 'group', 'aria-label': 'Chest pain' }, chips),
    h('div', { class: 'try-label' }, 'Ejection fraction', out), range);
  const toggle = h('button', {
    type: 'button', class: 'try-toggle', 'aria-expanded': 'false', 'aria-controls': 'try-body',
    onclick: () => { const open = body.hidden; body.hidden = !open; toggle.setAttribute('aria-expanded', String(open)); },
  }, h('span', {}, 'Try it'), h('span', { class: 'muted' }, 'change a measurement'), h('span', { class: 'chev', 'aria-hidden': 'true' }, '›'));
  box.append(toggle, body);
  box.removeAttribute('aria-busy');
}

/** Mark the example card as not matching the controls (`note` = why), or as current again (null). */
function setReadoutStale(note) {
  clearTimeout(whatIfStaleTimer);
  whatIfStaleTimer = null;
  document.body.classList.toggle('estimates-stale', !!note);
  if (note) $('#readout-note').textContent = note;
}

function runWhatIf() {
  clearTimeout(whatIfTimer);
  whatIfCtl?.abort();   // at once: its answer would be for the previous setting of the controls
  whatIfStaleTimer ??= setTimeout(() => setReadoutStale('Updating: these estimates are for the previous values'), 700);
  whatIfTimer = setTimeout(async () => {
    const chest = CHEST.find(([id]) => id === whatIf.chest)[2];
    const payload = { ...state.example.features, ...chest, 'EF-TTE': whatIf.ef };
    delete payload.BMI; delete payload.Obesity;
    const ctl = whatIfCtl = new AbortController();
    try {
      const pred = await api.predict(payload, ctl.signal);
      if (ctl.signal.aborted) return;
      state.pred = pred;
      whatIfDirty = true;
      setReadoutStale(null);
      $('#readout-note').textContent = 'Adjusted example · training patient';
      renderReadout();
      paintHeart();
      renderShap();
      renderSteps();
    } catch (err) {
      if (ctl.signal.aborted) return;   // replaced by a newer change
      // The controls no longer match the numbers: say so instead of leaving them looking current.
      setReadoutStale('Could not update: these estimates are for the previous values');
    }
  }, 180);
}

function renderSteps() {
  const active = $('.step.active')?.dataset.sys;
  const ol = clear($('#steps'));
  for (const sys of SYSTEM_ORDER) {
    const s = SYSTEMS[sys];
    const prob = state.pred?.vessels?.[sys]?.probability;
    const auc = state.perf?.targets?.[sys]?.['holdout_v1_at_0.50']?.['ROC-AUC'];
    ol.append(h('li', { class: `step${sys === active ? ' active' : ''}`, dataset: { sys } },
      h('div', { class: 'step-card glass', dataset: { sys, tilt: '' } },
        h('div', { class: 'step-top' },
          h('span', { class: 'step-dot', style: { background: prob == null ? 'var(--ink-3)' : heatColor(prob), color: prob == null ? 'transparent' : heatColor(prob) } }),
          h('span', { class: 'step-abbr' }, sys)),
        h('h3', {}, `${STEP_COPY[sys]} artery`),
        h('p', {}, s.course),
        h('p', {}, h('strong', {}, 'Supplies: '), s.territory),
        h('div', { class: 'meta' },
          prob == null ? null : h('span', {}, 'Example estimate ', h('strong', {}, pct(prob))),
          auc ? h('span', {}, 'Holdout ROC-AUC ', h('strong', {}, auc.estimate.toFixed(2))) : null))));
  }
  observeSteps();
}

function renderShap() {
  const p = state.pred;
  const sys = SYSTEM_ORDER.reduce((a, b) => (p.vessels[b].probability > p.vessels[a].probability ? b : a));
  const contribs = [...p.explanations[sys].all_contributions].sort((a, b) => b.relative_contribution_pct - a.relative_contribution_pct).slice(0, 7);
  // Zero sits where the data needs it: one shared scale, room for the % label on each side that has bars
  // (all-raising patients get a plain left-anchored chart instead of an empty left half).
  const peak = sign => Math.max(0, ...contribs.filter(c => (c.attribution > 0) === sign).map(c => c.relative_contribution_pct));
  const up = peak(true), down = peak(false);
  const padL = down ? 10 : 0, padR = up ? 10 : 0;
  const scale = (100 - padL - padR) / (up + down);
  const zero = padL + down * scale;
  $('#explain-caption').textContent =
    `The ${whatIfDirty ? 'adjusted example' : "example patient's"} ${sys} estimate is ${pct(p.vessels[sys].probability)}. These seven measurements carry the largest share of its exact SHAP attribution.`;
  const box = clear($('#shap'));
  for (const c of contribs) {
    const raises = c.attribution > 0;
    const w = c.relative_contribution_pct * scale;
    const at = raises ? { left: `${zero}%` } : { right: `${100 - zero}%` };
    box.append(h('div', { class: 'shap-row', role: 'listitem', 'aria-label': `${LABELS[c.feature] || c.feature}: ${raises ? 'raises' : 'lowers'} the estimate, ${c.relative_contribution_pct.toFixed(0)}% of attribution` },
      h('div', { class: 'name' }, LABELS[c.feature] || c.feature, h('span', { class: 'val' }, formatValue(c.feature, c.value))),
      h('div', { class: 'shap-track', style: { '--zero': `${zero}%` } },
        h('div', { class: `shap-bar ${raises ? 'raise' : 'lower'}`, style: { ...at, width: `${w}%` } }),
        h('div', { class: 'shap-pct', style: raises ? { left: `calc(${zero + w}% + 6px)` } : { right: `calc(${100 - zero + w}% + 6px)` } },
          `${c.relative_contribution_pct.toFixed(0)}%`))));
  }
  box.append(h('p', { class: 'shap-foot' }, 'Share of total attribution for this patient. Explanations describe the model, not biological causes.'));
  if (gsap) {
    gsap.from('#shap .shap-bar', { scaleX: 0, duration: 1, stagger: 0.07, ease: 'power3.out', scrollTrigger: { trigger: '#shap', start: 'top 75%' } });
  }
}

function parseCi(ci) {
  const [lo, hi] = String(ci).replace(/[[\]()]/g, '').split(/[–,-]\s*/).map(Number);
  return [lo, hi];
}

function renderEvidence() {
  const grid = clear($('#evidence-grid'));
  const t = state.perf.targets;
  const x = v => `${((v - 0.5) / 0.5) * 100}%`;
  const cad = t.Cath['holdout_v1_at_0.50']['ROC-AUC'];
  const [clo, chi] = parseCi(cad.ci95);
  const rows = [['Cath', 'Overall CAD'], ['LAD', 'LAD'], ['LCX', 'LCX'], ['RCA', 'RCA']].map(([k, name]) => {
    const auc = t[k]['holdout_v1_at_0.50']['ROC-AUC'];
    const [lo, hi] = parseCi(auc.ci95);
    return h('div', { class: 'fp-row', role: 'listitem', 'aria-label': `${name}: ROC-AUC ${auc.estimate.toFixed(2)}, 95% CI ${lo.toFixed(2)} to ${hi.toFixed(2)}` },
      h('span', { class: 'fp-name' }, name),
      h('div', { class: 'fp-track' },
        h('div', { class: 'fp-ci', style: { left: x(lo), width: `calc(${x(hi)} - ${x(lo)})`, transformOrigin: `${((auc.estimate - lo) / (hi - lo)) * 100}% 50%` } }),
        h('div', { class: 'fp-pt', style: { left: x(auc.estimate) } })),
      h('span', { class: 'fp-val' }, auc.estimate.toFixed(2), h('small', {}, `${lo.toFixed(2)}–${hi.toFixed(2)}`)));
  });
  const ticks = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0];
  grid.append(
    h('article', { class: 'ev glass hero-ev', dataset: { tilt: '' } },
      h('div', { class: 'lbl' }, 'Overall coronary artery disease · holdout ROC-AUC'),
      h('div', { class: 'num' }, cad.estimate.toFixed(2)),
      h('div', { class: 'ci' }, `95% CI ${clo.toFixed(2)}–${chi.toFixed(2)} · 61 patients, scored once`)),
    h('article', { class: 'ev glass forest', dataset: { tilt: '' } },
      h('div', { class: 'lbl' }, 'All four models on one scale'),
      h('div', { class: 'fp', role: 'list' },
        h('div', { class: 'fp-grid', 'aria-hidden': 'true' }, ticks.map(v => h('i', { style: { left: x(v) } }))),
        rows,
        h('div', { class: 'fp-axis', 'aria-hidden': 'true' }, h('span', {}), h('div', { class: 'fp-ticks' },
          ticks.map(v => h('span', { style: { left: x(v) } }, v === 0.5 ? '0.5 chance' : v.toFixed(1)))), h('span', {})))),
    h('article', { class: 'ev glass note' },
      h('p', {}, h('strong', {}, 'Calibrated. '), 'Probabilities were recalibrated on development data, which does not change the ranking above; across the colour bands the observed stenosis rate broadly tracks the estimate, except where a band holds only a few patients (RCA above 80%).'),
      h('p', {}, h('strong', {}, 'Honest limits. '), 'Artery-level prediction is harder than overall CAD, and 61 patients give wide intervals. The explorer shows these uncertainties next to every result.')));
  if (gsap) {
    gsap.from('#evidence-grid .fp-ci', { scaleX: 0, duration: 1.1, stagger: 0.12, ease: 'power3.out', scrollTrigger: { trigger: '.forest', start: 'top 75%' } });
    gsap.from('#evidence-grid .fp-pt', { scale: 0, duration: 0.6, stagger: 0.12, delay: 0.25, ease: 'back.out(2)', scrollTrigger: { trigger: '.forest', start: 'top 75%' } });
    gsap.from('#evidence-grid .ev', { y: 60, opacity: 0, scale: 0.94, duration: 1.1, stagger: 0.1, ease: 'expo.out', clearProps: 'transform,opacity', scrollTrigger: { trigger: '#evidence-grid', start: 'top 80%' } });
  }
}

// ---------------------------------------------------------------- playful layer (decoration only, never data)
const INTERACTIVE = 'a, button, input, select, textarea, summary, label';

/** Wrap each word of a heading in a mask so it can rise into place. Text and reading order are unchanged. */
function splitWords(el) {
  const walk = node => {
    for (const n of [...node.childNodes]) {
      if (n.nodeType !== 3) { walk(n); continue; }
      const frag = document.createDocumentFragment();
      for (const part of n.textContent.split(/(\s+)/)) {
        if (!part) continue;
        frag.append(/^\s+$/.test(part) ? ' ' : h('span', { class: 'w' }, h('span', {}, part)));
      }
      n.replaceWith(frag);
    }
  };
  walk(el);
  return el.querySelectorAll('.w > span');
}

function initEffects() {
  const bar = $('#progress-bar');
  const onScroll = () => {
    const max = document.documentElement.scrollHeight - window.innerHeight;
    bar.style.setProperty('--p', max > 0 ? (window.scrollY / max).toFixed(4) : '0');
    scene?.setScroll?.(window.scrollY / window.innerHeight);
  };
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();
  if (reduced || isLite()) return;

  // Click on empty space: the heart gives an extra beat and a ring spreads from the pointer.
  document.addEventListener('pointerdown', e => {
    if (e.button !== 0 || e.target.closest?.(INTERACTIVE)) return;
    scene?.pulse?.();
    const ring = h('i', { class: 'ripple', 'aria-hidden': 'true', style: { left: `${e.clientX}px`, top: `${e.clientY}px` } });
    ring.addEventListener('animationend', () => ring.remove());
    document.body.append(ring);
  });
  if (!window.matchMedia('(hover: hover) and (pointer: fine)').matches) return;

  // A ring that trails the pointer and swells over anything clickable (the real cursor stays visible).
  const aura = h('div', { class: 'aura', 'aria-hidden': 'true' });
  document.body.append(aura);
  let ax = 0, ay = 0, tx = 0, ty = 0, raf = 0, tilted = null;
  const follow = () => {
    ax += (tx - ax) * 0.2; ay += (ty - ay) * 0.2;
    aura.style.transform = `translate(${ax.toFixed(1)}px, ${ay.toFixed(1)}px)`;
    raf = Math.abs(tx - ax) + Math.abs(ty - ay) > 0.3 ? requestAnimationFrame(follow) : 0;
  };
  const untilt = () => {
    if (!tilted) return;
    const el = tilted;
    tilted = null;
    el.classList.replace('tilting', 'untilt');
    el.style.removeProperty('--rx'); el.style.removeProperty('--ry');
    setTimeout(() => el.classList.remove('untilt'), 600);
  };
  window.addEventListener('pointermove', e => {
    tx = e.clientX; ty = e.clientY;
    if (!aura.classList.contains('on')) { ax = tx; ay = ty; aura.classList.add('on'); }
    aura.classList.toggle('hot', !!e.target.closest?.(INTERACTIVE));
    if (!raf) raf = requestAnimationFrame(follow);
    // Cards: a light follows the pointer along the edge, and some lean towards it.
    const card = e.target.closest?.('.glass');
    if (card) {
      const r = card.getBoundingClientRect();
      card.style.setProperty('--mx', `${e.clientX - r.left}px`);
      card.style.setProperty('--my', `${e.clientY - r.top}px`);
    }
    const t = e.target.closest?.('[data-tilt]') || null;
    if (t !== tilted) untilt();
    if (t) {
      const r = t.getBoundingClientRect();
      tilted = t;
      t.classList.remove('untilt'); t.classList.add('tilting');
      t.style.setProperty('--rx', `${(-((e.clientY - r.top) / r.height - 0.5) * 7).toFixed(2)}deg`);
      t.style.setProperty('--ry', `${(((e.clientX - r.left) / r.width - 0.5) * 9).toFixed(2)}deg`);
    }
  }, { passive: true });
  document.documentElement.addEventListener('pointerleave', () => { aura.classList.remove('on'); untilt(); });

  // Main buttons lean towards the pointer.
  for (const btn of document.querySelectorAll('[data-magnetic]')) {
    btn.addEventListener('pointermove', e => {
      const r = btn.getBoundingClientRect();
      btn.style.transform = `translate(${((e.clientX - r.left - r.width / 2) * 0.22).toFixed(1)}px, ${((e.clientY - r.top - r.height / 2) * 0.32).toFixed(1)}px)`;
    });
    btn.addEventListener('pointerleave', () => { btn.style.transform = ''; });
  }
}

// ---------------------------------------------------------------- scroll structure
function observeSections() {
  const io = new IntersectionObserver(entries => {
    for (const e of entries) if (e.isIntersecting) applySection(e.target.id || 'closing');
  }, { rootMargin: '-48% 0px -48% 0px' });
  document.querySelectorAll('main > section').forEach(s => io.observe(s));
}

let stepObserver = null;
function observeSteps() {
  stepObserver?.disconnect();
  stepObserver = new IntersectionObserver(entries => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      const sys = e.target.dataset.sys;
      if (!ScrollTrigger) document.querySelectorAll('.step').forEach(s => s.classList.toggle('active', s === e.target));
      if (!ScrollTrigger && state.section === 'anatomy' && scene) { scene.setFocus(sys); faceSystem(sys); }
    }
  }, { rootMargin: '-45% 0px -45% 0px' });
  document.querySelectorAll('.step').forEach(s => stepObserver.observe(s));
}

// Scroll position drives the anatomy story: each third of the section traces one artery from its ostium,
// the heart turns towards it and the others dim. Scrolling back reverses everything.
let storyIndex = -1;
function storyProgress(p) {
  if (!scene) return;
  const i = Math.min(2, Math.floor(p * 3));
  const local = Math.min(1, Math.max(0, p * 3 - i));
  SYSTEM_ORDER.forEach((sys, j) => scene.setReveal(sys, j < i ? 1 : j === i ? Math.min(1, local * 1.7) : 0));
  const sys = SYSTEM_ORDER[i];
  if (i !== storyIndex) {
    storyIndex = i;
    scene.setFocus(sys);
    faceSystem(sys);
    document.querySelectorAll('.step').forEach(s => s.classList.toggle('active', s.dataset.sys === sys));
  }
  gsap.to(scene.pose, { rotY: (FACING[sys] ?? 0) + (local - 0.5) * 0.45, duration: 0.6, ease: 'power2.out', overwrite: 'auto' });
}
function revealAll() {
  storyIndex = -1;
  if (!scene) return;
  SYSTEM_ORDER.forEach(sys => scene.setReveal(sys, 1));
}

function introMotion() {
  if (!gsap) { document.documentElement.classList.add('reduced'); return; }
  ScrollTrigger.create({
    trigger: '#steps', start: 'top 55%', end: 'bottom 45%', scrub: true,
    onUpdate: self => storyProgress(self.progress),
    onLeave: revealAll, onLeaveBack: revealAll,
  });
  for (const el of document.querySelectorAll('.section-head h2, .closing h2')) {
    gsap.from(splitWords(el), { yPercent: 118, rotate: 6, duration: 1.2, stagger: 0.055, ease: 'expo.out', scrollTrigger: { trigger: el, start: 'top 88%' } });
  }
  for (const el of document.querySelectorAll('.section-head > :not(h2), .closing > :not(h2):not(.closing-rings)')) {
    gsap.from(el, { opacity: 0, y: 28, duration: 1, ease: 'power3.out', scrollTrigger: { trigger: el, start: 'top 88%' } });
  }
  gsap.utils.toArray('.timeline li').forEach((el, i) => {
    gsap.from(el, { opacity: 0, x: 70, duration: 1.1, ease: 'expo.out', clearProps: 'transform,opacity', scrollTrigger: { trigger: el, start: 'top 88%' } });
  });
  gsap.from('.marquee', { opacity: 0, duration: 1.2, scrollTrigger: { trigger: '.marquee', start: 'top 95%' } });
  gsap.fromTo('.timeline-line path', { scaleY: 0 }, { scaleY: 1, ease: 'none', scrollTrigger: { trigger: '.timeline', start: 'top 70%', end: 'bottom 60%', scrub: 0.6 } });
}

function hideExample() {
  $('#readout').hidden = true;
  $('#explain-caption').textContent = 'The prediction service is not reachable, so the example explanation cannot be shown.';
}

async function loadData() {
  const [perf, ex] = await Promise.allSettled([api.performance(), api.examples()]);
  if (perf.status === 'fulfilled') { state.perf = perf.value; renderEvidence(); }
  if (ex.status === 'fulfilled') {
    const list = ex.value.patients;
    state.example = list.find(p => p.title.startsWith('RCA')) || list.find(p => /multi/i.test(p.title)) || list[0];
    try {
      state.pred = await api.predict(state.example.features);
      renderReadout();
      renderShap();
      paintHeart();
      renderTryIt();
      drawEcg(Number(state.example.features.PR) || 72);
      $('#readout-note').textContent = `${state.example.title} · training patient, outcome hidden`;
      $('#readout-note').title = ex.value.note || '';
    } catch {
      hideExample();
    }
  } else {
    hideExample();
  }
  renderSteps();
  ScrollTrigger?.refresh();
}

// Placeholder rows keep the example card at its final size until the estimates arrive (no layout shift).
function renderReadoutPlaceholder() {
  const rows = clear($('#readout-rows'));
  for (const sys of SYSTEM_ORDER) rows.append(h('li', {}, h('span', { class: 'nm' }, sys), h('span', { class: 'bar' }), h('span', { class: 'v' }, '—')));
}

async function boot() {
  if (reduced) document.documentElement.classList.add('reduced');
  renderReadoutPlaceholder();
  drawEcg(72);
  window.addEventListener('resize', () => {
    drawEcg(Number(state.example?.features?.PR) || 72);
    if (state.section === 'top') applySection('top', true);
  });
  renderSteps();
  observeSections();
  // Heartbeat sound, in time with the 3D heart (rate = the example patient's pulse).
  const soundCtl = soundButton($('#sound-btn'), new HeartbeatSound(() => scene?.beatClock() ?? null, { volume: 0.5 }));
  document.addEventListener('keydown', e => {
    const t = e.target;
    if (e.ctrlKey || e.metaKey || e.altKey || t.isContentEditable || ['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON'].includes(t.tagName)) return;
    if (e.key === 's' || e.key === 'S') soundCtl.toggle();
  });
  initEffects();
  const nav = $('.nav');
  const onScroll = () => nav.classList.toggle('scrolled', window.scrollY > 24);
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();
  await loadMotion();
  introMotion();
  loadData();
  // The 3D stage starts once the page is readable and the browser is idle (keeps first paint fast).
  let started = false;
  const start = () => !started && (started = true) && (window.requestIdleCallback ? requestIdleCallback(() => initStage(), { timeout: 1500 }) : setTimeout(initStage, 200));
  if (document.readyState === 'complete') start();
  else { window.addEventListener('load', start, { once: true }); setTimeout(start, 2500); }   // never wait on a slow third party
}

boot();
