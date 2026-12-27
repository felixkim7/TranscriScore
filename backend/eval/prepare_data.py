"""Build the test clips that eval/score.py uses. Run once per computer.

Usage (from backend/):
    venv/Scripts/python.exe eval/prepare_data.py [clip ...]
    EVAL_CLIPS=clips_test.json venv/Scripts/python.exe eval/prepare_data.py    # the held-out clips

Downloads the ASAP dataset (about 60 MB: scores, performances, beat labels) and, for
each clip in clips.json, only the first ~45 seconds of the matching MAESTRO piano
recording, read straight out of Google's 110 GB zip with HTTP range requests. The
clips come from MAESTRO's "test" split, which transcription models don't train on.

Clips with "rwc" are pop, rock, jazz and folk recordings from the RWC Music Database, most of
them full bands. Their sheets are built from RWC's hand-made MIDI and its beat labels.

Everything lands in storage/datasets/, which git ignores. ASAP, MAESTRO and RWC are for
non-commercial use (CC BY-NC-SA 4.0, RWC CC BY-NC 4.0), so don't commit those files or ship them.
"""

import bisect
import csv
import http.client
import io
import json
import re
import shutil
import sys
import time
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
RWC_ZIP = DATASETS / "rwc" / "annotations.zip"
RWC_LABELS_URL = "https://codeload.github.com/rwc-music/rwc-annotations/zip/refs/heads/main"
RWC = DATASETS / "rwc" / "rwc-annotations-main"
RWC_AUDIO_URL = "https://zenodo.org/api/records/17177919/files/RWC-CGJPR.zip/content"
MAX_SECONDS = 48
# RWC marks some percussion and sound effects as ordinary instruments. They don't belong on a pitched staff.
RWC_NOT_PITCHED = re.compile(r"drum|perc|kick|hat$|^s\.?e\.?$|sea$|chime|scratch|taiko|^dr\.", re.I)


def fetch(url, method="GET", headers={}):
    """Return (status, headers, body). Zenodo often drops a connection halfway, so try a few times."""
    for wait in (5, 20, 60, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method=method, headers=headers), timeout=90) as reply:
                if headers and reply.status != 206:
                    raise SystemExit("server ignored the range request; refusing to download the whole archive")
                return reply.status, reply.headers, reply.read()
        except (OSError, http.client.HTTPException) as error:
            if wait is None:
                raise
            print(f"  {type(error).__name__}, trying again in {wait} s", flush=True)
            time.sleep(wait)


class HttpFile(io.RawIOBase):
    """Read-only, seekable view of a remote file, so zipfile can open it in place."""

    def __init__(self, url):
        self.url, self.position = url, 0
        self.size = int(fetch(url, "HEAD")[1]["Content-Length"])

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
        data = fetch(self.url, headers={"Range": f"bytes={self.position}-{end - 1}"})[2]
        buffer[: len(data)] = data
        self.position += len(data)
        return len(data)


def download_labels(url, archive, folder) -> None:
    if folder.exists():
        return
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.exists():
        print(f"Downloading {url} (up to 60 MB)...")
        partial = archive.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=60) as reply, open(partial, "wb") as out:
            shutil.copyfileobj(reply, out)
        partial.replace(archive)
    zipfile.ZipFile(archive).extractall(archive.parent)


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
        # A later movement starts partway through its recording. ASAP's README says its time 0 is
        # at "start", but there "start" is the first note, which ASAP puts at 0.5 s. (Checked
        # against the audio: all of these were 0.5 s off without this, and none of the others.)
        skip = float(row["start"]) - 0.5 if row["start"] else 0.0
        samples, rate = read_start(maestro(), entry, end, skip)
        sf.write(str(folder / "audio.wav"), samples, rate)
    (folder / "reference.json").write_text(json.dumps({"sheet": sheet, "played": played}))


def read_start(archive, entry: str, seconds: float, skip_seconds: float = 0.0):
    """The first `seconds` of a 16-bit WAV inside a remote zip, without downloading the rest."""
    with archive.open(entry) as raw, wave.open(raw) as audio:
        rate, channels, width = audio.getframerate(), audio.getnchannels(), audio.getsampwidth()
        if width != 2:
            raise SystemExit(f"{entry}: expected 16-bit audio, got {8 * width}-bit")
        skip = int(skip_seconds * rate)
        while skip:
            skip -= len(audio.readframes(min(skip, 60 * rate))) // (width * channels)
        return np.frombuffer(audio.readframes(int(seconds * rate)), dtype="<i2").reshape(-1, channels), rate


def snap(position):
    """Nearest 16th or triplet eighth, and how far away it was (in quarter notes)."""
    position = np.asarray(position, dtype=float)
    sixteenth, triplet = np.round(position * 4) / 4, np.round(position * 3) / 3
    nearest = np.where(np.abs(position - triplet) < np.abs(position - sixteenth) - 1e-9, triplet, sixteenth)
    return nearest, np.abs(position - nearest)


def prepare_rwc_clip(clip: str, spec: dict, rwc_audio) -> None:
    song = spec["rwc"]
    labels, group = RWC / "01_annotations_preprocessed", f"RWC-{song[4]}"
    rows = list(csv.DictReader(open(labels / "beats" / group / f"{song}.csv"), delimiter=";"))
    beats, first = np.array([float(r["t"]) for r in rows]), next(i for i, r in enumerate(rows) if r["beat"] == "1")
    bar = bar_length(spec["meter"])
    downbeats = [i for i, r in enumerate(rows) if r["beat"] == "1" and beats[i] <= MAX_SECONDS]
    if set(np.diff(downbeats)) != {int(bar)}:
        raise SystemExit(f"{clip}: the bars don't all have {bar:.0f} beats; pick another song")
    end = float(beats[downbeats[-1]]) - 0.03

    # Vocal tracks are often written an octave or two above what is sung; RWC lists by how much.
    mapping = csv.DictReader(open(labels / "MIDI_aligned" / "metadata_mapping_vocals.csv", encoding="utf8"), delimiter=";")
    too_high = {r["MIDITrackName"]: int(r["SemitoneOffset"]) for r in mapping if r["RWCID"] == song}
    midi = pretty_midi.PrettyMIDI(str(labels / "MIDI_aligned" / group / f"{song}.mid"))
    notes = [
        (n.start, n.end, n.pitch - too_high.get(i.name, 0))
        for i in midi.instruments
        if not i.is_drum and i.program < 112 and not RWC_NOT_PITCHED.search(i.name.strip())
        for n in i.notes if n.start < end + 0.1
    ]
    starts, ends = np.array([n[0] for n in notes]), np.array([n[1] for n in notes])
    place = lambda times: np.interp(times, beats, np.arange(len(beats)) - first)
    # The MIDI and the beat labels were aligned separately and can differ by a constant few hundredths of a second.
    lags = sorted(np.arange(-0.055, 0.056, 0.005), key=abs)
    fits = [np.mean(snap(place(starts + lag))[1] < 0.05) for lag in lags]
    lag = next(l for l, fit in zip(lags, fits) if fit >= max(fits) - 0.005)
    share = 100 * max(fits)
    print(f"{clip}: {len(notes)} notes, {end:.1f}s, {share:.0f}% on the grid, MIDI {1000 * lag:+.0f} ms against the beats")
    if share < 85:
        raise SystemExit(f"{clip}: notes and beat labels don't match; pick another song")

    last = float(downbeats[-1] - first)
    places, _ = snap(place(starts + lag))
    lengths = np.maximum(np.round((place(ends + lag) - places) * 4) / 4, 0.25)
    sheet = {}  # several instruments often play the same note; on a sheet it counts once
    for position, length, (_, _, pitch) in zip(places.tolist(), lengths.tolist(), notes):
        if position < last - 1e-6:
            key = (round(position, 4), pitch)
            sheet[key] = max(sheet.get(key, 0.0), min(length, last - position))
    played = {}
    for start, stop, pitch in sorted(notes):
        if start < end - 0.05 and start - played.get(pitch, [[-1]])[-1][0] > 0.03:
            played.setdefault(pitch, []).append([start, min(stop, end), pitch])

    folder = CLIPS_DIR / clip
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / "audio.wav").exists():
        entry = next(n for n in rwc_audio().namelist() if n.endswith(f"{song}.wav"))
        sf.write(str(folder / "audio.wav"), *read_start(rwc_audio(), entry, end))
    (folder / "reference.json").write_text(json.dumps({
        "sheet": {"meter": spec["meter"], "notes": sorted([s, p, l] for (s, p), l in sheet.items())},
        "played": sorted(n for group in played.values() for n in group),
    }))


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
    chosen = sys.argv[1:] or clips
    opened = {}

    def remote(url):
        if url not in opened:
            print(f"Opening {url} remotely...")
            opened[url] = zipfile.ZipFile(io.BufferedReader(HttpFile(url), buffer_size=4 << 20))
        return opened[url]

    for clip in chosen:
        spec = clips[clip]
        if "asap" in spec:
            download_labels(ASAP_URL, ASAP_ZIP, ASAP)
            prepare_asap_clip(clip, spec, lambda: remote(MAESTRO_URL))
        elif "rwc" in spec:
            download_labels(RWC_LABELS_URL, RWC_ZIP, RWC)
            prepare_rwc_clip(clip, spec, lambda: remote(RWC_AUDIO_URL))
        else:
            prepare_local_clip(clip, spec)


if __name__ == "__main__":
    main()
