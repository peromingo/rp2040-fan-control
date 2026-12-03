"""Identity-only candidate: fake streams and an artificial receiver, no device IO."""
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
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

addon = load('identity_candidate', ROOT/'firmware/candidates/identity-rc1/identity.py')
builder = load('identity_builder', ROOT/'tools/prepare_identity_candidate.py')

class Clock:
    @staticmethod
    def ticks_diff(a, b):
        return ((a-b+32768) % 65536)-32768

class Stream:
    def __init__(self):self.writes=[];self.result='full'
    def write(self, data):
        self.writes.append(data)
        if isinstance(self.result, Exception):raise self.result
        return len(data) if self.result == 'full' else self.result

class Poll:
    def __init__(self):self.events=[];self.timeouts=[];self.unregistered=[]
    def register(self, stream, mask):self.stream=stream;self.mask=mask
    def poll(self, timeout):
        self.timeouts.append(timeout)
        if isinstance(self.events, Exception):raise self.events
        return self.events
    def unregister(self, stream):self.unregistered.append(stream)

class Select:
    POLLIN=1;POLLOUT=4;POLLERR=8;POLLHUP=16
    def __init__(self):self.instance=Poll()
    def poll(self):return self.instance

class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.stream=Stream();self.select=Select()
        self.identity=addon.RP2040IdentityQuery(self.stream,Clock,self.select,types.SimpleNamespace(version=(1,29,0,'')))
        self.select.instance.events=[(self.stream,Select.POLLOUT,'optional extra')]

    def test_silent_without_query(self):self.assertEqual(self.stream.writes,[])

    def test_version_runtime_and_capability_are_bounded_ascii(self):
        self.assertTrue(self.identity.handle('?IDENTITY',0))
        line=self.stream.writes[0]
        self.assertEqual(line,'!IDENTITY|rp2040-fan-control|fw=0.1.0-identity-rc1|proto=1|mp=1.29.0|caps=identity\n')
        self.assertLessEqual(len(line),128)
        self.assertTrue(line.isascii());self.assertNotIn('ACK',line)

    def test_legacy_and_near_match_queries_are_not_consumed(self):
        for cmd in ('?identity','?IDENTITY ',' ?IDENTITY','?IDENTITY\n','?IDENTITY@100,100',
                    '!MODE|TURBO','CONTROL@30,40','',None):
            with self.subTest(cmd=cmd):self.assertFalse(self.identity.handle(cmd,0))
        self.assertFalse(self.stream.writes)

    def test_rate_limit_and_exact_boundary(self):
        for now in range(1000):self.assertTrue(self.identity.handle('?IDENTITY',now))
        self.assertEqual(len(self.stream.writes),1)
        self.identity.handle('?IDENTITY',1000)
        self.assertEqual(len(self.stream.writes),2)
        self.assertEqual(self.select.instance.timeouts,[0,0])

    def test_busy_stream_never_waits_or_retries_in_same_turn(self):
        self.select.instance.events=[]
        self.identity.handle('?IDENTITY',0)
        self.identity.handle('?IDENTITY',999)
        self.assertEqual(self.select.instance.timeouts,[0]);self.assertFalse(self.stream.writes)
        self.identity.handle('?IDENTITY',1000)
        self.assertEqual(self.select.instance.timeouts,[0,0])

    def test_tick_wrap_preserves_rate_limit(self):
        self.identity.handle('?IDENTITY',65500)
        self.identity.handle('?IDENTITY',200)
        self.assertEqual(len(self.stream.writes),1)
        self.identity.handle('?IDENTITY',964)
        self.assertEqual(len(self.stream.writes),2)

    def test_poll_registration_failure_only_disables_identity(self):
        select=Select();select.instance.register=lambda *args:(_ for _ in ()).throw(OSError('unsupported'))
        identity=addon.RP2040IdentityQuery(self.stream,Clock,select,types.SimpleNamespace(version=(1,29,0)))
        self.assertTrue(identity.handle('?IDENTITY',0));self.assertFalse(self.stream.writes)
        self.assertFalse(identity.handle('CONTROL@30,40',0))

    def test_poll_error_disables_without_escaping(self):
        self.select.instance.events=OSError('disconnected')
        self.assertTrue(self.identity.handle('?IDENTITY',0))
        self.assertIsNone(self.identity.poller)
        self.assertEqual(self.select.instance.unregistered,[self.stream])

    def test_hangup_or_error_prevents_write_even_with_pollout(self):
        for flag in (Select.POLLHUP,Select.POLLERR):
            with self.subTest(flag=flag):
                self.setUp();self.select.instance.events=[(self.stream,flag|Select.POLLOUT)]
                self.identity.handle('?IDENTITY',0)
                self.assertFalse(self.stream.writes);self.assertIsNone(self.identity.poller)

    def test_partial_or_failed_write_is_not_retried(self):
        for result in (0,5,None,OSError('write failed')):
            with self.subTest(result=result):
                self.setUp();self.stream.result=result
                self.identity.handle('?IDENTITY',0);self.identity.handle('?IDENTITY',2000)
                self.assertEqual(len(self.stream.writes),1);self.assertIsNone(self.identity.poller)

    def test_no_gpio_pwm_reset_or_import_dependency_in_addon(self):
        tree=ast.parse(builder.ADDON.read_text())
        self.assertFalse(any(isinstance(n,(ast.Import,ast.ImportFrom)) for n in ast.walk(tree)))
        calls={n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)}
        self.assertFalse(calls & {'Pin','PWM','reset','bootloader','duty_u16','sleep','sleep_ms','WDT'})

    def test_published_addon_checksum_and_manifest_match(self):
        candidate=builder.ADDON.parent
        digest=hashlib.sha256(builder.ADDON.read_bytes()).hexdigest()
        self.assertEqual((candidate/'identity.py.sha256').read_text(),digest+'  identity.py\n')
        manifest=json.loads((candidate/'manifest.json').read_text())
        self.assertEqual(manifest['sha256'],digest)
        self.assertFalse(manifest['installed']);self.assertFalse(manifest['ack_implemented'])

    def test_real_rc3_receiver_ignores_fragmented_identity_and_retains_modes(self):
        from fan_control.serial_manager import SerialManager
        class Port:
            data=b'!IDENTITY|rp2040-fan-control|fw=0.1.0-identity-rc1'
            @property
            def in_waiting(self):return len(self.data)
            def read(self, size):
                result=self.data[:size];self.data=self.data[size:];return result
        manager=object.__new__(SerialManager)
        manager.port=Port();manager.rx_buffer=''
        with patch.object(manager,'mark_disconnected') as disconnected:
            self.assertEqual(manager.read_mode_commands(),[])
            manager.port.data=b'|proto=1|mp=1.29.0|caps=identity\n!MODE|TURBO\n!MODE|AUTO\n'
            self.assertEqual(manager.read_mode_commands(),['TURBO','AUTO'])
            self.assertEqual(manager.rx_buffer,'');disconnected.assert_not_called()

# Artificial source fixture; it is not the board's private program.
BASE = '''import machine, time, framebuf, sys, uselect
accepted = []
last_valid_packet = -1
try:
    SERIAL_FRAME_MAX_CHARS = 512
    SERIAL_BYTES_PER_CYCLE = 64
    def process(cmd, now):
        global last_valid_packet
        if True:
            if True:
                if True:
                    # No modificar estado hasta validar la trama completa.
                    if cmd and cmd.startswith("CONTROL@"):
                        accepted.append(cmd)
                        last_valid_packet = now
except Exception:
    raise
'''.encode()

class BuilderTests(unittest.TestCase):
    def build(self, source=BASE):return builder.prepare(source,hashlib.sha256(source).hexdigest())

    def test_rejects_bad_hash_before_parsing(self):
        with self.assertRaises(ValueError):builder.prepare(BASE,'0'*64)
        with self.assertRaises(ValueError):builder.prepare(BASE,'not-a-hash')

    def test_base_input_unchanged_and_output_deterministic(self):
        original=bytes(BASE);self.assertEqual(self.build(),self.build());self.assertEqual(BASE,original)
        self.assertEqual(self.build().count(b'class RP2040IdentityQuery:'),1)

    def test_repeated_application_is_rejected(self):
        with self.assertRaises(ValueError):self.build(self.build())

    def test_unrecognized_limits_and_imports_are_rejected(self):
        for source in (BASE.replace(b'512',b'1024'),BASE.replace(b'64',b'128'),BASE.replace(b'uselect',b'select')):
            with self.subTest(source=source),self.assertRaises(ValueError):self.build(source)

    def test_missing_or_duplicate_hook_is_rejected(self):
        marker=builder.MARKER.encode()
        for source in (BASE.replace(marker,b'# different'),BASE+b'\n'+marker+b'\n'):
            with self.subTest(source=source),self.assertRaises(ValueError):self.build(source)

    def test_optional_query_does_not_count_as_control_or_refresh_timer(self):
        select=Select();stream=Stream();select.instance.events=[(stream,Select.POLLOUT)]
        sys_stub=types.ModuleType('sys');sys_stub.stdout=stream;sys_stub.implementation=types.SimpleNamespace(version=(1,29,0))
        clock=types.ModuleType('time');clock.ticks_diff=Clock.ticks_diff
        modules={'machine':types.ModuleType('machine'),'framebuf':types.ModuleType('framebuf'),
                 'sys':sys_stub,'time':clock,'uselect':select}
        env={}
        with patch.dict(sys.modules,modules):exec(compile(self.build(),'<artificial identity fixture>','exec'),env)
        env['process']('CONTROL@30,40',100)
        env['process']('?IDENTITY',200)
        self.assertEqual(env['accepted'],['CONTROL@30,40']);self.assertEqual(env['last_valid_packet'],100)
        self.assertEqual(len(stream.writes),1)
        env['process']('CONTROL@40,50',300)
        self.assertEqual(env['last_valid_packet'],300)

    def test_cli_stages_private_files_without_executing_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'input.py';source.write_bytes(BASE)
            out=Path(tmp)/'candidate'
            args=['prepare','--input',str(source),'--expected-sha256',hashlib.sha256(BASE).hexdigest(),'--output',str(out)]
            with patch.object(sys,'argv',args):self.assertEqual(builder.main(),0)
            data=json.loads((out/'manifest.json').read_text())
            self.assertTrue(data['base_ast_preserved']);self.assertFalse(data['installed'])
            self.assertEqual((out/'main.py').stat().st_mode & 0o777,0o600)
            self.assertEqual(out.stat().st_mode & 0o777,0o700)
            self.assertEqual(source.read_bytes(),BASE)
            with patch.object(sys,'argv',args),self.assertRaises(FileExistsError):builder.main()

    def test_cli_refuses_private_output_in_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'input.py';source.write_bytes(BASE)
            out=ROOT/'identity-private-output-must-not-exist'
            args=['prepare','--input',str(source),'--expected-sha256',hashlib.sha256(BASE).hexdigest(),'--output',str(out)]
            with patch.object(sys,'argv',args),self.assertRaises(SystemExit):builder.main()
            self.assertFalse(out.exists())

if __name__ == '__main__':unittest.main()
