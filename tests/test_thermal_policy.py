"""Offline scenarios using the experimental policy and the v0.8.2 controller."""
import unittest

from fan_control.fan_controller import FanController
from tools.thermal_policy import (
    DiskObservation, PowerObservation, Reading, assess_disk, assess_group,
)


A = ("EXAMPLE_DISK_A", "EXAMPLE-A")
B = ("EXAMPLE_DISK_B", "EXAMPLE-B")
C = ("EXAMPLE_DISK_C", "EXAMPLE-C")
D = ("EXAMPLE_DISK_D", "EXAMPLE-D")
FAN1 = {A, B, C}
FAN2 = {D}
NOW = 100.0


def disk(temp=None, *, now=NOW, age=0, power="ACTIVE", power_age=0, present=True):
    return DiskObservation(
        present,
        Reading(temp, now - age) if temp is not None else None,
        PowerObservation(power, now - power_age) if power else None,
    )


def controller():
    # Curve and limits used by the published v0.8.2 daemon.
    return FanController(
        [(30, 30), (32, 32), (35, 35), (38, 40), (40, 45), (42, 50),
         (44, 60), (46, 75), (48, 90), (50, 100)],
        55, 50, 40, 15, 10, 5,
    )


def cycle(assessment, current, previous_target, mode="AUTO"):
    fan = controller()
    temperature = assessment.temperature_c
    raw = fan.mode_temperature_to_fan(temperature, mode)
    # At a SMART poll the daemon updates the previous group temperature.
    target = fan.intelligent_target(raw, temperature, temperature)
    target = fan.hysteresis_target(previous_target, target, temperature)
    return target, fan.smooth_control_output(current, target, temperature)


class ThermalPolicyTests(unittest.TestCase):
    def test_valid_temperature_has_priority_over_conflicting_power_state(self):
        for state in ("STBY", "ACTIVE", "UNKNOWN", None):
            with self.subTest(state=state):
                result = assess_disk(disk(38, power=state), NOW)
                self.assertEqual((result.state, result.temperature_c), ("valid", 38))

    def test_standby_is_informational_when_another_source_is_valid(self):
        result = assess_group(FAN1, {A: disk(power="STBY"), B: disk(35), C: disk(34)}, now=NOW)
        self.assertEqual(result.disks[A].state, "standby")
        self.assertEqual(result.temperature_c, 35)
        self.assertEqual(result.warnings, ())
        self.assertEqual(cycle(result, 38, 38), (38, 38))

    def test_active_without_temperature_warns_and_other_disk_regulates(self):
        result = assess_group({A, B}, {A: disk(), B: disk(35)}, now=NOW)
        self.assertEqual(result.disks[A].state, "active_no_temperature")
        self.assertEqual(len(result.warnings), 1)
        self.assertEqual(cycle(result, 38, 38), (38, 38))

    def test_unknown_power_state_cannot_suppress_warning(self):
        result = assess_group({A, B}, {A: disk(power="UNKNOWN"), B: disk(35)}, now=NOW)
        self.assertEqual(result.disks[A].state, "unknown_no_temperature")
        self.assertEqual(len(result.warnings), 1)

    def test_old_standby_evidence_expires_at_30_seconds(self):
        self.assertEqual(assess_disk(disk(power="STBY", power_age=29.99), NOW).state, "standby")
        self.assertEqual(assess_disk(disk(power="STBY", power_age=30), NOW).state, "unknown_no_temperature")

    def test_old_active_evidence_expires(self):
        self.assertEqual(assess_disk(disk(power_age=30), NOW).state, "unknown_no_temperature")

    def test_temperature_freshness_boundary(self):
        self.assertEqual(assess_disk(disk(44, age=29.99), NOW).temperature_c, 44)
        result = assess_disk(disk(44, age=30), NOW)
        self.assertEqual((result.state, result.temperature_c), ("stale", None))

    def test_stale_sample_in_standby_remains_excluded_and_identified(self):
        result = assess_disk(disk(49, age=30, power="STBY"), NOW)
        self.assertEqual((result.state, result.reading_state, result.temperature_c), ("standby", "stale", None))

    def test_stale_hot_reading_is_not_a_current_temperature(self):
        result = assess_group({A, B}, {A: disk(48, age=30), B: disk(35)}, now=NOW)
        self.assertEqual(result.temperature_c, 35)
        self.assertEqual(result.disks[A].state, "stale")
        self.assertEqual(len(result.warnings), 1)

    def test_absence_overrides_recent_reading_and_standby(self):
        result = assess_group({A, B}, {A: disk(38, present=False, power="STBY"), B: disk(35)}, now=NOW)
        self.assertEqual(result.disks[A].state, "absent")
        self.assertEqual(result.temperature_c, 35)
        self.assertEqual(len(result.warnings), 1)

    def test_missing_inventory_distinguished_from_confirmed_absence(self):
        for observation in (None, disk(38, present=None, power="STBY")):
            with self.subTest(observation=observation):
                self.assertEqual(assess_disk(observation, NOW).state, "unverified")

    def test_invalid_values_cannot_count_as_temperatures(self):
        for value in (0, -127, -21, 101, 10**400, float("nan"), float("inf"), True, "38"):
            with self.subTest(value=value):
                result = assess_disk(disk(value, power="STBY"), NOW)
                self.assertEqual((result.state, result.temperature_c), ("invalid", None))

    def test_future_or_invalid_timestamp_is_not_fresh(self):
        for stamp in (NOW + 1, -(10**400), 10**400, float("nan"), float("inf"), True, None):
            with self.subTest(stamp=stamp):
                result = assess_disk(DiskObservation(True, Reading(38, stamp), PowerObservation("STBY", stamp)), NOW)
                self.assertEqual((result.state, result.temperature_c), ("stale", None))

    def test_cpu_ignored_when_not_selected(self):
        result = assess_group({A}, {A: disk(power="STBY")}, now=NOW, cpu_reading=Reading(38, NOW))
        self.assertIsNone(result.temperature_c)
        self.assertIsNone(result.cpu)
        self.assertEqual(cycle(result, 30, 30), (100, 100))

    def test_cpu_keeps_group_regulating_during_disk_standby(self):
        result = assess_group({A}, {A: disk(power="STBY")}, now=NOW, use_cpu=True, cpu_reading=Reading(40, NOW))
        self.assertEqual(result.temperature_c, 40)
        self.assertFalse(result.warnings)
        self.assertEqual(cycle(result, 45, 45), (45, 45))

    def test_cpu_uses_same_freshness_and_does_not_discard_valid_hdd(self):
        result = assess_group({A}, {A: disk(34)}, now=NOW, use_cpu=True, cpu_reading=Reading(50, NOW - 30))
        self.assertEqual((result.temperature_c, result.cpu.state), (34, "stale"))
        self.assertEqual(len(result.warnings), 1)

    def test_cpu_only_group_and_loss(self):
        ok = assess_group(set(), {}, now=NOW, use_cpu=True, cpu_reading=Reading(40, NOW))
        lost = assess_group(set(), {}, now=NOW, use_cpu=True)
        self.assertEqual(cycle(ok, 45, 45), (45, 45))
        self.assertEqual(cycle(lost, 45, 45), (100, 100))

    def test_all_standby_without_valid_temperature_commands_100(self):
        result = assess_group(FAN1, {identity: disk(power="STBY") for identity in FAN1}, now=NOW)
        self.assertIsNone(result.temperature_c)
        self.assertEqual(len(result.warnings), 1)
        for mode in ("AUTO", "SILENT", "TURBO"):
            with self.subTest(mode=mode):
                self.assertEqual(cycle(result, 30, 30, mode), (100, 100))

    def test_total_loss_only_affects_its_own_fan_and_restoration_ramps_down(self):
        samples = {A: disk(present=False), B: disk(), C: disk(39, age=30), D: disk(33)}
        first = assess_group(FAN1, samples, now=NOW)
        second = assess_group(FAN2, samples, now=NOW)
        self.assertEqual(cycle(first, 38, 38), (100, 100))
        self.assertEqual(cycle(second, 33, 33), (33, 33))
        self.assertEqual(len(first.warnings), 4)
        self.assertFalse(second.warnings)
        restored = assess_group(FAN1, {A: disk(38), B: disk(35), C: disk(34)}, now=NOW)
        self.assertFalse(restored.warnings)
        commands = []
        target, current = 100, 100
        for _ in range(6):
            target, current = cycle(restored, current, target)
            commands.append(current)
        self.assertEqual(commands, [90, 80, 70, 60, 50, 40])
        self.assertEqual(target, 40)

    def test_overtemperature_bypasses_ramp_even_in_silent(self):
        result = assess_group({A, B}, {A: disk(55, power="STBY"), B: disk()}, now=NOW)
        self.assertEqual(cycle(result, 30, 30, "SILENT"), (100, 100))

    def test_unselected_disks_cannot_supply_a_temperature(self):
        result = assess_group({A}, {A: disk(), D: disk(38)}, now=NOW)
        self.assertEqual(cycle(result, 38, 38), (100, 100))

    def test_three_st1000nx_like_cycles_keep_fan1_regulating(self):
        target, current = 38, 38
        for index, standby_seconds in enumerate((525, 775, 185)):
            start = NOW + 1000 * index
            for elapsed in range(0, standby_seconds + 20, 5):
                now = start + elapsed
                if elapsed < 15:
                    sample = disk(38, now=now, age=elapsed, power="STBY")
                elif elapsed >= standby_seconds + 5:
                    sample = disk(38, now=now)
                elif elapsed < standby_seconds:
                    sample = disk(power="STBY", now=now)
                else:
                    sample = disk(now=now)
                result = assess_group(FAN1, {A: sample, B: disk(35, now=now), C: disk(34, now=now)}, now=now)
                target, current = cycle(result, current, target)
                self.assertEqual((target, current), (38, 38))
                if sample.temperature is None and sample.power.state == "STBY":
                    self.assertFalse(result.warnings)
                if sample.temperature is None and sample.power.state == "ACTIVE":
                    self.assertEqual(len(result.warnings), 1)
                if sample.temperature is not None:
                    self.assertFalse(result.warnings)


if __name__ == "__main__":
    unittest.main()
