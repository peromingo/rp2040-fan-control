"""Optional OLED protocol state; uses only the daemon's existing serial owner.

No port access, fan output, clocks for thermal control, file IO or service reset.
All waits are state/deadline based; one optional write per thermal loop turn.
"""
import re
import secrets
import time

FIRMWARE = "0.1.0-oled-controls-rc1"
COMMANDS = frozenset({"RECOVER", "ON", "OFF"})
HEX_ID = re.compile(r"^[0-9a-f]{16}$")
STAGES = frozenset({"backoff", "reset-low", "reset-high", "init", "ready", "disabled"})
ERRORS = frozenset({"NO_SESSION", "BUSY", "ID_REUSE", "RATE_LIMIT", "ALERT_ACTIVE",
                    "SUPERSEDED", "I2C", "TIMEOUT", "INTERNAL"})


class OLEDChannel:
    QUERY_TIMEOUT = 20
    ACTION_TIMEOUT = 35  # SMART can delay the host loop; firmware action limit is 5 s.
    CAPS_INTERVAL = 20
    STATE_INTERVAL = 2
    STATE_MAX_AGE = 15
    CAPS_MAX_AGE = 45

    def __init__(self, clock=time.monotonic, token=lambda: secrets.token_hex(8)):
        self.clock = clock
        self.token = token
        self.session = None
        self.capability_at = None
        self.state_at = None
        self.state = None
        self.queries = {}
        self.pending = None
        self.result = None
        self.last_caps_attempt = None
        self.last_action = None
        self.support = "disconnected"

    @property
    def busy(self):
        return self.pending is not None or self.result is not None

    def connect(self):
        self.disconnect()
        self.session = self.token()
        self.support = "probing"

    def disconnect(self):
        if self.pending is not None:
            self._finish(False, "unknown", "Comunicación interrumpida; resultado OLED desconocido. No se repite la orden.")
        self.session = None
        self.capability_at = None
        self.state_at = None
        self.state = None
        self.queries = {}
        self.last_caps_attempt = None
        self.support = "disconnected"

    def _supported(self, now):
        return (self.session is not None and self.capability_at is not None
                and 0 <= now - self.capability_at <= self.CAPS_MAX_AGE)

    def _fresh(self, now):
        return self.state is not None and self.state_at is not None and 0 <= now - self.state_at <= self.STATE_MAX_AGE

    def snapshot(self):
        now = self.clock()
        supported = self._supported(now)
        fresh = supported and self._fresh(now)
        state = self.state if fresh else {}
        idle = not self.busy and (self.last_action is None or now-self.last_action >= 5.2)
        support = self.support if self.support != "available" else "unconfirmed"
        return {"support": "available" if supported else support,
                "supported": supported, "fresh": fresh,
                "session": self.session if fresh else None,
                "firmware": FIRMWARE if supported else None,
                "wanted": state.get("wanted"), "powered": state.get("powered"),
                "stage": state.get("stage"), "available": state.get("available"),
                "alert_active": state.get("alert_active"),
                "age_seconds": round(now-self.state_at, 1) if self.state_at is not None else None,
                "can_recover": fresh and idle,
                "can_power": fresh and idle and not state.get("alert_active", True),
                "pending": ({"request_id": self.pending["request_id"],
                             "command": self.pending["command"],
                             "phase": self.pending["phase"]} if self.pending else None)}

    def submit(self, request):
        if self.busy:
            return False
        self.pending = {"request_id": request["request_id"], "command": request["oled_command"],
                        "phase": "queued", "wire_id": None, "sent_at": None,
                        "expected_wanted": request.get("expected_wanted"),
                        "expected_session": request.get("oled_session")}
        now = self.clock()
        if (self.pending["command"] not in COMMANDS or not self._supported(now)
                or not self._fresh(now) or request.get("oled_session") != self.session):
            self._finish(False, "rejected", "Capacidad o estado OLED no confirmado para esta conexión; actualiza la página.")
        elif self.pending["command"] in ("ON", "OFF") and (
                self.state["alert_active"] or request.get("expected_wanted") != self.state["wanted"]):
            self._finish(False, "rejected", "La pantalla cambió o hay una alerta térmica; actualiza su estado.")
        return True

    def _finish(self, ok, outcome, message):
        item = self.pending
        if item is None:
            return
        self.result = {"request_id": item["request_id"], "oled_command": item["command"],
                       "ok": ok, "outcome": outcome, "message": message}
        self.pending = None

    def _expire(self, now):
        for kind, query in list(self.queries.items()):
            if now - query[1] >= self.QUERY_TIMEOUT:
                del self.queries[kind]
                if kind == "CAPS":
                    self.support = "unconfirmed"
        if (self.pending is not None and self.pending["sent_at"] is not None
                and now-self.pending["sent_at"] >= self.ACTION_TIMEOUT):
            self._finish(False, "unknown", "Sin confirmación final del firmware; resultado OLED desconocido. No se repite la orden.")

    def handle_line(self, line):
        if not line.startswith("!OLED|"):
            return False
        now = self.clock()
        self._expire(now)
        if len(line) > 160 or not all(32 <= ord(c) <= 126 for c in line):
            return True
        parts = line.split("|")
        if len(parts) < 6 or parts[:3] != ["!OLED", "1", self.session] or not HEX_ID.fullmatch(parts[3]):
            return True
        rid, body = parts[3], parts[4:]
        for kind, query in list(self.queries.items()):
            if rid != query[0]:
                continue
            if kind == "CAPS" and body == ["CAPS", FIRMWARE, "recover,on,off,status"]:
                self.capability_at = now
                self.support = "available"
                del self.queries[kind]
            elif kind == "STATUS" and len(body) == 7:
                wanted, powered, stage, available, alert, frames = body[1:]
                if (wanted in ("ON", "OFF") and powered in ("ON", "OFF", "UNKNOWN")
                        and stage in STAGES and available in ("0", "1") and alert in ("0", "1")
                        and frames.isascii() and frames.isdigit() and len(frames) <= 12
                        and not (available == "0" and powered != "UNKNOWN")):
                    self.state = {"wanted": wanted, "powered": powered, "stage": stage,
                                  "available": available == "1", "alert_active": alert == "1"}
                    self.state_at = now
                    del self.queries[kind]
            return True
        item = self.pending
        if item is None or rid != item["wire_id"]:
            return True
        command = item["command"]
        if body == ["ACCEPTED", command]:
            item["phase"] = "accepted"
        elif body == ["DONE", command] and item["phase"] == "accepted":
            self._finish(True, "applied", "El firmware confirmó la operación OLED. Esto no comprueba los píxeles visibles.")
            self.state_at = None  # Fetch the actual intent again; never invent it from the button.
        elif len(body) == 2 and body[0] == "ERROR" and body[1] in ERRORS:
            self._finish(False, "rejected", "El firmware informó OLED: " + body[1] + ".")
            self.state_at = None
        return True

    def service(self, send):
        now = self.clock()
        self._expire(now)
        if self.session is None:
            return
        item = self.pending
        if item is not None:
            if item["wire_id"] is not None:
                return  # No retries, queries or waits while an action is outstanding.
            if (not self._supported(now) or not self._fresh(now)
                    or item["expected_session"] != self.session):
                self._finish(False, "rejected", "El estado OLED caducó antes de transmitir; actualiza la página.")
                return
            if item["command"] in ("ON", "OFF") and (
                    self.state["alert_active"] or item["expected_wanted"] != self.state["wanted"]):
                self._finish(False, "rejected", "La pantalla cambió antes de transmitir; actualiza la página.")
                return
            if self.last_action is not None and now-self.last_action < 5.2:
                self._finish(False, "rejected", "Espera unos segundos antes de otra operación OLED.")
                return
            item["wire_id"] = self.token()
            item["sent_at"] = now
            item["phase"] = "sent"
            self.last_action = now
            # Set correlation before send: a short/failed write is uncertain, not retryable.
            if not send("?OLED|1|%s|%s|%s\n" % (self.session, item["wire_id"], item["command"])):
                self._finish(False, "unknown", "No se pudo transmitir completamente; resultado OLED desconocido.")
            return
        if self.result is not None:
            return
        kind = None
        if ("CAPS" not in self.queries and (self.last_caps_attempt is None
                or now-self.last_caps_attempt >= self.CAPS_INTERVAL)):
            kind = "CAPS"
        elif self._supported(now) and "STATUS" not in self.queries and (
                self.state_at is None or now-self.state_at >= self.STATE_INTERVAL):
            kind = "STATUS"
        if kind is not None:
            rid = self.token()
            self.queries[kind] = (rid, now)
            if kind == "CAPS":
                self.last_caps_attempt = now
            if not send("?OLED|1|%s|%s|%s\n" % (self.session, rid, kind)):
                self.disconnect()
