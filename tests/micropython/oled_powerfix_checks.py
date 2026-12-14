# Fake controller with multi-byte command state, pinned Unix MicroPython only.
import sys,time
assert sys.implementation.name=='micropython'
assert sys.implementation.version[:3]==(1,29,0)
assert sys.platform in ('linux','darwin','freebsd')
count=0
def check(value):
    global count
    assert value
    count+=1
class Clock:
    def __init__(self):self.now=0
    def ticks_ms(self):return self.now
    def ticks_diff(self,a,b):return time.ticks_diff(a,b)
    def advance(self,ms=10):self.now=time.ticks_add(self.now,ms);return self.now
class Bus:
    ARGS={0x21:2,0x22:2,0xD5:1,0xA8:1,0xD3:1,0x8D:1,0x20:1,0xDA:1,0x81:1,0xD9:1,0xDB:1}
    def __init__(self):self.pending=0;self.on=False;self.calls=[];self.pixels=bytearray();self.partial=False
    def writeto(self,addr,data):
        data=bytes(data);self.calls.append((addr,data));accepted=len(data)-1 if self.partial else len(data)
        for value in data[1:accepted]:
            if data[0]==0x40:self.pixels.append(value)
            elif data[0]==0:
                if self.pending:self.pending-=1
                elif value==0xAE:self.on=False
                elif value==0xAF:self.on=True
                else:self.pending=self.ARGS.get(value,0)
        return accepted
class Reset:
    def __init__(self,bus):self.bus=bus
    def value(self,x):
        if x==0:self.bus.pending=0;self.bus.on=False

def ready():
    clock=Clock();bus=Bus();screen=OLEDRecovery(bytearray(b'R'*512),lambda:bus,Reset(bus),clock)
    for _ in range(100):
        screen.service(clock.advance(),True)
        if screen.available:break
    assert bus.on and bus.pending==0
    return clock,bus,screen
all_off=True;small=True;one_per_turn=True
for pause in range(26):
    clock,bus,screen=ready()
    for _ in range(pause):
        before=len(bus.calls);screen.service(clock.advance(),True)
        one_per_turn=one_per_turn and len(bus.calls)-before<=1
    screen.service(clock.advance(),False)
    all_off=all_off and not screen.powered and not bus.on and bus.pending==0 and screen.tx is None
    small=small and all(len(data)<=33 for _,data in bus.calls)
check(all_off);check(small);check(one_per_turn)
clock,bus,screen=ready();screen.service(clock.advance(),True)
check(bus.calls[-1]==(0x3c,bytes((0,0x21,0,127,0x22,0,3))))
screen.service(clock.advance(),True);screen.service(clock.advance(),False)
before=len(bus.pixels);screen.buffer[:]=b'N'*512;screen.show();screen.service(clock.advance(),True)
for _ in range(100):screen.service(clock.advance(),True)
check(bus.on and bus.pixels[before:]==b'N'*512)
clock,bus,screen=ready();bus.partial=True;screen.service(clock.advance(),True)
check(not screen.available and screen.stage=='backoff')
clock,bus,screen=ready();screen.service(clock.advance(),False);screen.request_recovery(clock.ticks_ms())
for _ in range(100):screen.service(clock.advance(),False)
check(screen.available and not screen.powered and not bus.on and bus.pending==0)
class Stream:
    def __init__(self):self.lines=[]
    def write(self,line):self.lines.append(line);return len(line)
class Select:
    POLLOUT=4;POLLERR=8;POLLHUP=16
    def register(self,stream,mask):self.stream=stream
    def unregister(self,stream):pass
    def poll(self,timeout=None):return self if timeout is None else [(self.stream,self.POLLOUT)]
clock,bus,screen=ready();stream=Stream();state={'display_on':True,'thermal_alert_active':False,'render_current_page':screen.show}
commands=OLEDCommands(screen,state,stream,clock,Select())
check(commands.VERSION=='0.1.0-oled-controls-rc1' and commands.poller is not None)
commands.handle('?OLED|1|1234567890abcdef|1111111111111111|CAPS',clock.ticks_ms());commands.service(clock.ticks_ms())
screen.service(clock.advance(),True)
commands.handle('?OLED|1|1234567890abcdef|2222222222222222|OFF',clock.ticks_ms())
for _ in range(30):
    screen.service(clock.advance(),state['display_on']);commands.service(clock.ticks_ms())
check(not bus.on and 'DONE|OFF' in ''.join(stream.lines))
check(screen.VERSION=='0.1.1-oled-recovery-rc2')
print('OLED_POWERFIX_MICROPYTHON_OK',count)
