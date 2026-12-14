"""Stopped-array maintenance check of the RAM candidate over actual serial lines.

Exclusive port owner: the daemon must be stopped. Keeps both fans commanded at
100% using the base's exact accepted startup packet, not invented temperatures.
Does not use REPL, reset the MCU, write board files, mount disks or start services.
"""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import secrets
import stat
import subprocess
import time

VERSION = "0.1.0-oled-controls-serial-check"
FIRMWARE = "0.1.0-oled-controls-rc1"
STARTUP = ("UNRAID SYSTEM|INICIANDO...|FANS 100"
           "#SISTEMA|SMART|LEYENDO"
           "#ALMACENAMIENTO|SMART|LEYENDO"
           "#DOCKER SYSTEM|INICIANDO|FANS 100@100,100\n").encode("ascii")
DAEMON = "/boot/config/plugins/rp2040-fan-control/app/rp2040_fan_control_webui_dev.py"


def maintenance_gate():
    state = Path("/var/local/emhttp/var.ini").read_text().splitlines()
    if 'mdState="STOPPED"' not in state:
        raise RuntimeError("El array debe permanecer STOPPED.")
    result = subprocess.run(["pgrep", "-f", DAEMON], capture_output=True, timeout=3)
    if result.returncode != 1:
        raise RuntimeError("Daemon activo o no se pudo comprobar su ausencia.")


@contextmanager
def maintenance_lock(path="/var/run/rp2040-fan-control/daemon.lock"):
    # Cooperate with the daemon's own instance lock, without truncating it.
    fd = os.open(path, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "r+") as guard:
        info = os.fstat(guard.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022:
            raise RuntimeError("Archivo de bloqueo inseguro.")
        if os.geteuid() == 0 and info.st_uid != 0:
            raise RuntimeError("El bloqueo no pertenece a root.")
        fcntl.flock(guard.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class OLEDSerialCheck:
    def __init__(self, port, gate=maintenance_gate, monotonic=time.monotonic,
                 log=print, session=None):
        self.port = port
        self.gate = gate
        self.now = monotonic
        self.log = log
        self.session = session or secrets.token_hex(8)
        self.next_id = 1
        self.last_heartbeat = None
        self.last_query = None
        self.last_action = None
        self.last_recover = None
        self.rx = bytearray()
        self.discarding = False
        self.heartbeats = 0

    def _write(self, payload):
        self.gate()
        if self.port.write(payload) != len(payload):
            raise RuntimeError("Escritura serie incompleta.")

    def heartbeat(self):
        if self.last_heartbeat is None or self.now() - self.last_heartbeat >= 1:
            self._write(STARTUP)
            self.last_heartbeat = self.now()
            self.heartbeats += 1

    def _read(self):
        self.heartbeat()
        data = self.port.read(min(256, max(1, self.port.in_waiting)))
        lines = []
        for value in data:
            if value in (10, 13):
                if self.rx and not self.discarding:
                    try:
                        line = self.rx.decode("ascii")
                    except UnicodeDecodeError:
                        line = ""
                    if line.startswith("FATAL RP2040:"):
                        raise RuntimeError("La placa informó un error fatal; conservar registro.")
                    if line.startswith("!OLED|"):
                        if len(line) > 160 or not all(32 <= ord(c) <= 126 for c in line):
                            raise RuntimeError("Respuesta OLED no válida.")
                        fields = line.split("|")
                        if len(fields) >= 6 and fields[1] == "1" and fields[2] == self.session:
                            lines.append((fields[3], fields[4:]))
                self.rx.clear()
                self.discarding = False
            elif not self.discarding:
                if len(self.rx) >= 512:
                    self.rx.clear()
                    self.discarding = True
                else:
                    self.rx.append(value)
        return lines

    def idle(self, seconds):
        deadline = self.now() + max(0, seconds)
        while self.now() < deadline:
            self._read()

    def exchange(self, action, timeout=8):
        if action in ("CAPS", "STATUS") and self.last_query is not None:
            self.idle(1.1 - (self.now() - self.last_query))
        if action in ("RECOVER", "ON", "OFF") and self.last_action is not None:
            self.idle(1.1 - (self.now() - self.last_action))
        if action == "RECOVER" and self.last_recover is not None:
            self.idle(5.2 - (self.now() - self.last_recover))
        self.heartbeat()
        rid = "%016x" % self.next_id
        self.next_id += 1
        self._write(("?OLED|1|%s|%s|%s\n" % (self.session, rid, action)).encode("ascii"))
        start = self.now()
        if action in ("CAPS", "STATUS"):
            self.last_query = start
        else:
            self.last_action = start
        if action == "RECOVER":
            self.last_recover = start
        accepted = False
        deadline = start + timeout
        while self.now() < deadline:
            for response_id, body in self._read():
                if response_id != rid:
                    continue
                if body[0] == "ERROR":
                    raise RuntimeError("%s: firmware respondió %s" % (action, "|".join(body)))
                if action in ("CAPS", "STATUS"):
                    if body[0] == action:
                        return body
                elif body == ["ACCEPTED", action]:
                    accepted = True
                    self.log(action + ": aceptada")
                elif body == ["DONE", action]:
                    if not accepted:
                        raise RuntimeError("DONE sin aceptación de la misma petición.")
                    self.log(action + ": terminada")
                    return {"accepted": True, "done": True,
                            "elapsed_ms": round((self.now() - start) * 1000)}
        raise RuntimeError("Sin confirmación de %s; resultado desconocido. No repetir automáticamente." % action)

    def status(self, wanted):
        body = self.exchange("STATUS")
        if (len(body) != 7 or body[1:6] != [wanted, wanted, "ready", "1", "0"]
                or not body[6].isdigit()):
            raise RuntimeError("Estado OLED inesperado: " + "|".join(body))
        return {"wanted": body[1], "powered": body[2], "stage": body[3],
                "available": True, "frames_sent": int(body[6])}

    def run(self):
        self.heartbeat()
        caps = self.exchange("CAPS")
        if caps != ["CAPS", FIRMWARE, "recover,on,off,status"]:
            raise RuntimeError("La placa no confirmó la capacidad esperada.")
        self.log("Capacidad oled-controls-rc1 confirmada por la placa.")
        before = self.status("ON")
        self.log("Prueba OFF: la pantalla debe apagarse durante unos segundos.")
        off = self.exchange("OFF")
        self.status("OFF")
        self.idle(2)
        self.log("Prueba RECOVER con pantalla apagada: debe seguir apagada.")
        recover_off = self.exchange("RECOVER")
        self.status("OFF")
        self.idle(2)
        self.log("Prueba ON: debe volver a mostrar las páginas de mantenimiento.")
        on = self.exchange("ON")
        after_on = self.status("ON")
        if after_on["frames_sent"] <= before["frames_sent"]:
            raise RuntimeError("No se confirmó un frame nuevo tras encender.")
        self.idle(3)
        self.log("Prueba RECOVER encendida: puede parpadear y debe recuperar la imagen.")
        recover_on = self.exchange("RECOVER")
        final = self.status("ON")
        self.idle(2)
        return {"schema_version": 1, "tool_version": VERSION, "complete": True,
                "native_serial_requests_verified": True, "capability_verified": True,
                "off": off, "recover_while_off": recover_off, "on": on,
                "recover_while_on": recover_on, "screen_off_preserved": True,
                "final_status": final, "maintenance_startup_frames_sent": self.heartbeats,
                "fans_commanded_percent": 100, "physical_pixels_verified": False,
                "continuous_pwm_sata_measurement": False,
                "board_files_written": False, "mcu_reset_requested": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--maintenance", action="store_true", required=True)
    args = parser.parse_args()
    maintenance_gate()
    port_path = Path(args.port)
    if port_path.parent != Path("/dev/serial/by-id") or not port_path.is_char_device():
        raise SystemExit("Se requiere el puerto estable explícito del dispositivo.")
    if args.report.exists():
        raise SystemExit("El informe ya existe; no se sobrescribe ni repite la prueba.")
    import serial
    result = {"schema_version": 1, "tool_version": VERSION, "complete": False}
    code = 2
    try:
        with maintenance_lock():
            maintenance_gate()
            with serial.Serial(str(port_path), 115200, timeout=0.1, write_timeout=2, exclusive=True) as port:
                client = OLEDSerialCheck(port)
                try:
                    result = client.run()
                    code = 0
                finally:
                    # Only a final safe command if array/ownership still pass.
                    # Firmware's own watchdog handles a lost host after exit.
                    try:
                        client._write(STARTUP)
                    except Exception:
                        pass
    except Exception as error:
        result["error"] = str(error)
        print("PRUEBA NO COMPLETADA:", str(error), flush=True)
    with os.fdopen(os.open(args.report, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps(result, indent=2), flush=True)
    print("Mantener array detenido; no se solicitó reset ni escritura de archivos de la placa.", flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
