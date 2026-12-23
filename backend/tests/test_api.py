import base64
import hashlib
import json
import re

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.tests.conftest import EXPECTED_UNCALIBRATED, ROOT


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_endpoint(client):
    data = client.get("/health").json()
    assert data["status"] == "ok"
    assert data["models_loaded"] is True
    assert set(data["active_targets"]) == {"Cath", "LAD", "LCX", "RCA"}


def test_model_info_endpoint(client):
    data = client.get("/model-info").json()
    cohort = data["v1_frozen_manifest"]["cohort"]
    assert (cohort["total_patients"], cohort["development_patients"], cohort["holdout_patients"]) == (303, 242, 61)
    assert data["v1_1_postprocessing"]["holdout_used"] is False
    assert set(data["v1_1_postprocessing"]["targets"]) == {"Cath", "LAD", "LCX", "RCA"}


def test_global_importance_endpoint(client):
    data = client.get("/global-importance").json()
    features = {row["Source Feature"] for row in data["features"]}
    assert "Typical Chest Pain" in features and len(features) == 54


def test_probability_bands_endpoint(client):
    bands = client.get("/probability-bands").json()["bands"]
    assert {b["target"] for b in bands} == {"Cath", "LAD", "LCX", "RCA"}


def test_predict_endpoint_success(client, dev_patient):
    response = client.post("/predict", json=dev_patient)
    assert response.status_code == 200
    data = response.json()
    assert abs(data["overall_cad"]["uncalibrated_probability"] - EXPECTED_UNCALIBRATED["Cath"]) < 1e-3
    assert set(data["vessels"]) == {"LAD", "LCX", "RCA"}
    for target in ["Cath", "LAD", "LCX", "RCA"]:
        assert data["explanations"][target]["features_increasing_prediction"]
    assert "consistency" in data and "input_warnings" in data
    assert "not a medical diagnostic device" in data["disclaimer"]


def test_predict_rejects_target_leakage(client, dev_patient):
    assert client.post("/predict", json={**dev_patient, "Cath": "CAD"}).status_code == 422


def test_predict_rejects_missing_field(client, dev_patient):
    payload = dict(dev_patient)
    del payload["Age"]
    assert client.post("/predict", json=payload).status_code == 422


def test_predict_rejects_impossible_combination(client, dev_patient):
    bad = {**dev_patient, "Typical Chest Pain": 1, "Atypical": "Y"}
    assert client.post("/predict", json=bad).status_code == 422


def test_performance_endpoint(client):
    data = client.get("/performance").json()
    for t in ["Cath", "LAD", "LCX", "RCA"]:
        assert "ROC-AUC" in data["targets"][t]["holdout_v1_at_0.50"]
        assert data["targets"][t]["discrimination"] in {"good", "moderate", "limited"}
    assert data["probability_bands"]


def test_example_patients_are_valid_inputs_without_labels(client):
    patients = client.get("/example-patients").json()["patients"]
    assert len(patients) >= 3
    for p in patients:
        assert not {"Cath", "LAD", "LCX", "RCA"} & set(p["features"])
        assert p["id"].startswith("dev-")
        assert client.post("/predict", json=p["features"]).status_code == 200


def test_frontend_is_served(client):
    for path in ("/", "/app.html"):
        page = client.get(path)
        assert page.status_code == 200 and "Coronary Risk Explorer" in page.text
        assert "decision support" in page.text.lower()
    for asset in ("/js/app.js", "/js/landing.js", "/js/scene/anatomy-loader.js"):
        assert client.get(asset).status_code == 200


def test_pages_use_only_bundled_libraries(client):
    """No third-party request: a visit must not tell a CDN or font host that someone opened a clinical tool."""
    for path in ("/", "/app.html"):
        text = client.get(path).text
        assert 'type="importmap"' in text and "./vendor/three/" in text
        loaded = re.findall(r'<(?:script|link|img)[^>]*(?:src|href)="(https?:)?//[^"]*"', text)
        assert not loaded, path


def test_vendored_libraries_match_their_pinned_hashes():
    vendor = ROOT / "frontend" / "vendor"
    pins = json.loads((vendor / "integrity.json").read_text(encoding="utf-8"))
    shipped = {p.relative_to(vendor).as_posix() for d in ("three", "gsap") for p in (vendor / d).rglob("*.js")}
    assert shipped == set(pins)
    for file, sri in pins.items():
        digest = base64.b64encode(hashlib.sha384((vendor / file).read_bytes()).digest()).decode()
        assert f"sha384-{digest}" == sri, file


def test_performance_reports_subgroups(client):
    sub = client.get("/performance").json()["subgroups"]
    assert "holdout was not used" in sub["data"]
    assert {r["target"] for r in sub["rows"]} == {"Cath", "LAD", "LCX", "RCA"}
    for attribute in ("Sex", "Age", "Diabetes"):
        for t in ("Cath", "LAD", "LCX", "RCA"):
            assert sum(r["n"] for r in sub["rows"] if r["target"] == t and r["attribute"] == attribute) == 242


def test_examples_disclose_that_they_are_training_patients(client):
    data = client.get("/example-patients").json()
    assert data["in_sample"] is True and "used to train" in data["note"]


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_non_finite_numbers_are_rejected_not_crashed(client, dev_patient, value):
    body = json.dumps({**dev_patient, "Age": "@"}).replace('"@"', value)
    r = client.post("/predict", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "Age"] and r.json()["request_id"]


def test_validation_errors_do_not_echo_patient_values(client, dev_patient):
    r = client.post("/predict", json={**dev_patient, "Weight": 987654})
    assert r.status_code == 422 and "987654" not in r.text


def test_flag_agrees_with_the_returned_numbers(client):
    for p in client.get("/example-patients").json()["patients"]:
        data = client.post("/predict", json=p["features"]).json()
        for res in [data["overall_cad"], *data["vessels"].values()]:
            assert res["flagged"] == (res["probability"] >= res["operating_threshold"])
            assert (res["prediction"] == "Not flagged") == (not res["flagged"])
            assert res["prediction"] != "Normal"


def test_health_and_pages_answer_head(client):
    for path in ("/health", "/", "/app.html"):
        r = client.head(path)
        assert r.status_code == 200, path


def test_wrong_method_is_405(client):
    assert client.get("/predict").status_code == 405


def test_operating_curves_endpoint(client):
    data = client.get("/operating-curves").json()
    assert "holdout was not used" in data["data"]
    post = client.get("/model-info").json()["v1_1_postprocessing"]["targets"]
    for t in ["Cath", "LAD", "LCX", "RCA"]:
        d = data["targets"][t]
        c = d["curve"]
        assert len(c["threshold"]) == len(c["sensitivity"]) == len(c["specificity"]) == 99
        assert all(a >= b for a, b in zip(c["sensitivity"][:-1], c["sensitivity"][1:], strict=True))   # monotone in the threshold
        assert abs(d["presets"]["default"]["threshold"] - post[t]["operating_threshold"]) < 1e-3
        assert d["presets"]["high_sensitivity"]["sensitivity"] >= 0.90
