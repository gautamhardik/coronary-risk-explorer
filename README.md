<p align="center">
  <img src="docs/img/readme/banner.jpg" alt="Coronaut: calibrated, explained estimates of coronary artery disease, artery by artery" width="100%">
</p>

<h1 align="center">See coronary risk, artery by artery</h1>

<p align="center">
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776ab?style=flat-square&logo=python&logoColor=white&labelColor=12141f">
  <img alt="FastAPI 0.136" src="https://img.shields.io/badge/FastAPI-0.136-009688?style=flat-square&logo=fastapi&logoColor=white&labelColor=12141f">
  <img alt="scikit-learn 1.7" src="https://img.shields.io/badge/scikit--learn-1.7-f7931e?style=flat-square&logo=scikitlearn&logoColor=white&labelColor=12141f">
  <img alt="XGBoost 3.2" src="https://img.shields.io/badge/XGBoost-3.2-d3455b?style=flat-square&logo=xgboost&logoColor=white&labelColor=12141f">
  <img alt="Three.js 0.170" src="https://img.shields.io/badge/Three.js-0.170-6e5aff?style=flat-square&logo=threedotjs&logoColor=white&labelColor=12141f">
  <img alt="GSAP 3.15" src="https://img.shields.io/badge/GSAP-3.15-0ae448?style=flat-square&logo=greensock&logoColor=white&labelColor=12141f">
  <img alt="Docker ready" src="https://img.shields.io/badge/Docker-ready-2496ed?style=flat-square&logo=docker&logoColor=white&labelColor=12141f">
</p>

<p align="center">
  <a href="#quick-start"><b>Quick start</b></a> ·
  <a href="#see-it-in-action"><b>See it</b></a> ·
  <a href="#how-it-works"><b>How it works</b></a> ·
  <a href="#results"><b>Results</b></a> ·
  <a href="#the-web-app"><b>Web app</b></a> ·
  <a href="#api"><b>API</b></a> ·
  <a href="#limitations"><b>Limitations</b></a> ·
  <a href="docs/Project_Documentation.pdf"><b>Documentation (PDF)</b></a>
</p>

Coronaut turns **54 routine measurements** (symptoms, history, ECG, echocardiography and blood tests) into four
calibrated estimates: **overall coronary artery disease**, and narrowing of at least 50% in each major artery, the **LAD**, **LCX** and **RCA**.
It paints them onto a real 3D heart and shows which measurements drove each one.

> [!IMPORTANT]
> **For decision support and education only.** Not a medical device, and not a substitute for clinical assessment or diagnostic imaging.
> The models learned from 303 patients at one centre and have not been validated anywhere else.

## See it in action

<table>
  <tr>
    <td width="50%"><img src="docs/img/readme/assemble.webp" alt="Points of light assemble into a 3D heart with coloured arteries" width="100%"></td>
    <td width="50%"><img src="docs/img/readme/explore.webp" alt="The 3D heart turns, moves closer and appears inside the rib cage" width="100%"></td>
  </tr>
  <tr>
    <td><b>Real anatomy.</b> Heart, arteries and skeleton come from the BodyParts3D atlas, and each artery takes the colour of its own estimate.</td>
    <td><b>Look from anywhere.</b> Turn it, move in on one artery, or see it in its true place inside the chest.</td>
  </tr>
  <tr>
    <td><img src="docs/img/readme/whatif.webp" alt="Changing the ejection fraction moves the overall estimate from 95% to 81%; changing the chest pain type then moves it to 7%" width="100%"></td>
    <td><img src="docs/img/readme/why.webp" alt="A bar chart of the measurements that raised and lowered the LAD estimate" width="100%"></td>
  </tr>
  <tr>
    <td><b>Ask “what if?”</b> Change a value and the real models answer live.</td>
    <td><b>See why.</b> Exact SHAP explanations show what raised or lowered each estimate.</td>
  </tr>
</table>

<sub>The clips show real model output for an example patient from the training data, so the estimates look more certain than they would for a new patient.
A “what if” shows how the model responds, not what a treatment would do.</sub>



https://github.com/user-attachments/assets/ef7a521d-2ec0-43a6-806b-19eea9332894




## Quick start

You need **Python 3.13** (built with 3.13.9; the saved models depend on the pinned versions). From the repository root:

```bash
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --port 8000
```

Or with Docker:

```bash
docker build -t coronaut .
docker run -p 8000:8000 coronaut
```

| Open | To see |
|---|---|
| http://localhost:8000 | The scroll story: anatomy, method, explanations and evidence |
| http://localhost:8000/app.html | The explorer: 3D heart, patient inputs, results, thresholds and explanations |
| http://localhost:8000/docs | Interactive API documentation |

There is nothing to build, and the two app pages load nothing from other sites, so they also work offline.

## How it works

```mermaid
flowchart LR
    A["<b>54 measurements</b><br/>symptoms · history · ECG<br/>echo · blood tests"] --> B["<b>Checks</b><br/>impossible values rejected<br/>unusual values flagged"]
    B --> C["<b>4 frozen models</b><br/>XGBoost: overall CAD<br/>Random Forest:<br/>LAD, LCX, RCA"]
    C --> D["<b>Calibration</b><br/>Platt scaling"]
    C --> E["<b>Exact SHAP</b><br/>one share per measurement"]
    D --> F["<b>Web app</b><br/>3D heart · thresholds<br/>explanations · warnings"]
    E --> F
```

| | What makes it trustworthy |
|---|---|
| **Tested once** | 61 patients were set aside and scored a single time. No model, feature, setting or threshold was chosen on them. |
| **Calibrated** | Estimates were rescaled so that, across the development patients, they broadly match how often disease was found. |
| **Explained exactly** | Every explanation must add up to the model's own output. If it does not, the service returns an error instead. |
| **Open about its limits** | It warns when an input is unusual, when estimates disagree, and when a patient belongs to a group it ranks poorly. |
| **Checked automatically** | The two tables below marked *checked* are compared with the shipped models by [`tools/verify_artifacts.py`](tools/verify_artifacts.py). |

<details>
<summary><b>What the probabilities mean, and what they do not</b></summary>

**What the number is:**
- A calibrated estimate of the probability of **≥ 50% angiographic stenosis** (for `Cath`: CAD in any vessel).
- It applies to patients like this **single-centre cohort referred for angiography** (CAD prevalence 71%).
- The observed stenosis rate within each 20% probability band is published by `/probability-bands` (development nested CV).

**What the number is not:**
- A population risk score.
- A measure of *how narrowed* a vessel is, or *where* in the vessel narrowing occurs.

**Consistency across targets:** the four models are trained independently. The API flags any case where a vessel estimate exceeds the overall CAD estimate.

</details>

<details>
<summary><b>How the explanations are calculated</b></summary>

- **Method:** exact `shap.TreeExplainer` attributions, aggregated from transformed columns back to each of the 54 clinical inputs.
- **What each attribution includes:** the patient's raw value, its clinical domain, and a unit-free relative contribution (% of that target's total |SHAP|).
- **What they add up to:** the model output *before* calibration. Calibration rescales that output monotonically, so directions are unchanged, but the attributions do not sum to the calibrated percentage. A request whose attributions fail this sum check returns an error instead of a wrong explanation.
- **Units:** native values are log-odds for `Cath` (XGBoost) and probability for the vessel Random Forests.
- **Interpretation:** attributions describe model associations, not causes.
- **Global importance** per target is served by `/global-importance`.

</details>

<details>
<summary><b>Validation design in detail</b></summary>

- **Split:** 242 development / 61 holdout patients, stratified on `Cath`. The models were evaluated on the holdout **once**, in Notebook 6. No model, feature, hyperparameter or threshold decision used it. One caveat: the exploratory plots and correlations in Notebook 1 were made on all 303 patients before the split, so the holdout was not strictly unseen by the authors.
- **Development CV:** target-specific repeated stratified 5-fold CV (5×5), with preprocessing fitted inside folds. Tuning used nested CV. The model-family shortlist was chosen on the same folds, so development estimates for the champions are mildly optimistic.
- **After the holdout (Notebook 7):** everything is development-only nested CV. Monotone Platt calibration leaves ROC-AUC/AP unchanged, so the holdout discrimination estimates still apply to the served v1.1 models. Threshold-dependent v1.1 metrics are development estimates; an unbiased test of them needs new data. "Nested" there covers calibration and thresholds: the champions' hyperparameters had been tuned on all 242 patients, so these figures are mildly optimistic. The fully nested ROC-AUCs from Notebook 5 are 0.927 / 0.856 / 0.750 / 0.703.

</details>

## Results

<p align="center">
  <img src="docs/img/readme/results.png" alt="Holdout ROC-AUC with 95% intervals: overall CAD 0.85 (0.74 to 0.94), LAD 0.79 (0.67 to 0.90), LCX 0.73 (0.59 to 0.85), RCA 0.70 (0.56 to 0.83)" width="88%">
</p>

ROC-AUC is the chance that a patient with disease is ranked above one without it: 0.5 is a coin toss, 1.0 is perfect.
ROC-AUC fell from development to holdout by 0.07 for Cath and 0.06 for LAD, and by 0.02 or less for LCX and RCA. These falls are within the holdout intervals, but the holdout values are the ones to quote.

> [!WARNING]
> **Not for ruling out disease.** Even at 0.90 sensitivity, the development NPV for overall CAD is 0.76: about 1 in 4 patients below the threshold had CAD.
>
> **Not equally good for everyone.** From age 60 the RCA estimate ranks little better than chance (ROC-AUC 0.56), and the LAD estimate is clearly weaker for patients with diabetes. The app says so beside the result.

<details>
<summary><b>All holdout metrics</b> (61 patients, scored once) · <i>checked</i></summary>

### Frozen v1 models — one-time holdout (N = 61, threshold 0.50 on uncalibrated output)
Bootstrap 95% CIs (2,000 stratified resamples) were added as a declared post-hoc description of the same predictions.
PR-AUC is average precision, the same definition used in development CV.

| Metric | Cath | LAD | LCX | RCA |
|---|---|---|---|---|
| ROC-AUC | 0.854 [0.74–0.94] | 0.794 [0.67–0.90] | 0.730 [0.59–0.85] | 0.701 [0.56–0.83] |
| PR-AUC (AP) | 0.932 [0.88–0.98] | 0.827 [0.73–0.92] | 0.626 [0.51–0.81] | 0.513 [0.38–0.70] |
| Sensitivity | 0.954 [0.88–1.00] | 0.853 [0.73–0.97] | 0.346 [0.19–0.54] | 0.100 [0.00–0.25] |
| Specificity | 0.500 [0.28–0.72] | 0.593 [0.41–0.78] | 0.914 [0.83–1.00] | 0.951 [0.88–1.00] |
| PPV | 0.820 [0.76–0.89] | 0.725 [0.64–0.83] | 0.750 [0.50–1.00] | 0.500 [0.00–1.00] |
| NPV | 0.818 [0.60–1.00] | 0.762 [0.61–0.93] | 0.653 [0.59–0.73] | 0.684 [0.66–0.73] |
| F1 | 0.882 [0.83–0.93] | 0.784 [0.70–0.87] | 0.474 [0.27–0.65] | 0.167 [0.00–0.39] |
| Balanced Accuracy | 0.727 [0.62–0.85] | 0.723 [0.61–0.83] | 0.630 [0.53–0.74] | 0.526 [0.46–0.61] |
| MCC | 0.538 [0.30–0.76] | 0.466 [0.26–0.68] | 0.324 [0.08–0.54] | 0.097 [-0.16–0.36] |
| Accuracy | 0.820 [0.74–0.90] | 0.738 [0.64–0.84] | 0.672 [0.57–0.77] | 0.672 [0.61–0.74] |
| Brier | 0.139 [0.09–0.19] | 0.185 [0.15–0.22] | 0.215 [0.19–0.24] | 0.206 [0.19–0.22] |

Note that at the 0.50 threshold RCA classification is not distinguishable from chance (MCC CI includes 0), even though its ranking (ROC-AUC) is.

</details>

<details>
<summary><b>Performance by sex, age and diabetes</b> · <i>checked</i></summary>

### Does it work equally well for everyone? (development, out-of-fold ROC-AUC)

| Group | Cath | LAD | LCX | RCA |
|---|---|---|---|---|
| Sex: male (n = 140) | 0.90 [0.83–0.95] | 0.85 [0.79–0.92] | 0.77 [0.70–0.85] | 0.69 [0.62–0.79] |
| Sex: female (n = 102) | 0.96 [0.92–0.99] | 0.84 [0.76–0.92] | 0.68 [0.57–0.79] | 0.74 [0.65–0.85] |
| Age: under 60 (n = 135) | 0.92 [0.88–0.96] | 0.88 [0.81–0.94] | 0.73 [0.64–0.83] | 0.73 [0.64–0.84] |
| Age: 60 and over (n = 107) | 0.88 [0.76–0.97] | 0.72 [0.61–0.83] | 0.64 [0.55–0.76] | 0.56 [0.46–0.68] |
| Diabetes: no (n = 165) | 0.91 [0.88–0.96] | 0.89 [0.85–0.94] | 0.75 [0.68–0.83] | 0.70 [0.62–0.79] |
| Diabetes: yes (n = 77) | 0.94 [0.88–0.99] | 0.70 [0.58–0.83] | 0.66 [0.56–0.79] | 0.65 [0.54–0.78] |

It does not. **For patients aged 60 and over the RCA estimate ranks little better than chance**, and LAD ranking is clearly weaker for patients with diabetes than without. At the default thresholds specificity also drops in both groups (RCA, 60 and over: 0.20), so most of these patients are flagged. The API returns a `reliability_warnings` entry, shown beside the result, when the interval for the patient's group reaches 0.5 (RCA from age 60) or lies entirely below the other group's (LAD with diabetes). These two rules were written after seeing the table, so they describe these data rather than test a prediction. Source: `ml/subgroup_eval.py`; 95% bootstrap intervals.

</details>

<details>
<summary><b>The served models: calibration and thresholds</b></summary>

### Served v1.1 — calibration + pre-declared operating thresholds (development nested CV, 5×5)
Operating-threshold rules were declared before running: for **Cath**, the highest threshold keeping sensitivity ≥ 0.90; for the **vessels**, Youden's J.

| Metric (development nested CV) | Cath v1 → v1.1 | LAD v1 → v1.1 | LCX v1 → v1.1 | RCA v1 → v1.1 |
|---|---|---|---|---|
| ROC-AUC | 0.928 → 0.928 | 0.856 → 0.856 | 0.745 → 0.745 | 0.721 → 0.721 |
| Brier | 0.096 → 0.096 | 0.162 → 0.151 | 0.204 → 0.199 | 0.214 → 0.207 |
| Calibration slope (ideal 1) | 1.208 → 0.967 | 1.894 → 0.950 | 1.855 → 0.961 | 2.273 → 1.026 |
| Sensitivity | 0.924 → 0.904 | 0.878 → 0.818 | 0.342 → 0.701 | 0.202 → 0.698 |
| Specificity | 0.696 → 0.739 | 0.673 → 0.731 | 0.907 → 0.643 | 0.953 → 0.592 |
| Balanced accuracy | 0.810 → 0.822 | 0.775 → 0.775 | 0.625 → 0.672 | 0.577 → 0.645 |
| MCC | 0.644 → 0.648 | 0.569 → 0.551 | 0.310 → 0.335 | 0.243 → 0.283 |
| F1 | 0.903 → 0.900 | 0.835 → 0.816 | 0.459 → 0.617 | 0.316 → 0.597 |
| Operating threshold (calibrated) | 0.50 → 0.562 | 0.50 → 0.549 | 0.50 → 0.374 | 0.50 → 0.372 |

<p align="center">
  <img src="artifacts/figures/notebook7/reliability_v1_vs_v1_1.png" alt="Reliability before and after Platt calibration" width="85%">
  <br>
  <em>Figure: Calibration curves before (v1) and after (v1.1) Platt scaling across development folds.</em>
</p>

</details>

<details>
<summary><b>Choosing the operating point</b></summary>

### Choosing the operating point (Notebook 8, development nested CV)
A threshold cannot improve discrimination; it only moves along the same curve. The dashboard therefore lets the user choose the trade-off. The presets below are pre-declared rules applied to the mean development curve. The served v1.1 default sits between them.

| Target | Catch more (sensitivity ≥ 0.90) | Default v1.1 | Balanced (Youden) | Fewer false alarms (specificity ≥ 0.90) |
|---|---|---|---|---|
| Cath | 0.56: sens 0.90 / spec 0.76 | 0.56: 0.90 / 0.76 | 0.74: 0.85 / 0.88 | 0.81: 0.80 / 0.91 |
| LAD | 0.43: 0.90 / 0.64 | 0.55: 0.84 / 0.73 | 0.55: 0.84 / 0.74 | 0.81: 0.51 / 0.91 |
| LCX | 0.22: 0.91 / 0.36 | 0.37: 0.72 / 0.63 | 0.35: 0.77 / 0.59 | 0.59: 0.33 / 0.91 |
| RCA | 0.25: 0.91 / 0.33 | 0.37: 0.70 / 0.61 | 0.39: 0.67 / 0.65 | 0.56: 0.29 / 0.91 |

Notebook 8 reproduces the v1.1 fold AUCs of Notebook 7 exactly before computing the curves. The full curves (with PPV, NPV and the range across repeats) are in `artifacts/deployment/operating_curves.json`.

</details>

<details>
<summary><b>Could better models help?</b> About 30 candidates, ensembles and a pretrained transformer</summary>

### How much better can the models get? (development nested CV, ~30 candidates × 10 procedures)
All selection, weighting and calibration happens inside the inner loop. The comparison is paired on 25 identical outer folds, using the Nadeau–Bengio corrected t-test.

| Target | Shipped ROC-AUC | Best procedure | ROC-AUC | Δ | p (corrected) | Folds better |
|---|---|---|---|---|---|---|
| Cath | 0.928 | S4_all_mean | 0.941 | +0.013 | 0.19 | 18/25 |
| LAD | 0.856 | S4_all_mean | 0.864 | +0.008 | 0.35 | 18/25 |
| LCX | 0.745 | S6_greedy_ensemble | 0.760 | +0.015 | 0.36 | 16/25 |
| RCA | 0.721 | S4_all_mean | 0.738 | +0.017 | 0.30 | 18/25 |

Averaging many models adds about 0.01–0.02 ROC-AUC. That is consistent in direction but not statistically significant, and such ensembles cannot be explained exactly in real time. With 242 development patients, data rather than modelling is the binding constraint.

The pre-declared switch rule (gain above one corrected SE, Brier not worse) *was* met by an ensemble for Cath, LCX and RCA. The champions were kept anyway: none of the gains is significant, the ensembles would lose exact explanations, and they have no holdout estimate (Notebook 7, section 3). Full tables are in `artifacts/dev_search/`.

**Deep learning check (TabPFN v2, a pretrained tabular transformer).** It was run on the same 25 development folds, with default settings and no tuning. The script is `ml/tabpfn_eval.py`; results are in `artifacts/dev_search/tabpfn_v2_fold_results.csv`. A small MLP was already in the search above and did worse than logistic regression.

| Target | Champion | TabPFN | TabPFN + DF | Mean(champion, TabPFN + DF) | Best p (corrected) |
|---|---|---|---|---|---|
| Cath | 0.928 | 0.943 | 0.943 | 0.941 | 0.08 |
| LAD | 0.856 | 0.864 | 0.864 | 0.866 | 0.22 |
| LCX | 0.745 | 0.732 | 0.734 | 0.748 | 0.86 |
| RCA | 0.721 | 0.719 | 0.735 | 0.733 | 0.47 |

TabPFN is no better than averaging all the classical models: none of the differences is significant, and it is worse for LCX. It is therefore not deployed.

</details>

## The web app

<p align="center">
  <img src="docs/img/explorer.jpg" alt="The explorer: patient inputs on the left, the 3D heart in the middle, results on the right" width="100%">
</p>

| The scroll story | Light theme |
| :---: | :---: |
| <img src="docs/img/readme/landing.jpg" alt="Landing page with a beating 3D heart, an ECG trace and an example patient" width="100%"> | <img src="docs/img/readme/light.jpg" alt="The explorer in its light theme" width="100%"> |
| **One artery in focus** | **Inside the chest** |
| <img src="docs/img/focus_lad.jpg" alt="The LAD selected, with the other arteries dimmed" width="100%"> | <img src="docs/img/chest.jpg" alt="The heart in place behind the ribs and sternum" width="100%"> |

<p align="center">
  <img src="docs/img/readme/phone.jpg" alt="The landing page, the 3D viewer and the results on a phone" width="78%">
</p>

- **Live results.** Edit any of the inputs and see how many points each estimate moved.
- **Your threshold.** Trade missed disease against false alarms with presets or a slider.
- **Considerate.** Text contrast was checked against WCAG AA, every animation has a still equivalent, and computers without a graphics card get a lighter version automatically.
- **Private.** Patient values are never written to the logs, and the app pages contact no third party.

| Key | Action | Key | Action |
|:---:|---|:---:|---|
| <kbd>1</kbd> – <kbd>4</kbd> | Select CAD, LAD, LCX or RCA | <kbd>/</kbd> | Find a measurement |
| <kbd>V</kbd> | Next camera view | <kbd>S</kbd> | Heartbeat sound |
| <kbd>F</kbd> | Full-screen 3D | <kbd>Esc</kbd> | Clear the selection |
| <kbd>?</kbd> | Show all shortcuts | | |

<details>
<summary><b>The landing page, piece by piece</b></summary>

**Landing page** (`/`): a scroll story around the same 3D heart, built with GSAP ScrollTrigger.
- **Hero:** an ECG trace and heartbeat running at the example patient's pulse rate, and a readout of that patient's estimates. A **Try it** control changes chest pain type and ejection fraction and re-runs the real model live, recolouring the heart and updating the explanation.
- **Anatomy (scroll-scrubbed):** each third of the section traces one artery from its ostium outwards, turns the heart towards it and dims the others. The animation follows the scrollbar, so scrolling back reverses it. Each card shows the artery's course, territory, example estimate and holdout ROC-AUC.
- **Method and explanations:** the method timeline, and the example patient's real SHAP explanation.
- **Evidence:** the overall CAD ROC-AUC, and one confidence-interval chart placing all four models on a shared 0.5–1.0 scale.
- **Hand-off:** "Open the explorer" morphs the heart stage into the explorer's viewer, using cross-document view transitions (Chrome and Edge; other browsers navigate normally).
- **Ambient 3D and effects (decoration only):** behind the heart, the same WebGL canvas draws a slowly flowing colour field, about 1,300 drifting cell-like particles, three thin orbit rings and a ring that spreads on every beat (`frontend/js/scene/ambient.js`, own shaders, no post-processing library). Headings rise word by word, cards lean towards the pointer and light up along their edge, a ring trails the pointer, and clicking empty space gives the heart an extra beat. None of this encodes data. The stage steps its own quality down on slow machines, and with reduced motion the page is still.
- **Data:** every estimate and metric on the page comes from the API; only the cohort and feature counts are written in the page.

</details>

<details>
<summary><b>The 3D view: anatomy, colour, interaction and effects</b></summary>

**3D view** (Three.js / WebGL, runs on integrated graphics):
- **Real anatomy:** the heart, great vessels and coronary arteries are meshes from **BodyParts3D**, a whole-body anatomical database based on the FMA ontology. Each model target maps to its own mesh group:
  - **LAD:** anterior interventricular branch, with its diagonal, conus and right anterior branches;
  - **LCX:** circumflex branch;
  - **RCA:** trunk, anterior/posterior ventricular and marginal branches, and the posterior interventricular branch.
- **Reconstructed muscle surface:** BodyParts3D models the ventricles only as blood cavities. The outer muscle surface was therefore reconstructed by growing each cavity by the local wall thickness, measured from how far the coronary arteries lie from it (typical 9 mm left-ventricle / 4.5 mm right-ventricle values elsewhere). The arteries end up a median 0.9 mm from the reconstructed surface.
- **Chest view:** loads the real ribs, costal cartilages, sternum and thoracic spine (`thorax.glb`, loaded only when needed), with the heart in its true position.
- **Fallback:** if the model files are missing, the viewer uses the procedural schematic heart.
- Each vessel system is coloured by its **calibrated** probability on one fixed 0–100% scale, with a numeric legend.
  - The whole system shares one colour, because the model predicts stenosis *somewhere in the vessel*, not a lesion location.
  - The left main and great vessels stay grey ("not modelled").
- **Interaction:**
  - rotate, zoom and pan;
  - camera presets (anterior, left lateral, inferior, RAO, posterior, and a chest view with the real skeleton, which goes away again when you leave that view);
  - hover and click to select a vessel system;
  - optional labels and a heartbeat synchronised to the entered pulse rate.
- **Effects** (custom shaders; no post-processing passes):
  - **Blood flow:** pulses travel from each ostium outwards, one per heartbeat.
  - **Risk glow:** arteries glow and gain a halo in proportion to their calibrated probability, so low estimates stay matte.
  - **Prediction wave:** a ring of light sweeps each artery whenever a new prediction arrives.
  - **Muscle surface:** soft sheen and a warm edge light.
- **Focus mode:** selecting an artery turns the camera to it and moves in, dims the other arteries, and expands its label with the territory it supplies. Double-clicking empty space clears the selection.
- **Full-screen 3D:** press **F**, or use the toolbar button, to hide the side panels.
- **Keyboard:** **1–4** select a target, **V** cycles views, **/** finds a measurement, **S** toggles the heartbeat sound, **Esc** clears, **?** lists the shortcuts.
- Colours ease to their new values whenever a prediction changes.
- The ramp's OKLab lightness decreases monotonically, so order survives colour-vision deficiency. Every vessel carries a dark outline so pale (low-probability) vessels stay visible.

</details>

<details>
<summary><b>The dashboard: inputs, results, thresholds and evidence</b></summary>

**Dashboard:**
- **Patient inputs:** grouped inputs with units. BMI and obesity are derived, and chest-pain classes use a single control. Example patients come from the development cohort, with outcomes never shown. The models were trained on them, so their estimates look more certain than those for a new patient; the page says so. Predictions update live, with validation messages next to each field.
- **Navigation:** the inputs panel has a search box and section chips, which show counts of findings present or out of range. One section is open at a time. The results panel pins a summary strip (CAD · LAD · LCX · RCA, with flagged estimates ringed) above its tabs: Results / Threshold / Explain / Evidence.
- **Heartbeat sound:** the speaker button (or **S**) plays a synthesised "lub-dub" in time with the 3D heart at the patient's pulse rate, on both pages. It is off by default and remembered per browser; in the explorer, turning it on also starts the heartbeat animation.
- **What-if feedback:** after a manual edit, each summary chip shows how many points its estimate moved (for example ▼ 14). Loading an example or resetting clears these.
- **Out-of-date results:** when an input is missing or rejected, or the service does not answer, the previous estimates are greyed out and labelled as belonging to the earlier inputs until a new estimate arrives.
- **Results:** the overall CAD estimate, the vessel estimates with operating-threshold markers, the model discrimination per vessel, a Cath/vessel consistency warning, and warnings for out-of-range inputs, findings the models have rarely seen, and patient groups for which an estimate ranked poorly.
- **Threshold:** presets, a slider and a sensitivity/specificity chart marking the current patient. It shows development sensitivity, specificity, PPV and NPV at the chosen threshold, and the flags update live. Only the flag changes: probabilities, 3D colours and explanations do not depend on the threshold. Choices are remembered per browser, and the Results tab says when a custom threshold is in use and offers a reset.
- **Explain:** hovering a measurement highlights its input field (or its section chip when that section is closed). The tab shows a diverging SHAP chart (raises vs lowers), contribution by clinical domain, and a sortable physiological breakdown. The breakdown shows each measurement's value, typical adult range and share of the attribution.
- **Model evidence:** holdout metrics with 95% CIs, development metrics for the served v1.1, performance by subgroup, observed stenosis rate per colour band, and global feature importance.
- A clinical-safety disclaimer is always visible, and the canvas states that it shows model output on reference anatomy, not an image of the patient.

</details>

<details>
<summary><b>Performance, accessibility and motion</b></summary>

**Requirements:**
- **Libraries:** Three.js 0.170, GSAP 3.15 and the Geist and Instrument Serif fonts are bundled in `frontend/vendor/` (about 1.4 MB; sources and licences in `frontend/vendor/README.md`). The pages contact no other host, so opening the app tells no third party about it, and it works offline. A test pins the files by hash.
- Scoring runs single-threaded (`n_jobs=1`, set at load time in `backend/app/model_registry.py`): a worker pool per one-patient request cost about 1–3 s, and a prediction with SHAP now takes about 60 ms. The fitted models and their outputs are unchanged.

**Performance and accessibility checks:**
- **Rendering speed:** with every effect on and the frame limit off, integrated Intel Arc graphics drew the landing page at 258 and the explorer at 478 frames per second (1440×900 at 2× pixel density, December 2026); 60 are needed.
- **Without a graphics card** (remote desktop, virtual machine, old laptop) both pages switch to a light mode by themselves: no looping decoration, blur or glass, and the 3D heart idles between movements. The explorer then reached about 11 frames per second in software rendering, against 1 with the effects on. `?effects=full` or `?effects=lite` in the address overrides the choice.
- **Contrast:** measured on screenshots of both pages, both explorer themes and the phone layout of the landing page: the typical contrast of every text block meets WCAG AA. On the landing page a passing light can briefly lower it behind single letters.
- **Reduced motion:** every animation has a static equivalent.

**Motion (GSAP and CSS):** the panels slide in on load, a light travels round the edge of the 3D stage, a few particles drift around the heart, and meters grow and threshold markers glide to their new positions. Reds stay reserved for risk; controls use violet. Numbers are never animated, so no probability appears that the model did not produce. Motion is skipped when the OS asks for reduced motion, when the page is hidden, or when GSAP cannot load; the dashboard then works exactly the same without animation.

</details>

<details>
<summary><b>Extending it, and rebuilding the anatomy</b></summary>

**Extending it:**
- **New vessel system:** in `tools/build_anatomy.py`, add a group of FMA concepts; the viewer picks up any `vessel_<TARGET>` mesh automatically.
- **Camera views:** data in `frontend/js/config/anatomy.js`.
- **Input fields:** data in `frontend/js/config/features.js`.

**Rebuilding the anatomy:** run the command below. It downloads only the needed parts (about 7 MB, using range requests into the official archive) and rebuilds both `.glb` files in about 3 minutes. It needs `scipy` and `scikit-image`.

```bash
python tools/build_anatomy.py
```

**Anatomy licence:** "BodyParts3D, © The Database Center for Life Science, licensed under CC Attribution 4.0 International", per the archive's licence page (updated 2025-02-27).
- The meshes here are cropped, simplified, regrouped and recoloured.
- The ventricular surface is reconstructed as described above.
- Older OBJ file headers still cite CC BY-SA 2.1 Japan.
- The credit appears in the page footer and inside the `.glb` metadata.

</details>

## API

Score an example patient while the service is running:

```python
import json
from urllib.request import Request, urlopen

URL = "http://localhost:8000"
patient = json.load(urlopen(f"{URL}/example-patients"))["patients"][2]["features"]
request = Request(f"{URL}/predict", json.dumps(patient).encode(), {"Content-Type": "application/json"})
result = json.load(urlopen(request))

print(result["overall_cad"]["probability"])                      # 0.9486
print(result["vessels"]["LAD"]["probability"])                   # 0.9823
print(result["consistency"]["message"])                          # The LAD estimate (98%) exceeds ...
top = result["explanations"]["LAD"]["features_increasing_prediction"][0]
print(top["feature"], top["relative_contribution_pct"])          # Typical Chest Pain 17.11
```

| Endpoint | Returns |
|---|---|
| `GET /health` | Service and model status (`503` until the models are loaded); also answers `HEAD` |
| `GET /model-info` | Frozen v1 manifest (holdout metrics, artifact hashes) + v1.1 post-processing |
| `POST /predict` | Calibrated probabilities, operating-threshold flags, consistency check, per-feature SHAP explanations, input and reliability warnings |
| `GET /example-patients` | Five training patients without outcomes, for the demo |
| `GET /performance` | Holdout metrics with CIs, development metrics, subgroups and probability bands |
| `GET /global-importance` | Share of total mean \|SHAP\| per clinical feature and target |
| `GET /probability-bands` | Observed stenosis rate per calibrated-probability band |
| `GET /operating-curves` | Development sensitivity/specificity/PPV/NPV at every threshold, plus pre-declared presets |

<details>
<summary><b>Input rules and contract version</b></summary>

**Contract 1.2.0** (the models are still v1.1.0):
- each result has a boolean `flagged`, and `prediction` reads `Not flagged` where it used to read `Normal`, because an estimate below the threshold is not a normal finding;
- `reliability_warnings` and, per explanation, `explains` were added;
- validation errors no longer repeat the submitted values.

**Input rules:**
- BMI and Obesity are derived from weight and height when omitted.
- These are rejected:
  - physiologically impossible combinations (e.g. more than one chest-pain class, both current and ex-smoker, Lymph + Neut > 100);
  - non-integer discrete codes;
  - target columns.
- Values outside the development cohort's range, and findings that fewer than 10 development patients had, are accepted with a warning.

</details>

## Running it for real

The container runs as a non-root user, needs no write access, and reports its health at `/health`. There is **no sign-in**: for anything beyond a public demo, put it behind a proxy that authenticates users.

<details>
<summary><b>Container and configuration</b></summary>

**Container:** `Dockerfile` builds a `python:3.13.9-slim-bookworm` image from the hash-checked lock file, with only the runtime files (models, deployment artifacts, frontend). The patient dataset is not in the image. The container needs no write access or capabilities: `docker run -p 8000:8000 --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges coronaut`. It runs as a non-root user with 2 uvicorn workers (`WEB_CONCURRENCY`) and has a health check on `/health`.

**Configuration (environment variables; an invalid value stops the service at startup):**

| Variable | Default | Meaning |
|---|---|---|
| `CRE_ALLOWED_ORIGINS` | empty | Comma-separated browser origins allowed to call the API cross-site. Empty means same-origin only, which is all the bundled frontend needs. |
| `CRE_PREDICT_RATE_PER_MIN` | `120` | `POST /predict` requests per client IP (IPv6: per /64) per minute, per worker (bursts up to a quarter of that). `0` disables the limit. |
| `CRE_MAX_BODY_BYTES` | `65536` | Largest accepted request body; a patient payload is about 2 KB. |
| `CRE_ENABLE_DOCS` | `true` | Serve the interactive API docs at `/docs` and `/redoc`. |
| `CRE_LOG_LEVEL` | `INFO` | Log level. |
| `WEB_CONCURRENCY` | `2` | Worker processes (container only). |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Address of a trusted reverse proxy, so client IPs and HTTPS are read from `X-Forwarded-*` headers (uvicorn setting). |

</details>

<details>
<summary><b>Security, logging, CI and scaling</b></summary>

**Security measures:**
- **Headers:** every response sets `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy` and `Cross-Origin-Opener-Policy`; HTTPS responses add HSTS.
- **Content-Security-Policy:** on every response. The two pages allow only the site's own files and nonce-tagged inline scripts; everything else is locked down. `/docs` and `/redoc` are the exception: they load their viewer from a CDN, so set `CRE_ENABLE_DOCS=false` where that is not acceptable.
- **No authentication:** anyone who can reach the service can use it. For anything but a public demo, put it behind a proxy that signs users in.
- **Inputs:** strict schema (unknown fields such as outcome labels, and `NaN`/`Infinity`, are rejected), a request-size limit, and a per-client rate limit on predictions (`429` with `Retry-After`).
- **Errors:** unexpected failures return a generic message with a request ID; details go only to the server log.
- **Model integrity:** each pipeline's SHA-256 is checked against the v1.1 artifact before it is loaded, on the same bytes. The hash is stored in the same repository, so this catches corruption and mix-ups, not someone who can change both files.

**Logs and tracing:** each request gets an `X-Request-ID` (or keeps a valid one sent by the client), which appears in the access log and in error responses. The access log records method, path, status, duration and request ID only, never request bodies (patient data) or client addresses.

**CI:** `.github/workflows/ci.yml` runs linting, the test suite, the artifact checks, the browser tests and a dependency vulnerability audit on every push and pull request (and weekly), then builds the Docker image and smoke-tests it read-only and without capabilities.

**Scaling notes:** the rate limit is kept in memory per worker, so the effective limit is (workers × limit); for several hosts, enforce it at the reverse proxy. Put TLS in front of the container (a reverse proxy or load balancer) and point its health check at `/health`, which returns `503` until the models are loaded.

</details>

## Working on it

```bash
pip install -r requirements-dev.txt
python -m pytest -q                        # API, models, security
python -m playwright install chromium      # once
python -m pytest e2e -q                    # the app in a real browser
python -m tools.verify_artifacts           # published numbers still match the shipped models
ruff check .
```

<details>
<summary><b>Repository layout</b></summary>

| Path | Purpose |
|---|---|
| `01_Data_Audit_and_EDA.ipynb` | Data audit, schema, leakage & plausibility checks, EDA |
| `02_Preprocessing_and_Validation.ipynb` | Cleaning, 242/61 split (stratified on `Cath`), preprocessing configs, CV design → `preprocessing_config.json` |
| `03_Baseline_Models.ipynb` / `04_Boosting_Models.ipynb` | LR, SVMs, RF, XGBoost, LightGBM under target-stratified 5×5 repeated CV |
| `05_Hyperparameter_Tuning.ipynb` | Nested tuning (outer 5×3, inner 3×2, Optuna) and final model registry |
| `06_Final_Evaluation_and_SHAP.ipynb` | **One-time holdout evaluation** of the frozen v1 models, declared post-hoc CIs, SHAP |
| `07_Development_Only_Improvements.ipynb` | Post-holdout, **development-only**: calibration, operating thresholds, ~30-candidate nested model search |
| `08_Operating_Points.ipynb` | **Development-only** sensitivity/specificity trade-off of the served models at every threshold, with pre-declared presets |
| `ml/dev_search.py` | Library behind Notebook 7 (never loads holdout rows) |
| `backend/` | FastAPI inference service + tests; also serves the web app |
| `frontend/` | Web app, no build step: `index.html` scroll-story landing page, `app.html` 3D explorer + clinical dashboard |
| `frontend/assets/anatomy/` | `heart.glb`, `thorax.glb`: anatomical meshes derived from BodyParts3D (CC BY 4.0) |
| `ml/subgroup_eval.py` | Development-only performance by sex, age and diabetes |
| `e2e/` | Browser tests of the running app (Playwright) |
| `tools/verify_artifacts.py` | Checks that hashes, published holdout metrics, the holdout and subgroup tables below, and the derived example files agree with the shipped models |
| `tools/build_deployment_artifacts.py` | Rebuilds the example patients and category counts the API serves |
| `tools/build_anatomy.py` | Rebuilds the `.glb` files from BodyParts3D (fetches only the ~7 MB of parts it needs) |
| `artifacts/` | Frozen pipelines, SHAP artifacts, evaluation tables, v1.1 post-processing, figures |
| `docs/` | Project documentation, [audit report](docs/AUDIT.md), and the scripts that make the PDF, screenshots, README pictures and videos |

</details>

<details>
<summary><b>Requirements files and re-running the notebooks</b></summary>

| File | Use it for |
|---|---|
| `backend/requirements.txt` | Running the app (direct dependencies) |
| `backend/requirements.lock` | Exact, hash-checked versions of everything the app installs; used by the container and CI |
| `requirements-dev.txt` | Tests, linting and tools |
| `requirements-notebooks.txt` | Notebooks and model search as well |

Re-run the notebooks in order (1 → 8). Notebook 6 checks that its replay reproduces the original one-time holdout predictions. Notebooks 5 and 7 take the longest (nested searches).

```bash
jupyter nbconvert --to notebook --execute --inplace 07_Development_Only_Improvements.ipynb
```

</details>

**More to read:** the 6-page [project documentation](docs/Project_Documentation.pdf) (rebuild it with `python docs/build_pdf.py [video_url]`) and the [audit report](docs/AUDIT.md), which lists every known weakness and how it was handled.
A [demo video](https://youtu.be/r0koyhQuqb0) shows the interface before the December 2026 redesign; `python docs/record_demo.py` records a new one from the running app.

## Limitations

- **Sample size:** 303 patients from one centre, about 1.2–1.8 minority-class events per candidate predictor. External validation is needed.
- **Width of the holdout estimates:** the holdout (61 patients; 18–43 per class) gives wide intervals. One patient moves sensitivity or specificity by 2–6 points.
- **Unequal performance:** weaker for older and diabetic patients; RCA is near chance from age 60 (see [Results](#results)).
- **Complete data required:** all 52 entered measurements are needed. The training data had no missing values, so there is no tested way to handle a missing one.
- **Exact retraining:** the vessel forests refit bit-for-bit. The Cath XGBoost model depends slightly on the number of CPU threads: it reproduces exactly with 22 (the training machine) and differs by up to about 0.04 in individual probabilities otherwise.
- **Spectrum bias:** Q waves, regional wall-motion abnormality and reduced EF can reflect prior infarction, i.e. already-established disease.
- **Stratification:** the split was stratified on `Cath` only, so vessel prevalence differs between development and holdout.
- **Coverage:** left main disease is not modelled separately.
- **Reference anatomy:** the 3D heart is one reference anatomy (right-dominant), not the patient's. Its ventricular surface is reconstructed, not scanned.

## Credits

- **Data:** *Extension of Z-Alizadeh Sani*, UCI Machine Learning Repository (303 patients).
- **Anatomy:** BodyParts3D, © The Database Center for Life Science, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); cropped, simplified, regrouped and recoloured here, with a reconstructed ventricular surface.
- **Libraries in the browser:** Three.js, GSAP, and the Geist and Instrument Serif fonts ([sources and licences](frontend/vendor/README.md)).

This project was made for Track A (Cardiovascular Risk Visualization & Prediction) of the Multimodal AI Hackathon 2026. No licence has been chosen for this repository yet.
