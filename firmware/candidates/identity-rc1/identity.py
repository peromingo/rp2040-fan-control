"""Optional identity query; inlined into a private main.py by the offline builder.

No device access at import time. No ACK, PWM, watchdog or reset operations.
"""


class RP2040IdentityQuery:
    VERSION = "0.1.0-identity-rc1"
    QUERY = "?IDENTITY"
    MIN_INTERVAL_MS = 1000

    def __init__(self, stream, clock, select, implementation):
        self.stream = stream
        self.clock = clock
        self.select = select
        self.last_attempt = None
        self.poller = None
        try:
            runtime = ".".join(str(n) for n in implementation.version[:3])
            self.line = ("!IDENTITY|rp2040-fan-control|fw=" + self.VERSION
                         + "|proto=1|mp=" + runtime + "|caps=identity\n")
            if len(self.line) > 128 or not all(32 <= ord(c) <= 126 for c in self.line[:-1]):
                return
            self.poller = select.poll()
            self.poller.register(stream, select.POLLOUT)
        except Exception:
            self.poller = None

    def handle(self, command, now):
        """Consume only the exact query; send at most one bounded reply per second.

        A consumed query is never a valid thermal-control packet. A poll/write
        error disables this optional response and does not escape into control.
        Native stream writes may still block; POLLOUT is not a hard deadline.
        """
        if command != self.QUERY:
            return False
        if self.poller is None:
            return True
        if (self.last_attempt is not None
                and self.clock.ticks_diff(now, self.last_attempt) < self.MIN_INTERVAL_MS):
            return True
        self.last_attempt = now
        try:
            events = self.poller.poll(0)
            errors = self.select.POLLERR | self.select.POLLHUP
            if any(event[1] & errors for event in events):
                self._disable()
                return True
            if any(event[1] & self.select.POLLOUT for event in events):
                written = self.stream.write(self.line)
                if written != len(self.line):
                    self._disable()
        except Exception:
            self._disable()
        return True

    def _disable(self):
        try:
            self.poller.unregister(self.stream)
        except Exception:
            pass
        self.poller = None
