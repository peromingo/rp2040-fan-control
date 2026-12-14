# Executed only by the isolated Unix MicroPython validation runner.
import sys
import time
import select

assert sys.platform in ('linux', 'darwin', 'freebsd'), 'Unix port required; no board tests here'
assert sys.implementation.name == 'micropython'
assert sys.implementation.version[:3] == (1, 29, 0)

checks = 0

def check(value):
    global checks
    assert value
    checks += 1

class Stream:
    def __init__(self):
        self.writes = []
        self.partial = False
        self.fail = False
    def write(self, text):
        if self.fail:
            raise OSError('fixture write')
        self.writes.append(text)
        return 2 if self.partial else len(text)

class Poll:
    def __init__(self):
        self.ready = True
        self.fail = False
        self.flags = select.POLLOUT
        self.waits = []
    def register(self, stream, mask):
        self.stream = stream
        assert mask == select.POLLOUT
    def unregister(self, stream):
        assert stream is self.stream
    def poll(self, timeout):
        self.waits.append(timeout)
        if self.fail:
            raise OSError('fixture poll')
        return [(self.stream, self.flags, 'extra')] if self.ready else []

class Select:
    POLLOUT = select.POLLOUT
    POLLHUP = select.POLLHUP
    POLLERR = select.POLLERR
    def __init__(self):
        self.p = Poll()
    def poll(self):
        return self.p

stream = Stream()
poller = Select()
query = RP2040IdentityQuery(stream, time, poller, sys.implementation)
check(not stream.writes)
check(not query.handle('CONTROL@30,40', 0))
check(not query.handle('?IDENTITY ', 0))
check(query.handle('?IDENTITY', 0))
expected = '!IDENTITY|rp2040-fan-control|fw=0.1.0-identity-rc1|proto=1|mp=1.29.0|caps=identity\n'
check(stream.writes == [expected] and len(expected) <= 128)
for now in range(1, 1000):
    query.handle('?IDENTITY', now)
check(len(stream.writes) == 1 and poller.p.waits == [0])
query.handle('?IDENTITY', 1000)
check(len(stream.writes) == 2)
period_end = time.ticks_add(0, -1)
query.last_attempt = period_end
query.handle('?IDENTITY', 0)
check(len(stream.writes) == 2)
query.handle('?IDENTITY', 999)
check(len(stream.writes) == 3)
poller.p.ready = False
query.handle('?IDENTITY', 1999)
check(len(stream.writes) == 3 and poller.p.waits[-1] == 0)
poller.p.ready = True
stream.partial = True
query.handle('?IDENTITY', 2999)
check(query.poller is None)
query.handle('?IDENTITY', 4999)
check(len(stream.writes) == 4)
for fault in ('write', 'poll', 'hup'):
    stream = Stream()
    poller = Select()
    query = RP2040IdentityQuery(stream, time, poller, sys.implementation)
    if fault == 'write':
        stream.fail = True
    elif fault == 'poll':
        poller.p.fail = True
    else:
        poller.p.flags |= select.POLLHUP
    query.handle('?IDENTITY', 0)
    check(query.poller is None)
# Real Unix stdout, real poll(0), real stream.write; not RP2040 USB stdout.
native = RP2040IdentityQuery(sys.stdout, time, select, sys.implementation)
check(native.poller is not None)
check(native.handle('?IDENTITY', time.ticks_ms()))
check(native.poller is not None)
print('IDENTITY_MICROPYTHON_OK', checks)
