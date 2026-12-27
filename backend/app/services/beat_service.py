"""Beats, bar lines and time signature of a song.

Beat This! (https://github.com/CPJKU/beat_this) says for every moment how likely a beat and the first beat of a
bar are. Judging each moment separately lets the bars slip, so this looks at the whole song instead:
    1. Beats (run, right after upload): the sequence with the most evidence whose speed changes only gradually.
       Halving or doubling the speed from one beat to the next costs a lot, a few percent costs almost nothing.
    2. Bars (find_bars, once the notes are known): one number of beats per bar and one starting beat for the whole
       song, the ones that best fit the model's first-beat signal together with where long and many notes start.
    3. to_quarters turns both into what quantization_service needs: the time of every quarter note, counted from a
       bar line, and the time signature.
The user can correct the time signature, the tempo and the first bar line (quarter_grid's correction).

Tests and scores: docs/experiments/2026-12-27-transkun-and-steady-bars.md.
"""

from collections import Counter
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

from app.config.settings import BEAT_MODEL_PATH, BEAT_MODEL_SHA256, BEAT_MODEL_URL
from app.schemas.job import BarCorrection
from app.services import preprocessing_service

FPS = 50  # Beat This! gives one value per 20 ms
SLOWEST, FASTEST = 30, 215  # beats per minute
SPEED_CHANGE_COST = 30.0  # times the squared log ratio of two neighbouring gaps: 0.2 for 8%, 14 for a halving
BEAT_BONUS = 1.0  # added to every beat's evidence, so that a slightly unlikely beat is kept rather than skipped
MAX_EVIDENCE = 6.0  # log-odds; one very certain moment shouldn't outweigh a whole passage
HALVES_DIFFER = 1.5  # standard errors between beats 1 and 3 above which two bars of 2 are one bar of 4

METERS = {2: ("2/4", 1.0), 3: ("3/4", 1.0), 4: ("4/4", 1.0), 6: ("6/8", 0.5)}  # beats per bar -> meter, quarters per beat
# The other way round, for a time signature the user chose: meter -> beats per bar, quarters per beat
CORRECTED_METERS = {"2/4": (2, 1.0), "3/4": (3, 1.0), "4/4": (4, 1.0), "6/8": (2, 1.5), "9/8": (3, 1.5), "12/8": (4, 1.5)}


@dataclass
class BeatResult:
    beat_times: List[float]  # seconds
    first_beat_scores: List[float]  # one per beat: how much it sounds like the first beat of a bar (log-odds)


def run(audio_path: str, model_path: str = str(BEAT_MODEL_PATH)) -> BeatResult:
    """Find the beats of a song. Give it the original audio: the full mix has the clearest rhythm."""
    from beat_this.inference import Audio2Frames  # slow to import, and not needed to score saved results

    if model_path == str(BEAT_MODEL_PATH):
        _download_model()
    beat_logits, first_beat_logits = Audio2Frames(model_path, "cpu")(*preprocessing_service.load_audio(audio_path, sr=None))
    return from_logits(beat_logits.numpy(), first_beat_logits.numpy())


def from_logits(beat_logits, first_beat_logits) -> BeatResult:
    """run() from the model's raw output, one value per 20 ms."""
    beats = find_beats(beat_logits)
    scores = np.clip(_highest_around(first_beat_logits, 2)[beats], -MAX_EVIDENCE, MAX_EVIDENCE)
    # The centre of each peak instead of its frame: 20 ms steps are coarse next to a 16th note of 125 ms.
    around = np.clip(beats[:, None] + np.arange(-2, 3), 0, len(beat_logits) - 1)
    weight = 1 / (1 + np.exp(-np.asarray(beat_logits, dtype=float)[around]))
    centres = np.where(weight.max(axis=1) > 0.05, (around * weight).sum(axis=1) / weight.sum(axis=1), beats)
    return BeatResult((centres / FPS).tolist(), scores.tolist())


def _download_model() -> None:
    """Fetch the model (81 MB) the first time. The checksum makes sure it is the file we tested."""
    if BEAT_MODEL_PATH.exists():
        return
    import torch

    BEAT_MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    print("Downloading the beat model (81 MB, first time only)...")
    torch.hub.download_url_to_file(BEAT_MODEL_URL, str(BEAT_MODEL_PATH), hash_prefix=BEAT_MODEL_SHA256, progress=False)


def _highest_around(values, reach: int) -> np.ndarray:
    """Highest value within `reach` frames of each frame: a beat's peak can be off by a frame or two."""
    padded = np.pad(np.asarray(values, dtype=float), reach, mode="edge")
    return np.lib.stride_tricks.sliding_window_view(padded, 2 * reach + 1).max(axis=1)


def find_beats(beat_logits) -> np.ndarray:
    """Frames of the best evenly flowing sequence of beats."""
    evidence = _highest_around(np.clip(beat_logits, -MAX_EVIDENCE, MAX_EVIDENCE), 1) + BEAT_BONUS
    gaps = np.unique(np.geomspace(60 * FPS / FASTEST, 60 * FPS / SLOWEST, 60).round().astype(int))
    change = -SPEED_CHANGE_COST * np.log(gaps[:, None] / gaps[None, :]) ** 2
    # best[t, g]: most evidence of any sequence that ends with a beat at frame t, one gap g after the beat before
    best = np.repeat(evidence[:, None], len(gaps), axis=1)
    before = np.full(best.shape, -1)
    for t in range(gaps[0], len(evidence)):
        fits = gaps <= t
        options = best[t - gaps[fits]] + change[fits]
        choice = options.argmax(axis=1)
        gain = options[np.arange(len(choice)), choice]
        better = np.flatnonzero(gain > 0)
        best[t, better] += gain[better]
        before[t, better] = choice[better]
    t, gap = np.unravel_index(best.argmax(), best.shape)
    beats = [t]
    while before[t, gap] >= 0:
        t, gap = t - gaps[gap], before[t, gap]
        beats.append(t)
    return np.array(beats[::-1])


def find_bars(found: BeatResult, notes: Sequence[Tuple[float, float]], per_bars: Sequence[int] = (4, 3, 2)) -> Tuple[int, int]:
    """(beats per bar, index of the first beat that starts a bar). notes: (start, end) in seconds, at least 2 beats."""
    standard = lambda x: (x - x.mean()) / (x.std() + 1e-9)
    beats = np.asarray(found.beat_times)
    signal = standard(np.asarray(found.first_beat_scores))
    if len(notes):
        starts, ends = np.asarray(notes, dtype=float).T
        near = np.abs(starts[None, :] - beats[:, None]) < 0.12 * np.median(np.diff(beats))
        longest = np.where(near, np.minimum(ends - starts, 4.0), 0.0).max(axis=1)
        signal = signal + standard(longest) + 0.5 * standard(near.sum(axis=1).astype(float))
    options = [(per_bar, first) for per_bar in per_bars for first in range(per_bar)]
    fit = lambda o: signal[o[1]::o[0]].mean() * np.sqrt(len(signal[o[1]::o[0]]))
    per_bar, first = max((o for o in options if len(signal) > o[1]), key=fit)
    if per_bar == 2 and 4 in per_bars and len(signal) >= 16:
        one, three = signal[first::4], signal[first + 2::4]
        difference = (one.mean() - three.mean()) / np.sqrt(one.var() / len(one) + three.var() / len(three) + 1e-9)
        if abs(difference) > HALVES_DIFFER:
            per_bar, first = 4, first if difference > 0 else first + 2
    return per_bar, first


def quarter_grid(
    found: BeatResult, notes: Sequence[Tuple[float, float]], correction: Optional[BarCorrection] = None
) -> Tuple[float, np.ndarray, str]:
    """(tempo, time of every quarter note from the first bar line on, time signature) for the whole song."""
    if correction is not None:
        return _corrected_grid(found, notes, correction)
    per_bar, first = find_bars(found, notes)
    quarters, meter = to_quarters(found.beat_times, found.beat_times[first::per_bar], [start for start, _ in notes])
    return tempo_of(quarters), quarters, meter


def _corrected_grid(
    found: BeatResult, notes: Sequence[Tuple[float, float]], correction: BarCorrection
) -> Tuple[float, np.ndarray, str]:
    """quarter_grid() with the user's choices. Choosing exactly what was found gives the same grid as no correction."""
    beats, scores = np.asarray(found.beat_times), np.asarray(found.first_beat_scores)
    per_bar, unit = CORRECTED_METERS[correction.time_signature]
    if correction.time_signature == "6/8" and not splits_in_three(beats, [start for start, _ in notes]):
        per_bar, unit = 3, 1.0  # the beats found are quarter notes, not dotted ones
    if correction.tempo == "half" and len(beats) >= 4:
        keep = find_bars(found, notes)[1] % 2  # so that the bar lines found stay on a beat
        beats, scores = beats[keep::2], scores[keep::2]
    elif correction.tempo == "double":
        between = np.arange(1, len(beats))
        scores = np.insert(scores, between, scores.min())
        beats = np.insert(beats, between, (beats[:-1] + beats[1:]) / 2)
    found = BeatResult(beats.tolist(), scores.tolist())
    found_per_bar, first = find_bars(found, notes)
    if found_per_bar != per_bar:
        first = find_bars(found, notes, (per_bar,))[1]
    quarters = _quarters(beats, (first + correction.first_bar_shift) % per_bar, per_bar, unit)
    return tempo_of(quarters), quarters, correction.time_signature


def tempo_of(beat_times: Sequence[float]) -> float:
    return 60.0 / float(np.median(np.diff(beat_times)))


def splits_in_three(beats, onsets) -> bool:
    """Do the notes between beats sit on thirds of the beat, rather than on halves and quarters?"""
    onsets = np.asarray([t for t in onsets if beats[0] <= t < beats[-1]])
    phase = np.interp(onsets, beats, np.arange(len(beats))) % 1
    near = lambda spots: sum(int(np.sum(np.abs(phase - s) < 0.06)) for s in spots)
    return near([1 / 3, 2 / 3]) > near([1 / 4, 1 / 2, 3 / 4])


def to_quarters(beats, downbeats, onsets=()) -> Tuple[np.ndarray, str]:
    """Turn beats and downbeats into (time of every quarter note from the first bar line on, time signature)."""
    beats = np.asarray(beats, dtype=float)
    down = sorted({int(np.argmin(np.abs(beats - d))) for d in downbeats})
    per_bar = Counter(np.diff(down).tolist()).most_common(1)[0][0] if len(down) > 1 else 4
    meter, unit = METERS.get(per_bar, METERS[4])
    per_bar = per_bar if per_bar in METERS else 4
    # Two beats per bar is 2/4, or 6/8 counted in dotted quarters. The notes in between tell which.
    if per_bar in (2, 3, 4) and splits_in_three(beats, onsets):
        meter, unit = f"{3 * per_bar}/8", 1.5
    return _quarters(beats, down[0] if down else 0, per_bar, unit), meter


def _quarters(beats: np.ndarray, first: int, per_bar: int, unit: float) -> np.ndarray:
    """Time of every quarter note. first: index of a beat that starts a bar; unit: quarters per beat."""
    # Add beats in front so that beat 0 is a bar line and the first downbeat falls on one too.
    missing = -first % per_bar
    beats = np.concatenate([beats[0] - np.arange(missing, 0, -1) * (beats[1] - beats[0]), beats])
    positions = np.arange(len(beats)) * unit
    return np.interp(np.arange(0, positions[-1] + 1e-9), positions, beats)
