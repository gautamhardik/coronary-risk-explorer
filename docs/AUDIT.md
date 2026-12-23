# Audit: Coronaut (named Coronary Risk Explorer at the time)

Audited at commit `4b2671c` on 2026-12-23. Evidence marked "Reproduced" was observed by running the code, the API or the
page; the rest was established from the code or artifact named. **Every finding below is fixed unless the last section says
otherwise.** The fixes are guarded by `backend/tests`, `e2e` and `tools/verify_artifacts.py`.

## What was checked and found sound

| Claim in the repository | How it was checked | Result |
|---|---|---|
| Published holdout metrics | Re-scored the 61 holdout patients with the shipped `.joblib` files | All match (largest difference 5e-5, i.e. rounding) |
| 242/61 split, stratified on `Cath`, seed 42 | Re-ran `train_test_split` | Identical indices, no overlap |
| No target leakage into inputs | Feature list, pipelines and API schema | Confirmed; the API rejects target columns |
| Training ranges artifact | Recomputed from development rows | Identical |
| Predictions are deterministic under load | 64 requests from 16 threads against sequential results | Identical |
| Existing tests | Ran as documented | 39 passed |
| Refitting from the recorded configuration | `python -m tools.verify_artifacts --refit` | All four models identical (Cath only with 22 threads, see S5) |

## Findings

Severity: **High** = can mislead a user about a patient, or breaks the service. **Medium** = security, robustness or
reproducibility gap. **Low** = polish.

### Clinical safety and honesty

| # | Severity | Finding | Evidence |
|---|---|---|---|
| C1 | High | **Out-of-date estimates looked current.** When an input was invalid or cleared, or the service failed, the previous patient's numbers stayed on screen with no marking. | Age set to 300: field error shown, panel still read "CAD 95%" |
| C2 | High | **"Rule-out safety" wording was not supported.** The default Cath threshold has NPV 0.76 in development: about 1 in 4 unflagged patients has CAD. | `v1_1_postprocessing.json`, `results.js`, README |
| C3 | High | **Below-threshold results were labelled `"Normal"`** in the API, even for a patient with an estimated CAD probability of 55%. | `inference.py` |
| C4 | High | **Example patients are training patients, and this was not stated.** The models score AUC 0.92–1.00 on them, against 0.70–0.85 on unseen patients, so the demo looks more certain than the models are. | Re-scored development rows |
| C5 | Medium | Explanations describe the *uncalibrated* model output, but the UI said they explain the calibrated percentage. | `shap_service.py`, `explain.js` |
| C6 | Medium | No warning for findings the models have hardly seen (CHF and low-threshold angina: 1 of 242 patients each). | Counted in development rows |
| C7 | Medium | A custom decision threshold is remembered in the browser and silently applied to the next patient. | `app.js` |
| C8 | Medium | On phones, the note "reference anatomy, not this patient's arteries" and the CC BY credit were hidden. | `app.css` |
| C9 | High | **No subgroup performance was reported, and it is uneven.** RCA ranking is near chance from age 60 (ROC-AUC 0.56, 95% CI 0.46–0.68); LAD drops from 0.89 to 0.70 with diabetes. Now computed and published, with a warning beside the result for both groups. | `ml/subgroup_eval.py` |
| C10 | High | **Animated numbers showed probabilities the model never produced** (76% on the way to 95%), and left them on screen in a throttled tab. Numbers are no longer animated. | Reproduced |
| C11 | Low | In the chest view the note "reference anatomy, not this patient's arteries" was unreadable over the ribs. | Seen in `docs/img/chest.jpg` |

### Statistical reporting

| # | Severity | Finding | Evidence |
|---|---|---|---|
| S1 | Medium | v1.1 metrics are called "nested CV", but the champions' hyperparameters were tuned on all 242 development patients. The fully nested estimate for RCA is 0.703, not 0.721. | Notebook 5 against Notebook 7 |
| S2 | Medium | The pre-declared model-switch rule was met for Cath, LCX and RCA, then overridden. Notebook 7 says so; the README did not. | Notebook 7, section 3 |
| S3 | Low | Notebook 1 explored all 303 patients, including holdout labels, before the split. No feature was chosen from it, but the holdout was not strictly unseen. | Notebook 1, sections 12 and 17 |
| S5 | Low | The Cath model depends on the CPU thread count at training: `n_jobs=-1` reproduces it exactly only on a 22-thread machine (up to 0.04 difference in single probabilities otherwise). Documented and pinned in the verifier; the shipped model is unchanged. | Refit with 1–22 threads |
| S4 | Low | The fall from development to holdout (Cath −0.07, LAD −0.06 ROC-AUC) was not mentioned beside the results. | `cv_vs_holdout_comparison.csv` |

### Backend and security

| # | Severity | Finding | Evidence |
|---|---|---|---|
| B1 | High | `NaN` or `Infinity` in any field returned **500** instead of 422 (the error response itself could not be serialised). | Reproduced |
| B2 | Medium | Pages were also served **without a Content-Security-Policy** through alternative paths (`/app.html/`, `/js/%2e%2e/app.html`); `/docs` and API responses had none. | Reproduced |
| B3 | Medium | 413/429 responses lacked CORS headers, so an allowed cross-site client saw an opaque network error. | Middleware order |
| B4 | Medium | The raw dataset, with outcome labels for all 303 patients, shipped in the container only to compute five examples at runtime. | `Dockerfile`, `examples.py` |
| B5 | Medium | The rate limiter's memory was unbounded between sweeps, and IPv6 clients could rotate addresses within their own /64. | `security.py` |
| B6 | Medium | Each model file was hashed, then read again from disk to load: the bytes checked were not the bytes loaded. | `model_registry.py` |
| B7 | Medium | Artifacts were read and parsed on every request, and a missing one failed at request time instead of at startup. | `main.py` |
| B8 | Medium | A failed SHAP additivity check only logged a warning; the wrong explanation was still returned. | `shap_service.py` |
| B9 | Low | `HEAD /health` returned 404 (uptime monitors use it), and `GET /predict` returned 404 instead of 405. | Reproduced |
| B10 | Low | Invalid settings were silently replaced by defaults, so a typo could leave a limit wrong. | `config.py` |
| B11 | Low | Flags compared unrounded values while clients saw rounded ones, so the two could disagree at the threshold. | `inference.py` |
| B12 | Low | Decoded request paths were written unquoted to the access log, so a client could forge log fields. | Reproduced |
| B13 | Low | Started as the README says, uvicorn's own log recorded client addresses, which the README said never happens. | Reproduced |

### Frontend

| # | Severity | Finding | Evidence |
|---|---|---|---|
| F1 | High | A cancelled request cleared the loading state of the newer one, and clearing a field left an older request free to land. | `app.js` |
| F2 | Medium | Every visit contacted jsDelivr and Google Fonts, exposing the visitor's IP address, although identical files were already bundled. It also added up to 1.2 s before the app started. | 6 third-party requests observed |
| F3 | Medium | No request timeout: a stalled server left the page loading forever. | `api.js` |
| F4 | Medium | Losing the WebGL context left a frozen or blank viewer with no message. | `heart-scene.js` |
| F5 | Low | Tabs had no arrow-key support, and the mobile toolbar was cut off. | Reproduced |

### Second pass

After the first round of fixes, an independent review of the changed code found these. All are fixed and, except R7 and the phone part of R6, each has
a browser test. The test for R1 was checked by putting the bug back and confirming that it fails.

| # | Severity | Finding |
|---|---|---|
| R1 | High | An answer to the previous inputs that arrived during the 300 ms typing pause was still shown as current (explorer and landing page). |
| R2 | High | The landing page's example is exactly a patient whose RCA estimate is unreliable, and the page did not show that warning. |
| R3 | Medium | After a what-if, the landing page showed two different estimates for the same artery. |
| R4 | Medium | An edited example kept the label "Patient #…", so the new estimate read as that patient's. |
| R5 | Medium | A cut-off or non-JSON answer could leave the previous patient's numbers unmarked. |
| R6 | Medium | The out-of-date marking was missing in full-screen 3D, on phones and in the Threshold tab. |
| R7 | Low | The 3D tooltip kept the old percentage after a new estimate, and start-up error messages stayed after recovery. |
| R8 | Medium | The start-up example replaced values typed while the page was loading, and the form looked empty although default values were in use. |
| R9 | Low | Keyboard focus was lost when a panel was redrawn. |

### Engineering

| # | Severity | Finding | Evidence |
|---|---|---|---|
| E1 | Medium | Transitive dependencies were unpinned: a fresh install already resolves a newer Starlette than the one tested. | Clean install |
| E2 | Medium | Test tools were installed in the production image, and the base image floated on `python:3.13-slim` although the models need exact versions. | `Dockerfile` |
| E3 | Medium | Tests only passed from the repository root; plain `pytest` imported another package named `backend`. | Reproduced |
| E4 | Medium | No frontend tests, no linting, no dependency audit, and nothing checking that artifacts still match the published numbers. | `ci.yml` |
| E5 | Low | The README linked to a video file that is git-ignored and omitted two endpoints. | `README.md` |

## Final audit of the redesign

Found after the December redesign, by measuring the live pages and by watching the recorded demo. All fixed.

| # | Severity | Finding | Fix |
|---|---|---|---|
| V1 | High | Without a graphics card the redesigned explorer drew about 1 frame per second, even with the 3D heart switched off. | Automatic light mode (`js/ui/lite.js`): about 11 frames per second. Browser test. |
| V2 | Medium | Changing between opposite camera views flew the camera through the heart. | The camera travels round it; the closest approach over all 15 pairs of views is about 3 heart radii. |
| V3 | Medium | The view buttons kept showing the old view after an artery was selected. | They follow the camera. Browser test. |
| V4 | Medium | Some landing-page text was too faint over the bright heart, mostly in the closing section and on phones. | Darker stage and a dark pool behind the text; re-measured. |
| V5 | Low | The landing page was wider than the screen at every size tested. | Clipped at the page's main area. Browser test at three widths. |
| V6 | Low | The skeleton stayed on after leaving the chest view, and the circumflex close-up was cropped on low, wide screens. | It leaves with the view, unless switched on by hand; the close-up shows the whole heart. |
| V7 | Medium | On phones the landing page's safety note was squeezed into a narrow column of seven lines. | It uses the full width. Browser test. |
| V8 | Low | The README's contrast and rendering-cost figures were older than the redesign. | Measured again and restated. |
| V9 | Low | On phones the number in a summary chip ran into the chip's edge. | More room for the number. Browser test. |

## What remains open

These cannot be fixed in code, or need a decision from the project owner.

| Item | Why it is open |
|---|---|
| **Not clinically validated** | 303 patients from one centre. "Production grade" here describes the software; clinical use would need external validation and regulatory assessment. |
| **Weak subgroups (C9)** | Disclosed and warned about, not solved. Improving them needs more data; tuning on these 242 patients again would mostly fit noise. |
| **v1.1 thresholds have no unbiased test** | The holdout is already used. New patients are needed. |
| **Hyperparameters not nested (S1), holdout seen in exploration (S3)** | Facts about how the study was run; now disclosed. |
| **Missing measurements** | All inputs are required, because the training data had no missing values to learn from. |
| **No sign-in** | The service is open to anyone who can reach it. Put it behind an authenticating proxy for anything but a public demo. |
| **Old wording and video** | Notebook 7 still says "rule-out safety" (kept as executed), and the demo video linked in the documentation shows the interface before this audit; a new recording is made with `docs/record_demo.py`. |
| **No licence file** | The repository does not say how others may use it. Choosing a licence is the owner's decision. |
| **`Obesity` can contradict BMI** | Accepted with a warning, as in the source data (1 of 303 rows does this). The bundled page always derives it. |
