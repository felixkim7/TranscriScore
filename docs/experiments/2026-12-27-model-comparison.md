# Compare pretrained models before changing the app

Status: measured on 2026-12-27, waiting for the user to listen and decide. Each set of criteria was
written before the runs it judges.

**In short:** Transkun passes both tests. Beat This! fails both. Rubato makes by far the best sheets on
average, but misses two of its criteria on the 30 held-out clips, and its licence (AGPL-3.0) is still
the user's decision.

## Question

Which pretrained model, if any, should replace a stage of the app? Nothing in `backend/app/` changes
in this experiment.

| candidate | replaces | fault it should fix |
|---|---|---|
| Transkun | Basic Pitch, for piano | wrong or missing notes, unreliable note ends |
| Beat This! | librosa beat tracking | sheets misplaced on expressive playing, always 4/4 |
| ~~MIDI2ScoreTransformer~~ | our quantizer | dropped before running, see below |
| Rubato | everything from audio to MusicXML, for piano | rhythm, bars and written lengths |

**Why MIDI2ScoreTransformer was dropped:** it has no licence, and its author doesn't allow the
weights to be passed on, so it fails its own criterion (a licence that lets us use it) without being
run. All five of our ASAP clips are also in its training data, so its scores would have meant little.
Rubato (NeurIPS 2026) takes its place. The user approved the swap before it was installed.

## Method

- Each candidate runs with its default settings in its own environment. Nothing is tuned on our clips.
- `backend/eval/combine.py` puts a candidate's notes or beats through the app's own quantizer and
  sheet builder, so everything else stays the same. Fed the app's own notes and beats, it gives the
  baseline scores exactly.
- An agent that didn't build the candidates does the final scoring.
- Rubato's converter normally adds a hidden 1/4 bar for the silence before the first note, which the
  scorer would read as the meter. Its own `--no-tempo` option turns that off without changing any
  pitch or length. We decided to use it before scoring Rubato.

## Reference points

| | notes | +end | beat | bar | length |
|---|---|---|---|---|---|
| app today (`eval/baseline.json`) | 80.1 | 24.8 | 53.2 | 28.8 | 31.7 |
| app notes on the labelled beats | 80.1 | 24.8 | 73.4 | 73.4 | 41.8 |

The second row is the most a perfect beat tracker could give with today's notes.

## Pass criteria

All averages are over the six clips.

**A. Transkun**

1. `notes` averages at least 90, and no clip is lower than today.
2. `+end` averages at least 45.
3. `sample2` improves on both. It is the only clip that isn't the same kind of recording as
   Transkun's training data.
4. On the labelled beats, its notes give a better `beat` and `length` than Basic Pitch's notes (73.4
   and 41.8). This tells whether better notes make a better sheet.
5. At most 60 seconds of processing per clip on this laptop, without a GPU.

**B. Beat This!** (with the app's notes)

1. `beat` averages at least 65.
2. `schubert_664_1` and `rachmaninoff_23_6` reach at least 40 each (today 6.3 and 13.8).
3. No clip loses more than 3 points of `beat`.
4. `bar` averages at least 50.
5. At most 60 seconds per clip.

**C. Rubato** (audio straight to MusicXML, without any of our stages)

1. `beat` and `length` both average higher than the best sheet the app can make from A and B.
2. `length` averages at least 50, and `bar` at least 50.
3. Every clip gives a usable sheet, and `sample2` loses no more than 3 points of `beat`.
4. At most 5 minutes per clip on this laptop, without a GPU.
5. The licence is acceptable. Code and weights are AGPL-3.0: a hosted app that uses it has to offer
   its users the source code. The user decides this one.

**D. Transkun and Beat This! together**: `beat` is at least as good as the better of the two alone, on average.

**E. Listening**: the user listens to before and after, and decides. Numbers alone don't pass anything.

## Second test: 30 clips nobody has looked at

Six clips are few, and we have now looked at them closely. So the result has to hold on clips that
played no part in any decision. Written after the six-clip results and before any model ran on these.

**Clips** (`backend/eval/clips_test.json`): every piece in ASAP that has a recording in the MAESTRO v3
test split, apart from our five. Each piece uses the first performance that passes the checks already
in `prepare_data.py`. That gives 30 of 34 pieces. The other four: in two the score and the recording
don't match, and two (one is a second version of a piece we have) have no bar labels. Most
of the 30 are harder than what a typical user would upload, and all are classical piano.

**Compared:** the app today, Transkun, Beat This!, both together, and Rubato, exactly as on the six
clips. Two things changed first, for every system alike: the scorer fix described below, and
`combine.py` now also recognises 9/8 and 12/8.

**Criteria:** the same numbers as above for A1, A2, B1, B4, C1 and C2, over the 30 clips. Where the
six-clip test said "no clip", it is now at least 27 of 30. A candidate has to pass both tests. C1 and D
also count only if the average gain over the 30 clips is clearly more than chance (the 95% interval of
the per-clip difference stays above zero).

These clips are a final exam. Don't tune anything on them.

## Were the models trained on our clips?

A model scores too well on music it has already seen, so this decides how far to trust each number.

- **Transkun**: no. All five ASAP clips are in the MAESTRO v3 test split and it was trained on the
  training split. They are still the same kind of recording, which flatters it.
- **Beat This!**: the default model, yes, on four of the five ASAP clips. The authors also publish
  eight `fold` models, each trained without one eighth of the pieces. Each clip is scored with a
  model that never saw it, and these are the numbers the criteria apply to:

  | clip | model |
  |---|---|
  | bach_862 | `fold2` |
  | bach_863 | `fold3` |
  | schubert_664_1 | `fold4` |
  | rachmaninoff_23_6 | `fold0` |
  | beethoven_3_1 | `fold4` (its piece is in no fold; this one also leaves out the next movement) |
  | sample2 | `final0`, the default, which is what the app would use |

  A second run uses `final0` on every clip. It only shows how much the leak would have flattered us
  and doesn't count for the criteria.
- **Rubato**: not on these recordings. Its paper says it leaves out the whole MAESTRO test split, which
  all five are in. It also learned from a large collection of public-domain scores played by a
  synthesizer, and the same pieces may be among them.
- **`sample2`**: its origin is unknown to us, so no model can be cleared for certain. Nothing suggests
  that any of them saw it.

## Results on the six clips

Graded by an agent that built none of the candidates, with the scorer as it was when the criteria
were written. Averages:

| | notes | +end | beat | bar | length |
|---|---|---|---|---|---|
| app today | 80.1 | 24.8 | 53.2 | 28.8 | 31.7 |
| Transkun | **96.3** | **75.0** | 52.5 | 30.1 | 48.9 |
| Beat This! | 80.1 | 24.8 | 54.5 | 32.5 | 41.7 |
| Transkun + Beat This! | 96.3 | 75.0 | 58.4 | 35.1 | 63.7 |
| Rubato | 95.4 | 67.7 | **63.1** | **51.5** | **80.9** |

| criterion | verdict |
|---|---|
| A. Transkun | Pass on all five. Slowest clip 55 s, against a limit of 60 s. |
| B. Beat This! | **Fail** on four of five: `beat` 54.5 (needs 65), schubert 22.6 and rachmaninoff 36.8 (need 40), bach_863 loses 31.7, `bar` 32.5 (needs 50). It is fast (5 s at most). |
| C. Rubato | Pass on 1, 2 and 4. For 3, `sample2` gains 10.3 and all sheets open, but three have misshapen bars. 5 is the user's decision. |
| D. Transkun + Beat This! | Pass: 58.4, against 52.5 and 54.5 alone. |

What we learned:

- **Transkun's notes barely help the sheet until the app is fixed.** `quantization_service` drops
  every note whose start and end round to the same 16th. Transkun hears real key releases, so its
  notes are short: 399 of 2214 disappear even on the labelled beats. Keeping them as 16ths (tried in
  memory, no app code changed) moves Transkun's `beat` from 52.5 to 63.5 with the app's beats, and
  from 80.9 to 89.4 with the labelled ones. Today's app is unaffected (53.2 either way), because
  Basic Pitch's notes ring too long to be dropped.
- **Beat This! finds beats well but bars badly.** One added or missed beat moves everything after it.
  On `sample2` it marked 64 of 80 beats as the first of a bar.
- **Rubato's rhythm is right within a passage, but its bars slip.** It sometimes writes a bar that is
  a bit too short, and it wrote the 6/8 piece in 3/2 with doubled note values.

## Scorer changes (after the verdicts above, before the 30 clips were scored)

The user allowed fixing `eval/score.py` directly. Both changes help Rubato most, so the verdicts above
use the old scorer, and every system was rescored with the new one:

1. "Forgives a wrong starting beat" only tried whole quarters, but a beat in 6/8 is a dotted quarter.
   Rubato's bach_863 goes from 10.1 to 95.9, its average `beat` from 63.1 to 77.4 and `length` from
   80.9 to 89.4. Nothing else moves, and the app still equals the saved baseline.
2. New column `passage`: like `beat`, but every 4 bars may line up on their own, so one slip isn't
   counted for the rest of the piece.

| `passage`, six clips | app today | Transkun | Beat This! | both | Rubato |
|---|---|---|---|---|---|
| average | 58.5 | 59.5 | 67.0 | 71.6 | **90.5** |

## Results on the 30 held-out clips

Scored with the fixed scorer by the main session, not by a separate agent. Averages:

| | notes | +end | beat | bar | length | passage |
|---|---|---|---|---|---|---|
| app today (`eval/baseline_test.json`) | 77.6 | 17.1 | 23.2 | 12.7 | 27.1 | 41.8 |
| Transkun | **99.1** | **83.7** | 25.6 | 14.2 | 37.5 | 46.1 |
| Beat This! | 77.6 | 17.1 | 34.6 | 16.5 | 31.3 | 45.2 |
| Transkun + Beat This! | 99.1 | 83.7 | 41.0 | 20.4 | 41.4 | 53.2 |
| Rubato | 97.5 | 69.2 | **46.9** | **31.2** | **85.3** | **72.0** |
| *app notes, labelled beats* | 77.6 | 17.1 | 66.3 | 48.5 | 37.9 | 66.3 |
| *Transkun, labelled beats* | 99.1 | 83.7 | 78.3 | 57.7 | 51.1 | 78.0 |

| criterion | verdict |
|---|---|
| A. Transkun | **Pass.** `notes` 99.1 (needs 90), better on all 30 clips. `+end` 83.7 (needs 45). |
| B. Beat This! | **Fail.** `beat` 34.6 (needs 65), `bar` 16.5 (needs 50), and 7 clips lose more than 3 points of `beat` (at most 3 allowed). |
| C1. Rubato against the best app sheet | **Fail on `beat`**: 5.9 higher on average, but the 95% interval is -8.9 to +20.8, so it may be chance. Pass on `length`: +43.9 (+34.9 to +52.8). |
| C2. Rubato | `length` 85.3 passes. **`bar` 31.2 fails** (needs 50). |
| D. Transkun + Beat This! | **Pass.** 6.4 above Beat This! alone (+3.6 to +9.4) and 15.4 above Transkun alone (+1.3 to +29.0). |

Against today's app, Rubato is clearly better in every column: `beat` +23.7 (+14.4 to +33.8), `length`
+58.2 (+51.9 to +64.5), `passage` +30.3 (+19.6 to +41.0). Its `beat` is worse on 5 of the 30 clips.

Notes on reading this:

- The `bar` limit of 50 turned out to be hard here: even the labelled beats only give 48.5 with the
  app's notes. The limit was fixed beforehand, so the verdict stands.
- Rubato's bars slip in two ways, counted from its own timestamps on all 36 clips. In 10 clips it
  changes its note values midway (eighths become quarters at the same speed), and 7 of those 14 jumps
  are where two of its 20-second windows are joined. In 33 clips some bars don't add up to the meter:
  203 bars, of which 63 lasted long enough to be full bars, so a length was written too short. In the
  other 140 the written length fits the time, so the bar line or the meter is wrong instead.
- Keeping short notes instead of dropping them (tried in memory) moves `beat` from 25.6 to 30.3 for
  Transkun, from 41.0 to 45.2 with Beat This!, and from 78.3 to 86.6 on the labelled beats. So notes
  are nearly solved, and finding the beat is what holds the app's sheets back.
- Rubato hit its length limit in one window of two dense clips, only in the mode that lists played
  notes. Processing: Transkun at most 34 s per clip, Rubato at most 96 s for both modes together,
  Beat This! about 3 s.
- Labels were checked against the audio. Clips cut from the middle of a recording were 0.5 s off at
  first, because of how ASAP stores them. That was fixed before any model ran on them.
