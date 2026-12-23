import uuid
from typing import Any, Dict, List, Optional

import pandas as pd
from xgboost import XGBClassifier

from .artifacts import load_artifacts
from .config import DISCLAIMER, MODEL_VERSION, PROBABILITY_DEFINITION, TARGET_LABELS, TARGET_NAMES, VESSEL_NAMES
from .model_registry import ModelRegistry
from .schemas import ConsistencyCheck, PatientInput, PredictionResponse, TargetExplanation, TargetResult
from .shap_service import SHAPService

RARE_LEVEL_COUNT = 10   # warn when fewer development patients than this had the entered finding


def range_warnings(patient: Dict[str, Any], ranges: Dict[str, Dict[str, float]]) -> List[str]:
    """Numeric inputs outside the range observed in the 242 development patients."""
    return [
        f"{feature}={patient[feature]:g} is outside the development cohort range [{r['min']:g}, {r['max']:g}]; "
        "the model has not seen such values and the estimate may be unreliable"
        for feature, r in ranges.items() if not r["min"] <= patient[feature] <= r["max"]
    ]


def support_warnings(patient: Dict[str, Any], support: Dict[str, Any]) -> List[str]:
    """Findings that almost no development patient had, so the models could not learn what they mean."""
    total = support["development_patients"]
    warnings = []
    for feature, counts in support["counts"].items():
        n = counts.get(str(patient[feature]), 0)
        if n < RARE_LEVEL_COUNT:
            warnings.append(f"{feature}={patient[feature]} was present in only {n} of {total} development patients; "
                            "the models have little evidence about it")
    return warnings


def patient_groups(patient: Dict[str, Any]) -> Dict[str, str]:
    """The groups of ml/subgroup_eval.py this patient belongs to."""
    return {"Sex": patient["Sex"], "Age": "Under 60" if patient["Age"] < 60 else "60 and over",
            "Diabetes": "Yes" if patient["DM"] == 1 else "No"}


def reliability_warnings(patient: Dict[str, Any], subgroups: Dict[str, Any]) -> List[str]:
    """Estimates that ranked poorly in development for patients like this one. Two rules on the ROC-AUC intervals:
    the group's interval reaches 0.5 (not clearly better than chance), or it lies entirely below the other group's."""
    groups = patient_groups(patient)
    rows = subgroups["rows"]
    warnings = []
    for r in rows:
        if groups[r["attribute"]] != r["group"]:
            continue
        low, high = r["roc_auc_ci95"]
        other = next(o for o in rows
                     if (o["target"], o["attribute"]) == (r["target"], r["attribute"]) and o["group"] != r["group"])
        group = f"this patient's group ({r['attribute'].lower()}: {r['group'].lower()})"
        numbers = f"ROC-AUC {r['roc_auc']:.2f}, 95% CI {low:.2f}-{high:.2f}, {r['n']} patients"
        if low <= 0.5:
            warnings.append(f"The {r['target']} estimate is unreliable for {group}: in development its ranking was not "
                            f"clearly better than chance ({numbers}).")
        elif high < other["roc_auc_ci95"][0]:
            warnings.append(f"The {r['target']} estimate is less reliable for {group}: in development it ranked these patients "
                            f"clearly less well ({numbers}) than others (ROC-AUC {other['roc_auc']:.2f}).")
    return warnings


class InferenceEngine:
    def __init__(self):
        self.registry = ModelRegistry.get_instance()
        self.shap_service = SHAPService.get_instance()

    def predict(self, patient_input: PatientInput, request_id: Optional[str] = None) -> PredictionResponse:
        request_id = request_id or f"REQ_{uuid.uuid4().hex[:8].upper()}"
        patient = patient_input.to_inference_dict()
        df_input = pd.DataFrame([patient])

        results: Dict[str, TargetResult] = {}
        explanations: Dict[str, TargetExplanation] = {}
        for target in TARGET_NAMES:
            pipeline = self.registry.get_pipeline(target)
            model = pipeline.named_steps["model"]
            X_trans = pipeline.named_steps["preprocessor"].transform(df_input)

            raw = float(model.predict_proba(X_trans)[0, 1])
            # Compare the rounded values that are returned, so the flag always agrees with the numbers beside it.
            probability = round(self.registry.calibrate(target, raw), 4)
            threshold = round(self.registry.operating_threshold(target), 4)
            flagged = probability >= threshold
            results[target] = TargetResult(
                target=target,
                label=TARGET_LABELS[target],
                probability=probability,
                uncalibrated_probability=round(raw, 4),
                operating_threshold=threshold,
                threshold_rule=self.registry.threshold_rule(target),
                flagged=flagged,
                prediction=("CAD" if target == "Cath" else "Stenotic") if flagged else "Not flagged",
            )

            native_output = float(model.predict(X_trans, output_margin=True)[0]) if isinstance(model, XGBClassifier) else raw
            explanations[target] = TargetExplanation(**self.shap_service.explain(target, X_trans, patient, native_output))

        top_vessel = max(VESSEL_NAMES, key=lambda v: results[v].probability)
        consistent = results["Cath"].probability >= results[top_vessel].probability
        consistency = ConsistencyCheck(
            consistent=consistent,
            message=("Vessel estimates are compatible with the overall CAD estimate." if consistent else
                     f"The {top_vessel} estimate ({results[top_vessel].probability:.0%}) exceeds the overall CAD estimate "
                     f"({results['Cath'].probability:.0%}). The four models are trained independently; interpret with caution.")
        )

        artifacts = load_artifacts()
        return PredictionResponse(
            request_id=request_id,
            model_version=MODEL_VERSION,
            probability_definition=PROBABILITY_DEFINITION,
            overall_cad=results["Cath"],
            vessels={v: results[v] for v in VESSEL_NAMES},
            consistency=consistency,
            explanations=explanations,
            derived_inputs={"BMI": round(patient["BMI"], 2), "Obesity": patient["Obesity"]},
            input_warnings=(patient_input.input_warnings + range_warnings(patient, artifacts.training_ranges)
                            + support_warnings(patient, artifacts.category_support)),
            reliability_warnings=reliability_warnings(patient, artifacts.subgroups),
            disclaimer=DISCLAIMER,
        )
