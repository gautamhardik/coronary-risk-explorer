"""Read-only artifacts served by the API: read and validated once at startup, then kept in memory.

A missing or malformed file therefore stops the service from starting, instead of failing a user's request later."""
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from .config import (
    CATEGORY_SUPPORT_PATH,
    COLOR_BANDS_PATH,
    EXAMPLES_PATH,
    GLOBAL_IMPORTANCE_PATH,
    HOLDOUT_CI_PATH,
    MANIFEST_PATH,
    OPERATING_CURVES_PATH,
    SUBGROUPS_PATH,
    TARGET_NAMES,
    TRAINING_RANGES_PATH,
)


@dataclass(frozen=True)
class Artifacts:
    manifest: Dict[str, Any]
    operating_curves: Dict[str, Any]
    global_importance: List[Dict[str, Any]]
    probability_bands: List[Dict[str, Any]]
    holdout: Dict[str, Dict[str, Dict[str, Any]]]   # target -> metric -> {estimate, ci95}
    subgroups: Dict[str, Any]
    examples: Dict[str, Any]
    training_ranges: Dict[str, Dict[str, float]]
    category_support: Dict[str, Any]


def _require(path: Path) -> Path:
    if not path.is_file():
        raise FileNotFoundError(f"Missing artifact: {path}")
    return path


def _json(path: Path) -> Any:
    return json.loads(_require(path).read_text(encoding="utf-8"))


def _records(path: Path) -> List[Dict[str, Any]]:
    return pd.read_csv(_require(path)).to_dict(orient="records")


def _holdout(path: Path) -> Dict[str, Dict[str, Dict[str, Any]]]:
    out: Dict[str, Dict[str, Dict[str, Any]]] = {t: {} for t in TARGET_NAMES}
    for row in pd.read_csv(_require(path)).to_dict(orient="records"):
        out[row["Target"]][row["Metric"]] = {"estimate": float(row["Estimate"]), "ci95": row["Bootstrap 95% CI"]}
    for target, metrics in out.items():
        if "ROC-AUC" not in metrics:
            raise ValueError(f"{path.name} has no ROC-AUC for {target}")
    return out


@lru_cache(maxsize=1)
def load_artifacts() -> Artifacts:
    return Artifacts(
        manifest=_json(MANIFEST_PATH),
        operating_curves=_json(OPERATING_CURVES_PATH),
        global_importance=_records(GLOBAL_IMPORTANCE_PATH),
        probability_bands=_records(COLOR_BANDS_PATH),
        holdout=_holdout(HOLDOUT_CI_PATH),
        subgroups=_json(SUBGROUPS_PATH),
        examples=_json(EXAMPLES_PATH),
        training_ranges=_json(TRAINING_RANGES_PATH),
        category_support=_json(CATEGORY_SUPPORT_PATH),
    )
