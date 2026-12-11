"""Execute actual page JavaScript in a small DOM fixture; no browser/network."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node') or '/Applications/ChatGPT.app/Contents/Resources/node'
PAGE = ROOT / 'plugin/src/usr/local/emhttp/plugins/rp2040-fan-control/pages/index.php'


@unittest.skipUnless(Path(NODE).is_file(), 'Node is unavailable')
class OLEDJavaScriptTests(unittest.TestCase):
    def run_page(self, *snapshots, submit=False):
        script = re.findall(r'<script>(.*?)</script>', PAGE.read_text(), re.S)[-1]
        script = re.sub(r'<\?=.*?\?>', '""', script, flags=re.S)
        harness = r"""
const vm = require('vm');
const snapshots = SNAPSHOTS;
const forms = ['RECOVER', 'POWER'].map(kind => ({
  dataset: {oledForm: kind},
  elements: {oled_session: {value: ''}, expected_wanted: {value: ''}, oled_command: {value: ''}},
  button: {disabled: false, textContent: ''},
  querySelector() { return this.button; },
  addEventListener(event, callback) { this.submit = callback; }
}));
const metrics = {};
const previewLines = {hidden: true};
const root = {
  querySelectorAll(selector) {
    if (selector === '[data-oled-form]') return forms;
    if (selector === '[data-oled-command]') return forms.map(form => form.button);
    return [];
  },
  querySelector(selector) {
    if (selector === 'h2') return {after() {}};
    if (selector === '[data-oled-preview-lines]') return previewLines;
    if (selector.includes('stale') || selector.includes('warnings')) return null;
    return metrics[selector] || (metrics[selector] = {textContent: '', classList: {toggle() {}}});
  }
};
let refresh, requests = 0;
const context = {
  document: {querySelector() { return root; }, createElement() { return {dataset: {}}; }},
  window: {setInterval(callback) { refresh = callback; }},
  fetch: async () => {
    const data = snapshots[requests++];
    if (data === null) throw Error('offline');
    return {ok: true, json: async () => data};
  },
  console: {error() {}}, Date, Number, String, Object
};
function read() {
  const keys = ['note', 'cpu', 'mode', 'fan1-temp', 'fan1-pwm', 'fan2-temp', 'fan2-pwm'];
  return {
    buttons: forms.map(form => ({
      disabled: form.button.disabled,
      label: form.button.textContent,
      command: form.elements.oled_command.value
    })),
    preview: {
      hidden: previewLines.hidden,
      ...Object.fromEntries(keys.map(key =>
        [key, metrics['[data-live="oled-preview-' + key + '"]']?.textContent]))
    }
  };
}
vm.runInNewContext(SCRIPT, context);
(async () => {
  const nextTick = () => new Promise(resolve => setImmediate(resolve));
  await nextTick();
  if (SUBMIT) forms[0].submit();
  const states = [read()];
  for (let i = 1; i < snapshots.length; i++) {
    await refresh();
    states.push(read());
  }
  process.stdout.write(JSON.stringify({states, requests}));
})();
"""
        harness = (harness.replace('SNAPSHOTS', json.dumps(snapshots))
                   .replace('SCRIPT', json.dumps(script))
                   .replace('SUBMIT', 'true' if submit else 'false'))
        with tempfile.TemporaryDirectory() as td:
            fixture = Path(td) / 'test.js'
            fixture.write_text(harness)
            result = subprocess.run([NODE, str(fixture)], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output['requests'], len(snapshots))
        return output['states']

    def data(self, wanted='ON'):
        return {
            'fresh': True, 'controls': True,
            'status': {
                'timestamp': time.time(), 'oled': {'age_seconds': 0},
                'mode': 'AUTO', 'cpu_temperature_c': 37.5,
                'fans': {
                    'fan1': {'temperature_c': 38, 'command_percent': 40, 'target_percent': 70},
                    'fan2': {'temperature_c': 33, 'command_percent': 33},
                },
            },
            'oled_controls': {
                'recover': True, 'power': True, 'session': '1234567890abcdef',
                'wanted': wanted, 'powered': wanted,
            }
        }

    def test_physical_state_selects_explicit_on_or_off(self):
        on, off = (state['buttons'] for state in self.run_page(self.data(), self.data('OFF')))
        self.assertEqual(on[1]['command'], 'OFF')
        self.assertEqual(on[1]['label'], 'Apagar OLED')
        self.assertEqual(off[1]['command'], 'ON')
        self.assertEqual(off[1]['label'], 'Encender OLED')
        self.assertFalse(off[1]['disabled'])

    def test_old_snapshot_or_missing_support_disables(self):
        stale = self.data()
        stale['status']['timestamp'] -= 20
        unsupported = self.data()
        unsupported['oled_controls'] = {}
        for state in self.run_page(stale, unsupported):
            self.assertTrue(all(button['disabled'] for button in state['buttons']))

    def test_failed_live_request_disables_buttons(self):
        state, = self.run_page(None)
        self.assertTrue(all(button['disabled'] for button in state['buttons']))

    def test_submit_disables_both_until_next_confirmed_state(self):
        state, = self.run_page(self.data(), submit=True)
        self.assertTrue(all(button['disabled'] for button in state['buttons']))
        self.assertFalse(state['preview']['hidden'])

    def test_preview_blanks_on_confirmed_off_and_restores_latest_values(self):
        off = self.data()
        off['oled_controls']['powered'] = 'OFF'
        later = self.data()
        later['status']['fans']['fan1']['command_percent'] = 55
        lit, blank, relit = (state['preview'] for state in self.run_page(self.data(), off, later))
        self.assertFalse(lit['hidden'])
        self.assertEqual(lit['cpu'], '37,5 °C')
        self.assertEqual(lit['mode'], 'AUTO')
        self.assertEqual(lit['fan1-temp'], '38,0 °C')
        self.assertEqual(lit['fan1-pwm'], 'PWM 40%')
        self.assertEqual(lit['fan2-pwm'], 'PWM 33%')
        self.assertTrue(blank['hidden'])
        self.assertEqual(blank['note'], '· Apagada')
        self.assertEqual(blank['cpu'], '—')
        self.assertFalse(relit['hidden'])
        self.assertEqual(relit['fan1-pwm'], 'PWM 55%')

    def test_preview_follows_confirmed_power_during_thermal_alert(self):
        alert = self.data('OFF')
        alert['status']['oled']['alert_active'] = True
        alert['oled_controls'].update(powered='ON', power=False)
        state, = self.run_page(alert)
        self.assertFalse(state['preview']['hidden'])
        self.assertEqual(state['preview']['note'], '')

    def test_preview_hides_previous_readings_when_status_is_lost(self):
        stale = self.data()
        stale['status']['oled']['age_seconds'] = 16
        states = self.run_page(self.data(), stale, self.data(), None)
        for state in states[1::2]:
            self.assertTrue(state['preview']['hidden'])
            self.assertEqual(state['preview']['note'], '· Sin estado reciente')
            self.assertEqual(state['preview']['fan1-pwm'], '—')


if __name__ == '__main__':
    unittest.main()
