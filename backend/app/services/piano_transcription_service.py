"""Piano audio -> note events, with Transkun (https://github.com/Yujia-Yan/Transkun).

Transkun is made for piano only, and finds its notes and their ends far better than Basic Pitch does. Called by
transcription_service.run() for piano stems. Scores: docs/experiments/2026-12-27-transkun-and-steady-bars.md.
"""

import subprocess
import sys
import tempfile
from bisect import bisect_right
from pathlib import Path
from typing import List

import pretty_midi

from app.schemas.transcription import NoteEvent

CHORD_SPREAD_SECONDS = 0.06  # notes that start this close together are one chord, not one after the other


def run(input_path: str) -> List[NoteEvent]:
    """Transcribe a piano recording (a 16-bit WAV, or any other format if ffmpeg is installed)."""
    with tempfile.TemporaryDirectory() as folder:
        midi_path = Path(folder) / "piano.mid"
        # As a module of this Python, not the bare command: that one only resolves in an activated venv.
        subprocess.run([sys.executable, "-m", "transkun.transcribe", str(input_path), str(midi_path)], check=True)
        return read_notes(midi_path)


def read_notes(midi_path: Path) -> List[NoteEvent]:
    """Notes of a piano MIDI file, with their ends written the way a sheet would.

    Transkun ends a note where the key is released. If the pedal is down then, the note still sounds, and
    pianists let go of keys early because of that. So such a note lasts until the pedal is released, or until
    the next notes start, whichever comes first.
    """
    midi = pretty_midi.PrettyMIDI(str(midi_path))
    events = []
    for instrument in midi.instruments:
        pedal = sorted((c.time, c.value >= 64) for c in instrument.control_changes if c.number == 64)
        starts = sorted(n.start for n in instrument.notes)
        for n in instrument.notes:
            end = n.end
            now = bisect_right(pedal, (n.end, True)) - 1
            if now >= 0 and pedal[now][1]:
                released = next((t for t, down in pedal[now + 1:] if not down), midi.get_end_time())
                following = bisect_right(starts, n.start + CHORD_SPREAD_SECONDS)
                next_start = starts[following] if following < len(starts) else released
                end = max(end, min(released, next_start))
            if end <= n.start:
                continue
            events.append(
                NoteEvent(
                    pitch=n.pitch,
                    onset=n.start,
                    offset=end,
                    duration=end - n.start,
                    velocity=n.velocity,
                    # Transkun gives no confidence. With all notes equal, the quantizer drops none as least confident.
                    confidence=1.0,
                    stem_label="piano_accompaniment",
                )
            )
    return events
