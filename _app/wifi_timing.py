"""Wi-Fi socket timing for one UDP reader. No extra reads or waits."""

_MS = 1_000_000


class SocketTiming:
    """Use one instance per socket, exclusively on its receiver thread."""

    def __init__(self, reader=None):
        if reader is None:
            from receiver import unread
            reader = unread
        self._unread = reader
        self._empty = self._returned = None
        self._reset()

    def _reset(self):
        self.reads = self.timeouts = 0
        self.max_recv = self.max_outside = 0
        self.empty = self.queued = self.unavailable = 0
        self.peak = -1
        self.bounded = self.max_bound = 0

    def observe(self, before, after, sock):
        """Use perf_counter_ns around recv. Pass None only for socket.timeout."""
        if self._returned is not None:
            self.max_outside = max(self.max_outside, before - self._returned)
        self._returned = after
        self.max_recv = max(self.max_recv, after - before)
        if sock is None:
            self.timeouts += 1
            # Use the start, as the thread may resume long after a timeout.
            self._empty = before
            return

        self.reads += 1
        if self._empty is not None:
            self.bounded += 1
            self.max_bound = max(self.max_bound, after - self._empty)

        # Windows FIONREAD counts all queued bytes. A zero AFTER this read
        # constrains future nonempty datagrams. 'after' precedes the
        # query, so it gives a conservative reference even if preempted.
        try:
            pending = self._unread(sock)
        except (OSError, ValueError, AttributeError):
            pending = -1
        if pending < 0:
            self.unavailable += 1
            self._empty = None
        else:
            self.peak = max(self.peak, pending)
            if pending:
                self.queued += 1
            else:
                self.empty += 1
                self._empty = after

    def summary(self):
        """Report this interval. Carry the last empty and call times forward."""
        peak = f"{self.peak} B" if self.peak >= 0 else "unknown"
        # Round UP. This bounds only time in the socket, not stream age.
        bound = (f"{((self.max_bound + 99_999) // 100_000) / 10:.1f} ms"
                 if self.bounded else "unknown")
        result = (f"UDP {self.reads} reads, {self.timeouts} timeouts, "
                  f"max recv {self.max_recv/_MS:.2f} ms, max outside {self.max_outside/_MS:.2f} ms, "
                  f"peak unread {peak}, {self.empty} empty, {self.queued} queued, "
                  f"{self.unavailable} unavailable, max socket wait bound {bound} "
                  f"for {self.bounded}/{self.reads} reads")
        self._reset()
        return result
