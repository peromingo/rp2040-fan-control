# Isolated Unix MicroPython checks. Bus and OLED reset are artificial objects.
import sys
import time
assert sys.platform in ('linux', 'darwin', 'freebsd')
assert sys.implementation.name == 'micropython'
assert sys.implementation.version[:3] == (1, 29, 0)
count = 0

def check(value):
    global count
    assert value
    count += 1

class Clock:
    def __init__(self):self.now = 0
    def ticks_ms(self):return self.now
    def ticks_diff(self, a, b):return time.ticks_diff(a, b)
    def advance(self, ms=10):self.now = time.ticks_add(self.now, ms);return self.now

class Bus:
    def __init__(self):self.calls=[];self.fail=False;self.partial=False
    def writeto(self, addr, data):
        self.calls.append((addr, bytes(data)))
        if self.fail:raise OSError('fixture I2C')
        return len(data)-1 if self.partial else len(data)

class Reset:
    def __init__(self):self.calls=[]
    def value(self, value):self.calls.append(value)

clock=Clock();bus=Bus();reset=Reset()
oled=OLEDRecovery(bytearray(b'A'*512),lambda:bus,reset,clock)
oled.show()
check(not bus.calls and not reset.calls)
one_per_turn=True
for _ in range(100):
    before=len(bus.calls);oled.service(clock.advance(),True)
    one_per_turn=one_per_turn and len(bus.calls)-before<=1
check(oled.available)
check(reset.calls==[0,1])
check(one_per_turn)
check(b''.join(data[1:] for _,data in bus.calls if data[0]==0x40)==b'A'*512)
check(all(addr==0x3c for addr,data in bus.calls))
check(all(len(data)<=33 for _,data in bus.calls))
oled.buffer[:]=b'B'*512;oled.show()
oled.buffer[:]=b'C'*512;oled.show()
check(oled.pending==b'C'*512)
before=len(bus.calls)
check(oled.request_recovery(clock.ticks_ms()))
check(len(bus.calls)==before)
for _ in range(100):oled.service(clock.advance(),True)
check(oled.initializations==2)
oled.service(clock.advance(),False)
check(not oled.powered and bus.calls[-1][1]==bytes((0,0xAE)))
bus.partial=True
oled.service(clock.advance(),True)
check(not oled.available and oled.stage=='backoff')
clock2=Clock();bus2=Bus();bus2.fail=True
calls=[0]
def broken_factory():
    calls[0]+=1
    raise OSError('fixture factory')
other=OLEDRecovery(bytearray(512),broken_factory,Reset(),clock2)
for delay in (10,30000,30000,30000,30000):other.service(clock2.advance(delay),True)
check(calls[0]==3 and other.stage=='disabled')
clock3=Clock();clock3.now=time.ticks_add(0,-50)
third=OLEDRecovery(bytearray(512),lambda:Bus(),Reset(),clock3)
for _ in range(100):third.service(clock3.advance(),True)
check(third.available)
clock4=Clock();bus4=Bus();fourth=OLEDRecovery(bytearray(512),lambda:bus4,Reset(),clock4)
fourth.request_recovery(clock4.ticks_ms())
for _ in range(100):fourth.service(clock4.advance(),False)
check(fourth.available and not fourth.powered and bus4.calls[-1][1]==bytes((0,0xAE)))
print('OLED_MICROPYTHON_OK',count)
