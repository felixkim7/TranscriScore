"""Score a transcription against the real sheet music. Higher is better, 0-100.

Usage (from backend/, always with the venv's python):
    venv/Scripts/python.exe eval/score.py                    # run the current app on every clip, then score it
    venv/Scripts/python.exe eval/score.py --clips sample2    # only some clips
    venv/Scripts/python.exe eval/score.py --pred DIR         # score files made by something else
    venv/Scripts/python.exe eval/score.py --save FILE.json   # also save the numbers
    venv/Scripts/python.exe eval/score.py --compare eval/baseline.json
    venv/Scripts/python.exe eval/score.py --check            # self-test of the metrics
    EVAL_CLIPS=clips_test.json venv/Scripts/python.exe eval/score.py ...    # the held-out clips instead

clips_test.json is the final exam: use it to confirm a decision, not while developing.

A prediction is DIR/<clip>.mid (played notes, in seconds) and DIR/<clip>.musicxml
(the final sheet). Either may be missing; its columns are then left blank.

Columns, each one stricter about a different thing:
    notes   right pitch, started within 50 ms                        (from .mid)
    +end    ...and also ended at the right time (within 20%)         (from .mid)
    beat    right pitch on the right beat of the sheet. Forgives a wrong starting
            beat and a doubled/halved tempo, which are quick to fix by hand.
    bar     ...and also in the right bar: needs the right time signature and downbeat
    length  of the notes that got "beat" right, how many have the right written length
    passage like "beat", but every 4 bars may line up on their own. One dropped beat ruins "beat"
            for the rest of the piece and "passage" only where it happens, so a low "beat" with a
            high "passage" means the bars slip, not that the rhythm is wrong.

Notes are read from the finished MusicXML, not from the quantizer's JSON, so damage
done while building the sheet (e.g. a held note cut into repeated notes) counts.

Clips marked "separate" are bands: the app splits them into stems first, and all pitched
instruments are scored together, whichever staff they end up on. Drums aren't scored.

Run eval/prepare_data.py once first to build the test clips.
"""

import argparse
import json
import os
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.config.settings import DEMUCS_STEM_NAMES  # noqa: E402

CLIPS_JSON = Path(__file__).with_name(os.environ.get("EVAL_CLIPS", "clips.json"))
CLIPS_DIR = BACKEND / "storage" / "datasets" / "clips"
APP_OUTPUT_DIR = BACKEND / "storage" / "eval" / "app"
COLUMNS = ("notes", "+end", "beat", "bar", "length", "passage")

GRID = 0.125  # quarter notes; positions are compared on a 32nd-note grid
SCALES = (1.0, 0.5, 2.0, 2 / 3, 1.5)  # tempo misreadings forgiven by "beat" and "bar"
MAX_SHIFT_BARS = 3
PASSAGE_BARS = 4


def bar_length(time_signature: str) -> float:
    """Length of one bar in quarter notes: "6/8" -> 3.0."""
    top, bottom = time_signature.split("/")
    return int(top) * 4.0 / int(bottom)


def read_score(path) -> dict:
    """Read MusicXML into {"meter", "notes": [[position, pitch, length], ...]}.

    Positions and lengths are in quarter notes, and position 0 is the first full
    bar's barline (so a pickup has negative positions). Tied notes become one note.
    """
    from music21 import converter

    score = converter.parse(str(path))
    signature = next(iter(score.recurse().getElementsByClass("TimeSignature")), None)
    meter = signature.ratioString if signature else "4/4"
    notes = []
    for part in score.parts:
        measures = list(part.getElementsByClass("Measure"))
        is_pickup = len(measures) > 1 and measures[0].duration.quarterLength < bar_length(meter) - 1e-6
        origin = float(measures[1].offset) if is_pickup else 0.0
        open_ties = {}  # pitch -> the note a following tied note continues
        for element in part.flatten().notes:
            if element.duration.isGrace:
                continue
            start, length = float(element.offset) - origin, float(element.quarterLength)
            for single in getattr(element, "notes", [element]):
                if not hasattr(single, "pitch"):
                    continue  # unpitched percussion
                pitch, tie = int(single.pitch.midi), single.tie
                held = open_ties.get(pitch)
                if tie and tie.type in ("stop", "continue") and held and abs(held[0] + held[2] - start) < 1e-3:
                    held[2] += length
                    entry = held
                else:
                    entry = [start, pitch, length]
                    notes.append(entry)
                if tie and tie.type in ("start", "continue"):
                    open_ties[pitch] = entry
                else:
                    open_ties.pop(pitch, None)
    # Two voices or staves often print the same note twice; it is still one key press.
    longest = {}
    for start, pitch, length in notes:
        key = (round(start, 4), pitch)
        longest[key] = max(length, longest.get(key, 0.0))
    return {"meter": meter, "notes": sorted([s, p, l] for (s, p), l in longest.items())}


def f1(matched: int, n_reference: int, n_estimate: int) -> float:
    return 100.0 * 2 * matched / (n_reference + n_estimate) if n_reference + n_estimate else 0.0


def _slots(positions, pitches, bar=None) -> list:
    """Hashable grid slot per note, optionally split into (bar, place in the bar)."""
    steps = np.floor(np.asarray(positions) / GRID + 0.5).astype(int)
    if bar is None:
        return list(zip(steps.tolist(), pitches))
    per_bar = int(round(bar / GRID))
    return list(zip((steps // per_bar).tolist(), (steps % per_bar).tolist(), pitches))


def _beat_shifts(meter: str) -> list:
    """Whole-beat shifts to try, in quarter notes. In 6/8 and the like a beat is a dotted note."""
    top, bottom = map(int, meter.split("/"))
    reach = int(MAX_SHIFT_BARS * bar_length(meter) + 3)
    shifts = set(range(-reach, reach + 1))
    if top % 3 == 0 and bottom >= 8:
        beat = 12.0 / bottom
        shifts |= {i * beat for i in range(-int(reach / beat), int(reach / beat) + 1)}
    return sorted(shifts)


def _passages_matched(ref_pos, ref_pitch, ref_bar, est_pos, est_pitch) -> int:
    """Notes matched when each PASSAGE_BARS bars of the reference may have their own shift (16th steps)."""
    keys = lambda positions, pitches: np.floor(positions / GRID + 0.5).astype(int) * 128 + np.asarray(pitches)
    ref, est = keys(ref_pos, ref_pitch), keys(est_pos, est_pitch)
    passage = np.maximum(np.floor(ref_pos / ref_bar + 1e-6), 0) // PASSAGE_BARS
    reach = int((MAX_SHIFT_BARS * ref_bar + 3) / 0.25)
    matched, last = 0, 0
    for number in np.unique(passage):
        here = ref[passage == number]
        # Search around the previous passage, since slips add up. On a tie, stay in step with it.
        shifts = sorted(range(last - reach, last + reach + 1), key=lambda s: abs(s - last))
        last = max(shifts, key=lambda s: int(np.isin(here, est + s * 256).sum()))  # 256 = one 16th in keys
        used = np.isin(est + last * 256, here)
        matched += len(np.intersect1d(here, est[used] + last * 256))
        est = est[~used]  # a note of the sheet can't count for two passages
    return matched


def score_sheet(reference: dict, estimate: dict) -> dict:
    """Compare two read_score() results; returns beat, bar, length and passage scores."""
    ref, est = reference["notes"], estimate["notes"]
    if not ref or not est:
        return {"beat": 0.0, "bar": 0.0, "length": 0.0, "passage": 0.0}
    ref_pos, est_pos = np.array([n[0] for n in ref]), np.array([n[0] for n in est])
    ref_pitch, est_pitch = [n[1] for n in ref], [n[1] for n in est]
    ref_bar, est_bar = bar_length(reference["meter"]), bar_length(estimate["meter"])

    beat_slots, bar_slots = Counter(_slots(ref_pos, ref_pitch)), Counter(_slots(ref_pos, ref_pitch, ref_bar))
    best_beat, best_bar, best_passages = (-1, None), 0, 0
    for scale in SCALES:
        for shift in _beat_shifts(reference["meter"]):
            found = Counter(_slots(est_pos * scale + shift, est_pitch))
            best_beat = max(best_beat, (sum((beat_slots & found).values()), (scale, shift)), key=lambda x: x[0])
        # Only whole-bar shifts here: moving by single beats would hide a wrong downbeat.
        for bars in range(-MAX_SHIFT_BARS, MAX_SHIFT_BARS + 1):
            found = Counter(_slots(est_pos * scale + bars * est_bar * scale, est_pitch, est_bar))
            best_bar = max(best_bar, sum((bar_slots & found).values()))
        best_passages = max(best_passages, _passages_matched(ref_pos, ref_pitch, ref_bar, est_pos * scale, est_pitch))

    matched, (scale, shift) = best_beat
    ref_lengths = defaultdict(list)
    for slot, note in zip(_slots(ref_pos, ref_pitch), ref):
        ref_lengths[slot].append(note[2])
    right = 0
    for slot, note in zip(_slots(est_pos * scale + shift, est_pitch), est):
        if ref_lengths.get(slot):
            right += abs(ref_lengths[slot].pop() - note[2] * scale) < 0.02
    return {
        "beat": f1(matched, len(ref), len(est)),
        "bar": f1(best_bar, len(ref), len(est)),
        "length": 100.0 * right / matched if matched else 0.0,
        "passage": f1(best_passages, len(ref), len(est)),
    }


def score_played(reference: list, estimate: list) -> dict:
    """Compare [start, end, pitch] lists in seconds with mir_eval's standard F1 scores."""
    from mir_eval.transcription import precision_recall_f1_overlap
    from mir_eval.util import midi_to_hz

    if not reference or not estimate:
        return {"notes": 0.0, "+end": 0.0}
    r, e = np.array(reference, dtype=float), np.array(estimate, dtype=float)
    args = (r[:, :2], midi_to_hz(r[:, 2]), e[:, :2], midi_to_hz(e[:, 2]))
    return {
        "notes": 100.0 * precision_recall_f1_overlap(*args, offset_ratio=None)[2],
        "+end": 100.0 * precision_recall_f1_overlap(*args)[2],
    }


def read_played(path) -> list:
    import pretty_midi

    midi = pretty_midi.PrettyMIDI(str(path))
    return [[n.start, n.end, n.pitch] for i in midi.instruments for n in i.notes if n.end > n.start]


def score_clip(clip: str, pred_dir: Path) -> dict:
    reference = json.loads((CLIPS_DIR / clip / "reference.json").read_text())
    result = {}
    if (pred_dir / f"{clip}.mid").exists():
        result.update(score_played(reference["played"], read_played(pred_dir / f"{clip}.mid")))
    if (pred_dir / f"{clip}.musicxml").exists():
        result.update(score_sheet(reference["sheet"], read_score(pred_dir / f"{clip}.musicxml")))
    return result


def run_app(clip: str, out_dir: Path) -> None:
    """Run the app on one clip: a solo upload (skip_separation), or a band split into stems first."""
    from app.services import beat_service, musicxml_service, transcription_service
    from candidates.beat_this_beats import HOME, checkpoint

    audio = str(next((CLIPS_DIR / clip).glob("audio.*")))
    stems = app_notes(clip)
    pitched = [n for name, notes in stems.items() if name != "drums" for n in notes]
    # The app's own beat model learned from most of these songs, so use its sister model that didn't hear this one.
    beats = beat_service.run(audio, str(HOME / "weights" / f"{checkpoint(clip)}.ckpt"))
    grid = beat_service.quarter_grid(beats, [(n.onset, n.offset) for n in pitched])
    results = quantize(stems, audio, f"eval/{clip}", *grid)
    out_dir.mkdir(parents=True, exist_ok=True)
    transcription_service._to_midi(pitched).write(str(out_dir / f"{clip}.mid"))
    musicxml_service.build_score(results, title=clip).write("musicxml", fp=str(out_dir / f"{clip}.musicxml"))


def app_notes(clip: str) -> dict:
    """Transcribe a clip with the app's own code. Returns {stem name: notes}, before quantizing."""
    from app.services import demucs_service, pipeline_service, preprocessing_service, transcription_service

    audio = str(next((CLIPS_DIR / clip).glob("audio.*")))
    if not json.loads(CLIPS_JSON.read_text())[clip].get("separate"):
        prepared = preprocessing_service.preprocess_stem(audio, "main", input_stem=f"eval/{clip}")
        return {"main": transcription_service.run(
            prepared.normalized_audio_path, stem_label="piano_accompaniment", input_stem=f"eval/{clip}"
        )}
    # The app names a song's files after the upload, so give every clip its own file name.
    upload = BACKEND / "storage" / "eval" / "band" / f"eval_{clip}.wav"
    if not upload.exists():
        upload.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(audio, upload)
    # Demucs is slow and gives slightly different stems every time, so separate each clip only once.
    if not all(Path(p).exists() for p in pipeline_service.stem_audio_paths(str(upload), DEMUCS_STEM_NAMES).values()):
        demucs_service.run(str(upload))
    labels = pipeline_service.run_transcription_phase(str(upload))
    return {name: transcription_service.load_note_events(name, input_stem=upload.stem) for name in labels}


def quantize(stems: dict, audio: str, nested: str, tempo_bpm: float, beat_times, time_signature: str) -> list:
    """Put every stem on the same beat grid, as the app does. Stems without notes are left out."""
    from app.services import quantization_service

    return [
        quantization_service.run(
            notes, audio_path=audio, tempo_bpm=tempo_bpm, input_stem=f"{nested}/{name}",
            reference_beat_times=beat_times, time_signature=time_signature,
        )
        for name, notes in stems.items() if notes
    ]


def print_table(results: dict, before: dict) -> None:
    print(f"{'clip':<20}" + "".join(f"{c:>14}" for c in COLUMNS))
    for clip, row in results.items():
        cells = []
        for column in COLUMNS:
            value, old = row.get(column), before.get(clip, {}).get(column)
            cell = "-" if value is None else f"{value:.1f}"
            if value is not None and old is not None:
                cell += f" ({value - old:+.1f})"
            cells.append(f"{cell:>14}")
        print(f"{clip:<20}" + "".join(cells))


def average(results: dict) -> dict:
    rows = [r for r in results.values() if r]
    return {c: float(np.mean([r[c] for r in rows if c in r])) for c in COLUMNS if any(c in r for r in rows)}


def check() -> None:
    """Self-test: known mistakes must move exactly the column they belong to."""
    tune = [[i * 0.5, 60 + (i * 5) % 12, 0.5] for i in range(48)]
    ref = {"meter": "4/4", "notes": tune}

    def got(notes, meter="4/4", ref=ref):
        return {k: round(v) for k, v in score_sheet(ref, {"meter": meter, "notes": notes}).items()}

    assert got(tune) == {"beat": 100, "bar": 100, "length": 100, "passage": 100}
    doubled = got([[s * 2, p, l * 2] for s, p, l in tune])
    assert doubled["beat"] == 100 and doubled["length"] == 100, doubled
    late = got([[s + 1, p, l] for s, p, l in tune])
    assert late["beat"] == 100 and late["bar"] < 50, late
    waltz = got(tune, "3/4")
    assert waltz["beat"] == 100 and waltz["bar"] < 50, waltz
    short = got([[s, p, l / 2] for s, p, l in tune])
    assert short == {"beat": 100, "bar": 100, "length": 0, "passage": 100}, short
    late = got([[s + 1.5, p, l] for s, p, l in tune], "6/8", {"meter": "6/8", "notes": tune})
    assert late["beat"] == 100 and late["bar"] < 50, late  # one 6/8 beat late
    rng = np.random.default_rng(0)
    long = [[i * 0.5, int(p), 0.5] for i, p in enumerate(rng.integers(50, 80, 192))]  # 24 bars
    slipped = got([[s - 1 if s >= 50 else s, p, l] for s, p, l in long if not 49 <= s < 50], ref={"meter": "4/4", "notes": long})
    assert slipped["beat"] < 60 and slipped["passage"] > 90, slipped  # one beat lost halfway
    lost = [[s - 8 * (s // 24), p, l] for s, p, l in long if s % 24 < 16]  # 8 beats lost after every 4 bars
    assert got(lost, ref={"meter": "4/4", "notes": [n for n in long if n[0] % 24 < 16]})["passage"] > 80
    half = got(long[:96] , ref={"meter": "4/4", "notes": long[:96] + [[s + 48, p, l] for s, p, l in long[:96]]})
    assert half["passage"] == 67, half  # playing it once doesn't count for the repeat
    extra = got(tune + [[s, p + 1, l] for s, p, l in tune])
    assert extra["beat"] == 67, extra
    played = [[i * 0.5, i * 0.5 + 0.4, 60 + i % 12] for i in range(20)]
    cut = score_played(played, [[s, s + 0.1, p] for s, e, p in played])
    assert round(cut["notes"]) == 100 and round(cut["+end"]) == 0, cut

    from music21 import chord, note, stream, tie
    import tempfile

    part, tied = stream.Part(), [note.Note(60, quarterLength=1), note.Note(60, quarterLength=1)]
    tied[0].tie, tied[1].tie = tie.Tie("start"), tie.Tie("stop")
    for n in tied + [note.Note(60, quarterLength=1), note.Note(62, quarterLength=1)]:
        part.append(n)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "t.musicxml"
        stream.Score([part]).write("musicxml", fp=str(path))
        assert read_score(path)["notes"] == [[0.0, 60, 2.0], [2.0, 60, 1.0], [3.0, 62, 1.0]], read_score(path)

    # One note of a chord held over while the other is struck again: only the first is one long note.
    first, second = [[note.Note(p, quarterLength=1) for p in (60, 64)] for _ in range(2)]
    first[0].tie, second[0].tie = tie.Tie("start"), tie.Tie("stop")
    part = stream.Part([chord.Chord(first), chord.Chord(second)])
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "t.musicxml"
        stream.Score([part]).write("musicxml", fp=str(path))
        assert read_score(path)["notes"] == [[0.0, 60, 2.0], [0.0, 64, 1.0], [1.0, 64, 1.0]], read_score(path)
    print("check passed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clips", nargs="+", help="default: every clip in clips.json")
    parser.add_argument("--pred", type=Path, help="score this folder instead of running the app")
    parser.add_argument("--save", type=Path)
    parser.add_argument("--compare", type=Path, help="show the change from a saved result")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        return check()

    clips = args.clips or list(json.loads(CLIPS_JSON.read_text()))
    missing = [c for c in clips if not (CLIPS_DIR / c / "reference.json").exists()]
    if missing:
        raise SystemExit(f"No test data for {missing}. Run eval/prepare_data.py first.")
    pred_dir = args.pred or APP_OUTPUT_DIR
    if args.pred and not args.pred.is_dir():
        raise SystemExit(f"No such folder: {args.pred}")

    results = {}
    for clip in clips:
        if not args.pred:
            run_app(clip, pred_dir)
        results[clip] = score_clip(clip, pred_dir)
    if not any(results.values()):
        raise SystemExit(f"No <clip>.mid or <clip>.musicxml found in {pred_dir}")
    if len(results) > 1:
        results["AVERAGE"] = average(results)
    before = json.loads(args.compare.read_text()) if args.compare else {}
    if before.keys() - {"AVERAGE"} != set(clips):
        before.pop("AVERAGE", None)  # averages over different clips don't compare
    print_table(results, before)
    if args.save:
        args.save.write_text(json.dumps(results, indent=2) + "\n")
        print(f"saved to {args.save}")


if __name__ == "__main__":
    main()
