"""Original score, sound effects and final mix of the launch film. Everything is synthesised here; no samples.
Usage: python score.py FILM_DIR      reads timeline.json (this folder) and FILM_DIR/voice, writes FILM_DIR/mix.wav + stems"""
import hashlib
import json
import pathlib
import sys

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

SR = 48_000
HERE = pathlib.Path(__file__).parent
rng = np.random.default_rng(7)


def t_(sec):
    return np.arange(int(sec * SR)) / SR


def filt(x, kind, hz, order=2):
    return sosfilt(butter(order, np.asarray(hz) / (SR / 2), kind, output='sos'), x, axis=0)


def sweep_lp(x, hz):
    """One-pole low-pass (twice) whose cutoff follows the curve `hz`; processed in short blocks."""
    out, n = np.empty_like(x), 256
    a, b = 0.0, 0.0
    k = 1 - np.exp(-2 * np.pi * hz / SR)
    for i in range(0, len(x), n):
        g = k[i]
        for j in range(i, min(i + n, len(x))):
            a += g * (x[j] - a)
            b += g * (a - b)
            out[j] = b
    return out


def env(n, a, d, power=1.0):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-np.maximum(0, t - a) / d) ** power


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def saw(f, n, phase):
    p = (phase + f * np.arange(n) / SR) % 1
    dt = f / SR   # polyBLEP: no harsh aliasing
    y = 2 * p - 1
    lo, hi = p < dt, p > 1 - dt
    x = p[lo] / dt
    y[lo] -= x + x - x * x - 1
    x = (p[hi] - 1) / dt
    y[hi] -= x * x + x + x + 1
    return y


def stereo(x, pan=0.0):
    a = (pan + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], 1) * 1.2


class Track:
    def __init__(self, seconds):
        self.x = np.zeros((int(seconds * SR), 2), np.float64)

    def add(self, t, y, gain=1.0, pan=0.0):
        if y.ndim == 1:
            y = stereo(y, pan)
        i = int(round(t * SR))
        if i < 0:
            y, i = y[-i:], 0
        n = min(len(y), len(self.x) - i)
        if n > 0:
            self.x[i:i + n] += y[:n] * gain


def reverb_ir(seconds, damp, predelay=0.02):
    t = t_(seconds)
    ir = np.stack([rng.standard_normal(len(t)), rng.standard_normal(len(t))], 1) * np.exp(-t * 6.9 / seconds)[:, None]
    ir = filt(filt(ir, 'low', damp), 'high', 180)
    ir = np.concatenate([np.zeros((int(predelay * SR), 2)), ir])
    return ir / np.sqrt((ir ** 2).sum(0))


def wet(x, ir):
    return np.stack([fftconvolve(x[:, c], ir[:, c])[:len(x)] for c in (0, 1)], 1)


# ------------------------------------------------------------------ instruments
def pad_note(m, dur, bright):
    n = int((dur + 1.6) * SR)
    y = np.zeros((n, 2))
    for d in (-0.13, -0.08, -0.03, 0.02, 0.07, 0.12):
        y += stereo(saw(hz(m + d), n, rng.random()), d * 7)
    e = np.minimum(1, np.arange(n) / (0.7 * SR)) * np.minimum(1, (n - np.arange(n)) / (1.6 * SR))
    lfo = 1 + 0.08 * np.sin(2 * np.pi * 0.23 * np.arange(n) / SR + m)
    return filt(y, 'low', bright, 2) * (e * lfo)[:, None] * 0.05


def pluck(m, bright=1.0):
    n = int(0.7 * SR)
    t = np.arange(n) / SR
    f = hz(m)
    y = np.sin(2 * np.pi * f * t + 1.9 * bright * np.exp(-t * 16) * np.sin(2 * np.pi * 2 * f * t)) * np.exp(-t * 7)
    return y * np.minimum(1, t / 0.003) * 0.2


def keys(m, dur=3.2):
    """Soft felt piano: a few inharmonic partials and a hammer knock."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f, y = hz(m), np.zeros(n)
    for k, a in enumerate((1, 0.5, 0.22, 0.1, 0.05), 1):
        fk = f * k * np.sqrt(1 + 0.0004 * k * k)
        y += a * np.sin(2 * np.pi * fk * t + k) * np.exp(-t * (0.9 + 0.55 * k) * (f / 262) ** 0.4)
    knock = filt(rng.standard_normal(n), 'low', 900) * np.exp(-t * 90) * 0.12
    return (y * np.minimum(1, t / 0.006) + knock) * 0.17


def bass(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = np.sin(2 * np.pi * hz(m) * t) + 0.25 * np.sin(4 * np.pi * hz(m) * t)
    return np.tanh(1.3 * y) * np.minimum(1, t / 0.02) * np.minimum(1, (n - np.arange(n)) / (0.05 * SR)) * 0.3


def kick(depth=1.0):
    t = t_(0.42)
    f = 46 + 95 * np.exp(-t * 34)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8.5)
    return (y + 0.18 * filt(rng.standard_normal(len(t)), 'high', 2500) * np.exp(-t * 260)) * 0.62 * depth


def clap():
    t = t_(0.35)
    e = sum(np.exp(-np.maximum(0, t - d) * 240) * (t >= d) for d in (0, 0.011, 0.023)) * 0.5 + np.exp(-t * 17) * 0.55
    return filt(rng.standard_normal(len(t)), 'bandpass', [900, 5200]) * e * 0.22


def hat(open_=False):
    t = t_(0.28 if open_ else 0.07)
    return filt(rng.standard_normal(len(t)), 'high', 7800) * np.exp(-t * (15 if open_ else 75)) * 0.085


def heartbeat(gain=1.0):
    n = int(0.75 * SR)
    y = np.zeros(n)
    for at, f0, a in ((0, 58, 1), (0.24, 72, 0.7)):
        t = t_(0.3)
        s = np.sin(2 * np.pi * np.cumsum(f0 * (0.75 + 0.6 * np.exp(-t * 26))) / SR) * np.exp(-t * 15) * np.minimum(1, t / 0.006)
        s += 0.35 * np.sin(2 * np.pi * 2.1 * f0 * t) * np.exp(-t * 26) + 0.1 * filt(rng.standard_normal(len(t)), 'low', 500) * np.exp(-t * 40)
        i = int(at * SR)
        y[i:i + len(s)] += s * a
    return y * 0.75 * gain


# ------------------------------------------------------------------ effects: name -> (sound, seconds before its accent)
def whoosh(dur=0.8, lo=300, hi=5200, rise=0.62):
    t = t_(dur)
    k = t / dur
    shape = np.where(k < rise, (k / rise) ** 2.4, np.exp(-(k - rise) * 9))
    n = rng.standard_normal(len(t))
    c = lo * (hi / lo) ** np.where(k < rise, k / rise, 1 - (k - rise) * 0.8)
    y = sweep_lp(n, c) - sweep_lp(n, c * 0.28)
    p = np.clip((k - 0.5) * 1.7, -0.85, 0.85)
    a = (p + 1) * np.pi / 4
    return np.stack([y * np.cos(a), y * np.sin(a)], 1) * shape[:, None] * 1.7, dur * rise


def impact(size=1.0):
    t = t_(3.0)
    sub = np.sin(2 * np.pi * np.cumsum(34 + 70 * np.exp(-t * 7)) / SR) * np.exp(-t * 1.9)
    body = filt(rng.standard_normal((len(t), 2)), 'low', 1700) * np.exp(-t * 6)[:, None]
    air = filt(rng.standard_normal((len(t), 2)), 'high', 4200) * np.exp(-t * 3.4)[:, None] * 0.16
    return (np.tanh(1.7 * sub)[:, None] * 0.75 + body * 0.75 + air) * size, 0


def riser(dur=3.5):
    t = t_(dur)
    k = t / dur
    n = rng.standard_normal((len(t), 2))
    y = np.stack([sweep_lp(n[:, c], 200 * 45 ** (k ** 1.4)) for c in (0, 1)], 1)
    tone = sum(np.sin(2 * np.pi * np.cumsum(hz(m) * 2 ** (k ** 2)) / SR) for m in (50, 57, 62)) * 0.055
    trem = 1 - 0.5 * k * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * np.cumsum(4 + 12 * k ** 2) / SR)))
    return (y * 0.55 + tone[:, None]) * (k ** 2.1 * trem)[:, None], dur


def reverse_swell(dur=1.6):
    t = t_(dur)
    y = filt(rng.standard_normal((len(t), 2)), 'high', 3000) * (np.exp((t - dur) * 3.6))[:, None] * 0.3
    return y, dur


def tick(f=2600):
    t = t_(0.045)
    return (np.sin(2 * np.pi * f * t) * np.exp(-t * 130) + 0.3 * rng.standard_normal(len(t)) * np.exp(-t * 420)) * 0.17, 0


def pop(m=84):
    t = t_(0.34)
    f = hz(m) * (1 + 0.5 * np.exp(-t * 60))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 17) * np.minimum(1, t / 0.002) * 0.2, 0


def shimmer(root=74):
    y = np.zeros(int(1.9 * SR))
    for i, d in enumerate((0, 7, 12, 16, 19, 24)):
        s = pluck(root + d, 0.5)
        k = int(i * 0.055 * SR)
        y[k:k + len(s)] += s * (1 - i * 0.1)
    return y * 0.7, 0


def glitch():
    out = []
    for _ in range(9):
        n = int(rng.integers(500, 2300))
        s = np.sign(np.sin(2 * np.pi * rng.choice([110, 220, 880, 1760, 60]) * np.arange(n) / SR)) * rng.choice([0, 0.4, 1])
        out.append(s * np.linspace(1, 0.5, n) * 0.075)
    return filt(np.concatenate(out), 'low', 6000), 0


def braam():
    t = t_(2.6)
    y = sum(saw(hz(m) * (1 + d), len(t), rng.random()) for m in (26, 38, 45) for d in (-0.004, 0.003))
    y = sweep_lp(np.tanh(y * 0.5), 130 + 1500 * np.exp(-t * 2.6))
    return y * np.minimum(1, t / 0.03) * np.exp(-t * 1.35) * 0.62, 0


def warn():
    y = np.zeros(int(1.2 * SR))
    for at, m in ((0, 69), (0.17, 65)):
        s = keys(m + 12, 1.0) * 1.1
        i = int(at * SR)
        y[i:i + len(s)] += s
    return y, 0


def typing(n=10):
    y = np.zeros(int((n * 0.06 + 0.1) * SR))
    for i in range(n):
        s, _ = tick(rng.uniform(1700, 3000))
        k = int((i * 0.06 + rng.uniform(0, 0.014)) * SR)
        y[k:k + len(s)] += s * rng.uniform(0.5, 1)
    return y, 0


def suck(dur=1.5):
    y, _ = whoosh(dur, 160, 7000, 0.93)
    t = t_(dur)
    tone = np.sin(2 * np.pi * np.cumsum(110 * 2 ** (3 * (t / dur) ** 2)) / SR) * (t / dur) ** 3 * 0.16
    return y * 0.8 + tone[:len(y), None], dur * 0.93


SFX = {f.__name__: f for f in (whoosh, impact, riser, reverse_swell, tick, pop, shimmer, glitch, braam, warn, typing, suck)}
SFX['heartbeat'] = lambda: (heartbeat(), 0)
# Peak level of each effect at gain 1, so that the cue list alone decides the balance. Air and noise sit well under the voice.
PEAK = {'whoosh': 0.42, 'impact': 0.95, 'riser': 0.36, 'reverse_swell': 0.34, 'tick': 0.2, 'pop': 0.24, 'shimmer': 0.26, 'glitch': 0.16, 'braam': 0.5,
        'warn': 0.4, 'typing': 0.16, 'suck': 0.42, 'heartbeat': 0.8}

# D minor, one chord a bar: (bass, pad voicing, arpeggio pool)
CHORDS = [(26, (50, 57, 62, 65, 69), (62, 65, 69, 74, 76)), (22, (46, 53, 58, 62, 69), (58, 62, 65, 70, 74)),
          (29, (53, 57, 60, 65, 72), (60, 65, 69, 72, 77)), (24, (48, 55, 60, 64, 67), (60, 64, 67, 72, 74))]


def compose(tl):
    total, bar = tl['total'], 240 / tl['bpm']
    beat = bar / 4
    pads, arps, low, drums, soft = (Track(total + 4) for _ in range(5))
    kicks = []
    for sec in tl['music']:
        t0, t1, on = sec['from'], sec['to'], sec
        for b in range(round((t1 - t0) / bar)):
            t = t0 + b * bar
            root, voicing, pool = CHORDS[round(t / bar) % 4]
            if on.get('pad'):
                for m in voicing:
                    pads.add(t, pad_note(m, bar, 500 + 3000 * on.get('bright', 0.3)), on['pad'])
            if on.get('bass'):
                pattern = ((0, 1.5), (1.5, 1), (2.5, 1.5)) if on.get('drive') else ((0, 4),)
                for at, ln in pattern:
                    low.add(t + at * beat, bass(root + 12, ln * beat * 0.96), on['bass'])
            if on.get('arp'):
                for i in range(16 if on.get('drive') else 8):
                    st = i * bar / (16 if on.get('drive') else 8)
                    m = pool[(0, 2, 1, 3, 4, 2, 3, 1)[i % 8]] + (12 if i % 16 in (6, 13) else 0)
                    arps.add(t + st, pluck(m, 0.4 + on.get('bright', 0.3)), on['arp'] * (1 if i % 4 == 0 else 0.62), 0.55 * np.sin(i * 1.7))
            if on.get('keys'):
                for at, k in ((0, 4), (1.5, 2), (2.5, 3), (3.25, 1)):
                    soft.add(t + at * beat, keys(pool[k]), on['keys'] * (1 if at == 0 else 0.6), 0.25 * (k - 2))
            if on.get('kick'):
                hits = (0, 1, 2, 3) if on.get('four') else (0, 1.75, 2.5)
                for h in hits:
                    drums.add(t + h * beat, kick(), on['kick'])
                    kicks.append(t + h * beat)
            if on.get('clap'):
                for h in (1, 3):
                    drums.add(t + h * beat, clap(), on['clap'], 0.1)
            if on.get('hat'):
                for i in range(8 if not on.get('four') else 16):
                    st = i * bar / (8 if not on.get('four') else 16)
                    drums.add(t + st, hat(i % 8 == 6), on['hat'] * (1 if i % 2 else 0.55), 0.35)
    # the low end and the pads breathe with the kick
    pump = np.ones(len(pads.x))
    for k in kicks:
        i = int(k * SR)
        d = 1 - 0.55 * np.exp(-np.arange(int(0.45 * SR)) / (0.13 * SR))
        pump[i:i + len(d)] = np.minimum(pump[i:i + len(d)], d[:max(0, len(pump) - i)])
    delay = np.zeros_like(arps.x)
    for n, g in enumerate((0.45, 0.26, 0.15, 0.08), 1):
        k = int(n * 0.75 * beat * SR)
        delay[k:] += arps.x[:-k, ::-1 if n % 2 else 1] * g
    hall, room = reverb_ir(3.4, 5200), reverb_ir(1.1, 7000, 0.008)
    music = (pads.x + low.x) * pump[:, None] + (arps.x + delay) * (0.45 + 0.55 * pump)[:, None] + soft.x + drums.x
    music += wet(pads.x * 0.35 + (arps.x + delay) * 0.5 + soft.x * 0.75, hall) * 0.55 + wet(drums.x, room) * 0.12
    return music


def main(film):
    tl = json.loads((HERE / 'timeline.json').read_text(encoding='utf-8'))
    tl['gain'] = {'music': 0.52, 'sfx': 0.46, 'voice': 1.6}   # kept here: changing the balance must not force a new render
    n = int(tl['total'] * SR)
    recipe = hashlib.sha256(json.dumps([tl['music'], tl['bpm'], tl['total'], 1]).encode()).hexdigest()[:12]
    saved = film / f'score-{recipe}.npy'   # composing takes a minute; mixing should not have to wait for it
    if not saved.exists():
        np.save(saved, compose(tl)[:n].astype(np.float32))
    music = np.load(saved).astype(np.float64)
    fx = Track(tl['total'] + 4)
    cache = {}
    for e in tl['sfx']:
        key = json.dumps([e['type'], e.get('args', {})])
        if key not in cache or e['type'] in ('typing', 'glitch'):
            y, lead = SFX[e['type']](**e.get('args', {}))
            cache[key] = y * (PEAK[e['type']] / np.abs(y).max()), lead
        y, lead = cache[key]
        fx.add(e['t'] - lead, y, e.get('gain', 1), e.get('pan', 0))
    fxx = (fx.x + wet(fx.x, reverb_ir(2.6, 6000)) * 0.28)[:n]

    voice = np.zeros(n)
    for v in tl['voice']:
        sr, x = wavfile.read(film / 'voice' / v['file'])
        x = x.astype(np.float64) / (32768 if x.dtype == np.int16 else 1)
        x = resample_poly(x, SR, sr) if sr != SR else x
        loud = np.flatnonzero(np.abs(x) > 0.012)
        x = x[max(0, loud[0] - 600): loud[-1] + 6000]
        if 'cut' in v:   # part of a take, with short fades at the joins
            a, b = (int(c * SR) for c in v['cut'])
            x = x[a:b].copy()
            k = min(480, len(x) // 4)
            x[:k] *= np.linspace(0, 1, k)
            x[-k:] *= np.linspace(1, 0, k)
        x *= 0.11 / np.sqrt(np.mean(x[np.abs(x) > 0.02] ** 2))
        i = int(v['t'] * SR)
        voice[i:i + len(x)] += x[:max(0, n - i)]
    # voice chain: rumble out, a little warmth and air, gentle compression, a short room so that it sits in the film
    voice = filt(voice, 'high', 75)
    voice = voice + 0.16 * filt(voice, 'bandpass', [140, 260]) + 0.22 * filt(voice, 'high', 6500, 1)
    level = np.sqrt(np.maximum(1e-9, filt(voice ** 2, 'low', 9, 1)))
    voice = voice * np.minimum(1, (0.11 / np.maximum(level, 0.11)) ** 0.45)
    v2 = stereo(voice)
    v2 = v2 + wet(v2, reverb_ir(0.9, 5000, 0.012)) * 0.07

    talk = np.clip(filt((np.abs(voice) > 0.012).astype(float), 'low', 2.2, 1) * 1.6, 0, 1)
    duck = 1 - 0.62 * talk
    fade = np.minimum(1, np.arange(n) / (0.02 * SR)) * np.clip((n - np.arange(n)) / (2.2 * SR), 0, 1)
    out = (music * (tl['gain']['music'] * duck)[:, None] + fxx * (tl['gain']['sfx'] * (1 - 0.3 * talk))[:, None] + v2 * tl['gain']['voice']) * fade[:, None]
    out = np.tanh(out * 1.05) / np.tanh(1.05)
    out *= 0.89 / np.abs(out).max()
    for name, x in (('mix', out), ('music', music * fade[:, None]), ('sfx', fxx), ('voice', v2)):
        wavfile.write(film / f'{name}.wav', SR, (np.clip(x, -1, 1) * 32767).astype(np.int16))
    rms = lambda x: 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)   # noqa: E731
    say = talk > 0.6
    print(f"voice {rms(v2[say] * tl['gain']['voice']):.1f} dB, music under it {rms((music * (tl['gain']['music'] * duck)[:, None])[say]):.1f} dB, music alone {rms((music * tl['gain']['music'])[~say]):.1f} dB")


if __name__ == '__main__':
    main(pathlib.Path(sys.argv[1]))
