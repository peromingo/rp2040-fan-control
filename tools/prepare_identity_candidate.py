"""Stage an identity-only addition to a supplied private readback; never install it.

The base is parsed, never imported or executed. Only the known receive-loop
layout is accepted. Removing the three additions must reproduce its entire AST.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "firmware/candidates/identity-rc1/identity.py"
INSTANCE = "_rp2040_identity_query"
MARKER = "# No modificar estado hasta validar la trama completa."


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def prepare(source, expected_sha256):
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("Se requiere el SHA-256 explícito de la copia local.")
    if sha256(source) != expected_sha256:
        raise ValueError("El checksum de la copia local no coincide.")
    text = source.decode("utf-8")
    base = ast.parse(text)
    if not base.body or not isinstance(base.body[0], ast.Import):
        raise ValueError("Cabecera de importaciones no reconocida.")
    imported = {alias.name for node in base.body if isinstance(node, ast.Import)
                for alias in node.names}
    if not {"machine", "time", "framebuf", "sys", "uselect"} <= imported:
        raise ValueError("No se reconoce la base MicroPython esperada.")
    if any((isinstance(n, ast.Name) and n.id in (INSTANCE, "RP2040IdentityQuery"))
           or (isinstance(n, ast.ClassDef) and n.name == "RP2040IdentityQuery")
           for n in ast.walk(base)):
        raise ValueError("La base ya contiene identidad o nombres reservados.")
    def assignments(name, value):
        return [n for n in ast.walk(base) if isinstance(n, ast.Assign)
                and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                and n.targets[0].id == name and isinstance(n.value, ast.Constant)
                and n.value.value == value]
    limits = assignments("SERIAL_FRAME_MAX_CHARS", 512)
    budget = assignments("SERIAL_BYTES_PER_CYCLE", 64)
    if len(limits) != 1 or len(budget) != 1 or limits[0].col_offset != 4:
        raise ValueError("Límites o ámbito del receptor no reconocidos.")
    lines = text.splitlines(keepends=True)
    markers = [i for i, line in enumerate(lines) if line.strip() == MARKER]
    if len(markers) != 1 or not lines[markers[0]].startswith(" " * 20 + "#"):
        raise ValueError("Punto de recepción no reconocido.")
    setup = ("    " + INSTANCE
             + " = RP2040IdentityQuery(sys.stdout, time, uselect, sys.implementation)\n")
    intercept = ("                    if cmd and " + INSTANCE + ".handle(cmd, now):\n"
                 "                        cmd = None\n")
    addon_text = ADDON.read_text()
    addon_tree = ast.parse(addon_text)
    classes = [n for n in addon_tree.body if isinstance(n, ast.ClassDef)
               and n.name == "RP2040IdentityQuery"]
    if len(classes) != 1 or any(
        n is not classes[0] and not (isinstance(n, ast.Expr)
                                    and isinstance(n.value, ast.Constant)
                                    and isinstance(n.value.value, str))
        for n in addon_tree.body
    ):
        raise ValueError("El módulo de identidad contiene código superior inesperado.")
    helper = ast.get_source_segment(addon_text, classes[0])
    # Work backwards so source line indices remain valid.
    inserts = [(markers[0], intercept), (limits[0].end_lineno, setup),
               (base.body[0].end_lineno, "\n" + helper + "\n")]
    for index, content in sorted(inserts, reverse=True):
        lines.insert(index, content)
    output = "".join(lines).encode("utf-8")
    candidate = ast.parse(output)
    removed = {"class": 0, "setup": 0, "intercept": 0}
    class Strip(ast.NodeTransformer):
        def visit_ClassDef(self, node):
            if node.name == "RP2040IdentityQuery":
                removed["class"] += 1
                return None
            return self.generic_visit(node)

        def visit_Assign(self, node):
            if (len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                    and node.targets[0].id == INSTANCE):
                removed["setup"] += 1
                return None
            return self.generic_visit(node)

        def visit_If(self, node):
            expected = ast.parse(intercept.strip().replace("\n                        ", "\n    ")).body[0]
            if ast.dump(node, include_attributes=False) == ast.dump(expected, include_attributes=False):
                removed["intercept"] += 1
                return None
            return self.generic_visit(node)
    stripped = Strip().visit(candidate)
    if removed != {"class": 1, "setup": 1, "intercept": 1} or ast.dump(stripped) != ast.dump(base):
        raise ValueError("El parche no conserva el AST completo de la base.")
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
    manifest = {
        "candidate": "0.1.0-identity-rc1", "installed": False,
        "base_sha256": sha256(source), "main_sha256": sha256(output),
        "addon_sha256": sha256(ADDON.read_bytes()), "base_ast_preserved": True,
        "private_output_do_not_publish": True,
    }
    for name, data in (("main.py", output), ("manifest.json", (json.dumps(manifest, indent=2) + "\n").encode())):
        with os.fdopen(os.open(destination / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(data)
    print("Candidato preparado localmente; no instalado ni ejecutado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
