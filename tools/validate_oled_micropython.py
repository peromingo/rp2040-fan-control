"""Validate only the public OLED adapter in isolated Unix MicroPython, fake IO.

Never imports/executes the private main.py and never accesses a board or serial.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
ADDON=ROOT/'firmware/candidates/oled-recovery-rc1/oled_recovery.py'
CHECKS=ROOT/'tests/micropython/oled_checks.py'

def validate(binary):
    source=ADDON.read_bytes()
    expected=(ADDON.parent/'oled_recovery.py.sha256').read_text().split()[0]
    if hashlib.sha256(source).hexdigest()!=expected:
        raise ValueError('OLED addon checksum mismatch.')
    with tempfile.TemporaryDirectory(prefix='rp2040-oled-runtime-') as tmp:
        script=Path(tmp)/'checks.py';script.write_bytes(source+b'\n'+CHECKS.read_bytes())
        result=subprocess.run([str(Path(binary).resolve(strict=True)),str(script)],
                              check=True,capture_output=True,text=True,timeout=20)
    if 'OLED_MICROPYTHON_OK 16' not in result.stdout.splitlines():
        raise RuntimeError('MicroPython OLED checks incomplete.')
    return {'candidate':'0.1.0-oled-recovery-rc1','runtime':'MicroPython 1.29.0 Unix',
            'checks':16,'real_i2c_tested':False,'board_accessed':False,
            'private_main_executed':False,'addon_sha256':expected}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--micropython',required=True)
    args=parser.parse_args();print(json.dumps(validate(args.micropython),indent=2))

if __name__=='__main__':main()
