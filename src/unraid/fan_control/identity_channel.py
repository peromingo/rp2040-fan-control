"""Read-only, bounded RP2040 identity negotiation for the current connection."""

import re
import time


IDENTITY = re.compile(
    r"!IDENTITY\|rp2040-fan-control\|fw=(?P<firmware>[0-9A-Za-z._+-]{1,48})"
    r"\|proto=1\|mp=(?P<micropython>[0-9]{1,3}(?:\.[0-9]{1,3}){2})"
    r"\|caps=(?P<capabilities>[a-z0-9_,-]{1,48})"
)


class IdentityChannel:
    QUERY = "?IDENTITY\n"
    RESPONSE_WINDOW = 6
    MAX_QUERIES = 2

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.disconnect()

    def disconnect(self):
        self.state = "disconnected"
        self.attempts = 0
        self.deadline = 0
        self.reply = {}

    def connect(self):
        self.disconnect()
        self.state = "waiting"

    def service(self, send):
        now = self.clock()
        if self.state != "waiting" or now < self.deadline:
            return
        if self.attempts >= self.MAX_QUERIES:
            self.state = "unanswered"
            return
        self.attempts += 1
        self.deadline = now + self.RESPONSE_WINDOW
        send(self.QUERY)

    def handle_line(self, line):
        if self.state != "waiting" or not self.attempts or self.clock() > self.deadline:
            return
        match = IDENTITY.fullmatch(line)
        if match is None:
            return
        capabilities = tuple(match["capabilities"].split(","))
        if "" in capabilities or "identity" not in capabilities:
            return
        self.reply = {
            "firmware": match["firmware"],
            "micropython": match["micropython"],
            "protocol": 1,
            "capabilities": capabilities,
        }
        self.state = "available"

    def snapshot(self):
        return {"state": self.state, **self.reply}
