"""Run public powerfix/model in pinned Unix MicroPython; no private/board execution."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('powerfix_builder',ROOT/'tools/prepare_oled_powerfix_candidate.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
CHECKS=ROOT/'tests/micropython/oled_powerfix_checks.py'

def validate(binary):
    source=builder.ADDON.read_bytes()
    expected=(builder.ADDON.parent/'oled_recovery.py.sha256').read_text().split()[0]
    if builder.digest(source)!=expected:raise ValueError('Powerfix checksum mismatch')
    commands=builder.OLD_COMMANDS.read_bytes()
    if builder.digest(commands)!=builder.OLD_COMMANDS_SHA:raise ValueError('Command reference changed')
    public=source+b'\n'+builder.patched_command_class(commands.decode()).encode()+b'\n'+CHECKS.read_bytes()
    with tempfile.TemporaryDirectory(prefix='rp2040-powerfix-runtime-') as td:
        p=Path(td)/'checks.py';p.write_bytes(public)
        r=subprocess.run([str(Path(binary).resolve(strict=True)),str(p)],capture_output=True,text=True,timeout=20)
    if r.returncode or 'OLED_POWERFIX_MICROPYTHON_OK 10' not in r.stdout.splitlines():
        raise RuntimeError(r.stdout+r.stderr)
    return {'candidate':'0.1.0-oled-powerfix-rc1','runtime':'MicroPython 1.29.0 Unix','checks':10,
            'stateful_controller_model':True,'hardware_tested':False,'private_main_executed':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--micropython',required=True)
    args=parser.parse_args();print(json.dumps(validate(args.micropython),indent=2))
if __name__=='__main__':main()
