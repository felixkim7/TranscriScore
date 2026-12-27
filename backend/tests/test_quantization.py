"""Run: venv/Scripts/python.exe tests/test_quantization.py"""

import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.transcription import NoteEvent
from app.services import quantization_service


def test_short_notes_are_kept():
    """A staccato note shorter than half a 16th starts and ends on the same grid line. It must survive."""
    notes = [
        NoteEvent(pitch=60, onset=1.0, offset=1.03, duration=0.03, velocity=80, confidence=1.0),
        NoteEvent(pitch=62, onset=2.0, offset=2.5, duration=0.5, velocity=80, confidence=1.0),
    ]
    with tempfile.TemporaryDirectory() as folder:
        audio = Path(folder) / "silence.wav"
        sf.write(audio, np.zeros(22050 * 4), 22050)
        quantization_service.INTERMEDIATE_DIR = Path(folder)  # leave storage/ alone
        result = quantization_service.run(notes, str(audio), tempo_bpm=60.0, reference_beat_times=np.arange(5.0))
    assert [(n.pitch, n.onset_beat, n.duration_beats) for n in result.notes] == [(60, 1.0, 0.25), (62, 2.0, 0.5)]


if __name__ == "__main__":
    test_short_notes_are_kept()
    print("check passed")
