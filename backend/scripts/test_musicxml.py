"""Standalone smoke test for musicxml_service.

Usage:
    python scripts/test_musicxml.py                        # first file in samples/, re-transcribes + re-quantizes
    python scripts/test_musicxml.py --file ../samples/sample2.mp3
    python scripts/test_musicxml.py --from-cache sample2    # reuse storage/intermediate/sample2.quantized.json
    python scripts/test_musicxml.py --check                # self-test: no note is struck twice or lost
"""

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config.settings import SAMPLES_DIR
from app.schemas.transcription import QuantizationResult, QuantizedNoteEvent
from app.services import musicxml_service, quantization_service, transcription_service


def pick_default_file() -> Path:
    candidates = sorted(
        p for p in SAMPLES_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".flac", ".m4a")
    )
    if not candidates:
        raise SystemExit(f"No audio files found in {SAMPLES_DIR}")
    return candidates[0]


def check() -> None:
    """Every note played must be written exactly once, at its full length."""
    from eval.score import read_score

    played = [  # onset, pitch, length in beats
        [0.0, 40, 3.0],  # held...
        [1.0, 47, 1.0],  # ...while another note starts and stops
        [4.0, 43, 1.0],  # struck three times with no gap
        [5.0, 43, 1.0],
        [6.0, 43, 1.0],
        [7.0, 45, 6.0],  # crosses two barlines and is longer than MAX_DURATION_BEATS
    ]
    notes = [
        QuantizedNoteEvent(pitch=p, onset_beat=s, offset_beat=s + l, duration_beats=l, velocity=80, confidence=1.0)
        for s, p, l in played
    ]
    for label in ("bass", "piano_accompaniment"):
        result = QuantizationResult(tempo_bpm=120.0, stem_label=label, notes=notes)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "check.musicxml"
            musicxml_service.build_score([result], title="check").write("musicxml", fp=str(path))
            written = read_score(path)["notes"]
        assert written == played, f"{label}: {written}"
    print("check passed")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Run the self-test and exit")
    parser.add_argument("--file", help="Path to an audio file (defaults to first file in samples/)")
    parser.add_argument(
        "--from-cache",
        metavar="STEM_NAME",
        help="Skip transcription+quantization; load storage/intermediate/<STEM_NAME>.quantized.json instead",
    )
    args = parser.parse_args()
    if args.check:
        return check()

    if args.from_cache:
        result = quantization_service.load_quantization_result(args.from_cache)
        output_name = args.from_cache
        print(f"Loaded cached quantization result for: {args.from_cache}")
    else:
        audio_path = Path(args.file) if args.file else pick_default_file()
        output_name = audio_path.stem
        print(f"Transcribing: {audio_path}")
        note_events = transcription_service.run(str(audio_path))
        print(f"Raw note events: {len(note_events)}")
        result = quantization_service.run(note_events, audio_path=str(audio_path))

    print(f"Tempo: {result.tempo_bpm:.2f} BPM, {len(result.notes)} quantized notes")

    musicxml_path = musicxml_service.run(result, output_name=output_name)
    print(f"MusicXML written to: {musicxml_path}")


if __name__ == "__main__":
    main()
