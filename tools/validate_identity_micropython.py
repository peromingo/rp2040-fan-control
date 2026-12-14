"""Run only the public identity addon in a supplied isolated Unix MicroPython.

Does not import or execute the private generated main.py, access USB or GPIO,
open a serial client, change firmware, or operate the NAS.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / 'firmware/candidates/identity-rc1/identity.py'
CHECKS = ROOT / 'tests/micropython/identity_checks.py'


def validate(binary):
    data = ADDON.read_bytes()
    expected = (ADDON.parent / 'identity.py.sha256').read_text().split()[0]
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('Identity addon checksum mismatch.')
    program = data + b'\n' + CHECKS.read_bytes()
    with tempfile.TemporaryDirectory(prefix='rp2040-identity-runtime-') as tmp:
        script = Path(tmp) / 'checks.py'
        script.write_bytes(program)
        result = subprocess.run([str(Path(binary).resolve(strict=True)), str(script)],
                                capture_output=True, text=True, timeout=20, check=True)
    marker = 'IDENTITY_MICROPYTHON_OK 18'
    if marker not in result.stdout.splitlines():
        raise RuntimeError('MicroPython validation did not complete all checks.')
    response = '!IDENTITY|rp2040-fan-control|fw=0.1.0-identity-rc1|proto=1|mp=1.29.0|caps=identity'
    if response not in result.stdout.splitlines():
        raise RuntimeError('Native Unix stdout identity response missing.')
    return {'schema_version': 1, 'candidate': '0.1.0-identity-rc1',
            'runtime': 'MicroPython 1.29.0 Unix', 'checks': 18,
            'native_unix_stdout_pollout_passed': True,
            'rp2040_usb_stdout_tested': False, 'board_accessed': False,
            'private_main_executed': False, 'addon_sha256': expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--micropython', required=True)
    args = parser.parse_args()
    print(json.dumps(validate(args.micropython), indent=2))


if __name__ == '__main__':
    main()
