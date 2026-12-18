"""Passive observer checks using synthetic Unraid cache records only."""
import contextlib
import io
import json
import tempfile
import time
import unittest
from unittest.mock import patch
from pathlib import Path

from tools import observe_thermal_policy as observer
from tools.observe_thermal_policy import (
    cache_evidence, cache_power, classify, matches_identity, read_cache, warning_for,
)

IDENTITY = ('EXAMPLE MODEL   PADDED', 'EXAMPLE-001')


class PassiveObserverTests(unittest.TestCase):
    def test_identity_matching_handles_padded_model_and_rejects_other_serial(self):
        self.assertTrue(matches_identity({'id': 'EXAMPLE_MODEL_PADDED_EXAMPLE-001'}, IDENTITY))
        self.assertTrue(matches_identity({'model': 'EXAMPLE MODEL PADDED', 'serial': 'EXAMPLE-001'}, IDENTITY))
        self.assertFalse(matches_identity({'id': 'EXAMPLE_MODEL_PADDED_OTHER'}, IDENTITY))
        self.assertFalse(matches_identity({'device': 'sda', 'serial': 'EXAMPLE-001'}, IDENTITY))

    def test_ini_quotes_and_standby_marker(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / 'disks.ini'
            path.write_text('["disk1"]\nid="EXAMPLE_MODEL_PADDED_EXAMPLE-001"\ntemp="*"\ndevice="sda"\n')
            result = cache_evidence(read_cache(path, path.stat().st_mtime + 5), IDENTITY)
            self.assertEqual(result, ('STBY', None, 5, 'disks.ini'))

    def test_power_hint_active_unknown_and_contradiction(self):
        self.assertEqual(cache_power({'temp': '38'}), ('ACTIVE', 38))
        self.assertEqual(cache_power({'temp': '0'}), ('UNKNOWN', None))
        self.assertEqual(cache_power({'temp': '*', 'spundown': '0'}), ('UNKNOWN', None))
        self.assertEqual(cache_power({'temp': '38', 'spundown': '1'}), ('UNKNOWN', 38))

    def test_missing_identity_or_disagreeing_caches_are_unknown(self):
        entry = {'id': 'EXAMPLE_MODEL_PADDED_EXAMPLE-001', 'temp': '*'}
        self.assertEqual(cache_evidence([], IDENTITY), ('UNKNOWN', None, None, 'sin coincidencia'))
        rows = [('disks.ini', 1, entry), ('devs.ini', 2, {**entry, 'temp': '38'})]
        self.assertEqual(cache_evidence(rows, IDENTITY), ('UNKNOWN', None, None, 'cachés discrepantes'))

    def test_current_warning_exact_identity(self):
        label = '%s (%s)' % IDENTITY
        self.assertEqual(warning_for(['HDD sin temperatura SMART válida: ' + label], IDENTITY), 'SIN_SMART')
        self.assertEqual(warning_for(['HDD configurado ausente: ' + label], IDENTITY), 'AUSENTE')
        self.assertEqual(warning_for(['HDD sin temperatura SMART válida: other'], IDENTITY), 'SIN_AVISO')

    def test_hypothetical_standby_never_claims_actual_freshness(self):
        self.assertEqual(classify('SIN_SMART', 'STBY', 5, 100), ('unknown_no_temperature', 'standby'))
        self.assertEqual(classify('SIN_SMART', 'ACTIVE', 5, 100), ('unknown_no_temperature', 'active_no_temperature'))
        for age in (30, -1, None):
            self.assertEqual(classify('SIN_SMART', 'STBY', age, 100), ('unknown_no_temperature', 'no evaluable'))

    def test_warning_absent_and_no_warning_stay_distinct(self):
        self.assertEqual(classify('AUSENTE', 'STBY', 5, 100), ('absent', 'absent'))
        self.assertEqual(classify('SIN_AVISO', 'ACTIVE', 1, 100)[1], 'no evaluable')

    def test_complete_passive_sample_leaves_source_files_untouched(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            runtime = root / 'runtime'
            runtime.mkdir()
            config = root / 'config.json'
            config.write_text(json.dumps({'schema_version': 1, 'fans': {
                'fan1': {'disks': [{'model': IDENTITY[0], 'serial': IDENTITY[1]}], 'use_cpu': False},
                'fan2': {'disks': [], 'use_cpu': True},
            }}))
            status = runtime / 'status.json'
            status.write_text(json.dumps({'schema_version': 1, 'timestamp': time.time(),
                'daemon': {'state': 'running', 'version': '0.8.2', 'pid': 1234},
                'history_session': 'example-session', 'serial': {'state': 'CONNECTED', 'fail_safe': False}, 'mode': 'AUTO',
                'source_warnings': {'fan1': ['HDD sin temperatura SMART válida: %s (%s)' % IDENTITY], 'fan2': []},
                'fans': {'fan1': {'temperature_c': None, 'command_percent': 100, 'target_percent': 100},
                         'fan2': {'temperature_c': 35, 'command_percent': 35, 'target_percent': 35}},
                'cpu_temperature_c': 35,
            }))
            history = runtime / 'history.json'
            history.write_text(json.dumps({'schema_version': 1, 'session': 'example-session', 'interval_seconds': 30, 'samples': [[100, None, 100, 100, 35, 35, 35]]}))
            ini = root / 'disks.ini'
            ini.write_text('["disk1"]\nid="EXAMPLE_MODEL_PADDED_EXAMPLE-001"\ntemp="*"\n')
            array = root / 'var.ini'
            array.write_text('mdState="STARTED"\n')
            files = [config, status, history, ini, array]
            original = [path.read_bytes() for path in files]
            now = 100.0

            def clock():
                return now

            def sleep(seconds):
                nonlocal now
                now += seconds

            real_tempfile = tempfile.NamedTemporaryFile
            def private_csv(**kwargs):
                return real_tempfile(**dict(kwargs, dir=root))

            output = io.StringIO()
            with patch.multiple(observer, BASE=root, RUNTIME=runtime, CACHES=(ini,), ARRAY=array), \
                    patch.object(observer.time, 'monotonic', clock), patch.object(observer.time, 'sleep', sleep), \
                    patch.object(observer.tempfile, 'NamedTemporaryFile', private_csv), contextlib.redirect_stdout(output):
                observer.observe(1 / 60, 5)
            self.assertIn('reposo hipotético con caché reciente 1', output.getvalue())
            self.assertIn('misma sesión y PID: True', output.getvalue())
            self.assertEqual([path.read_bytes() for path in files], original)
            csv_files = list(root.glob('thermal-policy-*.csv'))
            self.assertEqual(len(csv_files), 1)
            self.assertIn('unknown_no_temperature,standby,', csv_files[0].read_text())


if __name__ == '__main__':
    unittest.main()
