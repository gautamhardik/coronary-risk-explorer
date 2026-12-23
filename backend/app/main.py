import logging
import time
import uuid
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .artifacts import load_artifacts
from .config import (
    ALLOWED_ORIGINS,
    API_VERSION,
    DISCLAIMER,
    ENABLE_DOCS,
    FRONTEND_DIR,
    LOG_LEVEL,
    MAX_BODY_BYTES,
    MODEL_VERSION,
    PREDICT_RATE_PER_MIN,
    PROBABILITY_DEFINITION,
    TARGET_NAMES,
)
from .inference import InferenceEngine
from .model_registry import ModelRegistry
from .schemas import PatientInput, PredictionResponse
from .security import (
    DEFAULT_CSP,
    DOCS_CSP,
    REQUEST_ID_RE,
    SECURITY_HEADERS,
    RateLimiter,
    add_nonce,
    client_key,
    new_nonce,
    page_csp,
)
from .shap_service import SHAPService

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("cardio_api")
access_log = logging.getLogger("cardio_api.access")
logging.getLogger("uvicorn.access").disabled = True   # it records client addresses; `edge` below logs requests without them


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Loading models, explainers and artifacts...")
    load_artifacts()
    ModelRegistry.get_instance().load_models()
    SHAPService.get_instance().initialize()
    logger.info("Service ready.")
    yield
    logger.info("Service shutting down.")


app = FastAPI(
    title="Cardiovascular Risk Visualization & Multi-Target Prediction API",
    description=(
        "Inference service for Track A: overall CAD (Cath) and vessel stenosis (LAD, LCX, RCA) with calibrated "
        "probabilities, development-validated operating thresholds and exact SHAP explanations.\n\n"
        f"**Probability definition**: {PROBABILITY_DEFINITION}\n\n**Disclaimer**: {DISCLAIMER}"
    ),
    version=API_VERSION,
    lifespan=lifespan,
    docs_url="/docs" if ENABLE_DOCS else None,
    redoc_url="/redoc" if ENABLE_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_DOCS else None,
)

app.add_middleware(GZipMiddleware, minimum_size=1024)

predict_limiter = RateLimiter(PREDICT_RATE_PER_MIN)
NO_CACHE = "no-cache"                        # revalidate (ETag), so an updated UI is never served stale
VENDOR_CACHE = "public, max-age=604800"      # pinned third-party versions (frontend/vendor/README.md)
STATIC_DIRS = ("js", "css", "assets", "vendor")


def _error(code: int, detail, request_id: str, headers=None) -> JSONResponse:
    return JSONResponse({"detail": detail, "request_id": request_id}, status_code=code, headers=headers)


def _reject(request: Request, request_id: str):
    """Limits that apply before a request body is read. Returns an error response, or None to continue."""
    if request.method != "POST":
        return None
    length = request.headers.get("content-length")
    if length is None:
        return _error(411, "Content-Length required.", request_id)
    if not (length.isascii() and length.isdigit()):
        return _error(400, "Invalid Content-Length.", request_id)
    if int(length) > MAX_BODY_BYTES:
        return _error(413, f"Request body larger than {MAX_BODY_BYTES} bytes.", request_id)
    if request.url.path == "/predict":
        allowed, retry = predict_limiter.check(client_key(request.client.host) if request.client else "unknown")
        if not allowed:
            return _error(429, "Too many predictions from this address; try again shortly.", request_id,
                          {"Retry-After": str(retry)})
    return None


@app.middleware("http")
async def edge(request: Request, call_next):
    """Request IDs, body-size and rate limits, safe 500s, security and cache headers, and an access log that
    never records request bodies (patient data) or client addresses."""
    start = time.perf_counter()
    incoming = request.headers.get("x-request-id", "")
    request_id = incoming if REQUEST_ID_RE.fullmatch(incoming) else uuid.uuid4().hex[:16]
    request.state.request_id = request_id
    path = request.url.path

    response = _reject(request, request_id)
    if response is None:
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled error [request_id=%s] %s %s", request_id, request.method, quote(path))
            response = _error(500, "Internal server error.", request_id)

    response.headers["X-Request-ID"] = request_id
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
    response.headers.setdefault("Content-Security-Policy",
                                DOCS_CSP if ENABLE_DOCS and path in ("/docs", "/redoc") else DEFAULT_CSP)
    if request.url.scheme == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if request.method in ("GET", "HEAD"):
        top = path.split("/")[1]
        if top == "vendor" and response.status_code == 200:
            response.headers["Cache-Control"] = VENDOR_CACHE
        elif path in PAGES or top in STATIC_DIRS:
            response.headers["Cache-Control"] = NO_CACHE
    elif path == "/predict":
        response.headers["Cache-Control"] = "no-store"   # patient-specific
    # The path is percent-encoded, so a crafted URL cannot imitate other log fields.
    access_log.info("%s %s %d %.0fms request_id=%s", request.method, quote(path[:200]), response.status_code,
                    (time.perf_counter() - start) * 1000, request_id)
    return response


# The bundled frontend is same-origin, so cross-origin access is off unless CRE_ALLOWED_ORIGINS lists origins.
# No cookies or credentials are used by this API. Added last, i.e. outermost, so that rejected requests (413, 429, 500)
# also carry CORS headers and an allowed client can read them.
if ALLOWED_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=False,
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-Request-ID"],
                       expose_headers=["X-Request-ID", "Retry-After"])


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    """422 with location and message only. The rejected values are not echoed: they are patient data, and NaN or
    Infinity among them cannot be written as JSON (which used to turn the 422 into a 500)."""
    detail = [{"type": e["type"], "loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
    return _error(422, detail, request.state.request_id)


engine = InferenceEngine()


@app.api_route("/health", methods=["GET", "HEAD"], summary="Health Check", tags=["System"],
               operation_id="health", include_in_schema=True)
def health_check():
    """Readiness: 200 once the verified pipelines and explainers are loaded, 503 otherwise (use for load-balancer checks)."""
    registry = ModelRegistry.get_instance()
    if not (registry.is_loaded and SHAPService.get_instance().is_initialized):
        return JSONResponse({"status": "starting", "models_loaded": False}, status_code=503)
    return {
        "status": "ok",
        "service": "Cardiovascular Multi-Target Risk API",
        "api_version": API_VERSION,
        "model_version": MODEL_VERSION,
        "models_loaded": True,
        "active_targets": list(registry.pipelines),
    }


@app.get("/model-info", summary="Model Metadata & Governance", tags=["Governance"])
def model_info():
    """Frozen v1 manifest (one-time holdout evaluation) plus the v1.1 development-only post-processing."""
    return {
        "model_version": MODEL_VERSION,
        "probability_definition": PROBABILITY_DEFINITION,
        "v1_frozen_manifest": load_artifacts().manifest,
        "v1_1_postprocessing": ModelRegistry.get_instance().postprocessing,
        "disclaimer": DISCLAIMER,
    }


@app.get("/global-importance", summary="Global SHAP importance per target", tags=["Explainability"])
def global_importance():
    """Share (%) of each target's total mean |SHAP| attributable to each clinical feature (development cohort)."""
    return {"units": "percent of each target's total mean |SHAP| (development cohort)",
            "features": load_artifacts().global_importance}


@app.get("/probability-bands", summary="Observed stenosis rate per probability band", tags=["Governance"])
def probability_bands():
    """Development nested-CV check that each colour band of the 3D legend means what it says."""
    return {"bands": load_artifacts().probability_bands}


@app.get("/performance", summary="Validation evidence per target", tags=["Governance"])
def performance():
    """One-time holdout metrics of the frozen v1 models (with declared post-hoc CIs), v1.1 development nested-CV metrics
    and development performance by subgroup."""
    artifacts = load_artifacts()
    post = ModelRegistry.get_instance().postprocessing["targets"]
    targets = {}
    for t in TARGET_NAMES:
        auc = artifacts.holdout[t]["ROC-AUC"]["estimate"]
        targets[t] = {
            "holdout_v1_at_0.50": artifacts.holdout[t],
            "development_nested_cv": post[t]["development_nested_cv"],
            "operating_threshold": post[t]["operating_threshold"],
            "threshold_rule": post[t]["threshold_rule"],
            "discrimination": "good" if auc >= 0.8 else "moderate" if auc >= 0.7 else "limited",
        }
    return {"targets": targets, "probability_bands": artifacts.probability_bands, "subgroups": artifacts.subgroups,
            "notes": ["Holdout: 61 patients evaluated once with the frozen v1 models at threshold 0.50 (uncalibrated).",
                      "Calibration is monotone, so holdout ROC-AUC and AP also apply to v1.1.",
                      "v1.1 operating-point metrics are development cross-validation estimates (242 patients). Calibration and "
                      "thresholds were fitted inside each fold, but hyperparameters were chosen on all 242 patients, so "
                      "they are mildly optimistic."]}


@app.get("/operating-curves", summary="Sensitivity/specificity trade-off per threshold", tags=["Governance"])
def operating_curves():
    """Development nested-CV metrics of the served v1.1 models at every calibrated threshold, plus pre-declared presets.
    The threshold only changes the flag; probabilities and SHAP explanations do not depend on it."""
    return load_artifacts().operating_curves


@app.get("/example-patients", summary="Example patients from the development cohort", tags=["Inference"])
def get_example_patients():
    """Predictor values of a few development patients chosen by model estimate (outcome labels are never exposed).
    The models were trained on these patients, so their estimates look more certain than those for a new patient."""
    return load_artifacts().examples


@app.post("/predict", response_model=PredictionResponse, summary="Predict CAD & Vessel Stenosis with SHAP Explanations",
          tags=["Inference"])
def predict_patient(patient: PatientInput, request: Request):
    """
    Accepts the clinical, laboratory, ECG and echocardiographic predictors (BMI and Obesity are derived when omitted).
    Returns calibrated probabilities, flags at development-validated thresholds, a Cath/vessel consistency check,
    exact per-feature SHAP explanations with raw values, and warnings for inputs the models have little evidence about.
    """
    request_id = request.state.request_id
    try:
        return engine.predict(patient, request_id=request_id)
    except Exception:
        logger.exception("Inference execution failed [request_id=%s]", request_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail=f"Inference failed (reference {request_id}).") from None


# The two pages are served with a per-response CSP nonce on every <script>. They are reachable only at these paths:
# static files are mounted per folder, so no other URL can return the HTML without its policy.
PAGES = {"/": "index.html", "/index.html": "index.html", "/app.html": "app.html"}


def _page(request: Request):
    nonce = new_nonce()
    html = (FRONTEND_DIR / PAGES[request.url.path]).read_text(encoding="utf-8")
    return HTMLResponse(add_nonce(html, nonce), headers={"Content-Security-Policy": page_csp(nonce)})


for _route in PAGES:
    app.add_api_route(_route, _page, methods=["GET", "HEAD"], include_in_schema=False)

for _name in STATIC_DIRS:
    app.mount(f"/{_name}", StaticFiles(directory=FRONTEND_DIR / _name), name=_name)
