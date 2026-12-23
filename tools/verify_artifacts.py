"""Check that what the repository ships and what it claims still agree. Exits 1 on any mismatch.

    python -m tools.verify_artifacts           # hashes, split, holdout metrics, ranges, README table, derived artifacts
    python -m tools.verify_artifacts --refit   # also refit the four models from the registry and compare predictions

This re-scores the already-published one-time holdout predictions; it selects nothing and must never be used to tune."""
import hashlib
import json
import re
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    f1_score,
    matthews_corrcoef,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
# XGBoost sums gradients per thread, so the fitted trees depend slightly on the thread count. The shipped Cath model was
# trained with n_jobs=-1 on a 22-thread machine; other counts change individual probabilities by up to about 0.04.
XGB_FIT_THREADS = 22
README_ROWS = {"ROC-AUC": "ROC-AUC", "PR-AUC (AP)": "PR-AUC (AP)", "Sensitivity": "Sensitivity", "Specificity": "Specificity",
               "PPV": "PPV", "NPV": "NPV", "F1": "F1", "Balanced Accuracy": "Balanced Accuracy", "MCC": "MCC",
               "Accuracy": "Accuracy", "Brier": "Brier"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def metrics(y, p):
    q = (p >= 0.5).astype(int)
    return {"ROC-AUC": roc_auc_score(y, p), "PR-AUC (AP)": average_precision_score(y, p), "Sensitivity": recall_score(y, q),
            "Specificity": recall_score(1 - y, 1 - q), "PPV": precision_score(y, q), "NPV": precision_score(1 - y, 1 - q),
            "F1": f1_score(y, q), "Balanced Accuracy": balanced_accuracy_score(y, q), "MCC": matthews_corrcoef(y, q),
            "Accuracy": accuracy_score(y, q), "Brier": brier_score_loss(y, p)}


def readme_table():
    """{metric: [Cath, LAD, LCX, RCA]} point estimates from the README's one-time holdout table."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text.split("### Frozen v1 models", 1)[1].split("###", 1)[0]
    rows = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and cells[0] in README_ROWS:
            rows[cells[0]] = [float(re.match(r"-?[\d.]+", c).group()) for c in cells[1:]]
    return rows


def readme_subgroups():
    """{(attribute, group): [(auc, low, high) per target]} from the README's subgroup table."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text.split("### Does it work equally well", 1)[1].split("###", 1)[0]
    rows = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        head = re.match(r"(\w+): (.+) \(n = \d+\)$", cells[0])
        if len(cells) == 5 and head:
            rows[head.group(1), head.group(2)] = [tuple(float(v) for v in re.findall(r"\d\.\d+", c)) for c in cells[1:]]
    return rows


def main(refit):
    problems = []

    def check(ok, label):
        print(("ok    " if ok else "FAIL  ") + label)
        if not ok:
            problems.append(label)

    cfg = read_json(ROOT / "preprocessing_config.json")
    targets = cfg["target_columns"]
    df = pd.read_excel(ROOT / "extention of Z-Alizadeh sani dataset.xlsx")
    df["Sex"] = df["Sex"].replace({"Fmale": "Female"})
    Y = pd.DataFrame({t: df[t].map(cfg["target_mappings"][t]).astype(int) for t in targets})
    X = df.drop(columns=targets + cfg["dropped_features"])
    dev, hold = cfg["train_indices"], cfg["holdout_indices"]

    _, resplit = train_test_split(np.arange(len(df)), test_size=len(hold), random_state=cfg["random_state"], stratify=Y["Cath"])
    check(not set(dev) & set(hold) and set(dev) | set(hold) == set(range(len(df))),
          "development and holdout partition the cohort")
    check(set(resplit) == set(hold), "holdout split reproduces from the recorded seed")
    check(not set(targets) & set(X.columns) and X.shape[1] == cfg["raw_feature_count"], "no outcome column among the 54 inputs")

    manifest = read_json(ART / "final_model_manifest.json")["pipelines"]
    post = read_json(ART / "deployment" / "v1_1_postprocessing.json")["targets"]
    registry = read_json(ART / "notebook5_final_model_registry.json")
    ci = pd.read_csv(ART / "final_evaluation" / "holdout_metrics_with_ci.csv")
    published = ci.set_index(["Target", "Metric"])["Estimate"].astype(float)
    readme = readme_table()
    check(set(readme) == set(README_ROWS), "README holdout table has every metric")

    for i, t in enumerate(targets):
        blob = (ROOT / post[t]["pipeline_path"]).read_bytes()
        digest = hashlib.sha256(blob).hexdigest()
        check(digest == post[t]["pipeline_sha256"] == manifest[t]["pipeline_sha256"],
              f"{t}: pipeline hash matches both manifests")
        pipe = joblib.load(ROOT / post[t]["pipeline_path"])
        pipe.set_params(**{k: 1 for k in pipe.get_params() if k.endswith("n_jobs")})
        raw = pipe.predict_proba(X.iloc[hold])[:, 1]
        got = metrics(Y[t].iloc[hold].to_numpy(), raw)
        check(all(abs(got[m] - published[(t, m)]) < 1e-3 for m in got), f"{t}: published holdout metrics reproduce")
        check(all(abs(readme[m][i] - published[(t, m)]) < 1e-3 for m in readme), f"{t}: README holdout row matches the artifact")
        if refit:
            fresh = clone(pipe)
            if registry[t]["selected_model"] == "XGBoost":
                fresh.set_params(model__n_jobs=XGB_FIT_THREADS)
            fresh.fit(X.iloc[dev], Y[t].iloc[dev].to_numpy())
            gap = float(np.abs(fresh.predict_proba(X.iloc[hold])[:, 1] - raw).max())
            check(gap < 1e-3, f"{t}: refit from the recorded configuration gives the same model (max difference {gap:.1e})")
            recorded = {k: v for k, v in registry[t]["hyperparameters"].items() if k != "n_jobs"}
            actual = pipe.named_steps["model"].get_params()
            check(all(actual[k] == v for k, v in recorded.items()), f"{t}: hyperparameters equal the locked registry")

    shown = readme_subgroups()
    rows = read_json(ART / "deployment" / "subgroup_performance.json")["rows"]
    check(len(rows) == 4 * len(shown) and all(
        max(abs(a - b) for a, b in zip(shown[r["attribute"], r["group"].lower()][targets.index(r["target"])],
                                       (r["roc_auc"], *r["roc_auc_ci95"]), strict=True)) < 0.0051 for r in rows),
          "README subgroup table matches the artifact")

    ranges = read_json(ART / "deployment" / "training_ranges.json")
    D = X.iloc[dev]
    check(all(abs(D[f].min() - r["min"]) < 1e-9 and abs(D[f].max() - r["max"]) < 1e-9 for f, r in ranges.items()),
          "training ranges match the development rows")
    sys.path.insert(0, str(ROOT))
    from tools.build_deployment_artifacts import build
    for path, content in build().items():
        check(path.exists() and read_json(path) == content, f"{path.name} is up to date")

    if problems:
        sys.exit(f"\n{len(problems)} check(s) failed")
    print("\nAll checks passed.")


if __name__ == "__main__":
    main("--refit" in sys.argv[1:])
