"""Transkun 2.0.1 (piano transcription, audio -> notes) on the test clips, default settings.

Install (from backend/storage/candidates/transkun/, about 80 seconds; <python311> is any Python 3.11):
    uv venv --python <python311> venv
    uv pip install --python venv/Scripts/python.exe --only-binary ncls "transkun==2.0.1" "torch==2.9.1" "torchaudio==2.9.1" "setuptools<82"

Usage (from backend/; no clip names = every clip; ffmpeg must be on PATH):
    storage/candidates/transkun/venv/Scripts/python.exe eval/candidates/transkun_notes.py [clip ...]

Writes storage/candidates/transkun/out/<clip>.mid: played notes in seconds, note ends are
key releases, pedals are separate control changes.

Not named transkun.py, because that would hide the installed transkun package.
"""

import subprocess
import sys
import time
from pathlib import Path

STORAGE = Path(__file__).resolve().parents[2] / "storage"
CLIPS = STORAGE / "datasets" / "clips"
HOME = STORAGE / "candidates" / "transkun"

if __name__ == "__main__":
    (HOME / "out").mkdir(exist_ok=True)
    for clip in sys.argv[1:] or sorted(p.name for p in CLIPS.iterdir()):
        # A band clip: only the piano stem, which eval/score.py had Demucs separate.
        stem = STORAGE / "stems" / "htdemucs_6s" / f"eval_{clip}" / "piano.wav"
        audio = stem if stem.exists() else next((CLIPS / clip).glob("audio.*"), None)
        if audio is None:
            sys.exit(f"No audio for clip '{clip}' in {CLIPS}")
        started = time.perf_counter()
        subprocess.run([HOME / "venv/Scripts/transkun.exe", audio, HOME / "out" / f"{clip}.mid"], check=True)
        print(f"{clip}: {time.perf_counter() - started:.1f} s (includes loading the model)", flush=True)
