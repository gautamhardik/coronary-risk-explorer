# Project Chronicle — Coronaut (Track A; called Coronary Risk Explorer until 2026-12-24)

> **Last updated:** 2026-12-24 · **Status:** DONE (audit, hardening, visual redesign, launch film and README) · **Headline result:** holdout ROC-AUC Cath 0.854 / LAD 0.794 / LCX 0.730 / RCA 0.701 (N = 61, scored once)

**How to read this file.** Sections 0–2 say where things stand. Sections 3–7 describe the system and its results. Sections 8–11 are the lessons. Section 13 is the session log.

## 0. Briefing (read this first)
- **Task:** estimate overall CAD (`Cath`) and stenosis of the LAD, LCX and RCA from 54 clinical inputs, and show them on a 3D heart with exact SHAP explanations (Multimodal AI Hackathon 2026, Track A).
- **Where we are:** the app works end to end, has been audited and hardened, and both pages were visually redesigned on 2026-12-23 (S-2026-12-23c). All changes since commit `7455a68` were committed to branch `production-hardening` on 2026-12-24; and `main` was fast-forwarded to it the same day, after the GitHub checks passed.
- **What the system is:** four frozen scikit-learn/XGBoost pipelines + Platt calibration, a FastAPI service, and a no-build web page (Three.js, GSAP). Meshes come from BodyParts3D.
- **Main strategic fact:** 242 development patients are the limit, not the modelling. About 30 candidates × 10 procedures gave at most +0.02 ROC-AUC, none significant.
- **Weakest point:** RCA ranking is near chance from age 60 (ROC-AUC 0.56, 95% CI 0.46–0.68, development).
- **Next decision (owner):** choose a licence.
- **Rules you must not break:** never tune on the holdout; never show a number that does not belong to the current inputs (§8).

## 1. Project Overview
| Item | Value |
| :--- | :--- |
| Goal | Interactive 3D view of model-estimated coronary risk, with explanations; decision support and education only |
| Brief | The organisers' `Track A.pdf` (not in the repository since 2026-12-24; the owner has it): documentation at most 6 pages, a 3–10 minute YouTube video |
| Success metric | ROC-AUC on the 61-patient holdout, one-time evaluation (Notebook 6) |
| Constraints | No dedicated GPU in the browser; must be explainable in real time |

## 2. Current State & Next Steps
**Live / pending:** nothing running. Start the app with the command in §12.
**Prioritised queue:**
1. **[P1]** Decide whether the YouTube link in README and PDF (video from before the redesign) should be replaced; if so, upload a new one and run `python docs/build_pdf.py <url>` — *done when:* both point to the new video. The launch film itself has been in the README since 2026-12-24.
2. **[P1]** Choose a licence — *done when:* a `LICENSE` file exists.
3. **[P2]** Collect or obtain external patients — *done when:* v1.1 thresholds and subgroups are tested on unseen data.

## 3. Methodology — How the System Works Now
| Stage / component | What it does | Origin | File |
| :--- | :--- | :--- | :--- |
| Audit, split, CV | 242/61 split (seed 42, stratified on `Cath`), 5×5 repeated CV | ours | Notebooks 1–2 |
| Models | Cath: XGBoost; vessels: random forests | ours, on scikit-learn / XGBoost | Notebooks 3–6 |
| Calibration, thresholds | Platt on logit; Cath sensitivity ≥ 0.90, vessels Youden's J | ours | Notebook 7, `ml/dev_search.py` |
| Subgroups | Out-of-fold performance by sex, age, diabetes | ours | `ml/subgroup_eval.py` |
| API | Validates, scores, calibrates, flags, explains, warns | ours, on FastAPI / SHAP | `backend/app/` |
| Web app | Landing page and explorer | ours, on Three.js / GSAP (bundled) | `frontend/` |
| Ambient 3D | Colour field, drifting particles, orbit rings, beat rings (decoration only; own GLSL shaders) | ours, on Three.js | `frontend/js/scene/ambient.js` |
| Anatomy | Heart and thorax meshes | BodyParts3D (CC BY 4.0), processed by us | `tools/build_anatomy.py` |

## 4. Inputs
| Input | Location | Size / shape | Notes |
| :--- | :--- | :--- | :--- |
| Extension of Z-Alizadeh Sani (UCI) | `extention of Z-Alizadeh sani dataset.xlsx` | 303 × 59 | No missing values; `Exertional CP` constant and dropped; `Fmale` typo in `Sex`; one patient with a stenotic vessel is labelled Normal in `Cath`. Not needed by the running service |
| BodyParts3D | downloaded by `tools/build_anatomy.py` | ~7 MB | CC BY 4.0 |

## 5. Outputs & Artifacts
| Artifact | Location | Status |
| :--- | :--- | :--- |
| Frozen pipelines (SHA-256 in both manifests) | `artifacts/models/*.joblib` | served, v1.0 models / v1.1 post-processing |
| Calibration, thresholds, curves, bands | `artifacts/deployment/` | served |
| Example patients, category counts | `artifacts/deployment/example_patients.json`, `category_support.json` | served; rebuilt by `tools/build_deployment_artifacts.py` |
| Subgroup performance | `artifacts/deployment/subgroup_performance.json` | served |
| Project documentation | `docs/Project_Documentation.pdf` (6 pages) | rebuilt 2026-12-23 with current screenshots |
| Screenshots | `docs/img/`, retaken with `docs/capture_screenshots.py` | current |
| Audit | `docs/AUDIT.md` | current |
| README pictures and clips | `docs/readme_assets.py` | `docs/img/readme/` (about 4 MB) |
| Launch film (86 s) | Scripts in `demo-video/launch_film/` (git-ignored, owner's computer only) | 720p copy plays in the README (GitHub attachment, 22.9 MB). 4K copy: `crononaut.mp4` in the owner's launch-video folder. `launch.srt`, `launch-thumbnail.jpg`, stems and voice takes in `demo-video/`; the 1080p `launch.mp4` is no longer there |
| Demo video (full walkthrough) | `demo-video/record_demo.py` (git-ignored) | `demo-video/demo.mp4`, `demo.srt`, `chapters.txt` (git-ignored; still shows the old name) |

## 6. Results Ledger
| ID | Date | What changed | Result | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| v1 | 2026-09-30 | Frozen champions, threshold 0.50 | Holdout ROC-AUC 0.854 / 0.794 / 0.730 / 0.701 (`holdout_metrics_with_ci.csv`) | reference |
| v1.1 | 2026-09-30 | Platt + thresholds | Development Brier 0.096 / 0.151 / 0.199 / 0.207; same ROC-AUC | served |
| search | 2026-09-30 | ~30 candidates, 10 procedures, TabPFN | at most +0.02 ROC-AUC, not significant (`procedure_summary.csv`) | not adopted |
| subgroups | 2026-12-23 | Performance by sex, age, diabetes | RCA from age 60: 0.56 [0.46–0.68]; LAD with diabetes: 0.70 against 0.89 without | warnings for both groups |
| redesign | 2026-12-23 | New look and motion for both pages | 73 backend + 19 browser tests pass; 60 fps on Intel Arc integrated graphics at 1440×900 (scratch script `look.py`, Chrome); no console errors | adopted |
| final audit | 2026-12-23 | Overflow, contrast, view buttons, light mode | 73 backend + 25 browser tests pass (rerun 2026-12-24); explorer without GPU 0.9 → 10.7 fps | fixed |
| verify | 2026-12-23 | Re-scored and refitted shipped models | Published metrics reproduce (max difference 5e-5); refits identical (Cath with 22 threads) | confirmed |

## 7. Evaluation — What to Trust
- **Holdout (61 patients):** used once, for v1 at 0.50. Wide intervals. ROC-AUC and AP also hold for v1.1, because calibration is monotone. Notebook 1 explored all 303 patients before the split.
- **Development CV for v1.1:** calibration and thresholds are nested, hyperparameters are not: mildly optimistic. Fully nested (Notebook 5): 0.927 / 0.856 / 0.750 / 0.703.
- **Example patients:** training patients; their estimates look too certain (ROC-AUC 0.92–1.00 on development rows).

## 8. Rules & Invariants
| # | Rule | Why (evidence) |
| :--- | :--- | :--- |
| 1 | Never select or tune on the holdout | It is spent (Notebook 6) |
| 2 | A displayed estimate must belong to the current inputs, or be marked out of date | Audit C1; `e2e/test_browser.py` |
| 3 | Never animate or interpolate a displayed number | Audit C10 |
| 4 | "Not flagged" is never called normal or ruled out | Cath NPV 0.76 at the default threshold |
| 5 | Keep scikit-learn, XGBoost, NumPy and Python at the pinned versions | The `.joblib` files need them |
| 6 | Do not edit `artifacts/models/`; hashes are checked at startup | `model_registry.py` |

## 9. Dead Ends
| Approach | Result | Root cause | Rule going forward |
| :--- | :--- | :--- | :--- |
| Ensembles, stacking, MLP, TabPFN v2 | ≤ +0.02 ROC-AUC, p ≥ 0.08 | 242 patients | Get more data first |
| Loading libraries from a CDN with a local fallback | Up to 1.2 s delay and third-party requests | Identical files were already bundled | Bundle only |
| Browser tests with real WebGL in every test | Timeouts | Software rendering uses all cores | One real-3D test, a stand-in elsewhere |

## 10. Lessons
- Checks that a page "updates" are not enough: test what it shows when the update fails, is slow, or is overtaken.
- Put the bug back and see the test fail before trusting it.
- Aggregate ROC-AUC hid a subgroup at chance level.
- Measure decorative effects without a graphics card too: blur, glass and endless animations cost more there than the 3D heart.
- Long browser renders: do not let footage be cached, restart the browser regularly, and watch free memory.
- Windows can throttle a long-running background server: `/predict` took 4.4 s instead of 0.06 s and browser tests timed out. Time `/predict` before blaming the code.
- Pin the CI machine image as well as the Python version; `ubuntu-latest` changes underneath.
- 4K video work: one job at a time, encode in pieces and join without re-encoding; opening 20 inputs at once exhausts memory.
- A hidden browser pane pauses animation frames: judge motion and frame rate in a visible or headed browser, not there.
- Running the software-rendered 3D browser test next to other browser tests makes them time out; run it on its own.

## 11. Known Issues & Uncertainties
- See "What remains open" in `docs/AUDIT.md`.
- No browser test covers the 3D tooltip refresh, the clearing of start-up error messages (R7) or the out-of-date message on phones (part of R6).
- Notebook 7 still says "rule-out safety" (kept as executed); the YouTube video linked in README and PDF shows the interface from before the redesign (the README also shows the current film).
- Redesign: checked in Chrome only, at 1440×900 and 390×844; the gradual step-down (`StoryScene._adapt`) and card tilt have no automated test (light mode and click-to-beat do); frame rate on weaker GPUs `[UNVERIFIED]`.
- The two reliability-warning rules were written after seeing the subgroup table: descriptive, not validated.
- Whether 22 threads reproduce the Cath model on a machine with fewer cores was not tested `[UNVERIFIED]`.

## 12. Environment & How to Run
Python 3.13.9. Commands verified on Windows 11:
```
pip install -r backend/requirements.txt          # app only
uvicorn backend.app.main:app --port 8000         # http://localhost:8000
pip install -r requirements-dev.txt              # tests and tools
python -m pytest -q                              # backend
python -m pytest e2e -q                          # browser (E2E_CHANNEL=chrome, E2E_BASE_URL=… optional)
python -m tools.verify_artifacts --refit
python -m ml.subgroup_eval                       # needs requirements-notebooks.txt
python docs/capture_screenshots.py http://127.0.0.1:8000   # app must be running; needs Chrome
python docs/build_pdf.py https://youtu.be/r0koyhQuqb0
docker build -t coronaut .
```

## 13. Session Log (newest first)
### S-2026-12-24d — Last check of the repository
- **Intent (owner):** final review; keep only files the repository needs. The owner added the launch film to the README on GitHub (`872e8ca`).
- **Changes:** `-` `docs/launch_film/`, `docs/record_demo.py` (moved to git-ignored `demo-video/`; they need footage that is not in the repository), `-` `Track A.pdf` (the organisers' document; kept locally); `~` `README.md` (heading for the film, video wording), `docs/AUDIT.md`, `.gitignore`, `.gitattributes` (outdated comment).
- **Kept on purpose:** every file under `artifacts/` is written or read by a notebook, the service or a check; `docs/*.py` rebuild the PDF and pictures.
- **Results:** the film in the README is the renamed 86 s cut (ffprobe, three frames viewed). No secrets, personal paths, caches or broken local links in tracked files. Backend 73 and browser 25 passed; `tools.verify_artifacts` and ruff pass.
- **History (owner's decision):** three commit messages from 2026-10-01 were tidied, so commit ids from that day on changed; the ids quoted here and in `docs/AUDIT.md` are the new ones. All 18 commits keep the same files, authors and dates (compared one by one). Copies cloned earlier must be cloned again. Backup of the previous history: `demo-video/history-backup/` (git-ignored).
- **Dependabot:** pull requests 1 and 3 were rebuilt on the new history (one file each, checks pass). Number 2 (`setup-python`) had not been rebuilt at the time of writing, although asked twice: do not merge it while it lists 108 changed files; close it instead.
- **Next:** licence; YouTube link; the three Dependabot pull requests (CI actions only).

### S-2026-12-24c — Renamed to Coronaut
- **Intent (owner):** rename the app, the GitHub repository and both launch videos, without filming again.
- **Changes:** app pages, README, PDF, Docker image name, CI, test, documentation pictures; `docs/launch_film/` (`film.js` titles, `voice.py` lines `c2`/`m2`, `timeline.json`). Internal names are unchanged (`CRE_*` settings).
- **Repository:** `coronary-risk-explorer` is now `coronaut` (github.com/gautamhardik/coronaut). Both older addresses redirect; do not reuse either name.
- **Videos:** only 2,124 of 5,160 frames were changed: title and closing screen redrawn; elsewhere the film engine drew the app header with the old and the new name and only that area was replaced. Two lines spoken again with the same voice; music and effects are bit-identical. Replaced: `demo-video/launch.mp4`, `launch.srt`, `launch-thumbnail.jpg`, owner's `Downloads/Launch videos/launch-4k.mp4`.
- **Results:** untouched frames against the previous film: mean PSNR 50.5 dB, lowest 36.7 (ffmpeg); 5,160 frames, −14.2 LUFS; Whisper hears "Coronaut" in both places. Backend 73 and browser 25 passed; `tools.verify_artifacts` and ruff pass.
- **Problems:** three parallel 4K jobs left 1.1 GB of memory free (stopped at once). One lean job, reused images and piece-by-piece export fixed it.
- **Still says the old name:** `demo-video/demo.mp4` (the long walkthrough) and the credit text inside `heart.glb` / `thorax.glb`.

### S-2026-12-24b — README redesign
- **Intent:** a visually appealing README; move the 4K film to the owner's launch-video folder.
- **Changes:** `~` `README.md` (banner, clips, diagram, results chart, short visible text; all reference tables kept, in fold-out sections); `+` `docs/readme_assets.py`, `docs/img/readme/*`; `~` `frontend/css/landing.css` (tail of the italic "y" was cut off on phones), `frontend/css/app.css` (keyboard-shortcut button hidden on touch screens).
- **Results:** 33 links, none broken; `tools.verify_artifacts` passes on the README tables; the API sample was run and prints the values shown; rendered locally in dark, light and 420 px wide. Backend 73 passed. Browser: 23 of 25 passed in the full run, the other 2 timed out on the throttled server and passed when rerun after it was restored.
- **Not checked:** the page on GitHub itself (nothing is pushed).
- **Commit:** all work since `7455a68` committed to `production-hardening` and pushed at the owner's request; results of the GitHub checks are on the Actions page.
- **First GitHub run failed** (run 51447779744) in "set up Python", before any test: `ubuntu-latest` is now 26.04, which has no Python 3.13.9. Fixed by pinning the jobs to `ubuntu-24.04`; all five jobs passed on commit `987fedf` (run 51448124597).
- **Main:** fast-forwarded to `production-hardening` at the owner's request.
- **Repository renamed** by the owner's decision: `multimodal-hackathon-track-a` is now `coronary-risk-explorer` (github.com/gautamhardik/coronary-risk-explorer). Do not create a new repository with the old name: that would end GitHub's redirect. Link updated in `docs/project_documentation.html`, PDF rebuilt (6 pages). The local folder keeps the old name.
- **Next:** replace the old YouTube link in README and PDF once the film is uploaded.

### S-2026-12-24 — Launch film
- **Intent:** turn the demo into a launch video: motion graphics, transitions, subtle music and effects, a voice close to a real person.
- **Changes:** `+` `docs/launch_film/` (`film.js` scenes and transitions, `film.html`, `film.css`, `timeline.json` cue sheet, `data.json` real service output for example #83, `score.py` music, effects and mix, `voice.py` narration, `listen.py` take scoring, `shots.py` app footage, `render.py`). Output in the git-ignored `demo-video/`.
- **Method:** 86 s at 120 bpm, 13 scenes, 1920×1080 at 60 fps. The heart, arteries and ambient shaders are the app's own modules; app footage is the real app stepped one frame at a time. Every frame is drawn from a time value and photographed in Chrome. Music and effects are synthesised in code (no samples). Narration: Chatterbox (open model, its stock voice, offline), 3 takes a line; no person's voice was cloned.
- **Results:** `demo-video/launch.mp4` (1080p60, about 105 MB), `launch-4k.mp4` (about 262 MB), `launch.srt`, `launch-thumbnail.jpg`. Loudness −14.2 LUFS, peak −1.0 dBFS; no black or frozen passage except the final fade (ffmpeg). Whisper transcribes the finished mix word for word, except that it hears "Tested once" as "Test it once" when given the whole film (correct on the short excerpt). Voice about 10 dB above the music under it (`score.py` output).
- **Decision (owner, 2026-12-24):** keep this narrator voice. The film is final unless the owner asks for changes.
- **Problems:** the first render held about 14 GB of cached footage (free memory fell to 0.8 GB; stopped): now no caching, a new browser every 240 frames, stop below 4 GB free, finished sections are kept. Windows slowed unattended background work about 6 times (matrix benchmark 0.45 s against 0.07 s); a scratch helper, not in the repo, asked for full speed for these processes only (`ProcessPowerThrottling`; no system setting changed).
- **Next:** owner uploads `launch-4k.mp4` with `launch.srt` and the thumbnail; then put the new link in README and rebuild the PDF (`python docs/build_pdf.py <url>`).

### S-2026-12-23d — Final audit of the redesign, demo video (finished 2026-12-24)
- **Intent:** last audit, fix what it finds, then record a demo of every feature.
- **Changes:** `+` `frontend/js/ui/lite.js` (light mode: automatic with software rendering or slow frames; `?effects=full|lite` overrides), `docs/record_demo.py` (demo recorder); `~` `js/app.js` (view buttons follow the selected artery), `js/landing.js` (hero spacing), `scene/story-scene.js`, `scene/heart-scene.js`, `css/landing.css`, `css/app.css` (overflow, contrast, narrow tabs, light mode), `e2e/test_browser.py` (+6 tests), `pyproject.toml` (lint exceptions for `docs/*.py`).
- **Results:** without a graphics card the redesigned explorer ran at 0.9 fps, now 10.7; the landing page with its 3D heart 3.5, now 5.4 (scratch `soft.py`). With the GPU, uncapped: 718 / 881 fps at 1440×900, 258 / 478 at device scale 2 (landing / explorer, scratch `speed.py`). Landing page was wider than the screen at all 10 sizes tested, now fits. 73 backend and 25 browser tests, artifact verifier and lint pass (before the last hero-spacing edit).
- **Found by watching the first take:** the camera flew through the heart between opposite views, the skeleton stayed on after the chest view, the LCX close-up was cropped; all fixed (`docs/AUDIT.md` V1–V9). The second take showed the squeezed safety note on phones (V7), the third the tight summary chips on phones (V9); both fixed. README and AUDIT updated.
- **Problems:** first take: 4 of 25 scenes failed in the recorder itself (the app's CSP refuses Playwright's evaluated wait strings; one wrong selector). 9 browser tests timed out at first; the cause was the slow software rendering above, not only test load.
- **Video:** `demo-video/demo.mp4`, 8 min 34 s, 1920×1080, 30 fps, 124 MB, H.264/AAC; third take, with the phone and closing sections re-recorded after the chip fix and joined at 7:59. 25 chapters; offline Windows voice; heartbeat about 7 dB below the voice. The remote-disconnect scene blocks `/predict` on purpose and says so.
- **Final checks:** 25/25 browser tests in one run (70 s), 73 backend tests, artifact verifier and lint pass. Four browser tests timed out when run next to video encoding and passed alone in 12 s.
- **Not checked:** nobody has listened to the narration; browsers other than Chrome; the Docker image was not rebuilt after the redesign.
- **Next:** owner uploads the video, then `python docs/build_pdf.py <new url>` and the README link; §2.

### S-2026-12-23c — Visual redesign of both pages
- **Intent:** owner asked for a full redesign with 3D elements, transitions and playful effects.
- **Changes:** `+` `frontend/js/scene/ambient.js` (backdrop shader, particles, rings, beat rings); `~` `scene/story-scene.js` (ambient layers, `pulse()`, `setScroll()`, quality step-down), `scene/heart-scene.js` (particles round the heart), `frontend/index.html` (loader, progress bar, marquee, scroll cue, tags), `css/landing.css` (rewritten: night palette, serif display, glass cards with pointer light, floating nav), `js/landing.js` (new heart poses, word reveals, pointer ring, card tilt, click-to-beat), `css/app.css` (cool palette, violet control accent, entrances, travelling edge light), `app.html` (icon colours), `README.md`, `docs/img/*` (retaken), `docs/Project_Documentation.pdf` (rebuilt).
- **Results:** 73 backend tests pass; 19 browser tests pass (16 in two parallel halves, the 3 that timed out there pass alone); 60 fps in Chrome on this machine's integrated GPU; no script or CSP errors; bundled-only rule kept (no new library).
- **Problems:** the in-app preview pane was hidden, so its animations froze mid-way and looked broken; checked in headed Chrome instead.
- **Decisions:** explorer controls use violet so red keeps meaning risk only; no number is animated (rule in §8 unchanged); every effect is off under reduced motion.
- **Next:** §2. Nothing is committed.

### S-2026-12-23b — LAD/diabetes warning, corrected claims, new screenshots
- **Intent:** close three gaps left by the audit: the docs said both weak groups get a warning, but only RCA from age 60 did; and the screenshots were out of date.
- **Changes:** `~` `backend/app/inference.py` (second rule: the group's ROC-AUC interval lies entirely below the other group's), `schemas.py`, `test_inference.py`, `frontend/css/app.css` (readable safety note over the ribs), README, `docs/AUDIT.md`, documentation HTML and PDF, `docs/img/*`; `+` `docs/capture_screenshots.py`.
- **Results:** the new rule adds a warning for LAD with diabetes and for no other group. 73 backend and 19 browser tests pass (browser tests against the rebuilt container); verifier and lint clean.
- **Decisions:** a general rule instead of a special case for LAD.
- **Next:** §2. Nothing is committed.

### S-2026-12-23 — Full audit and hardening
- **Intent:** find and fix everything wrong with the repository, repeating until clean.
- **Changes:** `~` `backend/app/*`, `backend/tests/*`, `frontend/*` (pages, `app.js`, `landing.js`, `api.js`, `ui/*`, `heart-scene.js`, css), `Dockerfile`, `.dockerignore`, CI, README, documentation; `+` `backend/app/artifacts.py`, `backend/requirements.lock`, `requirements-dev.txt`, `pyproject.toml`, `e2e/`, `tools/verify_artifacts.py`, `tools/build_deployment_artifacts.py`, `ml/subgroup_eval.py`, three deployment artifacts, `frontend/vendor/integrity.json`, `docs/AUDIT.md`; `-` `backend/app/examples.py`, `frontend/js/deps.js`.
- **Results:** see `docs/AUDIT.md`. Backend tests 39 → 72 passing; 19 browser tests pass against the container; 642 fuzzed predictions without a failure; no known vulnerabilities in the locked dependencies (pip-audit 2.10.1).
- **Second pass:** an independent review found nine further defects, mostly out-of-date numbers in less obvious places; all fixed (`docs/AUDIT.md`, R1–R9). A first version of the R1 test passed even with the bug present; it was rewritten and checked against the bug.
- **Problems & causes:** the subgroup run took 19 minutes and test servers started slowly because file access for new Python processes was slow on this machine (about 0.5 s per standard-library import), not because of the app: the container is healthy in about 9 s.
- **Closing state:** `docs/AUDIT.md` corrected to say that R7 and the phone part of R6 have no browser test; final run 72 backend and 19 browser tests passing, verifier and lint clean; test containers, image and preview servers removed; nothing committed (HEAD still `7455a68`).
- **Decisions:** bundled libraries only; `prediction` says `Not flagged` instead of `Normal` (API contract 1.2.0); models unchanged.
- **Next:** §2.

## 14. Glossary
| Term | Meaning |
| :--- | :--- |
| Cath | Overall CAD label from angiography |
| LAD / LCX / RCA | The three main coronary artery systems |
| v1 / v1.1 | Frozen models / the same models with calibration and thresholds |
| NPV | Share of unflagged patients who are free of disease |
