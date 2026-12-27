---
name: score
description: Measure how accurate TranscriScore's sheet music is against real scores and compare it with the saved baseline. Use after changing transcription, quantization or MusicXML code, when comparing candidate models, or when asked whether a change made the output better.
---

# Score the transcription

Run from `backend/`, always with the venv's Python. A full run takes about a minute.

```bash
venv/Scripts/python.exe eval/score.py --compare eval/baseline.json
```

- One clip, for a quick look: add `--clips sample2`. Run every clip before drawing a conclusion.
- Output from another tool: put `<clip>.mid` and/or `<clip>.musicxml` in a folder and add `--pred FOLDER`.
- "No test data": run `venv/Scripts/python.exe eval/prepare_data.py` once (downloads about 100 MB).
- After editing `score.py` itself: `venv/Scripts/python.exe eval/score.py --check`.

## Reading the table

All columns are 0-100, higher is better. Each exists to catch a different fault:

| column | low means |
|---|---|
| `notes` | wrong or missing pitches: the transcription model |
| `+end` | notes end at the wrong time: the transcription model |
| `beat` | notes sit on the wrong beat, or the sheet has extra notes: beat tracking, or MusicXML building |
| `bar` | low while `beat` is fine: wrong time signature or downbeat |
| `length` | wrong written note values: note ends, or MusicXML building |

Repeated runs of the same code give identical numbers. Six clips is a small set, so look at each
clip, not only the average, and don't call a change of a point or two on one clip an improvement.

## Rules

- Report every column, including the ones that got worse.
- Don't edit `eval/reference/`, `eval/clips.json`, `eval/score.py` or `eval/baseline.json` to make a
  result look better. If the scorer seems wrong, say so and stop.
- Better numbers don't settle it. Earlier changes that scored well sounded worse, so give the user
  the output files (`storage/eval/app/<clip>.musicxml`) and let them listen and decide.
- Update the baseline (`--save eval/baseline.json`) only after the user accepts the change.
- The datasets are licensed for non-commercial use. Keep them in `storage/datasets/`, out of git.
