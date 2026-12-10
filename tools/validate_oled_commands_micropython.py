"""Validate public OLED command addon in pinned Unix MicroPython with fake IO."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
RECOVERY=ROOT/'firmware/candidates/oled-recovery-rc1/oled_recovery.py'
COMMANDS=ROOT/'firmware/candidates/oled-controls-rc1/oled_commands.py'
CHECKS=ROOT/'tests/micropython/oled_commands_checks.py'
CHECK_COUNT=19

def validate(binary):
    parts=[]
    for addon in (RECOVERY,COMMANDS):
        source=addon.read_bytes()
        expected=(addon.parent/(addon.name+'.sha256')).read_text().split()[0]
        if hashlib.sha256(source).hexdigest()!=expected:
            raise ValueError('Public OLED addon checksum mismatch.')
        parts.append(source)
    with tempfile.TemporaryDirectory(prefix='rp2040-oled-commands-runtime-') as tmp:
        script=Path(tmp)/'checks.py';script.write_bytes(b'\n'.join(parts)+b'\n'+CHECKS.read_bytes())
        result=subprocess.run([str(Path(binary).resolve(strict=True)),str(script)],
                              check=False,capture_output=True,text=True,timeout=20)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
    if 'OLED_COMMANDS_MICROPYTHON_OK '+str(CHECK_COUNT) not in result.stdout.splitlines():
        raise RuntimeError('MicroPython OLED command checks incomplete: '+result.stdout[-300:])
    return {'candidate':'0.1.0-oled-controls-rc1','runtime':'MicroPython 1.29.0 Unix',
            'checks':CHECK_COUNT,'real_i2c_tested':False,'board_accessed':False,
            'private_main_executed':False,'addon_sha256':expected}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--micropython',required=True)
    args=parser.parse_args();print(json.dumps(validate(args.micropython),indent=2))

if __name__=='__main__': main()
