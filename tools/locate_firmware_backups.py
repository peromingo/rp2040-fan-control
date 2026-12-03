#!/usr/bin/env python3
"""Inventory host-side firmware backups without opening any serial device.

This reads regular files only. It does not extract archives, execute found code,
read MicroPython over USB, or establish that a host copy matches the live device.
"""
from __future__ import annotations

import argparse
from importlib import metadata
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat

REFERENCE_SHA256 = "1ad0cf8ef9a6b996bdc1c07c799d9c9c72f7aff159b1f933c3cb6ffd8a3e314f"
DEFAULT_ROOTS = (
    "/boot/config/apps/sata-hat",
    "/boot/config/plugins/rp2040-fan-control",
)
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "vendor", "python_modules", "node_modules"}


def inventory(roots, max_depth=8):
    report = {"schema_version": 1, "opens_serial_devices": False,
              "executes_found_files": False, "current_device_readback_verified": False,
              "current_micropython_version": None, "files": [], "roots": [], "errors": []}
    for value in roots:
        root = Path(value)
        if root.is_symlink() or not root.is_dir():
            report["roots"].append({"path": str(root), "searched": False})
            continue
        report["roots"].append({"path": str(root), "searched": True})

        def onerror(exc):
            report["errors"].append(str(exc))

        for current, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
            here = Path(current)
            depth = len(here.relative_to(root).parts)
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS
                             and not (here / d).is_symlink()) if depth < max_depth else []
            for name in sorted(names):
                low = name.lower()
                python_copy = low in {"main.py", "boot.py"} or ("readback" in low and low.endswith(".py"))
                compiled = low in {"main.mpy", "boot.mpy"}
                if not (python_copy or compiled or low.endswith(".uf2")):
                    continue
                path = here / name
                try:
                    info = path.stat(follow_symlinks=False)
                    if not stat.S_ISREG(info.st_mode):
                        continue
                    row = {"path": str(path), "bytes": info.st_size,
                           "kind": "uf2" if low.endswith(".uf2") else ("compiled_python" if compiled else "python_source")}
                    if python_copy:
                        digest = hashlib.sha256()
                        with path.open("rb") as stream:
                            for chunk in iter(lambda: stream.read(65536), b""):
                                digest.update(chunk)
                        # Do not print hashes of unknown host-specific files.
                        row["matches_public_main_reference"] = digest.hexdigest() == REFERENCE_SHA256
                    report["files"].append(row)
                except OSError as exc:
                    report["errors"].append(str(exc))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", action="append", help="Host directory to search; repeat for multiple roots")
    parser.add_argument("--max-depth", type=int, default=8)
    args = parser.parse_args()
    if not 0 <= args.max_depth <= 32:
        parser.error("--max-depth must be between 0 and 32")
    report = inventory(args.root or DEFAULT_ROOTS, args.max_depth)
    report["host_mpremote_path"] = shutil.which("mpremote")
    try:
        report["host_mpremote_distribution_version"] = metadata.version("mpremote")
    except metadata.PackageNotFoundError:
        report["host_mpremote_distribution_version"] = None
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
