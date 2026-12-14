"""RP2040 safety candidate. Simulation only until hardware recovery is qualified.

The historical reference stays in firmware/rp2040/main.py. No reset, bootloader or
hardware WDT is armed here: resetting this MCU also affects SATA control pins.
"""
import machine
import time
import framebuf
import sys
import uselect

FIRMWARE_VERSION = "0.1.0-safety-rc2"
HARDWARE_WATCHDOG_IMPLEMENTED = False
PWM_MAX = 65535
PWM_FREQUENCY = 25000
MIN_FAN_PERCENT = 10
MAX_FRAME_BYTES = 512
RX_BYTES_PER_STEP = 64
RX_BUDGET_MS = 4
COMM_TIMEOUT_MS = 10000
STARTUP_GRACE_MS = 15000
DOUBLE_CLICK_MS = 700
LONG_PRESS_MS = 2000
AUTO_SCROLL_MS = 10000
THERMAL_ALERT_MS = 6000
MODES = ("AUTO", "SILENT", "TURBO")
STARTUP_BODY = ("UNRAID SYSTEM|INICIANDO...|FANS 100"
                "#SISTEMA|SMART|LEYENDO"
                "#ALMACENAMIENTO|SMART|LEYENDO"
                "#DOCKER SYSTEM|INICIANDO|FANS 100")


def initialise_sata():
    """Cold-start sequence: keep GPIO order, levels and delays unchanged."""
    first = machine.Pin(14, machine.Pin.OUT)
    second = machine.Pin(24, machine.Pin.OUT)
    first.value(0)
    second.value(0)
    time.sleep(0.2)
    first.value(1)
    time.sleep(0.4)
    second.value(1)
    time.sleep(1.5)
    return first, second


class FanOutputs:
    def __init__(self):
        self.channels = []
        self.applied = None

    def initialise(self):
        for pin in (13, 19):
            pwm = machine.PWM(machine.Pin(pin))
            self.channels.append(pwm)
            pwm.freq(PWM_FREQUENCY)
            pwm.duty_u16(PWM_MAX)
        self.applied = (100, 100)

    def force_safe(self):
        complete = len(self.channels) == 2
        # Attempt each channel independently even when one PWM write fails.
        for pwm in self.channels:
            try:
                pwm.duty_u16(PWM_MAX)
            except BaseException:
                complete = False
        self.applied = (100, 100) if complete else None
        return complete

    def apply(self, first, second):
        if len(self.channels) != 2:
            self.force_safe()
            raise RuntimeError("PWM outputs unavailable")
        values = (max(MIN_FAN_PERCENT, min(100, first)),
                  max(MIN_FAN_PERCENT, min(100, second)))
        try:
            for pwm, percent in zip(self.channels, values):
                pwm.duty_u16(int(PWM_MAX * (percent / 100.0)))
        except Exception:
            self.force_safe()
            raise
        self.applied = values


class FrameReceiver:
    """Bounded ASCII line accumulator; corruption discards through newline."""
    def __init__(self):
        self.buffer = bytearray()
        self.discarding = False
        self.rejected_lines = 0

    def push(self, value):
        if value in (10, 13):
            if self.discarding:
                self.discarding = False
                self.buffer = bytearray()
                return None
            if not self.buffer:
                return None
            line = bytes(self.buffer).decode("ascii")
            self.buffer = bytearray()
            return line
        if self.discarding:
            return None
        if value < 32 or value > 126 or len(self.buffer) >= MAX_FRAME_BYTES:
            self.buffer = bytearray()
            self.discarding = True
            self.rejected_lines += 1
            return None
        self.buffer.append(value)
        return None


def parse_frame(line):
    """Validate the observed device's startup/normal frame shapes atomically.

    Percent tokens are deliberately canonical ASCII decimal (no sign/space),
    and display fields are rejected rather than silently truncated.
    """
    if not isinstance(line, str) or not line or len(line) > MAX_FRAME_BYTES:
        raise ValueError("Invalid frame length")
    if any(ord(ch) < 32 or ord(ch) > 126 for ch in line):
        raise ValueError("Invalid frame character")
    if line.count("@") != 1:
        raise ValueError("Expected one FAN suffix")
    body, values = line.split("@")
    tokens = values.split(",")
    if len(tokens) != 2:
        raise ValueError("Expected two fan values")
    fans = []
    for token in tokens:
        if not token or len(token) > 3 or not token.isdigit():
            raise ValueError("Expected decimal fan percent")
        percent = int(token)
        if percent > 100:
            raise ValueError("Fan percent out of range")
        fans.append(percent)

    # Only this exact four-page body may omit mode; it always commands 100/100.
    # It may be repeated on host reconnection, not just on the first boot.
    if body == STARTUP_BODY and tuple(fans) == (100, 100):
        return {"kind": "startup", "fans": (100, 100),
                "pages": [page.split("|") for page in body.split("#")],
                "mode": None, "alert": None}

    if body.count("!MODE|") != 1:
        raise ValueError("Normal frame requires one mode")
    page_text, mode = body.split("!MODE|")
    if mode not in MODES:
        raise ValueError("Invalid mode or mode placement")
    alert = None
    if "!ALERT|" in page_text:
        if page_text.count("!ALERT|") != 1:
            raise ValueError("Duplicate alert")
        page_text, alert_text = page_text.split("!ALERT|")
        alert = alert_text.split("|")
        if len(alert) != 3 or any(not text or len(text) > 16 for text in alert):
            raise ValueError("Expected three nonempty alert fields of at most 16 characters")
    parts = page_text.split("#")
    if len(parts) != 8:
        raise ValueError("Normal frame requires eight pages")
    pages = []
    for part in parts:
        fields = part.split("|")
        if len(fields) != 3 or any(len(text) > 16 for text in fields):
            raise ValueError("Expected three page fields of at most 16 characters")
        pages.append(fields)
    return {"kind": "normal", "fans": tuple(fans), "pages": pages,
            "mode": mode, "alert": alert}


class OLEDDirect:
    def __init__(self, i2c):
        self.i2c = i2c
        self.addr = 0x3c
        self.buffer = bytearray(128 * 4)
        for command in (0xAE, 0xD5, 0x80, 0xA8, 0x1F, 0xD3, 0x00, 0x40,
                        0x8D, 0x14, 0x20, 0x00, 0xA1, 0xC8, 0xDA, 0x02,
                        0x81, 0xCF, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6, 0xAF):
            self.command(command)

    def command(self, command):
        self.i2c.writeto(self.addr, bytes((0x00, command)))

    def show(self):
        for command in (0x21, 0, 127, 0x22, 0, 3):
            self.command(command)
        self.i2c.writeto_mem(self.addr, 0x40, self.buffer)


class Display:
    """A display fault disables display I/O, never fan regulation."""
    def __init__(self):
        self.available = False
        self.driver = None
        self.fb = None
        try:
            reset = machine.Pin(22, machine.Pin.OUT)
            reset.value(0)
            time.sleep(0.1)
            reset.value(1)
            time.sleep(0.1)
        except Exception:
            # Preserve the reference's best-effort reset, then try the display.
            pass
        try:
            i2c = machine.SoftI2C(sda=machine.Pin(28), scl=machine.Pin(29), freq=100000)
            time.sleep(0.3)
            self.driver = OLEDDirect(i2c)
            self.fb = framebuf.FrameBuffer(self.driver.buffer, 128, 32, framebuf.MONO_VLSB)
            self.fb.fill(0)
            self.driver.show()
            time.sleep(0.1)
            self.driver.show()
            self.available = True
        except Exception:
            self.available = False

    def render(self, lines, mode, enabled=True, alert=False):
        if not self.available:
            return
        try:
            self.fb.fill(0)
            if enabled:
                self.fb.text(str(lines[0])[:16 if alert else 14], 0, 1, 1)
                self.fb.text(str(lines[1])[:16], 0, 11, 1)
                self.fb.text(str(lines[2])[:16], 0, 21, 1)
                if not alert:
                    self.fb.text({"AUTO": "A", "SILENT": "S", "TURBO": "T"}[mode], 116, 1, 1)
            self.driver.show()
        except Exception:
            self.available = False


class Controller:
    def __init__(self, fans):
        self.fans = fans
        self.button = machine.Pin(5, machine.Pin.IN, machine.Pin.PULL_UP)
        self.display = Display()
        self.pages = [["UNRAID SYSTEM", "----------------", "INICIANDO..."],
                      ["CPU / RAM", "----------------", "ESPERANDO..."],
                      ["HDD 1", "----------------", "ESPERANDO..."],
                      ["HDD 2", "----------------", "ESPERANDO..."],
                      ["HDD 3", "----------------", "ESPERANDO..."],
                      ["HDD 4", "----------------", "ESPERANDO..."],
                      ["DOCKER / ARRAY", "----------------", "ESPERANDO..."],
                      ["IP / UPTIME", "----------------", "ESPERANDO..."]]
        self.page = 0
        self.display_on = True
        self.mode = "AUTO"
        self.alert = None
        self.alert_started_ms = None
        self.alert_previous_display = True
        self.last_scroll_ms = time.ticks_ms()
        self.start_ms = time.ticks_ms()
        self.last_valid_ms = None
        self.communication_state = "WAITING"
        self.last_button = 1
        self.press_started_ms = None
        self.click_pending_ms = None
        self.receiver = FrameReceiver()
        self.rejected_frames = 0
        self.poll = uselect.poll()
        self.poll.register(sys.stdin.buffer, uselect.POLLIN)
        self.render()

    def render(self):
        self.display.render(self.alert if self.alert is not None else self.pages[self.page],
                            self.mode, self.display_on, self.alert is not None)

    def watchdog(self, now):
        expired = (time.ticks_diff(now, self.start_ms) >= STARTUP_GRACE_MS
                   if self.last_valid_ms is None
                   else time.ticks_diff(now, self.last_valid_ms) >= COMM_TIMEOUT_MS)
        if expired:
            if not self.fans.force_safe():
                raise RuntimeError("Unable to establish both safe PWM outputs")
            self.communication_state = "FAIL-SAFE"

    def accept_frame(self, frame):
        # No parser exception may hide a partially failed PWM update.
        self.fans.apply(*frame["fans"])
        self.last_valid_ms = time.ticks_ms()
        self.communication_state = "CONNECTED"
        if frame["mode"] is not None:
            self.mode = frame["mode"]
        for index, page in enumerate(frame["pages"]):
            self.pages[index] = page
        if frame["alert"] is not None:
            if self.alert is None:
                self.alert_previous_display = self.display_on
            self.alert = frame["alert"]
            self.alert_started_ms = time.ticks_ms()
            self.display_on = True
        self.render()

    def read_serial(self):
        started = time.ticks_ms()
        for _ in range(RX_BYTES_PER_STEP):
            if time.ticks_diff(time.ticks_ms(), started) >= RX_BUDGET_MS:
                break
            if not self.poll.poll(0):
                break
            data = sys.stdin.buffer.read(1)
            if not data:
                break
            if len(data) != 1:
                raise RuntimeError("Unexpected serial read length")
            line = self.receiver.push(data[0])
            if line is None:
                continue
            try:
                frame = parse_frame(line)
            except ValueError:
                self.rejected_frames += 1
                continue
            self.accept_frame(frame)

    def handle_button(self, now):
        value = self.button.value()
        if value == 0 and self.last_button == 1:
            self.press_started_ms = now
        elif value == 1 and self.last_button == 0:
            duration = time.ticks_diff(now, self.press_started_ms)
            self.last_scroll_ms = now
            if duration >= LONG_PRESS_MS:
                self.click_pending_ms = None
                requested = MODES[(MODES.index(self.mode) + 1) % len(MODES)]
                try:
                    sys.stdout.write("!MODE|%s\n" % requested)
                except Exception:
                    pass
                self.pages[self.page][0] = "MODE " + requested
                if self.alert is None:
                    self.render()
            elif self.click_pending_ms is not None:
                self.click_pending_ms = None
                self.display_on = not self.display_on
                if self.alert is None:
                    self.render()
            else:
                self.click_pending_ms = now
        if self.click_pending_ms is not None and time.ticks_diff(now, self.click_pending_ms) >= DOUBLE_CLICK_MS:
            self.click_pending_ms = None
            if self.display_on:
                self.page = (self.page + 1) % 8
                self.last_scroll_ms = now
                if self.alert is None:
                    self.render()
        self.last_button = value

    def step(self):
        self.watchdog(time.ticks_ms())
        self.handle_button(time.ticks_ms())
        self.read_serial()
        now = time.ticks_ms()
        self.watchdog(now)
        if self.alert is not None and time.ticks_diff(now, self.alert_started_ms) >= THERMAL_ALERT_MS:
            self.alert = None
            self.display_on = self.alert_previous_display
            self.last_scroll_ms = now
            self.render()
        if self.display_on and self.alert is None and time.ticks_diff(now, self.last_scroll_ms) >= AUTO_SCROLL_MS:
            self.page = (self.page + 1) % 8
            self.last_scroll_ms = now
            self.render()

    def run(self):
        while True:
            self.step()
            time.sleep(0.01)


# Hold PWM objects alive even after a failure returns to the maintenance REPL.
ACTIVE_OUTPUTS = None
ACTIVE_CONTROLLER = None
SATA_PINS = None


def main():
    global ACTIVE_OUTPUTS, ACTIVE_CONTROLLER, SATA_PINS
    ACTIVE_OUTPUTS = FanOutputs()
    try:
        SATA_PINS = initialise_sata()
        ACTIVE_OUTPUTS.initialise()
        ACTIVE_CONTROLLER = Controller(ACTIVE_OUTPUTS)
        ACTIVE_CONTROLLER.run()
    finally:
        # Includes KeyboardInterrupt/SystemExit: enter maintenance with safe PWM.
        # Deliberately do not reset the MCU or repeat SATA initialisation.
        ACTIVE_OUTPUTS.force_safe()


if __name__ == "__main__":
    main()
