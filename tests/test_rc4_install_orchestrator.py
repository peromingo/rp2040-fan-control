"""Read-only safety checks of the explicit installation runner; no NAS access."""
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'tools/install_oled_controls_rc4.sh'

class InstallRunnerTests(unittest.TestCase):
    def test_shell_syntax(self):
        r=subprocess.run(['bash','-n',str(SCRIPT)],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)
    def test_no_arguments_or_install_flag_cannot_enter_maintenance(self):
        for args in ([],['--host','EXAMPLE_HOST','--port','/dev/serial/by-id/example']):
            r=subprocess.run(['bash',str(SCRIPT),*args],capture_output=True,text=True)
            self.assertEqual(r.returncode,2);self.assertIn('Uso:',r.stdout)
            self.assertNotIn('Registros:',r.stdout)
    def test_invalid_hash_or_port_fails_before_reading_nas_state(self):
        common=['--install','--host','EXAMPLE_HOST','--previous-install','/nonexistent',
                '--expected-base-sha256','bad','--expected-candidate-sha256','f'*64,'--port','/dev/serial/by-id/example']
        r=subprocess.run(['bash',str(SCRIPT),*common],capture_output=True,text=True)
        self.assertEqual(r.returncode,2);self.assertIn('Hashes privados no validos',r.stdout)
        self.assertNotIn('var.ini',r.stderr)
        common[common.index('bad')]='a'*64;common[-1]='/dev/ttyACM0'
        r=subprocess.run(['bash',str(SCRIPT),*common],capture_output=True,text=True)
        self.assertEqual(r.returncode,2);self.assertIn('puerto by-id',r.stdout)
    def test_verified_staging_precedes_atomic_replace_and_single_reset(self):
        s=SCRIPT.read_text()
        sequence=['/usr/local/sbin/rp2040-fan-control-webui stop',
                  '/usr/local/sbin/plugin install',
                  'fs cp :/main.py "$SAVE/main-device-before.py"',
                  'fs cp "$SAVE/candidate/main.py" :/main-oled-controls-rc1.pending.py',
                  'echo "$NEW_SHA  $SAVE/staged-readback.py" | sha256sum -c',
                  "os.rename('/main-oled-controls-rc1.pending.py','/main.py')",
                  'echo "$NEW_SHA  $SAVE/main-installed-readback.py" | sha256sum -c',
                  'machine.reset()', '/usr/local/sbin/rp2040-fan-control-webui start']
        positions=[s.index(item) for item in sequence]
        self.assertEqual(positions,sorted(positions));self.assertEqual(s.count('machine.reset()'),1)
        self.assertIn('disks-expected-rc4.json',s);self.assertNotIn('plugin remove',s)

if __name__=='__main__':unittest.main()
