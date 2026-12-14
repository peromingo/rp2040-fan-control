"""Read-only storage readiness checks, with synthetic identities and clocks."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('storage_readiness',ROOT/'tools/wait_for_storage.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
A=('serial-model','serial-a','model a')
B=('wwn','wwn-b')
BASE={'schema_version':1,'daemon_version':'rc3','devices':[list(A),list(B)]}

def good_status(now=100):
    return {'timestamp':now,'daemon':{'state':'running','pid':42,'version':'rc3'},
            'serial':{'state':'CONNECTED','connected':True,'fail_safe':False,'last_tx_age_seconds':0}}

class Clock:
    def __init__(self):self.now=0
    def tick(self):return self.now
    def sleep(self,delay):self.now+=delay

class StorageReadinessTests(unittest.TestCase):
    def wait(self, sequences=None, states=None, statuses=None, **options):
        clock=Clock();sequences=iter(sequences or [[A,B]]*20)
        states=iter(states or ['mdState="STOPPED"']*20)
        statuses=iter(statuses or [good_status()]*20)
        return mod.wait_ready(BASE,timeout=8,interval=2,scan=lambda **kw:next(sequences),
            state=lambda:next(states),status=lambda:next(statuses),alive=lambda pid:True,
            monotonic=clock.tick,wall=lambda:100,sleep=clock.sleep,**options)

    def test_device_letters_order_and_model_whitespace_do_not_define_identity(self):
        docs=[{'name':'sda','type':'disk','wwn':None,'serial':'SERIAL-A','model':'MODEL  A'},
              {'name':'sdb','type':'disk','wwn':'WWN-B','serial':'bridge','model':'other'}]
        expected=mod.disk_ids({'blockdevices':docs})
        docs[0]['name']='sdd';docs[1]['name']='sdc';docs.reverse()
        self.assertEqual(expected,mod.disk_ids({'blockdevices':docs}));self.assertEqual(expected,[A,B])

    def test_wwn_is_used_before_bridge_serial(self):
        device={'type':'disk','wwn':'WWN-B','serial':'bridge-a','model':'generic'}
        first=mod.disk_ids({'blockdevices':[device]});device['serial']='bridge-b'
        self.assertEqual(first,mod.disk_ids({'blockdevices':[device]}))

    def test_non_disk_entries_are_not_physical_disks(self):
        doc={'blockdevices':[{'type':'loop'},{'type':'rom'},
              {'type':'disk','serial':'SERIAL-A','model':'MODEL A'}]}
        self.assertEqual(mod.disk_ids(doc),[A])

    def sysfs_fixture(self, root, name='zram0', virtual=True):
        target=root/('devices/virtual/block' if virtual else 'devices/pci0000:00/block')/name
        target.mkdir(parents=True)
        link=root/'class/block'/name;link.parent.mkdir(parents=True,exist_ok=True)
        link.symlink_to(target,target_is_directory=True)
        return target

    def test_actual_disk_typed_virtual_zram_is_excluded_from_six_disk_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.sysfs_fixture(root)
            disks=[{'name':'sd'+str(i),'type':'disk','model':'model '+str(i),'serial':'fixture-'+str(i)} for i in range(6)]
            zram={'name':'zram0','type':'disk','size':0,'model':None,'serial':None,'wwn':None}
            self.assertEqual(len(mod.disk_ids({'blockdevices':disks+[zram]},root)),6)
            self.assertTrue(mod.verified_virtual_zram('zram0',root))

    def test_configured_nonzero_virtual_zram_is_also_memory_not_a_physical_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.sysfs_fixture(root,'zram12')
            doc={'blockdevices':[{'type':'disk','serial':'serial-a','model':'model a'},
                                 {'name':'zram12','type':'disk','size':1024**3}]}
            self.assertEqual(mod.disk_ids(doc,root),[A])

    def test_zram_name_resolving_to_physical_path_is_not_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.sysfs_fixture(root,virtual=False)
            disk={'name':'zram0','type':'disk','serial':'serial-a','model':'model a'}
            self.assertFalse(mod.verified_virtual_zram('zram0',root))
            self.assertEqual(mod.disk_ids({'blockdevices':[disk]},root),[A])
            disk['serial']=None
            with self.assertRaises(ValueError):mod.disk_ids({'blockdevices':[disk]},root)

    def test_zram_name_with_missing_or_broken_sysfs_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);link=root/'class/block/zram0';link.parent.mkdir(parents=True)
            for broken in (False,True):
                if broken:link.symlink_to(root/'missing')
                with self.subTest(broken=broken):
                    self.assertFalse(mod.verified_virtual_zram('zram0',root))
                    with self.assertRaises(ValueError):mod.disk_ids({'blockdevices':[{'name':'zram0','type':'disk','size':0}]},root)

    def test_zero_size_physical_disk_and_other_virtual_disk_keep_id_requirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.sysfs_fixture(root,'sda',virtual=False)
            self.sysfs_fixture(root,'unknown0')
            for name in ('sda','unknown0'):
                with self.subTest(name=name),self.assertRaises(ValueError):
                    mod.disk_ids({'blockdevices':[{'name':name,'type':'disk','size':0}]},root)

    def test_zram_only_inventory_is_not_a_valid_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.sysfs_fixture(root)
            with self.assertRaises(ValueError):mod.disk_ids({'blockdevices':[{'name':'zram0','type':'disk'}]},root)

    def test_zram_filter_does_not_accept_name_prefixes_or_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ('zram','zram0extra','../zram0','/dev/zram0',None,0):
                with self.subTest(name=name):self.assertFalse(mod.verified_virtual_zram(name,root))

    def test_duplicate_missing_or_empty_identifiers_fail_closed(self):
        disk={'type':'disk','serial':'same','model':'same'}
        for document in ({'blockdevices':[]},{'blockdevices':[disk,disk]},
                         {'blockdevices':[{'type':'disk','model':'no serial'}]},{}):
            with self.subTest(document=document),self.assertRaises(ValueError):mod.disk_ids(document)

    def test_late_disks_and_transient_array_error_are_waited_for(self):
        result=self.wait(sequences=[[A],[A,B],[A,B],[A,B]],
                         states=['mdState="ERROR:TOO_MANY_MISSING_DISKS"']+['mdState="STOPPED"']*3)
        self.assertTrue(result['storage_ready']);self.assertEqual(result['elapsed_seconds'],6)
        self.assertEqual(result['stable_samples'],3)

    def test_three_consecutive_healthy_samples_required(self):
        result=self.wait(sequences=[[A,B],[A],[A,B],[A,B]],stable_samples=3)
        self.assertFalse(result['storage_ready']);self.assertEqual(result['elapsed_seconds'],8)
        self.assertEqual(result['stable_samples'],2)

    def test_wrong_disks_with_same_count_are_not_accepted(self):
        result=self.wait(sequences=[[A,('wwn','other')]]*10)
        self.assertFalse(result['storage_ready']);self.assertEqual(result['missing_disks'],1)
        self.assertEqual(result['extra_disks'],1)

    def test_unexpected_or_duplicate_disks_block_readiness(self):
        for present in ([A,B,('wwn','unexpected')],[A,A]):
            with self.subTest(present=present):self.assertFalse(self.wait(sequences=[present]*10)['storage_ready'])

    def test_array_must_be_stopped_even_when_all_disks_exist(self):
        for state in ('mdState="STARTED"','mdState="ERROR:OTHER"','',
                      'mdState="STOPPED"\nmdState="STARTED"'):
            with self.subTest(state=state):self.assertFalse(self.wait(states=[state]*10)['storage_ready'])

    def test_stale_future_or_nonfinite_status_does_not_pass(self):
        for stamp in (0,101,float('nan'),float('inf')):
            status=good_status(stamp)
            with self.subTest(stamp=stamp):self.assertFalse(self.wait(statuses=[status]*10)['storage_ready'])

    def test_disconnected_failsafe_old_tx_dead_or_wrong_version_daemon_block(self):
        status=good_status()
        for field,value in (('connected',False),('fail_safe',True),('last_tx_age_seconds',11),
                            ('last_tx_age_seconds',True),('state','DISCONNECTED')):
            status=good_status();status['serial'][field]=value
            with self.subTest(field=field):self.assertFalse(self.wait(statuses=[status]*10)['storage_ready'])
        self.assertFalse(mod.daemon_ready(good_status(),100,alive=lambda pid:False))
        self.assertFalse(mod.daemon_ready(good_status(),100,alive=lambda pid:True,version='different'))

    def test_missing_status_file_is_waited_for_without_mutation(self):
        clock=Clock()
        def absent():raise FileNotFoundError('not ready')
        result=mod.wait_ready(BASE,timeout=3,interval=1,scan=lambda **kw:[A,B],state=lambda:'mdState="STOPPED"',
            status=absent,monotonic=clock.tick,wall=lambda:100,sleep=clock.sleep)
        self.assertFalse(result['storage_ready']);self.assertEqual(result['elapsed_seconds'],3)

    def test_invalid_baseline_is_rejected(self):
        for data in ({},dict(BASE,devices=[]),dict(BASE,devices=[list(A),list(A)]),
                     dict(BASE,devices=[['name','sda']])):
            with self.subTest(data=data),self.assertRaises(ValueError):mod.validate_baseline(data)

    def test_invalid_timeout_is_rejected(self):
        for timeout in (0,-1,float('nan'),601):
            with self.subTest(timeout=timeout),self.assertRaises(ValueError):mod.wait_ready(BASE,timeout=timeout)

    def test_process_check_requires_matching_command_and_pid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'42').mkdir();p=root/'42/cmdline'
            p.write_bytes(b'python3\0/app/rp2040_fan_control_webui_dev.py\0')
            self.assertTrue(mod.process_alive(42,root))
            p.write_bytes(b'python3\0/unrelated.py\0');self.assertFalse(mod.process_alive(42,root))
            self.assertFalse(mod.process_alive(True,root));self.assertFalse(mod.process_alive(0,root))

    def test_capture_is_private_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'baseline.json';array=Path(tmp)/'array';status=Path(tmp)/'status'
            array.write_text('mdState="STOPPED"');status.write_text(json.dumps(good_status()))
            with patch.object(mod,'ARRAY',array),patch.object(mod,'STATUS',status),patch.object(mod.time,'time',return_value=100),patch.object(mod,'daemon_ready',return_value=True),patch.object(mod,'inventory',return_value=[A,B]):
                result=mod.capture(path)
                self.assertEqual(result['captured_disks'],2)
                self.assertEqual(path.stat().st_mode & 0o777,0o600)
                with self.assertRaises(FileExistsError):mod.capture(path)
                self.assertEqual(mod.validate_baseline(json.loads(path.read_text())),[A,B])
                array.write_text('mdState="STARTED"')
                with self.assertRaises(RuntimeError):mod.capture(Path(tmp)/'other')

    def test_inventory_uses_only_readonly_listing_with_timeout(self):
        class Result:stdout=json.dumps({'blockdevices':[{'type':'disk','serial':'serial-a','model':'model a'}]})
        with patch.object(mod.subprocess,'run',return_value=Result()) as run:
            self.assertEqual(mod.inventory(timeout=2),[A])
        self.assertEqual(run.call_args.args[0],['lsblk','--json','--nodeps','--output','NAME,TYPE,MODEL,SERIAL,WWN'])
        self.assertEqual(run.call_args.kwargs['timeout'],2)

if __name__=='__main__':unittest.main()
