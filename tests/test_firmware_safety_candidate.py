"""Execute the separate firmware candidate using fake peripherals, never USB."""
import ast
import hashlib
import importlib.util
import io
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

from fan_control.oled_display import default_preferences, packet_preferences

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / 'firmware/candidates/safety-rc1/main.py'
REFERENCE_SHA = '1ad0cf8ef9a6b996bdc1c07c799d9c9c72f7aff159b1f933c3cb6ffd8a3e314f'


class Simulation:
    PERIOD = 1 << 30

    def __init__(self):
        self.ms = 0
        self.events = []
        self.pins = {}
        self.pwms = {}
        self.text = []
        self.pending = bytearray()
        self.output = io.StringIO()
        self.i2c_error = False
        self.framebuffer_error = False
        self.read_error = False
        self.poll_error = False
        self.write_error = False
        self.low_pwm_error = set()
        self.safe_pwm_error = set()
        self.read_cost_ms = 0
        self.read_count = 0
        self.wdt_calls = 0
        self.reset_calls = 0
        self.bootloader_calls = 0
        env = self

        class Pin:
            OUT, IN, PULL_UP = 1, 0, 2
            def __init__(self, number, mode=None, pull=None):
                self.number = number
                env.pins.setdefault(number, 1 if mode == self.IN else 0)
                env.events.append(('pin_init', number, mode, pull))
            def value(self, value=None):
                if value is None:
                    return env.pins[self.number]
                env.pins[self.number] = value
                env.events.append(('pin', self.number, value))

        class PWM:
            def __init__(self, pin):
                self.pin = pin.number
                self.last = None
                self.frequency = None
                env.pwms[self.pin] = self
            def freq(self, frequency):
                self.frequency = frequency
                env.events.append(('freq', self.pin, frequency))
            def duty_u16(self, value):
                env.events.append(('pwm_attempt', self.pin, value))
                if self.pin in env.low_pwm_error and value < 65535:
                    raise OSError('injected low PWM write failure')
                if self.pin in env.safe_pwm_error and value == 65535:
                    raise OSError('injected safe PWM write failure')
                self.last = value
                env.events.append(('pwm', self.pin, value))

        class I2C:
            def __init__(self, **kwargs):
                env.events.append(('i2c', kwargs))
                if env.i2c_error:
                    raise OSError('injected missing OLED')
            def writeto(self, *args):
                if env.i2c_error:
                    raise OSError('injected OLED write error')
            def writeto_mem(self, *args):
                if env.i2c_error:
                    raise OSError('injected OLED data error')

        class FrameBuffer:
            def __init__(self, *args):
                pass
            def fill(self, value):
                if env.framebuffer_error:
                    raise RuntimeError('injected framebuffer error')
                env.text = []
            def text(self, text, x, y, color):
                if env.framebuffer_error:
                    raise RuntimeError('injected framebuffer error')
                env.text.append((text, x, y, color))

        class Input:
            def read(self, amount):
                env.read_count += 1
                env.advance(env.read_cost_ms)
                if env.read_error:
                    raise OSError('injected USB read failure')
                data = bytes(env.pending[:amount])
                del env.pending[:amount]
                return data

        class Poll:
            def register(self, *args):
                pass
            def poll(self, timeout):
                if env.poll_error:
                    raise OSError('injected poll error')
                return [(0, 1)] if env.pending else []

        def stdout_write(text):
            if env.write_error:
                raise OSError('injected USB output error')
            return env.output.write(text)

        def forbidden_wdt(*args, **kwargs):
            env.wdt_calls += 1
            raise AssertionError('hardware WDT must remain unarmed')

        def forbidden_reset(*args):
            env.reset_calls += 1
            raise AssertionError('firmware must not reset SATA through MCU reset')

        def forbidden_bootloader(*args):
            env.bootloader_calls += 1
            raise AssertionError('firmware must not enter BOOTSEL')

        machine = types.ModuleType('machine')
        machine.Pin, machine.PWM, machine.SoftI2C = Pin, PWM, I2C
        machine.WDT, machine.reset, machine.bootloader = forbidden_wdt, forbidden_reset, forbidden_bootloader
        clock = types.ModuleType('time')
        clock.ticks_ms = lambda: self.ms % self.PERIOD
        clock.ticks_diff = lambda a, b: ((a - b + self.PERIOD // 2) % self.PERIOD) - self.PERIOD // 2
        clock.sleep = self.sleep
        display = types.ModuleType('framebuf')
        display.FrameBuffer, display.MONO_VLSB = FrameBuffer, 0
        serial = types.ModuleType('sys')
        serial.stdin = types.SimpleNamespace(buffer=Input())
        serial.stdout = types.SimpleNamespace(write=stdout_write)
        select = types.ModuleType('uselect')
        select.poll, select.POLLIN = Poll, 1
        self.modules = {'machine': machine, 'time': clock, 'framebuf': display,
                        'sys': serial, 'uselect': select}

    def advance(self, milliseconds):
        self.ms += milliseconds

    def sleep(self, seconds):
        self.events.append(('sleep', seconds))
        self.advance(round(seconds * 1000))

    def load(self, candidate=CANDIDATE):
        spec = importlib.util.spec_from_file_location('firmware_safety_candidate', candidate)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, self.modules):
            spec.loader.exec_module(module)
        self.fw = module
        return module

    def controller(self):
        outputs = self.fw.FanOutputs()
        outputs.initialise()
        return self.fw.Controller(outputs)

    def queue(self, data):
        self.pending.extend(data.encode('ascii') if isinstance(data, str) else data)

    def drain(self, app, limit=200):
        for _ in range(limit):
            if not self.pending:
                return
            app.step()
        raise AssertionError('bounded receiver did not drain fixture input')

    def sata_writes(self):
        return [event for event in self.events if event[0] == 'pin' and event[1] in (14, 24)]


class FirmwareSafetyTests(unittest.TestCase):
    def setUp(self):
        self.env = Simulation()
        self.fw = self.env.load()

    def test_reference_firmware_remains_byte_for_byte_unchanged(self):
        reference = ROOT / 'firmware/rp2040/main.py'
        self.assertEqual(hashlib.sha256(reference.read_bytes()).hexdigest(), REFERENCE_SHA)

    def test_pwm_initialises_both_channels_at_maximum(self):
        app = self.env.controller()
        self.assertEqual(app.fans.applied, (100, 100))
        self.assertEqual({p: x.frequency for p, x in self.env.pwms.items()}, {13: 25000, 19: 25000})
        self.assertTrue(all(x.last == 65535 for x in self.env.pwms.values()))

    def test_cold_boot_sata_levels_order_and_delays_are_preserved(self):
        self.fw.initialise_sata()
        observed = [x for x in self.env.events if x[0] in ('pin', 'sleep')]
        self.assertEqual(observed, [('pin', 14, 0), ('pin', 24, 0), ('sleep', 0.2),
                                    ('pin', 14, 1), ('sleep', 0.4), ('pin', 24, 1), ('sleep', 1.5)])

    def test_parser_accepts_legacy_fans_pages_alert_and_modes(self):
        for mode in self.fw.MODES:
            with self.subTest(mode=mode):
                frame = self.fw.parse_frame('P0|L2|L3#P1|X|Y!ALERT|HOT|CPU|CHECK!MODE|' + mode + '@31,42')
                self.assertEqual(frame['fans'], (31, 42))
                self.assertEqual(frame['pages'], [['P0', 'L2', 'L3'], ['P1', 'X', 'Y']])
                self.assertEqual(frame['alert'], ['HOT', 'CPU', 'CHECK'])
                self.assertEqual(frame['mode'], mode)
        self.assertEqual(self.fw.parse_frame('@0,100')['fans'], (0, 100))

    def test_real_packet_builder_is_compatible(self):
        path = ROOT / 'src/unraid/rp2040_fan_control_webui_dev.py'
        fn = next(x for x in ast.parse(path.read_text()).body if isinstance(x, ast.FunctionDef) and x.name == 'build_packet')
        namespace = {'FAN1_DISKS': {('MODEL_A', 'FIXTURE_A'), ('MODEL_B', 'FIXTURE_B')},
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
                     'OLED_DISPLAY': types.SimpleNamespace(current=default_preferences),
                     'packet_preferences': packet_preferences}
        metrics = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == 'collect_display_metrics')
        exec(compile(ast.Module(body=[metrics, fn], type_ignores=[]), str(path), 'exec'), namespace)
        body = namespace['build_packet']()
        for mode in self.fw.MODES:
            for alert in ('', '!ALERT|WARNING CPU|TEMP 60C|CPU HOT!'):
                line = body + alert + '!MODE|' + mode + '@35,40'
                self.assertLess(len(line), self.fw.MAX_FRAME_BYTES)
                parsed = self.fw.parse_frame(line)
                self.assertEqual(len(parsed['pages']), 8)
                self.assertEqual(parsed['fans'], (35, 40))
                self.assertEqual(parsed['mode'], mode)

    def test_malformed_complete_frames_do_not_change_any_control_state(self):
        app = self.env.controller()
        self.env.queue('P|OK|OK!MODE|SILENT@30,40\n');self.env.drain(app)
        state = (app.fans.applied, [list(x) for x in app.pages], app.mode, app.last_valid_ms)
        malformed = ['@101,30', '@-1,20', '@+20,30', '@20', '@20,30,40', '@20x,30',
                     '@20,30@40,50', 'bad page@20,30', 'P|OK|OK!MODE|INVALID@20,30',
                     'P|OK|OK!MODE|AUTO!MODE|SILENT@20,30', '!ALERT|only|two@20,30',
                     '#'.join(['P|A|B'] * 9) + '@20,30']
        for value in malformed:
            with self.subTest(value=value):
                self.env.advance(1);self.env.queue(value + '\n');self.env.drain(app)
                self.assertEqual((app.fans.applied, app.pages, app.mode, app.last_valid_ms), state)
        self.assertEqual(app.rejected_frames, len(malformed))

    def test_invalid_utf8_discards_line_and_subsequent_valid_frame_recovers(self):
        app = self.env.controller()
        self.env.queue(b'\xff@10,10\n@45,55\n');self.env.drain(app)
        self.assertEqual(app.fans.applied, (45, 55))
        self.assertEqual(app.receiver.rejected_lines, 1)
        self.assertEqual(app.communication_state, 'CONNECTED')

    def test_oversized_line_stays_bounded_and_resynchronises(self):
        app = self.env.controller()
        self.env.queue(b'X' * (self.fw.MAX_FRAME_BYTES * 3))
        while self.env.pending:
            app.step()
            self.assertLessEqual(len(app.receiver.buffer), self.fw.MAX_FRAME_BYTES)
        self.assertTrue(app.receiver.discarding)
        self.env.queue('\n@60,70\r\n');self.env.drain(app)
        self.assertEqual(app.fans.applied, (60, 70))
        self.assertFalse(app.receiver.discarding)

    def test_partial_frame_does_not_renew_watchdog_or_update_outputs(self):
        app = self.env.controller()
        self.env.queue('@20,30\n');self.env.drain(app)
        accepted = app.last_valid_ms
        self.env.advance(100);self.env.queue('@90,');self.env.drain(app)
        self.assertEqual(app.last_valid_ms, accepted)
        self.assertEqual(app.fans.applied, (20, 30))
        self.env.queue('80\n');self.env.drain(app)
        self.assertEqual(app.fans.applied, (90, 80))
        self.assertNotEqual(app.last_valid_ms, accepted)

    def test_watchdog_times_out_without_any_new_bytes(self):
        app = self.env.controller()
        self.env.queue('@20,30\n');self.env.drain(app)
        self.env.advance(self.fw.COMM_TIMEOUT_MS - 1);app.step()
        self.assertEqual(app.fans.applied, (20, 30))
        self.env.advance(1);app.step()
        self.assertEqual(app.fans.applied, (100, 100))
        self.assertEqual(app.communication_state, 'FAIL-SAFE')
        self.env.queue('@40,50\n');self.env.drain(app)
        self.assertEqual(app.fans.applied, (40, 50))
        self.assertEqual(app.communication_state, 'CONNECTED')

    def test_corrupt_traffic_cannot_keep_a_low_target_alive(self):
        app = self.env.controller()
        self.env.queue('@20,30\n');self.env.drain(app)
        for _ in range(10):
            self.env.advance(1000);self.env.queue(b'\xffinvalid\n!MODE|AUTO\n');self.env.drain(app)
        self.assertEqual(app.fans.applied, (100, 100))
        self.assertEqual(app.communication_state, 'FAIL-SAFE')

    def test_first_valid_command_does_not_receive_an_extra_startup_grace(self):
        app = self.env.controller()
        self.env.queue('@20,30\n');self.env.drain(app)
        self.env.advance(self.fw.COMM_TIMEOUT_MS);app.step()
        self.assertEqual(app.fans.applied, (100, 100))

    def test_startup_stays_at_maximum_without_commands(self):
        app = self.env.controller()
        self.env.advance(self.fw.STARTUP_GRACE_MS - 1);app.step()
        self.assertEqual(app.fans.applied, (100, 100))
        self.assertEqual(app.communication_state, 'WAITING')
        self.env.advance(1);app.step()
        self.assertEqual(app.communication_state, 'FAIL-SAFE')

    def test_watchdog_handles_tick_counter_wrap(self):
        self.env.ms = self.env.PERIOD - 1000
        app = self.env.controller()
        self.env.queue('@20,30\n');self.env.drain(app)
        self.env.advance(self.fw.COMM_TIMEOUT_MS);app.step()
        self.assertEqual(app.fans.applied, (100, 100))

    def test_rx_byte_budget_leaves_work_for_next_iteration(self):
        app = self.env.controller()
        self.env.queue(b'X' * 5000)
        before = self.env.read_count;app.step()
        self.assertLessEqual(self.env.read_count - before, self.fw.RX_BYTES_PER_STEP)
        self.assertTrue(self.env.pending)

    def test_rx_time_budget_leaves_work_for_next_iteration(self):
        app = self.env.controller()
        self.env.read_cost_ms = 1;self.env.queue(b'X' * 500)
        before = self.env.read_count;app.step()
        self.assertLessEqual(self.env.read_count - before, self.fw.RX_BUDGET_MS)
        self.assertTrue(self.env.pending)

    def test_display_init_failure_does_not_disable_fan_control(self):
        self.env.i2c_error = True
        app = self.env.controller()
        self.assertFalse(app.display.available)
        self.env.queue('@35,45\n');self.env.drain(app)
        self.assertEqual(app.fans.applied, (35, 45))
        self.env.advance(self.fw.COMM_TIMEOUT_MS);app.step()
        self.assertEqual(app.fans.applied, (100, 100))

    def test_display_runtime_failure_is_isolated(self):
        for failure in ('i2c_error', 'framebuffer_error'):
            with self.subTest(failure=failure):
                env = Simulation();env.load();app = env.controller()
                setattr(env, failure, True)
                env.queue('@30,40\n');env.drain(app)
                self.assertFalse(app.display.available)
                self.assertEqual(app.fans.applied, (30, 40))

    def click(self, app, duration=100):
        self.env.pins[5] = 0;app.step();self.env.advance(duration)
        self.env.pins[5] = 1;app.step()

    def test_short_press_changes_page_after_double_click_window(self):
        app = self.env.controller();self.click(app)
        self.assertEqual(app.page, 0)
        self.env.advance(self.fw.DOUBLE_CLICK_MS);app.step()
        self.assertEqual(app.page, 1)

    def test_double_click_toggles_display(self):
        app = self.env.controller();self.click(app);self.env.advance(100);self.click(app)
        self.assertFalse(app.display_on)
        self.env.advance(100);self.click(app);self.env.advance(100);self.click(app)
        self.assertTrue(app.display_on)

    def test_long_press_requests_each_mode_without_changing_pwm(self):
        app = self.env.controller()
        for mode, requested in [('AUTO', 'SILENT'), ('SILENT', 'TURBO'), ('TURBO', 'AUTO')]:
            with self.subTest(mode=mode):
                app.mode = mode;self.env.output.seek(0);self.env.output.truncate(0)
                before = app.fans.applied;self.click(app, self.fw.LONG_PRESS_MS)
                self.assertEqual(self.env.output.getvalue(), '!MODE|' + requested + '\n')
                self.assertEqual(app.mode, mode)
                self.assertEqual(app.fans.applied, before)

    def test_button_output_error_does_not_stop_watchdog(self):
        app = self.env.controller();self.env.queue('@20,30\n');self.env.drain(app)
        self.env.write_error = True;self.click(app, self.fw.LONG_PRESS_MS)
        self.env.advance(self.fw.COMM_TIMEOUT_MS);app.step()
        self.assertEqual(app.fans.applied, (100, 100))

    def test_auto_scroll_and_mode_indicator_are_preserved(self):
        app = self.env.controller()
        self.env.queue('P|L2|L3!MODE|SILENT@30,40\n');self.env.drain(app)
        self.assertIn(('S', 116, 1, 1), self.env.text)
        self.env.advance(self.fw.AUTO_SCROLL_MS);app.step()
        self.assertEqual(app.page, 1)

    def test_alert_temporarily_restores_a_hidden_display_even_when_repeated(self):
        app = self.env.controller();app.display_on = False
        self.env.queue('!ALERT|HOT|CPU|CHECK@100,100\n');self.env.drain(app)
        self.assertTrue(app.display_on)
        self.assertIn(('HOT', 0, 1, 1), self.env.text)
        self.env.advance(1000);self.env.queue('!ALERT|HOT|CPU|CHECK@100,100\n');self.env.drain(app)
        self.env.advance(self.fw.THERMAL_ALERT_MS);app.step()
        self.assertFalse(app.display_on)
        self.assertIsNone(app.alert)

    def test_control_bytes_discard_only_the_corrupt_line(self):
        for value in (0, 1, 3, 4, 9, 27, 127, 255):
            with self.subTest(value=value):
                env = Simulation();env.load();app = env.controller()
                env.queue(bytes((value,)) + b'@10,10\r\n@50,60\n');env.drain(app)
                self.assertEqual(app.fans.applied, (50, 60))
                self.assertEqual(app.receiver.rejected_lines, 1)
        # Ctrl-C handling in MicroPython itself is tested separately through
        # main()'s KeyboardInterrupt safe-exit contract, not by this byte fake.

    def test_main_establishes_both_safe_pwm_outputs_before_oled_initialisation(self):
        with patch.object(self.fw.Controller, 'run', lambda app: None):
            self.fw.main()
        first_oled = next(i for i, event in enumerate(self.env.events)
                          if event[0] == 'pin_init' and event[1] == 22)
        before = self.env.events[:first_oled]
        self.assertIn(('pwm', 13, 65535), before)
        self.assertIn(('pwm', 19, 65535), before)

    def test_safe_attempts_continue_if_one_pwm_write_is_interrupted(self):
        app = self.env.controller();app.fans.apply(20, 30)
        with patch.object(self.env.pwms[13], 'duty_u16', side_effect=KeyboardInterrupt):
            self.assertFalse(app.fans.force_safe())
        self.assertEqual(self.env.pwms[19].last, 65535)
        self.assertIsNone(app.fans.applied)

    def test_zero_command_preserves_reference_minimum_and_full_duty_is_exact(self):
        app = self.env.controller();self.env.queue('@0,100\n');self.env.drain(app)
        self.assertEqual(app.fans.applied, (10, 100))
        self.assertEqual(self.env.pwms[13].last, int(65535 * 0.1))
        self.assertEqual(self.env.pwms[19].last, 65535)

    def test_failed_second_pwm_write_attempts_safe_output_on_both_channels(self):
        app = self.env.controller();self.env.low_pwm_error.add(19)
        with self.assertRaises(OSError):
            app.accept_frame(self.fw.parse_frame('@20,30'))
        self.assertEqual(app.fans.applied, (100, 100))
        self.assertTrue(all(pwm.last == 65535 for pwm in self.env.pwms.values()))
        self.assertIsNone(app.last_valid_ms)

    def test_safe_write_failure_on_one_channel_still_attempts_the_other(self):
        app = self.env.controller();app.fans.apply(20, 30)
        self.env.safe_pwm_error.add(13)
        self.assertFalse(app.fans.force_safe())
        self.assertEqual(self.env.pwms[19].last, 65535)
        self.assertIsNone(app.fans.applied)

    def test_fatal_error_interrupt_and_normal_return_force_maximum_without_sata_reset(self):
        for exception in (RuntimeError('injected fatal error'), MemoryError('injected allocation failure'), KeyboardInterrupt(), SystemExit(), None):
            with self.subTest(exception=type(exception).__name__):
                env = Simulation();fw = env.load()
                def run(app):
                    app.accept_frame(fw.parse_frame('@20,30'))
                    if exception is not None:
                        raise exception
                with patch.object(fw.Controller, 'run', run):
                    if exception is None:
                        fw.main()
                    else:
                        with self.assertRaises(type(exception)):
                            fw.main()
                self.assertEqual(fw.ACTIVE_OUTPUTS.applied, (100, 100))
                self.assertEqual(env.sata_writes(), [('pin', 14, 0), ('pin', 24, 0), ('pin', 14, 1), ('pin', 24, 1)])
                self.assertEqual((env.wdt_calls, env.reset_calls, env.bootloader_calls), (0, 0, 0))
                self.assertIsNotNone(fw.SATA_PINS)

    def test_usb_read_and_poll_failures_use_top_level_safe_exit(self):
        for fault in ('read_error', 'poll_error'):
            with self.subTest(fault=fault):
                env = Simulation();fw = env.load()
                def run(app):
                    app.accept_frame(fw.parse_frame('@20,30'))
                    env.queue('@90,90\n');setattr(env, fault, True);app.step()
                with patch.object(fw.Controller, 'run', run):
                    with self.assertRaises(OSError):
                        fw.main()
                self.assertEqual(fw.ACTIVE_OUTPUTS.applied, (100, 100))
                self.assertEqual(len(env.sata_writes()), 4)


if __name__ == '__main__':
    unittest.main()
