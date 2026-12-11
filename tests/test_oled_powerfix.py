"""Stateful SSD1306 command model reproduces an ACK that is not Display OFF."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from test_oled_recovery_candidate import Clock, fw as old

ROOT=Path(__file__).resolve().parents[1]
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
new=load('oled_powerfix',ROOT/'firmware/candidates/oled-powerfix-rc1/oled_recovery.py')
builder=load('oled_powerfix_builder',ROOT/'tools/prepare_oled_powerfix_candidate.py')

class Controller:
    # Parameter lengths of commands used by this driver (SSD1306 command table).
    ARGS={0x21:2,0x22:2,0xD5:1,0xA8:1,0xD3:1,0x8D:1,0x20:1,
          0xDA:1,0x81:1,0xD9:1,0xDB:1}
    def __init__(self):self.pending=0;self.on=False;self.calls=[];self.fail=False;self.partial=False;self.pixels=bytearray()
    def reset(self):self.pending=0;self.on=False
    def writeto(self,addr,data):
        data=bytes(data);self.calls.append((addr,data))
        if self.fail:raise OSError('fixture bus')
        accepted=len(data)-1 if self.partial else len(data)
        for value in data[1:accepted]:
            if data[0]==0x40:self.pixels.append(value)
            elif data[0]==0:
                if self.pending:self.pending-=1
                elif value==0xAE:self.on=False
                elif value==0xAF:self.on=True
                else:self.pending=self.ARGS.get(value,0)
        return accepted
class Reset:
    def __init__(self,bus):self.bus=bus;self.calls=[]
    def value(self,x):
        self.calls.append(x)
        if x==0:self.bus.reset()

class PowerTests(unittest.TestCase):
    def setup_driver(self,cls=new.OLEDRecovery):
        self.clock=Clock();self.bus=Controller();self.reset=Reset(self.bus)
        self.screen=cls(bytearray(b'R'*512),lambda:self.bus,self.reset,self.clock)
        for _ in range(100):
            self.tick(True)
            if self.screen.available:break
        self.assertTrue(self.bus.on);self.assertEqual(self.bus.pending,0)
    def tick(self,on=True,ms=10):self.screen.service(self.clock.advance(ms),on)
    def finish_frame(self,on=True):
        for _ in range(100):
            self.tick(on)
            if self.screen.tx is None and self.screen.pending is None:return
        self.fail('no complete frame')
    def test_old_driver_reproduces_acknowledged_off_with_panel_still_on(self):
        self.setup_driver(old.OLEDRecovery);self.tick()
        self.assertEqual(self.bus.pending,2) # 0x21 accepted, its parameters are still missing.
        self.tick(False)
        self.assertFalse(self.screen.powered) # Software believes OFF because AE was ACKed.
        self.assertTrue(self.bus.on)          # It was consumed as a column parameter.
    def test_fixed_driver_off_is_a_command_at_every_drawing_pause(self):
        for pause in range(26):
            with self.subTest(pause=pause):
                self.setup_driver()
                for _ in range(pause):self.tick()
                self.tick(False)
                self.assertFalse(self.screen.powered);self.assertFalse(self.bus.on);self.assertEqual(self.bus.pending,0)
                self.assertIsNone(self.screen.tx)
    def test_address_window_is_one_complete_checked_transfer(self):
        self.setup_driver();self.tick()
        self.assertEqual(self.bus.calls[-1],(0x3c,bytes((0,0x21,0,127,0x22,0,3))))
        self.assertEqual(self.bus.pending,0);self.assertEqual(self.screen.window_index,6)
    def test_partial_window_faults_instead_of_starting_pixel_transfer(self):
        self.setup_driver();self.bus.partial=True;self.tick()
        self.assertFalse(self.screen.available);self.assertEqual(self.screen.stage,'backoff')
        self.assertEqual(self.screen.last_error,"OSError('Short OLED address window')")
        self.assertFalse(any(data[0]==0x40 for _,data in self.bus.calls))
    def test_full_frame_is_512_bytes_and_all_transfers_stay_small(self):
        self.setup_driver();self.finish_frame()
        self.assertEqual(self.bus.pixels,b'R'*512);self.assertTrue(all(len(data)<=33 for _,data in self.bus.calls))
        self.assertTrue(all(addr==0x3c for addr,_ in self.bus.calls))
    def test_one_io_per_turn_and_no_unfinished_command_at_frame_boundaries(self):
        self.setup_driver()
        for _ in range(120):
            before=len(self.bus.calls);self.tick()
            self.assertLessEqual(len(self.bus.calls)-before,1);self.assertEqual(self.bus.pending,0)
    def test_power_transition_discards_old_partial_frame_and_on_draws_fresh(self):
        self.setup_driver();self.tick();self.tick();self.assertIsNotNone(self.screen.tx)
        self.tick(False);self.assertIsNone(self.screen.tx)
        before=len(self.bus.pixels);self.screen.buffer[:]=b'N'*512;self.screen.show()
        self.tick(True);self.assertTrue(self.bus.on);self.finish_frame()
        self.assertEqual(self.bus.pixels[before:],b'N'*512)
    def test_recovery_while_off_leaves_physical_model_off(self):
        self.setup_driver();self.tick(False);self.assertTrue(self.screen.request_recovery(self.clock.ticks_ms()))
        for _ in range(100):self.tick(False)
        self.assertTrue(self.screen.available);self.assertFalse(self.bus.on);self.assertFalse(self.screen.powered)
    def test_fault_and_retry_reset_the_controller_parser(self):
        self.setup_driver();self.bus.partial=True;self.tick();self.bus.partial=False
        self.tick(ms=30000)
        for _ in range(100):self.tick()
        self.assertTrue(self.screen.available);self.assertTrue(self.bus.on);self.assertEqual(self.bus.pending,0)
    def test_command_server_wire_version_unchanged_and_off_done_matches_model(self):
        from test_oled_commands_candidate import Select,Stream
        self.setup_driver();namespace={}
        exec(builder.patched_command_class(builder.OLD_COMMANDS.read_text()),namespace)
        state={'display_on':True,'thermal_alert_active':False,'last_scroll_time':0,'render_current_page':self.screen.show}
        stream=Stream();commands=namespace['OLEDCommands'](self.screen,state,stream,self.clock,Select())
        self.assertEqual(commands.VERSION,'0.1.0-oled-controls-rc1');self.assertIsNotNone(commands.poller)
        commands.handle('?OLED|1|1234567890abcdef|1111111111111111|CAPS',self.clock.ticks_ms())
        commands.service(self.clock.ticks_ms())
        self.tick();commands.handle('?OLED|1|1234567890abcdef|2222222222222222|OFF',self.clock.ticks_ms())
        for _ in range(10):
            self.tick(state['display_on']);commands.service(self.clock.ticks_ms())
        self.assertFalse(self.bus.on);self.assertIn('DONE|OFF',''.join(stream.lines))
    def test_full_serial_rehearsal_matches_model_power_at_each_done(self):
        from test_oled_commands_serial_check import DevicePort, check
        from test_oled_commands_candidate import Select
        port=DevicePort();port.bus=Controller()
        port.screen=new.OLEDRecovery(bytearray(512),lambda:port.bus,Reset(port.bus),port.clock)
        for _ in range(120):port.screen.service(port.clock.advance(10),True)
        port.state['render_current_page']=port.screen.show
        namespace={};exec(builder.patched_command_class(builder.OLD_COMMANDS.read_text()),namespace)
        stream=port.commands.stream;write=stream.write;observed=[]
        def output(line):
            if '|DONE|' in line:
                observed.append(port.bus.on)
                self.assertEqual(port.bus.on,port.state['display_on'])
            return write(line)
        stream.write=output
        port.commands=namespace['OLEDCommands'](port.screen,port.state,stream,port.clock,Select())
        client=check.OLEDSerialCheck(port,gate=lambda:None,monotonic=port.monotonic,log=lambda text:None,session='1234567890abcdef')
        self.assertTrue(client.run()['complete']);self.assertEqual(observed,[False,False,True,True])

    def test_no_hardware_pwm_sata_or_sleep_api_added(self):
        calls={n.func.attr for n in ast.walk(ast.parse(builder.ADDON.read_text()))
               if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)}
        self.assertFalse(calls & {'Pin','PWM','reset','soft_reset','bootloader','duty_u16','sleep','sleep_ms','WDT'})

BASE=('outside_state = 123\n'+builder.OLD_RECOVERY.read_text()+ '\n'+builder.OLD_COMMANDS.read_text()+
      '\ndef thermal_tick():\n    return outside_state\n').encode()
class BuilderTests(unittest.TestCase):
    def build(self,source=BASE):return builder.prepare(source,hashlib.sha256(source).hexdigest())
    def test_deterministic_output_preserves_external_ast_and_only_guard_in_commands(self):
        result=self.build();self.assertEqual(result,self.build())
        before=ast.parse(BASE);after=ast.parse(result)
        self.assertEqual(ast.dump(before.body[0]),ast.dump(after.body[0]));self.assertEqual(ast.dump(before.body[-1]),ast.dump(after.body[-1]))
        c=builder.patched_command_class(builder.OLD_COMMANDS.read_text())
        self.assertEqual(c.replace('0.1.1-oled-recovery-rc2','0.1.0-oled-recovery-rc1'),
                         ast.get_source_segment(builder.OLD_COMMANDS.read_text(),builder.only_class(builder.OLD_COMMANDS.read_text(),'OLEDCommands')))
    def test_checksum_reapplication_and_unknown_class_refused(self):
        with self.assertRaises(ValueError):builder.prepare(BASE,'0'*64)
        for source in (self.build(),BASE.replace(b'RETRY_MS = 30000',b'RETRY_MS = 1'),BASE.replace(b'MIN_ACTION_MS = 1000',b'MIN_ACTION_MS = 1')):
            with self.assertRaises(ValueError):self.build(source)
    def test_cli_stages_private_files_without_executing_application(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'base.py';p.write_bytes(BASE);out=Path(td)/'out'
            args=['prepare','--input',str(p),'--expected-sha256',hashlib.sha256(BASE).hexdigest(),'--output',str(out)]
            with patch.object(sys,'argv',args):builder.main()
            self.assertEqual(p.read_bytes(),BASE);self.assertEqual(out.stat().st_mode & 0o777,0o700)
            self.assertEqual((out/'main.py').stat().st_mode & 0o777,0o600)
            data=json.loads((out/'manifest.json').read_text());self.assertFalse(data['installed']);self.assertTrue(data['base_ast_outside_classes_preserved'])
    def test_output_inside_repository_refused(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'base.py';p.write_bytes(BASE)
            args=['prepare','--input',str(p),'--expected-sha256',hashlib.sha256(BASE).hexdigest(),'--output',str(ROOT/'powerfix-private-must-not-exist')]
            with patch.object(sys,'argv',args),self.assertRaises(SystemExit):builder.main()

class RunnerTests(unittest.TestCase):
    def test_ram_runner_syntax_and_no_arguments_refuse_before_nas_access(self):
        import subprocess
        path=ROOT/'tools/run_oled_powerfix_ram_test.sh'
        self.assertEqual(subprocess.run(['bash','-n',str(path)],capture_output=True).returncode,0)
        r=subprocess.run(['bash',str(path)],capture_output=True,text=True)
        self.assertEqual(r.returncode,1);self.assertIn('Uso:',r.stdout)
    def test_download_pins_and_read_only_board_access(self):
        import re
        s=(ROOT/'tools/run_oled_powerfix_ram_test.sh').read_text()
        pins=ast.literal_eval(re.search(r'files=({.*?\n})',s,re.S).group(1))
        for path,expected in pins.items():self.assertEqual(hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),expected)
        copies=[line for line in s.splitlines() if ' fs cp ' in line]
        self.assertEqual(len(copies),1);self.assertIn('fs cp :/main.py',copies[0])
        self.assertNotIn('machine.reset(',s);self.assertNotIn('os.rename(',s)
        self.assertNotIn('/usr/local/sbin/plugin install',s)


if __name__=='__main__':unittest.main()
