"""Restore only a pinned, structurally valid snapshot identical to current flash.

Physical BOOTSEL entry only. No automatic reboot after an unverified write.
All device actions must be run during Unraid maintenance with external cooling.
"""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
import struct
import subprocess
import sys
import time

CONTROLLER_VERSION = "0.2.2"
FLASH_BYTES = 2 * 1024 * 1024


def decode_snapshot(data, expected_sha=None):
    if expected_sha and hashlib.sha256(data).hexdigest() != expected_sha:
        raise ValueError('El SHA-256 no coincide con la copia externa verificada.')
    count = FLASH_BYTES // 256
    if len(data) != count * 512:
        raise ValueError('El UF2 no tiene el tamaño esperado para 2 MiB de flash.')
    parts = []
    for number in range(count):
        block = data[number * 512:(number + 1) * 512]
        fields = struct.unpack_from('<8I', block)
        first, second, flags, address, size, index, total, family = fields
        tail = struct.unpack_from('<I', block, 508)[0]
        if (first, second, tail) != (0x0a324655, 0x9e5d5157, 0x0ab16f30):
            raise ValueError('Cabecera o final UF2 inválidos.')
        if (flags, family, size, index, total, address) != (
                0x2000, 0xe48bff56, 256, number, count, 0x10000000 + number * 256):
            raise ValueError('Familia, cobertura, orden o tamaño UF2 inesperados.')
        parts.append(block[32:288])
    return b''.join(parts)


class MaintenanceGuard:
    """Strict STOPPED entry; permit only the observed BOOTSEL error afterwards."""
    def __init__(self, state_path, mounts_path='/proc/self/mountinfo'):
        self.state_path = Path(state_path)
        self.mounts_path = Path(mounts_path)
        self.initial_stopped = False
        self.verified_bootsel = False
        self.transient_error_accepted = False

    def no_data_mounts(self):
        for line in self.mounts_path.read_text().splitlines():
            fields = line.split()
            if len(fields) < 10 or '-' not in fields:
                raise RuntimeError('No se puede interpretar la lista de montajes.')
            separator = fields.index('-')
            if separator + 2 >= len(fields):
                raise RuntimeError('Información de montaje incompleta.')
            mountpoint, source = fields[4], fields[separator + 2]
            filesystem = fields[separator + 1]
            remote_or_virtual = {'cifs', 'smb3', 'nfs', 'nfs4', 'fuse.shfs', 'autofs'}
            auxiliary_tmpfs = (filesystem == 'tmpfs' and mountpoint in {
                '/mnt/disks', '/mnt/remotes', '/mnt/addons', '/mnt/rootshare'
            })
            local_data = (mountpoint.startswith('/mnt/')
                          and filesystem not in remote_or_virtual and not auxiliary_tmpfs)
            if (local_data or re.match(r'^/mnt/disk[0-9]+(?:/|$)', mountpoint)
                    or re.match(r'^/dev/(?:mapper/)?md(?:[0-9]+(?:p[0-9]+)?|/[^/]+)$', source)):
                raise RuntimeError('Hay un volumen local de datos montado; no se continúa: ' + mountpoint)

    def allow_bootsel_error(self):
        if not self.initial_stopped:
            raise RuntimeError('No existe una comprobación inicial de array detenido.')
        self.verified_bootsel = True

    def __call__(self):
        states = [line for line in self.state_path.read_text().splitlines()
                  if line.startswith('mdState=')]
        if len(states) != 1:
            raise RuntimeError('Estado del array ambiguo o ausente.')
        state = states[0]
        if state == 'mdState="STOPPED"':
            self.no_data_mounts()
            self.initial_stopped = True
            return
        if (state == 'mdState="ERROR:TOO_MANY_MISSING_DISKS"'
                and self.initial_stopped and self.verified_bootsel):
            self.no_data_mounts()
            self.transient_error_accepted = True
            return
        raise RuntimeError('Estado del array no autorizado para esta fase: ' + state)


def permit_verified_bootsel(guard):
    method = getattr(guard, 'allow_bootsel_error', None)
    if method:
        method()


class Board:
    def __init__(self, port, pico, expected_flash_id):
        self.expected_flash_id = int(expected_flash_id, 16)
        if not 0 < self.expected_flash_id < (1 << 64):
            raise ValueError('Identificador de flash de 64 bits inválido.')
        self.boot_descriptor = None
        self.boot_location = None
        self.port = Path(port)
        if not self.port.is_char_device():
            raise RuntimeError('El puerto inicial no es un dispositivo serie válido.')
        self.pico = str(Path(pico).resolve(strict=True))
        node = (Path('/sys/class/tty') / self.port.resolve(strict=True).name / 'device').resolve(strict=True)
        self.usb = next(p for p in (node, *node.parents) if (p / 'idVendor').is_file())
        self.original = self.descriptor()
        if self.original[0] != '2e8a' or self.original[1] == '0003' or not self.original[2]:
            raise RuntimeError('Dispositivo inicial inesperado; no pulses BOOTSEL.')

    def descriptor(self):
        return tuple((self.usb / name).read_text().strip().lower()
                     for name in ('idVendor', 'idProduct', 'serial'))

    def state(self):
        try:
            return self.descriptor()
        except OSError:
            return None

    def is_boot(self):
        state = self.state()
        if state is None or state[:2] != ('2e8a', '0003'):
            return False
        # BOOTSEL and MicroPython may report different USB serial numbers.
        # Lock this descriptor only after the hardware flash ID is verified.
        return self.boot_descriptor is None or state == self.boot_descriptor

    def is_original(self):
        return self.state() == self.original and self.port.is_char_device()

    def wait_boot(self):
        print('PREPARADO: pulsa una vez BOOTSEL en la X4 y suéltalo. Tienes 120 segundos.', flush=True)
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            if self.is_boot():
                return
            time.sleep(0.25)
        raise RuntimeError('No se detectó el BOOTSEL esperado. No pulses el botón ahora.')

    def verify_identity(self, log):
        location = self.usb_location()
        text = self.command(['info', '-d'], log, timeout=20)
        identity = re.search(r'flash id:\s*0x([0-9a-f]+)\b', text, re.I)
        chip = re.search(r'^\s*type:\s*RP2040\s*$', text, re.M | re.I)
        size = re.search(r'^\s*flash size:\s*2048K\s*$', text, re.M | re.I)
        if (not identity or int(identity.group(1), 16) != self.expected_flash_id
                or not chip or not size or self.usb_location() != location):
            self.boot_descriptor = None
            self.boot_location = None
            raise RuntimeError('La flash física, tipo o capacidad no coincide; no se escribe ni se reinicia.')
        self.boot_descriptor = self.descriptor()
        self.boot_location = location

    def usb_location(self):
        return (str(int((self.usb / 'busnum').read_text())),
                str(int((self.usb / 'devnum').read_text())))

    def target(self):
        if not self.is_boot():
            raise RuntimeError('Cambió la identidad USB. Se cancela la operación.')
        bus, address = self.usb_location()
        if self.boot_location is not None and (bus, address) != self.boot_location:
            raise RuntimeError('Cambió la dirección USB del dispositivo verificado.')
        # picotool 2.3.1 interprets --ser as the FLASH ID for RP2040 BOOTSEL,
        # not its USB serial descriptor. Use the proven bus/address selection;
        # verify_identity separately validates flash ID, chip and capacity.
        return ['--bus', bus, '--address', address, '--vid', '0x2e8a',
                '--pid', '0x0003']

    def command(self, args, log, timeout=180):
        if not args or args[0] not in ('info', 'save', 'load', 'reboot'):
            raise ValueError('Operación de picotool no autorizada.')
        if args[0] != 'info' and self.boot_descriptor is None:
            raise RuntimeError('Primero debe verificarse el identificador físico de flash.')
        command = [self.pico, *args, *self.target()]
        print('picotool ' + ' '.join(args), flush=True)
        with Path(log).open('w') as stream:
            completed = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                       timeout=timeout, check=False)
        print(Path(log).read_text(), flush=True)
        if completed.returncode:
            raise RuntimeError('picotool falló; consulta el log de esa operación.')
        return Path(log).read_text()

    def return_to_application(self, output, stopped):
        deadline = time.monotonic() + 25
        rebooted = False
        while time.monotonic() < deadline:
            if self.is_original():
                return True
            if self.is_boot() and not rebooted:
                self.verify_identity(output / 'identity-return.log')
                permit_verified_bootsel(stopped)
                stopped()
                self.command(['reboot', '-a'], output / 'reboot.log', timeout=20)
                rebooted = True
            time.sleep(0.5)
        return False


def restore(board, snapshot, output, stopped, write=False):
    """Default is a read-only rehearsal; writing requires an explicit option."""
    print("MODO: " + ("RESTAURACIÓN CON ESCRITURA" if write else "ENSAYO SIN ESCRITURA"), flush=True)
    report = {'controller_version': CONTROLLER_VERSION, 'operation': 'write-same-snapshot' if write else 'read-only-rehearsal',
              'cycle_check_complete': False, 'entered_bootsel': False,
              'entry_flash_id_verified': False, 'second_flash_id_verified': False, 'before_read_matches_snapshot': False,
              'write_may_have_started': False, 'load_verified': False,
              'after_read_matches_snapshot': False, 'returned_to_application': False,
              'complete': False, 'error': None}
    target_raw = decode_snapshot(snapshot)
    pinned = output / 'restore-input.uf2'
    pinned.write_bytes(snapshot)
    pinned.chmod(0o400)
    safe_to_reboot = True
    try:
        stopped()
        board.wait_boot()
        report['entered_bootsel'] = True
        board.verify_identity(output / 'identity-entry.log')
        report['entry_flash_id_verified'] = True
        permit_verified_bootsel(stopped)
        stopped()
        before = output / 'before-restore.uf2'
        board.command(['save', '-a', '-v', str(before)], output / 'before-read.log')
        if decode_snapshot(before.read_bytes()) != target_raw:
            raise RuntimeError('La flash actual difiere del respaldo. No se ha escrito; hay que revisar los cambios.')
        report['before_read_matches_snapshot'] = True
        board.verify_identity(output / 'identity-prewrite.log')
        report['second_flash_id_verified'] = True
        stopped()
        if pinned.read_bytes() != snapshot:
            raise RuntimeError('Cambió la copia de entrada; no se escribe.')
        if write:
            # Validate selection before marking the beginning of a potentially partial write.
            board.target()
            safe_to_reboot = False
            report['write_may_have_started'] = True
            board.command(['load', '-v', str(pinned)], output / 'restore-write.log')
            report['load_verified'] = True
            safe_to_reboot = True
            after = output / 'after-restore.uf2'
            board.command(['save', '-a', str(after)], output / 'after-read.log')
            try:
                matches = decode_snapshot(after.read_bytes()) == target_raw
            except ValueError:
                matches = False
            if not matches:
                safe_to_reboot = False
                raise RuntimeError('La lectura posterior no coincide. Se mantiene BOOTSEL; no reinicies la placa.')
            report['after_read_matches_snapshot'] = True
    except BaseException as error:
        report['error'] = type(error).__name__ + ': ' + str(error)
        print('PRUEBA NO COMPLETADA:', report['error'], flush=True)
    finally:
        if safe_to_reboot:
            try:
                report['returned_to_application'] = board.return_to_application(output, stopped)
            except BaseException as error:
                report['return_error'] = type(error).__name__ + ': ' + str(error)
        else:
            print('Escritura no verificada: se deja BOOTSEL, servicio detenido y refrigeración externa.', flush=True)
        if not report['returned_to_application'] and not report['error']:
            report['error'] = 'No se recuperó el puerto inicial. Mantén el array detenido.'
        report['transient_missing_disk_error_accepted'] = getattr(stopped, 'transient_error_accepted', False)
        report['cycle_check_complete'] = (not write and report['error'] is None
                                          and report['before_read_matches_snapshot']
                                          and report['returned_to_application'])
        report['complete'] = (write and report['error'] is None
                              and report['after_read_matches_snapshot']
                              and report['returned_to_application'])
        (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2), flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', required=True)
    parser.add_argument('--picotool', required=True)
    parser.add_argument('--snapshot', required=True)
    parser.add_argument('--expected-sha256', required=True)
    parser.add_argument('--expected-flash-id', required=True)
    parser.add_argument('--output')
    parser.add_argument('--array-state', default='/var/local/emhttp/var.ini')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only', action='store_true')
    mode.add_argument('--verify-cycle-only', action='store_true')
    mode.add_argument('--write-same-snapshot', action='store_true')
    args = parser.parse_args()
    snapshot = Path(args.snapshot).read_bytes()
    decode_snapshot(snapshot, args.expected_sha256)
    stopped = MaintenanceGuard(args.array_state)
    stopped()
    version = subprocess.run([args.picotool, 'version'], check=True, capture_output=True, text=True)
    if 'picotool v2.3.1 ' not in version.stdout:
        raise SystemExit('Se requiere la herramienta picotool 2.3.1 comprobada.')
    if args.output:
        destination = Path(args.output)
        if destination.exists():
            raise SystemExit('El directorio de prueba ya existe; usa uno nuevo.')
        if shutil.disk_usage(destination.parent).free < 32 * 1024 * 1024:
            raise SystemExit('Se requieren al menos 32 MiB libres para las copias de la prueba.')
    board = Board(args.port, args.picotool, args.expected_flash_id)
    if args.check_only:
        print('Controlador ' + CONTROLLER_VERSION + ': preflight correcto; checksum, UF2 completo, array detenido, volúmenes locales desmontados, herramienta y puerto identificados. Sin acceso REPL ni escritura.')
        return 0
    if not args.output:
        raise SystemExit('Falta --output; no pulses BOOTSEL.')
    output = Path(args.output)
    output.mkdir(mode=0o700, exist_ok=False)
    result = restore(board, snapshot, output, stopped, write=args.write_same_snapshot)
    return 0 if result['complete'] or result['cycle_check_complete'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
