"""Run from backend/: venv/Scripts/python.exe tests/test_beats.py"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.job import BarCorrection
from app.services.beat_service import FPS, BeatResult, find_bars, from_logits, quarter_grid, to_quarters


def test_waltz_that_slows_down():
    """It slows down by a third, the model misses one beat and imagines another."""
    times = np.cumsum(np.linspace(0.5, 0.75, 60))
    frames = (times * FPS).round().astype(int)
    beat, first = np.full(frames[-1] + 50, -8.0), np.full(frames[-1] + 50, -8.0)
    beat[frames], first[frames[1::3]] = 5.0, 3.0
    beat[frames[20]] = -4.0
    beat[(frames[40] + frames[41]) // 2] = 2.0
    found = from_logits(beat, first)
    assert len(found.beat_times) == 60 and np.abs(np.array(found.beat_times) - times).max() < 0.05, found.beat_times
    assert find_bars(found, []) == (3, 1)
    # The model hears a first beat everywhere; only the long notes tell where the bars of 4 start.
    first[frames] = 3.0
    notes = [(t, t + (2.0 if i % 4 == 2 else 0.3)) for i, t in enumerate(times)]
    assert find_bars(from_logits(beat, first), notes) == (4, 2)


def test_time_signature():
    beats = np.arange(1.0, 13.0, 0.5)
    quarters, meter = to_quarters(beats, beats[1::3])  # one pickup beat, then bars of three
    assert meter == "3/4" and np.allclose(quarters[3], beats[1]) and np.allclose(np.diff(quarters), 0.5), (meter, quarters)
    quarters, meter = to_quarters(beats, beats[::6])
    assert meter == "6/8" and np.allclose(np.diff(quarters), 1.0), (meter, quarters)
    beats = np.arange(1.0, 13.0, 1.5)
    quarters, meter = to_quarters(beats, beats[::2], onsets=np.arange(1.0, 11.0, 0.5))
    assert meter == "6/8" and np.allclose(np.diff(quarters), 1.0), (meter, quarters)
    assert to_quarters(beats, beats[::2], onsets=np.arange(1.0, 11.0, 0.75))[1] == "2/4"


def test_user_correction():
    """A song in 4/4 at 120 bpm whose bars start on beat 1, played in eighth notes."""
    beats = np.arange(1.0, 33.0, 0.5)
    found = BeatResult(beats.tolist(), [3.0 if i % 4 == 1 else -3.0 for i in range(len(beats))])
    notes = [(t, t + 0.2) for t in np.arange(1.0, 32.0, 0.25)]
    grid = lambda **choice: quarter_grid(found, notes, BarCorrection(**{"time_signature": "4/4", **choice}))
    bar_line = lambda quarters, per_bar, beat=1: any(np.isclose(quarters[::per_bar], beats[beat]))

    tempo, quarters, meter = quarter_grid(found, notes)
    same = grid()
    assert (tempo, meter) == (same[0], same[2]) == (120, "4/4") and np.array_equal(quarters, same[1])
    assert bar_line(quarters, 4)

    moved = grid(first_bar_shift=1)[1]
    assert not bar_line(moved, 4) and bar_line(moved, 4, beat=2)
    tempo, quarters, _ = grid(tempo="half")
    # Each bar now covers two of the old ones, so it can start at either.
    assert np.isclose(tempo, 60) and (bar_line(quarters, 4) or bar_line(quarters, 4, beat=5))
    tempo, quarters, _ = grid(tempo="double")
    assert np.isclose(tempo, 240) and bar_line(quarters, 4)
    assert grid(time_signature="2/4")[2] == "2/4" and bar_line(grid(time_signature="2/4")[1], 2)
    # Eighth notes between the beats: the beats are quarters, so a 6/8 bar holds three of them.
    tempo, quarters, meter = grid(time_signature="6/8")
    assert meter == "6/8" and np.isclose(tempo, 120)
    # Three notes per beat: the beats are dotted quarters, so there are 1.5 quarters in each.
    notes = [(t, t + 0.1) for t in np.arange(1.0, 32.0, 0.5 / 3)]
    assert np.isclose(quarter_grid(found, notes, BarCorrection(time_signature="6/8"))[0], 180)


if __name__ == "__main__":
    test_waltz_that_slows_down()
    test_time_signature()
    test_user_correction()
    print("passed")
