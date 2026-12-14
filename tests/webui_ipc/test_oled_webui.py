"""Actual PHP OLED forms: capability gates, isolated IPC and result rendering."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[2]
PAGE=ROOT/'plugin/src/usr/local/emhttp/plugins/rp2040-fan-control/pages/index.php'

@unittest.skipUnless(shutil.which('php'),'PHP CLI is not installed')
class OLEDWebUITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.ipc=self.root/'ipc';self.ipc.mkdir()
        self.status={'timestamp':time.time(),'daemon':{'state':'running'},'serial':{'connected':True,'fail_safe':False},
                     'oled':{'supported':True,'fresh':True,'age_seconds':0,'session':'1234567890abcdef',
                             'wanted':'ON','powered':'ON','can_recover':True,'can_power':True,'alert_active':False}}
        self.save_status()
        ini=self.root/'var.ini';ini.write_text('csrf_token="synthetic_token"\n')
        helper=self.root/'helper';helper.write_text('#!/bin/sh\nif [ "$1" = status ]; then echo \'{"state":"running"}\'; else echo null; fi\n');helper.chmod(0o755)
        self.page=self.root/'index.php';self.page.write_text(PAGE.read_text().replace('/var/run/rp2040-fan-control/',str(self.ipc)+'/').replace('/var/local/emhttp/var.ini',str(ini)).replace('sudo -n /usr/local/sbin/rp2040-fan-control-webui',str(helper)))
    def tearDown(self):self.tmp.cleanup()
    def save_status(self): (self.ipc/'status.json').write_text(json.dumps(self.status))
    def run_php(self,method='GET',post=None,query=None,direct=False):
        payload=json.dumps({'post':post or {},'get':query or {}})
        code='''$p=json_decode($argv[2],true); $_SERVER['REQUEST_METHOD']=$argv[3]; $_SERVER['SCRIPT_FILENAME']=$argv[4]==='direct'?$argv[1]:'/synthetic-router.php'; $_SERVER['REQUEST_URI']='/Settings/RP2040FanControl'; $_POST=$p['post']; $_GET=$p['get']; include $argv[1];'''
        r=subprocess.run(['php','-r',code,str(self.page),payload,method,'direct' if direct else 'included'],capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stderr);self.assertNotIn('Warning:',r.stderr);return r.stdout
    def post(self,command='RECOVER',**extras):
        p={'operation':'set_oled','oled_command':command,'oled_session':'1234567890abcdef','expected_wanted':'ON','csrf_token':'synthetic_token'};p.update(extras)
        return self.run_php('POST',p)
    def test_supported_firmware_renders_buttons_and_power_intent(self):
        html=self.run_php();self.assertIn('Recuperar OLED',html);self.assertIn('Apagar OLED',html)
        self.assertIn('data-oled-command="RECOVER" type="submit" >',html)
        self.status['oled'].update(wanted='OFF',powered='OFF');self.save_status();html=self.run_php()
        self.assertIn('Encender OLED',html);self.assertIn('name="oled_command" value="ON"',html)
    def test_legacy_or_stale_firmware_cannot_publish_oled_request(self):
        self.status.pop('oled');self.save_status();html=self.post()
        self.assertIn('operación OLED no está disponible',html);self.assertFalse((self.ipc/'oled-command.json').exists())
    def test_stale_session_wrong_action_and_physical_state_rejected(self):
        for extra in ({'oled_session':'f'*16},{'oled_command':'TOGGLE'},{'oled_command':'OFF','expected_wanted':'OFF'}):
            html=self.post(**extra);self.assertIn('operación OLED no está disponible',html)
            self.assertFalse((self.ipc/'oled-command.json').exists())
    def test_publish_isolated_oled_slot_and_get_navigation_without_blank_page(self):
        mode=self.ipc/'command.json';mode.write_text('{"mode":"TURBO"}')
        html=self.post('OFF');p=json.loads((self.ipc/'oled-command.json').read_text())
        self.assertEqual(p['action'],'set_oled');self.assertEqual(p['oled_command'],'OFF');self.assertEqual(p['expected_wanted'],'ON')
        self.assertEqual(mode.read_text(),'{"mode":"TURBO"}');self.assertIn('window.location.replace(',html)
        self.assertIn('request_kind=oled',html);self.assertIn('<div class="rp2040-fan-control">',html)
    def test_pending_oled_slot_not_overwritten(self):
        p=self.ipc/'oled-command.json';p.write_text('{"sentinel":true}')
        html=self.post();self.assertIn('solicitud pendiente',html);self.assertEqual(p.read_text(),'{"sentinel":true}')
    def test_oled_result_never_claims_mode_transmission_and_isolated_live_result(self):
        rid='a'*32;result={'request_id':rid,'action':'set_oled','ok':False,'outcome':'unknown','message':'Resultado desconocido; no repetir.'}
        (self.ipc/'oled-result.json').write_text(json.dumps(result));(self.ipc/'command-result.json').write_text(json.dumps({'request_id':rid,'ok':True,'applied_mode':'TURBO'}))
        html=self.run_php(query={'request_id':rid,'request_kind':'oled'});self.assertIn(result['message'],html)
        self.assertIn('class="alert alert-danger" data-live="command-result"',html);self.assertNotIn('Modo aceptado por el daemon y transmitido por serie: TURBO',html)
        data=json.loads(self.run_php(query={'rp2040_live':'1','request_id':rid,'request_kind':'oled'}))
        self.assertEqual(data['command_result'],result);self.assertTrue(data['oled_controls']['recover'])
    def test_combined_snapshot_and_peer_age_disable_oled(self):
        self.status['timestamp']=time.time()-5;self.status['oled']['age_seconds']=12;self.save_status()
        html=self.post();self.assertIn('operación OLED no está disponible',html)
        self.assertFalse((self.ipc/'oled-command.json').exists())
    def test_direct_post_is_forbidden_for_oled_too(self):
        html=self.run_php('POST',{'operation':'set_oled','oled_command':'OFF'},direct=True)
        self.assertIn('Envía las operaciones mediante la página de Unraid',html)
        self.assertFalse((self.ipc/'oled-command.json').exists())

if __name__=='__main__':unittest.main()
