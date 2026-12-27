# TranscriScore — Project Context

An AI study-group project: a web-based service that turns short audio clips into an
**editable first-draft of sheet music**. The output that matters is **MusicXML** (openable
and editable in MuseScore), not just MIDI. Workflow is **human-in-the-loop**: the model
produces a draft, the user corrects uncertain notes, then re-exports.

First-draft quality is acceptable. Prefer pretrained/off-the-shelf models over training
anything from scratch.

## Pipeline

```
upload → preprocess → separate → (classify stems) → transcribe (audio→MIDI)
      → quantize/cleanup → MusicXML → render → export + user correction
   |________ Teammate A ________|    |___________ Teammate B (you) ___________|
```

**Team division:** Teammate A owns upload through stem classification. You (Teammate B)
own Basic Pitch transcription through score rendering/export. The handoff point is a
**stem audio file** (or the raw upload, if separation is skipped) — see "Handoff contract"
below.

| Stage            | Owner       | Does                                             | Tools                                  |
|------------------|-------------|---------------------------------------------------|-----------------------------------------|
| Preprocess       | Teammate A  | load, resample, mel-spectrogram, tempo/onset     | librosa, torchaudio, ffmpeg            |
| Separate         | Teammate A  | split mix into vocals/drums/bass/other stems     | Demucs (Hybrid Transformer)            |
| Classify (opt.)  | Teammate A  | label each stem's instrument/role                | AST / YAMNet / CNN — see gotchas       |
| Transcribe       | **You**     | stem → note events (pitch, onset, offset, vel.)  | Spotify Basic Pitch (piano: Transkun)  |
| Quantize/cleanup | **You**     | snap notes to a beat grid, filter low-confidence | librosa, music21, pretty_midi          |
| MusicXML         | **You**     | note events → score                              | music21, partitura                     |
| Render/export    | **You**     | score → PDF/PNG/SVG/MIDI; browser preview        | MuseScore CLI, OpenSheetMusicDisplay   |

### Handoff contract (Teammate A ↔ you)

Your transcription stage must be runnable against **any stem-shaped audio file** in
`samples/` (mono/stereo WAV or MP3) without depending on Teammate A's code having run:

- Don't import from Teammate A's services (`preprocessing_service.py`, `demucs_service.py`)
  or their in-progress schemas. Your services take a file path in, per "services are pure
  functions" below — same as any other audio input.
- Keep testing against raw clips in `samples/` (already doing this — `sample.mp3`,
  `sample2.mp3`) so your half is provably correct independent of whether separation/
  classification is finished.
- When Teammate A's stem output is ready, the only new input to your side is a stem file
  path (e.g. `storage/stems/<track>/other.wav`) — same shape as any other audio file, so
  no interface change should be needed on your end.

## Tech stack

- **Backend:** Python, FastAPI, PyTorch/TensorFlow, Demucs + Basic Pitch, music21/partitura/mido,
  MuseScore CLI.
- **Frontend (build last):** React + TypeScript, OpenSheetMusicDisplay, waveform + stem player,
  note-correction interface.

## Repository map

```
TranscriScore/
├── backend/
│   ├── app/
│   │   ├── api/                      # thin FastAPI routers (no business logic)
│   │   │   ├── upload.py             #   POST audio → save to storage/uploads      [Teammate A]
│   │   │   ├── stems.py              #   separation + stem endpoints              [Teammate A]
│   │   │   ├── transcribe.py         #   run transcription pipeline               [You]
│   │   │   └── export.py             #   return MusicXML / PDF / MIDI / stems     [You]
│   │   ├── config/
│   │   │   └── settings.py           # all paths + model config live here (no hardcoded paths) — shared
│   │   ├── core/                     # app-wide: logging, exceptions, deps (empty) — shared
│   │   ├── models/                   # PURPOSE TBD — ML model loaders/cache OR DB models (empty)
│   │   ├── schemas/                  # pydantic request/response + note-event models
│   │   │   ├── transcription.py      # [You] — note-event schema, shared currency into your stages
│   │   │   └── export.py             # [You]
│   │   ├── services/                 # ONE stage per file; pure functions (see conventions)
│   │   │   ├── preprocessing_service.py      # [Teammate A]
│   │   │   ├── demucs_service.py             # [Teammate A]
│   │   │   ├── beat_service.py               # [You] — Beat This!: beats, bar lines, time signature
│   │   │   ├── transcription_service.py      # [You] — Basic Pitch, hands piano to the next one
│   │   │   ├── piano_transcription_service.py # [You] — Transkun
│   │   │   ├── quantization_service.py       # [You]
│   │   │   ├── musicxml_service.py           # [You]
│   │   │   └── export_service.py             # [You]
│   │   ├── utils/
│   │   │   ├── audio_utils.py        # load/convert/resample helpers — shared, don't fork
│   │   │   └── file_utils.py         # storage paths, safe filenames, cleanup — shared, don't fork
│   │   └── main.py                   # FastAPI app entrypoint — shared, touch last (step 8)
│   ├── eval/                         # accuracy scoring against real sheet music (/score skill)
│   ├── scripts/                      # standalone smoke tests, run on samples/ files
│   │   ├── test_demucs.py            # [Teammate A]
│   │   ├── test_basic_pitch.py       # [You]
│   │   └── test_musicxml.py          # [You]
│   ├── storage/                      # all IO goes through here (see storage layout)
│   │   ├── uploads/  intermediate/  stems/  midi/  musicxml/  pdf/  mscz/
│   ├── tests/                        # (empty) unit tests
│   └── requirements.txt
├── docs/
├── frontend/                         # build LAST, after the script pipeline works
├── project plans/
├── samples/                          # test audio — needs 1 solo + 1 mixed clip
├── .gitignore
└── README.md
```

## Storage layout

Every stage reads/writes through `storage/` via `file_utils`, never ad-hoc paths. This is
the shared contract between both halves of the pipeline — don't change directory names or
file-naming conventions without telling your teammate, since their output paths are your
input paths.

- `uploads/` raw user audio — written by Teammate A
- `stems/` Demucs output (per-track WAVs) — written by Teammate A, **read by you**
- `intermediate/` spectrograms, note-event JSON, anything between stages — shared scratch space
- `midi/` transcribed MIDI — written by you
- `musicxml/` generated `.musicxml` — written by you
- `pdf/` rendered scores (and PNG/SVG) — written by you
- `mscz/` editable MuseScore project files — written by you (primary export for the
  human-in-the-loop correction workflow; PDF/PNG/SVG are print/share formats, added later)

## Code conventions

- **Services are pure functions.** Signature style: `def run(input_path: str, ...) -> Result`
  returning an output **path** or a typed object. No FastAPI imports inside `services/`.
- **API routers are thin** — parse request, call a service, return a schema. No pipeline logic in routers.
- **Config, not constants.** Read paths and model settings from `config/settings.py`.
- **Schemas are pydantic.** Define note events (pitch, onset, offset, duration, velocity, confidence)
  once in `schemas/transcription.py` and reuse across stages.
- Type hints + short docstrings on every service function.
- Keep note events as the common currency between transcribe → quantize → musicxml.

## How we work (rules for Claude Code)

1. **One stage at a time.** Implement a single service, nothing else.
2. **Every stage must run standalone** via its `scripts/test_*.py` on a file in `samples/`
   and print/inspectable output **before** we move on.
3. **Services first, API later.** Get the pipeline working as a script chain, then wrap in FastAPI.
4. **Show the diff and the exact test command.** Don't modify unrelated stages/files —
   this now also means: don't touch your teammate's owned files (see ownership tags in the
   repository map above). If a shared file (`config/settings.py`, `utils/`, `main.py`) needs
   a change, call it out explicitly since it affects both of you.
5. **Ask before adding heavy dependencies**, and keep `requirements.txt` resolvable (pin versions
   when needed). Flag conflicts instead of silently upgrading. Since `requirements.txt` is shared,
   prefer additive changes (new lines) over reordering/removing your teammate's entries.
6. Prefer pretrained models. Don't train from scratch unless we explicitly decide to.
7. **Test against raw `samples/` clips, not your teammate's output**, until their stage is
   actually done — don't block your progress on their pipeline being finished (see Handoff
   contract above).

## Build order & status

Build the **spine first** (solo/piano end-to-end), then add the harder stages. Owner
tagged per step — you can drive your steps independent of Teammate A's progress, since
steps 2-4 and 6 only need a raw/stem clip from `samples/`, not Teammate A's actual code.

- [x] 0. Env + `requirements.txt` resolves; one `samples/` clip loads — shared, done
- [ ] 1. Preprocess → mel-spectrogram + tempo/onset  (`test_preprocessing.py`) — **Teammate A**
- [x] 2. Transcribe a clean solo stem → note events JSON  (`test_basic_pitch.py`) — **You, done**
- [x] 3. Note events → MusicXML  (`test_musicxml.py`) — **You, done** (two-staff grand
      staff, sweep-line overlap merge; chord quality is a follow-up, see Known gotchas)
- [x] 4. Render MusicXML → editable score  ← **first end-to-end demo (solo audio)** —
      **You, done** (`test_export.py`; exports to `.mscz` via MuseScore CLI, not PDF —
      matches the human-in-the-loop correction workflow. PDF/PNG/SVG export can be added
      later as a quality/export-variety item, same `export_service.py` call pattern.)
- [ ] 5. Demucs separation → feed a stem into step 2  (`test_demucs.py`) — **Teammate A**
- [x] 6. Quantization/cleanup (the fiddliest stage — test against a known-tempo clip) — **You, done** (backbone: global tempo + 16th-note grid; real beat-tracking is a quality follow-up)
- [ ] 7. Stem classification (only if needed — see gotchas) — **Teammate A**
- [x] 8. FastAPI routes wiring the services together — **You, done** (see full
      writeup in `docs/worklog.md`). Built the whole surface
      (not just your owned stages) per explicit direction, rather than waiting
      to coordinate `main.py`/`upload.py`/`stems.py` jointly as originally
      planned — Teammate A's `upload.py`/`stems.py` routes are effectively
      absorbed into `POST /upload`, since the pipeline already does separation
      internally; `app/api/stems.py` is still unwritten/unused.
- [~] 9. Frontend (upload/status/read-only OSMD preview/export — NOT an in-browser
      correction UI) — **shared**, split by feature into two tracks (pipeline+media
      vs. score preview+export) — see `docs/frontend-plan.md` for the concrete
      split and build order. Scaffolding + shared API client done, and Track 1
      (upload → status → stem player) is done and verified end-to-end against a
      real backend (see `docs/worklog.md`). Track 2 (OSMD score preview +
      export buttons) not started.
      Scope decision: editing happens in MuseScore (opening the downloaded
      `.mscz`), not in the browser — this is consistent with the human-in-the-loop
      workflow already described above ("the model produces a draft, the user
      corrects, then re-exports" — MuseScore was always the intended correction
      tool; the frontend's job is running the pipeline and handing off files, not
      re-implementing a notation editor). Cuts the correction interface and
      tempo/time-signature re-quantize-on-demand endpoints from the original plan.

## Quality backlog (your side)

Finished work, with its reasoning and test results, is in `docs/worklog.md`. Read it before
changing a stage it covers, since several obvious ideas were already tried and reverted.
Write new entries there, not here; keep only open items in this list.

Check any change to transcription, quantization or notation with `backend/eval/score.py`
(the `/score` skill), then by listening. Write the hypothesis and pass criteria in
`docs/experiments/` before the code.

- [ ] **Notes of instruments other than piano** (Basic Pitch) are now the weakest part: on rock and metal
      songs even perfect beats don't get `beat` past about 40.
- [ ] Bars can still slip or start on the wrong beat, mostly in classical 6/8 and rubato pieces
      (`beat_service.py`). One time signature is used for the whole song.
- [ ] **Note ends are unreliable** in Basic Pitch's output, so written lengths are too. Piano is better.
- [ ] Q3. **Export quality** - PDF/PNG/SVG alongside MSCZ (same `export_service.py` pattern),
      clearer errors if MuseScore CLI fails or isn't at `MUSESCORE_PATH`, cleanup of
      intermediate files.
- [ ] The octave limit per staff drops about 7% of the notes (14% on the worst test clip).
- [ ] Legato phrases across different pitches are not merged.
- [ ] Drums: snare vs. hi-hat is the least reliable call.
- [ ] Beat detection on the `other` stem is unreliable by itself.
- [ ] `job_service.py` is not safe with several writers, and CORS is wide open. Fix both before
      any real deployment.

## Known gotchas

- **Dependencies are heavy and conflict-prone** (torch, demucs, basic-pitch, and TensorFlow if
  using YAMNet). basic-pitch has historically pinned specific TF/coremltools versions — resolve
  this early in step 0, in a virtualenv.
- **[RESOLVED] Installing `demucs` breaks `basic-pitch` unless `setuptools<81` is
  pinned.** demucs pulls in a newer setuptools transitively that no longer bundles
  `pkg_resources` by default; `resampy` (a basic-pitch dependency) still imports
  `pkg_resources` directly and fails hard without it. `requirements.txt` now pins
  `setuptools<81`. Also: call demucs via `[sys.executable, "-m", "demucs", ...]`
  (as `demucs_service.py` does), not a bare `"demucs"` command — the bare form only
  resolves on PATH in an activated venv shell and fails with `FileNotFoundError`
  otherwise (e.g. running scripts via `./venv/Scripts/python.exe` directly).
- **MuseScore is a system binary**, not a pip package — it must be installed separately and called
  via CLI.
- **Basic Pitch onsets won't line up to a grid** — the quantization stage is what makes output
  readable, and it's the hardest part. Budget real time there.
- **Demucs already names its stems** (vocals/drums/bass/other), so classification is partly
  redundant. Off-the-shelf YAMNet/AST gives generic audio tags, not clean instrument labels.
  Consider using Demucs's stem names first and adding classification only if finer roles are needed.
- **[RESOLVED, was TODO — chord quality] `musicxml_service.py` now assigns staff per-note**
  (`_assign_staff_per_note`), fixing the earlier over-chording where treble/bass assignment
  by whole-chord average pitch rarely split hands. Still no chord simplification (e.g.
  collapsing near-duplicate pitches or dropping low-confidence notes from dense chords) —
  a genuinely dense chord (up to 8 simultaneous notes seen on `sample2`) will still render
  as a literal 8-note chord rather than a simplified reduction. Revisit if real playtesting
  shows chords are too dense to read, independent of the treble/bass split now being correct.
- **[RESOLVED — madmom removed] Real downbeat/time-signature detection was tried via
  madmom, but its install cost (from-source Cython+MSVC build, Visual Studio Build
  Tools, hand-patching 3 Python 3.11/numpy compatibility breaks in the installed
  package — none tracked by requirements.txt) wasn't worth it for one feature.
  Essentia was considered as an alternative and ruled out immediately: no Windows
  wheel, source build fails on Windows in Essentia's own `setup.py`. Time signature
  comes from `beat_service.py` since 2026-12-27 (before that always 4/4, see the "Real
  time-signature estimation" entry in `docs/worklog.md` for the full writeup); a picker for the user to override it is
  planned in the frontend (`docs/frontend-plan.md`).
- **Tempo octave ambiguity is a fundamental, unfixable-from-audio-alone MIR limitation
  — not a bug, even though it looks like one.** Evaluated transcription quality against
  a ground-truth original score (`sample2_original.musicxml` vs. our output for
  `sample2.mp3`): `quantization_service`'s `librosa.beat.beat_track()` detected 129.2
  BPM; the original's actual marked tempo is 65 BPM — a ratio of 1.988, i.e. almost
  exactly double. This is the classic beat-tracker octave error (locking onto the
  eighth-note pulse instead of the quarter-note pulse). **There is no way for the app
  to know which reading is "correct" from audio alone** — 65 and 129 BPM are both
  self-consistent periodicities in the same signal; disambiguating requires either the
  score's own tempo marking (not present in audio) or genre/style priors we don't have.
  Decided not to chase an automatic fix (e.g. biasing toward a "typical" 60-140 BPM
  range) — evaluated as not worth the effort relative to Basic Pitch's over-detection
  (see below). Instead, tracked as a frontend correction-interface item: see "Tempo
  picker/override" under item 5 in `docs/frontend-plan.md` — let the user see the
  detected BPM and correct it themselves (e.g. offer the half/double as quick options)
  once the correction UI exists.
- **Basic Pitch over-detects notes relative to ground truth.** Same evaluation as
  above: for the ~20-measure passage `sample2.mp3` actually covers, the original score
  has ~269 note events; raw Basic Pitch output has 428 (~60% overshoot), only partly
  cleaned up by quantization (350, still ~30% over). Confidence of the excess notes is
  spread across the normal range (median 0.57), not clustered low, so a stricter
  confidence-percentile cutoff won't cleanly remove them without also cutting real
  notes. Likely cause: piano sustain-pedal resonance/harmonics being picked up as
  separate note events. `frame_threshold` (governs whether a note is detected as
  sounding at all, frame by frame — distinct from `onset_threshold`, which only
  governs whether a new onset re-triggers mid-sustain) was tried at 0.4/0.5/0.6:
  0.4 cut the excess with minimal verified real-note loss (1 note on one clip, 0 on
  the other), but was reverted after the user found it removed too much real content
  by ear on a full listen — verification against ground-truth counts and time-overlap
  matching didn't fully capture perceived quality loss. **Not currently applied**
  (`frame_threshold` left at Basic Pitch's default 0.3). Revisit with a smaller step
  (e.g. 0.32-0.35) if attempted again, and verify by listening, not just by counting.

## Housekeeping TODO

- `classification_service.py` now exists (Teammate A, `classification-stage` merge) —
  heuristic guitar/piano split on Demucs's `other.wav` stem, not ML-based.
- Decide the purpose of `app/models/` (ML model loaders/cache vs DB models) or remove it.
- Add at least one solo/piano clip **and** one mixed clip to `samples/`.
