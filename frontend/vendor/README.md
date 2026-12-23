# Vendored third-party files

The pages load these libraries and fonts from here and contact no other host, so opening the app tells no third party about it and works offline. Files are copied unchanged; `integrity.json` pins their sha384 hashes and `backend/tests/test_api.py` checks them. Only the files the pages import are included.

| Folder | Source | Licence |
|---|---|---|
| `three/` | three.js 0.170.0 (`build/three.module.min.js` and 5 `examples/jsm` add-ons) from npm | MIT (`three/LICENSE`) |
| `gsap/` | GSAP 3.15.0 (`index.js`, `ScrollTrigger.js` and their imports) from npm | GSAP Standard "no charge" licence, https://gsap.com/standard-license |
| `fonts/` | Geist (Vercel) and Instrument Serif, Latin and Latin Extended subsets, via Google Fonts | SIL Open Font License 1.1 |

To upgrade: re-download the same file list for the new version, update `integrity.json`, and run the tests, including `e2e/`.
