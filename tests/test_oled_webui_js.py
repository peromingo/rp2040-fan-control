"""Execute actual page JavaScript in a small DOM fixture; no browser/network."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node') or '/Applications/ChatGPT.app/Contents/Resources/node'
PAGE=ROOT/'plugin/src/usr/local/emhttp/plugins/rp2040-fan-control/pages/index.php'

@unittest.skipUnless(Path(NODE).is_file(),'Node is unavailable')
class OLEDJavaScriptTests(unittest.TestCase):
    def run_page(self,data,fail=False,submit=False):
        script=re.findall(r'<script>(.*?)</script>',PAGE.read_text(),re.S)[-1]
        script=re.sub(r'<\?=.*?\?>','""',script,flags=re.S)
        harness='''const vm=require('vm');const data=DATA;
const forms=['RECOVER','POWER'].map(kind=>({dataset:{oledForm:kind},elements:{oled_session:{value:''},expected_wanted:{value:''},oled_command:{value:''}},button:{disabled:false,textContent:''},querySelector(){return this.button},addEventListener(e,cb){this.submit=cb}}));
const metrics={};const root={querySelectorAll(sel){if(sel==='[data-oled-form]')return forms;if(sel==='[data-oled-command]')return forms.map(f=>f.button);return []},querySelector(sel){if(sel==='h2')return {after(){}};if(sel.includes('stale')||sel.includes('warnings'))return null;return metrics[sel]||(metrics[sel]={textContent:'',classList:{toggle(){}}})}};
const context={document:{querySelector(){return root},createElement(){return {dataset:{}}}},window:{setInterval(){}},fetch:async()=>{if(FAIL)throw Error('offline');return {ok:true,json:async()=>data}},console:{error(){}},Date,Number,String,Object};
vm.runInNewContext(SCRIPT,context);setImmediate(()=>{if(SUBMIT)forms[0].submit();process.stdout.write(JSON.stringify(forms.map(f=>({disabled:f.button.disabled,label:f.button.textContent,session:f.elements.oled_session.value,command:f.elements.oled_command.value,expected:f.elements.expected_wanted.value}))))});'''
        harness=harness.replace('DATA',json.dumps(data)).replace('SCRIPT',json.dumps(script)).replace('FAIL','true' if fail else 'false').replace('SUBMIT','true' if submit else 'false')
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'test.js';p.write_text(harness);r=subprocess.run([NODE,str(p)],capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stderr);return json.loads(r.stdout)
    def data(self,wanted='ON'):
        return {'fresh':True,'controls':True,'status':{'timestamp':time.time(),'oled':{'age_seconds':0}},
                'oled_controls':{'recover':True,'power':True,'session':'1234567890abcdef','wanted':wanted,'powered':wanted}}
    def test_physical_state_selects_explicit_on_or_off(self):
        on=self.run_page(self.data('ON'));off=self.run_page(self.data('OFF'))
        self.assertEqual(on[1]['command'],'OFF');self.assertEqual(on[1]['label'],'Apagar OLED')
        self.assertEqual(off[1]['command'],'ON');self.assertEqual(off[1]['label'],'Encender OLED');self.assertFalse(off[1]['disabled'])
    def test_old_snapshot_or_missing_support_disables(self):
        data=self.data();data['status']['timestamp']-=20
        self.assertTrue(all(b['disabled'] for b in self.run_page(data)))
        data=self.data();data['oled_controls']={};self.assertTrue(all(b['disabled'] for b in self.run_page(data)))
    def test_failed_live_request_disables_buttons(self):
        self.assertTrue(all(b['disabled'] for b in self.run_page(self.data(),fail=True)))
    def test_submit_disables_both_until_next_confirmed_state(self):
        self.assertTrue(all(b['disabled'] for b in self.run_page(self.data(),submit=True)))

if __name__=='__main__':unittest.main()
