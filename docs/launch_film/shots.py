"""App footage for the launch film. The page's clock is stepped by hand, one frame at a time, so every shot is a smooth
60 fps whatever the speed of the machine. The app and its answers are real.
Usage: python shots.py http://127.0.0.1:8000 FILM_DIR [shot ...]        Writes FILM_DIR/clips/<shot>/00000.jpg"""
import asyncio
import base64
import json
import pathlib
import sys
import time

from playwright.async_api import async_playwright

URL, FILM = sys.argv[1].rstrip('/'), pathlib.Path(sys.argv[2])
FPS = 60
CURSOR = """addEventListener('DOMContentLoaded', () => {
  if (window.__noPointer) return;
  const p = document.createElement('div');
  p.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;width:38px;height:43px;transform:translate(-99px,-99px);filter:drop-shadow(0 3px 7px rgba(0,0,0,.65))';
  p.innerHTML = '<svg viewBox="0 0 24 27" width="38" height="43"><path d="M3 2l16 12.5-7.2.9 4 8-3.3 1.6-3.9-8L3 22z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  document.documentElement.append(p);
  addEventListener('pointermove', e => { p.style.transform = `translate(${e.clientX - 5}px,${e.clientY - 3}px)`; }, true);
})"""
# CSS animations and transitions do not follow the fake clock, so they are paused and moved along with it.
STEP = """ms => { for (const a of document.getAnimations()) {
  if (a.__t === undefined) { a.__t = 0; a.pause(); }
  a.__t += ms;
  const end = a.effect ? a.effect.getComputedTiming().endTime : 0;
  if (a.__t >= end && end !== Infinity) { try { a.finish(); } catch { a.cancel(); } } else a.currentTime = a.__t;
} }"""


class Shot:
    def __init__(self, page, name):
        self.p, self.n, self.dir = page, 0, FILM / 'clips' / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.x, self.y, self.glide = 900, 520, None

    async def tick(self):
        """Advance the page by one frame without filming it."""
        ms = 1000 / FPS
        if self.glide:
            x0, y0, x1, y1, k, n = self.glide
            k += 1
            e = k / n
            e = e * e * (3 - 2 * e)
            self.x, self.y = x0 + (x1 - x0) * e, y0 + (y1 - y0) * e
            await self.p.mouse.move(self.x, self.y)
            self.glide = None if k >= n else (x0, y0, x1, y1, k, n)
        self.owed = getattr(self, 'owed', 0) + ms
        whole = int(self.owed)
        self.owed -= whole
        await self.p.clock.run_for(whole)
        await self.p.evaluate(STEP, ms)

    async def skip(self, seconds):
        for _ in range(int(seconds * FPS)):
            await self.tick()

    async def film(self, seconds):
        for _ in range(round(seconds * FPS)):
            await self.tick()
            r = await self.cdp.send('Page.captureScreenshot', {'format': 'jpeg', 'quality': 92, 'optimizeForSpeed': True})
            (self.dir / f'{self.n:05d}.jpg').write_bytes(base64.b64decode(r['data']))
            self.n += 1

    async def film_until(self, seconds_from_start):
        await self.film(max(0, seconds_from_start - self.n / FPS))

    def go(self, x, y, seconds):
        self.glide = (self.x, self.y, x, y, 0, max(1, round(seconds * FPS)))

    async def to(self, sel, seconds, fx=0.5, fy=0.5):
        b = await self.p.locator(sel).first.bounding_box()
        self.go(b['x'] + b['width'] * fx, b['y'] + b['height'] * fy, seconds)

    async def answer(self):
        """Real time for the real service: wait for the estimate that belongs to the present inputs."""
        for _ in range(24):   # the page waits 300 ms for more typing before it asks
            await self.tick()
        for _ in range(200):
            if await self.p.evaluate("!document.querySelector('.pane.loading')"):
                return
            await asyncio.sleep(0.05)

    async def open(self, path, ready):
        await self.p.goto(URL + path)
        for _ in range(900):
            await self.p.clock.run_for(50)
            if await self.p.locator(ready).count():
                break
            await asyncio.sleep(0.03)
        await asyncio.sleep(1.5)
        for _ in range(60):
            await self.p.clock.run_for(50)
            await self.p.evaluate(STEP, 50)
            await asyncio.sleep(0.02)

    async def explorer(self):
        await self.open('/app.html?effects=full', '.panel-results .hero .value')
        for _ in range(300):
            if not await self.p.locator('#viewer-loading').count():
                break
            await self.p.clock.run_for(50)
            await asyncio.sleep(0.05)
        await asyncio.sleep(1)
        await self.skip(1.6)


async def reveal(s):
    """The explorer with its opening patient, then a slow drag of the heart."""
    await s.explorer()
    s.go(860, 470, 0.4)
    await s.film(0.6)
    await s.p.mouse.down()
    s.go(1010, 455, 2.6)
    await s.film(2.8)
    await s.p.mouse.up()
    await s.film(1.2)


async def views(s):
    await s.explorer()
    await s.p.click('#view-buttons [data-view="torso"]')   # loads the skeleton once, off camera
    await asyncio.sleep(2.5)
    await s.skip(1)
    await s.p.click('#view-buttons [data-view="anterior"]')
    await s.p.keyboard.press('f')
    s.go(1500, 860, 0.1)
    await s.skip(1.5)
    for i, v in enumerate(('lateral', 'posterior', 'rao', 'anterior', 'torso')):
        await s.p.evaluate("v => document.querySelector(`#view-buttons [data-view=${v}]`).click()", v)
        await s.film_until(i + 1)
    s.go(760, 500, 0.1)
    await s.film(0.2)
    await s.p.mouse.down()
    s.go(1000, 480, 2.4)
    await s.film(2.6)
    await s.p.mouse.up()
    await s.film(0.6)


async def whatif(s):
    await s.explorer()
    await s.p.locator('.form-search').fill('ejection')
    await s.skip(0.5)
    await s.to('#f-EF_TTE', 0.6, 0.4)
    await s.film(0.9)
    await s.p.click('#f-EF_TTE')
    await s.p.keyboard.press('Control+a')
    await s.film(0.15)
    for c in '60':
        await s.p.keyboard.type(c)
        await s.film(0.1)
    await s.answer()
    await s.film_until(3.0)
    await s.p.evaluate("() => document.querySelector('.nav-chip[data-group=symptoms]').click()")
    await s.film(0.4)
    await s.to('.chip-radio:has([value="nonanginal"])', 0.55)
    await s.film(0.7)
    await s.p.click('.chip-radio:has([value="nonanginal"])')
    await s.answer()
    await s.film_until(8.0)


async def explain(s):
    await s.explorer()
    await s.p.keyboard.press('2')
    await s.skip(1.2)
    await s.p.click('#tab-explain')
    await s.film(0.7)
    for i in (0, 1, 2, 4):
        await s.to(f'.drow >> nth={i}', 0.5, 0.62)
        await s.film(1.15)
    await s.film(1.0)


async def threshold(s):
    await s.explorer()
    await s.p.click('#tab-threshold')
    await s.skip(0.8)
    b = await s.p.locator('.op-slider').bounding_box()
    at = lambda v: b['x'] + 8 + (b['width'] - 16) * v   # noqa: E731
    y = b['y'] + b['height'] / 2
    s.go(at(0.56), y, 0.5)
    await s.film(0.6)
    await s.p.mouse.down()
    s.go(at(0.2), y, 1.3)
    await s.film(1.4)
    s.go(at(0.8), y, 1.7)
    await s.film(1.9)
    await s.p.mouse.up()
    await s.film(0.6)


async def warning(s):
    await s.explorer()
    await s.p.select_option('#example-select', 'dev-85')
    await s.answer()
    await s.p.select_option('#example-select', 'dev-83')
    await s.answer()
    await s.skip(1)
    await s.to('#f-Age', 0.5, 0.4)
    await s.film(0.7)
    await s.p.click('#f-Age')
    await s.p.keyboard.press('Control+a')
    for c in '66':
        await s.p.keyboard.type(c)
        await s.film(0.14)
    await s.answer()
    await s.film(0.5)
    await s.to('.notice.warn', 0.7, 0.3)
    await s.film_until(5.5)


async def theme(s):
    await s.explorer()
    await s.p.click('#toggle-beat')
    await s.film(1.0)
    await s.p.evaluate("() => document.querySelector('#theme-toggle').click()")
    await s.film(1.5)
    await s.p.evaluate("() => document.querySelector('#theme-toggle').click()")
    await s.film(1.0)


async def landing(s):
    await s.open('/?effects=full', '.try-toggle')
    await asyncio.sleep(2)
    await s.skip(3)
    await s.film(1.2)
    top = await s.p.evaluate("document.querySelector('.step[data-sys=LAD]').getBoundingClientRect().top + scrollY - 120")
    for i in range(int(3.2 * FPS)):
        k = (i + 1) / (3.2 * FPS)
        await s.p.evaluate("y => window.scrollTo({ top: y, behavior: 'instant' })", top * k * k * (3 - 2 * k))
        await s.film(1 / FPS)
    await s.film(1.0)


async def phone(s):
    await s.explorer()
    await s.film(1.2)
    end = await s.p.evaluate("document.querySelector('.panel-results').getBoundingClientRect().top + scrollY - 14")
    for i in range(int(2.4 * FPS)):
        k = (i + 1) / (2.4 * FPS)
        await s.p.evaluate("y => window.scrollTo({ top: y, behavior: 'instant' })", end * k * k * (3 - 2 * k))
        await s.film(1 / FPS)
    await s.film(0.8)


SHOTS = {f.__name__: f for f in (reveal, views, whatif, explain, threshold, warning, theme, landing, phone)}


async def main():
    names = sys.argv[3:] or list(SHOTS)
    async with async_playwright() as pw:
        b = await pw.chromium.launch(channel='chrome', headless=False, args=[
            '--window-position=-3200,0', '--mute-audio', '--hide-scrollbars', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding'])
        for name in names:
            ph = name == 'phone'
            c = await b.new_context(viewport={'width': 390, 'height': 844} if ph else {'width': 1600, 'height': 900},
                                    device_scale_factor=2 if ph else 1.6, color_scheme='dark', is_mobile=ph, has_touch=ph)
            await c.add_init_script(('window.__noPointer = true;' if ph else '') + CURSOR)
            p = await c.new_page()
            await p.clock.install()
            s = Shot(p, name)
            s.cdp = await c.new_cdp_session(p)
            t = time.time()
            await SHOTS[name](s)
            (s.dir / 'info.json').write_text(json.dumps({'frames': s.n, 'fps': FPS}))
            print(f'{name}: {s.n} frames, {s.n / FPS:.1f} s of film in {time.time() - t:.0f} s', flush=True)
            await c.close()
        await b.close()


asyncio.run(main())
