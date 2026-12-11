"""OLED adapter and offline patch tests. Fake I2C/reset, never production GPIO."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
fw=load('oled_addon',ROOT/'firmware/candidates/oled-recovery-rc1/oled_recovery.py')
builder=load('oled_builder',ROOT/'tools/prepare_oled_candidate.py')

class Clock:
    PERIOD=1<<30
    def __init__(self):self.now=0
    def ticks_ms(self):return self.now%self.PERIOD
    @classmethod
    def ticks_diff(cls,a,b):return ((a-b+cls.PERIOD//2)%cls.PERIOD)-cls.PERIOD//2
    def advance(self,ms):self.now+=ms;return self.ticks_ms()

class Bus:
    def __init__(self):self.calls=[];self.fail=False;self.partial=False
    def writeto(self,addr,data):
        self.calls.append((addr,bytes(data)))
        if self.fail:raise OSError('fixture I2C unavailable')
        return len(data)-1 if self.partial else len(data)

class Reset:
    def __init__(self):self.calls=[];self.fail=False
    def value(self,value):
        self.calls.append(value)
        if self.fail:raise OSError('fixture reset failure')

class OLEDTests(unittest.TestCase):
    def setUp(self):
        self.clock=Clock();self.bus=Bus();self.reset=Reset();self.factories=0
        self.factory_error=False
        def factory():
            self.factories+=1
            if self.factory_error:raise OSError('fixture bus creation failure')
            return self.bus
        self.oled=fw.OLEDRecovery(bytearray(512),factory,self.reset,self.clock)
    def tick(self,on=True,ms=10):self.oled.service(self.clock.advance(ms),on)
    def ready(self,on=True):
        for _ in range(100):
            self.tick(on)
            if self.oled.available:return
        self.fail('OLED never ready')
    def frame(self):
        target=self.oled.frames_sent+1
        for _ in range(100):
            self.tick()
            if self.oled.frames_sent>=target:return
        self.fail('No complete frame')

    def test_constructor_and_show_do_not_do_bus_or_reset_io(self):
        self.oled.show();self.oled.clear()
        self.assertEqual(self.factories,0);self.assertFalse(self.bus.calls);self.assertFalse(self.reset.calls)

    def test_initialization_and_one_bus_operation_per_turn(self):
        for _ in range(120):
            before=len(self.bus.calls);self.tick()
            self.assertLessEqual(len(self.bus.calls)-before,1)
        self.assertTrue(self.oled.available);self.assertEqual(self.reset.calls,[0,1])
        self.assertEqual(self.oled.initializations,1);self.assertEqual(self.oled.frames_sent,1)

    def test_reset_waits_are_scheduled_without_sleep(self):
        self.tick(ms=1);self.assertEqual(self.reset.calls,[0])
        self.tick(ms=99);self.assertEqual(self.reset.calls,[0])
        self.tick(ms=5);self.assertEqual(self.reset.calls,[0,1])
        self.tick(ms=99);self.assertFalse(self.bus.calls)
        self.tick(ms=5);self.assertFalse(self.bus.calls)
        self.tick();self.assertEqual(len(self.bus.calls),1)

    def test_same_timestamp_does_not_repeat_io(self):
        self.ready();now=self.clock.ticks_ms();before=len(self.bus.calls)
        for _ in range(1000):self.oled.service(now,True)
        self.assertEqual(len(self.bus.calls),before)

    def test_frames_use_only_oled_address_and_small_data_chunks(self):
        self.ready();self.frame()
        self.assertTrue(all(addr==0x3c for addr,data in self.bus.calls))
        payloads=[data for addr,data in self.bus.calls if data[0]==0x40]
        self.assertEqual(len(payloads),16)
        self.assertTrue(all(len(data)==33 for data in payloads))

    def test_frame_snapshot_is_not_changed_by_later_buffer_writes(self):
        self.ready();self.oled.pending=None
        self.oled.buffer[:]=b'A'*512;self.oled.show();self.tick()
        self.oled.buffer[:]=b'B'*512;self.oled.show()
        self.frame()
        data=b''.join(data[1:] for _,data in self.bus.calls if data[0]==0x40)
        self.assertEqual(data,b'A'*512)
        self.frame()
        data=b''.join(data[1:] for _,data in self.bus.calls if data[0]==0x40)
        self.assertEqual(data,b'A'*512+b'B'*512)

    def test_newest_pending_frame_replaces_older_pending_frames(self):
        for value in range(100):self.oled.buffer[0]=value;self.oled.show()
        self.assertEqual(self.oled.pending[0],99);self.assertIsNone(self.oled.tx)

    def test_i2c_exception_backoff_then_automatic_recovery(self):
        self.ready();self.bus.fail=True;self.tick()
        self.assertFalse(self.oled.available);self.assertEqual(self.oled.failures,1)
        self.assertTrue(self.oled.last_error)
        before=self.factories
        self.tick(ms=29999);self.assertEqual(self.factories,before)
        self.bus.fail=False;self.tick(ms=5);self.ready()
        self.assertTrue(self.oled.available);self.assertEqual(self.oled.initializations,2)

    def test_partial_command_is_an_error_not_success(self):
        self.bus.partial=True
        for _ in range(40):self.tick()
        self.assertFalse(self.oled.available);self.assertEqual(self.oled.stage,'backoff')

    def test_partial_frame_disables_writes_until_retry(self):
        self.ready()
        while not any(data[0]==0x40 for _,data in self.bus.calls):self.tick()
        self.bus.partial=True;self.tick()
        self.assertEqual(self.oled.stage,'backoff');self.assertFalse(self.oled.available)
        before=len(self.bus.calls)
        for _ in range(100):self.tick()
        self.assertEqual(len(self.bus.calls),before)

    def test_permanent_failure_stops_after_three_attempts(self):
        self.factory_error=True
        self.tick()
        self.tick(ms=30000);self.tick(ms=30000)
        self.assertEqual(self.factories,3);self.assertEqual(self.oled.stage,'disabled')
        for _ in range(10):self.tick(ms=30000)
        self.assertEqual(self.factories,3)

    def test_no_reset_pin_can_recover_using_only_display_commands(self):
        self.oled.reset=None;self.ready()
        self.assertFalse(self.reset.calls);self.assertTrue(self.oled.available)

    def test_reset_error_is_isolated(self):
        self.reset.fail=True;self.tick()
        self.assertFalse(self.oled.available);self.assertEqual(self.oled.stage,'backoff')

    def test_manual_request_has_no_immediate_io_and_can_fix_healthy_display(self):
        self.ready();before=(len(self.bus.calls),len(self.reset.calls))
        self.assertTrue(self.oled.request_recovery(self.clock.ticks_ms()))
        self.assertEqual(before,(len(self.bus.calls),len(self.reset.calls)))
        self.ready();self.assertEqual(self.oled.initializations,2)

    def test_manual_busy_and_spam_requests_are_rejected(self):
        self.assertTrue(self.oled.request_recovery(0));self.assertFalse(self.oled.request_recovery(1))
        self.tick();self.assertFalse(self.oled.request_recovery(6000))

    def test_screen_off_suppresses_automatic_recovery(self):
        for _ in range(100):self.tick(False)
        self.assertEqual(self.factories,0)
        self.ready();self.tick(False)
        self.assertEqual(self.bus.calls[-1][1],bytes((0,0xAE)))
        before=len(self.bus.calls)
        for _ in range(10):self.tick(False)
        self.assertEqual(len(self.bus.calls),before)
        self.tick(True);self.assertEqual(self.bus.calls[-1][1],bytes((0,0xAF)))

    def test_manual_recovery_preserves_explicit_screen_off(self):
        self.oled.request_recovery(0);self.ready(False)
        self.assertFalse(self.oled.powered);self.assertEqual(self.bus.calls[-1][1],bytes((0,0xAE)))
        self.assertFalse(any(data[0]==0x40 for _,data in self.bus.calls))

    def test_off_on_can_rearm_exhausted_budget(self):
        self.factory_error=True;self.tick();self.tick(ms=30000);self.tick(ms=30000)
        self.tick(False);self.factory_error=False;self.tick(True);self.ready()
        self.assertTrue(self.oled.available)

    def test_reset_waits_across_ticks_wrap(self):
        self.clock.now=self.clock.PERIOD-50;self.oled.since=self.clock.ticks_ms()
        self.ready();self.assertEqual(self.reset.calls,[0,1])

    def test_addon_has_no_gpio_creation_pwm_sleep_reset_or_serial(self):
        tree=ast.parse(builder.ADDON.read_text())
        self.assertFalse(any(isinstance(n,(ast.Import,ast.ImportFrom)) for n in ast.walk(tree)))
        calls={n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)}
        self.assertFalse(calls & {'Pin','PWM','WDT','duty_u16','sleep','sleep_ms','bootloader'})
        self.assertNotIn('stdin',builder.ADDON.read_text());self.assertNotIn('stdout',builder.ADDON.read_text())

BASE='''import machine, time, framebuf, sys, uselect
try:
    class FrameBuffer_Null:
        def fill(self, color):pass
        def text(self, text, x, y, color):pass
    oled = original_oled
    while True:
        now = time.ticks_ms()
        control_tick(now)
except Exception:
    emergency_fans()
'''.encode()
# In the artificial fixture the original object must exist before its adapter.
BASE=BASE.replace(b'    class FrameBuffer_Null:',b'    oled = original_oled\n    class FrameBuffer_Null:').replace(b'    oled = original_oled\n    while True:',b'    while True:')

class OLEDBuilderTests(unittest.TestCase):
    def build(self,source=BASE):return builder.prepare(source,hashlib.sha256(source).hexdigest())
    def test_deterministic_preparation_and_no_input_modification(self):
        self.assertEqual(self.build(),self.build());self.assertEqual(BASE.count(b'OLEDRecovery'),0)
    def test_wrong_hash_and_reapplication_are_rejected(self):
        with self.assertRaises(ValueError):builder.prepare(BASE,'0'*64)
        with self.assertRaises(ValueError):self.build(self.build())
    def test_changed_loop_and_missing_framebuffer_anchor_are_rejected(self):
        for source in (BASE.replace(b'time.ticks_ms()',b'time.time()'),BASE.replace(b'FrameBuffer_Null',b'Other')):
            with self.subTest(source=source),self.assertRaises(ValueError):self.build(source)
    def test_new_factory_only_uses_oled_i2c_pins_and_timeout(self):
        node=ast.parse(builder.SETUP.strip())
        pins=[n.args[0].value for n in ast.walk(node) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='Pin']
        self.assertEqual(sorted(pins),[28,29])
        self.assertIn('timeout=5000',builder.SETUP);self.assertIn('oled_rst',builder.SETUP)
    def test_patched_public_fixture_keeps_control_running_during_display_failure(self):
        import types
        class StopLoop(BaseException):pass
        clock=Clock();state={'turns':0,'last_valid_packet':0}
        def now():return clock.advance(10)
        def control_tick(stamp):
            state['turns']+=1;state['last_valid_packet']=stamp
            if state['turns']==100:raise StopLoop()
        pins=[]
        machine=types.ModuleType('machine')
        machine.Pin=lambda pin:pins.append(pin)
        def unavailable_bus(**kwargs):raise OSError('fixture I2C failure')
        machine.SoftI2C=unavailable_bus
        tick=types.ModuleType('time');tick.ticks_ms=now;tick.ticks_diff=Clock.ticks_diff
        modules={'machine':machine,'time':tick,'framebuf':types.ModuleType('framebuf'),
                 'uselect':types.ModuleType('uselect')}
        env={'original_oled':types.SimpleNamespace(buffer=bytearray(512)),
             'display_on':True,'oled_rst':Reset(),'control_tick':control_tick,
             'emergency_fans':lambda:self.fail('OLED failure reached thermal fatal handler')}
        with patch.dict(sys.modules,modules),self.assertRaises(StopLoop):
            exec(compile(self.build(),'<public artificial OLED fixture>','exec'),env)
        self.assertEqual(state['turns'],100);self.assertEqual(state['last_valid_packet'],1010)
        self.assertFalse(env['oled_available']);self.assertEqual(pins,[28,29])

    def test_cli_writes_private_candidate_and_preserves_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'input.py';source.write_bytes(BASE);out=Path(tmp)/'candidate'
            args=['prepare','--input',str(source),'--expected-sha256',hashlib.sha256(BASE).hexdigest(),'--output',str(out)]
            with patch.object(sys,'argv',args):builder.main()
            self.assertEqual(source.read_bytes(),BASE)
            self.assertEqual((out/'main.py').stat().st_mode & 0o777,0o600)
            m=json.loads((out/'manifest.json').read_text());self.assertTrue(m['base_ast_preserved']);self.assertFalse(m['installed'])
            with patch.object(sys,'argv',args),self.assertRaises(FileExistsError):builder.main()

if __name__=='__main__':unittest.main()
