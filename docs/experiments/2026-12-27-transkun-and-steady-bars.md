# Put Transkun in the app and stop the bars from slipping

Status: started on 2026-12-27. The criteria below were written before any code for them.

## Question

The model comparison (`2026-12-27-model-comparison.md`) showed that Transkun hears piano notes almost
perfectly, but that the finished sheet hardly improves, because the bars are in the wrong place. The
user calls this the biggest problem, and wants songs with several instruments to work too. So:

1. Can the app keep Transkun's short notes instead of dropping them?
2. Does Transkun work inside the app, also on a piano part that Demucs separated from a band?
3. Can the bars be kept from slipping?

Every instrument is written on one beat grid, found once on the original mix. Anything that fixes the
bars has to produce such a grid, so that the parts stay together. That is why this doesn't start with
Rubato, which writes a whole piano sheet with its own bars.

## New test songs

The clips were nearly all classical piano, which is not what most people will upload. During this
experiment the user asked for other kinds of music and fewer classical pieces. The lists were changed
before any model or app result on the new songs was seen.

| | before | now |
|---|---|---|
| development (`eval/clips.json`) | 6, of which 5 classical | 5: classical, game music on piano, pop, rock, folk |
| final check (`eval/clips_test.json`) | 30, all classical | 5: classical, two pop songs, ballad, metal |

The first version of the new lists had 9 and 21 songs. The user cut them to 10 songs in total to finish
the same evening. So the final check is small: it can catch a method that doesn't work, but not measure
small differences.

- **Source:** the RWC Music Database (CC BY-NC 4.0): real recordings of pop, rock, metal, funk, samba,
  country, enka, jazz fusion and folk songs, with hand-made MIDI of every instrument and beat labels.
- **How songs were picked:** different genres and line-ups, all bars equally long, and at least 85% of
  the labelled notes within 0.05 beat of a 16th or triplet, so that the sheet built from them can be
  trusted. No model's score played a part.
- **Which classical clips stayed:** the first one in the old list (final check), and the one in 6/8
  (development). 29 old final-check clips served as extra practice for finding beats, since they are no
  longer in any test.
- **Left out:** swing and improvised jazz. Its written rhythm differs from the played one, so there is no
  single right sheet to compare with.
- **How bands are scored:** the app's full path with Demucs. All pitched instruments count together,
  whichever staff they end up on, and drums don't count.
- **Limits:** these sheets come from MIDI, not from a printed score, so `length` is less certain for them
  than for the classical clips. Beat This! was trained on RWC pop and jazz, so those songs use the
  authors' models that left them out, as before.

## A. Keep short notes

`quantization_service.run` drops a note when its start and end round to the same 16th. Instead, write
it as a 16th.

This was already tried in memory during the model comparison, so A1 and A2 confirm known numbers. They
use the six clips from before the change above.

1. The app's own sheets don't get worse: no six-clip average drops more than 0.5.
2. With Transkun's notes and the app's beats, `beat` averages at least 60 on the six clips (52.5 without).
3. On the band samples (`sample5`, `sample6`, `sample7`) no stem gains more than 5% extra notes. More
   would mean that noise used to be hidden by this bug.

## B. Transkun for piano in the app

1. `transcription_service.run` on a piano gives the same notes as the candidate script did.
2. No other package in the app's environment changes version, and Basic Pitch and Demucs still work.
3. On the piano stem of a band sample it finishes, and the user prefers it to today's by ear. There is
   no sheet to score these against.
4. Other instruments still use Basic Pitch and give the same notes as before.

## C. Steady bars

**What goes wrong:** Beat This! judges every moment separately. One missed or extra beat moves all bars
after it, and it can start a bar on any beat.

**Hypothesis:** the model's raw output is good enough, and the step that turns it into beats is the
weak part. Search for the best sequence of beats over the whole song instead, where the speed may only
change gradually and every bar has the same number of beats. A bar can then not slip because of one
unclear beat. The search also picks the number of beats per bar, so 3/4 and 6/8 work too.

Scores depend on the songs, so the target is relative to **the same notes on the labelled beats**, the
best that any beat finder could do. On the old six clips, with Transkun's notes and A in place, `beat`
was 63.5 with the app's beats, 66.1 with Beat This! as it is, and 89.4 with the labelled beats.

On the 5 development clips, with Transkun's notes for piano:

1. `beat` reaches at least 85% of the labelled beats' average, and `bar` at least 70%.
2. `passage` minus `beat` averages at most 5. This gap is the slipping itself.
3. No clip is more than 3 points of `beat` below the same notes on the app's beats.
4. At most 60 seconds per clip on this laptop, without a GPU.

Then once on the 5 clips of the final check, with nothing tuned on them:

5. `beat` reaches at least 75% of the labelled beats' average, and `bar` at least 60%.
6. `beat` and `bar` are at least as good as today's app on at least 4 of the 5 songs.

If C fails, the next candidates are Rubato's timing as the grid, and asking the user for the time
signature at upload.

## D. Silent stems

Found while testing the first band song: the app makes every separated stem equally loud before looking
for notes. A stem that is almost silent, because the song has no such instrument, is amplified until
its noise turns into notes.

**Hypothesis:** leaving out stems that are far quieter than the song removes made-up notes and no real ones.

1. `notes` goes up on `pop_p080`, which only has piano and voice, and drops on no development clip.
2. No stem that holds a real instrument of the song is left out.

## E. Listening

The user listens to before and after, for solo piano and for a band sample, and decides. Baselines
change only after that.

## Results

### A. Keep short notes: pass

| criterion | result |
|---|---|
| 1. The app's own sheets | No average moves by more than 0.1. |
| 2. Transkun's notes, app beats | `beat` 63.5, was 52.5. bach_862 goes from 62.6 to 98.2, beethoven_3_1 from 55.4 to 82.8. |
| 3. Extra notes on the band samples | At most 2.7% (`other` of `sample5`); 0 to 1.1% on every other stem. |

### B. Transkun for piano in the app

| criterion | result |
|---|---|
| 1. Same notes as the candidate script | Pass. `sample2` and `bach_863`: the same number of notes and pitches, starts at most 12 ms apart, because the app evens out the loudness first. Without that step the notes are identical. |
| 2. Nothing else in the environment changes | Pass. 13 packages added, none changed. Basic Pitch and Demucs still work. |
| 3. Preferred by ear on a band sample | The user adopted the new version, see E. |
| 4. Other instruments unchanged | Pass. 14 of 15 stems of `sample5`, `sample6` and `sample7` give identical notes. The other one is the silent `other` stem of `sample7`, see D. |

Added after the criteria: a **pedal rule**. Transkun ends a note where the key is released, but while the
pedal is down the note rings on and is usually written longer. Such a note now lasts until the pedal is
released or the next notes start, whichever comes first. Chosen on the development clips, where it
raised `length` from 45.3 to 50.8 and `+end` from 35.3 to 39.6 and made no clip worse. Holding notes for
the full pedal was worse.

### C. Steady bars

Two settings changed on the development clips and the 29 practice clips, before the final check: beats
may be as slow as 30 per minute (was 50), and a beat's time is the centre of its peak instead of a 20 ms
step.

Development clips, `beat` / `bar`. "Labelled" is the same notes on the labelled beats:

| clip | app before | new notes, app's beats | new notes, steady bars | new notes, labelled |
|---|---|---|---|---|
| sample2 | 71.1 / 71.1 | 79.2 / 79.2 | 79.1 / 79.1 | 79.1 / 79.1 |
| bach_863 (6/8) | 91.6 / 13.9 | 94.9 / 13.6 | **69.3** / 69.3 | 95.1 / 95.1 |
| pop_p080 | 64.2 / 64.2 | 75.3 / 75.3 | 76.8 / 76.8 | 77.2 / 77.2 |
| rock_g007 | 42.4 / 13.6 | 42.8 / 13.3 | 40.6 / 40.6 | 41.1 / 41.1 |
| folk_r009 (3/4) | 47.6 / 19.7 | 51.0 / 20.7 | 50.0 / 50.0 | 47.8 / 47.8 |
| **average** | **63.4 / 36.5** | **68.7 / 40.4** | **63.1 / 63.1** | **68.1 / 68.1** |

Final check, run once with everything fixed:

| clip | app before | new notes, steady bars | new notes, labelled |
|---|---|---|---|
| bach_fugue_bwv_858 | 12.7 / 11.9 | 85.3 / **11.7** | 94.1 / 94.1 |
| pop_p066 | 7.3 / 5.9 | 71.1 / 71.1 | 71.2 / 71.2 |
| pop_p081 | 18.1 / 17.6 | 47.5 / 47.5 | 47.8 / 47.8 |
| ballad_g006 | 39.1 / 39.1 | 47.8 / 47.8 | 47.8 / 47.8 |
| metal_g012 | 27.9 / 8.1 | **26.6** / 26.6 | 25.9 / 25.9 |
| **average** | **21.0 / 16.5** | **55.6 / 40.9** | **57.4 / 57.4** |

The other averages of the final check, before and after: `notes` 43.9 and 50.2, `+end` 17.2 and 28.1,
`length` 25.9 and 47.9, `passage` 39.9 and 55.4.

| criterion | result |
|---|---|
| 1. Share of the labelled beats | Pass: 93% for both (85% and 70% needed). |
| 2. `passage` minus `beat` at most 5 | **Fail**, 5.3. Nearly all of it is bach_863. |
| 3. No clip more than 3 below the app's beats | **Fail** on bach_863, by 25.6. The other four pass. |
| 4. At most 60 s per clip | Pass, about 7 s. |
| 5. Final check, share of the labelled beats | Pass: 97% and 71% (75% and 60% needed). |
| 6. Final check, at least as good as the app on 4 of 5 | **Unclear wording.** Counted separately, `beat` and `bar` each hold on 4 songs. Counted together, only 3 songs hold: metal loses 1.3 of `beat` and the fugue 0.2 of `bar`. |

The user saw the numbers and both readings of criterion 6, and chose to put it in the app.

What still goes wrong:

- **bach_863:** in 6/8, but Beat This! hears three beats per bar where there are two, and in the middle
  it moves its beats by half a bar. The bars slip once there. The app's old beats didn't slip on this
  clip, but its bars were wrong everywhere (`bar` 13.9).
- **bach_fugue_bwv_858:** the beats are right, but bar 1 starts on the wrong one, so every bar line is off
  by the same amount.
- **On the development clips `beat` didn't go up**, because of bach_863. `bar` did, from 36.5 to 63.1.
- **On bands the notes are now the limit.** Rock and metal don't get past 41 and 26 even on the labelled
  beats.
- The final check has only 5 songs, all from two collections.

Scoring the real app instead of the test scripts gives nearly the same: `beat` and `bar` 62.9, `notes`
64.0, `length` 50.7 on the development clips. The scorer uses a Beat This! model that never heard the
song. The app uses the authors' standard model.

### D. Silent stems: pass

| criterion | result |
|---|---|
| 1. `notes` | pop_p080 from 45.9 to 60.5, together with Transkun. No clip drops. |
| 2. No real instrument left out | Stems without an instrument are 50 to 76 dB below the song, the quietest real one 18 dB. The limit is 40. |

In the samples it leaves out the piano of `sample5`, and the piano and `other` stems of `sample7`.

### E. Listening

Before and after files of `sample2` (solo piano) and `sample5`, `sample6`, `sample7` (bands) are
in `backend/storage/eval/listen/mp3/`. **The user adopted the new version** on 2026-12-27, and
`eval/baseline.json` and `eval/baseline_test.json` now hold its scores.
