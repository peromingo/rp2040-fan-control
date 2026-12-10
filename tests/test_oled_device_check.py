"""Procedural device-check regressions with public fake peripherals only."""
import importlib.util
from pathlib import Path
import unittest
from contextlib import redirect_stdout
import io
from test_oled_recovery_candidate import Clock,Bus,Reset,fw

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('oled_device_check',ROOT/'tools/check_oled_recovery_on_device.py')
check=importlib.util.module_from_spec(spec);spec.loader.exec_module(check)

class PWM:
    def __init__(self):self.current=35;self.calls=[];self.fail=False
    def duty_u16(self,value=None):
        if value is not None:
            self.calls.append(value)
            if self.fail:raise OSError('fixture PWM')
            self.current=value
        return self.current

class Pin:
    def __init__(self):self.writes=[]
    def value(self,*args):
        if args:self.writes.append(args[0]);raise AssertionError('No SATA writes allowed')
        return 1

class OLEDDeviceCheckTests(unittest.TestCase):
    def setup_namespace(self):
        clock=Clock();clock.sleep_ms=lambda ms:clock.advance(ms)
        bus=Bus();screen=fw.OLEDRecovery(bytearray(512),lambda:bus,Reset(),clock)
        for _ in range(100):screen.service(clock.advance(10),True)
        return {'fan1':PWM(),'fan2':PWM(),'g14':Pin(),'g24':Pin(),'oled':screen,'time':clock,
                'display_on':True,'last_valid_packet':123}

    def test_complete_check_recovers_and_preserves_control_metadata(self):
        ns=self.setup_namespace()
        with redirect_stdout(io.StringIO()):result=check._oled_run_check(ns)
        self.assertTrue(result['manual_ok']);self.assertTrue(result['automatic_ok'])
        self.assertTrue(result['screen_off_preserved']);self.assertGreaterEqual(result['automatic_ms'],30000)
        self.assertEqual(ns['g14'].writes,[]);self.assertEqual(ns['g24'].writes,[])
        self.assertEqual(ns['fan1'].calls,[65535]);self.assertEqual(ns['fan2'].calls,[65535])
        self.assertEqual(ns['last_valid_packet'],123);self.assertTrue(ns['display_on'])
        self.assertEqual(result['final_oled']['failures'],1)

    def test_wrong_firmware_refuses_oled_actions_after_maximum_pwm(self):
        ns=self.setup_namespace();screen=ns['oled'];screen.VERSION='unexpected';before=screen.initializations
        with redirect_stdout(io.StringIO()),self.assertRaises(RuntimeError):check._oled_run_check(ns)
        self.assertEqual(screen.initializations,before)
        self.assertEqual(ns['fan1'].calls,[65535]);self.assertEqual(ns['fan2'].calls,[65535])

    def test_pwm_failure_still_attempts_both_channels_and_stops_before_display(self):
        ns=self.setup_namespace();ns['fan1'].fail=True;before=ns['oled'].initializations
        with redirect_stdout(io.StringIO()),self.assertRaises(RuntimeError):check._oled_run_check(ns)
        self.assertEqual(ns['fan1'].calls,[65535]);self.assertEqual(ns['fan2'].calls,[65535])
        self.assertEqual(ns['oled'].initializations,before)

if __name__=='__main__':unittest.main()
