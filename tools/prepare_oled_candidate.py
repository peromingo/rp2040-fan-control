"""Stage OLED recovery on the private readback; never execute or install the base.

Removing the new class, adapter assignment and two loop statements must recover
all original AST nodes. Output and private hashes stay outside this repository.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / 'firmware/candidates/oled-recovery-rc1/oled_recovery.py'
SETUP = '''    oled = OLEDRecovery(
        oled.buffer,
        lambda: machine.SoftI2C(sda=machine.Pin(28), scl=machine.Pin(29),
                               freq=100000, timeout=5000),
        globals().get("oled_rst"), time,
    )
'''
TICK = '''        oled.service(now, display_on)
        oled_available = oled.available
'''


def digest(data):
    return hashlib.sha256(data).hexdigest()


def prepare(source, expected_sha256):
    if not re.fullmatch('[0-9a-f]{64}', expected_sha256) or digest(source) != expected_sha256:
        raise ValueError('Checksum local ausente o incorrecto.')
    text = source.decode('utf-8')
    base = ast.parse(text)
    if not base.body or not isinstance(base.body[0], ast.Import):
        raise ValueError('Importaciones no reconocidas.')
    imports = {a.name for n in base.body if isinstance(n, ast.Import) for a in n.names}
    if not {'machine', 'time', 'framebuf', 'sys', 'uselect'} <= imports:
        raise ValueError('Base MicroPython no reconocida.')
    if any((isinstance(n, ast.Name) and n.id == 'OLEDRecovery')
           or (isinstance(n, ast.ClassDef) and n.name == 'OLEDRecovery') for n in ast.walk(base)):
        raise ValueError('Ya existe una ampliacion OLED.')
    oled_attrs = {n.attr for n in ast.walk(base) if isinstance(n, ast.Attribute)
                  and isinstance(n.value, ast.Name) and n.value.id == 'oled'}
    if not oled_attrs <= {'buffer', 'show', 'clear'}:
        raise ValueError('La base usa operaciones OLED no soportadas por el adaptador.')
    anchors = [n for n in ast.walk(base) if isinstance(n, ast.ClassDef)
               and n.name == 'FrameBuffer_Null' and n.col_offset == 4]
    loops = [n for n in ast.walk(base) if isinstance(n, ast.While)
             and isinstance(n.test, ast.Constant) and n.test.value is True and n.col_offset == 4]
    if len(anchors) != 1 or len(loops) != 1:
        raise ValueError('No se reconoce la disposicion de framebuffer/bucle.')
    now = loops[0].body[0]
    expected_now = ast.parse('now = time.ticks_ms()').body[0]
    if ast.dump(now) != ast.dump(expected_now):
        raise ValueError('Reloj del bucle no reconocido.')
    setup_node = ast.parse(SETUP.strip()).body[0]
    tick_nodes = ast.parse('\n'.join(line[8:] for line in TICK.splitlines())).body
    addon_text = ADDON.read_text()
    addon_tree = ast.parse(addon_text)
    classes = [n for n in addon_tree.body if isinstance(n, ast.ClassDef) and n.name == 'OLEDRecovery']
    if len(classes) != 1 or any(n is not classes[0] and not (
            isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
            and isinstance(n.value.value, str)) for n in addon_tree.body):
        raise ValueError('Modulo OLED con codigo superior inesperado.')
    lines = text.splitlines(keepends=True)
    inserts = [(now.end_lineno, TICK), (anchors[0].end_lineno, '\n' + SETUP),
               (base.body[0].end_lineno, '\n' + ast.get_source_segment(addon_text, classes[0]) + '\n')]
    for index, content in sorted(inserts, reverse=True):
        lines.insert(index, content)
    output = ''.join(lines).encode()
    candidate = ast.parse(output)
    removed = [0, 0, 0, 0]
    def same(a, b):return ast.dump(a) == ast.dump(b)
    class Strip(ast.NodeTransformer):
        def visit_ClassDef(self, node):
            if node.name == 'OLEDRecovery':
                removed[0] += 1
                return None
            return self.generic_visit(node)
        def visit_Assign(self, node):
            if same(node, setup_node):
                removed[1] += 1
                return None
            if same(node, tick_nodes[1]):
                removed[3] += 1
                return None
            return self.generic_visit(node)
        def visit_Expr(self, node):
            if same(node, tick_nodes[0]):
                removed[2] += 1
                return None
            return self.generic_visit(node)
    original = Strip().visit(candidate)
    if removed != [1, 1, 1, 1] or ast.dump(original) != ast.dump(base):
        raise ValueError('No se conserva el AST completo de la base.')
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--expected-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source = args.input.read_bytes()
    output = prepare(source, args.expected_sha256)
    destination = args.output.resolve()
    if destination == ROOT or ROOT in destination.parents:
        raise SystemExit('La salida privada debe quedar fuera del repositorio.')
    destination.mkdir(mode=0o700, exist_ok=False)
    manifest = {'candidate': '0.1.0-oled-recovery-rc1', 'installed': False,
                'base_ast_preserved': True, 'private_output_do_not_publish': True,
                'base_sha256': digest(source), 'main_sha256': digest(output),
                'addon_sha256': digest(ADDON.read_bytes())}
    for name, data in (('main.py', output), ('manifest.json', (json.dumps(manifest, indent=2)+'\n').encode())):
        with os.fdopen(os.open(destination/name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
            stream.write(data)
    print('Candidato OLED preparado offline; no instalado ni ejecutado.')


if __name__ == '__main__':
    main()
