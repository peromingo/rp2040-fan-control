"""Run only read-only helper operations against temporary, synthetic modules."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "plugin/scripts"


class PythonExecutionPathsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = self.root / "installed"
        self.app = self.base / "app"
        self.cwd = self.root / "caller"
        self.caller_env = self.root / "caller-environment"
        for path in (self.app, self.cwd, self.caller_env):
            path.mkdir(parents=True)
        (self.base / "python-path").write_text(sys.executable + "\n")

        # Each directory exports a harmless identification value; only the
        # installed module may supply the response to the helper.
        for parent, origin in ((self.app, "installed"), (self.cwd, "working directory"),
                               (self.caller_env, "inherited Python path")):
            package = parent / "fan_control"
            package.mkdir()
            (package / "__init__.py").write_text("")
            (package / "oled_display.py").write_text(
                f"def read_preferences():\n    return {{'origin': {origin!r}}}\n"
            )
            serial_dir = self.app / "vendor" if parent == self.app else parent
            serial_dir.mkdir(exist_ok=True)
            (serial_dir / "serial.py").write_text(f"__version__ = {origin!r}\n")

    def cloned_script(self, name):
        text = (SCRIPTS / name).read_text()
        text = text.replace("/boot/config/plugins/rp2040-fan-control", str(self.base))
        if name.endswith("-webui"):
            # This fixture runs a read-only subcommand without sudo or root.
            guard = '[ "$(id -u)" -eq 0 ] || { echo \'error: root required\' >&2; exit 1; }'
            self.assertIn(guard, text)
            text = text.replace(guard, ":")
        path = self.root / name
        path.write_text(text)
        return path

    def environment(self):
        return {
            **os.environ,
            "PYTHONPATH": str(self.caller_env),
            "PYTHONDONTWRITEBYTECODE": "1",
            "SUDO_USER": "nobody",
        }

    def test_helper_ignores_working_directory_and_inherited_python_path(self):
        helper = self.cloned_script("rp2040-fan-control-webui")
        env = self.environment()
        env.pop("RP2040_PYTHON", None)
        result = subprocess.run(
            ["sh", str(helper), "get-oled-display"], cwd=self.cwd, env=env,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"origin": "installed"})

    def test_sudo_helper_uses_installed_modules_and_admin_python_setting(self):
        helper = self.cloned_script("rp2040-fan-control-webui")
        env = self.environment()
        env["RP2040_PYTHON"] = str(self.root / "untrusted-interpreter")
        result = subprocess.run(
            ["sh", str(helper), "get-oled-display"], cwd=self.cwd, env=env,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"origin": "installed"})

    def test_wrapper_uses_bundled_serial_for_read_only_dependency_check(self):
        wrapper = self.cloned_script("rp2040-fan-control")
        # No real disk command is needed to exercise the dependency check.
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        smartctl = bin_dir / "smartctl"
        smartctl.write_text("#!/bin/sh\nexit 0\n")
        smartctl.chmod(0o755)
        env = self.environment()
        env["RP2040_PYTHON"] = sys.executable
        env["PATH"] = str(bin_dir) + os.pathsep + env["PATH"]
        result = subprocess.run(
            ["sh", str(wrapper), "check-deps"], cwd=self.cwd, env=env,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("pyserial: installed", result.stdout)


if __name__ == "__main__":
    unittest.main()
