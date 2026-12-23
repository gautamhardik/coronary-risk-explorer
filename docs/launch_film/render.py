"""Photographs the launch film frame by frame in Chrome and encodes it with the mix.
Usage: python render.py FILM_DIR stills 1 4.5 12.3 ...      contact stills in FILM_DIR/stills
       python render.py FILM_DIR film [workers] [from to]   the film, FILM_DIR/launch.mp4"""
import asyncio
import base64
import ctypes
import functools
import hashlib
import http.server
import json
import pathlib
import subprocess
import sys
import threading
import time

from playwright.async_api import async_playwright

HERE = pathlib.Path(__file__).resolve().parent
FRONT = HERE.parents[1] / 'frontend'
FILM = pathlib.Path(sys.argv[1]).resolve()
TL = json.loads((HERE / 'timeline.json').read_text(encoding='utf-8'))
FPS = TL['fps']


class Files(http.server.SimpleHTTPRequestHandler):
    """The app's frontend, with this folder at /film/ and the footage at /clips/."""
    protocol_version = 'HTTP/1.1'

    def translate_path(self, path):
        path = path.split('?')[0].lstrip('/')
        for prefix, root in (('film/', HERE), ('clips/', FILM / 'clips')):
            if path.startswith(prefix):
                return str(root / path[len(prefix):])
        return str(HERE / 'film.html') if path == 'film.html' else str(FRONT / path)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, *_):
        pass


def free_gb():
    class Status(ctypes.Structure):
        _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(f, ctypes.c_ulonglong) for f in ('total', 'free', 'a', 'b', 'c', 'd', 'e')]
    m = Status(length=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.free / 1e9


async def open_film(pw, port, errors):
    b = await pw.chromium.launch(channel='chrome', headless=False, args=[
        '--window-position=-3200,0', '--hide-scrollbars', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding', '--force-color-profile=srgb'])
    c = await b.new_context(viewport={'width': 1920, 'height': 1080}, device_scale_factor=1)
    p = await c.new_page()
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.on('console', lambda m: errors.append(m.text) if m.type in ('error', 'warning') else None)
    await p.goto(f'http://127.0.0.1:{port}/film.html')
    for _ in range(600):
        if errors and any('Error' in e for e in errors) or await p.evaluate("document.documentElement.dataset.ready === '1'"):
            break
        await asyncio.sleep(0.2)
    return b, p, await c.new_cdp_session(p)


async def photo(p, cdp, t, quality=95):
    await p.evaluate('t => window.film.seek(t)', t)
    r = await cdp.send('Page.captureScreenshot', {'format': 'jpeg', 'quality': quality, 'optimizeForSpeed': True})
    return base64.b64decode(r['data'])


async def main():
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Files, directory=str(FRONT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    errors, mode = [], sys.argv[2]
    async with async_playwright() as pw:
        if mode == 'stills':
            (FILM / 'stills').mkdir(exist_ok=True)
            b, p, cdp = await open_film(pw, server.server_port, errors)
            print('page:', sorted(set(errors))[:6] or 'no errors', flush=True)
            t0 = time.time()
            for i, t in enumerate(sys.argv[3:]):
                (FILM / 'stills' / f'{i:03d}.jpg').write_bytes(await photo(p, cdp, float(t)))
            print(f'{(time.time() - t0) / max(1, len(sys.argv) - 3):.2f} s a frame', sorted(set(errors))[:6])
            await b.close()
            return
        workers = int(sys.argv[3]) if len(sys.argv) > 3 else 3
        first, last = (round(float(v) * FPS) for v in sys.argv[4:6]) if len(sys.argv) > 5 else (0, round(TL['total'] * FPS))
        # Short sections, each in a fresh browser, so memory cannot build up. Finished sections are kept until the film's source
        # changes, and an interrupted render carries on where it stopped.
        source = hashlib.sha256(b''.join((HERE / f).read_bytes() for f in ('film.js', 'film.css', 'film.html', 'data.json'))
                                + json.dumps([TL['scenes'], TL['total'], [e['t'] for e in TL['sfx'] if e['type'] == 'heartbeat']]).encode()).hexdigest()[:8]
        parts = [(n, min(n + 240, last)) for n in range(first, last, 240)]
        name = lambda c: f'part-{source}-{c[0]:05d}-{c[1]:05d}.mkv'   # noqa: E731
        todo = [c for c in parts if not (FILM / name(c)).exists()]
        total, done, t0 = sum(b - a for a, b in todo), 0, time.time()
        print(f'{total} frames to photograph', flush=True)

        async def work():
            nonlocal done
            while todo:
                if free_gb() < 4:
                    print(f'only {free_gb():.1f} GB of memory free: stopping, run again to carry on', flush=True)
                    todo.clear()
                    return
                c = todo.pop(0)
                tmp = FILM / f'tmp-{c[0]}.mkv'
                ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', str(FPS), '-c:v', 'mjpeg', '-i', '-', '-c:v', 'libx264',
                                       '-preset', 'veryfast', '-crf', '10', '-vf', 'scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p', str(tmp)], stdin=subprocess.PIPE)
                b, p, cdp = await open_film(pw, server.server_port, errors)
                for n in range(*c):
                    ff.stdin.write(await photo(p, cdp, n / FPS))
                    done += 1
                await b.close()
                ff.stdin.close()
                await asyncio.to_thread(ff.wait)
                tmp.rename(FILM / name(c))
                print(f'{done}/{total} frames, {time.time() - t0:.0f} s, {free_gb():.1f} GB free', flush=True)
        await asyncio.gather(*(work() for _ in range(workers)))
        print('page messages:', sorted(set(errors))[:6] or 'none')
    if any(not (FILM / name(c)).exists() for c in parts):
        sys.exit('not finished')
    (FILM / 'parts.txt').write_text(''.join(f"file '{name(c)}'\n" for c in parts))
    sound = ['-ss', str(first / FPS), '-i', 'mix.wav'] if (FILM / 'mix.wav').exists() else []
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', 'parts.txt', *sound, '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-maxrate', '18M', '-bufsize', '36M',
                    '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
                    *(['-af', 'loudnorm=I=-14:TP=-1.2:LRA=9', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-shortest'] if sound else []), '-movflags', '+faststart', 'launch.mp4'], check=True, cwd=FILM)
    print('wrote', FILM / 'launch.mp4')


asyncio.run(main())
