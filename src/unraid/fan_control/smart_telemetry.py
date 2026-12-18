"""Per-disk SMART acquisition diagnostics, independent of thermal control."""

from dataclasses import dataclass
import time


@dataclass(frozen=True)
class SmartObservation:
    state: str
    completed_at: float | None = None
    started_at: float | None = None
    temperature_c: int | None = None


class SmartTelemetry:
    """Keep the latest poll and last successful read for configured identities."""

    def __init__(self, identities):
        self.identities = tuple(sorted(identities))
        self.latest = {identity: SmartObservation("pending") for identity in self.identities}
        self.last_valid = {}

    def update(self, observations):
        for identity in self.identities:
            observation = observations.get(identity, SmartObservation("pending"))
            self.latest[identity] = observation
            if observation.state == "valid":
                self.last_valid[identity] = observation

    @staticmethod
    def _age(now, instant):
        if instant is None or instant > now:
            return None
        return now - instant

    def snapshot(self, *, pid, version, history_session, clock=time.monotonic, wall_clock=time.time):
        now = clock()
        disks = []
        for model, serial in self.identities:
            identity = (model, serial)
            current = self.latest[identity]
            previous = self.last_valid.get(identity, SmartObservation("pending"))
            valid_start = current.started_at if current.state == "valid" else None
            duration = (
                current.completed_at - current.started_at
                if current.started_at is not None and current.completed_at is not None
                else None
            )
            disks.append({
                "model": model,
                "serial": serial,
                "state": current.state,
                "temperature_c": current.temperature_c,
                "result_age_seconds": self._age(now, current.completed_at),
                "reading_age_seconds": self._age(now, valid_start),
                "read_duration_seconds": duration,
                "last_valid_temperature_c": previous.temperature_c,
                "last_valid_age_seconds": self._age(now, previous.started_at),
            })
        return {
            "schema_version": 1,
            "daemon_pid": pid,
            "daemon_version": version,
            "history_session": history_session,
            "timestamp": wall_clock(),
            "monotonic_timestamp": now,
            "disks": disks,
        }
