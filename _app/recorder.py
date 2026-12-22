"""Diagnostic video only. Copy compressed video on a bounded background queue.

The low-delay stream has no camera PTS. Use the first-slice arrival time
as a local presentation timestamp. This path assumes decode order equals
display order (no B-frame reordering), as for the supplied live stream.
"""

from collections import deque
from datetime import datetime
from fractions import Fraction
from io import BytesIO
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Condition, Thread

import av

from paths import FILE_PREFIX

MS = Fraction(1, 1000)
MAX_BYTES = 32 * 1024 * 1024
MAX_FRAMES = 256
_WRITE_ERRORS = (
    OSError,
    av.FFmpegError,
    ValueError,
    TypeError,
    RuntimeError,
    OverflowError,
    MemoryError,
    EOFError,
)


def _template(au):
    """Read the stream parameters once, without decoding any pictures."""
    params = {7, 8} if au.codec == "h264" else {32, 33, 34}
    data = au.data if params.issubset(au.nal_types) else au.headers + au.data
    return av.open(
        BytesIO(data), format=au.codec, options={"skip_frame": "all", "threads": "1"}
    )


class _Clip:
    """Owned exclusively by the disk worker."""

    def __init__(self, folder, au, messages):
        self.messages = messages
        self.file = self.mux = self.pending = None
        self.header = au.headers
        self.first = au.first_vcl_ns
        self.pts = -1
        self.duration = 10
        self.key = False
        self.frames = 0
        folder.mkdir(parents=True, exist_ok=True)
        base = folder / (FILE_PREFIX + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        try:
            source = _template(au)
            video = source.streams.video[0]
            if not video.width or not video.height:
                source.close()
                raise ValueError("Video dimensions unavailable")
        except (av.FFmpegError, ValueError, IndexError):
            # Preserve the original bytes even if the container cannot be built.
            self.path = base.with_suffix("." + au.codec)
            self.file = self.path.open("xb")
            try:
                self.file.write(au.headers)
            except Exception:
                self.file.close()
                raise
            messages.put(
                "Recording elementary video without timing. Could not read the video format."
            )
        else:
            self.path = base.with_suffix(".mkv")
            with source:
                self.file = self.path.open("xb")
                try:
                    self.mux = av.open(
                        self.file,
                        "w",
                        format="matroska",
                        container_options={
                            "cluster_time_limit": "500",
                            "flush_packets": "1",
                        },
                    )
                    # opaque=True reuses the source codec. No encoder is created.
                    self.stream = self.mux.add_stream_from_template(video, opaque=True)
                    self.stream.time_base = MS
                    self.stream.codec_context.thread_count = 1
                    self.stream.codec_context.extradata = au.headers
                    self.mux.start_encoding()
                except Exception:
                    self.close(failed=True)
                    raise
        messages.put("Recording " + self.path.name)
        if not au.key:
            messages.put(
                "Recording before a keyframe. Playback may start late or be blank."
            )

    def write(self, au):
        if self.mux:
            # Coalesced TCP arrivals can share a timestamp. Keep DTS increasing.
            pts = max(
                self.pts + 1, (au.first_vcl_ns - self.first + 500_000) // 1_000_000
            )
            if self.pending is not None:
                self.duration = pts - self.pts
                self.pending.duration = self.duration
                self.mux.mux(self.pending)
            self.pts = pts
            packet = av.Packet(au.data)
            packet.stream = self.stream
            packet.time_base = MS
            packet.pts = packet.dts = pts
            packet.is_keyframe = au.key
            self.pending = packet
        else:
            self.file.write(au.data)
        if au.key and not self.key:
            self.key = True
            if self.frames:
                self.messages.put("Recording received its first keyframe.")
        self.frames += 1

    def close(self, failed=False):
        if not self.file:
            return
        handle, self.file = self.file, None
        try:
            if self.mux:
                try:
                    if not failed and self.pending is not None:
                        self.pending.duration = self.duration
                        self.mux.mux(self.pending)
                finally:
                    self.mux.close()
        finally:
            handle.close()
        if not failed:
            self.messages.put(f"Saved {self.path.name} ({self.frames} frames).")
            if not self.key:
                self.messages.put(
                    "No keyframe recorded. Some players may show no picture."
                )


class Recorder:
    """A toggle starts a request. No folder or file exists until video arrives."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._cv = Condition()
        self._items = deque()
        self._messages = SimpleQueue()
        self._closed = False
        self._current = self._session = None
        self._sequence = self._bytes = self._count = 0
        self._worker = None

    @property
    def active(self):
        with self._cv:
            return self._current is not None

    def drain(self):
        messages = []
        while True:
            try:
                messages.append(self._messages.get_nowait())
            except Empty:
                return messages

    def toggle(self):
        with self._cv:
            if self._closed:
                return False
            if self._current is not None:
                self._stop()
                return False
            if self._worker is None:
                self._worker = Thread(
                    target=self._run, daemon=True, name="Video recorder"
                )
                self._worker.start()
            self._sequence += 1
            self._current = self._sequence
            self._session = None
            self._messages.put("Recording requested. Waiting for video headers.")
            return True

    def _stop(self):
        if self._current is not None:
            if self._session is not None:
                self._items.append((self._current, None))
                self._cv.notify()
            else:
                self._messages.put(
                    "Recording stopped before any complete video arrived."
                )
            self._current = self._session = None

    def stop(self):
        with self._cv:
            self._stop()

    def feed(self, au, session: int):
        """Source thread. Only queue immutable compressed data, never wait for disk."""
        with self._cv:
            if self._current is None or not au.headers:
                return
            size = len(au.data)
            if self._count >= MAX_FRAMES or size + self._bytes > MAX_BYTES:
                self._messages.put("Recording stopped. The disk writer fell behind.")
                self._stop()
                return
            if self._session is not None and self._session != session:
                self._stop()
                self._sequence += 1
                self._current = self._sequence
                self._messages.put("Video reconnected. Starting a new recording.")
            self._session = session
            self._items.append((self._current, au))
            self._bytes += size
            self._count += 1
            self._cv.notify()

    def _run(self):
        clip = failed = None
        while True:
            with self._cv:
                while not self._items and not self._closed:
                    self._cv.wait()
                if not self._items:
                    return
                request, au = self._items.popleft()
                if au is not None:
                    self._count -= 1
                    self._bytes -= len(au.data)
            if request == failed:
                continue
            try:
                if clip and (au is None or clip.header != au.headers):
                    clip.close()
                    clip = None
                if au is not None:
                    if not clip:
                        clip = _Clip(self.folder, au, self._messages)
                    clip.write(au)
            except _WRITE_ERRORS as exc:
                failed = request
                self._messages.put(
                    "Recording stopped due to a write error ("
                    + type(exc).__name__
                    + "). Check disk space and folder access."
                )
                with self._cv:
                    if self._current == request:
                        self._session = self._current = None
                if clip:
                    try:
                        clip.close(failed=True)
                    except _WRITE_ERRORS:
                        self._messages.put("Recording file could not be finalized.")
                    clip = None

    def close(self):
        with self._cv:
            self._stop()
            self._closed = True
            self._cv.notify()
        if self._worker is not None:
            self._worker.join(5)
            if self._worker.is_alive():
                self._messages.put(
                    "Recording shutdown timed out. The file may be incomplete."
                )
