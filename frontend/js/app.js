import './ui/lite.js';   // first: decides whether the effects run at all
import { api } from './api.js';
import { SYSTEMS, SYSTEM_ORDER, VIEWS } from './config/anatomy.js';
import { PatientForm } from './ui/form.js';
import { renderResults, renderThreshold } from './ui/results.js';
import { renderExplain } from './ui/explain.js';
import { renderEvidence } from './ui/evidence.js';
import { h, clear } from './ui/dom.js';
import { heatColor, heatGradientCss, pct } from './ui/colors.js';
import { enter, initMotion } from './ui/motion.js';
import { HeartbeatSound, soundButton } from './ui/heartbeat.js';

const $ = id => document.getElementById(id);
const state = { prediction: null, stale: null, deltas: null, performance: null, curves: null, globalImportance: null, examples: [], selected: 'Cath', tab: 'results' };
let scene = null;
let inflight = null;   // AbortController of the newest prediction request
let debounce = null;   // delays the request until typing pauses
let formTouched = false;   // the user has entered or chosen something, so start-up must not replace it
let newPatient = true;   // the next result is for another patient: no "change since your last edit" badges

// ---------------------------------------------------------------- theme
(function initTheme() {
  let saved = null;
  try { saved = localStorage.getItem('theme'); } catch { /* storage unavailable */ }
  if (saved) document.documentElement.dataset.theme = saved;
  $('theme-toggle').addEventListener('click', () => {
    const dark = document.documentElement.dataset.theme
      ? document.documentElement.dataset.theme === 'dark'
      : window.matchMedia('(prefers-color-scheme: dark)').matches;
    document.documentElement.dataset.theme = dark ? 'light' : 'dark';
    try { localStorage.setItem('theme', document.documentElement.dataset.theme); } catch { /* ignore */ }
  });
})();

// ---------------------------------------------------------------- decision thresholds (per viewer, remembered)
const thresholds = (() => {
  try {
    const saved = JSON.parse(localStorage.getItem('thresholds') || '{}');
    return Object.fromEntries(Object.entries(saved).filter(([, v]) => Number.isFinite(v) && v >= 0.01 && v <= 0.99));
  } catch { return {}; }
})();
function defaultThreshold(target) {
  const r = target === 'Cath' ? state.prediction?.overall_cad : state.prediction?.vessels?.[target];
  return r?.operating_threshold ?? state.curves?.targets?.[target]?.presets?.default?.threshold ?? 0.5;
}
function getThreshold(target) { return thresholds[target] ?? defaultThreshold(target); }
function customThresholds() { return Object.keys(thresholds).filter(t => t === 'Cath' || SYSTEMS[t]); }
function resetThresholds() {
  for (const t of Object.keys(thresholds)) delete thresholds[t];
  try { localStorage.removeItem('thresholds'); } catch { /* storage unavailable */ }
  renderAll();
}
function setThreshold(target, t) {
  if (Math.abs(t - defaultThreshold(target)) < 5e-4) delete thresholds[target]; else thresholds[target] = t;
  try { localStorage.setItem('thresholds', JSON.stringify(thresholds)); } catch { /* storage unavailable */ }
}

// ---------------------------------------------------------------- tabs
const TABS = { results: 'tab-results', threshold: 'tab-threshold', explain: 'tab-explain', evidence: 'tab-evidence' };
function setTab(tab) {
  state.tab = tab;
  for (const [k, id] of Object.entries(TABS)) {
    $(id).setAttribute('aria-selected', String(k === tab));
    $(id).tabIndex = k === tab ? 0 : -1;
    $(`pane-${k}`).hidden = k !== tab;
  }
  renderAll();
  enter([...$(`pane-${tab}`).children]);
}
Object.entries(TABS).forEach(([k, id]) => $(id).addEventListener('click', () => setTab(k)));
document.querySelector('.tabs').addEventListener('keydown', e => {
  const keys = Object.keys(TABS), i = keys.indexOf(state.tab);
  const next = { ArrowRight: (i + 1) % keys.length, ArrowLeft: (i + keys.length - 1) % keys.length, Home: 0, End: keys.length - 1 }[e.key];
  if (next === undefined) return;
  e.preventDefault();
  setTab(keys[next]);
  $(TABS[keys[next]]).focus();
});

// ---------------------------------------------------------------- selection
function select(target) {
  state.selected = target;
  if (scene) scene.select(SYSTEMS[target] ? target : null);
  if (SYSTEMS[target]) markView(SYSTEMS[target].view);   // selecting an artery turns the camera to it
  renderAll();
}

// ---------------------------------------------------------------- rendering
function renderLegend() {
  const el = clear($('legend'));
  el.append(
    h('div', { class: 'title' }, 'Probability of ≥ 50% stenosis'),
    h('div', { class: 'bar', style: { background: heatGradientCss() } }),
    h('div', { class: 'ticks' }, ['0', '20', '40', '60', '80', '100%'].map(t => h('span', {}, t))),
    h('div', { class: 'nm' }, h('i'), 'Left main & great vessels: not modelled'));
}

// Pinned summary above the tabs: every estimate at a glance, flagged ones marked, click to select.
function renderSummary() {
  const el = clear($('summary-strip'));
  const p = state.prediction;
  const fresh = state.deltaFresh;   // animate the change badges once, not on every re-render
  state.deltaFresh = false;
  for (const t of ['Cath', ...SYSTEM_ORDER]) {
    const prob = !p ? null : t === 'Cath' ? p.overall_cad.probability : p.vessels[t].probability;
    const flagged = prob != null && prob >= getThreshold(t);
    const value = h('span', { class: 'sv' }, prob == null ? '—' : pct(prob));
    const d = state.deltas?.[t];
    const pts = d == null ? 0 : Math.round(d * 100);
    el.append(h('button', {
      type: 'button', class: `sum-chip${flagged ? ' flagged' : ''}`, 'aria-pressed': String(state.selected === t),
      title: prob == null ? '' : `${t === 'Cath' ? 'Overall CAD' : SYSTEMS[t].name}: ${pct(prob)} — ${flagged ? 'at or above' : 'below'} the decision threshold (${pct(getThreshold(t))})${pts ? `; ${pts > 0 ? 'up' : 'down'} ${Math.abs(pts)} points after your last change` : ''}`,
      onclick: () => select(t),
    },
      h('span', { class: 'sd', style: prob == null ? {} : { background: heatColor(prob), color: heatColor(prob) } }),
      h('span', { class: 'sn' }, t === 'Cath' ? 'CAD' : t), value,
      pts ? h('span', { class: `delta${fresh ? ' fresh' : ''}`, 'aria-hidden': 'true' }, `${pts > 0 ? '▲' : '▼'} ${Math.abs(pts)}`) : null));
  }
}

/** Run `render`, then give the keyboard focus back to the control at the same place if rebuilding removed it. */
function keepingFocus(render) {
  const FOCUSABLE = 'button, input, select, [tabindex="0"]';
  const root = document.activeElement?.closest('.summary-strip, .pane');
  const index = root ? [...root.querySelectorAll(FOCUSABLE)].indexOf(document.activeElement) : -1;
  render();
  if (index >= 0 && !document.activeElement?.closest('.panel-results')) root.querySelectorAll(FOCUSABLE)[index]?.focus({ preventScroll: true });
}

function renderAll() { keepingFocus(renderPanels); }

function renderPanels() {
  renderSummary();
  const common = { prediction: state.prediction, performance: state.performance };
  if (state.tab === 'results') {
    renderResults($('pane-results'), { ...common, curves: state.curves, selected: state.selected, onSelect: select, getThreshold, customThresholds: customThresholds(), resetThresholds });
  }
  if (state.tab === 'threshold') {
    renderThreshold($('pane-threshold'), { ...common, curves: state.curves, selected: state.selected, onSelect: select, getThreshold, setThreshold, onChange: renderSummary });
  }
  if (state.tab === 'explain') renderExplain($('pane-explain'), { ...common, target: state.selected, onTarget: select });
  if (state.tab === 'evidence') renderEvidence($('pane-evidence'), { ...common, globalImportance: state.globalImportance, target: state.selected });
}

// ---------------------------------------------------------------- prediction
/** Mark the shown estimates as belonging to earlier inputs (`reason` = why), or as current (null). While marked, every
    number, the 3D labels and the explanation are visibly dimmed, so an old result cannot be read as this patient's. */
const SLOW_UPDATE_MS = 700;   // ordinary updates finish sooner, so typing does not make the panel flicker
let staleTimer = null;
function setStale(reason) {
  clearTimeout(staleTimer);
  staleTimer = null;
  state.stale = state.prediction ? reason : null;
  document.body.classList.toggle('results-stale', !!state.stale);
  const box = $('stale-banner');
  box.hidden = !state.stale;
  box.textContent = state.stale ? `Out of date: ${state.stale} The estimates shown are for the previous inputs.` : '';
  $('viewer-stale').hidden = !state.stale;   // same message over the heart, where the panel is hidden or far below
  $('viewer-stale').textContent = box.textContent;
}

/** An edit is on its way to a new estimate: mark the old one if that takes longer than usual. */
function expectUpdate() {
  staleTimer ??= setTimeout(() => setStale('the inputs changed; updating.'), SLOW_UPDATE_MS);
}

function setLoading(on) {
  document.querySelectorAll('.pane').forEach(p => p.classList.toggle('loading', on));
}

function showErrors(err) {
  const box = $('form-errors');
  form.clearErrors();
  if (!err) { box.hidden = true; return; }
  const general = [];
  const detail = err.body?.detail;
  if (Array.isArray(detail)) {
    for (const d of detail) {
      const key = d.loc?.[d.loc.length - 1];
      const msg = String(d.msg || '').replace(/^Value error, /, '');
      if (!(typeof key === 'string' && key !== 'body' && form.showFieldError(key, msg))) general.push(msg);
    }
  } else if (err.status === 429) {
    general.push('Too many updates in a short time. The estimate will refresh with your next change in a few seconds.');
  } else if (err.status >= 500) {
    general.push(`The prediction service hit an error${err.body?.request_id ? ` (reference ${err.body.request_id})` : ''}. Try again.`);
  } else {
    general.push(err.name === 'TimeoutError' ? 'The prediction service took too long to answer. Try again.'
      : err.status ? (typeof detail === 'string' ? detail : `The server rejected the request (${err.status}).`) : 'Cannot reach the prediction service. Is the API running?');
  }
  box.hidden = general.length === 0;
  clear(box).append(...general.map(m => h('div', {}, m)));
}

// `compare`: a manual edit, so the summary shows how far each estimate moved (not after loading an example).
async function runPrediction(compare = false) {
  clearTimeout(debounce);
  inflight?.abort();   // whatever happens next, an answer for older inputs must not land
  inflight = null;
  const missing = form.missing();
  if (missing.length) {
    setLoading(false);
    showErrors(null);
    for (const k of missing) form.showFieldError(k, 'Required');
    setStale('a required measurement is missing.');
    return;
  }
  expectUpdate();
  const ctl = inflight = new AbortController();
  setLoading(true);
  try {
    const pred = await api.predict(form.payload(), ctl.signal);
    if (ctl !== inflight) return;
    const prev = state.prediction;
    const probs = r => ({ Cath: r.overall_cad.probability, LAD: r.vessels.LAD.probability, LCX: r.vessels.LCX.probability, RCA: r.vessels.RCA.probability });
    if (!compare || !prev || newPatient) state.deltas = null;
    else { const a = probs(prev), b = probs(pred); state.deltas = Object.fromEntries(Object.keys(b).map(k => [k, b[k] - a[k]])); }
    state.prediction = pred;
    newPatient = false;
    state.deltaFresh = true;
    $('vessel-tooltip').hidden = true;   // it holds the previous number until the pointer moves
    $('api-status').hidden = true;
    setStale(null);
    showErrors(null);
    if (scene) {
      scene.setProbabilities({ LAD: pred.vessels.LAD.probability, LCX: pred.vessels.LCX.probability, RCA: pred.vessels.RCA.probability });
      scene.setBeat($('toggle-beat').checked, form.values.PR);
    }
    renderAll();
  } catch (err) {
    if (ctl !== inflight) return;   // cancelled: a newer request owns the panel
    showErrors(err);
    setStale(err.status === 422 ? 'an input was not accepted.' : 'the estimate could not be updated.');
  } finally {
    if (ctl === inflight) { inflight = null; setLoading(false); }
  }
}

function schedulePrediction() {
  clearTimeout(debounce);
  inflight?.abort();   // at once, not when typing pauses: its answer would be for the values before this edit
  inflight = null;
  formTouched = true;
  if ($('example-select').value) {
    $('example-select').value = '';
    $('example-desc').textContent = 'Edited example: no longer the original patient.';
  }
  expectUpdate();
  debounce = setTimeout(() => runPrediction(true), 300);
}

const TYPICAL_VALUES = 'Typical values (not a real patient).';
const form = new PatientForm($('patient-form'), schedulePrediction, $('form-tools'));

// ---------------------------------------------------------------- 3D viewer
function showViewerMessage(text) {
  let el = $('viewer-message');
  if (!text) { el?.remove(); return; }
  if (!el) $('canvas-wrap').append(el = h('div', { id: 'viewer-message', class: 'viewer-message', role: 'status' }));
  el.textContent = text;
}
async function initScene() {
  try {
    const { HeartScene } = await import('./scene/heart-scene.js');
    scene = new HeartScene($('canvas-wrap'), {
      onSelect: sys => select(state.selected === sys ? 'Cath' : sys),
      onBackground: () => select('Cath'),
      onContextLost: () => showViewerMessage('The 3D view stopped (the graphics context was lost). It returns when the browser restores it; reload the page if it does not. All results remain in the panels.'),
      onContextRestored: () => showViewerMessage(null),
      onHover: (sys, pos) => {
        const tip = $('vessel-tooltip');
        if (!sys || !pos || !state.prediction) { tip.hidden = true; return; }
        const v = state.prediction.vessels[sys];
        const r = $('canvas-wrap').getBoundingClientRect();
        clear(tip).append(
          h('div', { class: 'v' }, pct(v.probability)),
          h('div', {}, SYSTEMS[sys].name),
          h('div', { class: 's' }, v.probability >= getThreshold(sys) ? 'Stenosis flagged' : `Below decision threshold (${pct(getThreshold(sys))})`),
          h('div', { class: 's' }, 'Click for details'));
        tip.hidden = false;
        tip.style.left = `${Math.min(r.width - tip.offsetWidth - 8, pos.x - r.left + 14)}px`;
        tip.style.top = `${Math.max(8, pos.y - r.top - tip.offsetHeight - 10)}px`;
      },
    });
    await scene.ready;
    $('viewer-loading').remove();
    if (state.prediction) {
      const v = state.prediction.vessels;
      scene.setProbabilities({ LAD: v.LAD.probability, LCX: v.LCX.probability, RCA: v.RCA.probability }, false);
    }
  } catch (e) {
    console.error(e);
    $('viewer-loading').textContent = '3D viewer unavailable (WebGL could not start). All results remain available in the panels.';
  }
}

const viewButtons = $('view-buttons');
let currentView = 'anterior';
let autoSkeleton = false;   // the chest view switched the skeleton on, so leaving that view switches it off again
function markView(id) {
  currentView = id;
  const box = $('toggle-torso');
  if (VIEWS.find(v => v.id === id)?.torso) { if (!box.checked) box.checked = autoSkeleton = true; }
  else if (autoSkeleton) { box.checked = autoSkeleton = false; scene?.setTorso(false); }
  viewButtons.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === id)));
}
function showView(id) {
  const v = VIEWS.find(x => x.id === id);
  if (!v) return;
  markView(id);
  scene?.setView(id);
}
for (const v of VIEWS) {
  viewButtons.append(h('button', { type: 'button', 'aria-pressed': String(v.id === 'anterior'), dataset: { view: v.id }, onclick: () => showView(v.id) }, v.label));
}

// ---------------------------------------------------------------- full-screen 3D, shortcuts
function setStageMode(on) {
  document.body.classList.toggle('stage-mode', on);
  $('stage-btn').setAttribute('aria-pressed', String(on));
}
$('stage-btn').addEventListener('click', () => setStageMode(!document.body.classList.contains('stage-mode')));
function toggleKeys(force) {
  const pop = $('keys-pop');
  const open = force ?? pop.hidden;
  pop.hidden = !open;
  $('keys-btn').setAttribute('aria-expanded', String(open));
}
$('keys-btn').addEventListener('click', () => toggleKeys());

// Heartbeat sound follows the 3D heartbeat (rate = the entered pulse), so turning it on also starts the heartbeat.
const sound = new HeartbeatSound(() => scene?.beatClock() ?? null);
const soundCtl = soundButton($('sound-btn'), sound, {
  onEnable: () => {
    const beat = $('toggle-beat');
    if (!beat.checked) { beat.checked = true; beat.dispatchEvent(new Event('change')); }
  },
});
document.addEventListener('keydown', e => {
  const t = e.target;
  if (e.ctrlKey || e.metaKey || e.altKey || t.isContentEditable || ['INPUT', 'SELECT', 'TEXTAREA'].includes(t.tagName)) {
    if (e.key === 'Escape' && t.classList?.contains('form-search')) t.blur();
    return;
  }
  const targets = { 1: 'Cath', 2: 'LAD', 3: 'LCX', 4: 'RCA' };
  if (targets[e.key]) { select(targets[e.key]); e.preventDefault(); }
  else if (e.key === 'v' || e.key === 'V') { const i = VIEWS.findIndex(v => v.id === currentView); showView(VIEWS[(i + 1) % VIEWS.length].id); }
  else if (e.key === 'f' || e.key === 'F') setStageMode(!document.body.classList.contains('stage-mode'));
  else if (e.key === 's' || e.key === 'S') soundCtl.toggle();
  else if (e.key === '/') { e.preventDefault(); setStageMode(false); form.searchEl?.focus(); }
  else if (e.key === '?') toggleKeys();
  else if (e.key === 'Escape') { toggleKeys(false); if (document.body.classList.contains('stage-mode')) setStageMode(false); else select('Cath'); }
});

// Hovering a measurement in the explanation highlights the matching input.
document.addEventListener('feature-hover', e => form.highlight(e.detail));
$('toggle-labels').addEventListener('change', e => scene?.setLabels(e.target.checked));
$('toggle-torso').addEventListener('change', e => { autoSkeleton = false; scene?.setTorso(e.target.checked); });
$('toggle-beat').addEventListener('change', e => scene?.setBeat(e.target.checked, form.values.PR));

// ---------------------------------------------------------------- examples & boot
$('example-select').addEventListener('change', e => {
  const ex = state.examples.find(x => x.id === e.target.value);
  $('example-desc').textContent = ex ? `${ex.description}. Patient ${ex.id.replace('dev-', '#')} of the training data; outcome not shown. ${state.exampleNote}` : '';
  if (ex) { formTouched = true; newPatient = true; form.setValues(ex.features); runPrediction(); }
});
$('reset-btn').addEventListener('click', () => {
  $('example-select').value = '';
  loadTypicalValues();
  formTouched = true;
});
function loadTypicalValues() {
  newPatient = true;
  $('example-desc').textContent = TYPICAL_VALUES;
  form.setValues({});
  runPrediction();
}

async function boot() {
  initMotion();
  form.setValues({});   // show the values an early edit would be combined with, instead of empty boxes
  $('example-desc').textContent = TYPICAL_VALUES;
  renderLegend();
  renderSummary();
  let started = false;
  const start = () => !started && (started = true) && (window.requestIdleCallback ? requestIdleCallback(() => initScene(), { timeout: 1200 }) : setTimeout(initScene, 150));
  if (document.readyState === 'complete') start();
  else { window.addEventListener('load', start, { once: true }); setTimeout(start, 2500); }   // never wait on a slow third party
  const status = $('api-status');
  try {
    await api.health();
    status.hidden = true;
  } catch {
    status.textContent = 'Model service unreachable';
    status.className = 'api-status err';
    status.hidden = false;
  }
  const [perf, gi, ex, oc] = await Promise.allSettled([api.performance(), api.globalImportance(), api.examples(), api.operatingCurves()]);
  if (perf.status === 'fulfilled') state.performance = perf.value;
  if (oc.status === 'fulfilled') state.curves = oc.value;
  if (gi.status === 'fulfilled') state.globalImportance = gi.value;
  if (ex.status === 'fulfilled') {
    state.examples = ex.value.patients;
    state.exampleNote = ex.value.note || '';
    const sel = $('example-select');
    for (const p of state.examples) sel.append(h('option', { value: p.id }, p.title));
  }
  if (!formTouched) {   // start with an example, unless the user was quicker
    const first = state.examples.find(p => p.title.startsWith('LAD')) || state.examples[0];
    if (first) {
      $('example-select').value = first.id;
      $('example-select').dispatchEvent(new Event('change'));
    } else {
      loadTypicalValues();
    }
  }
  renderAll();
}

boot();
