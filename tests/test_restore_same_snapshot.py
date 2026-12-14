import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('restore', ROOT / 'tools/restore_same_snapshot.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)


def image(byte=0):
    count=mod.FLASH_BYTES//256
    blocks=[]
    for i in range(count):
        block=bytearray(512)
        struct.pack_into('<8I',block,0,0x0a324655,0x9e5d5157,0x2000,0x10000000+i*256,256,i,count,0xe48bff56)
        block[32:288]=bytes([byte])*256
        struct.pack_into('<I',block,508,0x0ab16f30)
        blocks.append(block)
    return b''.join(blocks)


class FakeBoard:
    def __init__(self,data):
        self.before=data;self.after=data
        self.events=[];self.entered=False;self.failure=None;self.returned=True;self.tamper=False;self.on_enter=None;self.on_return=None

    def wait_boot(self):
        self.events.append('wait')
        if self.failure=='wait':raise RuntimeError('timeout')
        self.entered=True
        if self.on_enter:self.on_enter()

    def verify_identity(self,log):
        self.events.append(('identity',Path(log).name))
        if self.failure=='identity':raise RuntimeError('wrong physical flash ID')

    def target(self):
        self.events.append('target')
        if self.failure=='target':raise RuntimeError('USB identity changed')
        return []

    def command(self,args,log,timeout=180):
        self.events.append(tuple(args))
        name=args[0]
        if self.failure==name:raise RuntimeError(name+' failed')
        if name=='load' and self.failure=='interrupt':raise KeyboardInterrupt()
        if name=='save':
            before='-v' in args
            if not before and self.failure=='after-save':raise RuntimeError('post read failed')
            Path(args[-1]).write_bytes(self.before if before else self.after)
            if before and self.tamper:
                pinned=Path(log).parent/'restore-input.uf2'
                pinned.chmod(0o600);pinned.write_bytes(b'changed')

    def return_to_application(self,output,stopped):
        if self.entered:
            self.verify_identity(output/'identity-return.log')
            mod.permit_verified_bootsel(stopped)
            stopped()
            self.events.append('reboot')
        if self.on_return:self.on_return()
        return self.returned


class RestoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.data=image();cls.other=image(1)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.out=Path(self.temp.name)
        self.board=FakeBoard(self.data)

    def tearDown(self):self.temp.cleanup()

    def run_restore(self,stopped=lambda:None):
        return mod.restore(self.board,self.data,self.out,stopped,write=True)

    def loads(self):return [e for e in self.board.events if isinstance(e,tuple) and e[0]=='load']

    def test_valid_snapshot_and_checksum(self):
        self.assertEqual(len(mod.decode_snapshot(self.data,hashlib.sha256(self.data).hexdigest())),mod.FLASH_BYTES)

    def test_corrupt_hash_header_family_address_size_number_total_and_tail_rejected(self):
        with self.assertRaises(ValueError):mod.decode_snapshot(self.data,'0'*64)
        for offset in (0,4,8,12,16,20,24,28,508):
            with self.subTest(offset=offset):
                b=bytearray(self.data);b[offset]^=1
                with self.assertRaises(ValueError):mod.decode_snapshot(bytes(b))
        with self.assertRaises(ValueError):mod.decode_snapshot(self.data[:-1])

    def test_array_guard_requires_exact_stopped_line(self):
        state=self.out/'state'
        mounts=self.out/'mounts';mounts.write_text('1 0 0:1 / / rw - rootfs rootfs rw\n')
        for value in ('mdState="STARTED"\n','# mdState="STOPPED"\n','other=STOPPED\n'):
            state.write_text(value)
            with self.assertRaises(RuntimeError):mod.MaintenanceGuard(state,mounts)()
        state.write_text('foo=1\nmdState="STOPPED"\n');mod.MaintenanceGuard(state,mounts)()

    def test_success_writes_once_without_update_skip_flag_and_compares_full_read(self):
        result=self.run_restore()
        self.assertTrue(result['complete'])
        self.assertTrue(result['before_read_matches_snapshot'])
        self.assertTrue(result['after_read_matches_snapshot'])
        self.assertEqual(len(self.loads()),1)
        self.assertEqual(self.loads()[0][0:2],('load','-v'))
        self.assertNotIn('-u',self.loads()[0])
        self.assertEqual(self.board.events[-1],'reboot')
        self.assertEqual((self.out/'before-restore.uf2').read_bytes(),self.data)
        self.assertEqual((self.out/'after-restore.uf2').read_bytes(),self.data)
        self.assertTrue(json.loads((self.out/'result.json').read_text())['complete'])

    def test_changed_current_flash_aborts_before_write_and_returns_existing_program(self):
        self.board.before=self.other
        result=self.run_restore()
        self.assertFalse(result['complete']);self.assertFalse(self.loads())
        self.assertTrue(result['returned_to_application'])

    def test_invalid_fresh_backup_aborts_before_write(self):
        self.board.before=b'partial'
        result=self.run_restore()
        self.assertFalse(self.loads());self.assertTrue(result['returned_to_application'])

    def test_first_read_failure_does_not_write(self):
        self.board.failure='save'
        result=self.run_restore()
        self.assertFalse(self.loads());self.assertTrue(result['returned_to_application'])

    def test_identity_change_before_load_never_starts_write(self):
        self.board.failure='target'
        result=self.run_restore()
        self.assertFalse(self.loads());self.assertFalse(result['write_may_have_started'])

    def test_array_start_before_write_prevents_write_and_reboot(self):
        calls=0
        def stopped():
            nonlocal calls
            calls+=1
            if calls>=3:raise RuntimeError('array started')
        result=self.run_restore(stopped)
        self.assertFalse(self.loads());self.assertNotIn('reboot',self.board.events)
        self.assertFalse(result['returned_to_application'])

    def test_input_file_change_before_write_is_rejected(self):
        self.board.tamper=True
        result=self.run_restore()
        self.assertFalse(self.loads());self.assertTrue(result['returned_to_application'])

    def test_load_failure_leaves_bootsel_without_reboot(self):
        self.board.failure='load'
        result=self.run_restore()
        self.assertTrue(result['write_may_have_started']);self.assertFalse(result['load_verified'])
        self.assertNotIn('reboot',self.board.events);self.assertFalse(result['returned_to_application'])

    def test_keyboard_interrupt_during_load_never_reboots(self):
        self.board.failure='interrupt'
        result=self.run_restore()
        self.assertTrue(result['write_may_have_started']);self.assertNotIn('reboot',self.board.events)

    def test_post_read_mismatch_leaves_bootsel(self):
        self.board.after=self.other
        result=self.run_restore()
        self.assertTrue(result['load_verified']);self.assertFalse(result['after_read_matches_snapshot'])
        self.assertNotIn('reboot',self.board.events)

    def test_invalid_post_read_leaves_bootsel(self):
        self.board.after=b'partial'
        result=self.run_restore()
        self.assertTrue(result['load_verified']);self.assertNotIn('reboot',self.board.events)

    def test_post_read_transport_failure_returns_only_after_successful_load_verify(self):
        self.board.failure='after-save'
        result=self.run_restore()
        self.assertTrue(result['load_verified']);self.assertFalse(result['complete'])
        self.assertTrue(result['returned_to_application'])

    def test_missing_usb_return_prevents_success_report(self):
        self.board.returned=False
        result=self.run_restore()
        self.assertFalse(result['complete']);self.assertTrue(result['error'])

    def test_no_button_timeout_restores_normal_state_without_flash_write(self):
        self.board.failure='wait'
        result=self.run_restore()
        self.assertFalse(self.loads());self.assertNotIn('reboot',self.board.events)
        self.assertTrue(result['returned_to_application'])

    def test_cli_wrong_checksum_fails_before_board_or_version_tool_access(self):
        source=self.out/'snapshot.uf2';source.write_bytes(self.data)
        args=['restore','--port','unused','--picotool','unused','--snapshot',str(source),'--expected-sha256','0'*64,'--expected-flash-id','abc123','--check-only']
        with patch.object(mod.sys,'argv',args),patch.object(mod,'Board') as board,patch.object(mod.subprocess,'run') as command:
            with self.assertRaises(ValueError):mod.main()
        board.assert_not_called();command.assert_not_called()


class BoardSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.board=object.__new__(mod.Board)
        self.board.usb=self.root/'usb';self.board.usb.mkdir()
        self.board.port=Path('/dev/null')
        self.board.original=('2e8a','0005','fixture')
        self.board.pico='unused'
        self.board.boot_descriptor=None
        self.board.boot_location=None
        self.board.expected_flash_id=int('abc123',16)
        self.set_device('0003','FiXtUrE')
        for name,value in (('busnum','1'),('devnum','9')):(self.board.usb/name).write_text(value)

    def tearDown(self):self.temp.cleanup()

    def set_device(self,pid,serial):
        for name,value in (('idVendor','2e8a'),('idProduct',pid),('serial',serial)):
            (self.board.usb/name).write_text(value)

    def test_target_uses_bus_address_and_rejects_descriptor_changes_after_verification(self):
        self.assertEqual(self.board.target(),['--bus','1','--address','9','--vid','0x2e8a','--pid','0x0003'])
        self.board.boot_descriptor=self.board.descriptor()
        self.board.boot_location=self.board.usb_location()
        self.set_device('0003','other')
        with patch.object(mod.subprocess,'run') as command:
            with self.assertRaises(RuntimeError):self.board.command(['info'],self.root/'log')
        command.assert_not_called()
        self.assertFalse((self.root/'log').exists())

    def test_all_picotool_operations_omit_bootrom_serial_filter(self):
        self.set_device('0003','ROM_DIFFERENT_FROM_FLASH_ID')
        self.board.boot_descriptor=self.board.descriptor()
        self.board.boot_location=self.board.usb_location()
        for action in (['info','-d'],['save','-a','-v','snapshot.uf2'],
                       ['load','-v','snapshot.uf2'],['reboot','-a']):
            with self.subTest(action=action),patch.object(mod.subprocess,'run') as command:
                command.return_value.returncode=0
                self.board.command(action,self.root/'command.log')
                self.assertEqual(command.call_args.args[0],
                                 ['unused',*action,'--bus','1','--address','9',
                                  '--vid','0x2e8a','--pid','0x0003'])

    def test_identity_verification_runs_selection_without_usb_serial_filter(self):
        self.set_device('0003','ROM_DIFFERENT_FROM_FLASH_ID')
        def info(command,**kwargs):
            self.assertNotIn('--ser',command)
            kwargs['stdout'].write('type: RP2040\nflash size: 2048K\nflash id: 0xABC123\n')
            return type('Result',(),{'returncode':0})()
        with patch.object(mod.subprocess,'run',side_effect=info):
            self.board.verify_identity(self.root/'identity.log')
        self.assertEqual(self.board.boot_descriptor,('2e8a','0003','rom_different_from_flash_id'))
        self.assertEqual(self.board.boot_location,('1','9'))

    def test_wrong_physical_id_leaves_operations_blocked_without_serial_filter(self):
        def info(command,**kwargs):
            self.assertEqual(command[1:3],['info','-d'])
            self.assertNotIn('--ser',command)
            kwargs['stdout'].write('type: RP2040\nflash size: 2048K\nflash id: 0x1234\n')
            return type('Result',(),{'returncode':0})()
        with patch.object(mod.subprocess,'run',side_effect=info) as command:
            with self.assertRaises(RuntimeError):self.board.verify_identity(self.root/'identity.log')
            for action in ('save','load','reboot'):
                with self.assertRaises(RuntimeError):self.board.command([action],self.root/'blocked.log')
            self.assertEqual(command.call_count,1)
        self.assertIsNone(self.board.boot_descriptor)
        self.assertIsNone(self.board.boot_location)

    def test_save_write_and_reboot_require_verified_physical_identity(self):
        for action in ('save','load','reboot','erase'):
            with self.subTest(action=action),patch.object(mod.subprocess,'run') as command:
                with self.assertRaises((ValueError,RuntimeError)):
                    self.board.command([action],self.root/'log')
            command.assert_not_called()

    def test_bound_usb_address_change_is_rejected(self):
        self.board.boot_descriptor=self.board.descriptor()
        self.board.boot_location=self.board.usb_location()
        (self.board.usb/'devnum').write_text('10')
        with self.assertRaises(RuntimeError):self.board.target()

    def test_regular_file_is_not_accepted_as_restored_serial_port(self):
        self.set_device('0005','fixture')
        self.board.port=self.root/'regular';self.board.port.touch()
        self.assertFalse(self.board.is_original())

    def test_normal_mode_is_never_passed_to_picotool_command(self):
        self.set_device('0005','fixture')
        with self.assertRaises(RuntimeError):self.board.target()
        with patch.object(mod.subprocess,'run') as command:
            self.assertTrue(self.board.return_to_application(self.root,lambda:None))
        command.assert_not_called()

    def test_different_bootrom_usb_serial_is_accepted_then_actual_flash_id_is_verified(self):
        self.set_device('0003','ROM_FIXTURE')
        self.board.wait_boot()
        good='Device Information\n type: RP2040\n flash size: 2048K\n flash id: 0xABC123\n'
        with patch.object(self.board,'command',return_value=good):
            self.board.verify_identity(self.root/'identity.log')
        self.assertEqual(self.board.boot_descriptor,('2e8a','0003','rom_fixture'))
        self.set_device('0003','other-ROM')
        with self.assertRaises(RuntimeError):self.board.target()

    def test_wrong_flash_id_chip_and_capacity_are_rejected(self):
        good='type: RP2040\nflash size: 2048K\nflash id: 0xABC123\n'
        for text in (good.replace('ABC123','1234'),good.replace('RP2040','RP2350'),good.replace('2048K','4096K'),'missing metadata'):
            with self.subTest(text=text),patch.object(self.board,'command',return_value=text):
                with self.assertRaises(RuntimeError):self.board.verify_identity(self.root/'identity.log')

    def test_cleanup_revalidates_physical_id_before_reboot(self):
        with patch.object(self.board,'command',return_value='type: RP2040\nflash size: 2048K\nflash id: 0x1234\n') as command:
            with self.assertRaises(RuntimeError):self.board.return_to_application(self.root,lambda:None)
        self.assertEqual(command.call_args.args[0],['info','-d'])

    def test_bound_boot_descriptor_change_prevents_targeting(self):
        self.board.boot_descriptor=('2e8a','0003','fixture')
        self.set_device('0003','other')
        with patch.object(mod.time,'monotonic',side_effect=[0,1,100]),patch.object(mod.time,'sleep'),patch.object(mod.subprocess,'run') as command:
            self.assertFalse(self.board.return_to_application(self.root,lambda:None))
        command.assert_not_called()


class MaintenanceGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.state=self.root/'state';self.state.write_text('mdState="STOPPED"\n')
        self.mounts=self.root/'mounts';self.mounts.write_text('1 0 0:1 / / rw - rootfs rootfs rw\n')
        self.guard=mod.MaintenanceGuard(self.state,self.mounts)

    def tearDown(self):self.temp.cleanup()

    def error(self):self.state.write_text('mdState="ERROR:TOO_MANY_MISSING_DISKS"\n')

    def test_missing_disk_error_is_not_allowed_as_initial_state(self):
        self.error()
        with self.assertRaises(RuntimeError):self.guard()
        with self.assertRaises(RuntimeError):self.guard.allow_bootsel_error()

    def test_stopped_entry_alone_does_not_authorize_later_missing_disk_error(self):
        self.guard();self.error()
        with self.assertRaises(RuntimeError):self.guard()

    def test_only_confirmed_bootsel_after_stopped_entry_allows_observed_error(self):
        self.guard();self.guard.allow_bootsel_error();self.error();self.guard()
        self.state.write_text('mdState="STARTED"\n')
        with self.assertRaises(RuntimeError):self.guard()
        self.state.write_text('mdState="ERROR:OTHER"\n')
        with self.assertRaises(RuntimeError):self.guard()

    def test_array_unassigned_and_pool_local_mounts_are_rejected(self):
        for point,source,kind in (('/mnt/disk1','/dev/md1','xfs'),('/mnt/disks/data','/dev/sdb1','xfs'),('/mnt/cache','/dev/nvme0n1p1','btrfs'),('/other','/dev/mapper/md1p1','xfs')):
            with self.subTest(point=point):
                self.mounts.write_text('1 0 8:1 / %s rw - %s %s rw\n' % (point,kind,source))
                with self.assertRaises(RuntimeError):self.guard()

    def test_boot_flash_and_remote_or_empty_shfs_mounts_are_not_local_data_disks(self):
        self.mounts.write_text('1 0 8:1 / /boot rw - vfat /dev/sdf1 rw\n2 0 0:1 / /mnt/user rw - fuse.shfs shfs rw\n3 0 0:2 / /mnt/remotes/share rw - cifs //example/share rw\n')
        self.guard()

    def test_mount_or_array_state_ambiguity_fails_closed(self):
        self.mounts.write_text('malformed\n')
        with self.assertRaises(RuntimeError):self.guard()
        self.mounts.write_text('1 0 0:1 / / rw - rootfs rootfs rw\n')
        self.state.write_text('mdState="STOPPED"\nmdState="STARTED"\n')
        with self.assertRaises(RuntimeError):self.guard()

    def test_real_transition_rehearsal_never_loads_and_recovers_error_state(self):
        data=image();board=FakeBoard(data)
        board.on_enter=self.error
        board.on_return=lambda:self.state.write_text('mdState="STOPPED"\n')
        out=self.root/'out';out.mkdir()
        result=mod.restore(board,data,out,self.guard,write=False)
        self.assertTrue(result['cycle_check_complete'])
        self.assertFalse(result['complete'])
        self.assertFalse(result['write_may_have_started'])
        self.assertFalse(any(isinstance(e,tuple) and e[0]=='load' for e in board.events))
        self.assertEqual(self.state.read_text(),'mdState="STOPPED"\n')

    def test_wrong_physical_id_does_not_authorize_error_or_reset(self):
        data=image();board=FakeBoard(data);board.failure='identity';board.on_enter=self.error
        out=self.root/'out';out.mkdir()
        result=mod.restore(board,data,out,self.guard,write=False)
        self.assertFalse(result['cycle_check_complete'])
        self.assertFalse(self.guard.verified_bootsel)
        self.assertNotIn('reboot',board.events)

    def test_mounted_data_detected_after_bootsel_prevents_flash_write_and_reset(self):
        data=image();board=FakeBoard(data)
        def enter():
            self.error();self.mounts.write_text('1 0 8:1 / /mnt/disk1 rw - xfs /dev/md1 rw\n')
        board.on_enter=enter
        out=self.root/'out';out.mkdir()
        result=mod.restore(board,data,out,self.guard,write=True)
        self.assertFalse(result['write_may_have_started'])
        self.assertFalse(result['returned_to_application'])
        self.assertNotIn('reboot',board.events)


class AuxiliaryTmpfsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.state=self.root/'state';self.state.write_text('mdState="STOPPED"\n')
        self.mounts=self.root/'mounts'
        self.fixture=('1 0 0:1 / /boot rw - zfs bootpool/boot rw\n'
                      '2 0 0:2 / /mnt rw - rootfs rootfs rw\n'
                      '3 0 0:3 / /mnt/disks rw - tmpfs tmpfs rw\n'
                      '4 0 0:4 / /mnt/remotes rw - tmpfs tmpfs rw\n'
                      '5 0 0:5 / /mnt/addons rw - tmpfs tmpfs rw\n'
                      '6 0 0:6 / /mnt/rootshare rw - tmpfs tmpfs rw\n')
        self.mounts.write_text(self.fixture)
        self.guard=mod.MaintenanceGuard(self.state,self.mounts)

    def tearDown(self):self.temp.cleanup()

    def test_auxiliary_tmpfs_roots_with_zfs_boot_are_allowed(self):
        self.guard()
        self.assertTrue(self.guard.initial_stopped)

    def test_real_child_volume_is_not_hidden_by_accepted_tmpfs_parent(self):
        self.mounts.write_text(self.fixture+'7 0 8:1 / /mnt/disks/data rw - xfs /dev/sdb1 rw\n')
        with self.assertRaises(RuntimeError):self.guard()

    def test_real_filesystems_at_auxiliary_paths_are_still_rejected(self):
        for path in ('/mnt/disks','/mnt/remotes','/mnt/addons','/mnt/rootshare'):
            for filesystem in ('xfs','btrfs','zfs'):
                with self.subTest(path=path,filesystem=filesystem):
                    self.mounts.write_text('1 0 8:1 / %s rw - %s data/source rw\n' % (path,filesystem))
                    with self.assertRaises(RuntimeError):self.guard()

    def test_unknown_tmpfs_data_child_remains_blocked(self):
        self.mounts.write_text(self.fixture+'7 0 0:9 / /mnt/disks/temporary-data rw - tmpfs tmpfs rw\n')
        with self.assertRaises(RuntimeError):self.guard()

    def test_auxiliary_roots_work_through_expected_error_and_read_only_return(self):
        data=image();board=FakeBoard(data)
        board.on_enter=lambda:self.state.write_text('mdState="ERROR:TOO_MANY_MISSING_DISKS"\n')
        board.on_return=lambda:self.state.write_text('mdState="STOPPED"\n')
        out=self.root/'out';out.mkdir()
        result=mod.restore(board,data,out,self.guard,write=False)
        self.assertTrue(result['cycle_check_complete'])
        self.assertTrue(result['transient_missing_disk_error_accepted'])
        self.assertFalse(result['write_may_have_started'])
        self.assertFalse(any(isinstance(e,tuple) and e[0]=='load' for e in board.events))


if __name__=='__main__':unittest.main()
