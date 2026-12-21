"""Thermal source policy for the daemon and offline simulations.

The caller supplies observations identified by disk model and serial. This
module performs no reads or writes to disks, the daemon, or the serial port.
"""

from dataclasses import dataclass
from math import isfinite

MAX_READING_AGE = 30
MAX_POWER_AGE = 30


@dataclass(frozen=True)
class Reading:
    value: int | float
    observed_at: float


@dataclass(frozen=True)
class PowerObservation:
    # Only use STBY or ACTIVE when the acquisition layer has reliable evidence.
    state: str
    observed_at: float


@dataclass(frozen=True)
class DiskObservation:
    present: bool | None
    temperature: Reading | None = None
    power: PowerObservation | None = None


@dataclass(frozen=True)
class SourceAssessment:
    state: str
    reading_state: str
    temperature_c: int | float | None = None


@dataclass(frozen=True)
class GroupAssessment:
    temperature_c: int | float | None
    disks: dict[tuple[str, str], SourceAssessment]
    cpu: SourceAssessment | None
    warnings: tuple[str, ...]


def _finite_number(value):
    return type(value) is int or (type(value) is float and isfinite(value))


def _fresh(observed_at, now, max_age):
    return (
        _finite_number(observed_at) and _finite_number(now)
        and now - max_age < observed_at <= now
    )


def _reading_state(reading, now, upper_limit):
    if reading is None:
        return "missing"
    if not _fresh(reading.observed_at, now, MAX_READING_AGE):
        return "stale"
    value = reading.value
    # Zero is a possible acquisition sentinel in the existing configuration.
    if not _finite_number(value) or value == 0 or not -20 <= value <= upper_limit:
        return "invalid"
    return "valid"


def assess_disk(observation, now):
    if observation is None:
        return SourceAssessment("unverified", "missing")
    reading_state = _reading_state(observation.temperature, now, 100)
    if observation.present is False:
        return SourceAssessment("absent", reading_state)
    if observation.present is not True:
        return SourceAssessment("unverified", reading_state)
    if reading_state == "valid":
        return SourceAssessment("valid", reading_state, observation.temperature.value)
    if reading_state == "invalid":
        return SourceAssessment("invalid", reading_state)

    power = observation.power
    power_state = "UNKNOWN"
    if power is not None and _fresh(power.observed_at, now, MAX_POWER_AGE):
        power_state = power.state
    if power_state == "STBY":
        return SourceAssessment("standby", reading_state)
    if reading_state == "stale":
        return SourceAssessment("stale", reading_state)
    if power_state == "ACTIVE":
        return SourceAssessment("active_no_temperature", reading_state)
    return SourceAssessment("unknown_no_temperature", reading_state)


WARNING_MESSAGES = {
    "absent": "HDD configurado ausente",
    "unverified": "Presencia del HDD sin verificar",
    "invalid": "HDD con temperatura SMART inválida",
    "stale": "HDD con lectura SMART caducada",
    "active_no_temperature": "HDD activo sin temperatura SMART válida",
    "unknown_no_temperature": "HDD sin temperatura SMART y estado de reposo sin confirmar",
}


def assess_cpu(reading, now):
    state = _reading_state(reading, now, 120)
    return SourceAssessment(state, state, reading.value if state == "valid" else None)


def assess_group(group, observations, *, now, use_cpu=False, cpu_reading=None):
    """Use only fresh readings, preserving independent fan-group protection."""
    disks = {
        identity: assess_disk(observations.get(identity), now)
        for identity in sorted(group)
    }
    warnings = []
    temperatures = []
    for (model, serial), source in disks.items():
        if source.temperature_c is not None:
            temperatures.append(source.temperature_c)
        if source.state in WARNING_MESSAGES:
            warnings.append(f"{WARNING_MESSAGES[source.state]}: {model} ({serial})")

    cpu = None
    if use_cpu:
        cpu = assess_cpu(cpu_reading, now)
        if cpu.temperature_c is not None:
            temperatures.append(cpu.temperature_c)
        else:
            warnings.append("CPU configurada sin lectura térmica válida")

    temperature = max(temperatures) if temperatures else None
    if temperature is None:
        warnings.append("Sin fuentes térmicas válidas; ventilación al 100 %")
    return GroupAssessment(temperature, disks, cpu, tuple(warnings))
