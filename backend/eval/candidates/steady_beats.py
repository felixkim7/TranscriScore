"""Candidate: bars that can't slip. The method is the app's own, app/services/beat_service.py.

Runs it on Beat This!'s saved raw output, so a change to the method can be scored in seconds. The app itself can't be
used for this: its model has heard most test songs in training, while beat_this_beats.py picks one that hasn't.

Usage (from backend/, after eval/score.py and beat_this_beats.py have run on the clips):
    venv/Scripts/python.exe eval/candidates/steady_beats.py --notes app|DIR --out DIR [clip ...]

Writes DIR/<clip>.beats.json for combine.py. --notes as in combine.py. EVAL_CLIPS as in score.py.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from combine import stem_notes
from score import BACKEND, CLIPS_JSON

from app.services import beat_service


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("clips", nargs="*", metavar="clip", help="default: all")
    parser.add_argument("--notes", default="app")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    specs = json.loads(CLIPS_JSON.read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    for clip in args.clips or specs:
        model = np.load(BACKEND / "storage" / "candidates" / "beat_this" / "out" / f"{clip}.npz")
        stems = stem_notes(clip, specs[clip], args.notes)
        notes = [(n.onset, n.offset) for name, stem in stems.items() if name != "drums" for n in stem]
        found = beat_service.from_logits(model["beat"], model["downbeat"])
        per_bar, first = beat_service.find_bars(found, notes)
        (args.out / f"{clip}.beats.json").write_text(
            json.dumps({"beats": found.beat_times, "downbeats": found.beat_times[first::per_bar]})
        )
        print(f"{clip}: {len(found.beat_times)} beats, {per_bar} per bar")


if __name__ == "__main__":
    main()
