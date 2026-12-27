"""Build sheets from any mix of notes and beats, using the app's own quantizer and sheet builder.

Lets a candidate that only finds notes, or only finds beats, be scored on the finished sheet
with everything else unchanged.

Usage (from backend/, after one full eval/score.py run, which leaves the app's notes on disk):
    venv/Scripts/python.exe eval/combine.py --notes app --beats DIR --out storage/candidates/x/sheets
    venv/Scripts/python.exe eval/score.py --pred storage/candidates/x/sheets --compare eval/baseline.json

    --notes   app, or a folder of <clip>.mid. For a band these replace the piano stem's notes only.
    --beats   app, truth (the labelled beats: the best any beat tracker could do), or a folder of
              <clip>.beats.json, each {"beats": [seconds], "downbeats": [seconds]}

EVAL_CLIPS=clips_test.json in front uses the held-out clips, as for score.py.

With "app" beats the sheet stays in 4/4 and starts its bars wherever the app does today. Other
beats also bring the time signature and the bar lines, taken from their downbeats.
"""

import argparse
import json
from pathlib import Path

import numpy as np

# importing score also puts backend/ on sys.path
from score import BACKEND, CLIPS_DIR, CLIPS_JSON, DEMUCS_STEM_NAMES, quantize

from app.services import beat_service, piano_transcription_service


def true_beats(clip: str, spec: dict) -> dict:
    if "tempo_bpm" in spec:  # constant tempo, one barline every 4 beats
        beats = spec["start_seconds"] + np.arange(200) * 60.0 / spec["tempo_bpm"]
        return {"beats": beats.tolist(), "downbeats": beats[::4].tolist()}
    from prepare_data import ASAP, RWC

    if "rwc" in spec:
        rows = (RWC / "01_annotations_preprocessed" / "beats" / f"RWC-{spec['rwc'][4]}" / f"{spec['rwc']}.csv").read_text().split()[1:]
        beats = [(float(t), int(number)) for t, number in (row.split(";") for row in rows)]
        return {"beats": [t for t, _ in beats], "downbeats": [t for t, number in beats if number == 1]}
    labels = json.loads((ASAP / "asap_annotations.json").read_text(encoding="utf8"))[spec["asap"]]
    return {"beats": labels["performance_beats"], "downbeats": labels["performance_downbeats"]}


def saved_app_notes(clip: str, spec: dict) -> dict:
    """{stem name: notes} from the last eval/score.py run."""
    from app.schemas.transcription import NoteEvent

    folder = BACKEND / "storage" / "intermediate" / (f"eval_{clip}" if spec.get("separate") else f"eval/{clip}")
    names = DEMUCS_STEM_NAMES if spec.get("separate") else ("main",)
    if not all((folder / f"{name}.notes.json").exists() for name in names):
        raise SystemExit(f"{clip}: run eval/score.py first, so the app's notes are on disk")
    return {name: [NoteEvent(**n) for n in json.loads((folder / f"{name}.notes.json").read_text())] for name in names}


def stem_notes(clip: str, spec: dict, notes_from: str) -> dict:
    if notes_from == "app":
        return saved_app_notes(clip, spec)
    found = piano_transcription_service.read_notes(Path(notes_from) / f"{clip}.mid")
    if not spec.get("separate"):
        return {"main": found}
    # The candidate only heard the piano stem of a band, so the app's notes stay for the other ones.
    from app.services import pipeline_service

    song = str(BACKEND / "storage" / "eval" / "band" / f"eval_{clip}.wav")
    paths = pipeline_service.stem_audio_paths(song, DEMUCS_STEM_NAMES)
    stems = saved_app_notes(clip, spec) | {"piano": found}
    return {name: [] if pipeline_service.is_silent(paths[name], song) else notes for name, notes in stems.items()}


def build(clip: str, spec: dict, notes_from: str, beats_from: str, out: Path) -> None:
    from app.services import musicxml_service, preprocessing_service, transcription_service

    audio = str(next((CLIPS_DIR / clip).glob("audio.*")))
    stems = stem_notes(clip, spec, notes_from)
    pitched = [n for name, notes in stems.items() if name != "drums" for n in notes]
    if beats_from == "app":
        found = preprocessing_service.detect_tempo_onset(*preprocessing_service.load_audio(audio, sr=None))
        quarters, meter, tempo = found.beat_times, "4/4", found.tempo_bpm
    else:
        found = true_beats(clip, spec) if beats_from == "truth" else json.loads((Path(beats_from) / f"{clip}.beats.json").read_text())
        quarters, meter = beat_service.to_quarters(**found, onsets=[n.onset for n in pitched])
        tempo = beat_service.tempo_of(quarters)
    results = quantize(stems, audio, f"eval/{out.parent.name}_{out.name}/{clip}", tempo, quarters, meter)
    out.mkdir(parents=True, exist_ok=True)
    musicxml_service.build_score(results, title=clip).write("musicxml", fp=str(out / f"{clip}.musicxml"))
    transcription_service._to_midi(pitched).write(str(out / f"{clip}.mid"))
    print(f"{clip}: {len(pitched)} notes, {meter}, {tempo:.0f} bpm")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--notes", default="app")
    parser.add_argument("--beats", default="app")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--clips", nargs="+")
    args = parser.parse_args()
    if not args.out:
        parser.error("--out is required")
    specs = json.loads(CLIPS_JSON.read_text())
    for clip in args.clips or specs:
        build(clip, specs[clip], args.notes, args.beats, args.out.resolve())


if __name__ == "__main__":
    main()
