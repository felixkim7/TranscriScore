"""Run from backend/: venv/Scripts/python.exe tests/test_beats.py"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.beat_service import FPS, find_bars, from_logits, to_quarters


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


if __name__ == "__main__":
    test_waltz_that_slows_down()
    test_time_signature()
    print("passed")
