"""Run from backend/: venv/Scripts/python.exe tests/test_piano_notes.py"""

import sys
import tempfile
from pathlib import Path

import pretty_midi

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.piano_transcription_service import read_notes


def test_pedal_lengthens_notes():
    """Keys released early while the pedal is down ring on, but not past the next note or the pedal's release."""
    midi, piano = pretty_midi.PrettyMIDI(), pretty_midi.Instrument(program=0)
    piano.notes = [pretty_midi.Note(80, pitch, start, end) for pitch, start, end in
                   [(60, 0.0, 0.3), (64, 0.02, 1.5), (67, 1.0, 1.2), (72, 3.0, 3.2), (74, 4.0, 4.5)]]
    piano.control_changes = [pretty_midi.ControlChange(64, value, t) for value, t in [(100, 0.1), (0, 2.0)]]
    midi.instruments.append(piano)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "x.mid"
        midi.write(str(path))
        ends = {n.pitch: round(n.offset, 2) for n in read_notes(path)}
    assert ends == {60: 1.0, 64: 1.5, 67: 2.0, 72: 3.2, 74: 4.5}, ends


if __name__ == "__main__":
    test_pedal_lengthens_notes()
    print("passed")
