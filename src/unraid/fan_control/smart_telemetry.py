"""Per-disk SMART acquisition records and diagnostic snapshots."""

from dataclasses import dataclass
import time

from .thermal_policy import DiskObservation, Reading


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

    def policy_observations(self):
        """Use only the latest acquisition; unresolved identity is unverified.

        The existing USB power-state evidence is not qualified for suppressing
        thermal warnings. The policy receives no confirmed power observation.
        """
        observations = {}
        for identity, current in self.latest.items():
            present = True if current.state in ("valid", "no_temperature") else None
            reading = (
                Reading(current.temperature_c, current.started_at)
                if current.state == "valid" else None
            )
            observations[identity] = DiskObservation(present, reading)
        return observations

    @staticmethod
    def _age(now, instant):
        if instant is None or instant > now:
            return None
        return now - instant

    def snapshot(self, *, pid, version, history_session, clock=time.monotonic,
                 wall_clock=time.time, decisions=None, evaluated_at=None):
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
            disk = {
                "model": model,
                "serial": serial,
                "state": current.state,
                "temperature_c": current.temperature_c,
                "result_age_seconds": self._age(now, current.completed_at),
                "reading_age_seconds": self._age(now, valid_start),
                "read_duration_seconds": duration,
                "last_valid_temperature_c": previous.temperature_c,
                "last_valid_age_seconds": self._age(now, previous.started_at),
            }
            if decisions is not None:
                decision = decisions[identity]
                disk["policy_state"] = decision.state
                disk["policy_temperature_c"] = decision.temperature_c
            disks.append(disk)
        return {
            "schema_version": 1,
            "daemon_pid": pid,
            "daemon_version": version,
            "history_session": history_session,
            "timestamp": wall_clock(),
            "monotonic_timestamp": now,
            "policy_monotonic_timestamp": evaluated_at,
            "disks": disks,
        }
