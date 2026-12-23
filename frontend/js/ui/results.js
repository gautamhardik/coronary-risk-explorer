import { SYSTEMS, SYSTEM_ORDER } from '../config/anatomy.js';
import { h, icon, clear, skeleton } from './dom.js';
import { heatColor, pct } from './colors.js';
import { metricsAt, operatingSection, presetName, presetLabel } from './operating.js';
import { growWidth, moveTo } from './motion.js';

// Elements that depend on the decision threshold carry data-target, so a threshold change updates them in place
// (re-rendering the pane would interrupt a slider drag).
function meter(target, p, label) {
  const fill = h('div', { class: 'fill', style: { background: heatColor(p) } });
  growWidth(fill, `meter-${target}`, p);
  return h('div', {},
    h('div', { class: 'meter', role: 'img', dataset: { target, role: 'meter' } }, fill, h('div', { class: 'thr' })),
    h('div', { class: 'meter-scale' }, h('span', { class: 'thr-lbl', dataset: { target, role: 'scale' } })));
}

function thresholdNote(curves, target, thr) {
  const key = presetName(curves, target, thr);
  if (!key) return 'custom';
  return key === 'default' ? 'default' : presetLabel(curves, key).toLowerCase();
}

/** Update every threshold-dependent element of `target` inside `root`. */
export function applyThreshold(root, { target, probability, thr, curves, label }) {
  const above = probability >= thr;
  const note = thresholdNote(curves, target, thr);
  for (const el of root.querySelectorAll(`[data-target="${target}"]`)) {
    const role = el.dataset.role;
    if (role === 'meter') {
      moveTo(el.querySelector('.thr'), `thr-${target}`, 'left', Number((thr * 100).toFixed(2)));
      el.setAttribute('aria-label', `${label}: ${pct(probability)}; decision threshold ${pct(thr)}`);
    } else if (role === 'scale') {
      // The label rides under the threshold tick; the shift keeps it inside the bar at either end.
      el.textContent = `threshold ${pct(thr)} · ${note}`;
      el.style.left = `${thr * 100}%`;
      el.style.transform = `translateX(-${Math.round(thr * 100)}%)`;
    } else if (role === 'flag') {
      clear(el).append(icon(above ? 'flag' : 'check'),
        above ? `${target === 'Cath' ? 'CAD' : 'Stenosis'} flag: at or above the decision threshold` : 'Below the decision threshold');
    } else if (role === 'vflag') {
      el.textContent = above ? 'Stenosis flagged (≥ 50%)' : 'Below threshold';
    }
  }
}

/** What the current CAD threshold means for a patient who is not flagged. "Below" is not the same as "no disease". */
function cathThresholdNote(curves, thr) {
  const m = metricsAt(curves, 'Cath', thr);
  if (!m) return 'Below the threshold does not mean free of disease.';
  const missed = Math.round((1 - m.sensitivity) * 100);
  const npv = m.NPV == null ? '' : `, and about ${Math.round((1 - m.NPV) * 100)} of 100 patients below it had CAD`;
  return `At this threshold about ${missed} of 100 patients with CAD were missed in development${npv}: not flagged does not rule out disease.`;
}

export function renderResults(el, { prediction, performance, curves, selected, onSelect, getThreshold, customThresholds = [], resetThresholds }) {
  clear(el);
  if (!prediction) {
    el.append(skeleton('Waiting for the first estimate'));
    return;
  }
  const cad = prediction.overall_cad;
  const probOf = t => (t === 'Cath' ? cad.probability : prediction.vessels[t].probability);
  const LABEL = { Cath: 'Overall CAD probability', LAD: 'LAD stenosis probability', LCX: 'LCX stenosis probability', RCA: 'RCA stenosis probability' };

  el.append(
    h('div', { class: 'section' },
      h('div', { class: 'hero' },
        h('div', {},
          h('div', { class: 'label' }, 'Overall CAD — estimated probability'),
          h('div', { class: 'value' }, pct(cad.probability))),
        h('span', { class: 'flag', dataset: { target: 'Cath', role: 'flag' } })),
      meter('Cath', cad.probability, LABEL.Cath),
      h('p', { class: 'small muted' },
        cathThresholdNote(curves, getThreshold('Cath')),
        ` Uncalibrated output ${cad.uncalibrated_probability.toFixed(2)}.`)));

  if (customThresholds.length) {
    const names = customThresholds.map(t => (t === 'Cath' ? 'overall CAD' : t)).join(', ');
    el.append(h('div', { class: 'notice info', role: 'status' }, icon('info'),
      h('div', {}, h('strong', {}, 'Custom thresholds. '), `Flags for ${names} use a threshold saved in this browser, for every patient. `,
        h('button', { type: 'button', class: 'link-btn', onclick: resetThresholds }, 'Use the defaults'))));
  }

  if (!prediction.consistency.consistent) {
    el.append(h('div', { class: 'notice info', role: 'status' }, icon('info'), h('div', {}, h('strong', {}, 'Note. '), prediction.consistency.message)));
  }
  for (const w of [...prediction.reliability_warnings, ...prediction.input_warnings]) {
    el.append(h('div', { class: 'notice warn', role: 'status' }, icon('warn'), h('div', {}, w)));
  }

  const vessels = h('div', { class: 'section' }, h('h3', {}, 'Vessel-specific estimates'));
  for (const sys of SYSTEM_ORDER) {
    const v = prediction.vessels[sys];
    const perf = performance?.targets?.[sys];
    const auc = perf?.['holdout_v1_at_0.50']?.['ROC-AUC'];
    const card = h('div', {
      class: 'vcard', role: 'button', tabindex: 0, 'aria-pressed': String(selected === sys),
      onclick: () => onSelect(sys), onkeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect(sys); } },
    },
      h('div', { class: 'row' },
        h('span', { class: 'nm' }, sys), h('span', { class: 'full' }, SYSTEMS[sys].name),
        h('span', { class: 'pr' }, pct(v.probability))),
      meter(sys, v.probability, LABEL[sys]),
      h('div', { class: 'row small' },
        h('span', { class: 'muted', dataset: { target: sys, role: 'vflag' } }),
        auc ? h('span', { class: 'badge', style: { marginLeft: 'auto' }, title: `Holdout ROC-AUC ${auc.estimate.toFixed(2)} ${auc.ci95}; discrimination ${perf.discrimination}` },
          `AUC ${auc.estimate.toFixed(2)} · ${perf.discrimination}`) : null));
    vessels.append(card);
  }
  el.append(vessels,
    h('p', { class: 'small muted' },
      'Calibrated on development data: the chance of angiographically significant (≥ 50%) stenosis somewhere in the vessel — not how narrowed it is or where the narrowing sits.'));
  ['Cath', ...SYSTEM_ORDER].forEach(t => applyThreshold(el, { target: t, probability: probOf(t), thr: getThreshold(t), curves, label: LABEL[t] }));
}

/** Threshold tab: the decision-threshold control for the selected estimate. */
export function renderThreshold(el, { prediction, curves, selected, onSelect, getThreshold, setThreshold, onChange }) {
  clear(el);
  if (!prediction) { el.append(skeleton('Waiting for the first estimate')); return; }
  const target = ['LAD', 'LCX', 'RCA'].includes(selected) ? selected : 'Cath';
  const p = target === 'Cath' ? prediction.overall_cad.probability : prediction.vessels[target].probability;
  el.append(operatingSection({
    curves, target, patientP: p,
    getThr: () => getThreshold(target),
    setThr: t => { setThreshold(target, t); onChange?.(); },
    onTarget: onSelect,
  }));
}
