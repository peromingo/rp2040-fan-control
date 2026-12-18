"""Persistent OLED display choices, independent of thermal sources."""

import json
import os
from pathlib import Path
import tempfile

from .configuration import config_path, load_configuration, _identity

PAGES = ("summary", "ventilation", "cpu_ram", "disks", "docker_array", "network")
LIMIT = 4
MAX_BYTES = 4096


def default_preferences():
    return {"schema_version": 1, "pages": list(PAGES), "disks": None}


def preference_path():
    return config_path().with_name("oled-display.json")


def validate_preferences(data):
    if (not isinstance(data, dict) or set(data) != {"schema_version", "pages", "disks"}
            or type(data["schema_version"]) is not int or data["schema_version"] != 1):
        raise ValueError("Configuración de pantalla no válida.")
    pages = data["pages"]
    if (not isinstance(pages, list) or not pages
            or any(not isinstance(page, str) or page not in PAGES for page in pages)
            or len(pages) != len(set(pages))):
        raise ValueError("Selecciona al menos una página válida.")
    raw_disks = data["disks"]
    disks = None
    if raw_disks is not None:
        if not isinstance(raw_disks, list) or len(raw_disks) > LIMIT:
            raise ValueError("Puedes mostrar hasta cuatro discos.")
        disks = [_identity(disk) for disk in raw_disks]
        if len(disks) != len(set(disks)):
            raise ValueError("Hay discos repetidos en la selección OLED.")
        if pages == ["disks"] and not disks:
            raise ValueError("Selecciona un disco o activa otra página.")
    return {
        "schema_version": 1,
        "pages": [page for page in PAGES if page in pages],
        "disks": None if disks is None else [{"model": model, "serial": serial} for model, serial in disks],
    }


def read_preferences(path=None):
    if path is None:
        path = preference_path()
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return default_preferences()
    if len(raw) > MAX_BYTES:
        raise ValueError("Configuración OLED demasiado grande.")
    return validate_preferences(json.loads(raw))


def save_preferences(data, known=None, path=None):
    normalized = validate_preferences(data)
    if known is None:
        fan1, fan2, _, _ = load_configuration()
        known = fan1 | fan2
    selected = normalized["disks"]
    if selected is not None and not {_identity(disk) for disk in selected} <= known:
        raise ValueError("Selecciona discos asignados a FAN1 o FAN2.")
    if normalized["pages"] == ["disks"] and not known:
        raise ValueError("Activa otra página porque no hay discos asignados.")
    if path is None:
        path = preference_path()
    encoded = json.dumps(normalized, ensure_ascii=False, indent=2) + "\n"
    if len(encoded.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Configuración OLED demasiado grande.")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix=".oled-display-",
                                     dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    return normalized


class DisplayPreferences:
    """Refresh after atomic replacement, keeping the last valid configuration."""

    def __init__(self, path=None):
        self.path = preference_path() if path is None else path
        self.signature = None
        self.value = default_preferences()

    def current(self):
        try:
            info = self.path.stat()
            signature = info.st_ino, info.st_mtime_ns, info.st_size
            if signature != self.signature:
                self.value = read_preferences(self.path)
                self.signature = signature
        except FileNotFoundError:
            self.value = default_preferences()
            self.signature = None
        except (OSError, ValueError):
            pass
        return self.value


def packet_preferences(preferences, configured):
    """Select from already monitored disks and encode optional display metadata."""
    known = {identity: (fan, identity) for fan, identity in configured}
    stored = preferences["disks"]
    if stored is None:
        disks = configured[:LIMIT]
    else:
        identities = [_identity(disk) for disk in stored]
        disks = [known[identity] for identity in identities if identity in known]
    pages = set(preferences["pages"])
    if not disks:
        pages.discard("disks")
    if not pages:
        pages.add("summary")
    mask = sum(1 << bit for bit, page in enumerate(PAGES) if page in pages)
    # Legacy firmware truncates this heading after the space at character 14.
    title = "UNRAID SYSTEM" if mask == (1 << len(PAGES)) - 1 else f"UNRAID SYSTEM {mask:02X}"
    return title, disks
