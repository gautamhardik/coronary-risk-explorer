"""Makes the README's pictures in docs/img/readme from the running app, the published metrics and (if present) the launch film.
Usage: python docs/readme_assets.py [http://127.0.0.1:8000] [name ...]     names: banner results screens previews
Needs Chrome, ffmpeg and `pip install -r requirements-dev.txt`."""
import base64
import csv
import pathlib
import re
import subprocess
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs' / 'img' / 'readme'
FILM = ROOT / 'demo-video' / 'launch.mp4'
args = sys.argv[1:]
URL = (args.pop(0) if args and args[0].startswith('http') else 'http://127.0.0.1:8000').rstrip('/')
WANT = args or ['banner', 'results', 'screens', 'previews']
JPEG = {'type': 'jpeg', 'quality': 90}
CSS = """*{box-sizing:border-box}body{margin:0;color:#f1f3fa;font:400 20px/1.5 Geist,sans-serif;-webkit-font-smoothing:antialiased}
.se{font-family:"Instrument Serif",serif;font-weight:400;letter-spacing:-.022em}
em{font-style:italic;background:linear-gradient(100deg,#ff9a5c,#ff4d5e 45%,#ff3d9a);-webkit-background-clip:text;color:transparent;padding-right:.06em}"""


def card(page, name, html, width, height):
    """A small page on the app's own origin (so that its fonts load), photographed at 2x."""
    page.set_viewport_size({'width': width, 'height': height})
    page.route('**/__card', lambda r: r.fulfill(content_type='text/html; charset=utf-8',
                                               body=f'<!doctype html><link rel="stylesheet" href="/vendor/fonts/fonts.css"><style>{CSS}</style>{html}'))
    page.goto(URL + '/__card')
    page.evaluate('document.fonts.ready.then(() => 1)')
    page.wait_for_timeout(400)
    page.screenshot(path=OUT / name, **({} if name.endswith('png') else JPEG))
    page.unroute('**/__card')


def banner(b):
    page = b.new_page(viewport={'width': 1600, 'height': 620}, device_scale_factor=1.5, color_scheme='dark')
    page.goto(URL + '/?effects=full')
    page.wait_for_selector('.try-toggle')
    page.add_style_tag(content=CSS + """body.landing>*:not(#stage):not(.bn){display:none!important}#stage{opacity:1!important}
      .bn{position:fixed;inset:0;z-index:9;padding:0 0 0 84px;display:grid;align-content:center;background:linear-gradient(90deg,rgba(5,6,10,.72),rgba(5,6,10,.25) 48%,transparent 62%)}
      .bn .se{font-size:128px;line-height:.92;margin:0;text-shadow:0 4px 40px rgba(5,6,10,.7)}.bn em{text-shadow:none}.bn p{margin:26px 0 0;font-size:25px;color:#c9cfe0;max-width:680px;line-height:1.45}
      .bn .k{margin:0 0 20px;font-size:16px;letter-spacing:.22em;text-transform:uppercase;color:#ff8a94}""")
    page.evaluate("""() => { const d = document.createElement('div'); d.className = 'bn'; d.innerHTML = `<p class="k">54 measurements · 4 models · one 3D heart</p>
      <h1 class="se">Coronary Risk<br><em>Explorer</em></h1><p>Calibrated, explained estimates of coronary artery disease, artery by artery.</p>`; document.body.append(d); }""")
    page.wait_for_timeout(6200)
    choice = ROOT / 'demo-video' / 'banner'   # git-ignored
    choice.mkdir(parents=True, exist_ok=True)
    print('the heart turns: copy the best frame from', choice, 'to', OUT / 'banner.jpg')
    for i in range(5):
        page.screenshot(path=choice / f'{i}.jpg', **JPEG)
        page.wait_for_timeout(6500)
    page.close()


def results(page):
    """Forest plot of the one-time holdout ROC-AUC with its 95% intervals, read from the published table."""
    with open(ROOT / 'artifacts' / 'final_evaluation' / 'holdout_metrics_with_ci.csv', encoding='utf-8') as f:
        value = {r['Target']: r for r in csv.DictReader(f) if r['Metric'] == 'ROC-AUC'}
    x = lambda v: (v - 0.5) / 0.5 * 100   # noqa: E731
    body = ''
    for key, label, note in (('Cath', 'Overall CAD', 'any artery'), ('LAD', 'LAD', 'left anterior descending'), ('LCX', 'LCX', 'left circumflex'), ('RCA', 'RCA', 'right coronary')):
        est = float(value[key]['Estimate'])
        lo, hi = (float(n) for n in re.findall(r'\d\.\d+', value[key]['Bootstrap 95% CI']))
        print(f'{key}: {est} [{lo}, {hi}]')
        body += (f'<div class="r"><div class="n"><b>{label}</b><span>{note}</span></div><div class="t"><i class="ci" style="left:{x(lo)}%;width:{x(hi) - x(lo)}%"></i>'
                 f'<i class="pt" style="left:{x(est)}%"></i></div><div class="v"><b>{est:.2f}</b><span>{lo:.2f}–{hi:.2f}</span></div></div>')
    grid = ''.join(f'<i style="left:{x(v)}%"></i><span style="left:{x(v)}%">{"0.5 = chance" if v == 0.5 else f"{v:.1f}"}</span>' for v in (0.5, 0.6, 0.7, 0.8, 0.9, 1.0))
    card(page, 'results.png', f"""<style>body{{background:#0b0d16;padding:44px 52px}}h2{{font-size:44px;margin:0;line-height:1}}p{{margin:12px 0 34px;color:#b3b9cc;font-size:19px}}
      .plot{{position:relative}}.r{{display:grid;grid-template-columns:240px 1fr 130px;gap:26px;align-items:center;height:74px;position:relative;z-index:1}}
      .n b{{display:block;font-size:23px;font-weight:600;line-height:1.2}}.n span{{font-size:16px;color:#98a0b8}}.t{{position:relative;height:16px}}
      .ci{{position:absolute;top:6px;height:4px;border-radius:4px;background:#ff4d5e;opacity:.6}}.pt{{position:absolute;top:0;width:16px;height:16px;margin-left:-8px;border-radius:50%;background:#ff4d5e;box-shadow:0 0 0 3px #0b0d16}}
      .v{{text-align:right}}.v b{{font-size:30px;font-weight:600;letter-spacing:-.02em;line-height:1.1;display:block}}.v span{{font-size:16px;color:#98a0b8}}
      .g{{position:absolute;left:266px;right:156px;top:0;bottom:0}}.g i{{position:absolute;top:0;bottom:0;width:1px;background:rgba(196,208,255,.12)}}.g span{{position:absolute;top:calc(100% + 8px);transform:translateX(-50%);font-size:15px;color:#98a0b8;white-space:nowrap}}</style>
      <h2 class="se">Tested once, on 61 patients set aside first</h2><p>ROC-AUC with 95% bootstrap intervals. Artery-level prediction is harder, and the intervals are wide.</p>
      <div class="plot"><div class="g">{grid}</div>{body}</div>""", 1200, 520)


def ready(page):
    page.wait_for_selector('.panel-results .hero .value', timeout=60_000)
    page.wait_for_selector('#viewer-loading', state='detached', timeout=60_000)
    page.wait_for_timeout(3000)


def screens(b, page):
    wide = b.new_page(viewport={'width': 1600, 'height': 900}, color_scheme='dark')
    wide.goto(URL + '/?effects=full')
    wide.wait_for_selector('.try-toggle')
    wide.wait_for_timeout(4200)   # the arteries still face the viewer
    wide.screenshot(path=OUT / 'landing.jpg', **JPEG)
    wide.goto(URL + '/app.html?effects=full')
    ready(wide)
    wide.locator('#theme-toggle').click()
    wide.wait_for_timeout(1200)
    wide.screenshot(path=OUT / 'light.jpg', **JPEG)
    wide.close()
    ph = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, color_scheme='dark').new_page()
    shots = []
    for path, sel in (('/?effects=full', None), ('/app.html?effects=full', None), (None, '.panel-results')):
        if path:
            ph.goto(URL + path)
            ready(ph) if 'app' in path else ph.wait_for_timeout(7000)
        if sel:
            ph.evaluate("s => window.scrollTo({ top: document.querySelector(s).getBoundingClientRect().top + scrollY - 14, behavior: 'instant' })", sel)
            ph.wait_for_timeout(600)
        shots.append(base64.b64encode(ph.screenshot()).decode())
    ph.context.close()
    card(page, 'phone.jpg', """<style>body{height:900px;display:flex;gap:56px;justify-content:center;align-items:center;background:radial-gradient(50% 70% at 50% 40%,rgba(255,77,94,.28),transparent),radial-gradient(60% 70% at 10% 95%,rgba(110,90,255,.26),transparent),#05060a}
      img{height:800px;border-radius:44px;border:9px solid #181b29;box-shadow:0 0 0 1.5px #3a4060,0 40px 90px -20px #000}img:nth-child(1){transform:translateY(16px)}img:nth-child(3){transform:translateY(16px)}</style>"""
         + ''.join(f'<img src="data:image/png;base64,{s}">' for s in shots), 1600, 900)


def previews():
    if not FILM.exists():
        print('no launch film at', FILM, '- previews left as they are')
        return
    jobs = [subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-ss', str(start), '-t', str(length), '-i', str(FILM), '-an', '-vf', 'fps=14,scale=720:-1:flags=lanczos',
                              '-c:v', 'libwebp_anim', '-quality', '62', '-compression_level', '4', '-loop', '0', str(OUT / f'{name}.webp')])
            for name, start, length in (('assemble', 18.55, 3.4), ('explore', 30.9, 4.6), ('whatif', 37.4, 6.2), ('why', 45.0, 4.6))]
    failed = [j.args[-1] for j in jobs if j.wait()]
    if failed:
        sys.exit(f'ffmpeg failed: {failed}')


OUT.mkdir(parents=True, exist_ok=True)
if 'previews' in WANT:
    previews()
with sync_playwright() as p:
    chrome = p.chromium.launch(channel='chrome', headless=False, args=['--window-position=-3200,0', '--hide-scrollbars', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding'])
    small = chrome.new_page(device_scale_factor=2)
    if 'results' in WANT:
        results(small)
    if 'banner' in WANT:
        banner(chrome)
    if 'screens' in WANT:
        screens(chrome, small)
    chrome.close()
for f in sorted(OUT.iterdir()):
    print(f'{f.stat().st_size / 1e6:6.2f} MB  {f.name}')
