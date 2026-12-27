"""Build sheets from any mix of notes and beats, using the app's own quantizer and sheet builder.

Lets a candidate that only finds notes, or only finds beats, be scored on the finished sheet
with everything else unchanged.

Usage (from backend/, after one full eval/score.py run, which leaves the app's notes on disk):
    venv/Scripts/python.exe eval/combine.py --notes app --beats DIR --out storage/candidates/x/sheets
    venv/Scripts/python.exe eval/score.py --pred storage/candidates/x/sheets --compare eval/baseline.json

    --notes   app, or a folder of <clip>.mid
    --beats   app, truth (the labelled beats: the best any beat tracker could do), or a folder of
              <clip>.beats.json, each {"beats": [seconds], "downbeats": [seconds]}
    --check   self-test

EVAL_CLIPS=clips_test.json in front uses the held-out clips, as for score.py.

With "app" beats the sheet stays in 4/4 and starts its bars wherever the app does today. Other
beats also bring the time signature and the bar lines, taken from their downbeats.
"""

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

import numpy as np

from score import BACKEND, CLIPS_DIR, CLIPS_JSON  # importing score also puts backend/ on sys.path

METERS = {2: ("2/4", 1.0), 3: ("3/4", 1.0), 4: ("4/4", 1.0), 6: ("6/8", 0.5)}  # beats per bar -> meter, quarters per beat


def splits_in_three(beats, onsets) -> bool:
    """Do the notes between beats sit on thirds of the beat, rather than on halves and quarters?"""
    onsets = np.asarray([t for t in onsets if beats[0] <= t < beats[-1]])
    phase = np.interp(onsets, beats, np.arange(len(beats))) % 1
    near = lambda spots: sum(int(np.sum(np.abs(phase - s) < 0.06)) for s in spots)
    return near([1 / 3, 2 / 3]) > near([1 / 4, 1 / 2, 3 / 4])


def to_quarters(beats, downbeats, onsets=()):
    """Turn beats and downbeats into (time of every quarter note from the first barline on, meter)."""
    beats = np.asarray(beats, dtype=float)
    down = sorted({int(np.argmin(np.abs(beats - d))) for d in downbeats})
    per_bar = Counter(np.diff(down).tolist()).most_common(1)[0][0] if len(down) > 1 else 4
    meter, unit = METERS.get(per_bar, METERS[4])
    per_bar = per_bar if per_bar in METERS else 4
    # Two beats per bar is 2/4, or 6/8 counted in dotted quarters. The notes in between tell which.
    if per_bar in (2, 3, 4) and splits_in_three(beats, onsets):
        meter, unit = f"{3 * per_bar}/8", 1.5
    # Add beats in front so that beat 0 is a barline and the first downbeat falls on one too.
    missing = -(down[0] if down else 0) % per_bar
    beats = np.concatenate([beats[0] - np.arange(missing, 0, -1) * (beats[1] - beats[0]), beats])
    positions = np.arange(len(beats)) * unit
    return np.interp(np.arange(0, positions[-1] + 1e-9), positions, beats), meter


def true_beats(clip: str, spec: dict) -> dict:
    if "tempo_bpm" in spec:  # constant tempo, one barline every 4 beats
        beats = spec["start_seconds"] + np.arange(200) * 60.0 / spec["tempo_bpm"]
        return {"beats": beats.tolist(), "downbeats": beats[::4].tolist()}
    from prepare_data import ASAP

    labels = json.loads((ASAP / "asap_annotations.json").read_text(encoding="utf8"))[spec["asap"]]
    return {"beats": labels["performance_beats"], "downbeats": labels["performance_downbeats"]}


def app_notes(clip: str) -> list:
    from app.schemas.transcription import NoteEvent

    path = BACKEND / "storage" / "intermediate" / "eval" / clip / "main.notes.json"
    if not path.exists():
        raise SystemExit(f"{clip}: run eval/score.py first, so the app's notes are on disk")
    return [NoteEvent(**n) for n in json.loads(path.read_text())]


def midi_notes(path: Path) -> list:
    from app.schemas.transcription import NoteEvent
    import pretty_midi

    # Equal confidence for all notes: the quantizer drops the least confident 10%, and a MIDI file has no confidence.
    return [
        NoteEvent(pitch=n.pitch, onset=n.start, offset=n.end, duration=n.end - n.start, velocity=n.velocity,
                  confidence=1.0, stem_label="piano_accompaniment")
        for i in pretty_midi.PrettyMIDI(str(path)).instruments for n in i.notes if n.end > n.start
    ]


def build(clip: str, spec: dict, notes_from: str, beats_from: str, out: Path) -> None:
    from app.services import musicxml_service, preprocessing_service, quantization_service

    audio = str(next((CLIPS_DIR / clip).glob("audio.*")))
    played = BACKEND / "storage" / "eval" / "app" / f"{clip}.mid" if notes_from == "app" else Path(notes_from) / f"{clip}.mid"
    notes = app_notes(clip) if notes_from == "app" else midi_notes(played)
    if beats_from == "app":
        found = preprocessing_service.detect_tempo_onset(*preprocessing_service.load_audio(audio, sr=None))
        quarters, meter, tempo = found.beat_times, "4/4", found.tempo_bpm
    else:
        found = true_beats(clip, spec) if beats_from == "truth" else json.loads((Path(beats_from) / f"{clip}.beats.json").read_text())
        quarters, meter = to_quarters(**found, onsets=[n.onset for n in notes])
        tempo = 60.0 / float(np.median(np.diff(quarters)))
    result = quantization_service.run(
        notes, audio_path=audio, tempo_bpm=tempo, input_stem=f"eval/{out.parent.name}_{out.name}/{clip}", reference_beat_times=quarters
    ).model_copy(update={"time_signature": meter})
    out.mkdir(parents=True, exist_ok=True)
    musicxml_service.build_score([result], title=clip).write("musicxml", fp=str(out / f"{clip}.musicxml"))
    if played.exists():
        shutil.copyfile(played, out / f"{clip}.mid")
    print(f"{clip}: {len(notes)} notes, {meter}, {tempo:.0f} bpm")


def check() -> None:
    beats = np.arange(1.0, 13.0, 0.5)
    quarters, meter = to_quarters(beats, beats[1::3])  # one pickup beat, then bars of three
    assert meter == "3/4" and np.allclose(quarters[3], beats[1]) and np.allclose(np.diff(quarters), 0.5), (meter, quarters)
    quarters, meter = to_quarters(beats, beats[::6])
    assert meter == "6/8" and np.allclose(np.diff(quarters), 1.0), (meter, quarters)
    beats = np.arange(1.0, 13.0, 1.5)
    quarters, meter = to_quarters(beats, beats[::2], onsets=np.arange(1.0, 11.0, 0.5))
    assert meter == "6/8" and np.allclose(np.diff(quarters), 1.0), (meter, quarters)
    assert to_quarters(beats, beats[::2], onsets=np.arange(1.0, 11.0, 0.75))[1] == "2/4"
    print("check passed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--notes", default="app")
    parser.add_argument("--beats", default="app")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--clips", nargs="+")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        return check()
    if not args.out:
        parser.error("--out is required")
    specs = json.loads(CLIPS_JSON.read_text())
    for clip in args.clips or specs:
        build(clip, specs[clip], args.notes, args.beats, args.out.resolve())


if __name__ == "__main__":
    main()
