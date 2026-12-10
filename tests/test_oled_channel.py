"""Protocol/IPC integration without ports, production source execution or hardware."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from fan_control.oled_channel import OLEDChannel, FIRMWARE
from fan_control.ipc import RuntimeIPC, finalize_mode_request
from fan_control.serial_manager import SerialManager

class Clock:
    def __init__(self):self.now=100.0
    def __call__(self):return self.now
    def advance(self,n):self.now+=n

class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.clock=Clock();self.counter=0;self.lines=[]
        def token():self.counter+=1;return '%016x'%self.counter
        self.channel=OLEDChannel(self.clock,token);self.channel.connect()
    def send(self,line):self.lines.append(line);return True
    def reply(self,rid,body,session=None):
        self.channel.handle_line('!OLED|1|%s|%s|%s'%(session or self.channel.session,rid,body))
    def negotiate(self,wanted='ON',alert='0'):
        self.channel.service(self.send);rid=self.channel.queries['CAPS'][0]
        self.reply(rid,'CAPS|'+FIRMWARE+'|recover,on,off,status')
        self.clock.advance(2);self.channel.service(self.send);rid=self.channel.queries['STATUS'][0]
        self.reply(rid,'STATUS|%s|%s|ready|1|%s|10'%(wanted,wanted,alert))
    def request(self,command='RECOVER',wanted='ON',session=None):
        return {'request_id':'a'*32,'oled_command':command,'oled_session':session or self.channel.session,'expected_wanted':wanted}
    def test_unconfirmed_or_legacy_firmware_never_enables_or_sends_action(self):
        for _ in range(25):self.channel.service(self.send);self.clock.advance(2)
        self.assertFalse(self.channel.snapshot()['can_recover'])
        self.assertTrue(all(line.endswith('|CAPS\n') for line in self.lines))
        self.channel.submit(self.request('OFF'));self.channel.service(self.send)
        self.assertEqual(self.channel.result['outcome'],'rejected')
    def test_capability_then_status_required_before_controls(self):
        self.channel.service(self.send);rid=self.channel.queries['CAPS'][0]
        self.reply(rid,'CAPS|'+FIRMWARE+'|recover,on,off,status')
        self.assertFalse(self.channel.snapshot()['can_recover']);self.assertTrue(self.channel.snapshot()['supported'])
        self.clock.advance(2);self.channel.service(self.send);rid=self.channel.queries['STATUS'][0]
        self.reply(rid,'STATUS|OFF|OFF|ready|1|0|12')
        snap=self.channel.snapshot();self.assertTrue(snap['can_recover']);self.assertTrue(snap['can_power']);self.assertEqual(snap['wanted'],'OFF')
    def test_old_session_and_unsolicited_reply_are_ignored(self):
        self.channel.service(self.send);rid=self.channel.queries['CAPS'][0]
        self.reply(rid,'CAPS|'+FIRMWARE+'|recover,on,off,status',session='f'*16)
        self.reply('e'*16,'CAPS|'+FIRMWARE+'|recover,on,off,status')
        self.assertFalse(self.channel.snapshot()['supported'])
    def test_malformed_version_state_and_non_ascii_are_ignored(self):
        self.negotiate();self.clock.advance(2);self.channel.service(self.send);rid=self.channel.queries['STATUS'][0]
        for body in ('STATUS|ON|ON|ready|0|0|10','STATUS|ON|ON|unexpected|1|0|10','STATUS|ON|ON|ready|1|0|１２',
                     'STATUS|ON|ON|ready|1|0|'+('1'*13),'STATUS|ON|ON|ready|1|0|10|extra'):
            self.reply(rid,body)
        self.assertIn('STATUS',self.channel.queries)
    def test_action_requires_accepted_and_done_same_id_and_action(self):
        self.negotiate();self.channel.submit(self.request());self.channel.service(self.send)
        rid=self.channel.pending['wire_id'];self.reply(rid,'DONE|RECOVER')
        self.assertIsNone(self.channel.result)
        self.reply(rid,'ACCEPTED|RECOVER');self.assertEqual(self.channel.pending['phase'],'accepted')
        self.reply(rid,'DONE|ON');self.assertIsNone(self.channel.result)
        self.reply(rid,'DONE|RECOVER');self.assertTrue(self.channel.result['ok']);self.assertFalse(self.channel.snapshot()['fresh'])
    def test_pending_action_and_timeout_never_retransmit(self):
        self.negotiate();self.channel.submit(self.request());self.channel.service(self.send)
        count=len(self.lines)
        for _ in range(18):self.clock.advance(2);self.channel.service(self.send)
        self.assertEqual(len(self.lines),count);self.assertEqual(self.channel.result['outcome'],'unknown')
    def test_late_done_after_timeout_does_not_change_unknown_result(self):
        self.negotiate();self.channel.submit(self.request());self.channel.service(self.send)
        rid=self.channel.pending['wire_id'];self.reply(rid,'ACCEPTED|RECOVER');self.clock.advance(36)
        self.reply(rid,'DONE|RECOVER');self.assertFalse(self.channel.result['ok']);self.assertEqual(self.channel.result['outcome'],'unknown')
    def test_error_reply_is_terminal_without_inventing_power_state(self):
        self.negotiate();self.channel.submit(self.request('OFF'));self.channel.service(self.send)
        self.reply(self.channel.pending['wire_id'],'ERROR|I2C')
        self.assertFalse(self.channel.result['ok']);self.assertEqual(self.channel.snapshot()['powered'],None)
    def test_disconnect_reconnect_invalidates_state_and_does_not_retry_pending(self):
        self.negotiate();old=self.channel.session;self.channel.submit(self.request());self.channel.service(self.send)
        self.channel.disconnect();self.channel.connect()
        self.assertNotEqual(self.channel.session,old);self.assertEqual(self.channel.result['outcome'],'unknown')
        self.assertFalse(self.channel.snapshot()['can_recover']);self.assertIsNone(self.channel.pending)
    def test_queued_stale_session_state_and_physical_change_rejected(self):
        self.negotiate();self.channel.submit(self.request('OFF'));self.clock.advance(16);self.channel.service(self.send)
        self.assertEqual(self.channel.result['outcome'],'rejected')
        self.setUp();self.negotiate();self.channel.submit(self.request('OFF'));self.channel.state['wanted']='OFF';self.channel.service(self.send)
        self.assertFalse(self.channel.result['ok']);self.assertFalse(any(x.endswith('|OFF\n') for x in self.lines))
    def test_alert_blocks_power_but_allows_recovery(self):
        self.negotiate(alert='1');self.assertFalse(self.channel.snapshot()['can_power']);self.assertTrue(self.channel.snapshot()['can_recover'])
        self.channel.submit(self.request('OFF'));self.assertEqual(self.channel.result['outcome'],'rejected')
    def test_power_request_after_button_change_rejected_at_submission(self):
        self.negotiate(wanted='OFF');self.channel.submit(self.request('OFF',wanted='ON'))
        self.assertFalse(self.channel.result['ok']);self.assertIsNone(self.channel.pending)
    def test_busy_result_is_retained_and_no_second_request_is_accepted(self):
        self.negotiate();self.channel.submit(self.request('OFF'));self.assertFalse(self.channel.submit(self.request()))
        self.channel.disconnect();result=dict(self.channel.result);self.assertFalse(self.channel.submit(self.request()))
        self.assertEqual(self.channel.result,result)
    def test_status_becomes_unavailable_without_refresh(self):
        self.negotiate();self.clock.advance(16);self.assertFalse(self.channel.snapshot()['can_power'])
        self.assertIsNone(self.channel.snapshot()['powered'])
    def test_optional_write_failure_is_unknown_not_replayed(self):
        self.negotiate();self.channel.submit(self.request());self.channel.service(lambda line:False)
        self.assertEqual(self.channel.result['outcome'],'unknown');self.assertIsNone(self.channel.pending)

class IPCOLEDTests(unittest.TestCase):
    def payload(self):return {'schema_version':1,'request_id':'a'*32,'created_at':100,'action':'set_oled',
                             'oled_command':'OFF','oled_session':'1234567890abcdef','expected_wanted':'ON'}
    def test_oled_request_schema_replay_and_separate_mode_slot(self):
        with tempfile.TemporaryDirectory() as td,patch('fan_control.ipc.time.time',return_value=100):
            mode=RuntimeIPC(td);oled=RuntimeIPC(td,channel='oled');oled.ensure_runtime_dir()
            mode.command_path.write_text(json.dumps({'schema_version':1,'request_id':'b'*32,'created_at':100,'action':'set_mode','mode':'TURBO'}))
            oled.command_path.write_text(json.dumps(self.payload()))
            self.assertEqual(mode.take_mode_request()['mode'],'TURBO');self.assertEqual(oled.take_request()['oled_command'],'OFF')
            oled.command_path.write_text(json.dumps(self.payload()));self.assertIsNone(oled.take_request())
    def test_invalid_oled_fields_unknown_session_and_wrong_channel_rejected(self):
        for field,value in [('oled_command','TOGGLE'),('oled_session','0'*16),('expected_wanted',[]),('mode','TURBO')]:
            with self.subTest(field=field),tempfile.TemporaryDirectory() as td,patch('fan_control.ipc.time.time',return_value=100):
                oled=RuntimeIPC(td,channel='oled');oled.ensure_runtime_dir();p=self.payload();p[field]=value
                oled.command_path.write_text(json.dumps(p));self.assertIsNone(oled.take_request())
        with tempfile.TemporaryDirectory() as td,patch('fan_control.ipc.time.time',return_value=100):
            ipc=RuntimeIPC(td);ipc.ensure_runtime_dir();ipc.command_path.write_text(json.dumps(self.payload()));self.assertIsNone(ipc.take_mode_request())
    def test_oled_result_disk_failure_does_not_block_mode_or_retransmit(self):
        with tempfile.TemporaryDirectory() as td:
            mode=RuntimeIPC(td);oled=RuntimeIPC(td,channel='oled');oled.ensure_runtime_dir()
            result={'request_id':'a'*32,'oled_command':'OFF','ok':True,'outcome':'applied','message':'firmware done'}
            with patch.object(oled,'_atomic_json',side_effect=OSError('fixture storage')):
                self.assertFalse(oled.acknowledge_oled_request(result))
            mode.acknowledge_mode_request('b'*32,'TURBO')
            self.assertTrue(mode.result_path.exists());self.assertFalse(oled.result_path.exists())
            self.assertTrue(oled.retry_pending_result());self.assertEqual(json.loads(oled.result_path.read_text())['outcome'],'applied')

class SerialMuxTests(unittest.TestCase):
    def manager(self):return SerialManager(115200,2,15,10,30)
    def test_optional_traffic_cannot_refresh_thermal_watchdog(self):
        m=self.manager();m.port=type('Port',(),{'write':lambda self,data:len(data)})();m.connected=True;m.last_tx_ok=42
        self.assertTrue(m._send_oled('?OLED|1|'+'1'*16+'|'+'2'*16+'|CAPS\n'))
        self.assertEqual(m.last_tx_ok,42);self.assertFalse(m.fail_safe)
    def test_short_optional_write_disconnects_and_invalidates_channel(self):
        m=self.manager();m.port=type('Port',(),{'write':lambda self,data:1,'close':lambda self:None})();m.connected=True;m.last_tx_ok=42;m.oled.connect()
        self.assertFalse(m._send_oled('?OLED|1|'+'1'*16+'|'+'2'*16+'|CAPS\n'))
        self.assertTrue(m.fail_safe);self.assertIsNone(m.oled.session);self.assertEqual(m.last_tx_ok,42)
    def test_rx_limit_discards_oversized_lines_and_retains_later_mode(self):
        m=self.manager()
        class Port:
            data=b'X'*6000+b'\n!MODE|TURBO\n';sizes=[]
            @property
            def in_waiting(self):return len(self.data)
            def read(self,n):self.sizes.append(n);data=self.data[:n];self.data=self.data[n:];return data
        m.port=Port();self.assertEqual(m.read_mode_commands(),[]);self.assertEqual(m.read_mode_commands(),['TURBO'])
        self.assertLessEqual(max(m.port.sizes),4096);self.assertEqual(m.rx_buffer,'')

class NativeProtocolSimulation(unittest.TestCase):
    def test_ipc_serial_firmware_completion_and_mode_independence(self):
        from test_oled_commands_serial_check import DevicePort, check
        device=DevicePort();device.flush=lambda:None;device.close=lambda:None
        manager=SerialManager(115200,2,15,10,30);manager.port=device;manager.connected=True
        manager.oled=OLEDChannel(clock=device.monotonic);manager.oled.connect()
        def turn():
            # Artificial peripheral runs continuously while the host is between cycles.
            for _ in range(200):device.read(0)
            manager.read_mode_commands()
            self.assertTrue(manager.send(check.STARTUP.decode()))
            manager.service_oled()
        for _ in range(5):turn()
        self.assertTrue(manager.oled.snapshot()['can_power'])
        with tempfile.TemporaryDirectory() as td:
            mode=RuntimeIPC(td);oled=RuntimeIPC(td,channel='oled');oled.ensure_runtime_dir()
            request={'schema_version':1,'created_at':__import__('time').time(),'request_id':'a'*32,
                     'action':'set_oled','oled_command':'OFF','oled_session':manager.oled.session,'expected_wanted':'ON'}
            oled.command_path.write_text(json.dumps(request));manager.oled.submit(oled.take_request())
            turn()
            # A simultaneous mode request has its own request/result slots.
            mode.command_path.write_text(json.dumps({'schema_version':1,'created_at':__import__('time').time(),
                                                    'request_id':'b'*32,'action':'set_mode','mode':'TURBO'}))
            mr=mode.take_mode_request();self.assertEqual(mr['mode'],'TURBO')
            finalize_mode_request(mode,mr,'AUTO','TURBO',True,False)
            for _ in range(3):turn()
            self.assertTrue(oled.acknowledge_oled_request(manager.oled.result))
            self.assertEqual(json.loads(mode.result_path.read_text())['applied_mode'],'TURBO')
            self.assertEqual(json.loads(oled.result_path.read_text())['outcome'],'applied')
            self.assertFalse(device.screen.powered)
            self.assertEqual(device.fan_commands,[(100,100)]*len(device.fan_commands))


if __name__=='__main__':unittest.main()
