"""Scores narration takes: what Whisper hears against the script, pace, pitch movement, stray noise. Prints one row per take.
Usage: <python with faster-whisper, librosa> listen.py VOICE_DIR"""
import difflib
import pathlib
import re
import sys

import librosa
import numpy as np
from faster_whisper import WhisperModel
from voice import LINES

words = lambda s: re.sub(r'[^a-z0-9 ]', '', s.lower().replace('-', ' ').replace('54', 'fifty four')).split()   # noqa: E731
model = WhisperModel('small.en', device='cpu', compute_type='int8', cpu_threads=8, local_files_only=True)
for f in sorted(pathlib.Path(sys.argv[1]).glob('*-*.wav')):
    key = f.stem.split('-')[0]
    x, sr = librosa.load(f, sr=16000)
    loud = np.flatnonzero(np.abs(x) > 0.012)
    segs, _ = model.transcribe(x, language='en', word_timestamps=True)
    ws = [w for s in segs for w in s.words]
    heard = ' '.join(w.word.strip() for w in ws)
    match = difflib.SequenceMatcher(None, words(LINES[key]), words(heard)).ratio()
    f0 = librosa.yin(x, fmin=70, fmax=400, sr=sr)
    f0 = f0[(f0 > 75) & (f0 < 390)]
    dur = (loud[-1] - loud[0]) / sr
    print(f'{f.stem}  match {match:.2f}  conf {np.mean([w.probability for w in ws]):.2f}  {dur:.2f}s  {len(words(LINES[key])) / dur:.1f} w/s  '
          f'pitch {np.median(f0):.0f}Hz +-{12 * np.std(np.log2(f0)):.1f}st  | {heard}', flush=True)
