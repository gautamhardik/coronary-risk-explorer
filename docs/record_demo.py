"""Records the narrated product demo from a running app (Windows; needs Chrome, ffmpeg and requirements-dev.txt).

Usage:  python docs/record_demo.py http://127.0.0.1:8000 [scene ...]
        Start the server with CRE_PREDICT_RATE_PER_MIN=0. With scene names, only those are recorded (rehearsal).

Everything on screen is the real app answering real requests. The picture is Chrome's own frame stream, the heartbeat is
the app's own sound, the voice is the Windows speech synthesiser. Captions sit below the picture and never cover it.
Output (git-ignored): demo-video/demo.mp4, demo.srt, chapters.txt."""
import asyncio
import base64
import json
import math
import pathlib
import re
import subprocess
import sys
import time
import wave

import numpy as np
from playwright.async_api import async_playwright

OUT = pathlib.Path(__file__).resolve().parents[1] / 'demo-video'
WORK = OUT / 'work'
URL = (sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8000').rstrip('/')
ONLY = sys.argv[2:]
W, H, STRIP, FPS, RATE = 1920, 960, 120, 30, 48_000
GAP = 0.28   # silence between sentences

# ------------------------------------------------------------------ script: scene -> (chapter, sentences)
SAY = {
    'title': ('Introduction', [
        'Welcome to Coronary Risk Explorer, built for the Multimodal AI Hackathon, Track A.',
        'It estimates the risk of coronary artery disease from routine clinical data, shows it on a 3D heart, and explains every number.',
        'It is for decision support and education only. It is not a diagnostic device.']),
    'hero': ('Landing page', [
        'This is the landing page. The heart is real anatomy, rendered live in the browser with Three.js.',
        'Around it are drifting cells, orbit rings and a pulse of light on every beat. These are decoration, and never encode data.',
        'Cards and buttons respond to the pointer, and clicking the background makes the heart beat.',
        'The speaker button adds a heartbeat sound, in time with the example patient\'s pulse.']),
    'readout': ('A live example patient', [
        'On the right is a real patient from the training data, scored by the real models.',
        'Four estimates are shown: overall coronary disease, and one for each major artery: LAD, LCX and RCA.',
        'The app also says when not to trust a number. For patients aged 60 and over, the RCA model was not clearly better than chance.',
        'Two more cautions flag findings that the models have rarely seen.']),
    'tryit': ('Try it: change a measurement', [
        'The Try it panel runs the models live.',
        'Removing the typical chest pain lowers the estimates.',
        'Lowering the ejection fraction raises them again, and the arteries on the heart are recoloured to match.']),
    'anatomy': ('Three arteries, traced by scrolling', [
        'Scrolling tells the story of the three arteries.',
        'First, the left anterior descending artery, traced from its origin. It supplies the front wall of the heart.',
        'Then the left circumflex, which supplies the side wall. The heart turns towards it, and the others dim.',
        'And the right coronary artery, which supplies the right ventricle and the lower wall.',
        'Each card shows the example estimate, next to how well that model did on unseen patients.']),
    'method': ('Method', [
        'The method, in four steps. 303 patients and 54 routine measurements.',
        'Four separate models, then calibration, so that a 70 percent estimate means about seven in ten similar patients.',
        'And an exact explanation for every estimate.']),
    'explain': ('Explanations', [
        'Every estimate shows its reasons. Red bars raise it, blue bars lower it.',
        'Each bar is that measurement\'s share of the exact SHAP attribution for this patient.']),
    'evidence': ('Evidence', [
        '61 patients were set aside before any modelling, and scored a single time.',
        'Overall disease reached an ROC-AUC of 0.85. The arteries are harder, from 0.70 to 0.79, and the wide intervals are shown openly.']),
    'handoff': ('Into the explorer', [
        'Opening the explorer carries the heart over from one page to the next.',
        'This is the main tool. Patient inputs are on the left, the 3D heart is in the middle, and results are on the right.',
        'The safety note stays visible at all times.']),
    'rotate': ('3D heart: rotate and zoom', [
        'The heart can be rotated freely, and zoomed.',
        'Each artery is coloured by its estimated probability, on one fixed scale. High-risk arteries glow, and light pulses along them like blood flow.']),
    'views': ('Camera views and skeleton', [
        'There are six camera views: anterior, left lateral, inferior, RAO, and posterior.',
        'The chest view adds the real ribs, sternum and spine, with the heart in its true position.',
        'The skeleton and the artery labels can also be switched on and off separately.']),
    'select': ('Selecting an artery', [
        'Hovering over an artery shows its estimate, and clicking it selects it.',
        'The camera turns to that artery and moves in, the others dim, and the label shows the territory it supplies.',
        'The cards and the summary strip select arteries too. Here is the circumflex, and here is the right coronary artery.']),
    'stage': ('Heartbeat, sound and full screen', [
        'The heartbeat switch makes the heart beat at the patient\'s own pulse rate, here 100 beats per minute.',
        'Sound can be added here as well.',
        'Full screen hides the panels, which is useful for teaching.',
        'And the keyboard button lists every shortcut.']),
    'examples': ('Example patients', [
        'Five example patients can be loaded. This one has low estimates.',
        'This one is intermediate, with an overall estimate of 50 percent.',
        'This one points to the right coronary artery.',
        'And this one is high in all three arteries. The app notes that these are training patients, so their estimates look more certain than they would for a new patient.']),
    'edit': ('What-if: editing the patient', [
        'All the measurements can be edited. Search finds any of them by name.',
        'Changing the ejection fraction from 40 to 60 updates every estimate, and small badges show how many points each one moved.',
        'Sections group the inputs, and count the findings that are present or out of range.',
        'Changing typical angina to non-anginal pain takes the overall estimate from 81 to 7 percent.',
        'Body-mass index is worked out automatically from height and weight.']),
    'warnings': ('Warnings about reliability', [
        'The app is honest about its limits. If the patient is 66, a warning appears: the RCA estimate is unreliable from age 60.',
        'Adding diabetes brings a second warning, because the LAD model ranked those patients less well.',
        'A value outside the range seen in training is flagged as well. Here, a systolic pressure of 230.',
        'And because the four models are independent, the app points out when their answers disagree.']),
    'validate': ('Errors and out-of-date results', [
        'Mistakes are caught. An impossible age is refused, next to the field, and the old results are greyed out and marked as out of date.',
        'The same happens if a measurement is missing. Nothing is guessed in its place.',
        'Here the connection is cut on purpose. The old numbers are never shown as if they were current.',
        'When the service is back, the next change brings a fresh result.']),
    'results': ('Results tab', [
        'The results tab shows the overall estimate and one card for each artery.',
        'The mark on each bar is the decision threshold. The text explains how many cases it misses, so that not flagged is never read as healthy.']),
    'threshold': ('Choosing a decision threshold', [
        'The threshold tab lets you choose that trade-off yourself.',
        'Presets favour sensitivity, balance, or specificity.',
        'The slider moves freely, and the numbers below follow: sensitivity, specificity, and predictive values.',
        'Pointing at the chart reads any threshold, and a click applies it. Only the flag changes, never the probability.',
        'Back on the results tab, a notice says that a custom threshold is in use, and one click restores the default.']),
    'xai': ('Explain tab', [
        'The explain tab answers: why this estimate? The strongest factors are listed first.',
        'Pointing at a bar gives its exact value, and highlights the matching input on the left.',
        'Contributions are also added up by clinical domain.',
        'The full table lists all the measurements with typical ranges. It can be filtered by domain and sorted.',
        'Each of the four estimates has its own explanation.']),
    'proof': ('Evidence tab', [
        'The evidence tab holds the validation. Test results with confidence intervals for all four models,',
        'a check that each colour band means what it says,',
        'performance by sex, age and diabetes, including where it is weak,',
        'and the most influential measurements overall.']),
    'keys': ('Keyboard, theme and reset', [
        'Everything works from the keyboard. Keys 1 to 4 choose an estimate, V changes the view, and slash jumps to the search.',
        'There is a light theme, and a dark one.',
        'Reset returns to typical values, for a fresh start.']),
    'api': ('The API', [
        'Behind the page is a documented FastAPI service. Every number you have seen came from it.',
        'One request returns the calibrated estimates, the warnings, and the full explanation.']),
    'phone': ('On a phone', [
        'The same app works on a phone. The landing page adapts to the small screen, and the example patient follows below.',
        'So does the explorer. Here the heart comes first.',
        'Below it are the patient inputs, and then the results.']),
    'end': ('Summary', [
        'To sum up: four calibrated models, exact explanations, a real 3D heart, and clear warnings about what the models cannot do.',
        'The models were trained on 242 patients from one centre, so they still need testing on patients from elsewhere.',
        'Thank you for watching.']),
}

SPOKEN = [(r'\bLAD\b', 'L A D'), (r'\bLCX\b', 'L C X'), (r'\bRCA\b', 'R C A'), (r'\bROC-AUC\b', 'R O C, A U C'), (r'\bRAO\b', 'R A O'),
          (r'\bSHAP\b', 'shap'), (r'Three\.js', 'three J S'), (r'\b3D\b', 'three D'), (r'\bAPI\b', 'A P I'), (r'FastAPI', 'Fast A P I'), (r'\bAI\b', 'A I')]


def synthesise():
    """One wav per sentence, from the offline Windows voice."""
    voices = WORK / 'voice'
    voices.mkdir(parents=True, exist_ok=True)
    jobs = []
    for key, (_, lines) in SAY.items():
        for i, text in enumerate(lines):
            for a, b in SPOKEN:
                text = re.sub(a, b, text)
            jobs.append({'file': str(voices / f'{key}-{i}.wav'), 'text': text})
    (WORK / 'voice.json').write_text(json.dumps(jobs), encoding='utf-8')
    ps = f"""Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SelectVoice('Microsoft Zira Desktop'); $s.Rate = 0
$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo({RATE}, 'Sixteen', 'Mono')
foreach ($j in (Get-Content -Raw -Encoding UTF8 '{WORK / 'voice.json'}' | ConvertFrom-Json)) {{ $s.SetOutputToWaveFile($j.file, $f); $s.Speak($j.text) }}
$s.Dispose()"""
    subprocess.run(['powershell', '-NoProfile', '-Command', ps], check=True)


def read_wav(path):
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    loud = np.flatnonzero(np.abs(x) > 0.004)
    return x[max(0, loud[0] - 900): loud[-1] + 3000]   # trim the synthesiser's silence


# ------------------------------------------------------------------ recording
class Tape:
    """Chrome's frame stream -> constant-rate video. A frame is repeated until the next one arrives."""

    def __init__(self, page, name, size, scale=1):
        self.page, self.path, self.size, self.scale = page, WORK / f'{name}.mkv', size, scale
        self.t0 = self.last = None
        self.count = 0

    async def start(self):
        self.ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', str(FPS), '-c:v', 'mjpeg', '-i', '-',
                                    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14', '-pix_fmt', 'yuv420p',
                                    '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2:in_range=pc:out_range=tv', str(self.path)], stdin=subprocess.PIPE)
        self.cdp = await self.page.context.new_cdp_session(self.page)
        self.cdp.on('Page.screencastFrame', self._frame)
        w, h = (int(v * self.scale) for v in self.size)
        await self.cdp.send('Page.startScreencast', {'format': 'jpeg', 'quality': 92, 'maxWidth': w, 'maxHeight': h, 'everyNthFrame': 1})
        while self.t0 is None:
            await asyncio.sleep(0.02)

    def _frame(self, e):
        asyncio.ensure_future(self._ack(e['sessionId']))
        ts = e['metadata'].get('timestamp') or time.time()
        if self.t0 is None:
            self.t0 = ts
        self._fill(ts)
        self.last = base64.b64decode(e['data'])

    async def _ack(self, sid):
        try:
            await self.cdp.send('Page.screencastFrameAck', {'sessionId': sid})
        except Exception:   # noqa: BLE001, S110 - the page is closing
            pass

    def _fill(self, ts):
        due = int((ts - self.t0) * FPS)
        while self.last and self.count < due:
            self.ff.stdin.write(self.last)
            self.count += 1

    async def stop(self):
        end = time.time()   # before stopping: Chrome can take seconds to answer, which would hold the last picture
        await self.cdp.send('Page.stopScreencast')
        self._fill(end)
        self.ff.stdin.close()
        self.ff.wait()
        return self.count / FPS


# Records what the app sends to the speakers, and draws the pointer (the frame stream does not contain it).
INIT = """(() => {
  const connect = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (to, ...rest) {
    if (to instanceof AudioDestinationNode) {
      const ctx = this.context;
      if (!ctx.__tap) {
        ctx.__tap = ctx.createMediaStreamDestination();
        const rec = new MediaRecorder(ctx.__tap.stream, { audioBitsPerSecond: 192000 }), chunks = [];
        const take = window.__sound = { rec, start: 0 };
        rec.onstart = () => { take.start = Date.now() / 1000; };
        rec.ondataavailable = e => chunks.push(e.data);
        take.done = new Promise(r => { rec.onstop = async () => { const b = new Uint8Array(await new Blob(chunks).arrayBuffer()); let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768)); r(btoa(s)); }; });
        rec.start(500);
      }
      connect.call(this, ctx.__tap);
    }
    return connect.call(this, to, ...rest);
  };
  if (window.__noPointer) return;
  addEventListener('DOMContentLoaded', () => {
    const p = document.createElement('div');
    p.setAttribute('aria-hidden', 'true');
    p.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;width:30px;height:34px;transform:translate(-99px,-99px);filter:drop-shadow(0 2px 5px rgba(0,0,0,.6))';
    p.innerHTML = '<svg viewBox="0 0 24 27" width="30" height="34"><path d="M3 2l16 12.5-7.2.9 4 8-3.3 1.6-3.9-8L3 22z" fill="#fff" stroke="#111" stroke-width="1.5" stroke-linejoin="round"/></svg>';
    document.documentElement.append(p);
    const at = JSON.parse(sessionStorage.getItem('__p') || '[-99,-99]');
    const put = (x, y) => { p.style.transform = `translate(${x - 4}px,${y - 3}px)`; };
    put(...at);
    addEventListener('pointermove', e => { put(e.clientX, e.clientY); }, { capture: true, passive: true });
    addEventListener('pointerdown', e => {
      try { sessionStorage.setItem('__p', JSON.stringify([e.clientX, e.clientY])); } catch {}
      const r = document.createElement('div');
      r.style.cssText = `position:fixed;left:${e.clientX - 19}px;top:${e.clientY - 19}px;width:38px;height:38px;border-radius:50%;border:3px solid #6fe3ff;z-index:2147483646;pointer-events:none`;
      document.documentElement.append(r);
      r.animate([{ transform: 'scale(.3)', opacity: 1 }, { transform: 'scale(1.35)', opacity: 0 }], { duration: 480, easing: 'ease-out' }).onfinish = () => r.remove();
    }, { capture: true, passive: true });
  });
})()"""


class Director:
    def __init__(self):
        self.x, self.y = W * 0.55, H * 0.4
        self.marks = []      # (segment, epoch start, scene, sentence, seconds)
        self.sounds = []     # (segment, epoch start, webm path)
        self.segment = 0
        self.clips = {}

    def voice(self, key, i):
        if (key, i) not in self.clips:
            self.clips[key, i] = read_wav(WORK / 'voice' / f'{key}-{i}.wav')
        return self.clips[key, i]

    def scene(self, key):
        """Lay the scene's sentences on the timeline from now on; `cue(i)` waits for the start of sentence i."""
        t = time.time() + 0.35
        self.starts = []
        for i in range(len(SAY[key][1])):
            d = len(self.voice(key, i)) / RATE
            self.starts.append(t)
            self.marks.append((self.segment, t, key, i, d))
            t += d + GAP
        self.ends = t
        print(f'  {key:10s} {len(self.starts)} sentences, {t - self.starts[0]:.0f} s', flush=True)

    async def cue(self, i, plus=0.0):
        await asyncio.sleep(max(0, self.starts[i] + plus - time.time()))

    async def done(self, plus=0.35):
        late = time.time() - self.ends
        if late > 1.5:
            print(f'     (actions ran {late:.1f} s past the voice)', flush=True)
        await asyncio.sleep(max(0, self.ends + plus - time.time()))

    # -------------------------------------------------- hands
    async def move(self, x, y, seconds=None):
        x0, y0 = self.x, self.y
        dist = math.hypot(x - x0, y - y0)
        seconds = seconds if seconds is not None else min(1.1, 0.28 + dist / 1500)
        begin = time.time()
        while True:
            k = min(1, (time.time() - begin) / max(seconds, 0.01))
            e = k * k * (3 - 2 * k)
            await self.p.mouse.move(x0 + (x - x0) * e, y0 + (y - y0) * e)
            if k >= 1:
                break
            await asyncio.sleep(0.012)
        self.x, self.y = x, y

    async def box(self, sel):
        loc = self.p.locator(sel).first if isinstance(sel, str) else sel
        return await loc.bounding_box()

    async def to(self, sel, fx=0.5, fy=0.5, seconds=None):
        b = await self.box(sel)
        await self.move(b['x'] + b['width'] * fx, b['y'] + b['height'] * fy, seconds)

    async def press(self):
        await self.p.mouse.down()
        await asyncio.sleep(0.07)
        await self.p.mouse.up()

    async def click(self, sel, fx=0.5, fy=0.5):
        await self.to(sel, fx, fy)
        await asyncio.sleep(0.12)
        await self.press()
        await asyncio.sleep(0.15)

    async def drag(self, x, y, seconds=1.0):
        await self.p.mouse.down()
        await self.move(x, y, seconds)
        await self.p.mouse.up()

    async def slide(self, sel, value, seconds=1.4):
        """Drag a range input's handle to `value`."""
        b = await self.box(sel)
        lo, hi, now = await self.p.locator(sel).evaluate('e => [+e.min, +e.max, +e.value]')
        at = lambda v: b['x'] + 8 + (b['width'] - 16) * (v - lo) / (hi - lo)   # noqa: E731
        await self.move(at(now), b['y'] + b['height'] / 2)
        await self.drag(at(value), b['y'] + b['height'] / 2, seconds)

    async def scroll(self, y, seconds=1.6, within=None):
        """Glide the page (or a panel) to `y`."""
        await self.p.evaluate("""([y, ms, sel]) => new Promise(done => { const el = sel ? document.querySelector(sel) : document.scrollingElement; const a = el.scrollTop, t0 = performance.now();
          const f = t => { const k = Math.min(1, Math.max(0, (t - t0) / ms)), e = k < .5 ? 2 * k * k : 1 - (2 - 2 * k) ** 2 / 2; el.scrollTo({ top: a + (y - a) * e, behavior: 'instant' }); k < 1 ? requestAnimationFrame(f) : done(); }; requestAnimationFrame(f); })""",
                              [y, seconds * 1000, within])

    async def top_of(self, sel, offset=0, within=None):
        return await self.p.evaluate("""([s, o, w]) => { const e = document.querySelector(s), b = w ? document.querySelector(w) : null;
          return b ? e.getBoundingClientRect().top - b.getBoundingClientRect().top + b.scrollTop - o : e.getBoundingClientRect().top + scrollY - o; }""", [sel, offset, within])

    async def show(self, sel, offset=150, within='.panel-results', seconds=0.9):
        await self.scroll(await self.top_of(sel, offset, within), seconds, within)

    async def type_into(self, sel, text, per_key=0.11):
        await self.click(sel)
        await self.p.keyboard.press('Control+a')
        await self.p.keyboard.type(text, delay=per_key * 1000)

    async def answered(self):
        """Wait until no estimate is on its way."""
        await asyncio.sleep(0.45)
        for _ in range(150):   # polled from here: the app's security policy forbids evaluated strings
            if await self.p.evaluate("!document.querySelector('.pane.loading') && !document.body.classList.contains('results-stale')"):
                return
            await asyncio.sleep(0.1)

    async def card(self, html):
        """Show a title card on the app's own origin, so that its fonts load."""
        await self.p.route('**/__card', lambda r: r.fulfill(content_type='text/html; charset=utf-8', body=html))
        await self.p.goto(URL + '/__card')

    async def keep_sound(self):
        """Fetch the recorded heartbeat before the page goes away."""
        data = await self.p.evaluate("async () => { const s = window.__sound; if (!s) return null; s.rec.stop(); return [s.start, await s.done]; }")
        if data:
            f = WORK / f'sound-{len(self.sounds)}.webm'
            f.write_bytes(base64.b64decode(data[1]))
            self.sounds.append((self.segment, data[0], f))


CARD = """<!doctype html><html><head><base href="%s/"><link rel="stylesheet" href="vendor/fonts/fonts.css"><style>
body{margin:0;height:100vh;display:grid;place-content:center;justify-items:center;text-align:center;color:#f1f3fa;font:400 25px/1.5 Geist,sans-serif;overflow:hidden;
 background:radial-gradient(45%% 60%% at 50%% 45%%,rgba(255,77,94,.26),transparent),radial-gradient(60%% 70%% at 15%% 90%%,rgba(110,90,255,.24),transparent),#05060a}
h1{font:400 128px/1 "Instrument Serif",serif;letter-spacing:-.025em;margin:34px 0 22px}em{background:linear-gradient(100deg,#ff9a5c,#ff4d5e 45%%,#ff3d9a);-webkit-background-clip:text;color:transparent;padding-right:.06em}
svg{width:760px;overflow:visible}path{fill:none;stroke:#ff4d5e;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:1;filter:drop-shadow(0 0 9px #ff4d5e);animation:d 3.4s ease-in-out infinite}
@keyframes d{0%%{stroke-dashoffset:1}55%%,85%%{stroke-dashoffset:0;opacity:1}100%%{stroke-dashoffset:0;opacity:0}}p{margin:0;color:#b3b9cc;max-width:1300px}.s{font-size:20px;margin-top:40px;color:#9aa3bb}
h1,p{animation:u 1.1s cubic-bezier(.16,1,.3,1) both}p{animation-delay:.25s}.s{animation-delay:.5s}@keyframes u{from{opacity:0;transform:translateY(26px)}}</style></head><body>
<svg viewBox="0 0 320 60"><path pathLength="1" d="M0 36h92l10-12 10 12h22l8 8 14-42 14 54 9-20h30l12-10 13 10h86"/></svg><h1>%s</h1><p>%s</p><p class="s">%s</p></body></html>"""
SAFETY = 'For decision support and education only. Not a diagnostic device or a substitute for clinical assessment or coronary angiography.'


async def find_vessels(browser):
    """Screen points that lie on each artery in the anterior view (same window size, so they hold in the recording)."""
    ctx = await browser.new_context(viewport={'width': W, 'height': H}, color_scheme='dark')
    p = await ctx.new_page()
    await p.goto(URL + '/?effects=full')   # first visit: let the graphics driver compile the effects before filming
    await p.wait_for_timeout(7000)
    await p.goto(URL + '/app.html?effects=full')
    await p.wait_for_selector('#viewer-loading', state='detached', timeout=60_000)
    await p.wait_for_timeout(2500)
    pts = await p.evaluate("""async () => { const c = document.querySelector('#canvas-wrap canvas'), r = c.getBoundingClientRect(), tip = document.querySelector('#vessel-tooltip'), out = {};
      const frame = () => new Promise(f => requestAnimationFrame(f));
      for (let y = r.top + r.height * .32; y < r.top + r.height * .75; y += 16) for (let x = r.left + r.width * .25; x < r.left + r.width * .8; x += 16) {
        c.dispatchEvent(new PointerEvent('pointermove', { clientX: x, clientY: y, bubbles: true })); await frame(); await frame();
        if (!tip.hidden) { const k = /anterior/.test(tip.textContent) ? 'LAD' : /circumflex/.test(tip.textContent) ? 'LCX' : 'RCA'; (out[k] ||= []).push([x, y]); } }
      return out; }""")
    await ctx.close()
    print('artery points:', {k: len(v) for k, v in pts.items()}, flush=True)
    middle = lambda v: sorted(v, key=lambda q: q[1])[len(v) // 2]   # noqa: E731
    return {k: middle(v) for k, v in pts.items()}


# ------------------------------------------------------------------ scenes
async def s_title(d):
    await d.card(CARD % (URL, 'Coronary Risk <em>Explorer</em>', 'Coronary artery disease risk from routine clinical data, artery by artery, on a 3D heart.<br>Multimodal AI Hackathon 2026 · Track A', SAFETY))
    await d.done(0.2)


async def s_hero(d):
    await d.p.goto(URL + '/?effects=full')
    await d.cue(1, 1.0)
    await d.move(1130, 330, 1.6)
    await d.cue(2, 0.2)
    await d.to('#readout', 0.3, 0.2)
    await d.to('#readout', 0.8, 0.5, 0.8)
    await d.move(1000, 200)
    for _ in range(2):
        await d.press()
        await asyncio.sleep(0.8)
    await d.cue(3)
    await d.click('#sound-btn')
    await d.done(1.8)


async def s_readout(d):
    await d.to('#readout-note')
    await d.cue(1, 1.2)
    await d.to('.readout-cad', 0.85)
    for i in (0, 1, 2):
        await d.to(f'#readout-rows li >> nth={i}', 0.8)
        await asyncio.sleep(0.7)
    await d.cue(2)
    await d.to('#readout-warnings p', 0.4)
    await d.cue(3)
    await d.click('#readout-warnings summary', 0.3)
    await asyncio.sleep(0.4)
    await d.scroll(9999, 0.7, '#readout')
    await d.done()
    await d.scroll(0, 0.3, '#readout')
    await d.click('#readout-warnings summary', 0.3)


async def s_tryit(d):
    await d.click('.try-toggle', 0.3)
    await d.scroll(9999, 0.6, '#readout')
    await d.cue(1)
    await d.click('.try-chip[data-id="none"]')
    await asyncio.sleep(1.2)
    await d.scroll(0, 0.6, '#readout')
    await d.cue(2, -0.6)
    await d.scroll(9999, 0.6, '#readout')
    await d.slide('.try-range', 25, 1.8)
    await asyncio.sleep(0.6)
    await d.scroll(0, 0.7, '#readout')
    await d.done(1.0)


async def s_anatomy(d):
    await d.move(1000, 480)
    await d.scroll(await d.top_of('.marquee', 330), 1.8)
    await d.cue(1, -1.4)
    for i, sys_name in enumerate(('LAD', 'LCX', 'RCA'), start=1):
        y = await d.p.evaluate("s => { const r = document.querySelector(`.step[data-sys=${s}]`).getBoundingClientRect(); return r.top + scrollY + r.height / 2 - innerHeight / 2; }", sys_name)
        await d.scroll(y, 1.8)
        left = (d.starts[i + 1] if i < 3 else d.starts[4]) - 1.4 - time.time()
        await d.scroll(y + 170, max(0.8, left))
    await d.cue(4)
    await d.to('.step[data-sys="RCA"] .meta', 0.2)
    await d.to('.step[data-sys="RCA"] .meta', 0.6, seconds=1.5)
    await d.done()


async def s_method(d):
    top = await d.top_of('#method', -40)
    await d.scroll(top, 2.0)
    await d.cue(0, 2.6)
    await d.to('.facts', 0.2)
    await d.cue(1)
    await d.to('.timeline li:nth-of-type(2)', 0.4)
    await asyncio.sleep(1.2)
    await d.to('.timeline li:nth-of-type(3)', 0.4)
    await d.cue(2, -0.6)
    await d.scroll(top + 260, 1.0)
    await d.to('.timeline li:nth-of-type(4)', 0.4)
    await d.done()


async def s_explain(d):
    await d.scroll(await d.top_of('#explain', -30), 1.9)
    await d.to('.key', 0.2)
    await d.cue(1)
    for i in (0, 1, 2, 3):
        await d.to(f'.shap-row >> nth={i}', 0.55)
        await asyncio.sleep(0.55)
    await d.done()


async def s_evidence(d):
    await d.scroll(await d.top_of('#evidence', -90), 1.9)
    await d.cue(1)
    await d.to('.hero-ev', 0.4, 0.45)
    await d.cue(1, 2.8)
    for i in (1, 2, 3):
        await d.to(f'.fp-row >> nth={i}', 0.62, seconds=0.7)
        await asyncio.sleep(0.6)
    await d.done()


async def s_handoff(d):
    await d.scroll(await d.p.evaluate("document.querySelector('.closing').getBoundingClientRect().top + scrollY + 20"), 1.7)
    await asyncio.sleep(0.9)
    await d.keep_sound()
    await d.p.evaluate("localStorage.setItem('heartbeat-sound', 'off'); document.querySelector('.closing .btn').href = 'app.html?effects=full'")
    await d.click('.closing .btn')
    await d.p.wait_for_selector('.panel-results .hero .value', timeout=20_000)
    await d.cue(1, 2.0)
    await d.to('#inputs-title', 0.9)
    await d.cue(1, 4.0)
    await d.move(960, 520)
    await d.cue(1, 5.6)
    await d.to('.panel-results .hero .value')
    await d.cue(2)
    await d.to('.disclaimer', 0.3)
    await d.done()


async def s_rotate(d):
    await d.move(900, 560)
    await d.drag(1180, 520, 1.5)
    await d.drag(780, 600, 1.8)
    await d.move(960, 520, 0.5)
    for step in (-1, 1):
        for _ in range(9):
            await d.p.mouse.wheel(0, 70 * step)
            await asyncio.sleep(0.07)
        await asyncio.sleep(0.3)
    await d.click('#view-buttons [data-view="anterior"]')
    await d.cue(1, 1.6)
    await d.to('#legend .bar', 0.15)
    await d.to('#legend .bar', 0.95, seconds=1.6)
    await d.cue(1, 5.6)
    await d.move(*d.points['LAD'])
    await d.move(1290, 330)
    await d.done()


async def s_views(d):
    for i, v in enumerate(('anterior', 'lateral', 'inferior', 'rao', 'posterior')):
        await d.cue(0, 1.5 + i * 1.15)
        await d.click(f'#view-buttons [data-view="{v}"]')
    await d.cue(1, 0.1)
    await d.click('#view-buttons [data-view="torso"]')
    await asyncio.sleep(1.6)
    await d.move(1000, 480)
    await d.drag(1130, 470, 1.8)
    await d.cue(2)
    await d.click('label:has(#toggle-torso)', 0.2)
    await d.click('#view-buttons [data-view="anterior"]')
    await asyncio.sleep(0.8)
    await d.click('label:has(#toggle-labels)', 0.2)
    await asyncio.sleep(0.7)
    await d.click('label:has(#toggle-labels)', 0.2)
    await d.done()


async def s_select(d):
    await d.move(*d.points['RCA'])
    await asyncio.sleep(1.1)
    await d.move(*d.points['LAD'])
    await d.cue(0, 3.0)
    await d.press()
    await d.cue(1, 4.0)
    await d.move(1290, 330)
    await d.cue(2, 0.4)
    await d.click('.vcard >> nth=1', 0.35, 0.3)
    await d.cue(2, 4.9)
    await d.click('#summary-strip button >> nth=3')
    await d.done(1.2)
    await d.p.keyboard.press('Escape')
    await d.click('#view-buttons [data-view="anterior"]')


async def s_stage(d):
    await d.click('label:has(#toggle-beat)', 0.2)
    await d.cue(1)
    await d.click('#sound-btn')
    await d.cue(2)
    await d.click('#stage-btn')
    await d.cue(2, 1.4)
    await d.move(1000, 560, 0.4)
    await d.drag(1300, 520, 1.6)
    await d.cue(3, -0.5)
    await d.p.keyboard.press('f')
    await asyncio.sleep(0.4)
    await d.click('#keys-btn')
    await d.done(1.2)
    await d.click('#keys-btn')
    await d.click('#sound-btn')
    await d.click('label:has(#toggle-beat)', 0.2)
    await d.click('#view-buttons [data-view="anterior"]')


async def s_examples(d):
    for i, ex in enumerate(('dev-101', 'dev-40', 'dev-196', 'dev-85')):
        await d.cue(i, 1.6 if i == 0 else 0.1)
        await d.to('#example-select', 0.7)
        await d.p.select_option('#example-select', ex)
        await d.answered()
    await d.cue(3, 3.2)
    await d.to('#example-desc', 0.5, 0.7)
    await d.done()
    await d.p.select_option('#example-select', 'dev-83')
    await d.answered()


async def s_edit(d):
    await d.cue(0, 1.6)
    await d.click('.form-search')
    await d.p.keyboard.type('ejection', delay=110)
    await d.cue(1, 0.3)
    await d.type_into('#f-EF_TTE', '60')
    await d.answered()
    await d.to('#summary-strip', 0.12, 1.25)
    await d.to('#summary-strip', 0.9, 1.25, 1.8)
    await d.cue(2)
    await d.click('.nav-chip[data-group="history"]')
    await asyncio.sleep(1.0)
    await d.click('.nav-chip[data-group="symptoms"]')
    await d.cue(3, 0.2)
    await d.click('.chip-radio:has([value="nonanginal"])')
    await d.answered()
    await d.to('.panel-results .hero .value', 0.5)
    await d.cue(4)
    await d.click('.nav-chip[data-group="demo"]')
    await asyncio.sleep(0.5)
    await d.type_into('#f-Weight', '92')
    await d.to('#f-BMI')
    await d.done(0.8)
    await d.type_into('#f-Weight', '54')
    await d.answered()


async def s_warnings(d):
    await d.cue(0, 1.8)
    await d.type_into('#f-Age', '66')
    await d.answered()
    await d.to('.notice.warn', 0.4)
    await d.cue(1)
    await d.click('.nav-chip[data-group="history"]')
    await asyncio.sleep(0.5)
    await d.click('label[for="f-DM"]', 0.1)
    await d.answered()
    await d.to('.notice.warn', 0.4)
    await d.cue(2)
    await d.click('.nav-chip[data-group="symptoms"]')
    await asyncio.sleep(0.6)
    await d.type_into('#f-BP', '230')
    await d.answered()
    await d.to('.notice.warn >> nth=2', 0.4)
    await d.cue(3)
    await d.to('.notice.info', 0.4)
    await d.done()
    await d.type_into('#f-BP', '120')
    await d.answered()


async def s_validate(d):
    await d.click('.nav-chip[data-group="demo"]')
    await asyncio.sleep(0.4)
    await d.cue(0, 1.2)
    await d.type_into('#f-Age', '250')
    await d.p.wait_for_selector('.field.invalid')
    await d.cue(0, 5.0)
    await d.to('#stale-banner', 0.4)
    await d.cue(1, -0.9)
    await d.click('#f-Age')
    await d.p.keyboard.press('Control+a')
    await d.p.keyboard.press('Delete')
    await d.cue(2, -0.6)
    await d.p.route('**/predict', lambda r: r.abort())
    await d.type_into('#f-Age', '54')
    await asyncio.sleep(0.9)
    await d.to('#stale-banner', 0.5)
    await d.p.locator('#form-errors').scroll_into_view_if_needed()
    await d.cue(3, 0.4)
    await d.p.unroute('**/predict')
    await d.p.locator('#f-Age').scroll_into_view_if_needed()
    await d.type_into('#f-Age', '55')
    await d.answered()
    await d.done(0.6)
    await d.p.select_option('#example-select', 'dev-83')
    await d.answered()


async def s_results(d):
    await d.to('.panel-results .hero .value')
    await d.cue(0, 2.4)
    for i in (0, 1):
        await d.to(f'.vcard >> nth={i}', 0.7, 0.3)
        await asyncio.sleep(0.3)
    await d.cue(1, 0.2)
    await d.to('.meter[data-target="Cath"] .thr', seconds=0.8)
    await d.cue(1, 2.8)
    await d.to('.panel-results .section .small.muted', 0.3)
    await d.to('.panel-results .section .small.muted', 0.8, seconds=2.4)
    await d.done()


async def s_threshold(d):
    await d.click('#tab-threshold')
    await d.cue(1)
    for name in ('high_sensitivity', 'balanced', 'high_specificity'):
        b = d.p.locator(f'.op-presets [data-preset="{name}"]')
        if await b.count():
            await d.click(b)
            await asyncio.sleep(0.75)
    await d.cue(2)
    await d.slide('.op-slider', 0.25, 1.6)
    await d.slide('.op-slider', 0.7, 1.6)
    await d.to('.op-stats', 0.3)
    await d.cue(3)
    await d.to('.op-chart', 0.25, 0.5)
    await d.to('.op-chart', 0.62, 0.5, 2.4)
    await d.press()
    await d.cue(4)
    await d.click('#tab-results')
    await d.to('.notice.info .link-btn', seconds=0.8)
    await d.cue(4, 4.6)
    await d.click('.notice.info .link-btn')
    await d.done()


async def s_xai(d):
    await d.click('#tab-explain')
    await d.click('#pane-explain .seg-target button >> nth=1')
    await d.to('.drow >> nth=0', 0.6)
    await d.cue(1)
    for i in (1, 2, 3, 4):
        await d.to(f'.drow >> nth={i}', 0.5)
        await asyncio.sleep(1.0)
    await d.cue(2, -0.7)
    await d.show('#pane-explain .section:nth-of-type(3)')
    await d.cue(3, -0.3)
    await d.show('#pane-explain .section:nth-of-type(4)')
    await d.to('#pane-explain select')
    await d.cue(3, 3.6)
    await d.p.select_option('#pane-explain select', index=1)
    await asyncio.sleep(1.3)
    await d.p.select_option('#pane-explain select', index=0)
    await asyncio.sleep(0.3)
    await d.click('#pane-explain th.sortable >> nth=0')
    await d.cue(4, -0.5)
    await d.scroll(0, 0.8, '.panel-results')
    for i in (0, 2, 3):
        await d.click(f'#pane-explain .seg-target button >> nth={i}')
        await asyncio.sleep(0.7)
    await d.done()
    await d.p.keyboard.press('4')   # the evidence tab then shows the artery with the weakest group


async def s_proof(d):
    await d.click('#tab-evidence')
    await asyncio.sleep(0.6)
    await d.to('#pane-evidence tr:nth-child(2)', 0.5)
    await d.cue(1, -0.3)
    for i in (2, 3, 4):
        await d.show(f'#pane-evidence > .section:nth-of-type({i})')
        if i < 4:
            await d.cue(i, -0.3)
    await d.done(1.0)
    await d.scroll(0, 0.7, '.panel-results')


async def s_keys(d):
    await d.click('#tab-results')
    await d.move(1290, 330)
    await d.p.evaluate('document.activeElement.blur()')
    for i, k in enumerate('2341'):
        await d.cue(0, 2.2 + i * 0.95)
        await d.p.keyboard.press(k)
    for _ in range(2):
        await asyncio.sleep(0.9)
        await d.p.keyboard.press('v')
    await asyncio.sleep(0.7)
    await d.p.keyboard.press('/')
    await d.p.keyboard.type('chol', delay=120)
    await d.cue(1)
    await d.p.keyboard.press('Escape')
    await d.click('#theme-toggle')
    await asyncio.sleep(2.0)
    await d.click('#theme-toggle')
    await d.cue(2)
    await d.p.locator('.form-search').fill('')
    await d.click('#view-buttons [data-view="anterior"]')
    await d.click('#reset-btn')
    await d.answered()
    await d.done(0.8)
    await d.keep_sound()


async def s_api(d):
    await d.p.goto(URL + '/docs')
    await d.p.wait_for_selector('.opblock', timeout=20_000)
    await d.move(700, 420)
    await d.cue(0, 2.6)
    await d.scroll(260, 1.4)
    await d.cue(1)
    await d.click(d.p.locator('.opblock-post .opblock-summary').first, 0.3)
    await asyncio.sleep(0.6)
    await d.p.locator('.opblock-post').first.evaluate('e => window.__y = e.getBoundingClientRect().top + scrollY - 40')
    await d.scroll(await d.p.evaluate('window.__y'), 1.0)
    await d.done()


async def s_phone(d):
    await d.cue(0, 3.4)
    await d.scroll(await d.top_of('#readout', 90), 1.8)
    await d.cue(1, -1.2)
    await d.p.goto(URL + '/app.html?effects=full')
    await d.p.wait_for_selector('.panel-results .hero .value')
    await d.cue(2, 0.2)
    await d.scroll(await d.top_of('.panel-inputs', 20), 1.3)
    await asyncio.sleep(0.7)
    await d.scroll(await d.top_of('.panel-results', 20), 1.5)
    await d.done(0.8)


async def s_end(d):
    await d.card(CARD % (URL, 'Coronary risk, <em>explained.</em>', 'Four calibrated models · exact SHAP explanations · real 3D anatomy · honest about its limits<br>Anatomy: BodyParts3D © DBCLS, CC BY 4.0 · Data: Z-Alizadeh Sani, UCI Machine Learning Repository', SAFETY))
    await d.done(1.5)


async def record():
    d = Director()
    segments = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel='chrome', headless=False, args=[
            '--window-position=-3200,0', '--mute-audio', '--autoplay-policy=no-user-gesture-required', '--disable-backgrounding-occluded-windows',
            '--disable-renderer-backgrounding', '--hide-scrollbars'])
        d.points = await find_vessels(browser)
        plan = [('main', [k for k in SAY if k not in ('phone', 'end')]), ('phone', ['phone']), ('end', ['end'])]
        for name, keys in plan:
            keys = [k for k in keys if not ONLY or k in ONLY]
            if not keys:
                continue
            phone = name == 'phone'
            size = (390, 844) if phone else (W, H)
            ctx = await browser.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2 if phone else 1, color_scheme='dark',
                                            is_mobile=phone, has_touch=phone)
            await ctx.add_init_script(('window.__noPointer = true;' if phone else '') + INIT)
            d.p = await ctx.new_page()
            errors = []
            d.p.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            d.segment = len(segments)
            if ONLY and name == 'main' and keys[0] not in ('title', 'hero'):   # rehearsal: start where the scene expects to be
                await d.p.goto(URL + ('/?effects=full' if list(SAY).index(keys[0]) < list(SAY).index('rotate') else '/app.html?effects=full'))
                await d.p.wait_for_timeout(5000)
            if phone:   # opened before the camera runs, so that the section does not begin with a blank screen
                await d.p.goto(URL + '/?effects=full')
                await d.p.wait_for_timeout(6000)
            tape = Tape(d.p, name, size, 2 if phone else 1)
            await tape.start()
            print(name, flush=True)
            for k in keys:
                d.scene(k)
                try:
                    await globals()[f's_{k}'](d)
                except Exception as e:   # noqa: BLE001 - finish the take and report every broken scene at once
                    print(f'     SCENE FAILED {k}: {str(e)[:300]}', flush=True)
                    await d.done()
            seconds = await tape.stop()
            segments.append({'path': tape.path, 't0': tape.t0, 'seconds': seconds, 'phone': phone})
            print(f'{name}: {seconds:.1f} s, page errors: {errors}', flush=True)
            await ctx.close()
        await browser.close()
    return d, segments


# ------------------------------------------------------------------ edit: sound, captions, picture
def stamp(t, sep=','):
    ms = max(0, round(t * 1000))
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}'


def edit(d, segments):
    offset, total = [], 0.0
    for s in segments:
        offset.append(total)
        total += s['seconds']
    where = lambda seg, epoch: offset[seg] + epoch - segments[seg]['t0']   # noqa: E731
    total = min(total, where(d.marks[-1][0], d.marks[-1][1]) + d.marks[-1][4] + 2.5)   # do not hold the last picture

    voice = np.zeros(int((total + 1) * RATE), np.float32)
    for seg, t, key, i, _ in d.marks:
        x, a = d.voice(key, i), int(where(seg, t) * RATE)
        voice[a:a + len(x)] += x[:max(0, len(voice) - a)]
    heart = np.zeros_like(voice)
    for seg, t, f in d.sounds:
        raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', str(f), '-f', 'f32le', '-ac', '1', '-ar', str(RATE), '-'], capture_output=True, check=True).stdout
        x, a = np.frombuffer(raw, np.float32), int(where(seg, t) * RATE)
        x = x[max(0, -a):]
        a = max(0, a)
        heart[a:a + len(x)] += x[:max(0, len(heart) - a)]
    duck = np.convolve((np.abs(voice[::480]) > 0.01).astype(np.float32), np.ones(30) / 30, 'same')
    gain = 0.75 - 0.45 * np.clip(np.interp(np.arange(len(heart)), np.arange(len(duck)) * 480, duck), 0, 1)
    mix = np.clip(voice * 0.95 + heart * gain, -1, 1)
    with wave.open(str(WORK / 'mix.wav'), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())

    style = 'Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding'
    ass = [f'[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H + STRIP}\nWrapStyle: 0\n\n[V4+ Styles]\nFormat: Name, {style}',
           'Style: Cap,Segoe UI,31,&H00FAF3F1,&H00000000,&H00000000,0,1,0,0,5,60,60,0,1',
           'Style: Chap,Segoe UI Semibold,20,&H005E4DFF,&H00000000,&H00000000,0,1,0,0,5,60,60,0,1',
           '\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    at = lambda t: stamp(t, '.')[1:-1]   # noqa: E731
    srt, chapters, cues = [], [], [(where(m[0], m[1]), m[4], m[2], m[3]) for m in d.marks]
    for n, (t, dur, key, i) in enumerate(cues):
        end = min(t + dur + 0.6, cues[n + 1][0] - 0.02 if n + 1 < len(cues) else total)
        chapter, lines = SAY[key]
        ass.append(f'Dialogue: 0,{at(t)},{at(end)},Cap,,0,0,0,,{{\\pos({W // 2},{H + 73})\\fad(120,80)}}{lines[i]}')
        srt.append(f'{n + 1}\n{stamp(t)} --> {stamp(end)}\n{lines[i]}\n')
        if i == 0:
            nxt = next((c[0] for c in cues[n + 1:] if c[3] == 0), total)
            begin = t - 0.3 if chapters else 0
            ass.append(f'Dialogue: 0,{at(begin)},{at(nxt - 0.32)},Chap,,0,0,0,,{{\\pos({W // 2},{H + 23})}}{chapter.upper()}')
            chapters.append(f'{int(begin) // 60}:{int(begin) % 60:02d} {chapter}')
    (WORK / 'captions.ass').write_text('\n'.join(ass), encoding='utf-8')
    (OUT / 'demo.srt').write_text('\n'.join(srt), encoding='utf-8')
    (OUT / 'chapters.txt').write_text('\n'.join(chapters) + '\n', encoding='utf-8')

    inputs, graph = [], []
    for i, s in enumerate(segments):
        inputs += ['-i', str(s['path'])]
        fit = f'scale=-2:{H - 40}:flags=lanczos,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x0b0d16' if s['phone'] else f'scale={W}:{H}:flags=lanczos'
        graph.append(f'[{i}:v]{fit},setsar=1,fps={FPS}[v{i}]')
    graph.append(''.join(f'[v{i}]' for i in range(len(segments))) + f'concat=n={len(segments)}:v=1[c]')
    graph.append(f'[c]pad={W}:{H + STRIP}:0:0:color=0x05060a,drawbox=x=0:y={H}:w={W}:h=2:color=0x2a2f45:t=fill,ass=captions.ass,'
                 f'fade=in:0:15,fade=out:st={total - 1:.2f}:d=1[v]')
    graph.append(f'[{len(segments)}:a]loudnorm=I=-16:TP=-1.5:LRA=11,afade=out:st={total - 1:.2f}:d=1[a]')
    target = OUT / ('rehearsal.mp4' if ONLY else 'demo.mp4')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', *inputs, '-i', 'mix.wav', '-filter_complex', ';'.join(graph), '-map', '[v]', '-map', '[a]',
                    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-t', f'{total:.2f}', '-movflags', '+faststart',
                    str(target)], check=True, cwd=WORK)
    print(f'{target}  {total / 60:.1f} min  {target.stat().st_size / 1e6:.0f} MB')


if __name__ == '__main__':
    WORK.mkdir(parents=True, exist_ok=True)
    synthesise()
    edit(*asyncio.run(record()))
