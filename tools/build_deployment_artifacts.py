"""Build the small artifacts the API serves that are derived from the development rows and the shipped models:

    artifacts/deployment/example_patients.json   five example patients for the dashboard (no outcome labels)
    artifacts/deployment/category_support.json   how many development patients had each categorical finding

    python -m tools.build_deployment_artifacts           # write
    python -m tools.build_deployment_artifacts --check   # exit 1 if the committed files differ

Only development rows are read, and the outcome columns are dropped on load. Computing these here keeps the dataset
(which includes outcomes) out of the running service and its container image."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "extention of Z-Alizadeh sani dataset.xlsx"
TARGETS = ("Cath", "LAD", "LCX", "RCA")
IN_SAMPLE_NOTE = ("These patients were used to train the models, so their estimates look more certain than estimates for "
                  "a new patient. For performance on unseen patients see the holdout results.")


def load_dev(cfg):
    df = pd.read_excel(DATA).drop(columns=cfg["target_columns"] + cfg["dropped_features"])
    X = df.iloc[cfg["train_indices"]].reset_index(drop=True)
    X["Sex"] = X["Sex"].replace({"Fmale": "Female"})
    return X


def example_patients(X):
    from backend.app.model_registry import ModelRegistry
    registry = ModelRegistry.get_instance()
    registry.load_models()
    p = {t: np.array([registry.calibrate(t, v) for v in registry.get_pipeline(t).predict_proba(X)[:, 1]]) for t in TARGETS}
    vessels = np.column_stack([p["LAD"], p["LCX"], p["RCA"]])
    high = p["Cath"] > 0.8
    picks = [
        ("Lower estimated probability", "Lowest overall CAD estimate in the development cohort", np.argmin(p["Cath"])),
        ("Intermediate estimate", "Overall CAD estimate closest to 50%", np.argmin(np.abs(p["Cath"] - 0.5))),
        ("LAD-predominant pattern", "High overall estimate with the LAD estimate well above LCX and RCA",
         np.argmax(np.where(high, p["LAD"] - np.maximum(p["LCX"], p["RCA"]), -np.inf))),
        ("RCA-predominant pattern", "High overall estimate with the RCA estimate above LAD and LCX",
         np.argmax(np.where(high, p["RCA"] - np.maximum(p["LAD"], p["LCX"]), -np.inf))),
        ("Multi-vessel pattern", "All three vessel estimates high", np.argmax(vessels.min(axis=1))),
    ]
    out, seen = [], set()
    for title, description, i in ((t, d, int(i)) for t, d, i in picks):
        if i not in seen:
            seen.add(i)
            features = {k: (v.item() if hasattr(v, "item") else v) for k, v in X.iloc[i].to_dict().items()}
            out.append({"id": f"dev-{i}", "title": title, "description": description, "features": features})
    return {"in_sample": True, "note": IN_SAMPLE_NOTE, "patients": out}


def category_support(X, groups):
    columns = [c for g in ("binary_str_features", "binary_num_features", "sex_feature", "nominal_features",
                           "ordinal_cat_features") for c in groups[g]] + ["Function Class", "Region RWMA"]
    columns.remove("Obesity")   # derived from weight and height, so it raises no question of its own
    return {"development_patients": len(X),
            "counts": {c: {str(k): int(n) for k, n in X[c].value_counts().sort_index().items()} for c in columns}}


def build():
    cfg = json.loads((ROOT / "preprocessing_config.json").read_text(encoding="utf-8"))
    X = load_dev(cfg)
    out = ROOT / "artifacts" / "deployment"
    return {out / "example_patients.json": example_patients(X),
            out / "category_support.json": category_support(X, cfg["feature_groups"])}


def main(check):
    stale = []
    for path, content in build().items():
        if check:
            if not path.exists() or json.loads(path.read_text(encoding="utf-8")) != content:
                stale.append(path.name)
        else:
            path.write_text(json.dumps(content, indent=1) + "\n", encoding="utf-8", newline="\n")
            print("wrote", path.relative_to(ROOT))
    if stale:
        sys.exit(f"Out of date: {', '.join(stale)} (run python -m tools.build_deployment_artifacts)")
    if check:
        print("Deployment artifacts are up to date.")


if __name__ == "__main__":
    main("--check" in sys.argv[1:])
