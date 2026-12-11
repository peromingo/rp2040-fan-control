"""OLED UART candidate tests with fake peripherals; no board/private execution."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
base_tests = load('oled_commands_base_fakes', ROOT/'tests/test_oled_recovery_candidate.py')
fw = load('oled_commands_addon', ROOT/'firmware/candidates/oled-controls-rc1/oled_commands.py')
builder = load('oled_commands_builder', ROOT/'tools/prepare_oled_controls_candidate.py')
Clock, Bus, Reset = base_tests.Clock, base_tests.Bus, base_tests.Reset
SESSION = '1234567890abcdef'
OTHER_SESSION = 'abcdef1234567890'

class Stream:
    def __init__(self): self.lines=[]; self.result='full'
    def write(self, text):
        self.lines.append(text)
        if isinstance(self.result, Exception): raise self.result
        return len(text) if self.result == 'full' else self.result

class Select:
    POLLOUT=4; POLLERR=8; POLLHUP=16
    def __init__(self): self.events=self.POLLOUT; self.bad=False; self.calls=[]
    def register(self, stream, mask): self.stream=stream
    def unregister(self, stream): pass
    def poll(self, timeout=None):
        if timeout is None: return self
        self.calls.append(timeout)
        if self.bad: raise OSError('fixture poll')
        return [(self.stream, self.events)] if self.events else []

class CommandsTests(unittest.TestCase):
    def setUp(self):
        self.clock=Clock(); self.bus=Bus(); self.pin=Reset(); self.stream=Stream(); self.select=Select()
        self.screen=base_tests.fw.OLEDRecovery(bytearray(512),lambda:self.bus,self.pin,self.clock)
        self.state={'display_on':True,'thermal_alert_active':False,'last_scroll_time':0,
                    'last_valid_packet':99,'pwm1':30,'pwm2':40,'sata':(1,1)}
        def render(): self.screen.buffer[:]=b'R'*512; self.screen.show()
        self.state['render_current_page']=render
        for _ in range(120): self.screen.service(self.clock.advance(10),True)
        self.commands=fw.OLEDCommands(self.screen,self.state,self.stream,self.clock,self.select)
        self.seq=0
        self.send('CAPS'); self.tick()
        self.assertIn('|CAPS|0.1.0-oled-controls-rc1|',self.stream.lines[-1])
    def send(self, action, rid=None, session=SESSION):
        self.seq+=1
        rid=rid or ('%016x'%self.seq)
        self.assertTrue(self.commands.handle('?OLED|1|%s|%s|%s'%(session,rid,action),self.clock.ticks_ms()))
        return rid
    def tick(self, ms=10):
        now=self.clock.advance(ms)
        self.screen.service(now,self.state['display_on']); self.commands.service(now)
    def finish(self, count=200):
        for _ in range(count):
            self.tick()
            if self.commands.pending is None:
                for _ in range(5): self.tick()
                return
        self.fail('Optional action did not finish')
    def text(self): return ''.join(self.stream.lines)
    def test_namespace_and_malformed_commands_have_no_side_effects(self):
        for line in ('?OLED|2|x|x|ON','?OLED|1|'+SESSION+'|0'*100,'?OLED|1|'+SESSION+'|0000000000000000|OFF',
                     '?OLED|1|'+SESSION+'|1234567890ABCDEF|OFF','?OLED|1|'+SESSION+'|1234567890abcdef|TOGGLE',
                     '?OLED|1|'+SESSION+'|1234567890abcdef|OFF|extra'):
            self.assertTrue(self.commands.handle(line,self.clock.ticks_ms()))
        self.assertFalse(self.commands.handle('CONTROL@30,40',self.clock.ticks_ms()))
        self.assertFalse(self.commands.handle(None,self.clock.ticks_ms()))
        self.assertTrue(self.state['display_on']); self.assertIsNone(self.commands.pending)
    def test_no_session_or_wrong_session_cannot_apply(self):
        self.commands.session=None; self.send('OFF'); self.tick(30)
        self.assertIn('ERROR|NO_SESSION',self.text()); self.assertTrue(self.state['display_on'])
        self.commands.session=OTHER_SESSION; self.send('OFF'); self.tick(30)
        self.assertTrue(self.state['display_on'])
    def test_session_expires_but_capability_can_rebind(self):
        self.clock.advance(60000); self.send('OFF'); self.tick()
        self.assertIn('ERROR|NO_SESSION',self.text()); self.assertIsNone(self.commands.pending)
        self.send('CAPS',session=OTHER_SESSION); self.tick(30)
        self.assertEqual(self.commands.session,OTHER_SESSION)
    def test_acceptance_is_queued_without_i2c_or_stream_io(self):
        before=(len(self.bus.calls),len(self.stream.lines),len(self.pin.calls))
        self.send('RECOVER')
        self.assertEqual(before,(len(self.bus.calls),len(self.stream.lines),len(self.pin.calls)))
        self.assertIsNotNone(self.commands.pending)
    def test_recover_has_accepted_and_done_and_new_initialization(self):
        inits=self.screen.initializations; frames=self.screen.frames_sent
        self.send('RECOVER'); self.finish()
        self.assertIn('ACCEPTED|RECOVER',self.text()); self.assertIn('DONE|RECOVER',self.text())
        self.assertEqual(self.screen.initializations,inits+1); self.assertGreater(self.screen.frames_sent,frames)
    def test_off_waits_for_checked_power_command(self):
        self.send('OFF'); self.tick()
        self.assertFalse(self.state['display_on']); self.assertTrue(self.screen.powered)
        self.assertNotIn('DONE|OFF',self.text())
        self.finish(); self.assertFalse(self.screen.powered)
        self.assertIn((0x3c,bytes((0,0xAE))),self.bus.calls); self.assertIn('DONE|OFF',self.text())
    def test_on_draws_new_current_frame(self):
        self.send('OFF'); self.finish(); self.tick(1000)
        frames=self.screen.frames_sent; self.send('ON'); self.finish()
        self.assertTrue(self.screen.powered); self.assertGreater(self.screen.frames_sent,frames)
        self.assertIn('DONE|ON',self.text()); self.assertEqual(self.screen.buffer,b'R'*512)
    def test_on_with_inflight_frame_waits_for_new_render(self):
        self.screen.buffer[:]=b'A'*512; self.screen.show(); self.tick()
        self.assertIsNotNone(self.screen.tx)
        before=self.screen.frames_sent
        self.send('ON'); self.tick()
        self.assertEqual(self.commands.pending['frame_goal'],before+2)
        self.finish(); self.assertGreaterEqual(self.screen.frames_sent,before+2)
    def test_recover_while_off_preserves_off(self):
        self.send('OFF'); self.finish(); self.tick(1000)
        frames=self.screen.frames_sent; inits=self.screen.initializations
        self.send('RECOVER'); self.finish()
        self.assertFalse(self.state['display_on']); self.assertFalse(self.screen.powered)
        self.assertEqual(self.screen.frames_sent,frames); self.assertEqual(self.screen.initializations,inits+1)
    def test_turn_on_rearms_disabled_oled_without_other_reset(self):
        self.screen.stage='disabled'; self.screen.available=False; self.screen.powered=False
        self.state['display_on']=False
        self.send('ON'); self.finish()
        self.assertTrue(self.state['display_on']); self.assertTrue(self.screen.available)
        self.assertIn('DONE|ON',self.text())
    def test_active_thermal_alert_rejects_power_commands(self):
        self.state['thermal_alert_active']=True
        for action in ('OFF','ON'):
            self.send(action); self.tick(30)
        self.assertIn('ERROR|ALERT_ACTIVE',self.text()); self.assertIsNone(self.commands.pending)
        self.assertTrue(self.state['display_on'])
    def test_alert_during_pending_off_wins(self):
        self.send('OFF'); self.tick()
        self.state['thermal_alert_active']=True; self.state['display_on']=True
        self.finish(); self.assertTrue(self.state['display_on']); self.assertIn('ERROR|ALERT_ACTIVE',self.text())
    def test_recovery_during_alert_preserves_alert_and_timers(self):
        self.state['thermal_alert_active']=True; self.state['thermal_alert_until']=8765
        self.send('RECOVER'); self.finish()
        self.assertIn('DONE|RECOVER',self.text()); self.assertTrue(self.state['thermal_alert_active'])
        self.assertEqual(self.state['thermal_alert_until'],8765)
    def test_physical_power_change_supersedes_pending_on(self):
        self.send('ON'); self.tick(); self.state['display_on']=False
        self.finish(); self.assertIn('ERROR|SUPERSEDED',self.text()); self.assertFalse(self.state['display_on'])
    def test_status_tracks_physical_state_and_unavailable_is_unknown(self):
        self.tick(1000); self.state['display_on']=False; self.tick()
        self.send('STATUS'); self.tick(30)
        self.assertIn('|STATUS|OFF|OFF|ready|1|0|',self.text())
        self.tick(1000); self.screen.available=False
        self.send('STATUS'); self.tick(30)
        self.assertIn('|STATUS|OFF|UNKNOWN|',self.text())
    def test_duplicate_pending_and_completed_request_are_not_reapplied(self):
        rid=self.send('RECOVER'); self.tick(); self.send('RECOVER',rid=rid)
        self.finish(); inits=self.screen.initializations
        self.tick(1000); self.send('RECOVER',rid=rid); self.finish()
        self.assertEqual(self.screen.initializations,inits); self.assertIn('DONE|RECOVER',self.text())
    def test_same_id_with_different_action_rejected_pending_and_completed(self):
        rid=self.send('RECOVER'); self.send('OFF',rid=rid); self.finish()
        self.tick(1000); self.send('OFF',rid=rid); self.tick(30)
        self.assertTrue(self.state['display_on']); self.assertIn('ERROR|ID_REUSE',self.text())
    def test_busy_rejects_other_action_and_new_session(self):
        self.send('RECOVER'); self.send('OFF'); self.tick(1000)
        self.send('CAPS',session=OTHER_SESSION); self.tick(30)
        self.assertIn('ERROR|BUSY',self.text()); self.assertEqual(self.commands.session,SESSION)
    def test_action_and_recovery_adapter_rate_limits(self):
        self.send('OFF'); self.finish(); self.send('ON'); self.tick(30)
        self.assertIn('ERROR|RATE_LIMIT',self.text()); self.assertFalse(self.state['display_on'])
        self.tick(1000); self.send('RECOVER'); self.finish()
        self.tick(1000); self.send('RECOVER'); self.finish()
        self.assertIn('ERROR|BUSY',self.text())
    def test_query_flood_and_action_flood_are_bounded(self):
        for _ in range(200): self.send('CAPS'); self.send('OFF')
        self.assertLessEqual(len(self.commands.queue),4)
        self.finish()
        self.assertLessEqual(len(self.commands.cache),4)
        self.assertTrue(all(len(line)<=160 and line.endswith('\n') for line in self.stream.lines))
    def test_output_not_ready_does_not_block_control(self):
        self.select.events=0; self.send('OFF')
        for _ in range(100): self.tick()
        self.assertFalse(self.screen.powered); self.assertIsNone(self.commands.pending)
        self.assertTrue(all(x==0 for x in self.select.calls)); self.assertLessEqual(len(self.commands.queue),4)
    def test_output_error_or_short_write_disables_new_commands(self):
        for result in (0,5,None,OSError('fixture write')):
            with self.subTest(result=result):
                self.setUp(); self.stream.result=result
                self.send('STATUS'); self.tick(1000); self.send('STATUS'); self.tick(30)
                self.assertIsNone(self.commands.poller)
                before=self.state['display_on']; self.send('OFF'); self.tick(30)
                self.assertEqual(self.state['display_on'],before)
    def test_poll_error_and_hangup_are_isolated(self):
        for event in (Select.POLLERR,Select.POLLHUP):
            self.setUp(); self.select.events=event; self.tick(1000); self.send('STATUS'); self.tick(30)
            self.assertIsNone(self.commands.poller); self.assertEqual(self.commands.output_error,'POLL')
    def test_i2c_error_is_not_reported_as_done(self):
        self.send('RECOVER'); self.tick(); self.bus.fail=True
        self.finish(); self.assertIn('ERROR|I2C',self.text()); self.assertNotIn('DONE|RECOVER',self.text())
    def test_timeout_without_adapter_progress_is_not_success(self):
        self.send('RECOVER'); self.commands.service(self.clock.ticks_ms())
        self.commands.service(self.clock.advance(5000)); self.tick(30)
        self.assertIn('ERROR|TIMEOUT',self.text()); self.assertNotIn('DONE|RECOVER',self.text())
    def test_thermal_timestamp_pwm_and_sata_state_unchanged(self):
        before={k:self.state[k] for k in ('last_valid_packet','pwm1','pwm2','sata')}
        self.send('RECOVER'); self.finish(); self.tick(1000); self.send('OFF'); self.finish()
        self.assertEqual(before,{k:self.state[k] for k in before})
    def test_ticks_rollover_preserves_action_and_timeout_logic(self):
        self.clock.now=Clock.PERIOD-100; self.commands.last_seen=self.clock.ticks_ms()
        self.send('RECOVER'); self.finish()
        self.assertIn('DONE|RECOVER',self.text()); self.assertIsNone(self.commands.pending)
    def test_wrong_adapter_disables_optional_commands(self):
        self.screen.VERSION='unexpected'; other=fw.OLEDCommands(self.screen,self.state,self.stream,self.clock,self.select)
        self.assertIsNone(other.poller); self.assertTrue(other.handle('?OLED|1|%s|1234567890abcdef|OFF'%SESSION,0))
        self.assertIsNone(other.pending)
    def test_renderer_exception_does_not_escape_to_thermal_control(self):
        def broken_render(): raise RuntimeError('fixture renderer')
        self.state['render_current_page']=broken_render
        self.send('ON'); self.finish()
        self.assertIn('ERROR|INTERNAL',self.text()); self.assertNotIn('DONE|ON',self.text())
        self.assertEqual(self.state['last_valid_packet'],99)
    def test_real_legacy_host_ignores_reply_fragments_and_keeps_mode_commands(self):
        from fan_control.serial_manager import SerialManager
        class Port:
            data=b'!OLED|1|1234567890abcdef|1111111111111111|ACCEPTED|REC'
            @property
            def in_waiting(self): return len(self.data)
            def read(self,size): result=self.data[:size];self.data=self.data[size:];return result
        manager=object.__new__(SerialManager); manager.port=Port(); manager.rx_buffer=''
        with patch.object(manager,'mark_disconnected') as disconnected:
            self.assertEqual(manager.read_mode_commands(),[])
            manager.port.data=b'OVER\n!OLED|1|1234567890abcdef|1111111111111111|DONE|RECOVER\n!MODE|TURBO\n!MODE|AUTO\n'
            self.assertEqual(manager.read_mode_commands(),['TURBO','AUTO'])
            self.assertEqual(manager.rx_buffer,''); disconnected.assert_not_called()
    def test_cache_size_remains_bounded_across_many_power_requests(self):
        for i in range(12):
            self.tick(1000); self.send('OFF' if i%2==0 else 'ON'); self.finish()
        self.assertEqual(len(self.commands.cache),4)
    def test_no_hardware_creation_or_watchdog_write_in_addon(self):
        candidate=builder.ADDON.parent
        digest=hashlib.sha256(builder.ADDON.read_bytes()).hexdigest()
        self.assertEqual((candidate/'oled_commands.py.sha256').read_text(),digest+'  oled_commands.py\n')
        manifest=json.loads((candidate/'manifest.json').read_text())
        self.assertEqual(manifest['sha256'],digest)
        self.assertIsInstance(manifest['installed'],bool); self.assertIsInstance(manifest['plugin_hardware_tested'],bool)
        tree=ast.parse(builder.ADDON.read_text())
        self.assertFalse(any(isinstance(n,(ast.Import,ast.ImportFrom)) for n in ast.walk(tree)))
        calls={n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)}
        self.assertFalse(calls & {'Pin','PWM','reset','soft_reset','bootloader','duty_u16','sleep','sleep_ms','WDT'})
        assigned={target.slice.value for node in ast.walk(tree) if isinstance(node,ast.Assign)
                  for target in node.targets if isinstance(target,ast.Subscript)
                  and isinstance(target.slice,ast.Constant)}
        self.assertEqual(assigned,{'display_on','last_scroll_time','frame_goal','applied'})

# Public fixture, not a copy of the running private firmware.
RECOVERY=builder.RECOVERY.read_text()
CLASS=ast.get_source_segment(RECOVERY, builder.only_class(RECOVERY,'OLEDRecovery'))
FIXTURE=('''import machine, time, framebuf, sys, uselect
'''+CLASS+'''
try:
    oled = original_oled
    oled = OLEDRecovery(
        oled.buffer,
        lambda: machine.SoftI2C(sda=machine.Pin(28), scl=machine.Pin(29),
                               freq=100000, timeout=5000),
        globals().get("oled_rst"), time,
    )
    display_on = True
    thermal_alert_active = False
    last_valid_packet = -1
    last_scroll_time = 0
    accepted = []
    def render_current_page(): oled.show()
    SERIAL_FRAME_MAX_CHARS = 512
    def receiver(cmd, now):
        global last_valid_packet
        if True:
            if True:
                if True:
                    # No modificar estado hasta validar la trama completa.
                    if cmd and cmd.startswith('CONTROL@'):
                        accepted.append(cmd)
                        last_valid_packet = now
    while True:
        now = time.ticks_ms()
        oled.service(now, display_on)
        oled_available = oled.available
        SERIAL_BYTES_PER_CYCLE = 64
        fixture_turn(now)
except Exception:
    fixture_fatal()
''').encode()

class BuilderTests(unittest.TestCase):
    def build(self, source=FIXTURE): return builder.prepare(source,hashlib.sha256(source).hexdigest())
    def test_deterministic_and_base_unchanged(self):
        self.assertEqual(self.build(),self.build()); self.assertNotIn(b'class OLEDCommands:',FIXTURE)
    def test_checksum_reapplication_and_unknown_base_rejected(self):
        with self.assertRaises(ValueError): builder.prepare(FIXTURE,'0'*64)
        for source in (self.build(),FIXTURE.replace(b'class OLEDRecovery:',b'class Other:'),
                       FIXTURE.replace(b'RETRY_MS = 30000',b'RETRY_MS = 1'),
                       FIXTURE.replace(b'machine.Pin(28)',b'machine.Pin(14)'),
                       FIXTURE.replace(b'SERIAL_BYTES_PER_CYCLE = 64',b'SERIAL_BYTES_PER_CYCLE = 128'),
                       FIXTURE.replace(b'oled_available = oled.available',b'oled_available = True'),
                       FIXTURE.replace(builder.MARKER.encode(),b'# changed')):
            with self.subTest(source=source[:30]), self.assertRaises(ValueError): self.build(source)
    def test_optional_requests_do_not_refresh_thermal_watchdog(self):
        class End(BaseException): pass
        clock=Clock(); stream=Stream(); select=Select(); bus=Bus(); turns=[0]; control_stamps=[]
        clockmod=types.ModuleType('time'); clockmod.ticks_diff=Clock.ticks_diff
        clockmod.ticks_ms=lambda:clock.advance(10)
        sysmod=types.ModuleType('sys'); sysmod.stdout=stream
        machine=types.ModuleType('machine'); machine.Pin=lambda pin:pin; machine.SoftI2C=lambda **kw:bus
        modules={'machine':machine,'time':clockmod,'sys':sysmod,
                 'framebuf':types.ModuleType('framebuf'),'uselect':select}
        env={'original_oled':types.SimpleNamespace(buffer=bytearray(512)),'oled_rst':Reset()}
        def turn(now):
            turns[0]+=1
            if turns[0]==1:
                env['receiver']('?OLED|1|%s|1111111111111111|CAPS'%SESSION,now)
                env['receiver']('?OLED|1|%s|2222222222222222|OFF'%SESSION,now)
            if turns[0]==20:
                self.assertEqual(env['last_valid_packet'],-1)
                env['receiver']('CONTROL@30,40',now); control_stamps.append(now)
            if turns[0]==100: raise End()
        env.update(fixture_turn=turn,fixture_fatal=lambda:self.fail('Optional command escaped to fatal handler'))
        with patch.dict(sys.modules,modules), self.assertRaises(End): exec(compile(self.build(),'<public fixture>','exec'),env)
        self.assertEqual(env['accepted'],['CONTROL@30,40']); self.assertEqual(env['last_valid_packet'],control_stamps[0])
        self.assertEqual(turns[0],100); self.assertFalse(env['display_on'])
    def test_cli_writes_private_output_and_never_executes_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'input.py'; src.write_bytes(FIXTURE); out=Path(tmp)/'out'
            args=['prepare','--input',str(src),'--expected-sha256',hashlib.sha256(FIXTURE).hexdigest(),'--output',str(out)]
            with patch.object(sys,'argv',args): builder.main()
            self.assertEqual(src.read_bytes(),FIXTURE)
            m=json.loads((out/'manifest.json').read_text()); self.assertTrue(m['base_ast_preserved']); self.assertFalse(m['installed'])
            self.assertEqual(out.stat().st_mode & 0o777,0o700); self.assertEqual((out/'main.py').stat().st_mode & 0o777,0o600)
            with patch.object(sys,'argv',args),self.assertRaises(FileExistsError): builder.main()
    def test_cli_refuses_output_inside_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'input.py'; src.write_bytes(FIXTURE)
            args=['prepare','--input',str(src),'--expected-sha256',hashlib.sha256(FIXTURE).hexdigest(),
                  '--output',str(ROOT/'oled-controls-private-output-must-not-exist')]
            with patch.object(sys,'argv',args), self.assertRaises(SystemExit): builder.main()
    def test_module_and_builder_only_read_host_files_never_serial_or_exec(self):
        tree=ast.parse(Path(builder.__file__).read_text())
        names={n.func.id for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
        self.assertFalse(names & {'exec','eval','compile','__import__'})
        self.assertNotIn('mpremote',Path(builder.__file__).read_text())

if __name__ == '__main__': unittest.main()
