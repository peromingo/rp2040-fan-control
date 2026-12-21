"""Contract and peripheral regressions for safety-rc2; no USB or private source."""
import ast
import hashlib
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fan_control.oled_display import packet_preferences
from test_firmware_safety_candidate import Simulation

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / 'firmware/candidates/safety-rc2/main.py'
PAGES = '#'.join('P%d|LINE2|LINE3' % i for i in range(8))


def normal(first=30, second=40, mode='AUTO', pages=PAGES, alert=None):
    suffix = '' if alert is None else '!ALERT|' + '|'.join(alert)
    return pages + suffix + '!MODE|' + mode + '@%s,%s' % (first, second)


def simulation():
    env = Simulation()
    fw = env.load(CANDIDATE)
    return env, fw


class FirmwareSafetyRC2Tests(unittest.TestCase):
    def setUp(self):
        self.env, self.fw = simulation()

    def send(self, app, line):
        self.env.queue(line + '\n')
        self.env.drain(app)

    def snapshot(self, app):
        return (app.fans.applied, [list(p) for p in app.pages], app.mode,
                app.alert, app.last_valid_ms, app.communication_state)

    def test_previous_candidate_and_historical_reference_are_unchanged(self):
        for path, digest in (
            ('firmware/candidates/safety-rc1/main.py', 'ad1cf59438d1e98bc060227a7d4f0d001156c3ac1f0c6399e83df128665d5a5c'),
            ('firmware/rp2040/main.py', '1ad0cf8ef9a6b996bdc1c07c799d9c9c72f7aff159b1f933c3cb6ffd8a3e314f'),
        ):
            self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), digest)

    def test_exact_startup_literal_from_real_host_is_accepted(self):
        source = ast.parse((ROOT / 'src/unraid/rp2040_fan_control_webui_dev.py').read_text())
        startup = next(n.value for n in ast.walk(source)
                       if isinstance(n, ast.Constant) and isinstance(n.value, str)
                       and n.value.startswith('UNRAID SYSTEM|INICIANDO...|FANS 100#'))
        frame = self.fw.parse_frame(startup.rstrip('\n'))
        self.assertEqual(frame['kind'], 'startup')
        self.assertEqual(frame['fans'], (100, 100))
        self.assertEqual(len(frame['pages']), 4)
        self.assertIsNone(frame['mode'])
        app = self.env.controller()
        self.send(app, normal(mode='TURBO'))
        remaining_pages = app.pages[4:]
        self.send(app, startup.rstrip('\n'))
        self.assertEqual(app.fans.applied, (100, 100))
        self.assertEqual(app.pages[4:], remaining_pages)
        self.assertEqual(app.mode, 'TURBO')

    def test_real_packet_builder_modes_and_alerts_are_compatible_with_selected_pages(self):
        path = ROOT / 'src/unraid/rp2040_fan_control_webui_dev.py'
        fn = next(n for n in ast.parse(path.read_text()).body
                  if isinstance(n, ast.FunctionDef) and n.name == 'build_packet')
        preferences = {
            'schema_version': 1,
            'pages': ['summary', 'ventilation', 'disks'],
            'disks': [{'model': 'MODEL_D', 'serial': 'FIXTURE_D'}],
        }
        fixture = {
            'OLED_DISPLAY': SimpleNamespace(current=lambda: preferences),
            'packet_preferences': packet_preferences,
            'FAN1_DISKS': {('MODEL_A', 'FIXTURE_A'), ('MODEL_B', 'FIXTURE_B')},
            'FAN2_DISKS': {('MODEL_C', 'FIXTURE_C'), ('MODEL_D', 'FIXTURE_D')},
            'FAN1_USE_CPU': True, 'FAN2_USE_CPU': False,
            'group_temperature': lambda *args: 35, 'cpu_temperature': lambda: 42,
            'ram_info': lambda: (8192, 16384, 50), 'primary_ip': lambda: 'example',
            'uptime_text': lambda: 'UP ' + 'X' * 40, 'docker_counts': lambda: (1, 2),
            'unraid_array_info': lambda: 'ARRAY ' + 'X' * 100,
            'system_info': lambda: 'SYS ' + 'X' * 100,
            'disk_text': lambda x: x[0] + 'X' * 100,
            'disk_temperature': lambda x: '35C', 'disk_state': lambda x: 'ACTIVE',
            'fan1_current': 35, 'fan2_current': 40,
        }
        metrics = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == 'collect_display_metrics')
        exec(compile(ast.Module(body=[metrics, fn], type_ignores=[]), str(path), 'exec'), fixture)
        for mode in self.fw.MODES:
            for alert in (None, ('WARNING CPU', 'TEMP 60C', 'CPU HOT!')):
                with self.subTest(mode=mode, alert=alert):
                    packet = normal(35, 40, mode, fixture['build_packet'](), alert)
                    self.assertLessEqual(len(packet), 512)
                    parsed = self.fw.parse_frame(packet)
                    self.assertEqual(parsed['kind'], 'normal')
                    self.assertEqual(parsed['fans'], (35, 40))
                    self.assertEqual(parsed['mode'], mode)
                    self.assertEqual(len(parsed['pages']), 8)
                    self.assertEqual(parsed['pages'][0][0], 'UNRAID SYSTEM 0B')
                    self.assertEqual(parsed['pages'][2][0], 'HDD 1/4 F2')
                    self.assertEqual(parsed['pages'][3][1], 'NO CONFIGURADO')

    def test_maximum_display_fields_and_alert_fit_512_byte_limit(self):
        pages = '#'.join(['|'.join(['X' * 16] * 3)] * 8)
        packet = normal(100, 100, 'SILENT', pages, ('Y' * 16,) * 3)
        self.assertLessEqual(len(packet), self.fw.MAX_FRAME_BYTES)
        parsed = self.fw.parse_frame(packet)
        self.assertEqual(parsed['pages'], [['X' * 16] * 3] * 8)
        self.assertEqual(parsed['alert'], ['Y' * 16] * 3)

    def test_normal_frame_requires_exactly_eight_pages(self):
        for count in range(10):
            if count == 8:
                continue
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.fw.parse_frame(normal(pages='#'.join(['P|A|B'] * count)))

    def test_mode_is_required_once_in_final_metadata_position(self):
        frames = [PAGES + '@20,30', '@20,30', '!MODE|AUTO@20,30',
                  normal(mode='INVALID'), normal(mode='AUTO!MODE|TURBO'),
                  normal(mode=' AUTO'), normal(mode='AUTO '),
                  PAGES + '!MODE|AUTO!ALERT|HOT|CPU|CHECK@20,30']
        for frame in frames:
            with self.subTest(frame=frame), self.assertRaises(ValueError):
                self.fw.parse_frame(frame)

    def test_startup_exception_rejects_changed_body_low_fans_mode_and_alert(self):
        startup = self.fw.STARTUP_BODY
        frames = [startup + '@99,100', startup + '@100,99',
                  startup.replace('FANS 100', 'FANS 99', 1) + '@100,100',
                  startup + '!MODE|AUTO@100,100',
                  startup + '!ALERT|HOT|CPU|CHECK@100,100',
                  startup + '#P|A|B@100,100']
        for frame in frames:
            with self.subTest(frame=frame), self.assertRaises(ValueError):
                self.fw.parse_frame(frame)

    def test_alert_requires_three_nonempty_bounded_fields(self):
        for alert in (('', 'CPU', 'CHECK'), ('HOT', '', 'CHECK'),
                      ('HOT', 'CPU', ''), ('X' * 17, 'CPU', 'CHECK'),
                      ('HOT', 'CPU'), ('HOT', 'CPU', 'CHECK', 'EXTRA'),
                      ('HOT', 'CPU', 'CHECK!ALERT|SECOND|CPU|CHECK')):
            with self.subTest(alert=alert), self.assertRaises(ValueError):
                self.fw.parse_frame(normal(alert=alert))

    def test_page_field_count_and_length_are_rejected_not_truncated(self):
        for replacement in ('P|A', 'P|A|B|EXTRA', 'X' * 17 + '|A|B'):
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                self.fw.parse_frame(normal(pages=PAGES.replace('P7|LINE2|LINE3', replacement)))
        # Empty page fields are allowed by the observed application contract.
        self.assertEqual(self.fw.parse_frame(normal(pages='#'.join(['||'] * 8)))['pages'][0], ['', '', ''])

    def test_percent_tokens_are_ascii_unsigned_one_to_three_digits(self):
        for value in ('', '-1', '+20', ' 20', '20 ', '20.0', '1_0', '0100', '101', '999', '\u0661', '20,30'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.fw.parse_frame(normal(first=value))
        self.assertEqual(self.fw.parse_frame(normal('000', '100'))['fans'], (0, 100))

    def test_invalid_frame_never_changes_outputs_pages_mode_alert_or_timestamp(self):
        app = self.env.controller()
        self.send(app, normal(mode='SILENT', alert=('HOT', 'CPU', 'CHECK')))
        before = self.snapshot(app)
        for line in ('@1,1', normal(pages='P|A|B'), normal(mode='INVALID'),
                     normal(alert=('HOT', '', 'CHECK')), normal(first='101'),
                     normal(pages=PAGES.replace('P7', 'X' * 17))):
            self.env.advance(1)
            self.send(app, line)
            self.assertEqual(self.snapshot(app), before)
        self.assertEqual(app.rejected_frames, 6)

    def test_fan_only_frames_cannot_renew_watchdog(self):
        app = self.env.controller()
        self.send(app, normal(20, 30))
        accepted = app.last_valid_ms
        for _ in range(5):
            self.env.advance(2000)
            self.send(app, '@20,30')
        self.assertEqual(app.last_valid_ms, accepted)
        self.assertEqual(app.communication_state, 'FAIL-SAFE')
        self.assertEqual(app.fans.applied, (100, 100))
        self.send(app, normal(40, 50))
        self.assertEqual(app.fans.applied, (40, 50))
        self.assertEqual(app.communication_state, 'CONNECTED')

    def test_startup_normal_and_reconnect_startup_transitions(self):
        app = self.env.controller()
        self.send(app, self.fw.STARTUP_BODY + '@100,100')
        self.env.advance(100)
        self.send(app, normal(20, 30, 'SILENT'))
        self.assertEqual(app.mode, 'SILENT')
        self.assertEqual(len(app.pages), 8)
        self.env.advance(100)
        self.send(app, self.fw.STARTUP_BODY + '@100,100')
        self.assertEqual(app.fans.applied, (100, 100))
        self.assertEqual(app.mode, 'SILENT')
        self.env.advance(self.fw.COMM_TIMEOUT_MS)
        app.step()
        self.assertEqual(app.communication_state, 'FAIL-SAFE')

    def test_partial_frame_and_multiple_lines_resynchronise(self):
        app = self.env.controller()
        self.send(app, normal(20, 30))
        before = app.last_valid_ms
        self.env.advance(10)
        line = normal(70, 80, 'TURBO')
        self.env.queue(line[:-2]); self.env.drain(app)
        self.assertEqual(app.last_valid_ms, before)
        self.assertEqual(app.fans.applied, (20, 30))
        self.env.queue(line[-2:] + '\r\n@1,1\n' + normal(45, 55) + '\n')
        self.env.drain(app)
        self.assertEqual(app.fans.applied, (45, 55))
        self.assertEqual(app.rejected_frames, 1)

    def test_overflow_and_corruption_discard_only_until_terminator(self):
        for data in (b'X' * 1500, b'\x00bad', b'\x03bad', b'\x09bad', b'\x7fbad', b'\xffbad'):
            with self.subTest(data=data[:8]):
                env, fw = simulation(); app = env.controller()
                env.queue(data)
                while env.pending:
                    app.step()
                    self.assertLessEqual(len(app.receiver.buffer), 512)
                self.assertTrue(app.receiver.discarding)
                env.queue('\r\n' + normal(45, 55) + '\n'); env.drain(app)
                self.assertEqual(app.fans.applied, (45, 55))
                self.assertFalse(app.receiver.discarding)

    def test_line_accumulator_boundary_is_512_ascii_bytes(self):
        receiver = self.fw.FrameReceiver()
        for _ in range(512):
            receiver.push(ord('X'))
        self.assertEqual(len(receiver.push(10)), 512)
        for _ in range(513):
            receiver.push(ord('X'))
        self.assertIsNone(receiver.push(10))
        self.assertEqual(receiver.rejected_lines, 1)

    def test_receive_byte_budget_is_64(self):
        app = self.env.controller(); self.env.queue(b'X' * 1000)
        before = self.env.read_count; app.step()
        self.assertEqual(self.env.read_count - before, 64)
        self.assertTrue(self.env.pending)

    def test_receive_time_budget_prevents_consuming_full_byte_budget(self):
        app = self.env.controller(); self.env.read_cost_ms = 1
        self.env.queue(b'X' * 1000)
        before = self.env.read_count; app.step()
        self.assertEqual(self.env.read_count - before, 4)
        self.assertTrue(self.env.pending)

    def test_empty_read_breaks_without_refreshing_control_state(self):
        app = self.env.controller(); self.env.queue(normal())
        stream = self.env.modules['sys'].stdin.buffer
        with patch.object(stream, 'read', return_value=b'') as read:
            app.step()
        read.assert_called_once_with(1)
        self.assertIsNone(app.last_valid_ms)
        self.assertEqual(app.fans.applied, (100, 100))

    def test_watchdog_deadline_and_wrap_do_not_add_grace_after_valid_frame(self):
        for start in (0, self.env.PERIOD - 1000):
            with self.subTest(start=start):
                env, fw = simulation(); env.ms = start; app = env.controller()
                env.queue(normal(20, 30) + '\n'); env.drain(app)
                env.advance(fw.COMM_TIMEOUT_MS - 1); app.step()
                self.assertEqual(app.fans.applied, (20, 30))
                env.advance(1); app.step()
                self.assertEqual(app.fans.applied, (100, 100))

    def test_no_commands_keeps_maximum_through_startup_grace(self):
        app = self.env.controller()
        self.env.advance(self.fw.STARTUP_GRACE_MS - 1); app.step()
        self.assertEqual(app.communication_state, 'WAITING')
        self.assertEqual(app.fans.applied, (100, 100))
        self.env.advance(1); app.step()
        self.assertEqual(app.communication_state, 'FAIL-SAFE')

    def test_display_init_and_runtime_faults_do_not_disable_control(self):
        for failure, before_init in (('i2c_error', True), ('i2c_error', False), ('framebuffer_error', False)):
            with self.subTest(failure=failure, before_init=before_init):
                env, fw = simulation()
                if before_init:
                    setattr(env, failure, True)
                app = env.controller()
                setattr(env, failure, True)
                env.queue(normal(35, 45) + '\n'); env.drain(app)
                self.assertFalse(app.display.available)
                self.assertEqual(app.fans.applied, (35, 45))
                env.advance(fw.COMM_TIMEOUT_MS); app.step()
                self.assertEqual(app.fans.applied, (100, 100))

    def test_buttons_and_alert_preserve_fan_control_and_hidden_display(self):
        app = self.env.controller(); self.send(app, normal(30, 40))
        def click(duration):
            self.env.pins[5] = 0; app.step(); self.env.advance(duration)
            self.env.pins[5] = 1; app.step()
        click(100); self.env.advance(100); click(100)
        self.assertFalse(app.display_on)
        for _ in range(2):
            self.send(app, normal(alert=('HOT', 'CPU', 'CHECK')))
            self.env.advance(100)
        self.assertTrue(app.display_on)
        self.env.advance(self.fw.THERMAL_ALERT_MS); app.step()
        self.assertFalse(app.display_on)
        before = app.fans.applied
        click(self.fw.LONG_PRESS_MS)
        self.assertEqual(self.env.output.getvalue(), '!MODE|SILENT\n')
        self.assertEqual(app.fans.applied, before)

    def test_zero_maps_to_minimum_and_full_maps_to_exact_pwm(self):
        app = self.env.controller(); self.send(app, normal(0, 100))
        self.assertEqual(app.fans.applied, (10, 100))
        self.assertEqual(self.env.pwms[13].last, int(65535 * 0.1))
        self.assertEqual(self.env.pwms[19].last, 65535)

    def test_partial_pwm_failure_forces_both_safe_without_renewing_timer(self):
        app = self.env.controller(); self.env.low_pwm_error.add(19)
        with self.assertRaises(OSError):
            app.accept_frame(self.fw.parse_frame(normal(20, 30)))
        self.assertEqual(app.fans.applied, (100, 100))
        self.assertTrue(all(p.last == 65535 for p in self.env.pwms.values()))
        self.assertIsNone(app.last_valid_ms)

    def test_fatal_exit_attempts_both_safe_without_reset_or_repeating_sata(self):
        for error in (None, RuntimeError('fault'), MemoryError('fault'), KeyboardInterrupt(), SystemExit()):
            with self.subTest(error=type(error).__name__):
                env, fw = simulation()
                def run(app):
                    app.accept_frame(fw.parse_frame(normal(20, 30)))
                    if error is not None:
                        raise error
                with patch.object(fw.Controller, 'run', run):
                    if error is None:
                        fw.main()
                    else:
                        with self.assertRaises(type(error)):
                            fw.main()
                self.assertEqual(fw.ACTIVE_OUTPUTS.applied, (100, 100))
                self.assertEqual(env.sata_writes(), [('pin', 14, 0), ('pin', 24, 0), ('pin', 14, 1), ('pin', 24, 1)])
                self.assertEqual((env.wdt_calls, env.reset_calls, env.bootloader_calls), (0, 0, 0))
                first_oled = next(i for i, e in enumerate(env.events) if e[0] == 'pin_init' and e[1] == 22)
                self.assertIn(('pwm', 13, 65535), env.events[:first_oled])
                self.assertIn(('pwm', 19, 65535), env.events[:first_oled])

    def test_usb_failures_use_top_level_safe_exit(self):
        for fault in ('read_error', 'poll_error'):
            with self.subTest(fault=fault):
                env, fw = simulation()
                def run(app):
                    app.accept_frame(fw.parse_frame(normal(20, 30)))
                    env.queue(normal(90, 90) + '\n'); setattr(env, fault, True); app.step()
                with patch.object(fw.Controller, 'run', run), self.assertRaises(OSError):
                    fw.main()
                self.assertEqual(fw.ACTIVE_OUTPUTS.applied, (100, 100))


if __name__ == '__main__':
    unittest.main()
