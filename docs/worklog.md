# Work log

What was done, why, and how it was checked. Moved out of `CLAUDE.md` so that file stays
short enough to load every session. Open items stay in `CLAUDE.md`'s Quality backlog.
Newest entry first; everything from "Moved from CLAUDE.md" down is the original text, unchanged.

## 2026-12-27: Transkun for piano, and bars that don't slip

- **Piano notes** now come from Transkun (`piano_transcription_service.py`). Other instruments stay with
  Basic Pitch. Notes held by the pedal are written longer.
- **Beats, bar lines and time signature** come from `beat_service.py`: Beat This! listens, then one search
  over the whole song finds a steady beat, one time signature and one first beat. Replaces librosa's
  beats and the fixed 4/4. Jobs saved before this keep the old behaviour.
- **Short notes** that round to nothing are written as a 16th instead of dropped.
- **Stems without an instrument** (40 dB below the song) are left out, so their noise no longer becomes notes.
- **Test songs** now include pop, rock, folk and metal with several instruments: 5 for development and 5
  for the final check, run once:

| | notes | +end | beat | bar | length |
|---|---|---|---|---|---|
| app before | 43.9 | 17.2 | 21.0 | 16.5 | 25.9 |
| app now | 50.2 | 28.1 | 55.6 | 40.9 | 47.9 |

Two of the criteria on the development songs failed, both because the bars still slip once in a Bach prelude in 6/8,
and one final-check criterion can be read either way. The user saw this and chose to adopt it. Adds
`transkun` and `beat-this` to `requirements.txt`, and an 81 MB model downloaded on first use. Details:
`docs/experiments/2026-12-27-transkun-and-steady-bars.md`.

## 2026-12-27: Compared three pretrained models, app unchanged

Scored Transkun (notes), Beat This! (beats) and Rubato (audio straight to MusicXML) against today's
app, on the six clips and on 30 new held-out ones (`eval/clips_test.json`). Averages over the 30:

| | notes | beat | length |
|---|---|---|---|
| app today | 77.6 | 23.2 | 27.1 |
| Transkun | 99.1 | 25.6 | 37.5 |
| Beat This! | 77.6 | 34.6 | 31.3 |
| Rubato | 97.5 | 46.9 | 85.3 |

Transkun passed its criteria on both sets and Beat This! failed on both. Rubato made the best sheets
but missed two criteria on the 30 clips, and its licence is AGPL-3.0, so the user still has to decide.
Found on the way: the quantizer drops notes that round to zero length, which hides most of Transkun's
gain. Also fixed how `eval/score.py` lines up 6/8 pieces and added a `passage` column; the app's own
scores didn't move. Criteria, verdicts and caveats: `docs/experiments/2026-12-27-model-comparison.md`.

## 2026-12-27: Held notes are tied, repeated notes are kept

`musicxml_service.py` struck a held note again wherever another note started or stopped, and merged
a note repeated with no gap into one long note. Each segment now records which pitches are held
over; those are tied, and pieces are merged only if nothing was struck between them. Average
`beat` rose from 42.2 to 53.2. Average `length` fell from 37.2 to 31.7, as predicted: the cuts had
hidden the fact that Basic Pitch lets notes ring too long. Also fixed how `eval/score.py` reads a
tie on one note of a chord. The baseline now holds the new scores. Details and per-clip numbers:
`docs/experiments/2026-12-27-held-note-ties.md`.

## 2026-12-27: Scoring baseline

Added `backend/eval/`, which scores the app's output against real sheet music. No app code
changed. The numbers below are from before the tie fix above. Six clips: `sample2` plus five
45-second piano recordings from ASAP/MAESTRO, chosen to cover 3/4, 6/8, pickups and rubato. Running the app twice gave identical scores, so any change
in the numbers comes from a code change. Column meanings are at the top of `eval/score.py`.

| clip | notes | +end | beat | bar | length |
|---|---|---|---|---|---|
| sample2 (4/4, steady) | 69.8 | 35.2 | 51.0 | 51.0 | 41.4 |
| beethoven_3_1 (4/4, fast) | 79.8 | 12.5 | 50.7 | 50.7 | 33.9 |
| bach_862 (3/4) | 85.2 | 10.8 | 63.1 | 9.3 | 50.9 |
| bach_863 (6/8) | 90.3 | 54.7 | 69.5 | 12.9 | 51.3 |
| schubert_664_1 (4/4, pickup) | 78.1 | 18.4 | 7.6 | 6.4 | 12.5 |
| rachmaninoff_23_6 (4/4, rubato) | 77.4 | 17.1 | 11.7 | 11.7 | 33.3 |
| **average** | **80.1** | **24.8** | **42.2** | **23.7** | **37.2** |

Where the `beat` score is lost, using the same detected notes each time:

| clip | placed with the true beats | after the app's quantizer | in the final sheet | sheet notes that re-strike a held note |
|---|---|---|---|---|
| sample2 | 70.3 | 72.9 | 51.0 | 268 of 578 |
| beethoven_3_1 | 75.6 | 61.0 | 50.7 | 160 of 411 |
| bach_862 | 84.9 | 78.1 | 63.1 | 188 of 457 |
| bach_863 | 88.1 | 93.8 | 69.5 | 169 of 402 |
| schubert_664_1 | 68.9 | 6.6 | 7.6 | 312 of 537 |
| rachmaninoff_23_6 | 71.6 | 14.8 | 11.7 | 332 of 576 |
| **average** | **76.6** | **54.5** | **42.3** | **48%** |

- **Beat tracking** costs the most, and almost all of it on the two expressive pieces.
- **Held notes are struck again.** `_sweep_line_segments` cuts a note wherever another one starts
  or stops, and `_build_staff_part` writes the pieces as separate notes without ties. Checked in
  the MusicXML itself: nearly half of the notes on the page are not real key presses.
- **4/4 only** drops `bar` to about 10 on the 3/4 and 6/8 pieces even where `beat` is good.
- **Note ends** are poor whether the reference ends at key release or when the pedal lifts
  (average of the five ASAP clips: 22.7 and 30.9).

Correction to an older figure: the "~60% over-detection" for `sample2` compared single pitches
with chords. Pitch against pitch it is 428 detected vs. about 375 written, roughly 14%.

---

# Moved from CLAUDE.md

## Quality backlog (your side)

The backbone (steps 2, 3, 4, 6) works end-to-end but is intentionally rough. Once the
backbone was working, the plan was to circle back and improve each stage:

- [x] Q1. **Quantization quality (partial)** — `quantization_service.py` now maps each
      note's onset/offset to a fractional beat position by interpolating between real
      detected beat times (`librosa.beat.beat_track`, extrapolating at clip edges)
      instead of assuming one constant BPM, so the grid follows the actual tempo curve.
      Confidence filtering is now percentile-based (drops the bottom 10% of notes per
      clip) instead of a flat 0.2 cutoff that was filtering ~0 notes in practice.
      Also added `_merge_sustained_fragments()`: Basic Pitch sometimes emits one
      continuously-held note as 2+ back-to-back same-pitch fragments (~24% of notes on
      `sample2` were affected) — merged when the gap is tiny AND velocity doesn't
      increase (a real re-attack strikes as loud or louder; a split sustain decays),
      so a genuine repeated note isn't wrongly merged. Verified against real data before
      shipping (67 decaying-pattern vs 45 increasing-pattern candidates found first).
      **Still open:** no explicit rest insertion or tie generation across barlines in
      this stage (handled implicitly by musicxml_service's sweep-line instead), no
      merging for non-identical-pitch legato phrases.
- [x] Q2. **MusicXML/chord quality (partial)** — `musicxml_service.py`'s staff-splitting
      is rebuilt around `_split_two_hands()`: a direct search over every pair of
      octave-wide (MAX_CHORD_SPAN=12 semitones) pitch windows, picking whichever pair
      covers the most notes — correct by construction, so neither staff can ever exceed
      an octave from this step alone. `_assign_staff_per_note()` uses one combined
      sweep-line timeline (all notes, both hands) so a note's staff is decided once,
      at its own onset, and can't flip mid-hold. `_drop_octave_overflow()` handles the
      residual case where cross-onset overlap (two notes each correctly assigned at
      their own onset time can still end up sounding together later) still produces a
      too-wide combined chord on one staff — drops the pitches outside that segment's
      densest octave window (~5% of notes on real test clips) rather than reassigning,
      since two iterative "move overflow to the other staff" designs were tried and
      both hit stable oscillation (fixing one staff's violation recreated it on the
      other, indefinitely — verified by tracing violation counts pass-by-pass).
      Verified on two real clips: 0 chord-width violations, 0 pitch/duration coverage
      loss (for surviving notes), 0 notes double-assigned to both staves, still exactly
      1 voice per staff.
      **Still open:** no key signature detection, time signature still hardcoded 4/4,
      the ~5% dropped-note rate in dense passages is a real (if rare) trade-off, not
      eliminated.
- [x] Q4. **Transcription revisit** — `transcription_service.py` now calls Basic Pitch
      with `onset_threshold=0.6` (was the 0.5 default). At 0.5, real piano sustain was
      frequently split into 2+ back-to-back same-pitch fragments — verified up to 44%
      of raw notes on one real test clip (`sample.mp3`). Tested 0.6 and 0.7 against
      both clips using time-overlap matching (not exact-onset matching, which falsely
      flags small timing shifts as "lost notes"): both eliminate most split-fragments
      with **zero verified loss of real, high-confidence notes** — every apparently
      "missing" note had a same-pitch, time-overlapping replacement. Chose 0.6 over
      0.7 (which cut further) as the smaller deviation from Basic Pitch's own tested
      default. Did not touch `frame_threshold`/`minimum_note_length` — tested raising
      `minimum_note_length` first and it barely reduced the split-fragment rate (only
      discards short notes outright), confirming `onset_threshold` was the correct
      lever. Verified: 428/350 raw/quantized notes on `sample2.mp3`,
      647/352 on `sample.mp3`; full pipeline (transcribe → quantize → musicxml →
      export) runs clean on both.
- [x] **Key signature detection** — prioritized ahead of Q3 (export formats): MSCZ
      export already works well, and getting the notation itself more correct matters
      more right now than adding export file formats. `_detect_key()` in
      `musicxml_service.py` uses music21's built-in Krumhansl-Schmuckler-style key
      analysis over a flat Stream of the stem's notes (weighted by duration). Detected
      once per stem and applied consistently to every staff (so treble/bass never
      disagree). Verified on both real clips with strong confidence: `sample2.mp3` →
      A major (correlation 0.847), `sample.mp3` → C minor (correlation 0.833). Known
      limitation: relative major/minor ambiguity (e.g. C major vs. A minor share the
      same notes) is inherent to pitch-class-only key detection, not fixable without
      deeper harmonic analysis — not something this pass addresses.
- [x] **Real time-signature estimation — tried via madmom, then reverted; 4/4 hardcoded
      instead.** `quantization_service._detect_time_signature()` (madmom's
      `RNNDownBeatProcessor` + `DBNDownBeatTrackingProcessor` for downbeat tracking)
      worked and was verified correct on both test clips, but madmom's install cost
      turned out to be very high for this one feature: no pre-built Windows wheel, a
      from-source Cython + MSVC build (needed installing Visual Studio Build Tools
      system-wide), and hand-patching 3 separate Python 3.11/numpy compatibility
      breaks directly inside the installed package — none of which was tracked by
      requirements.txt, so it would all need repeating on any fresh machine/venv.
      Considered Essentia as an alternative (also referenced in the original project
      proposal): ruled out immediately — it has no Windows wheel at all, and its
      source build fails on Windows with an internal error in Essentia's own
      `setup.py`, not something patchable the way madmom's deprecated-API issues were.
      **Decision: removed madmom entirely** (`_detect_time_signature`, the numpy
      compatibility shim, `TIME_SIGNATURE_CANDIDATES`, uninstalled from the venv and
      from `requirements.txt`). `QuantizationResult.time_signature` is now always
      `DEFAULT_TIME_SIGNATURE = "4/4"` — by far the most common meter, and both test
      clips detected as 4/4 anyway, so no real accuracy was given up for these clips.
      A time-signature picker (alongside the already-planned tempo picker) is tracked
      in `docs/frontend-plan.md` so the user can override it for pieces genuinely in
      3/4, 6/8, etc. Verified after removal: full pipeline runs clean on both clips,
      octave-cap/accidental/measure-integrity invariants all still hold.
- [x] **Fix redundant natural-sign accidentals** — after shipping key signature
      detection, sheet music was showing natural signs on notes that were already
      diatonic to the detected key (e.g. plain A and B in A major, which has no
      reason to ever show either as altered). Root cause: `note.Note(midi_int)` always
      gives the pitch an explicit `natural` Accidental object (not `None`), since
      music21 has no spelling context from a bare MIDI number. `Part.makeAccidentals()`
      (music21's own cautionary-accidental logic) was tried first and found to have a
      real bug for our case: `makeAccidentalsInMeasureStream` only filters
      `pitchPastMeasure` by "foreign to the key" when the current measure has its own
      explicit `Key` element; when it doesn't (our normal case — music21 puts `Key`
      only in the measure where it's set, not every measure), it falls back to
      treating ALL of the previous measure's pitches as needing cautionary
      re-display — confirmed on a minimal repro (20× B4 across 5 measures in A major):
      the first note of every measure after the first kept showing as needing display,
      even though B is fully diatonic and never once altered. Fixed by bypassing
      `makeAccidentals()` entirely: `_suppress_redundant_accidentals()` in
      `musicxml_service.py` compares each pitch directly against `Key.alteredPitches`
      (the letter names the key signature actually sharpens/flattens) and sets
      `displayStatus` accordingly — simpler and unaffected by the measure-boundary bug.
      Verified: 258 → 30 accidentals on `sample2.mp3` (A major), 30 remaining are all
      genuine C/G naturals (deviations from the key, correctly still shown); a
      positive-case test (F# in C major) confirmed the fix doesn't over-suppress real
      accidentals. Octave-cap invariant re-checked, still 0 violations on both clips.
- [x] **Fix notes/chords overflowing past measure boundaries** — after the accidental
      fix, rendered sheet music showed notes crossing barlines and irregular beam/tie
      groupings. Root cause: nothing in segment construction snaps a note/chord's
      cumulative beat position to measure boundaries, so `part.append(element)` can
      place an element that starts inside one measure and extends past the barline
      into the next. `makeMeasures()` alone doesn't split/tie such elements — it just
      lets them overflow, producing measures with more (or, for the next measure,
      fewer) beats than the time signature allows. Confirmed directly: measures 3 and
      4 of `sample2.mp3`'s treble part had 4.25 and 4.75 quarter-note beats instead of
      4.0. Fixed by calling `part.makeTies(inPlace=True)` right after `makeMeasures()`
      in `_build_staff_part` — this is music21's dedicated method for splitting
      elements that cross barlines into properly tied fragments per measure. Verified:
      0 measures (other than the legitimately-partial final one) deviate from 4.0
      beats on either staff, on both real clips; re-checked the accidental-suppression
      and octave-cap fixes still hold (30 accidentals unchanged, 0 octave violations).
- [ ] Q3. **Export quality** — add PDF/PNG/SVG export alongside MSCZ (same
      `export_service.py` subprocess pattern), better error surfacing if MuseScore
      CLI fails or isn't found at `MUSESCORE_PATH`, cleanup of intermediate files.
      Deprioritized behind key/time signature work (see above).
- [x] **Extend `run_pipeline.py` to the full per-stem chain (You)** — done. Decided:
      stems combine into one multi-part MusicXML/MSCZ (not separate files per stem) —
      the user can mute/hide/extract individual parts later in MuseScore or another
      notation program. `run_pipeline.py` now runs Demucs separation → classification
      verification → `transcription_service.run()` → `quantization_service.run()` per
      stem, writes each stem's own MusicXML to `storage/musicxml/stems/` (via the new
      `musicxml_service.write_stem_musicxml()`, for inspecting one stem's transcription
      in isolation), then combines all stems into one score via the new
      `musicxml_service.build_score()`/`run_combined()` and exports one MSCZ via
      `export_service.to_mscz()`.

      Bonus find while testing this: a real, pre-existing bug, not something the
      combining work introduced but only exposed by it. `_build_staff_part()` capped
      any segment (note, chord, OR rest) longer than `MAX_DURATION_BEATS` (4 beats) to
      one element of that length, but still advanced its cursor by the segment's FULL
      length — silently discarding the remainder rather than splitting it into multiple
      consecutive elements. This mattered for combining because stems end at different
      real times (different tempo/length) and MuseScore hard-rejects a multi-part score
      where parts don't all have the same measure count ("Incomplete measure ...
      Found: 0/1. Expected: 4/4."); padding a shorter stem's part out to match the
      longest stem's length produces one large trailing rest segment, which hit exactly
      this truncation bug. Fixed by splitting any over-length segment into a loop of
      multiple `MAX_DURATION_BEATS`-sized elements instead of one capped element.
      Confirmed via MuseScore's own crash logs (`%LOCALAPPDATA%/MuseScore/MuseScore4/
      logs/`, not visible from the CLI's stdout/stderr, which was silent) — this same
      truncation bug could in principle also have been silently dropping real note/
      chord content over 4 beats long in ordinary (non-combined) scores; not yet
      re-audited against real transcriptions for that case specifically.

      Also had to fix the padding math itself: converting a shared "combined end time
      in seconds" into each stem's own beats and rounding independently could still
      land two stems on different final measure counts (their own tempos round the gap
      differently). Fixed by computing the target as the MAX measure count across every
      stem's own conversion of that shared end time, then padding all stems to that one
      shared count.

      Second bonus find, hit when actually running the real pipeline end-to-end (with
      real Demucs separation, not simulated stems) on `sample.mp3`: a real, pre-existing
      bug in `quantization_service._time_to_beat()`'s edge extrapolation. When librosa's
      beat tracker detects its first beat far into a clip (e.g. a separated stem that's
      mostly silence/bleed until real content starts — observed: first detected beat at
      42s into a 53s "piano" stem), extrapolating backward to t=0 using the tight
      interval between the first two detected beats projects across that whole silent
      gap and produces a wildly negative beat position (observed: -101 beats). This
      corrupted `_pad_to_end_beat()`'s assumptions (built on "segments end at some
      positive beat," not "segments start around -101") and produced mismatched, wrong
      measure counts downstream — a different presentation of the same "Incomplete
      measure" MuseScore rejection as the first bug, but a completely different root
      cause. Fixed by flooring the extrapolated result at 0 (a note genuinely can't
      sound before the clip starts). This also changed some stems' quantized note
      counts substantially (e.g. drums 107→4, piano 142→26 quantized notes) — not a
      regression: those notes were never real content at negative time positions, they
      were an artifact of the extrapolation bug placing real near-t=0 audio content at
      fabricated large-negative beat positions, where many then collapsed/duplicate-
      merged once correctly floored to 0.

      Environment fixes needed along the way: `demucs` wasn't in `requirements.txt` or
      installed in this venv at all (added it); installing it transitively upgraded
      `setuptools` to a version that no longer bundles `pkg_resources`, which `resampy`
      (a basic-pitch dependency) imports directly — broke basic-pitch's import chain
      entirely. Pinned `setuptools<81` in `requirements.txt` to fix. Also fixed
      `demucs_service.py` to invoke `[sys.executable, "-m", "demucs", ...]` instead of
      a bare `"demucs"` command — the bare form only resolves if the venv's `Scripts/`
      dir happens to be on `PATH` (e.g. an activated venv shell), and failed with
      `FileNotFoundError` when scripts are run via `./venv/Scripts/python.exe` directly.

      Full pipeline verified end-to-end on `sample.mp3` after both fixes: real Demucs
      separation (htdemucs_6s) → classification → transcription → quantization → 4
      per-stem MusicXML files in `storage/musicxml/stems/` → 1 combined 4-part
      MusicXML → 1 combined MSCZ, all 4 parts matching at 32 measures, MSCZ verified
      to open/re-export cleanly in MuseScore.

      Extended again to use all 6 htdemucs_6s stems (previously bass/other were left
      unused): `DEMUCS_STEM_NAMES` in `settings.py` now includes all 6; `run_pipeline.py`
      trusts `bass`/`other` directly (no classifier exists for them — `classify_stem()`
      only distinguishes guitar vs. piano); `musicxml_service.py` already had a `"bass"`
      routing branch (single bass-clef staff) that was just unused until now, and
      `"other_accompaniment"` falls through to the default piano-grand-staff branch.
      Verified end-to-end with all 6 stems, all parts matching measure counts, MSCZ
      opening cleanly.

      **Tempo reconciliation across stems, done.** Previously each stem kept its own
      independently-detected tempo in the combined score — correct measure *count*
      (via the padding logic above) but not synchronized rhythm, since nothing aligned
      different stems' beats to real seconds. Now: `quantization_service.detect_tempo()`
      runs once on the ORIGINAL mixed audio (before separation) to get one reference
      tempo — the fullest, most reliable single signal, rather than trying to vote among
      6 separated-stem estimates of wildly varying reliability (a stem with only 3-4
      real notes still produces a full, usually-meaningless tempo estimate).
      `quantization_service.reconcile_tempo()` then compares every stem's own detected
      tempo against that reference (ratio within `TEMPO_AGREEMENT_TOLERANCE`, ±8%, counts
      as agreeing) and re-quantizes any stem that disagrees — from its raw, seconds-based
      `NoteEvent`s (not the already-quantized beat-based notes), calling
      `quantization_service.run()` again with `tempo_bpm` forced to the reference. This
      actually re-derives the stem's beat grid against the shared tempo, not just
      relabeling a number. Ratios near 2.0 or 0.5 are flagged distinctly as the classic
      beat-tracker octave error (locked onto the eighth-note or half-note pulse) vs. a
      more general mismatch, since it's such a common, well-understood case.
      `run_pipeline.py`'s `main()` now runs: per-stem quantization (each stem's own
      tempo) → reference tempo detection → reconciliation → per-stem MusicXML (written
      only AFTER reconciliation, so the debug files in `storage/musicxml/stems/` reflect
      the synced tempo) → combine → export. Verified on `sample.mp3`: reference tempo
      147.66 BPM; guitar (73.83 BPM, ratio 0.50) correctly flagged as an octave error and
      re-quantized; vocals (95.70 BPM, ratio 0.65) correctly flagged as disagreeing and
      re-quantized; drums/bass/other/piano left alone (within tolerance). All 6 parts
      still matched at 21 measures after reconciliation; MSCZ verified to open cleanly.

      Time signature is NOT part of this reconciliation — it's still hardcoded 4/4 for
      every stem (see `DEFAULT_TIME_SIGNATURE`), so there's nothing to disagree on yet.
      If real time-signature detection gets added later, the same reference-audio
      approach (detect once from the original mix, reconcile stems against it) should
      apply there too.

      Also fixed in passing: two pre-existing `print()` calls with em-dash characters
      crashed with `UnicodeEncodeError` on this Windows machine's cp949 console
      encoding (non-ASCII characters aren't safe in `print()` output here) — replaced
      with plain hyphens. Only surfaced now because the new reconciliation code's
      logging path was the first to actually execute one of these lines in a real run.

      **Drum recognition, fixed — Basic Pitch was the wrong tool entirely.** User
      reported drums were "almost not being transferred at all." Root cause confirmed
      directly: Basic Pitch is a pitched-note (fundamental-frequency) model, not built
      for unpitched percussion — on a real 50-second drum stem it found only 17
      "notes," all short (~0.15-0.3s), low-confidence (amplitude 0.3-0.45), clustered
      in one narrow pitch range. Not a threshold-tuning problem; the model has no
      concept of a kick/snare/hi-hat.

      Fixed by adding a dedicated `app/services/drum_transcription_service.py`,
      routed to instead of `transcription_service.run()` for the drums stem only
      (`run_pipeline.py`). Uses librosa's onset detector (built for finding transient
      attacks, no pitch assumption) instead of Basic Pitch, then classifies each onset
      into kick/snare/hihat and emits it as a `NoteEvent` using a General MIDI
      percussion pitch number (36/38/42) as a stand-in "pitch" — this lets drum hits
      flow through the existing NoteEvent → quantization → tempo-reconciliation
      pipeline completely unchanged; only `musicxml_service.py`'s new
      `_build_percussion_part()` (percussion clef, `note.Unpitched` at fixed staff
      positions per GM pitch, no key signature) interprets those numbers differently
      from a real melodic pitch.

      Voice classification took two attempts. First tried spectral centroid alone
      (same approach as `classification_service.classify_stem()`), with thresholds
      guessed by ear — checked against 191 real onsets from a real separated drum
      stem and found completely wrong for kick detection: every single real onset's
      centroid landed in the 1000-7000Hz range, because a short post-onset window's
      spectrum is dominated by broadband transient "click" energy regardless of drum
      type, drowning out a kick's actual low-frequency body. Would have classified 0
      of 191 onsets as kick. Fixed with a two-stage approach instead: stage 1 (kick
      vs. not) uses the ratio of STFT energy below 150Hz to the window's total energy
      — this showed a clean bimodal split on the same real data (most onsets near
      ~0.0-0.1, kick-dominated ones above ~0.7); stage 2 (snare vs. hihat, only for
      non-kick onsets) falls back to spectral centroid, at a threshold recalibrated
      from real data's observed range — though this specific split (snare vs. hihat)
      wasn't as cleanly bimodal in the real data checked, so it's flagged as the least
      reliable of the three voice classifications (see settings.py's
      `DRUM_SPECTRAL_CENTROID_SNARE_HZ` comment).

      Verified end-to-end: drums note count went from Basic Pitch's ~3-17 raw notes
      (on `sample.mp3`/`sample5.mp3`) to 110-191 raw onsets with a plausible kick/
      snare/hihat distribution on both files (not degenerate/single-voice), full
      pipeline run producing a combined score with the drums part correctly showing
      a percussion clef and unpitched noteheads, matching measure count with every
      other part, MSCZ verified to open/export cleanly.

      Known simplification, not yet addressed: when multiple drum voices land in the
      same sweep-line segment (simultaneous kick+hihat, common on a real backbeat),
      only one is notated (kick/snare prioritized over hi-hat — see
      `DRUM_VOICE_PRIORITY` in musicxml_service.py) rather than rendering independent
      simultaneous noteheads on one staff — real multi-voice percussion notation was
      out of scope for this pass.

      **Per-sample output folders, fixed — a real cross-sample file collision.** User
      reported `storage/intermediate/`, `storage/midi/`, and `storage/musicxml/`
      wrote every stem's files flat (e.g. `drums.mid`, `piano.notes.json`), keyed only
      by DEMUCS STEM NAME, never the original sample's name. Confirmed as a real bug:
      running `run_pipeline.py` on two different samples silently overwrote each
      other's same-named stem files (running on `sample.mp3` then `sample5.mp3` left
      only `sample5`'s `drums.mid` on disk — `sample.mp3`'s was gone, no error, no
      warning). `storage/stems/` (Demucs's own output) already avoided this by
      nesting under `<model>/<input_sample_stem>/<demucs_stem_name>.wav` — the fix
      extends the same pattern to the other three directories.

      Added `settings.stem_output_dir(base_dir, input_stem)`: returns
      `base_dir/input_stem/` when `input_stem` is given, or `base_dir` unchanged when
      omitted. Threaded an optional `input_stem` parameter through every write/read
      site that needed it: `transcription_service.run()/load_note_events()`,
      `drum_transcription_service.run()`, `quantization_service.run()/
      load_quantization_result()/to_midi()/reconcile_tempo()`, `musicxml_service.
      write_stem_musicxml()`. `run_pipeline.py` now passes the original sample's
      filename stem (e.g. `"sample5"`) through every one of these calls.

      Scope decision: the single-file test scripts (`test_musicxml.py`,
      `test_export.py`, etc. — which transcribe one file directly with no
      separation, so `output_name` already IS the sample name) were deliberately
      NOT changed to nest — there's no collision risk for them, and nesting would
      have changed where their output lands for no benefit. `musicxml_service.run()`/
      `run_combined()` (the single-stem and combined-score writers, keyed by
      `output_name` which is always the sample name already) also didn't need
      changes — only `write_stem_musicxml()` (keyed by Demucs stem name) had the
      actual bug.

      Verified end-to-end on `sample5.mp3`: `storage/intermediate/sample5/`,
      `storage/midi/sample5/`, and `storage/musicxml/stems/sample5/` all created
      correctly with all 6 stems' files nested inside; combined MSCZ still opens
      cleanly. Cleaned up the stale flat files left over from prior runs (before this
      fix) that were silently overwriting each other across samples.

      **Drum MIDI export, added.** User noticed `storage/midi/<sample>/` was missing
      `drums.mid` while every other stem had one. Root cause: `transcription_service.
      run()` gets a MIDI file for free from Basic Pitch's `predict()` (which returns a
      ready-made MIDI object alongside note events) — `drum_transcription_service.
      run()` never had an equivalent, since librosa's onset detector has no built-in
      MIDI export. Fixed by adding `_to_midi()` (builds a `pretty_midi.PrettyMIDI`
      from the raw NoteEvents, same pattern as `quantization_service.to_midi()`) and
      writing it to `storage/midi/` alongside the existing notes JSON. Uses
      `pretty_midi.Instrument(program=0, is_drum=True)` — the `is_drum=True` flag
      routes the instrument to General MIDI channel 10 (the standard percussion
      channel), so pitch 36/38/42 actually plays back as kick/snare/hi-hat in any
      MIDI player/DAW instead of sounding like a piano playing those pitches.
      Verified: `drums.mid` now written correctly (confirmed `is_drum=True`, correct
      pitches/timing on read-back), full pipeline re-run end-to-end with no
      regressions, combined MSCZ still opens cleanly.

      **Drum note dropout in MusicXML, fixed — a real quantization bug, not a
      notation bug.** User reported `drums.musicxml` was "not showing most of the
      notes" even though `drums.mid` (added above) sounded fine. Traced directly:
      188 raw onset-detected hits going into `quantization_service.run()`, only 35
      quantized notes coming out (an 81% drop) — the bug was in quantization, not
      `musicxml_service.py`'s rendering. Root cause: `drum_transcription_service.py`
      gave every hit a fixed `DRUM_ONSET_DEFAULT_DURATION_SECONDS = 0.1` regardless
      of tempo. At the sample's ~160 BPM, a 16th note (the quantization grid's
      snapping resolution) is ~0.094s — almost exactly the same as the fixed
      duration, so a hit's onset and its onset+0.1s offset frequently snapped to the
      SAME beat-grid position, and `quantization_service.run()`'s `if offset_beat <=
      onset_beat: continue` guard (there to drop genuinely-collapsed notes) silently
      dropped it. Confirmed directly: 156 of 188 real onsets (83%) collapsed to
      zero duration after snapping.

      Fixed by scaling each hit's duration to the gap until the NEXT onset instead
      of a fixed value (`_hit_duration()` in drum_transcription_service.py) —
      `DRUM_ONSET_DURATION_FRACTION_OF_GAP` (0.8) of that gap, clamped to
      [`DRUM_ONSET_MIN_DURATION_SECONDS`, `DRUM_ONSET_MAX_DURATION_SECONDS`] = [0.15,
      0.3]s. This scales with actual note density (short between fast hi-hat hits,
      longer between sparse kicks) — long enough to reliably survive snapping at any
      reasonable tempo, short enough not to visually overlap the next hit. The last
      onset in a stem (no "next onset" to measure against) falls back to the gap
      until the clip's end. Verified: quantized drum notes went from 35 to 151 (out
      of 188 raw onsets, 80% survival vs. 19% before) on the same real stem; combined
      MusicXML's drums part now shows 140 unpitched notes (vs. a much sparser count
      before); full pipeline re-run end-to-end, all 6 parts still matching measure
      count, MSCZ verified to open cleanly.

      **Drums playing back as piano in MuseScore, fixed.** User opened the combined
      MSCZ and heard piano-sounding playback on the drum staff, even though notation
      looked correct (percussion clef, unpitched noteheads) and the standalone
      `drums.mid` (fixed earlier) sounded right. Root cause: `_build_percussion_part()`
      never assigned an `Instrument` to the part at all — with no MIDI channel/program
      info in the MusicXML, MuseScore falls back to a default piano sound for
      playback, even though the notation itself renders correctly as percussion.
      This is a separate code path from `drums.mid` (`drum_transcription_service.py`'s
      `_to_midi()`, which does set `is_drum=True` on its `pretty_midi.Instrument`) —
      fixing MIDI export didn't touch MusicXML generation at all.

      Fixed by adding `part.append(instrument.UnpitchedPercussion())` in
      `_build_percussion_part()`, right after creating the `Part`. Confirmed this
      writes `<midi-channel>10</midi-channel>` into the MusicXML's `<score-part>`
      (General MIDI's standard percussion channel — same underlying concept as
      `is_drum=True` in the pretty_midi fix, just the MusicXML equivalent), which is
      what actually tells MuseScore to play the part back as drums instead of piano.
      Verified: real drums stem's MusicXML now includes the midi-channel-10 block,
      full pipeline re-run end-to-end with the combined score's drums part correctly
      channel-assigned, MSCZ still opens/converts cleanly.

      **Follow-up, tried then reverted per user instruction: playback through
      General MIDI channel 10 sounds like "Percussion" (a single generic
      instrument), not a real drum kit** — user reported the hi-hat's staff
      position "sounds like a weird drum," not a hi-hat. Root cause: a single
      shared `instrument.UnpitchedPercussion()` for the whole part has
      `percMapPitch = None`, and music21's MusicXML writer only emits a
      `<midi-unpitched>` element (the thing that tells a GM percussion channel
      WHICH drum sound a note maps to) when `percMapPitch is not None` — with it
      unset, every note falls back to one single default sound regardless of staff
      position.

      First attempt: give each note its OWN `Instrument` (`BassDrum`/`SnareDrum`/
      `HiHatCymbal`, each with the correct `percMapPitch` built in), inserted into
      the stream right before that note. This did make `<midi-unpitched>` appear
      correctly per voice — but user asked to revert it, wanting one single drum-kit
      part with notes routed to the correct drum instrument WITHIN that one part,
      not effectively-separate per-note instrument objects. Reverted to the single
      shared `instrument.UnpitchedPercussion()` for the whole part.

      **Real root cause, found by the user directly, not by `percMapPitch` at
      all: NOTEHEAD SHAPE.** User edited a hi-hat note by hand in MuseScore,
      changed its notehead from the default round shape to an "x", and the correct
      hi-hat sound played immediately — no other change. This means MuseScore picks
      a playback sound for a note on a shared percussion channel/instrument based on
      notehead shape at that staff position, not `percMapPitch` (which the reverted
      per-note-Instrument attempt above was chasing down the wrong path). Standard
      drum notation already uses this convention: round noteheads for
      kick/snare/toms, "x" noteheads for hi-hat/cymbals — `_build_percussion_part()`
      just wasn't setting it (every voice defaulted to `note.Unpitched`'s standard
      "normal" round notehead).

      Fixed by adding a notehead shape to `DRUM_STAFF_POSITIONS` (now
      `pitch -> (staff_position, notehead, display_name)`) — `"normal"` for
      kick/snare, `"x"` for hi-hat — and setting `element.notehead = notehead` on
      each `Unpitched` note in `_build_percussion_part()`. Confirmed music21's
      `note.notehead` attribute writes a real `<notehead>x</notehead>` MusicXML
      element correctly (checked in isolation first). Verified end-to-end: real
      drums stem's MusicXML now has 37 hi-hat notes correctly marked
      `<notehead parentheses="no">x</notehead>`; full pipeline re-run on
      `sample5.mp3`, combined score shows 40 correctly-marked hi-hat notes, MSCZ
      verified to open/convert cleanly. Single shared `instrument.UnpitchedPercussion()`
      kept (per user's revert instruction) — the notehead fix is independent of
      and doesn't need the per-note-Instrument approach at all.

- [x] **Vocals: dedicated single treble-clef staff + harmonic-duplicate removal —
      done.** User reported "the vocal stem is not being turned into midi or note
      events correctly" and asked to confirm whether vocals used a single treble
      staff. Confirmed directly from the code they did NOT: `"vocal_melody"` had
      no dedicated branch in `musicxml_service.build_score()`, so it fell through
      to the piano grand-staff `else` branch — split across treble/bass "hands" by
      pitch register via `_assign_staff_per_note()` (built for simultaneous piano
      chords, not a single melodic line), with real melody notes at risk of being
      misrouted mid-phrase or dropped by `_drop_octave_overflow()`.

      Fixed in two parts:
      1. Added a dedicated `"vocal_melody"` branch in `build_score()` — single
         treble-clef staff, `instrument.Vocalist()`, same as the existing guitar/
         bass single-staff branches (no more grand-staff split for vocals).
      2. Investigated the actual audio→MIDI/note-event conversion and found a
         real Basic Pitch data-quality problem: on real vocal audio, Basic Pitch
         (a polyphonic model, no assumption a stem is monophonic) sometimes
         detects a strong harmonic/overtone of the real sung note as if it were
         its own simultaneous note. Confirmed directly: one segment had notes at
         MIDI 59/71/95 all overlapping in time — exactly 0/1/3 octaves apart
         (frequency ratios 1x/2x/8x), physically impossible for one voice to sing
         at once. Checked across the whole stem: 64% of all time-overlapping note
         pairs were octave-related — too systematic to be coincidental melodic
         overlap, not a one-off glitch.

      Fixed with `transcription_service._remove_harmonic_duplicates()`, gated to
      `stem_label == "vocal_melody"` only (`MONOPHONIC_STEM_LABELS`) — chord-
      capable stems (piano/guitar/bass) must NOT run this, since real simultaneous
      different-octave notes are normal, correct output for them (an actual
      chord), not a bug. Keeps the LOWEST pitch in each group of time-overlapping,
      octave-related notes — acoustically correct (harmonics are always above the
      fundamental, never below), and empirically right more often than a
      confidence-based rule too (12 of 16 real overlapping pairs also had the
      lower pitch as the higher-confidence one, but confidence isn't what the
      rule keys on). Also rebuilds the stem's MIDI file from the cleaned note
      events (new `transcription_service._to_midi()`) instead of writing Basic
      Pitch's own `midi_data` object directly — that object doesn't reflect the
      cleanup, so using it as-is would have silently kept the harmonic duplicates
      in the MIDI while the JSON/notation were already fixed, an inconsistency
      that would have been confusing to debug later.

      Verified: real vocals stem went from 103 raw notes (many with impossible
      octave-stacked overlaps) to 89 cleaned notes with zero remaining
      octave-overlap pairs; rebuilt MIDI file has the same 89 notes; full pipeline
      re-run end-to-end on `sample5.mp3`, combined score's vocals part confirmed
      single-staff (no more `<staves>2</staves>`), all 6 parts still matching
      measure count, MSCZ verified to open/convert cleanly. Non-vocal stems
      (piano/guitar/bass/other) confirmed unaffected — same code path as before.

- [x] **Guitar sometimes rendered as a two-staff piano grand staff instead of
      single-staff guitar — fixed.** User checked `sample6.mp3`'s output and
      found `guitar.musicxml` on two staves. Root cause: `classify_stem()`'s
      re-check of Demucs's `guitar.wav` predicted `piano_accompaniment` (the
      audio sounded more piano-like to the rule-based classifier), and
      `run_pipeline.py` was using that PREDICTED label as the stem's final
      `stem_label` — which also drives `musicxml_service.py`'s staff-layout
      choice (single-staff guitar vs. two-staff piano grand staff), not just
      the displayed instrument name. So a guitar.wav re-classified as
      piano-sounding rendered as an actual piano grand staff.

      Fixed by no longer acting on the classifier's relabel for `stem_label` at
      all — `run_pipeline.py`'s `run_pipeline()` now always keeps
      `stem_label = expected_label` (the label matching which Demucs stem the
      audio actually came from: `guitar_accompaniment` for `guitar.wav`,
      `piano_accompaniment` for `piano.wav`), and only PRINTS the classifier's
      disagreement as a log line — it no longer changes what gets stored or how
      the stem gets notated. Rationale: which Demucs stem produced this audio is
      a more reliable signal for staff LAYOUT than a rule-based heuristic whose
      thresholds were validated on synthetic test signals, not real audio (see
      `classification_service.py`'s own docstring caveat).

      Verified on `sample6.mp3` (same file, same real classifier disagreement on
      both guitar.wav and piano.wav this run): `guitar.musicxml` now has no
      `<staves>2</staves>` (single-staff, confirmed), `piano.musicxml` still
      correctly has it (real piano stem, unaffected); full pipeline re-run
      end-to-end, all 6 parts still matching measure count, MSCZ verified to
      open/convert cleanly.

- [x] **Tempo reconciliation could force a stem onto a WRONG reference tempo,
      making its notation claim to finish playing 33-54% early — fixed with a
      duration sanity check.** User noticed most parts' tempos looked doubled on
      `sample6.mp3` and asked whether tempo octave ambiguity and "parts played at
      double speed" were separate issues. They were right to push back — I'd
      initially conflated them. Investigated properly: `quantization_service.
      run()`'s beat grid is built ENTIRELY from real detected beat positions in
      that stem's own audio (`_beat_grid()`/`_time_to_beat()`) — `tempo_bpm` only
      controls the printed label, in the normal case (2+ real beats detected).
      So forcing a stem onto the reference tempo doesn't distort its notated
      RHYTHM... except when the reference tempo itself came from a doubled/halved
      beat-tracker detection, which genuinely means the reference's OWN beat grid
      packs twice (or half) as many real beats into the same real time as a
      correctly-detected stem. Forcing that mismatched tempo NUMBER onto a
      DIFFERENT stem's correctly-spaced beat grid produces an internally
      inconsistent result.

      User's proposed fix: compare the sheet music's calculated playback duration
      (at its printed tempo) against the real audio length — if they don't match,
      something is wrong. Implemented exactly this as `_passes_duration_check()`
      in `quantization_service.py`: computes `last_note.offset_beat * 60 /
      tempo_bpm` (the notation's implied total playback time) and compares it to
      the real audio's actual duration (`_audio_duration_seconds()`, via
      `soundfile.info()` — cheap, header-only read). `DURATION_RATIO_TOLERANCE`
      (±15%) gates whether a forced-reference re-quantization is accepted.
      Confirmed on real `sample6.mp3` data: forcing 4 stems (drums, vocals,
      guitar, piano) onto the reference tempo dropped their notated-duration-vs-
      real-audio ratio to 0.46-0.67 — i.e. the notation would claim to finish
      33-54% early despite being the same real audio. `reconcile_tempo()` now
      computes the candidate re-quantization FIRST, checks its duration ratio,
      and only keeps it if the ratio is sane — otherwise falls back to the
      stem's own (better) tempo, logged distinctly ("reference REJECTED... keeping
      X's own tempo instead").

      One stem (`other`) failed the duration check on BOTH its own tempo AND the
      reference in earlier testing — a separate, deeper problem (that stem's own
      beat detection is itself unreliable, likely sparse/noisy separated content),
      not something tempo reconciliation can fix by choosing between two
      candidates. Not addressed in this pass; flagged here for later.

      Verified end-to-end on `sample6.mp3`: all 4 previously-wrongly-forced stems
      now keep their own musically-consistent tempo (74/91/99/74 BPM, matching
      their own beat detection) instead of being forced to a mismatched 148;
      combined score's 6 parts still all match at 30 measures despite the now
      much wider tempo spread (confirms `build_score()`'s measure-padding logic,
      which already worked in real seconds not raw beat counts, handles this
      correctly); MSCZ verified to open/convert cleanly.

- [x] **Step 8 — FastAPI routes, done.** Async job/polling model (decided
      explicitly, not a blocking request): the full pipeline takes several
      minutes per file, and a multi-minute blocking HTTP request risks proxy/
      browser timeouts and gives the frontend no way to show real progress.

      New pieces:
      - `app/services/pipeline_service.py` — the actual pipeline logic, moved
        out of `scripts/run_pipeline.py` (now a thin CLI wrapper calling
        `pipeline_service.run_full_pipeline()`) so both the CLI and the API call
        the same code, not two copies. Takes an optional `on_stage(stage,
        message)` callback for progress reporting instead of only printing.
      - `app/schemas/job.py` — `JobStatus` (pending/processing/done/failed),
        `JobStage` (uploaded/separating/transcribing/quantizing/
        reconciling_tempo/rendering_musicxml/exporting), `Job`, `JobResult`,
        `StemResult`.
      - `app/services/job_service.py` — file-backed job store, one JSON file per
        job at `storage/jobs/<job_id>.json`. Chosen over a database since
        `app/models/`'s purpose (DB models vs. ML model cache) was never decided
        and this project doesn't otherwise need real DB infrastructure; survives
        process restarts unlike a pure in-memory dict. Not safe against truly
        concurrent writers to the same job (read-modify-write race) — fine for a
        single-worker dev server, would need a real lock or a database
        otherwise.
      - `app/api/upload.py` — `POST /upload`: validates extension (mp3/wav/flac/
        m4a), saves the file under `storage/uploads/<job_id>.<ext>` (named after
        the job ID, not the original filename, so same-named uploads never
        collide), creates the job, schedules `pipeline_service.run_full_pipeline()`
        via FastAPI's `BackgroundTasks`, returns immediately with the job.
      - `app/api/transcribe.py` — `GET /status/{job_id}` (poll current stage),
        `GET /result/{job_id}` (404 unknown job, 422 if the job failed — with the
        captured error, 409 if not done yet, else the `JobResult`).
      - `app/api/export.py` — `GET /export/{job_id}/{format}` file download,
        `format` = `musicxml` | `mscz` | `stem-musicxml` (needs `?stem=<name>`
        for the per-stem case). PDF/PNG/SVG isn't wired up since
        `export_service.py` only has `to_mscz()` (still Q3, unstarted).
      - `app/main.py` — mounts all three routers, wide-open CORS for local
        frontend dev (tighten before any real deployment), `/health`.

      Scope decision: built the WHOLE API surface (including what would have
      been Teammate A's `upload.py`/`stems.py` in the original ownership split),
      not just the owned transcription/export routes, per explicit direction —
      rather than leaving `main.py` wiring for a joint session as `CLAUDE.md`'s
      build order originally planned. A separate `app/api/stems.py` router
      wasn't written since the pipeline already does separation internally as
      part of `POST /upload`'s background job — there was no remaining
      standalone "give me just the stems" use case to expose.

      Real bug found via actual API testing (not caught by the many direct
      `pipeline_service`/`scripts/run_pipeline.py` runs earlier in the project):
      a job failed with `float division by zero` during tempo reconciliation.
      Reproducing the exact same file directly through `pipeline_service.
      run_full_pipeline()` succeeded cleanly — non-reproducible on demand, most
      likely Basic Pitch (TensorFlow inference, no fixed seed) or librosa's beat
      tracker occasionally returning a genuinely degenerate result on a
      borderline signal. Root cause: `quantization_service.detect_tempo()` can
      return `0.0` BPM in this edge case, and `reconcile_tempo()`'s
      `ratio = result.tempo_bpm / reference_tempo_bpm` divides by it
      unconditionally. Fixed with a guard: `reconcile_tempo()` now checks
      `reference_tempo_bpm <= 0` up front and, if so, skips reconciliation
      entirely (every stem keeps its own tempo — the same safe state as if
      reconciliation had never run) instead of crashing the whole job over a
      labeling step.

      Also fixed while debugging that: `_process_job()`'s exception handler was
      only capturing `str(e)` into the job's `error` field — for a bare message
      like `"float division by zero"` there was no way to tell WHERE in the
      pipeline it happened without reproducing the failure separately (which
      cost real time above). Now captures and stores the full
      `traceback.format_exc()`, also printed to the server log immediately
      rather than only surfacing on the next status poll.

      Verified end-to-end via the real running server (not just direct
      `pipeline_service` calls): `POST /upload` on `sample7.mp3` and
      `sample.mp3` both completed successfully after the fixes (job status
      "done", full `JobResult` with all 6 stems); `GET /result` returns the
      correct JSON; all three `GET /export` format variants (`musicxml`,
      `mscz`, `stem-musicxml`) download real files of sensible size; the
      downloaded MSCZ re-opens/converts cleanly in MuseScore (not corrupted in
      transit). Error paths checked directly: unsupported file extension → 400,
      unknown job ID → 404, result/export requested before the job finishes →
      409 with a correctly-formatted stage name (fixed a `str(enum)` formatting
      bug caught during this same testing pass — was printing
      `JobStage.SEPARATING` instead of `separating`).

- [x] **Step 9 groundwork — React+TS scaffold, shared API client, and the missing
      audio-serving endpoint, done.** Following the reduced frontend scope
      (editing moved to MuseScore — see step 9's build-order entry above and
      `docs/frontend-plan.md`), scaffolded `frontend/` (previously a 0-byte
      `package.json` and empty folders) with Vite + React 19 + TypeScript,
      merged from a temp `npm create vite` scaffold rather than generating
      in-place (Vite's scaffolder wants an empty directory). Added
      `react-router-dom` for the multi-screen flow; left `.env.example` /
      `VITE_API_BASE_URL` as the convention for pointing the frontend at a
      running backend (defaults to `http://127.0.0.1:8000`, matching
      `README.md`'s "Running the server" instructions).

      Built the shared typed API client both tracks depend on
      (`frontend/src/services/`):
      - `types.ts` — `Job`, `JobStatus`, `JobStage`, `JobResult`, `StemResult`,
        hand-mirrored from `backend/app/schemas/job.py` (no codegen — keep both
        in sync manually when either changes).
      - `api.ts` — `uploadAudio()`, `getStatus()`, `getResult()` (JSON-returning,
        throw a typed `ApiError` with `.status`/`.detail` matching FastAPI's
        `{"detail": ...}` error shape on failure), plus `exportFileUrl()`,
        `originalAudioUrl()`, `stemAudioUrl()` (return plain URL strings for
        `<a href>`/audio elements, not fetch wrappers — downloads/streams
        shouldn't go through JSON parsing).

      Verified against a REAL running backend, not just typechecked: status
      polling, result fetching, every URL builder, and an actual stem-audio
      download (confirmed real bytes, matching content-length from an earlier
      direct `curl` test) all worked correctly; `ApiError` confirmed it
      correctly surfaces a real 404's `detail` message. Testing method note:
      `api.ts` reads `import.meta.env.VITE_API_BASE_URL`, which only exists
      under Vite's dev server/build, not plain Node — verified the rest of the
      client's logic by stubbing just that one line in a throwaway copy run via
      `tsx` against the real server, then deleted all scratch test files.
      `npx tsc -b` and `npm run build` both clean on the real (unmodified)
      source.

      Also added on the backend (this was the "known gap" flagged in the
      original frontend plan): `GET /audio/{job_id}` (original uploaded mix)
      and `GET /audio/{job_id}/{stem}` (one separated stem's WAV) in
      `app/api/export.py`, needed for the planned waveform + stem player
      screen — no endpoint served raw audio bytes at all before this, only
      notation formats via `/export`. The stem endpoint deliberately does NOT
      require the whole job to be DONE, only that separation has finished
      (checks the file exists on disk directly rather than gating on
      `job.status`), so a stem player can start working while transcription/
      quantization/export are still running for the rest of the pipeline.
      Verified directly: real stem WAV downloaded and confirmed readable via
      `soundfile.info()` (44.1kHz, correct duration), invalid stem name → 400
      with the valid-stems list, unknown job → 404, original-mix media type
      correctly varies by the uploaded file's actual extension (mp3/wav/flac/m4a)
      rather than being hardcoded to one.

      Not done: no actual screens/components — `src/{components,hooks,pages,
      utils}/` are still empty. This was scaffolding + the shared contract only,
      per explicit scope (`docs/frontend-plan.md`'s build order step 1);
      building the real Track 1/Track 2 screens is still fully ahead.

- [x] **Track 1 (pipeline + media) — upload screen, status polling, waveform +
      stem player — done.** Built in one pass since the audio-serving endpoint
      from the scaffolding step was already ready, rather than splitting into
      the two originally-planned separate steps.

      New files: `src/pages/UploadPage.tsx` (file picker with client-side
      extension validation matching the backend's `ALLOWED_EXTENSIONS`, calls
      `uploadAudio()`, navigates to `/job/:jobId`), `src/hooks/useJobStatus.ts`
      (polls `GET /status/{job_id}` every 3s, stops on a terminal status —
      reusable, not page-specific), `src/components/ProcessingStatus.tsx`
      (7-stage progress list using the real `JobStage` order, done/active/
      pending per stage, shows the error directly on failure),
      `src/components/StemPlayer.tsx` (plain HTML5 `<audio>` elements for the
      original mix + all 6 stems — native controls, no waveform visuals;
      decided explicitly to prove the real flow first before adding a
      wavesurfer.js-style dependency), `src/pages/ResultsPage.tsx` (wires it
      together, plus `react-router-dom` routing in `App.tsx`/`main.tsx`,
      replacing the default Vite demo content).

      One real piece of logic worth flagging: the stem player does NOT wait
      for `job.status === "done"` — `GET /audio/{job_id}/{stem}` only needs
      separation to have finished, well before transcription/quantization/
      export complete (see the audio-serving endpoint's own docstring in
      `app/api/export.py`, added during scaffolding). `ResultsPage.tsx` checks
      the job's `stage` directly against the real stage sequence
      (`transcribing` or later) rather than assuming — traced through all 7
      real stage values plus the terminal `done` state to confirm the gating
      flips at the right point, not just at start/end.

      Verified against a REAL running backend end-to-end, not just
      typechecked or built: started both `uvicorn` and `vite dev` together,
      uploaded `sample.mp3` through a fresh real job via the actual running
      frontend's dev server, polled it through every real stage to `done`,
      confirmed the stem player's audio sources return real, correctly-sized
      files once available (matching sizes from earlier direct `curl` tests).
      Every new `.tsx`/`.ts` file confirmed to compile cleanly through Vite's
      actual transform pipeline (fetched each file's transformed output
      directly from the dev server — this catches real JSX/import errors that
      `tsc` alone wouldn't, since `tsc` only checks types, not that Vite can
      actually build the module). `npx tsc -b` and `npm run build` both clean.

      Track 2's OSMD score preview + export buttons have a clearly-marked
      placeholder to plug into (`ResultsPage.tsx`'s `.score-section`, currently
      just a "coming soon" message), so the two tracks' work won't collide.

- [x] **Pipeline review checkpoints — pause after separation and after
      transcription, done.** User asked for the pipeline to stop mid-way so the
      user can check individual stages before proceeding, rather than the whole
      thing running start-to-finish automatically. Real backend change, not
      just more granular progress reporting — the pipeline genuinely stops and
      waits for an explicit "continue" action at two points (decided via
      `AskUserQuestion`, not assumed): after separation (review/listen to the
      separated stems before spending several minutes transcribing all 6), and
      after transcription (review per-stem note counts/labels before
      quantization/tempo reconciliation/export run).

      Split `pipeline_service.run_full_pipeline()` into three phase functions —
      `run_until_separation()`, `run_transcription_phase()`, `run_final_phase()`
      — each a plain function that runs to completion and returns; the actual
      "pausing" happens at the API layer (a background task runs one phase,
      sets the job to a new `AWAITING_REVIEW` status, and nothing further runs
      until a new endpoint, `POST /jobs/{job_id}/continue`, starts the next
      phase as a NEW background task). Between phases, nothing is held in
      memory — state needed to resume lives on disk (Demucs's stem wavs,
      each stem's transcribed notes JSON, both already written by existing
      services) or in the job record itself (`Job.stem_labels`, the label
      decisions made during transcription/classification, needed so
      `run_final_phase()` can reload the right per-stem note events without
      re-running classification). A server restart between phases loses
      nothing. `scripts/run_pipeline.py` (no "review and continue" concept for
      a CLI script) still runs all three phases back-to-back via a new
      `run_full_pipeline_no_pauses()` — verified this still works end-to-end
      on a real file after the refactor, not just assumed unchanged.

      Schema additions (`app/schemas/job.py`): `JobStatus.AWAITING_REVIEW`,
      a new `Checkpoint` enum (`after_separation`/`after_transcription`) stored
      on the job so `/continue` knows which phase to run next WITHOUT the
      caller specifying it (prevents a client from accidentally skipping or
      re-running a phase out of order), `SeparationCheckpointStem`/
      `TranscriptionCheckpointStem` for what each checkpoint shows the
      frontend, `Job.stem_labels` (internal resume bookkeeping, not really
      "status" but has to live somewhere durable across the pause).

      `POST /jobs/{job_id}/continue` (new, in `app/api/transcribe.py`): 409 if
      the job isn't currently `AWAITING_REVIEW`; otherwise reads
      `job.checkpoint` and schedules the matching next phase as a background
      task, immediately returning the job with its now-`PROCESSING` status.
      `POST /upload` (`app/api/upload.py`) now only runs phase 1 before
      pausing, instead of the whole pipeline.

      Frontend: `Job`/checkpoint types updated to match
      (`frontend/src/services/types.ts`), `continueJob()` added to the API
      client. `useJobStatus.ts`'s polling now also stops on `awaiting_review`
      (nothing will change until the user acts) and exposes `resumePolling()`
      for the results page to call after a successful `/continue`, since a new
      phase starting is invisible to the hook otherwise (it's a new background
      task the frontend has to explicitly start watching again, not a
      continuation of state the hook was already tracking). New
      `CheckpointReview.tsx` component shows what each checkpoint produced
      (stem list, or per-stem note count/label table) with a "Continue"
      button; wired into `ResultsPage.tsx`, which also had to fix its
      stem-player-ready check — it previously only looked at `job.stage`
      reaching `"transcribing"`, but a job paused at the `after_separation`
      checkpoint has `stage: "separating"` for the whole pause (stage only
      advances once `/continue` starts the next phase) even though the stems
      are genuinely already playable at that point; fixed by also checking
      `status === "awaiting_review" && checkpoint === "after_separation"`.

      Verified end-to-end against the REAL running backend + frontend
      together, not just unit-level: uploaded a real file, watched it correctly
      pause at `awaiting_review`/`after_separation` (confirmed stem audio
      already downloadable at this point via a direct request), called
      `/continue`, watched it pause again at `awaiting_review`/
      `after_transcription` with real per-stem note counts, called `/continue`
      again, watched it reach `done` with a complete, correct result; final
      MSCZ verified to open/convert cleanly in MuseScore. Error path checked:
      calling `/continue` on an already-`done` job correctly 409s. Left one
      real paused job sitting at the `after_separation` checkpoint
      specifically as a live test fixture for whoever opens the frontend next
      (findable via `storage/jobs/*.json`, `status: "awaiting_review"`).
      `npx tsc -b` and `npm run build` both clean on the frontend changes.
