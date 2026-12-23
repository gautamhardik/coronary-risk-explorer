"""Narration for the launch film, spoken offline by Chatterbox (its own stock voice, MIT licence).
Usage: <python with chatterbox-tts> voice.py OUT_DIR [takes] [line ...]     Writes OUT_DIR/<line>-<take>.wav"""
import pathlib
import sys
import time

LINES = {
    'a1': 'Every heartbeat depends on three small arteries.',
    'a2': 'And when one of them narrows... it can go unnoticed.',
    'b1': 'So, what if an ordinary clinic visit could tell you more?',
    'c1': 'Meet Coronary Risk Explorer.',
    'd1': 'Fifty-four routine measurements. Four models. And one heart, in three dimensions.',
    'e1': 'Every major artery gets its own estimate, painted right onto real anatomy.',
    'f1': 'Turn it. Move in close. Look right through the chest.',
    'g1': 'Now change a single value... and watch everything respond.',
    'h1': 'But it never just hands you a number. It shows you why.',
    'i1': 'You choose how careful it should be.',
    'j1': "And when an estimate shouldn't be trusted? It tells you.",
    'k1': 'Tested once, on patients it had never seen.',
    'l1': 'On your desk. On your phone. By day, or by night.',
    'm1': 'Coronary Risk Explorer. See coronary risk, artery by artery.',
}

if __name__ == '__main__':
    import torch
    import torchaudio
    from chatterbox.tts import ChatterboxTTS
    out = pathlib.Path(sys.argv[1])
    takes = range(int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    torch.set_num_threads(16)
    model = ChatterboxTTS.from_pretrained(device='cpu')
    for key in sys.argv[3:] or LINES:
        for n in takes:
            f = out / f'{key}-{n}.wav'
            if f.exists():
                continue
            t = time.time()
            torch.manual_seed(1000 + 77 * n + sum(map(ord, key)))
            wav = model.generate(LINES[key], exaggeration=(0.5, 0.62, 0.45)[n % 3], cfg_weight=(0.45, 0.35, 0.5)[n % 3], temperature=0.75)
            torchaudio.save(str(f), wav.cpu(), model.sr)
            print(f'{f.name}  {wav.shape[1] / model.sr:.2f} s of speech in {time.time() - t:.0f} s', flush=True)
