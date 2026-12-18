"""Generate the OLED selection variant from an owner-supplied Identity readback."""
import argparse
import ast
import hashlib
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "firmware/candidates/oled-selection-rc1/oled_graphics.py"


def prepare(source, expected_sha256):
    if (re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256) is None
            or hashlib.sha256(source).hexdigest() != expected_sha256.lower()):
        raise ValueError("El SHA-256 de la copia de Identity no coincide.")
    original = ast.parse(source)
    result = source.decode("utf-8")
    edits = []

    def replace(before, after):
        nonlocal result
        if result.count(before) != 1:
            raise ValueError(f"No se reconoce un punto de integración OLED: {before!r}")
        result = result.replace(before, after, 1)
        edits.append((before, after))

    graphics = RENDERER.read_text(encoding="utf-8")
    header = ast.parse(graphics).body[0]
    graphics = "\n".join(graphics.splitlines()[header.end_lineno:]).lstrip()
    replace("class RP2040IdentityQuery:", graphics + "\n\n\nclass RP2040IdentityQuery:")

    page_anchor = "\n    display_on = True\n"
    replace(page_anchor, '''
    # Extra local page. The eight slots populated by USB keep their indices.
    pages_data.append(["VENTILACION", "ESPERANDO...", ""])
    oled_page_order = (0, 8, 1, 2, 3, 4, 5, 6, 7)
    oled_display_packet = None

    def next_oled_page(current_page):
        return oled_page_order[(oled_page_order.index(current_page) + 1) % len(oled_page_order)]

    def draw_oled_page():
        if oled_display_packet is None:
            return False
        if page == 0:
            draw_home(fb, oled_display_packet, current_mode)
        elif page == 8:
            draw_fans(fb, oled_display_packet)
        elif 2 <= page <= 5:
            shown_disks = tuple(number for number in oled_page_order if 2 <= number <= 5)
            draw_disks(fb, oled_display_packet, page - 2, shown_disks.index(page) + 1, len(shown_disks))
        else:
            return False
        return True

''' + page_anchor)
    alert = ["            fb.fill(0)"]
    alert.extend(f"            fb.text(str(lines[{index}])[:16], 0, {y}, 1)"
                 for index, y in enumerate((1, 11, 21)))
    replace("\n    \n".join(alert), '''            try:
                draw_alert(fb, lines)
            except Exception:
                fb.fill(0)
                fb.text(str(lines[0])[:16], 0, 1, 1)
                fb.text(str(lines[1])[:16], 0, 11, 1)
                fb.text(str(lines[2])[:16], 0, 21, 1)''')

    render = "            fb.fill(0)\n    \n            # Indicador de modo: A=AUTO, S=SILENT, T=TURBO."
    replace(render, '''            try:
                graphical = draw_oled_page()
            except Exception:
                graphical = False
            if graphical:
                oled.show()
                return
''' + render)
    receive = "        global current_mode, last_act_time, last_valid_packet, watchdog_active\n"
    replace(receive, receive + "        global oled_display_packet, oled_page_order, page\n")
    startup = '            if packet["kind"] == "startup":\n'
    replace(startup + "                last_act_time",
            startup + "                oled_display_packet = None\n                last_act_time")
    mode = '            current_mode = packet["mode"]\n'
    replace(mode, mode + '''            oled_display_packet = packet
            oled_page_order = oled_visible_pages(packet["pages"])
            if page not in oled_page_order:
                page = oled_page_order[0]
''')
    for indentation in (" " * 20, " " * 16):
        replace("\n" + indentation + "page = (page + 1) % 8\n",
                "\n" + indentation + "page = next_oled_page(page)\n")

    output = result.encode("utf-8")
    candidate = ast.parse(output)
    for before, after in reversed(edits):
        if result.count(after) != 1:
            raise ValueError("No se pudo revertir una edición de la variante OLED.")
        result = result.replace(after, before, 1)
    if result.encode("utf-8") != source:
        raise ValueError("La copia original no se reconstruye byte a byte.")
    original_classes = [ast.dump(node) for node in ast.walk(original) if isinstance(node, ast.ClassDef)]
    candidate_classes = [ast.dump(node) for node in ast.walk(candidate) if isinstance(node, ast.ClassDef)]
    if original_classes != candidate_classes:
        raise ValueError("Se modificó una clase ajena a la presentación.")
    compile(output, "main.py", "exec")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True, help="New directory outside the repository")
    args = parser.parse_args()
    output_dir = args.output.resolve()
    if output_dir == ROOT or ROOT in output_dir.parents:
        parser.error("La salida privada debe quedar fuera del repositorio.")
    data = prepare(args.input.read_bytes(), args.expected_sha256)
    output_dir.mkdir(mode=0o700, exist_ok=False)
    descriptor = os.open(output_dir / "main.py", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
    print("Candidato OLED preparado localmente. SHA-256:", hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
