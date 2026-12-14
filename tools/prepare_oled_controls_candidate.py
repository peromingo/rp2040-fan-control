"""Prepare private OLED controls offline over the verified OLED recovery base.

Never import/execute the private application, open serial, install or flash it.
Only the existing OLEDRecovery rc1 class and recognized receive/loop hooks pass.
Removing the four additions must recover every AST node of the supplied base.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "firmware/candidates/oled-controls-rc1/oled_commands.py"
RECOVERY = ROOT / "firmware/candidates/oled-recovery-rc1/oled_recovery.py"
RECOVERY_SHA256 = "34b221ecf3c9dce9703879d15f3feb7b47502f887d7ec789bf33dce36a8122d9"
INSTANCE = "_oled_commands"
MARKER = "# No modificar estado hasta validar la trama completa."
SETUP = "    _oled_commands = OLEDCommands(oled, globals(), sys.stdout, time, uselect)\n"
TICK = "        _oled_commands.service(now)\n"
INTERCEPT = ("                    if cmd and _oled_commands.handle(cmd, now):\n"
             "                        cmd = None\n")
RECOVERY_SETUP = '''oled = OLEDRecovery(
    oled.buffer,
    lambda: machine.SoftI2C(sda=machine.Pin(28), scl=machine.Pin(29),
                           freq=100000, timeout=5000),
    globals().get("oled_rst"), time,
)'''


def digest(data):
    return hashlib.sha256(data).hexdigest()


def only_class(text, name):
    tree = ast.parse(text)
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name]
    if len(classes) != 1 or any(n is not classes[0] and not (
            isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
            and isinstance(n.value.value, str)) for n in tree.body):
        raise ValueError("Modulo publico con codigo superior inesperado.")
    return classes[0]


def prepare(source, expected_sha256):
    if not re.fullmatch("[0-9a-f]{64}", expected_sha256) or digest(source) != expected_sha256:
        raise ValueError("Checksum local ausente o incorrecto.")
    text = source.decode("utf-8")
    base = ast.parse(text)
    if not base.body or not isinstance(base.body[0], ast.Import):
        raise ValueError("Cabecera no reconocida.")
    imports = {a.name for n in base.body if isinstance(n, ast.Import) for a in n.names}
    if not {"machine", "time", "framebuf", "sys", "uselect"} <= imports:
        raise ValueError("Importaciones de la base no reconocidas.")
    if any((isinstance(n, ast.Name) and n.id in (INSTANCE, "OLEDCommands", "RP2040IdentityQuery"))
           or (isinstance(n, ast.ClassDef) and n.name in ("OLEDCommands", "RP2040IdentityQuery"))
           for n in ast.walk(base)):
        raise ValueError("Controles/identity ya presentes o nombres reservados.")
    recovery = RECOVERY.read_bytes()
    if digest(recovery) != RECOVERY_SHA256:
        raise ValueError("Referencia del adaptador OLED modificada.")
    expected_recovery = only_class(recovery.decode(), "OLEDRecovery")
    classes = [n for n in base.body if isinstance(n, ast.ClassDef) and n.name == "OLEDRecovery"]
    if len(classes) != 1 or ast.dump(classes[0]) != ast.dump(expected_recovery):
        raise ValueError("Se requiere el adaptador oled-recovery-rc1 exacto.")
    def constant(name, value, indent):
        return [n for n in ast.walk(base) if isinstance(n, ast.Assign)
                and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                and n.targets[0].id == name and isinstance(n.value, ast.Constant)
                and n.value.value == value and n.col_offset == indent]
    limits = constant("SERIAL_FRAME_MAX_CHARS", 512, 4)
    budgets = constant("SERIAL_BYTES_PER_CYCLE", 64, 8)
    loops = [n for n in ast.walk(base) if isinstance(n, ast.While)
             and isinstance(n.test, ast.Constant) and n.test.value is True and n.col_offset == 4]
    if len(limits) != 1 or len(budgets) != 1 or len(loops) != 1:
        raise ValueError("Limites o bucle del receptor no reconocidos.")
    expected = ast.parse("now = time.ticks_ms()\noled.service(now, display_on)\noled_available = oled.available")
    if [ast.dump(n) for n in loops[0].body[:3]] != [ast.dump(n) for n in expected.body]:
        raise ValueError("Servicio del adaptador en bucle no reconocido.")
    setups = [n for n in ast.walk(base) if isinstance(n, ast.Assign)
              and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "oled"
              and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name)
              and n.value.func.id == "OLEDRecovery"]
    if (len(setups) != 1 or setups[0].lineno >= limits[0].lineno
            or ast.dump(setups[0]) != ast.dump(ast.parse(RECOVERY_SETUP).body[0])):
        raise ValueError("Instancia del adaptador no reconocida.")
    lines = text.splitlines(keepends=True)
    markers = [i for i, line in enumerate(lines) if line.strip() == MARKER]
    if len(markers) != 1 or not lines[markers[0]].startswith(" " * 20 + "#"):
        raise ValueError("Punto de recepcion no reconocido.")
    addon_text = ADDON.read_text()
    command_class = only_class(addon_text, "OLEDCommands")
    inserts = [(markers[0], INTERCEPT), (loops[0].body[2].end_lineno, TICK),
               (limits[0].end_lineno, SETUP),
               (base.body[0].end_lineno, "\n" + ast.get_source_segment(addon_text, command_class) + "\n")]
    for index, content in sorted(inserts, reverse=True):
        lines.insert(index, content)
    output = "".join(lines).encode()
    setup_node = ast.parse(SETUP.strip()).body[0]
    tick_node = ast.parse(TICK.strip()).body[0]
    intercept_node = ast.parse("if cmd and _oled_commands.handle(cmd, now):\n    cmd = None").body[0]
    removed = [0, 0, 0, 0]
    class Strip(ast.NodeTransformer):
        def visit_ClassDef(self, node):
            if node.name == "OLEDCommands":
                removed[0] += 1
                return None
            return self.generic_visit(node)

        def visit_Assign(self, node):
            if ast.dump(node) == ast.dump(setup_node):
                removed[1] += 1
                return None
            return self.generic_visit(node)

        def visit_Expr(self, node):
            if ast.dump(node) == ast.dump(tick_node):
                removed[2] += 1
                return None
            return self.generic_visit(node)

        def visit_If(self, node):
            if ast.dump(node) == ast.dump(intercept_node):
                removed[3] += 1
                return None
            return self.generic_visit(node)
    original = Strip().visit(ast.parse(output))
    if removed != [1, 1, 1, 1] or ast.dump(original) != ast.dump(base):
        raise ValueError("El parche no conserva todo el AST de la base.")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.input.read_bytes()
    output = prepare(source, args.expected_sha256)
    destination = args.output.resolve()
    if destination == ROOT or ROOT in destination.parents:
        raise SystemExit("La salida privada debe quedar fuera del repositorio.")
    destination.mkdir(mode=0o700, exist_ok=False)
    manifest = {"candidate": "0.1.0-oled-controls-rc1", "installed": False,
                "base_ast_preserved": True, "base_sha256": digest(source),
                "main_sha256": digest(output), "addon_sha256": digest(ADDON.read_bytes()),
                "recovery_addon_sha256": RECOVERY_SHA256, "private_output_do_not_publish": True}
    for name, data in (("main.py", output), ("manifest.json", (json.dumps(manifest, indent=2)+"\n").encode())):
        with os.fdopen(os.open(destination/name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
            stream.write(data)
    print("Candidato de ordenes OLED preparado offline; no instalado ni ejecutado.")


if __name__ == "__main__":
    main()
