"""Regression coverage for the features brought together in the next PLG."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from fan_control.history import FanHistory, INTERVAL_SECONDS, MAX_SAMPLES
from fan_control.identity_channel import IdentityChannel
from fan_control.oled_display import DisplayPreferences, packet_preferences, save_preferences


ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "firmware/candidates/oled-selection-rc1/oled_graphics.py"
spec = importlib.util.spec_from_file_location("oled_graphics", RENDERER)
graphics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(graphics)


class OLEDSelectionTests(unittest.TestCase):
    def test_saved_selection_updates_the_firmware_rotation_on_the_next_packet(self):
        disks = [("F1", ("Disk One", "EXAMPLE-A")), ("F2", ("Disk Two", "EXAMPLE-B"))]
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "display.json"
            preferences = DisplayPreferences(path)
            title, selected = packet_preferences(preferences.current(), disks)
            self.assertEqual(selected, disks)
            self.assertEqual(title, "UNRAID SYSTEM")
            settings = {
                "schema_version": 1,
                "pages": ["summary", "ventilation", "disks"],
                "disks": [{"model": "Disk Two", "serial": "EXAMPLE-B"}],
            }
            save_preferences(settings, {identity for _, identity in disks}, path)
            title, selected = packet_preferences(preferences.current(), disks)
            self.assertEqual(selected, [disks[1]])
            self.assertEqual(title, "UNRAID SYSTEM 0B")
            pages = [[title], [], ["HDD 1", selected[0][1][0]]]
            pages.extend([["HDD", "NO CONFIGURADO"]] * 3)
            self.assertEqual(graphics.oled_visible_pages(pages), (0, 8, 2))

            path.write_text("invalid json")
            self.assertEqual(packet_preferences(preferences.current(), disks), (title, selected))
            fallback, shown = packet_preferences(preferences.current(), disks[:1])
            self.assertEqual((fallback, shown), ("UNRAID SYSTEM 03", []))


class FanHistoryTests(unittest.TestCase):
    def test_limits_and_does_not_invent_transmitted_pwm(self):
        history = FanHistory()
        fans = {
            "fan1": {"temperature_c": 37, "command_percent": 38, "target_percent": 38},
            "fan2": {"temperature_c": None, "command_percent": 100, "target_percent": 32},
        }
        start = 2_000_000_000
        first = history.record(start, 0, fans, transmitted=False)
        self.assertEqual(first["samples"], [[start, 37, None, 38, None, None, 32]])
        self.assertIsNone(history.record(start + 1, 1, fans, transmitted=True))
        for index in range(1, MAX_SAMPLES + 2):
            elapsed = index * INTERVAL_SECONDS
            snapshot = history.record(start + elapsed, elapsed, fans, transmitted=True)
        self.assertEqual(len(snapshot["samples"]), MAX_SAMPLES)
        self.assertEqual(snapshot["samples"][0][0], start + 2 * INTERVAL_SECONDS)
        self.assertEqual(snapshot["session"], first["session"])


class IdentityHostTests(unittest.TestCase):
    def test_identity_is_bounded_and_invalidated_on_disconnect(self):
        now = 0
        channel = IdentityChannel(clock=lambda: now)
        sent = []
        response = "!IDENTITY|rp2040-fan-control|fw=0.1.0-identity-rc1|proto=1|mp=1.29.0|caps=identity"
        channel.connect()
        channel.handle_line(response)
        self.assertEqual(channel.snapshot(), {"state": "waiting"})
        for now in (0, 1, 6, 12, 13):
            channel.service(sent.append)
        self.assertEqual(sent, ["?IDENTITY\n"] * 2)
        self.assertEqual(channel.snapshot(), {"state": "unanswered"})

        channel.connect()
        channel.service(sent.append)
        channel.handle_line(response)
        self.assertEqual(channel.snapshot()["firmware"], "0.1.0-identity-rc1")
        channel.disconnect()
        self.assertEqual(channel.snapshot(), {"state": "disconnected"})


if __name__ == "__main__":
    unittest.main()
