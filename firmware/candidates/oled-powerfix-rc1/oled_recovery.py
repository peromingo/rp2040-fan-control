"""OLED-only recovery and bounded incremental drawing. No PWM, SATA or reset MCU.

Pure adapter: buffer, I2C factory, OLED-reset object and clock are injected.
A successful I2C write confirms ACKs, not that physical pixels look correct.
"""


class OLEDRecovery:
    VERSION = "0.1.1-oled-recovery-rc2"
    ADDRESS = 0x3c
    CHUNK_BYTES = 32
    MAX_ATTEMPTS = 3
    RETRY_MS = 30000
    RESET_LOW_MS = 100
    RESET_HIGH_MS = 100
    MIN_TURN_MS = 5
    MANUAL_INTERVAL_MS = 5000
    INIT = (0xAE, 0xD5, 0x80, 0xA8, 0x1F, 0xD3, 0x00, 0x40,
            0x8D, 0x14, 0x20, 0x00, 0xA1, 0xC8, 0xDA, 0x02,
            0x81, 0xCF, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6)
    WINDOW = (0x21, 0, 127, 0x22, 0, 3)

    def __init__(self, buffer, bus_factory, reset, clock):
        if not isinstance(buffer, bytearray) or len(buffer) != 512:
            raise ValueError("OLED requires a 128x32 buffer")
        self.buffer = buffer
        self.factory = bus_factory
        self.reset = reset
        self.clock = clock
        self.bus = None
        self.available = False
        self.stage = "backoff"
        self.attempts = 0
        self.failures = 0
        self.initializations = 0
        self.frames_sent = 0
        self.last_error = None
        self.since = clock.ticks_ms()
        self.retry_delay = 0
        self.last_turn = None
        self.last_manual = None
        self.manual = False
        self.previous_on = None
        self.powered = None
        self.pending = None
        self.tx = None
        self.offset = 0
        self.window_index = 0
        self.init_index = 0

    def show(self):
        # The newest frame replaces a pending one; no unbounded output queue.
        try:
            self.pending = bytes(self.buffer)
        except Exception as error:
            self._fault(error, self.clock.ticks_ms())

    def clear(self):
        for index in range(len(self.buffer)):
            self.buffer[index] = 0
        self.show()

    def request_recovery(self, now):
        """Owner-loop API only; True means queued, not physically recovered.

        May reconfigure a healthy but visually incorrect display. Does not
        change the requested display-on flag and does not execute bus IO here.
        No serial command or plugin endpoint is exposed by this candidate.
        """
        if self.stage in ("reset-low", "reset-high", "init"):
            return False
        if (self.last_manual is not None
                and self.clock.ticks_diff(now, self.last_manual) < self.MANUAL_INTERVAL_MS):
            return False
        self.last_manual = now
        self.manual = True
        self.available = False
        self.attempts = 0
        self.stage = "backoff"
        self.since = now
        self.retry_delay = 0
        self.tx = None
        return True

    def _command(self, value):
        if self.bus.writeto(self.ADDRESS, bytes((0x00, value))) != 2:
            raise OSError("Short OLED command")

    def _fault(self, error, now):
        self.available = False
        self.failures += 1
        try:
            self.last_error = repr(error)[:96]
        except Exception:
            self.last_error = "OLED error"
        self.stage = "disabled" if self.attempts >= self.MAX_ATTEMPTS else "backoff"
        self.since = now
        self.retry_delay = self.RETRY_MS
        self.bus = None
        self.tx = None

    def service(self, now, display_on):
        """One state transition or one small I2C transfer per loop turn.

        No sleep, fan order, control-frame timestamp or SATA operation. The bus
        factory sets a short SCL timeout, but native calls are not preemptible;
        this is not a guaranteed wall-clock deadline or total-hang watchdog.
        """
        if self.last_turn is not None and self.clock.ticks_diff(now, self.last_turn) < self.MIN_TURN_MS:
            return
        self.last_turn = now
        wanted = bool(display_on)
        # Explicit screen-off/on is also a manual recovery opportunity.
        if self.previous_on is False and wanted and self.stage == "disabled":
            self.request_recovery(now)
        self.previous_on = wanted
        try:
            if self.stage == "disabled":
                return
            if self.stage == "backoff":
                if not wanted and not self.manual:
                    return
                if self.clock.ticks_diff(now, self.since) < self.retry_delay:
                    return
                if self.attempts >= self.MAX_ATTEMPTS:
                    self.stage = "disabled"
                    return
                self.attempts += 1
                self.bus = self.factory()
                if self.reset is not None:
                    self.reset.value(0)
                    self.stage = "reset-low"
                else:
                    self.stage = "init"
                self.init_index = 0
                self.since = now
                return
            if self.stage == "reset-low":
                if self.clock.ticks_diff(now, self.since) >= self.RESET_LOW_MS:
                    self.reset.value(1)
                    self.stage = "reset-high"
                    self.since = now
                return
            if self.stage == "reset-high":
                if self.clock.ticks_diff(now, self.since) >= self.RESET_HIGH_MS:
                    self.stage = "init"
                return
            if self.stage == "init":
                if self.init_index < len(self.INIT):
                    self._command(self.INIT[self.init_index])
                    self.init_index += 1
                else:
                    self._command(0xAF if wanted else 0xAE)
                    self.powered = wanted
                    self.available = True
                    self.stage = "ready"
                    self.initializations += 1
                    self.attempts = 0
                    self.manual = False
                    self.last_error = None
                    self.tx = None
                    self.pending = bytes(self.buffer)
                return
            if self.stage == "ready":
                if self.powered != wanted:
                    self._command(0xAF if wanted else 0xAE)
                    self.powered = wanted
                    # Discard the suspended frame: after power changes restart
                    # with a complete address window and a current snapshot.
                    self.tx = None
                    self.pending = bytes(self.buffer)
                    self.offset = 0
                    self.window_index = 0
                    return
                if not wanted:
                    return
                if self.tx is None:
                    if self.pending is None:
                        return
                    self.tx = self.pending
                    self.pending = None
                    self.offset = 0
                    self.window_index = 0
                if self.window_index < len(self.WINDOW):
                    # 0x21/0x22 each consume two parameter bytes. Do not let
                    # AE/AF be inserted where the controller expects a parameter.
                    data = bytes((0x00,) + self.WINDOW)
                    if self.bus.writeto(self.ADDRESS, data) != len(data):
                        raise OSError("Short OLED address window")
                    self.window_index = len(self.WINDOW)
                elif self.offset < len(self.tx):
                    data = b"\x40" + self.tx[self.offset:self.offset + self.CHUNK_BYTES]
                    if self.bus.writeto(self.ADDRESS, data) != len(data):
                        raise OSError("Short OLED frame")
                    self.offset += len(data) - 1
                else:
                    self.frames_sent += 1
                    self.tx = None
        except Exception as error:
            self._fault(error, now)

    def status(self):
        return {"version": self.VERSION, "stage": self.stage,
                "available": self.available, "attempts": self.attempts,
                "failures": self.failures, "initializations": self.initializations,
                "frames_sent": self.frames_sent, "last_error": self.last_error}
