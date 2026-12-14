"""Read-only maintenance gate: persistent disks + STOPPED + live fresh daemon.

Capture before stopping the daemon or entering BOOTSEL. Wait after application
return and daemon start. Never mounts, resets, starts arrays or changes hardware.
Baseline files contain private hardware identifiers and must not be published.
"""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

ARRAY = Path('/var/local/emhttp/var.ini')
STATUS = Path('/var/run/rp2040-fan-control/status.json')
TOOL_VERSION = '0.1.1'


def clean(value):
    return ' '.join((value or '').split()).casefold()


def verified_virtual_zram(name, sys_root=Path('/sys')):
    """Exclude only a kernel zram name resolving to its exact virtual path.

    Neither TYPE=disk, size zero, missing IDs nor the name alone is sufficient.
    An unavailable or different sysfs target is not silently excluded.
    """
    if not isinstance(name, str) or not re.fullmatch(r'zram[0-9]+', name):
        return False
    try:
        root = Path(sys_root).resolve(strict=True)
        actual = (root / 'class' / 'block' / name).resolve(strict=True)
        return actual == root / 'devices' / 'virtual' / 'block' / name
    except (OSError, RuntimeError):
        return False


def disk_ids(document, sys_root=Path('/sys')):
    devices = document.get('blockdevices')
    if not isinstance(devices, list):
        raise ValueError('Inventario de discos no reconocido.')
    identities = []
    for device in devices:
        if device.get('type') != 'disk':
            continue
        if verified_virtual_zram(device.get('name'), sys_root):
            continue
        wwn = clean(device.get('wwn'))
        serial, model = clean(device.get('serial')), clean(device.get('model'))
        if wwn:
            identities.append(('wwn', wwn))
        elif serial and model:
            identities.append(('serial-model', serial, model))
        else:
            raise ValueError('Disco sin identificador persistente; no se acepta por /dev/sdX.')
    if not identities or len(identities) != len(set(identities)):
        raise ValueError('Inventario vacío o identificadores duplicados.')
    return sorted(identities)


def inventory(timeout=5):
    result = subprocess.run(['lsblk', '--json', '--nodeps', '--output',
                             'NAME,TYPE,MODEL,SERIAL,WWN'], check=True,
                            capture_output=True, text=True, timeout=timeout)
    return disk_ids(json.loads(result.stdout))


def array_stopped(text):
    states = [line for line in text.splitlines() if line.startswith('mdState=')]
    return states == ['mdState="STOPPED"']


def process_alive(pid, proc=Path('/proc')):
    if type(pid) is not int or pid <= 0:
        return False
    try:
        args = (proc / str(pid) / 'cmdline').read_bytes().split(b'\0')
        return any(Path(os.fsdecode(arg)).name == 'rp2040_fan_control_webui_dev.py'
                   for arg in args if arg)
    except OSError:
        return False


def daemon_ready(status, now, alive=process_alive, version=None):
    try:
        daemon, serial = status['daemon'], status['serial']
        age, tx_age = now - status['timestamp'], serial['last_tx_age_seconds']
        return (daemon['state'] == 'running' and alive(daemon['pid'])
                and (version is None or daemon['version'] == version)
                and math.isfinite(age) and 0 <= age <= 15
                and type(tx_age) in (int, float) and math.isfinite(tx_age)
                and 0 <= tx_age <= 10 and serial['connected'] is True
                and serial['state'] == 'CONNECTED' and serial['fail_safe'] is False)
    except (KeyError, TypeError, ValueError):
        return False


def validate_baseline(data):
    if data.get('schema_version') != 1 or not isinstance(data.get('daemon_version'), str) or not data['daemon_version']:
        raise ValueError('Referencia no reconocida.')
    devices = data.get('devices')
    if not isinstance(devices, list) or not devices:
        raise ValueError('Referencia sin discos.')
    result = []
    for device in devices:
        if (not isinstance(device, (list, tuple)) or not device
                or device[0] not in ('wwn', 'serial-model')
                or len(device) != (2 if device[0] == 'wwn' else 3)
                or not all(isinstance(v, str) and v and v == clean(v) for v in device)):
            raise ValueError('Identificador de referencia no válido.')
        result.append(tuple(device))
    if len(result) != len(set(result)):
        raise ValueError('Referencia con identificadores duplicados.')
    return sorted(result)


def write_private(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
        json.dump(data, stream, indent=2)
        stream.write('\n')


def capture(path):
    if not array_stopped(ARRAY.read_text()):
        raise RuntimeError('Captura requiere array detenido antes de BOOTSEL.')
    status = json.loads(STATUS.read_text())
    if not daemon_ready(status, time.time()):
        raise RuntimeError('Captura requiere daemon activo, conectado y reciente.')
    devices = inventory()
    # Recheck state after enumeration; do not capture during an array transition.
    if not array_stopped(ARRAY.read_text()):
        raise RuntimeError('El estado del array cambió durante la captura.')
    data = {'schema_version': 1, 'captured_with': TOOL_VERSION,
            'daemon_version': status['daemon']['version'],
            'devices': devices, 'private_do_not_publish': True}
    write_private(path, data)
    return {'tool_version': TOOL_VERSION, 'captured_disks': len(devices),
            'private_baseline_created': True}


def wait_ready(baseline, timeout=120, interval=2, stable_samples=3,
               scan=inventory, state=lambda: ARRAY.read_text(),
               status=lambda: json.loads(STATUS.read_text()), alive=process_alive,
               monotonic=time.monotonic, wall=time.time, sleep=time.sleep):
    expected = validate_baseline(baseline)
    if (not math.isfinite(timeout) or timeout <= 0 or timeout > 600
            or not math.isfinite(interval) or interval <= 0 or interval > timeout
            or type(stable_samples) is not int or not 1 <= stable_samples <= 10):
        raise ValueError('Plazos o muestras estables no válidos.')
    start = monotonic()
    deadline = start + timeout
    consecutive = 0
    report = {'schema_version': 1, 'tool_version': TOOL_VERSION,
              'storage_ready': False, 'array_stopped': False,
              'daemon_ready': False, 'expected_disks': len(expected),
              'present_disks': 0, 'missing_disks': len(expected), 'extra_disks': 0,
              'stable_samples': 0, 'error': None}
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        try:
            present = scan(timeout=min(5, remaining))
            if not present or len(present) != len(set(present)):
                raise ValueError('Inventario vacío o ambiguo.')
            missing = Counter(expected) - Counter(present)
            extra = Counter(present) - Counter(expected)
            stopped = array_stopped(state())
            running = daemon_ready(status(), wall(), alive, baseline['daemon_version'])
            ready = not missing and not extra and stopped and running
            consecutive = consecutive + 1 if ready else 0
            report.update(array_stopped=stopped, daemon_ready=running,
                          present_disks=len(present), missing_disks=sum(missing.values()),
                          extra_disks=sum(extra.values()), stable_samples=consecutive, error=None)
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            consecutive = 0
            report.update(stable_samples=0, array_stopped=False, daemon_ready=False,
                          error='Consulta incompleta; no se declara listo.')
        if consecutive >= stable_samples and monotonic() <= deadline:
            report['storage_ready'] = True
            break
        sleep(max(0, min(interval, deadline - monotonic())))
    report['elapsed_seconds'] = round(monotonic() - start, 2)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--capture', type=Path)
    mode.add_argument('--wait', type=Path)
    parser.add_argument('--timeout', type=float, default=120)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if args.capture:
        if args.report:
            parser.error('--report solo corresponde a --wait')
        result = capture(args.capture)
        code = 0
    else:
        result = wait_ready(json.loads(args.wait.read_text()), timeout=args.timeout)
        if args.report:
            write_private(args.report, result)
        code = 0 if result['storage_ready'] else 2
    print(json.dumps(result, indent=2))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
