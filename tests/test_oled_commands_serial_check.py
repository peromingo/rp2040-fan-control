"""Maintenance UART client tests with real public addon + fake serial/peripherals."""
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from test_oled_commands_candidate import Clock, Bus, Reset, fw, base_tests, Select, Stream

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('oled_serial_check',ROOT/'tools/check_oled_commands_serial.py')
check=importlib.util.module_from_spec(spec);spec.loader.exec_module(check)

class DevicePort:
    def __init__(self):
        self.clock=Clock(); self.bus=Bus(); self.rx=bytearray(); self.writes=[]
        self.drop=False; self.done_only=False; self.bad_caps=False; self.short=False; self.fan_commands=[]
        self.screen=base_tests.fw.OLEDRecovery(bytearray(512),lambda:self.bus,Reset(),self.clock)
        self.state={'display_on':True,'thermal_alert_active':False,'last_scroll_time':0,'last_valid_packet':0}
        self.state['render_current_page']=self.screen.show
        for _ in range(120): self.screen.service(self.clock.advance(10),True)
        stream=Stream()
        def output(line):
            if self.done_only and '|ACCEPTED|' in line: return len(line)
            if not self.drop:
                data=line.replace(check.FIRMWARE,'unsupported') if self.bad_caps else line
                self.rx.extend(data.encode('ascii'))
            return len(line)
        stream.write=output
        self.commands=fw.OLEDCommands(self.screen,self.state,stream,self.clock,Select())
    @property
    def in_waiting(self): return len(self.rx)
    def write(self,data):
        self.writes.append(data)
        if self.short:return len(data)-1
        if data==check.STARTUP:
            self.fan_commands.append((100,100));self.state['last_valid_packet']=self.clock.ticks_ms()
            self.screen.show()
        else:
            self.commands.handle(data.decode('ascii').rstrip('\n'),self.clock.ticks_ms())
        return len(data)
    def read(self,size):
        now=self.clock.advance(10);self.screen.service(now,self.state['display_on']);self.commands.service(now)
        result=bytes(self.rx[:size]);del self.rx[:size];return result
    def monotonic(self): return self.clock.now/1000

class SerialCheckTests(unittest.TestCase):
    def client(self):
        port=DevicePort();client=check.OLEDSerialCheck(port,gate=lambda:None,monotonic=port.monotonic,log=lambda text:None,
                                                     session='1234567890abcdef')
        return port,client
    def test_complete_native_line_flow_and_heartbeat_remains_maximum(self):
        port,client=self.client();result=client.run()
        self.assertTrue(result['complete']);self.assertTrue(result['screen_off_preserved'])
        self.assertTrue(result['native_serial_requests_verified']);self.assertFalse(result['physical_pixels_verified'])
        self.assertEqual(port.fan_commands,[(100,100)]*len(port.fan_commands))
        self.assertGreater(len(port.fan_commands),10)
        self.assertTrue(port.screen.powered);self.assertEqual(port.commands.screen,port.screen)
        actions=[data.decode().split('|')[-1].strip() for data in port.writes if data.startswith(b'?OLED|')]
        self.assertEqual([x for x in actions if x not in ('CAPS','STATUS')],['OFF','RECOVER','ON','RECOVER'])
        self.assertFalse(any(b'machine.reset' in data or b'\x03' in data for data in port.writes))
    def test_missing_replies_timeout_without_resending_action(self):
        port,client=self.client();port.drop=True
        with self.assertRaisesRegex(RuntimeError,'resultado desconocido'):client.exchange('CAPS',timeout=2)
        self.assertEqual(sum(data.startswith(b'?OLED|') for data in port.writes),1)
        self.assertGreaterEqual(len(port.fan_commands),2)
    def test_wrong_capability_refuses_actions(self):
        port,client=self.client();port.bad_caps=True
        with self.assertRaisesRegex(RuntimeError,'capacidad esperada'):client.run()
        self.assertFalse(any(data.endswith(b'|OFF\n') for data in port.writes))
    def test_done_without_matching_acceptance_is_not_success(self):
        port,client=self.client();client.exchange('CAPS');port.done_only=True
        with self.assertRaisesRegex(RuntimeError,'sin aceptación'):client.exchange('OFF')
    def test_short_write_and_array_gate_failure_stop_before_retry(self):
        port,client=self.client();port.short=True
        with self.assertRaisesRegex(RuntimeError,'incompleta'):client.exchange('CAPS')
        port,client=self.client()
        def fail():raise RuntimeError('array not stopped')
        client.gate=fail
        with self.assertRaisesRegex(RuntimeError,'array not stopped'):client.run()
        self.assertFalse(port.writes)
    def test_oversized_noise_is_bounded_and_wrong_session_is_ignored(self):
        port,client=self.client();port.rx.extend(b'x'*2000+b'\n!OLED|1|aaaaaaaaaaaaaaaa|0000000000000001|ERROR|I2C\n')
        self.assertEqual(client.exchange('CAPS')[1],check.FIRMWARE)
        self.assertLessEqual(len(client.rx),512)
    def test_firmware_error_is_not_treated_as_completion(self):
        port,client=self.client();client.exchange('CAPS');port.state['thermal_alert_active']=True
        with self.assertRaisesRegex(RuntimeError,'ALERT_ACTIVE'):client.exchange('OFF')
        self.assertTrue(port.state['display_on'])
    def test_cli_requires_explicit_maintenance_and_stopped_array(self):
        with patch('sys.argv',['check','--port','/dev/serial/by-id/fake','--report','/tmp/not-written.json']),redirect_stdout(io.StringIO()),self.assertRaises(SystemExit):
            check.main()
        with patch('sys.argv',['check','--maintenance','--port','/dev/serial/by-id/fake','--report','/tmp/not-written.json']),patch.object(check,'maintenance_gate',side_effect=RuntimeError('STOPPED required')),self.assertRaisesRegex(RuntimeError,'STOPPED required'):
            check.main()
        self.assertFalse(Path('/tmp/not-written.json').exists())
    def test_daemon_lock_excludes_other_owner_without_truncating_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'daemon.lock';p.write_text('existing pid\n');p.chmod(0o600)
            with check.maintenance_lock(str(p)):
                with self.assertRaises(BlockingIOError),check.maintenance_lock(str(p)):pass
            self.assertEqual(p.read_text(),'existing pid\n')
            with check.maintenance_lock(str(p)):pass
    def test_daemon_lock_rejects_symlink_and_unsafe_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'daemon.lock';p.write_text('pid\n');p.chmod(0o666)
            with self.assertRaises(RuntimeError),check.maintenance_lock(str(p)):pass
            p.chmod(0o600);link=Path(tmp)/'link';link.symlink_to(p)
            with self.assertRaises(OSError),check.maintenance_lock(str(link)):pass

if __name__=='__main__':unittest.main()
