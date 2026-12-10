# Public fake-peripheral checks; never execute private main.py or access a board.
import sys
import time
assert sys.implementation.name == 'micropython'
assert sys.implementation.version[:3] == (1, 29, 0)
assert sys.platform in ('linux', 'darwin', 'freebsd')
count=0

def check(value):
    global count
    assert value
    count+=1

class Clock:
    def __init__(self): self.now=0
    def ticks_ms(self): return self.now
    def ticks_diff(self,a,b): return time.ticks_diff(a,b)
    def advance(self,ms=10): self.now=time.ticks_add(self.now,ms); return self.now
class Bus:
    def __init__(self): self.calls=[]; self.fail=False
    def writeto(self,addr,data):
        self.calls.append((addr,bytes(data)))
        if self.fail: raise OSError('fixture I2C')
        return len(data)
class Reset:
    def __init__(self): self.calls=[]
    def value(self,x): self.calls.append(x)
class Stream:
    def __init__(self): self.lines=[]; self.short=False
    def write(self,line): self.lines.append(line); return 0 if self.short else len(line)
class Select:
    POLLOUT=4; POLLERR=8; POLLHUP=16
    def __init__(self): self.events=4; self.timeouts=[]
    def register(self,stream,mask): self.stream=stream
    def unregister(self,stream): pass
    def poll(self,timeout=None):
        if timeout is None: return self
        self.timeouts.append(timeout)
        return [(self.stream,self.events)] if self.events else []
clock=Clock(); bus=Bus(); reset=Reset(); stream=Stream(); select=Select()
screen=OLEDRecovery(bytearray(512),lambda:bus,reset,clock)
state={'display_on':True,'thermal_alert_active':False,'last_scroll_time':0,
       'last_valid_packet':99,'pwm1':30,'pwm2':40,'sata':(1,1)}
def render(): screen.buffer[:]=b'R'*512; screen.show()
state['render_current_page']=render
for _ in range(120): screen.service(clock.advance(),True)
commands=OLEDCommands(screen,state,stream,clock,select)
session='1234567890abcdef'; seq=0

def send(action,rid=None):
    global seq
    seq+=1
    rid=rid or ('%016x'%seq)
    assert commands.handle('?OLED|1|%s|%s|%s'%(session,rid,action),clock.ticks_ms())
    return rid

def tick(ms=10):
    now=clock.advance(ms); screen.service(now,state['display_on']); commands.service(now)

def finish():
    for _ in range(200):
        tick()
        if commands.pending is None:
            for _ in range(5): tick()
            return
    raise AssertionError('optional action did not finish')

def text(): return ''.join(stream.lines)
send('CAPS'); tick()
check('|CAPS|0.1.0-oled-controls-rc1|' in text())
before=(len(bus.calls),len(reset.calls),len(stream.lines))
send('OFF')
check(before==(len(bus.calls),len(reset.calls),len(stream.lines)))
check(state['display_on'])
finish()
check(not state['display_on'] and not screen.powered and 'DONE|OFF' in text())
tick(1000); before=screen.initializations; frames=screen.frames_sent
rid=send('RECOVER'); finish()
check('ACCEPTED|RECOVER' in text() and 'DONE|RECOVER' in text())
check(not screen.powered and screen.initializations==before+1 and screen.frames_sent==frames)
tick(1000); send('RECOVER',rid); finish()
check(screen.initializations==before+1)
tick(1000); send('OFF',rid); tick(30)
check('ERROR|ID_REUSE' in text())
tick(1000); frames=screen.frames_sent; send('ON'); finish()
check(state['display_on'] and screen.powered and screen.frames_sent>frames and 'DONE|ON' in text())
check((state['last_valid_packet'],state['pwm1'],state['pwm2'],state['sata'])==(99,30,40,(1,1)))
tick(1000); state['thermal_alert_active']=True; send('OFF'); tick(30)
check(state['display_on'] and 'ERROR|ALERT_ACTIVE' in text())
state['thermal_alert_active']=False; state['display_on']=False; tick(1000); send('STATUS'); tick(30)
check('|STATUS|OFF|OFF|ready|1|0|' in text())
check(not commands.handle('CONTROL@30,40',clock.ticks_ms()))
for _ in range(100): send('CAPS'); send('OFF')
check(len(commands.queue)<=4 and len(commands.cache)<=4)
finish(); tick(1000)
check(all(x==0 for x in select.timeouts))
check(all(len(line)<=160 and line.endswith('\n') for line in stream.lines))
clock.now=time.ticks_add(0,-100); commands.last_seen=clock.ticks_ms(); commands.last_action=None
screen.last_turn=None; commands.last_tx=None; commands.last_query=None
screen.last_manual=None; send('RECOVER'); finish()
check('DONE|RECOVER' in text() and commands.pending is None)
tick(1000); bus.fail=True; send('ON'); finish()
check('ERROR|I2C' in text())
tick(1000); stream.short=True; send('STATUS'); tick(30)
check(commands.poller is None and commands.output_error=='WRITE')
print('OLED_COMMANDS_MICROPYTHON_OK',count)
