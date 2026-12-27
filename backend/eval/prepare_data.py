"""Build the test clips that eval/score.py uses. Run once per computer.

Usage (from backend/):
    venv/Scripts/python.exe eval/prepare_data.py [clip ...]
    EVAL_CLIPS=clips_test.json venv/Scripts/python.exe eval/prepare_data.py    # the held-out clips

Downloads the ASAP dataset (about 60 MB: scores, performances, beat labels) and, for
each clip in clips.json, only the first ~45 seconds of the matching MAESTRO piano
recording, read straight out of Google's 110 GB zip with HTTP range requests. The
clips come from MAESTRO's "test" split, which transcription models don't train on.

Everything lands in storage/datasets/, which git ignores. ASAP and MAESTRO are
CC BY-NC-SA 4.0 (non-commercial), so don't commit those files or ship them.
"""

import bisect
import csv
import io
import json
import shutil
import sys
import urllib.request
import wave
import zipfile
from collections import Counter

import numpy as np
import pretty_midi
import soundfile as sf

from score import BACKEND, CLIPS_DIR, CLIPS_JSON, _slots, bar_length, read_score

DATASETS = BACKEND / "storage" / "datasets"
ASAP_ZIP = DATASETS / "asap" / "asap.zip"
ASAP_URL = "https://codeload.github.com/fosfrancesco/asap-dataset/zip/refs/heads/master"
ASAP = DATASETS / "asap" / "asap-dataset-master"
MAESTRO_URL = "https://storage.googleapis.com/magentadata/datasets/maestro/v2.0.0/maestro-v2.0.0.zip"
MAX_SECONDS = 48


class HttpFile(io.RawIOBase):
    """Read-only, seekable view of a remote file, so zipfile can open it in place."""

    def __init__(self, url):
        self.url, self.position = url, 0
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as reply:
            self.size = int(reply.headers["Content-Length"])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        self.position = offset + {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}[whence]
        return self.position

    def readinto(self, buffer):
        end = min(self.position + len(buffer), self.size)
        if end <= self.position:
            return 0
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={self.position}-{end - 1}"})
        with urllib.request.urlopen(request, timeout=60) as reply:
            if reply.status != 206:
                raise OSError("server ignored the range request; refusing to download 110 GB")
            data = reply.read()
        buffer[: len(data)] = data
        self.position += len(data)
        return len(data)


def download_asap() -> None:
    if ASAP.exists():
        return
    ASAP_ZIP.parent.mkdir(parents=True, exist_ok=True)
    if not ASAP_ZIP.exists():
        print("Downloading ASAP (about 60 MB)...")
        partial = ASAP_ZIP.with_suffix(".part")
        with urllib.request.urlopen(ASAP_URL, timeout=60) as reply, open(partial, "wb") as out:
            shutil.copyfileobj(reply, out)
        partial.replace(ASAP_ZIP)
    zipfile.ZipFile(ASAP_ZIP).extractall(ASAP_ZIP.parent)


def cut_sheet(score: dict, end: float) -> dict:
    """Keep notes that start before `end` (quarter notes), trimming the ones that ring past it."""
    notes = [[s, p, min(l, end - s)] for s, p, l in score["notes"] if s < end - 1e-6]
    return {"meter": score["meter"], "notes": notes}


def prepare_asap_clip(clip: str, spec: dict, maestro) -> None:
    labels = json.loads((ASAP / "asap_annotations.json").read_text(encoding="utf8"))[spec["asap"]]
    row = next(
        r for r in csv.DictReader(open(ASAP / "metadata.csv", encoding="utf8")) if r["midi_performance"] == spec["asap"]
    )
    downbeats, bars = labels["performance_downbeats"], labels["downbeats_score_map"]
    last = max(i for i, t in enumerate(downbeats) if t <= MAX_SECONDS)
    if bars[: last + 1] != list(range(bars[0], bars[0] + last + 1)):
        raise SystemExit(f"{clip}: repeats or skips bars inside the excerpt; pick another piece")

    score = read_score(ASAP / row["xml_score"])
    if score["meter"] != spec["meter"]:
        raise SystemExit(f"{clip}: score says {score['meter']}, clips.json says {spec['meter']}")
    bar = bar_length(score["meter"])
    # The first labelled downbeat isn't always the first barline: the opening bar may have no
    # label because it starts with a rest. Bars are counted from 0, and a pickup counts as one.
    has_pickup = score["notes"][0][0] < 0
    first_downbeat = (bars[0] - has_pickup) * bar
    sheet = cut_sheet(score, first_downbeat + last * bar)
    end = downbeats[last] - 0.03
    midi = pretty_midi.PrettyMIDI(str(ASAP / row["midi_performance"]))
    played = [[n.start, min(n.end, end), n.pitch] for i in midi.instruments for n in i.notes if n.start < end - 0.05]

    # Data check: put each played note on the beat labels. If the labels, the score and the
    # cut really belong together, nearly every note lands on a note of the sheet.
    beats = np.array(labels["performance_beats"])
    per_beat = bar / (sum(downbeats[0] <= t < downbeats[1] for t in beats))
    first = bisect.bisect_left(beats, downbeats[0] - 1e-6)
    places = np.interp([n[0] for n in played], beats, first_downbeat + (np.arange(len(beats)) - first) * per_beat)
    near = Counter()
    for (step, pitch), count in Counter(_slots(places, [n[2] for n in played])).items():
        for slot, _, _ in ((s, 0, 0) for s in (step - 1, step, step + 1)):
            near[(slot, pitch)] += count
    fits = sum((Counter(_slots([n[0] for n in sheet["notes"]], [n[1] for n in sheet["notes"]])) & near).values())
    share = 100.0 * fits / len(sheet["notes"])
    print(f"{clip}: {len(sheet['notes'])} written, {len(played)} played notes, {end:.1f}s, {share:.0f}% line up")
    if share < 85:
        raise SystemExit(f"{clip}: score and recording don't match; pick another performance")

    folder = CLIPS_DIR / clip
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / "audio.wav").exists():
        name = row["maestro_audio_performance"].replace("{maestro}/", "")
        entry = next(n for n in maestro().namelist() if n.endswith(name))
        with maestro().open(entry) as raw, wave.open(raw) as audio:
            rate, channels, width = audio.getframerate(), audio.getnchannels(), audio.getsampwidth()
            if width != 2:
                raise SystemExit(f"{clip}: expected 16-bit audio, got {8 * width}-bit")
            # A later movement starts partway through its recording. ASAP's README says its time 0 is
            # at "start", but there "start" is the first note, which ASAP puts at 0.5 s. (Checked
            # against the audio: all of these were 0.5 s off without this, and none of the others.)
            skip = int((float(row["start"]) - 0.5) * rate) if row["start"] else 0
            while skip:
                skip -= len(audio.readframes(min(skip, 60 * rate))) // (width * channels)
            samples = np.frombuffer(audio.readframes(int(end * rate)), dtype="<i2").reshape(-1, channels)
        sf.write(str(folder / "audio.wav"), samples, rate)
    (folder / "reference.json").write_text(json.dumps({"sheet": sheet, "played": played}))


def prepare_local_clip(clip: str, spec: dict) -> None:
    """A clip whose score is in the repo and whose recording keeps one constant tempo."""
    audio = BACKEND.parent / spec["audio"]
    score = read_score(BACKEND.parent / spec["score"])
    quarters_per_second = spec["tempo_bpm"] / 60.0
    seconds = sf.info(str(audio)).duration - spec["start_seconds"]
    bar = bar_length(score["meter"])
    sheet = cut_sheet(score, np.floor(seconds * quarters_per_second / bar) * bar)
    played = [
        [spec["start_seconds"] + s / quarters_per_second, spec["start_seconds"] + (s + l) / quarters_per_second, p]
        for s, p, l in sheet["notes"]
    ]
    folder = CLIPS_DIR / clip
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(audio, folder / f"audio{audio.suffix}")
    (folder / "reference.json").write_text(json.dumps({"sheet": sheet, "played": played}))
    print(f"{clip}: {len(sheet['notes'])} written notes, {seconds:.1f}s")


def main() -> None:
    clips = json.loads(CLIPS_JSON.read_text())
    download_asap()
    opened = []

    def maestro():
        if not opened:
            print("Opening the MAESTRO zip remotely...")
            opened.append(zipfile.ZipFile(io.BufferedReader(HttpFile(MAESTRO_URL), buffer_size=4 << 20)))
        return opened[0]

    for clip in sys.argv[1:] or clips:
        spec = clips[clip]
        if "asap" in spec:
            prepare_asap_clip(clip, spec, maestro)
        else:
            prepare_local_clip(clip, spec)


if __name__ == "__main__":
    main()
