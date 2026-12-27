"""Candidate: Beat This! (beats and downbeats), https://github.com/CPJKU/beat_this

Install (Git Bash, from backend/storage/candidates/beat_this/; <python311> is any Python 3.11):
    uv venv --python <python311> venv
    uv pip install --python venv/Scripts/python.exe --torch-backend cpu beat-this==1.1.0 torch==2.16.0 \
        torchaudio==2.11.1 einops==0.8.2 soxr==1.2.0 rotary-embedding-torch==0.9.2 soundfile==0.14.0
    mkdir -p weights && for n in fold{0..7} final0; do curl -fL --retry 3 -o weights/$n.ckpt \
        https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/$n.ckpt; done
    curl -fL -o 8-folds.split https://raw.githubusercontent.com/CPJKU/beat_this_annotations/HEAD/asap/8-folds.split
    curl -fL -o rwc.folds https://raw.githubusercontent.com/CPJKU/beat_this_annotations/HEAD/rwc/8-folds.split

Usage (from backend/):
    storage/candidates/beat_this/venv/Scripts/python.exe eval/candidates/beat_this_beats.py [--leaky] [clip ...]

Writes out/<clip>.beats.json (out_leaky/ with --leaky): {"beats": [seconds], "downbeats": [seconds]},
and out/<clip>.npz: the model's raw output, one value per 20 ms, for steady_beats.py.
"""

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
from beat_this.inference import Audio2Frames
from beat_this.model.postprocessor import Postprocessor
from beat_this.preprocessing import load_audio

STORAGE = Path(__file__).resolve().parents[2] / "storage"
HOME = STORAGE / "candidates" / "beat_this"

# The default model, final0, was trained on four of our clips (both Bach, Schubert, Rachmaninoff), so
# its beats there would look better than they are. "foldN" never saw the pieces in fold N of the
# authors' asap/8-folds.split, so each of those clips gets the model that left it out. Beethoven 3-1
# is in no fold, so any model would do; sample2 (game music) shows up nowhere in their annotations, so
# final0 is fair there.
CHECKPOINTS = {
    "bach_862": "fold2",
    "bach_863": "fold3",
    "schubert_664_1": "fold4",
    "rachmaninoff_23_6": "fold0",
    "beethoven_3_1": "fold4",
    "sample2": "final0",
}


def checkpoint(clip: str) -> str:
    """A model that never saw this piece. For the held-out clips it is looked up in the authors' split."""
    if clip in CHECKPOINTS:
        return CHECKPOINTS[clip]
    lists = [json.loads(Path(__file__).parents[1].joinpath(name).read_text()) for name in ("clips.json", "clips_test.json")]
    spec = {**lists[0], **lists[1]}[clip]
    if "rwc" in spec:
        return rwc_checkpoint(spec["rwc"])
    path = spec["asap"]
    piece = path.rsplit("/", 1)[0].replace("/", "_")
    folds = dict(line.split() for line in (HOME / "8-folds.split").read_text().splitlines() if line.strip())
    # Failing the piece itself, leave out another movement of the same sonata. In no fold = never trained on.
    for name in (piece + "_", piece.rsplit("-", 1)[0] + "-"):
        found = {fold for track, fold in folds.items() if track.startswith(name)}
        if found:
            return f"fold{min(found)}"
    return "final0"


def rwc_checkpoint(song: str) -> str:
    """Their training data has RWC pop, jazz and royalty-free songs, named by CD, but not the "genre" ones (G)."""
    names = {"P": "popular", "J": "jazz", "R": "royalty-free"}
    if song[4] not in names:
        return "final0"
    table = STORAGE / "datasets" / "rwc" / "rwc-annotations-main" / "metadata.csv"
    row = next(r for r in csv.DictReader(open(table, encoding="utf8"), delimiter=";") if r["RWCID"] == song)
    folds = dict(line.split() for line in (HOME / "rwc.folds").read_text().splitlines() if line.strip())
    name = f"rwc_{names[song[4]]}_CD{row['CDNo']}_{int(row['TrackNo']):02}"
    return f"fold{folds[name]}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("clips", nargs="*", metavar="clip", help="default: all")
    parser.add_argument("--leaky", action="store_true", help="use final0 for every clip")
    args = parser.parse_args()

    out = HOME / ("out_leaky" if args.leaky else "out")
    out.mkdir(parents=True, exist_ok=True)
    for clip in args.clips or CHECKPOINTS:
        audio = next((STORAGE / "datasets" / "clips" / clip).glob("audio.*"))
        name = "final0" if args.leaky else checkpoint(clip)
        start = time.perf_counter()
        # A local path, not the short name: the package downloads short names to the user's cache
        # and unpickles them without weights_only.
        model = Audio2Frames(str(HOME / "weights" / f"{name}.ckpt"), "cpu")
        loaded = time.perf_counter()
        beat_logits, downbeat_logits = model(*load_audio(str(audio)))
        beats, downbeats = Postprocessor()(beat_logits, downbeat_logits)  # the package's own default
        done = time.perf_counter()
        np.savez(out / f"{clip}.npz", beat=beat_logits.numpy(), downbeat=downbeat_logits.numpy())
        (out / f"{clip}.beats.json").write_text(json.dumps({"beats": beats.tolist(), "downbeats": downbeats.tolist()}))
        print(f"{clip} ({name}): {len(beats)} beats, {len(downbeats)} downbeats, "
              f"load {loaded - start:.1f}s, run {done - loaded:.1f}s")


if __name__ == "__main__":
    main()
