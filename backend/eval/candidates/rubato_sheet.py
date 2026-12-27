"""Rubato v1.0.1 (piano audio -> sheet music, and played notes) on the test clips, default settings.

Install (from backend/storage/candidates/rubato/; <python311> is any Python 3.11):
    uv venv --python <python311> venv
    uv pip install --python venv/Scripts/python.exe --torch-backend cpu "rubato-transcription[audio,fast-resample] @ git+https://github.com/nctamer/rubato-transcription.git@v1.0.1"
    curl -L --fail -o rubato.ckpt https://github.com/nctamer/rubato-transcription/releases/download/v1/rubato.ckpt
    sha256sum rubato.ckpt    # 131649ff95b80713bd327b63d37b2771e1175b3c1c9aa4242a783c67bf27b1fc

Usage (from backend/; no clip names = every clip):
    storage/candidates/rubato/venv/Scripts/python.exe eval/candidates/rubato_sheet.py [clip ...]

Writes to storage/candidates/rubato/out/:
    <clip>.musicxml          score mode: sheet music
    <clip>.mid               midi mode: played notes in seconds, pedal as control change 64
    raw/<clip>.<mode>.txt    the text the model wrote, before conversion

Not named rubato.py, because that would hide the installed rubato package.
"""

import sys
import time
from pathlib import Path

import torch
from rubato import Rubato
from rubato.convert import midi_to_midi, score_to_musicxml

STORAGE = Path(__file__).resolve().parents[2] / "storage"
CLIPS = STORAGE / "datasets" / "clips"
HOME = STORAGE / "candidates" / "rubato"
OUT = HOME / "out"

if __name__ == "__main__":
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(8)  # the README's CPU example
    started = time.perf_counter()
    model = Rubato.load(HOME / "rubato.ckpt", device="cpu")  # the package loads with weights_only=True
    print(f"model loaded in {time.perf_counter() - started:.1f} s", flush=True)
    for clip in sys.argv[1:] or sorted(p.name for p in CLIPS.iterdir()):
        audio = next((CLIPS / clip).glob("audio.*"), None)
        if audio is None:
            sys.exit(f"No audio for clip '{clip}' in {CLIPS}")
        for mode in ("score", "midi"):
            started = time.perf_counter()
            text = model.transcribe_file(audio, mode=mode)
            (OUT / "raw" / f"{clip}.{mode}.txt").write_text(text, encoding="utf-8")
            if mode == "score":
                # By default the converter puts a hidden 1/4 bar in front to stand for the silence before
                # the first note, and eval/score.py would take that for the meter. tempo=None (its own
                # --no-tempo option) leaves the bar out; pitches and lengths stay the same.
                (OUT / f"{clip}.musicxml").write_text(score_to_musicxml(text, tempo=None), encoding="utf-8")
            else:
                (OUT / f"{clip}.mid").write_bytes(midi_to_midi(text))
            # A window that reaches the length limit was cut off, so its end is missing.
            cut = model.last_stats.get("chunks_at_cap", 0)
            print(f"{clip} {mode}: {time.perf_counter() - started:.1f} s, windows cut off: {cut}", flush=True)
