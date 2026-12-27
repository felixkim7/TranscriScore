# Held notes: tie them instead of striking them again

Status: accepted on 2026-12-27, after the user listened to before and after

## Problem

`_sweep_line_segments` in `musicxml_service.py` cuts the music wherever any note starts or stops,
but doesn't record which notes carry on from the piece before. That causes two faults:

- A held note is written again at every cut, without a tie, so it plays as repeated strikes.
- A note repeated with no gap has the same pitches before and after the strike, so the pieces are
  merged and the second strike disappears.

On the six test clips the first adds 48% extra notes to the sheet. The second loses up to 12% of
the strikes on piano (`beethoven_3_1`: 37 of 298), 25% on a bass stem and about 10% on drums.

## Change

Each segment records which of its pitches are held over. Held pitches are tied, and pieces are
merged only if nothing was struck between them. Drums write only the voices that were struck.

## Pass criteria (written before the code)

1. Every strike that reaches the sheet builder appears exactly once, with the same length: none
   added and none lost.
2. `beat` rises on every clip except possibly `schubert_664_1`, to about the level measured before
   sheet building (72.9 / 61.0 / 78.1 / 93.8 / 6.6 / 14.8).
3. `notes` and `+end` don't change, since transcription isn't touched.
4. `length` may FALL to the level before sheet building (37 / 32 / 32 / 60 / 16 / 20). Cutting held
   notes also hid the fact that Basic Pitch lets notes ring too long. That is not a reason to
   reject this change, but it has to be reported.
5. A full six-stem score still opens in MuseScore, and every bar has the right number of beats.
6. The user listens to before and after, and decides.

## Results

Measured with the fixed scorer (see the end of this file).

| clip | notes | +end | beat | bar | length |
|---|---|---|---|---|---|
| sample2 | 69.8 (+0.0) | 35.2 (+0.0) | 71.1 (+20.1) | 71.1 (+20.1) | 38.6 (-2.8) |
| beethoven_3_1 | 79.8 (+0.0) | 12.5 (+0.0) | 58.8 (+8.1) | 58.8 (+8.1) | 33.5 (-0.4) |
| bach_862 | 85.2 (+0.0) | 10.8 (+0.0) | 77.7 (+14.6) | 9.7 (+0.4) | 32.0 (-18.9) |
| bach_863 | 90.3 (+0.0) | 54.7 (+0.0) | 91.6 (+22.2) | 13.9 (+1.1) | 60.0 (+8.7) |
| schubert_664_1 | 78.1 (+0.0) | 18.4 (+0.0) | 6.3 (-1.3) | 5.2 (-1.2) | 5.9 (-6.6) |
| rachmaninoff_23_6 | 77.4 (+0.0) | 17.1 (+0.0) | 13.8 (+2.1) | 13.8 (+2.1) | 20.0 (-13.3) |
| **average** | 80.1 (+0.0) | 24.8 (+0.0) | **53.2 (+11.0)** | **28.8 (+5.1)** | **31.7 (-5.6)** |

1. Pass. The strikes and lengths in the MusicXML match the notes given to the sheet builder exactly
   on 24 of 24 tracks (six test clips and the six stems of sample5, sample6 and sample7).
2. Pass. `schubert_664_1` has too few notes on the right beat for its small drop to mean anything.
3. Pass.
4. `length` fell as expected, by 5.6 on average.
5. Pass. The combined sample5 score opens in MuseScore, and every bar in the 24 tracks adds up.
6. Pass. The user listened and accepted the change.

`scripts/test_musicxml.py --check` covers both faults. It fails on the old code.

## Found on the way

- Fixed, with the user's approval: `eval/score.py` read a tie on one note of a chord as a tie on the
  whole chord. The references and the old baseline score the same with and without the fix. On the
  new output it had misread at most 6 notes per clip, which moved `beat` by 0.5 or less and `length`
  by 0.7 or less.
- Not changed: the one-octave-per-hand limit drops 7% of the strikes on the test clips, up to 14% on
  `schubert_664_1`. That is more than the 5% noted earlier.
- Not changed: MuseScore's batch mode (`-j`) crashes with old and new files alike. The app doesn't use it.
