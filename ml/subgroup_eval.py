"""Development-only subgroup performance of the served v1.1 procedure (sex, age, diabetes). Holdout never loaded.

Uses the same nested out-of-fold predictions as Notebook 8 (`nested_calibrated_champion`), so every patient is scored by
models that never saw them. Intervals are 95% percentile bootstraps over patients (scores averaged over the 5 repeats).
Subgroups are small: this is a check for large disparities, not proof of equal performance.

    python -m ml.subgroup_eval            # about 2-4 minutes on 6 processes
"""
import argparse
import json

import numpy as np
import pandas as pd

from ml import dev_search as ds

OUT = ds.ROOT / 'artifacts' / 'deployment' / 'subgroup_performance.json'
POST = ds.ROOT / 'artifacts' / 'deployment' / 'v1_1_postprocessing.json'
N_BOOT = 1000


def subgroups(X):
    return {
        'Sex': {'Male': X['Sex'] == 'Male', 'Female': X['Sex'] == 'Female'},
        'Age': {'Under 60': X['Age'] < 60, '60 and over': X['Age'] >= 60},
        'Diabetes': {'No': X['DM'] == 0, 'Yes': X['DM'] == 1},
    }


def auc_ci(y, s, rng):
    pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
    boot = []
    for _ in range(N_BOOT):
        idx = np.r_[rng.choice(pos, len(pos)), rng.choice(neg, len(neg))]
        boot.append(ds.fast_auc(y[idx], s[idx]))
    return [round(float(v), 3) for v in np.percentile(boot, [2.5, 97.5])]


def main(n_jobs):
    X, Y, cfg, _ = ds.load_development()
    thresholds = {t: v['operating_threshold'] for t, v in json.loads(POST.read_text(encoding='utf-8'))['targets'].items()}
    P = ds.nested_calibrated_champion(n_jobs=n_jobs)
    rng = np.random.default_rng(ds.SEED)
    rows = []
    for t in cfg['target_columns']:
        y = Y[t].values
        for attribute, groups in subgroups(X).items():
            for name, mask in groups.items():
                m = mask.values
                reps = pd.DataFrame([ds.rule_metrics(p[m], y[m], thresholds[t]) for p in P[t]]).mean()
                rows.append({
                    'target': t, 'attribute': attribute, 'group': name, 'n': int(m.sum()),
                    'prevalence': round(float(y[m].mean()), 3),
                    'mean_predicted': round(float(P[t][:, m].mean()), 3),
                    'roc_auc': round(float(np.mean([ds.fast_auc(y[m], p[m]) for p in P[t]])), 3),
                    'roc_auc_ci95': auc_ci(y[m], P[t][:, m].mean(axis=0), rng),
                    'sensitivity': round(float(reps['sensitivity']), 3), 'specificity': round(float(reps['specificity']), 3),
                })
    OUT.write_text(json.dumps({
        'data': 'Development cohort only (242 patients), nested out-of-fold predictions. The holdout was not used.',
        'threshold': 'served v1.1 default operating thresholds',
        'caution': 'Subgroups are small and intervals are wide; absence of a visible gap is not evidence of equal performance.',
        'rows': rows}, indent=1) + '\n', encoding='utf-8')
    print(pd.DataFrame(rows).to_string())


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=6)
    main(ap.parse_args().jobs)
