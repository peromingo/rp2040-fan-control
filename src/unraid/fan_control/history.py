"""Short-lived samples for the WebUI, independent of the thermal loop."""

from collections import deque
import math
import secrets


INTERVAL_SECONDS = 30
RETENTION_SECONDS = 24 * 60 * 60
MAX_SAMPLES = RETENTION_SECONDS // INTERVAL_SECONDS


def _reading(value, minimum, maximum):
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        return None
    return round(value, 1)


class FanHistory:
    def __init__(self):
        self.session = secrets.token_hex(8)
        self.samples = deque(maxlen=MAX_SAMPLES)
        self.next_sample = None

    def record(self, timestamp, monotonic_now, fans, transmitted):
        """Return a snapshot on a sampling turn; skip missed slots."""
        deadline = self.next_sample if self.next_sample is not None else monotonic_now
        if monotonic_now < deadline or not math.isfinite(timestamp):
            return None
        periods = int((monotonic_now - deadline) // INTERVAL_SECONDS) + 1
        self.next_sample = deadline + periods * INTERVAL_SECONDS
        timestamp = int(timestamp)
        if self.samples and timestamp <= self.samples[-1][0]:
            # Start a new time series if the wall clock moved backwards.
            self.samples.clear()
        while self.samples and self.samples[0][0] <= timestamp - RETENTION_SECONDS:
            self.samples.popleft()

        values = [timestamp]
        for key in ("fan1", "fan2"):
            fan = fans[key]
            values.extend((
                _reading(fan["temperature_c"], -100, 200),
                _reading(fan["command_percent"], 0, 100) if transmitted else None,
                _reading(fan["target_percent"], 0, 100),
            ))
        self.samples.append(values)
        return {
            "schema_version": 1,
            "session": self.session,
            "interval_seconds": INTERVAL_SECONDS,
            "samples": list(self.samples),
        }
