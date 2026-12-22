"""In-memory status for Diagnostics, with optional, independent log captures."""

import csv
import math
import statistics
import zipfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from receiver import MS, now
from paths import BUILD, FILE_PREFIX, HOME, TITLE
from preferences import source_name


def pct(data, p=0.5):
    return sorted(data)[max(0, math.ceil(len(data) * p) - 1)] if data else 0.0


def stages(m, draw, flip):
    times = (m.first, m.last, m.ready, m.start, m.done, draw, flip)
    return tuple((b - a) / MS for a, b in zip(times, times[1:]))


HEADERS = {
    "frames": "session id bytes slices irap synced corrupt hardware unread_B first_ms last_ms boundary_ms submit_ms decoded_ms draw_start_ms flip_start_ms flip_end_ms first_to_flip_ms provisional",
    "seconds": "t_s session Mbps decode_fps shown_fps stream_aus decoder_errors fifo_frames rcvbuf_B unread_B skipped_total p50_ms p95_ms receive_median_ms lookahead_median_ms wait_median_ms decode_median_ms mailbox_median_ms draw_median_ms wifi_packets wifi_gap_events wifi_recovered wifi_duplicates wifi_rejected osd_packets osd_gap_events osd_recovered osd_duplicates osd_rejected osd_session",
    "events": "t_ms event",
}


def archive(folder):
    from report import report

    report(folder)
    path = folder.parent / (FILE_PREFIX + folder.name + ".zip")
    # Never expose a partially written ZIP.
    temp = path.with_suffix(".part")
    try:
        with zipfile.ZipFile(temp, "x", zipfile.ZIP_DEFLATED) as z:
            for name in ("Summary.txt", "frames.csv", "seconds.csv", "events.csv"):
                z.write(folder / name, folder.name + "/" + name)
        temp.rename(path)
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    return path


class Log:
    """Nothing is opened until the first actual L press."""

    def __init__(self, path, o):
        self.root = Path(path)
        self.start = now()
        self.folder = None
        self.files = {}
        self.writers = {}
        self.pool = None
        self.signal_job = None
        self.jobs = []
        self.notice = ""
        self.history = deque(maxlen=300)
        self.count = self.skips = 0
        self.prev = (self.start, 0, 0, 0)
        self.in_fps = self.prev_id = 0
        self.med = self.high = 0
        self.cut = self.tail = self.ncut = 0
        self.newcut = False

    @property
    def active(self):
        return self.folder is not None

    def resume(self, r):
        self.prev = (now(), r.total, r.pictures, self.count)
        self.prev_id = r.idx
        self.in_fps = self.med = self.high = 0
        self.history.clear()

    def toggle(self, r):
        if self.active:
            self.update(r)
            self.finish(r)
            return
        self.update(r)
        folder = self.root / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        try:
            folder.mkdir(parents=True, exist_ok=False)
            for name, header in HEADERS.items():
                f = (folder / (name + ".csv")).open("x", encoding="utf-8", newline="")
                self.files[name] = f
                self.writers[name] = csv.writer(f)
                self.writers[name].writerow(header.split())
            self.folder = folder
            self.origin = now()
            self.base = (self.count, self.skips, r.idx, r.errors)
            self.resume(r)
            self.event(TITLE + " | Logging on")
            self.event(f"Viewer build {BUILD}")
            self.event(f"Video source | {source_name(r.opts)}")
            self.event(r.status)
            if r.radio and hasattr(r.radio, "statistics"):
                self.event(f"Wi-Fi baseline {r.session}: {r.radio.packets} packets, "
                           f"{r.radio.units.lost} gaps, {r.radio.statistics()}.")
                self.sample_quality(r)
            recent = getattr(r, "wifi_recent", None)
            if recent:
                while recent:
                    tick, msg = recent.popleft()
                    age = self.origin - tick
                    if 0 <= age <= 60_000 * MS:
                        self.event(f"Wi-Fi history ending {age/MS:.1f} ms before logging. {msg}")
            self.event("GPU timing ends at submission, before panel light")
            if r.recorder and r.recorder.active:
                self.event("Recording already active at start of log")
        except (OSError, ValueError, csv.Error) as exc:
            self.failed(exc)

    def shut_files(self):
        self.folder = None
        error = None
        for handle in self.files.values():
            try:
                handle.close()
            except OSError as e:
                error = e
        self.files.clear()
        self.writers.clear()
        return error

    def failed(self, exc):
        self.shut_files()
        self.notice = "Logging off / Cannot save log. Check disk and folder access."
        print(self.notice, str(exc), flush=True)

    def put(self, kind, row):
        if self.active:
            try:
                self.writers[kind].writerow(row)
            except (OSError, ValueError, csv.Error) as exc:
                self.failed(exc)

    def rel(self, t):
        return round((t - self.origin) / MS, 3)

    def event(self, s, t=None):
        if not self.active:
            return
        t = now() if t is None else t
        if t >= self.origin:
            self.put("events", (self.rel(t), s))

    def frame(self, m, draw=0, pre=0, post=0):
        # Never backfill input that arrived before logging started.
        if self.active and m.first < self.origin:
            return
        if post:
            self.history.append(stages(m, draw, post))
            self.count += 1
            if self.cut and m.last <= self.cut < post:
                self.tail = (post - self.cut) / MS
                self.ncut += 1
        else:
            self.skips += 1
        if not self.active:
            return
        row = [
            m.session,
            m.idx,
            m.size,
            m.slices,
            int(m.key),
            int(m.clean),
            int(m.corrupt),
            int(m.hw),
            m.pending,
        ]
        row.extend(self.rel(t) for t in (m.first, m.last, m.ready, m.start, m.done))
        row.extend(
            [
                self.rel(draw),
                self.rel(pre),
                self.rel(post),
                round((post - m.first) / MS, 3),
            ]
            if post
            else [""] * 4
        )
        row.append(int(getattr(m, "provisional", False)))
        self.put("frames", row)

    def sample_quality(self, r):
        """Read optional wireless metadata off the video and GUI threads."""
        index = getattr(r.radio, "interface", 0)
        if not self.active or not index or self.signal_job:
            return
        from wifi_adapter import link_quality
        if self.pool is None:
            self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Diagnostics")
        self.signal_job = (self.origin, r.session, index, self.pool.submit(link_quality, index))

    def update(self, r):
        if self.signal_job and self.signal_job[-1].done():
            origin, session, index, job = self.signal_job
            self.signal_job = None
            if self.active and origin == self.origin and session == r.session and index == getattr(r.radio, "interface", 0):
                try:
                    quality = job.result()
                except Exception:
                    quality = "Wi-Fi link quality unavailable"
                self.event(f"Wi-Fi radio {session} interface {index}: {quality}.")
        if r.recorder:
            for msg in r.recorder.drain():
                if (
                    msg.startswith("Recording stopped due")
                    or "fell behind" in msg
                    or "could not be finalized" in msg
                ):
                    r.recording_error = True
                elif r.recorder.active:
                    r.recording_error = False
                self.event(msg)
        while not r.events.empty():
            t, msg = r.events.get()
            if (not self.active and msg.startswith("Wi-Fi timing ")
                    and getattr(r, "wifi_recent", None) is not None):
                r.wifi_recent.append((t, msg))
            else:
                self.event(msg, t)
        if r.aux and hasattr(r.aux, "drain_events"):
            for tick, msg in r.aux.drain_events():
                self.event(msg, tick)
        while not r.frames.empty():
            self.frame(r.frames.get())
        if r.cut_ns != self.cut:
            self.cut = r.cut_ns
            self.newcut = True
            self.tail = self.ncut = 0
        if self.newcut and not r.cut.is_set():
            self.event("Cut tail: %.1f ms / %d images" % (self.tail, self.ncut))
            self.newcut = False
        if self.jobs and self.jobs[0].done():
            self.collect()
        t = now()
        p, b, d, f = self.prev
        dt = (t - p) / 1e9
        if dt < 1:
            return
        self.in_fps = (r.idx - self.prev_id) / dt
        self.prev_id = r.idx
        self.prev = (t, r.total, r.pictures, self.count)
        if self.history:
            total = [sum(row) for row in self.history]
            self.med = statistics.median(total)
        if not self.active:
            return
        self.high = pct(total, 0.95) if self.history else 0
        radio = r.radio
        if radio and hasattr(radio, "statistics"):
            self.event(f"Wi-Fi link {r.session}: {radio.statistics()}.")
            self.sample_quality(r)
        medians = (
            tuple(statistics.median(x) for x in zip(*self.history))
            if self.history
            else (0,) * 6
        )
        row = [
            (t - self.origin) / 1e9,
            r.session,
            (r.total - b) * 8e-6 / dt,
            (r.pictures - d) / dt,
            (self.count - f) / dt,
            r.idx - self.base[2],
            r.errors - self.base[3],
            r.q.qsize(),
            r.buf,
            r.pending,
            self.skips - self.base[1],
            self.med,
            self.high,
            *medians,
        ]
        if r.aux:
            item = r.aux.fetch()
            age = f"{(now()-item[1])/MS:.1f} ms since USB arrival" if item else "no usable overlay"
            if item is None and hasattr(r.aux, "fetch_preview"):
                preview = r.aux.fetch_preview()
                if preview:
                    age = f"unverified OSD age {(now()-preview[1])/MS:.1f} ms"
            self.event(f"Hybrid USB session {r.aux.session}: {r.aux.count} decoded, "
                       f"{r.aux.rejected} rejected, {age}. {r.aux.status}. "
                       f"GPU updates {getattr(r.aux,'gpu_updates',0)}, draws {getattr(r.aux,'gpu_draws',0)}, "
                       f"automatic OSD rejoins {getattr(r.aux,'restarts',0)}, "
                       f"session inputs {getattr(r.aux,'inputs',0)}, IDRs {getattr(r.aux,'idrs',0)}, "
                       f"OSD comparisons {getattr(r.aux,'comparisons',0)}, "
                       f"best match streak {getattr(r.aux,'best_match',0)}, "
                       f"unverified OSD publications {getattr(r.aux,'previews',0)}, "
                       f"preview draws {getattr(r.aux,'preview_draws',0)}, "
                       f"on flagged native {getattr(r.aux,'flagged_draws',0)}")
        for link in (r.radio, r.aux.link if r.aux else None):
            if link:
                row.extend((link.packets, link.units.lost, link.units.recovered,
                            link.units.duplicates, link.invalid))
            else:
                row.extend((0, 0, 0, 0, 0))
        row.append(r.aux.session if r.aux else 0)
        self.put("seconds", [round(x, 3) for x in row])
        try:
            for handle in self.files.values():
                handle.flush()
        except OSError as exc:
            self.failed(exc)

    def collect(self):
        try:
            path = self.jobs.pop(0).result()
            print("Log saved", path.relative_to(HOME), flush=True)
            self.notice = "Log saved in " + str(self.root.relative_to(HOME))
        except Exception as exc:
            self.notice = "Could not package log / Check the CSV files in logs"
            print(self.notice, exc, flush=True)

    def finish(self, r):
        if not self.active:
            return
        self.event(
            f"GPU results: {self.count - self.base[0]} submissions accepted, {self.skips - self.base[1]} skipped"
        )
        self.event("Logging off")
        if not self.active:
            return
        folder = self.folder
        error = self.shut_files()
        if error:
            self.failed(error)
            return
        if self.pool is None:
            self.pool = ThreadPoolExecutor(
                max_workers=1, thread_name_prefix="Close log"
            )
        self.jobs.append(self.pool.submit(archive, folder))

    def close(self, r):
        self.update(r)
        self.finish(r)
        if self.pool:
            self.pool.shutdown(wait=True)
        while self.jobs:
            self.collect()
