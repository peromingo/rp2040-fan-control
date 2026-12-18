"""Simulate the existing SMART acquisition path and per-disk timestamps."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fan_control import temperature
from fan_control.ipc import RuntimeIPC
from fan_control.smart_telemetry import SmartTelemetry

A = ("EXAMPLE_MODEL_A", "EXAMPLE-A")
B = ("EXAMPLE_MODEL_B", "EXAMPLE-B")
C = ("EXAMPLE_MODEL_C", "EXAMPLE-C")
PATHS = {A: "/dev/sdx", B: "/dev/sdy", C: "/dev/sdz"}
ROOT = Path(__file__).resolve().parents[1]


class Clock:
    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now

    def time(self):
        return 2_000_000_000 + self.now

    def perf_counter(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def by_identity(snapshot):
    return {(d['model'], d['serial']): d for d in snapshot['disks']}


class SmartTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.telemetry = SmartTelemetry({A, B, C})

    def snapshot(self):
        return self.telemetry.snapshot(pid=1234, version='test', history_session='session',
                                       clock=self.clock.monotonic, wall_clock=self.clock.time)

    def poll(self, paths, samples):
        observations = {}
        values = iter(samples)

        def read(device):
            value, seconds = next(values)
            self.clock.advance(seconds)
            return value

        with patch.object(temperature, 'detect_disks', return_value=paths) as detect, \
                patch.object(temperature, 'get_disk_temp', side_effect=read) as smart:
            found, temps = temperature.read_temperatures({A, B, C}, observations=observations,
                                                         clock=self.clock.monotonic)
        detect.assert_called_once_with({A, B, C})
        self.assertEqual([call.args[0] for call in smart.call_args_list], list(paths.values()))
        self.assertEqual(found, paths)
        self.telemetry.update(observations)
        return temps

    def test_initial_state_has_no_invented_or_inherited_readings(self):
        result = self.snapshot()
        self.assertEqual((result['daemon_pid'], result['history_session']), (1234, 'session'))
        for disk in result['disks']:
            self.assertEqual(disk['state'], 'pending')
            self.assertIsNone(disk['reading_age_seconds'])
            self.assertIsNone(disk['last_valid_age_seconds'])

    def test_each_disk_has_its_own_acquisition_age_and_duration(self):
        self.assertEqual(self.poll(PATHS, [(38, 1), (35, 3), (33, 2)]), {A: 38, B: 35, C: 33})
        disks = by_identity(self.snapshot())
        self.assertEqual([disks[d]['reading_age_seconds'] for d in (A, B, C)], [6, 5, 2])
        self.assertEqual([disks[d]['result_age_seconds'] for d in (A, B, C)], [5, 2, 0])
        self.assertEqual([disks[d]['read_duration_seconds'] for d in (A, B, C)], [1, 3, 2])
        self.assertEqual([disks[d]['temperature_c'] for d in (A, B, C)], [38, 35, 33])

    def test_age_increases_across_snapshots_without_resetting_on_status_publication(self):
        self.poll(PATHS, [(38, 1), (35, 1), (33, 1)])
        first = by_identity(self.snapshot())
        self.clock.advance(30)
        second = by_identity(self.snapshot())
        for disk in (A, B, C):
            self.assertEqual(second[disk]['reading_age_seconds'] - first[disk]['reading_age_seconds'], 30)
            self.assertEqual(second[disk]['state'], 'valid')  # acquisition result; diagnostic only

    def test_failed_read_excludes_old_temperature_but_keeps_last_valid_age(self):
        self.poll(PATHS, [(38, 1), (35, 1), (33, 1)])
        self.clock.advance(10)
        temps = self.poll(PATHS, [(None, 5), (35, 1), (33, 1)])
        disk = by_identity(self.snapshot())[A]
        self.assertEqual(temps, {B: 35, C: 33})
        self.assertEqual(disk['state'], 'no_temperature')
        self.assertIsNone(disk['temperature_c'])
        self.assertIsNone(disk['reading_age_seconds'])
        self.assertEqual(disk['last_valid_temperature_c'], 38)
        self.assertEqual(disk['last_valid_age_seconds'], 20)
        self.assertEqual(disk['read_duration_seconds'], 5)

    def test_disk_not_detected_has_no_smart_attempt_and_old_value_is_diagnostic(self):
        self.poll(PATHS, [(38, 1), (35, 1), (33, 1)])
        self.clock.advance(10)
        temps = self.poll({B: PATHS[B], C: PATHS[C]}, [(35, 2), (33, 1)])
        disk = by_identity(self.snapshot())[A]
        self.assertNotIn(A, temps)
        self.assertEqual(disk['state'], 'not_detected')
        self.assertIsNone(disk['read_duration_seconds'])
        self.assertIsNone(disk['temperature_c'])
        self.assertEqual(disk['last_valid_temperature_c'], 38)
        self.assertEqual(disk['result_age_seconds'], 3)

    def test_restoration_updates_only_the_recovered_disk_and_uses_identity(self):
        self.poll(PATHS, [(38, 1), (35, 1), (33, 1)])
        self.poll({B: PATHS[B], C: PATHS[C]}, [(35, 1), (33, 1)])
        relocated = {A: '/dev/sdw', B: PATHS[B], C: PATHS[C]}
        self.poll(relocated, [(36, 1), (35, 2), (33, 1)])
        disk = by_identity(self.snapshot())[A]
        self.assertEqual(disk['state'], 'valid')
        self.assertEqual(disk['last_valid_temperature_c'], 36)
        self.assertEqual(disk['last_valid_age_seconds'], 4)

    def test_invalid_or_empty_poll_has_no_valid_temperatures(self):
        self.assertEqual(self.poll(PATHS, [(-127, 1), (101, 2), (None, 5)]), {})
        self.assertTrue(all(d['state'] == 'no_temperature' for d in self.snapshot()['disks']))
        self.assertEqual(self.poll({}, []), {})
        self.assertTrue(all(d['state'] == 'not_detected' for d in self.snapshot()['disks']))

    def test_observer_preserves_the_published_temperature_range_and_call_count(self):
        # The diagnostic addition preserves legacy parser acceptance, including zero.
        paths = {A: PATHS[A], B: PATHS[B]}
        temps = self.poll(paths, [(0, 1), (100, 1)])
        with patch.object(temperature, 'detect_disks', return_value=paths), \
                patch.object(temperature, 'get_disk_temp', side_effect=[0, 100]) as smart:
            legacy = temperature.read_temperatures({A, B, C})
        self.assertEqual(legacy, (paths, temps))
        self.assertEqual(smart.call_count, 2)

    def test_private_atomic_snapshot_and_failed_write_are_independent(self):
        self.poll(PATHS, [(38, 1), (35, 1), (33, 1)])
        with tempfile.TemporaryDirectory() as work:
            ipc = RuntimeIPC(work)
            self.assertTrue(ipc.publish_status({'daemon': {'state': 'running'}}))
            self.assertTrue(ipc.publish_history({'session': 'session', 'samples': []}))
            self.assertTrue(ipc.publish_smart_telemetry(self.snapshot()))
            self.assertEqual(ipc.smart_telemetry_path.stat().st_mode & 0o777, 0o600)
            previous = json.loads(ipc.smart_telemetry_path.read_text())
            with patch.object(ipc, '_atomic_json', side_effect=OSError('simulated write failure')):
                self.assertFalse(ipc.publish_smart_telemetry(self.snapshot()))
            self.assertEqual(json.loads(ipc.smart_telemetry_path.read_text()), previous)
            self.assertEqual(json.loads(ipc.history_path.read_text())['session'], 'session')
            self.assertTrue(ipc.publish_status({'daemon': {'state': 'running'}}))


class StopSimulation(Exception):
    pass


class DaemonTelemetrySimulation(unittest.TestCase):
    def test_real_daemon_loop_with_fake_peripherals_preserves_control_and_history(self):
        clock = Clock()
        spec = importlib.util.spec_from_file_location('simulated_daemon', ROOT / 'src/unraid/rp2040_fan_control_webui_dev.py')
        daemon = importlib.util.module_from_spec(spec)
        with patch('fan_control.configuration.load_configuration', return_value=({A, B}, {C}, False, False)):
            spec.loader.exec_module(daemon)
        values = iter([38, 35, 33, None, 35, 33, None, None, 33, 38, 35, 33])
        polls = []
        snapshots = []
        statuses = []

        def fake_read(device):
            clock.advance(1)
            return next(values)

        def fake_poll(group, *, observations):
            polls.append(group)
            return temperature.read_temperatures(group, observations=observations, clock=clock.monotonic)

        def fake_sleep(seconds):
            if seconds == daemon.UPDATE_INTERVAL:
                if len(statuses) == 4:
                    raise StopSimulation
                clock.advance(10)
            else:
                clock.advance(seconds)

        clock.sleep = fake_sleep
        serial = Mock(connected=True, fail_safe=False, state='CONNECTED', last_tx_ok=clock.time(),
                      disconnect_count=0, reconnect_count=1)
        serial.read_mode_commands.return_value = []
        serial.send.return_value = True
        serial.oled.result = None
        serial.oled.busy = False
        serial.oled.snapshot.return_value = {'powered': 'ON'}
        serial.identity.snapshot.return_value = {'state': 'available'}

        class RecordingIPC(RuntimeIPC):
            def publish_status(self, status):
                statuses.append(status)
                return super().publish_status(status)

            def publish_smart_telemetry(self, snapshot):
                snapshots.append(snapshot)
                if len(snapshots) == 2:
                    raise OSError('simulated diagnostic failure')
                return super().publish_smart_telemetry(snapshot)

        with tempfile.TemporaryDirectory() as work, \
                patch.multiple(daemon, time=clock, SerialManager=Mock(return_value=serial),
                               setup_logger=Mock(return_value=Mock()), read_disk_states=Mock(),
                               build_packet=Mock(return_value='SIMULATED'), cpu_temperature=Mock(return_value=40),
                               module_read_temperatures=fake_poll,
                               RuntimeIPC=lambda channel='mode': RecordingIPC(work, channel=channel)), \
                patch.object(temperature, 'detect_disks', return_value=PATHS), \
                patch.object(temperature, 'get_disk_temp', side_effect=fake_read) as smart, \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(StopSimulation):
                daemon.main()
            final = json.loads((Path(work) / 'smart-telemetry.json').read_text())
            history = json.loads((Path(work) / 'history.json').read_text())
        self.assertEqual(len(polls), 4)
        self.assertEqual(smart.call_count, 12)
        self.assertEqual(len(snapshots), 4)
        self.assertEqual([s['fans']['fan1']['temperature_c'] for s in statuses], [38, 35, None, 38])
        self.assertEqual(statuses[2]['fans']['fan1']['command_percent'], 100)
        self.assertEqual(statuses[2]['fans']['fan2']['target_percent'], 33)
        self.assertEqual(statuses[3]['fans']['fan1']['command_percent'], 90)
        self.assertEqual(by_identity(snapshots[1])[A]['state'], 'no_temperature')
        self.assertEqual(by_identity(snapshots[2])[A]['last_valid_temperature_c'], 38)
        self.assertEqual(by_identity(final)[A]['temperature_c'], 38)
        self.assertEqual(final['history_session'], history['session'])
        self.assertEqual(len(history['samples']), 2)
        self.assertEqual(serial.send.call_count, 5)  # safe startup plus four control cycles


if __name__ == '__main__':
    unittest.main()
