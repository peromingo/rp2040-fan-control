"""Optional OLED commands for the existing owner loop; no hardware imports.

Injected state grants access to display intent/rendering only. Thermal frames,
PWM, SATA and their watchdog are not touched. Native stream calls cannot be
preempted; POLLOUT plus bounded writes is not a hard real-time guarantee.
"""


class OLEDCommands:
    VERSION = "0.1.0-oled-controls-rc1"
    PREFIX = "?OLED|"
    ACTIONS = ("RECOVER", "ON", "OFF")
    MIN_ACTION_MS = 1000
    MIN_QUERY_MS = 1000
    TX_INTERVAL_MS = 20
    TIMEOUT_MS = 5000
    SESSION_MS = 60000
    MAX_QUEUE = 4
    MAX_CACHE = 4
    MAX_LINE = 160

    def __init__(self, screen, state, stream, clock, select):
        self.screen = screen
        self.state = state
        self.stream = stream
        self.clock = clock
        self.select = select
        self.poller = None
        self.session = None
        self.last_seen = None
        self.last_action = None
        self.last_query = None
        self.last_tx = None
        self.pending = None
        self.queue = []
        self.cache = []
        self.output_error = None
        try:
            if screen.VERSION != "0.1.0-oled-recovery-rc1":
                return
            self.poller = select.poll()
            self.poller.register(stream, select.POLLOUT)
        except Exception:
            self._disable("SETUP")

    @staticmethod
    def _id(value):
        return (len(value) == 16 and value != "0" * 16
                and all(c in "0123456789abcdef" for c in value))

    def _reply(self, session, rid, body):
        line = "!OLED|1|" + session + "|" + rid + "|" + body + "\n"
        if len(line) > self.MAX_LINE or len(self.queue) >= self.MAX_QUEUE:
            return False
        self.queue.append(line)
        return True

    def _status(self):
        screen = self.screen
        wanted = "ON" if self.state["display_on"] else "OFF"
        powered = ("UNKNOWN" if not screen.available or screen.powered is None
                   else "ON" if screen.powered else "OFF")
        return "STATUS|%s|%s|%s|%s|%s|%s" % (
            wanted, powered, screen.stage, "1" if screen.available else "0",
            "1" if self.state.get("thermal_alert_active", False) else "0",
            screen.frames_sent)

    def handle(self, command, now):
        """Consume only OLED namespace lines; never count them as thermal frames.

        Parsing/acceptance has no I2C or stream IO. Unframed, oversized, malformed
        or unsupported-version OLED lines are silently consumed, not reflected.
        """
        if not isinstance(command, str) or not command.startswith(self.PREFIX):
            return False
        try:
            self._handle(command, now)
        except Exception:
            self._disable("HANDLE")
        return True

    def _handle(self, command, now):
        if self.poller is None or len(command) > 80:
            return
        parts = command.split("|")
        if len(parts) != 5 or parts[1] != "1":
            return
        session, rid, action = parts[2:]
        if not self._id(session) or not self._id(rid):
            return
        if action not in self.ACTIONS + ("CAPS", "STATUS"):
            return
        if len(self.queue) > self.MAX_QUEUE - 2:
            return
        if action == "CAPS":
            if self.last_query is not None and self.clock.ticks_diff(now, self.last_query) < self.MIN_QUERY_MS:
                return
            self.last_query = now
            if self.pending is not None and session != self.session:
                self._reply(session, rid, "ERROR|BUSY")
                return
            self.session = session
            self.last_seen = now
            self._reply(session, rid, "CAPS|" + self.VERSION + "|recover,on,off,status")
            return
        if (session != self.session or self.last_seen is None
                or self.clock.ticks_diff(now, self.last_seen) >= self.SESSION_MS):
            self._reply(session, rid, "ERROR|NO_SESSION")
            return
        self.last_seen = now
        if action == "STATUS":
            if self.last_query is not None and self.clock.ticks_diff(now, self.last_query) < self.MIN_QUERY_MS:
                return
            self.last_query = now
            self._reply(session, rid, self._status())
            return
        # A small bounded replay window: this is not durable exactly-once IO.
        for old_session, old_id, old_action, result in self.cache:
            if (session, rid) == (old_session, old_id):
                self._reply(session, rid, result if action == old_action else "ERROR|ID_REUSE")
                return
        if self.pending is not None:
            old = self.pending
            if (session, rid) == (old["session"], old["id"]):
                self._reply(session, rid, "ACCEPTED|" + action if action == old["action"] else "ERROR|ID_REUSE")
            else:
                self._reply(session, rid, "ERROR|BUSY")
            return
        if self.last_action is not None and self.clock.ticks_diff(now, self.last_action) < self.MIN_ACTION_MS:
            self._reply(session, rid, "ERROR|RATE_LIMIT")
            return
        if action in ("ON", "OFF") and self.state.get("thermal_alert_active", False):
            self._reply(session, rid, "ERROR|ALERT_ACTIVE")
            return
        self.last_action = now
        self.pending = {"session": session, "id": rid, "action": action,
                        "since": now, "applied": False,
                        "failures": self.screen.failures,
                        "initializations": self.screen.initializations,
                        "frame_goal": self.screen.frames_sent + 1}
        self._reply(session, rid, "ACCEPTED|" + action)

    def _finish(self, body):
        item = self.pending
        self.cache.append((item["session"], item["id"], item["action"], body))
        if len(self.cache) > self.MAX_CACHE:
            self.cache.pop(0)
        self._reply(item["session"], item["id"], body)
        self.pending = None

    def _advance(self, now):
        item = self.pending
        if item is None:
            return
        action = item["action"]
        screen = self.screen
        if self.clock.ticks_diff(now, item["since"]) >= self.TIMEOUT_MS:
            self._finish("ERROR|TIMEOUT")
            return
        if action in ("ON", "OFF") and self.state.get("thermal_alert_active", False):
            self._finish("ERROR|ALERT_ACTIVE")
            return
        if not item["applied"]:
            if action == "RECOVER":
                if not screen.request_recovery(now):
                    self._finish("ERROR|BUSY")
                    return
            else:
                wanted = action == "ON"
                # If turning on an unavailable display, explicitly rearm only
                # the OLED adapter, never reboot the application or MCU.
                if wanted and screen.stage in ("backoff", "disabled"):
                    if not screen.request_recovery(now):
                        self._finish("ERROR|BUSY")
                        return
                self.state["display_on"] = wanted
                if wanted:
                    self.state["last_scroll_time"] = now
                    item["frame_goal"] = screen.frames_sent + 1 + (1 if screen.tx is not None else 0)
                    self.state["render_current_page"]()
                else:
                    screen.clear()
            item["applied"] = True
            return
        if action in ("ON", "OFF") and bool(self.state["display_on"]) != (action == "ON"):
            self._finish("ERROR|SUPERSEDED")
            return
        if screen.failures != item["failures"]:
            self._finish("ERROR|I2C")
            return
        wanted = bool(self.state["display_on"])
        ready = screen.available and screen.stage == "ready" and screen.powered == wanted
        if action == "RECOVER":
            ready = ready and screen.initializations > item["initializations"]
        if wanted:
            ready = ready and screen.frames_sent >= item["frame_goal"]
        if ready:
            self._finish("DONE|" + action)

    def service(self, now):
        """Advance optional action and attempt at most one small output per turn.

        Caller still services OLEDRecovery and the unchanged thermal loop. A
        transport failure disables new commands; accepted display intent may
        already have changed, so the host must report an unknown result.
        """
        try:
            self._advance(now)
        except Exception:
            if self.pending is not None:
                self._finish("ERROR|INTERNAL")
        if self.poller is None or not self.queue:
            return
        if self.last_tx is not None and self.clock.ticks_diff(now, self.last_tx) < self.TX_INTERVAL_MS:
            return
        self.last_tx = now
        try:
            events = self.poller.poll(0)
            if any(event[1] & (self.select.POLLERR | self.select.POLLHUP) for event in events):
                self._disable("POLL")
                return
            if any(event[1] & self.select.POLLOUT for event in events):
                line = self.queue.pop(0)
                if self.stream.write(line) != len(line):
                    self._disable("WRITE")
        except Exception:
            self._disable("WRITE")

    def _disable(self, reason):
        try:
            self.poller.unregister(self.stream)
        except Exception:
            pass
        self.poller = None
        self.queue = []
        self.output_error = reason
