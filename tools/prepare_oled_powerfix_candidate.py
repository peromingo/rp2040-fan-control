"""Offline power-transition fix over the exact existing OLED controls candidate.

Replace only OLEDRecovery and the command constructor's required adapter version.
The wire protocol/version remains compatible with RC4. Never execute private code.
"""
import argparse
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
OLD_RECOVERY = ROOT / "firmware/candidates/oled-recovery-rc1/oled_recovery.py"
OLD_COMMANDS = ROOT / "firmware/candidates/oled-controls-rc1/oled_commands.py"
ADDON = ROOT / "firmware/candidates/oled-powerfix-rc1/oled_recovery.py"
OLD_RECOVERY_SHA = "34b221ecf3c9dce9703879d15f3feb7b47502f887d7ec789bf33dce36a8122d9"
OLD_COMMANDS_SHA = "102c034a05e990950dd880d7b5a5bc0aee4e15b8622240827f5c0d6cc9f6476a"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def only_class(text, name):
    tree = ast.parse(text)
    nodes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name]
    if len(nodes) != 1 or any(n is not nodes[0] and not (
            isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
            and isinstance(n.value.value, str)) for n in tree.body):
        raise ValueError("Modulo publico no reconocido.")
    return nodes[0]


def patched_command_class(text):
    node = only_class(text, "OLEDCommands")
    source = ast.get_source_segment(text, node)
    old = 'if screen.VERSION != "0.1.0-oled-recovery-rc1":'
    new = 'if screen.VERSION != "0.1.1-oled-recovery-rc2":'
    if source.count(old) != 1:
        raise ValueError("Guardia de version no reconocida.")
    return source.replace(old, new, 1)


def prepare(source, expected_sha256):
    if not re.fullmatch("[0-9a-f]{64}", expected_sha256) or digest(source) != expected_sha256:
        raise ValueError("Checksum local ausente o incorrecto.")
    old_recovery = OLD_RECOVERY.read_bytes()
    old_commands = OLD_COMMANDS.read_bytes()
    if digest(old_recovery) != OLD_RECOVERY_SHA or digest(old_commands) != OLD_COMMANDS_SHA:
        raise ValueError("Referencia de candidato anterior modificada.")
    base = ast.parse(source)
    before = {"OLEDRecovery": only_class(old_recovery.decode(), "OLEDRecovery"),
              "OLEDCommands": only_class(old_commands.decode(), "OLEDCommands")}
    new_text = ADDON.read_text()
    after = {"OLEDRecovery": ast.get_source_segment(new_text, only_class(new_text, "OLEDRecovery")),
             "OLEDCommands": patched_command_class(old_commands.decode())}
    found = {}
    for name in before:
        nodes = [n for n in base.body if isinstance(n, ast.ClassDef) and n.name == name]
        if len(nodes) != 1 or ast.dump(nodes[0]) != ast.dump(before[name]):
            raise ValueError("Se requiere el candidato OLED controls rc1 exacto, sin reaplicacion.")
        found[name] = nodes[0]
    lines = source.decode().splitlines(keepends=True)
    for name, node in sorted(found.items(), key=lambda item: item[1].lineno, reverse=True):
        lines[node.lineno-1:node.end_lineno] = [after[name] + "\n"]
    output = "".join(lines).encode()
    restored = ast.parse(output)
    counts = {name: 0 for name in before}
    for index, node in enumerate(restored.body):
        if isinstance(node, ast.ClassDef) and node.name in before:
            counts[node.name] += 1
            restored.body[index] = copy.deepcopy(found[node.name])
    if list(counts.values()) != [1, 1] or ast.dump(restored) != ast.dump(base):
        raise ValueError("No se conserva todo el AST exterior de la aplicacion.")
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
    manifest = {"candidate": "0.1.0-oled-powerfix-rc1", "installed": False,
                "base_ast_outside_classes_preserved": True,
                "control_class_only_version_guard_changed": True,
                "base_sha256": digest(source), "main_sha256": digest(output),
                "addon_sha256": digest(ADDON.read_bytes()),
                "wire_firmware_version": "0.1.0-oled-controls-rc1",
                "recovery_adapter_version": "0.1.1-oled-recovery-rc2",
                "private_output_do_not_publish": True}
    for name, data in (("main.py", output), ("manifest.json", (json.dumps(manifest, indent=2)+"\n").encode())):
        with os.fdopen(os.open(destination/name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
            stream.write(data)
    print("Correccion OLED preparada offline; no instalada ni ejecutada.")


if __name__ == "__main__":
    main()
