"""
V3.0 - Gestor de comunicacion serie con RP2040.

Extraccion conservadora de la logica serie existente
en rp2040_fan_control.py.

Responsabilidades:
- deteccion del puerto RP2040
- conexion y reconexion
- transmision de paquetes
- watchdog de comunicacion
- diagnostico periodico
- recepcion de comandos de modo

No contiene logica termica ni controla directamente CURRENT_MODE.
"""

import glob
import os
import time
import serial
from .identity_channel import IdentityChannel
from .oled_channel import OLEDChannel


MODE_AUTO = "AUTO"
MODE_SILENT = "SILENT"
MODE_TURBO = "TURBO"


class SerialManager:

    def __init__(
        self,
        baudrate,
        reconnect_interval,
        watchdog_timeout,
        error_log_interval,
        diagnostic_interval,
        logger=None,
        log_info=None,
        log_error=None,
        log_warning=None,
        status_formatter=None,
    ):
        self.baudrate = baudrate
        self.reconnect_interval = reconnect_interval
        self.watchdog_timeout = watchdog_timeout
        self.error_log_interval = error_log_interval
        self.diagnostic_interval = diagnostic_interval

        self.logger = logger
        self.log_info = log_info
        self.log_error = log_error
        self.log_warning = log_warning
        self.status_formatter = status_formatter

        self.port = None
        self.connected = False
        self.fail_safe = False
        self.rx_buffer = ""
        self.rx_discarding = False

        self.last_tx_ok = 0
        self.last_connect_attempt = 0
        self.last_error_log = 0
        self.last_diagnostic = 0

        self.state = "DISCONNECTED"
        self.last_device = None

        self.disconnect_count = 0
        self.reconnect_count = 0
        self.recovery_pending = False
        self.oled = OLEDChannel()
        self.identity = IdentityChannel()

    def _log_info(self, category, message):
        if self.log_info is not None:
            self.log_info(self.logger, category, message)

    def _log_error(self, category, message):
        if self.log_error is not None:
            self.log_error(self.logger, category, message)

    def _log_warning(self, category, message):
        if self.log_warning is not None:
            self.log_warning(self.logger, category, message)

    def find_port(self):
        """
        Selecciona el puerto del RP2040 sin elegir arbitrariamente.

        Prioridad:
        1. RP2040_SERIAL_PORT, si apunta a un dispositivo existente.
        2. Un único dispositivo ttyACM identificado mediante by-id.
        3. Un único /dev/ttyACM* si no hay candidato by-id.

        Si hay varios candidatos y no existe una ruta explícita, devuelve
        None: es preferible entrar en FAIL-SAFE a abrir un dispositivo ajeno.
        """
        configured = os.environ.get("RP2040_SERIAL_PORT", "").strip()
        if configured:
            if os.path.exists(configured):
                return configured
            self._log_warning(
                "SERIAL",
                "RP2040_SERIAL_PORT configurado pero no existe: %s" % configured,
            )
            return None

        by_id = sorted(glob.glob("/dev/serial/by-id/*"))
        candidates = []

        for device in by_id:
            try:
                real = os.path.realpath(device)
                if os.path.basename(real).startswith("ttyACM"):
                    candidates.append(device)
            except Exception:
                continue

        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1:
            self._log_warning(
                "SERIAL",
                "Varios puertos ttyACM en /dev/serial/by-id; configure RP2040_SERIAL_PORT",
            )
            return None

        devices = sorted(glob.glob("/dev/ttyACM*"))
        if len(devices) == 1:
            return devices[0]
        if len(devices) > 1:
            self._log_warning(
                "SERIAL",
                "Varios /dev/ttyACM*; configure RP2040_SERIAL_PORT para evitar selección ambigua",
            )
            return None

        return None

    def mark_disconnected(self, reason=None):
        if getattr(self, "oled", None) is not None:
            self.oled.disconnect()
        if getattr(self, "identity", None) is not None:
            self.identity.disconnect()
        self.rx_discarding = False
        if self.port is not None:
            try:
                self.port.close()
            except Exception:
                pass

        self.port = None
        self.connected = False
        self.rx_buffer = ""
        self.state = "DISCONNECTED"

        self.disconnect_count += 1
        self.recovery_pending = True

        now = time.time()

        if (
            reason
            and
            now - self.last_error_log >= self.error_log_interval
        ):
            print(
                "RP2040 desconectado: %s | perdidas=%d"
                % (reason, self.disconnect_count)
            )
            self.last_error_log = now

    def connect(self, force=False):
        now = time.time()

        if (
            not force
            and
            now - self.last_connect_attempt < self.reconnect_interval
        ):
            return False

        self.last_connect_attempt = now
        self.identity.disconnect()

        device = self.find_port()

        if device is None:
            self.connected = False
            self.port = None
            self.state = "DISCONNECTED"
            return False

        self.state = "CONNECTING"

        try:
            if self.port:
                try:
                    self.port.close()
                except Exception:
                    pass

            self.port = serial.Serial(
                device,
                self.baudrate,
                timeout=1,
                write_timeout=2,
            )
            self.rx_buffer = ""
            self.rx_discarding = False

            try:
                self.oled.connect()
            except Exception as error:
                self.oled.disconnect()
                self._log_warning("OLED", "No se pudo iniciar el canal opcional: %s" % error)
            self.identity.connect()
            self.last_device = device
            self.state = "RECONNECTING"

            # Abrir el puerto no demuestra que exista comunicacion.
            # La comunicacion se valida con write + flush en send().

            self.connected = False

            self._log_info(
                "SERIAL",
                "RP2040 puerto abierto: %s" % device,
            )

            return True

        except Exception as e:
            self.port = None
            self.connected = False
            self.state = "DISCONNECTED"

            self._log_error(
                "SERIAL",
                "Error conectando RP2040: %s" % e,
            )

            return False

    def send(self, packet):
        if self.port is None:
            if not self.connect():
                self.fail_safe = True
                self.state = "FAIL-SAFE"
                return False

        try:
            payload = packet.encode("ascii")
            written = self.port.write(payload)
            if written != len(payload):
                raise serial.SerialTimeoutException(
                    "Escritura serie incompleta: %s/%s bytes" % (written, len(payload))
                )
            self.port.flush()

            was_connected = self.connected
            was_recovering = self.recovery_pending

            self.last_tx_ok = time.time()
            self.connected = True
            self.fail_safe = False
            self.state = "CONNECTED"

            if was_recovering or not was_connected:
                self.reconnect_count += 1
                self.recovery_pending = False

                self._log_info(
                    "SERIAL",
                    "RP2040 comunicacion recuperada | "
                    "reconexiones=%d"
                    % self.reconnect_count,
                )

            return True

        except Exception as e:
            self._log_error(
                "SERIAL",
                "Error transmitiendo al RP2040: %s" % e,
            )

            self.mark_disconnected(str(e))

            self.fail_safe = True
            self.state = "FAIL-SAFE"

            return False

    def watchdog(self):
        if self.last_tx_ok == 0:
            self.fail_safe = True
            self.state = "FAIL-SAFE"
            return False

        elapsed = time.time() - self.last_tx_ok

        if elapsed > self.watchdog_timeout:

            if not self.fail_safe:
                self._log_warning(
                    "SERIAL",
                    "WATCHDOG RP2040: sin comunicacion "
                    "%.1fs -> FAIL-SAFE / RECONECTANDO"
                    % elapsed,
                )

            if self.port is not None:
                try:
                    self.port.close()
                except Exception:
                    pass

            if getattr(self, "oled", None) is not None:
                self.oled.disconnect()
            if getattr(self, "identity", None) is not None:
                self.identity.disconnect()
            self.port = None
            self.connected = False
            self.rx_buffer = ""
            self.rx_discarding = False

            self.fail_safe = True
            self.state = "FAIL-SAFE"
            self.recovery_pending = True

            return False

        return True

    def diagnostic(self):
        now = time.time()

        if now - self.last_diagnostic < self.diagnostic_interval:
            return

        self.last_diagnostic = now

        if self.status_formatter is None:
            return

        message = self.status_formatter(
            self.state,
            self.connected,
            self.fail_safe,
            self.last_device,
            now - self.last_tx_ok if self.last_tx_ok else None,
            self.disconnect_count,
            self.reconnect_count,
        )

        self._log_info(
            "SERIAL",
            message,
        )

    def read_mode_commands(self):
        """
        Devuelve una lista de modos recibidos desde el RP2040.

        No modifica CURRENT_MODE directamente.
        """

        if self.port is None:
            return []

        try:
            waiting = self.port.in_waiting

            if waiting <= 0:
                return []

            data = self.port.read(min(waiting, 4096))
            if not data:
                return []
            modes = []
            for char in data.decode("ascii", errors="replace"):
                if char == "\n":
                    if not getattr(self, "rx_discarding", False):
                        line = self.rx_buffer.strip()
                        if line in ("!MODE|AUTO", "!MODE|SILENT", "!MODE|TURBO"):
                            modes.append(line.split("|", 1)[1])
                        elif line.startswith("!IDENTITY|"):
                            identity = getattr(self, "identity", None)
                            if identity is not None:
                                identity.handle_line(line)
                        elif getattr(self, "oled", None) is not None:
                            try:
                                self.oled.handle_line(line)
                            except Exception as error:
                                # An optional decoder bug must not discard physical modes
                                # or claim that the thermal serial transport has failed.
                                self.oled.disconnect()
                                self._log_warning("OLED", "Respuesta OLED rechazada: %s" % error)
                    self.rx_buffer = ""
                    self.rx_discarding = False
                elif not getattr(self, "rx_discarding", False):
                    if len(self.rx_buffer) >= 512:
                        self.rx_buffer = ""
                        self.rx_discarding = True
                    else:
                        self.rx_buffer += char

            return modes

        except Exception as e:
            self.mark_disconnected(
                "RX: %s" % e
            )

            return []

    def service_oled(self):
        """One optional write after the thermal packet; no second serial owner."""
        if self.port is None or not self.connected or self.fail_safe:
            self.oled.disconnect()
            return
        self.oled.service(self._send_oled)

    def _send_oled(self, line):
        return self._write_optional_line(line, "OLED")

    def service_identity(self):
        """Probe after thermal TX, using the existing serial owner."""
        if self.port is not None and self.connected and not self.fail_safe:
            self.identity.service(self._send_identity)

    def _send_identity(self, line):
        return self._write_optional_line(line, "IDENTITY")

    def _write_optional_line(self, line, channel):
        if self.port is None or not self.connected or self.fail_safe:
            return False
        try:
            data = line.encode("ascii")
            if len(data) > 80 or self.port.write(data) != len(data):
                raise serial.SerialTimeoutException("Escritura %s incompleta" % channel)
            # Never refresh last_tx_ok or clear fail_safe for optional traffic.
            return True
        except Exception as error:
            self.mark_disconnected("%s TX: %s" % (channel, error))
            self.fail_safe = True
            self.state = "FAIL-SAFE"
            return False
