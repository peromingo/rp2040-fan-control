"""Safe runtime-file IPC adapter for the Unraid plugin.

This module is intentionally independent of the V3.0 control loop. Integrate it
only after the exported production daemon has been reviewed. Status publication
must be best-effort; it must never interrupt fan control.
"""
from __future__ import annotations

import json
import math
import os
import re
import stat
import tempfile
import time
from pathlib import Path
from typing import Any

ALLOWED_MODES = frozenset({"AUTO", "SILENT", "TURBO"})
_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{8,80}$")
_OLED_SESSION = re.compile(r"^[0-9a-f]{16}$")


class RuntimeIPC:
    """Publish status and consume strictly validated mode requests.

    The runtime directory should be created by the service as root-owned and
    non-world-writable. Permissions for the PHP/emhttp writer must be selected
    for the target Unraid release; do not make this directory world-writable.
    """

    def __init__(self, runtime_dir: str | os.PathLike[str] = "/var/run/rp2040-fan-control",
                 request_max_age: int = 30, channel: str = "mode") -> None:
        if channel not in ("mode", "oled"):
            raise ValueError("Canal IPC no permitido.")
        self.channel = channel
        self.runtime_dir = Path(runtime_dir)
        self.status_path = self.runtime_dir / "status.json"
        self.history_path = self.runtime_dir / "history.json"
        self.smart_telemetry_path = self.runtime_dir / "smart-telemetry.json"
        self.command_path = self.runtime_dir / "command.json"
        self.result_path = self.runtime_dir / "command-result.json"
        self.seen_path = self.runtime_dir / "seen-requests.json"
        if channel == "oled":
            self.command_path = self.runtime_dir / "oled-command.json"
            self.result_path = self.runtime_dir / "oled-result.json"
            self.seen_path = self.runtime_dir / "oled-seen-requests.json"
        self.request_max_age = int(request_max_age)
        # A transient result-file error must not silently discard the result.
        # Keep one result in memory and retry it on subsequent control-loop calls.
        self._pending_result: dict[str, Any] | None = None

    def ensure_runtime_dir(self) -> None:
        # The service wrapper creates this directory as root. Re-check it at
        # daemon startup so ownership and permissions cannot silently weaken IPC.
        self.runtime_dir.mkdir(mode=0o750, parents=True, exist_ok=True)
        try:
            info = self.runtime_dir.lstat()
        except OSError as exc:
            raise PermissionError("No se pudo inspeccionar el directorio IPC.") from exc
        if not stat.S_ISDIR(info.st_mode):
            raise PermissionError("La ruta IPC no es un directorio real; se rechaza.")
        if info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise PermissionError("El directorio IPC permite escritura de grupo/otros; se rechaza.")
        if os.geteuid() == 0 and info.st_uid != 0:
            raise PermissionError("El directorio IPC existente no pertenece a root; se rechaza.")
        # Never chmod/chown an existing directory here. An administrator must
        # correct unsafe ownership or permissions explicitly.

    def _atomic_json(self, destination: Path, payload: dict[str, Any], mode: int = 0o640) -> None:
        self.ensure_runtime_dir()
        fd, tmp_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".tmp",
                                        dir=str(self.runtime_dir))
        try:
            os.fchmod(fd, mode)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"),
                          allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp_name, destination)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def publish_status(self, status: dict[str, Any]) -> bool:
        """Atomically publish status; also retry any pending IPC result."""
        self.retry_pending_result()
        payload = dict(status)
        payload.setdefault("schema_version", 1)
        payload.setdefault("timestamp", time.time())
        try:
            self._atomic_json(self.status_path, payload)
            return True
        except (OSError, TypeError, ValueError):
            # A web/status problem must not stop the fan-control loop.
            return False

    def publish_history(self, history: dict[str, Any]) -> bool:
        """Expose the current daemon's samples via the same volatile IPC directory."""
        try:
            self._atomic_json(self.history_path, history)
            return True
        except (OSError, TypeError, ValueError):
            return False

    def publish_smart_telemetry(self, telemetry: dict[str, Any]) -> bool:
        """Replace the private, volatile SMART diagnostics snapshot."""
        try:
            self._atomic_json(self.smart_telemetry_path, telemetry, mode=0o600)
            return True
        except (OSError, TypeError, ValueError):
            return False

    def _write_result(self, request_id: str | None, ok: bool, message: str,
                      applied_mode: str | None = None, extra: dict | None = None) -> bool:
        result: dict[str, Any] = {
            "schema_version": 1,
            "request_id": request_id,
            "ok": bool(ok),
            "message": message[:240],
            "timestamp": time.time(),
        }
        if applied_mode is not None:
            result["applied_mode"] = applied_mode
        if extra:
            result.update(extra)
        # Never overwrite an older unpersisted result with a newer one.
        if self._pending_result is not None:
            if not self.retry_pending_result():
                return False
        try:
            self._atomic_json(self.result_path, result)
            return True
        except (OSError, TypeError, ValueError):
            # Fan control continues; the result remains queued for a later retry.
            self._pending_result = result
            return False

    def retry_pending_result(self) -> bool:
        """Retry a failed result publication without retransmitting serial data."""
        if self._pending_result is None:
            return True
        try:
            self._atomic_json(self.result_path, self._pending_result)
        except (OSError, TypeError, ValueError):
            return False
        self._pending_result = None
        return True

    def _load_seen_requests(self) -> dict[str, float]:
        try:
            raw = json.loads(self.seen_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return {}
            return {key: float(value) for key, value in raw.items()
                    if isinstance(key, str) and isinstance(value, (int, float))}
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return {}

    def take_request(self, modes_only: bool = False) -> dict[str, str] | None:
        """Consume one request. Invalid/stale/replayed requests are rejected.

        Expected JSON: {"schema_version":1,"request_id":"...",
        "created_at":<unix timestamp>,"action":"set_mode","mode":"AUTO"}.
        A valid request is returned to the daemon; this method does not change
        CURRENT_MODE itself. The caller must apply it in the main control loop
        and call acknowledge_mode_request after the mode is applied.
        """
        # Do not consume another request while a previous result is still not
        # durable: the protocol has one result.json slot, so overwriting would
        # make the earlier request permanently unobservable to the WebUI.
        if not self.retry_pending_result():
            return None

        # Atomically claim the request before reading it. A plain read()+unlink()
        # can delete a newer request if PHP replaces command.json between the two.
        processing_path = self.runtime_dir / (
            f".command.processing.{os.getpid()}.{time.time_ns()}"
        )
        try:
            os.replace(self.command_path, processing_path)
        except FileNotFoundError:
            return None
        except OSError:
            return None

        request_id: str | None = None
        try:
            if processing_path.stat().st_size > 4096:
                raise ValueError("Solicitud demasiado grande.")
            raw = processing_path.read_text(encoding="utf-8")
            request = json.loads(raw)
            if not isinstance(request, dict):
                raise ValueError("El comando debe ser un objeto JSON.")
            candidate_id = request.get("request_id")
            if isinstance(candidate_id, str) and _REQUEST_ID.fullmatch(candidate_id):
                request_id = candidate_id
            if request.get("schema_version") != 1 or isinstance(request.get("schema_version"), bool):
                raise ValueError("Versión de comando no admitida.")
            if not request_id:
                raise ValueError("Identificador de solicitud no válido.")
            created_at = request.get("created_at")
            if isinstance(created_at, bool) or not isinstance(created_at, (int, float)):
                raise ValueError("Marca temporal no válida.")
            try:
                created_at_value = float(created_at)
            except (OverflowError, ValueError) as exc:
                raise ValueError("Marca temporal no válida.") from exc
            if not math.isfinite(created_at_value):
                raise ValueError("Marca temporal no válida.")
            age = time.time() - created_at_value
            if age < -5 or age > self.request_max_age:
                raise ValueError("Solicitud caducada o con hora futura.")
            action = request.get("action")
            if action == "set_mode" and self.channel == "mode":
                mode = request.get("mode")
                if mode not in ALLOWED_MODES:
                    raise ValueError("Modo no permitido.")
                validated = {"request_id": request_id, "action": action, "mode": mode}
            elif action == "set_oled" and self.channel == "oled" and not modes_only:
                command = request.get("oled_command")
                session = request.get("oled_session")
                expected = request.get("expected_wanted")
                if (not isinstance(command, str) or command not in ("RECOVER", "ON", "OFF")
                        or not isinstance(session, str) or not _OLED_SESSION.fullmatch(session)
                        or session == "0" * 16):
                    raise ValueError("Orden OLED no válida.")
                if command in ("ON", "OFF") and expected not in ("ON", "OFF"):
                    raise ValueError("Estado previo OLED no válido.")
                if set(request) - {"schema_version", "request_id", "created_at", "action",
                                   "oled_command", "oled_session", "expected_wanted"}:
                    raise ValueError("Campos OLED no permitidos.")
                validated = {"request_id": request_id, "action": action,
                             "oled_command": command, "oled_session": session}
                if command in ("ON", "OFF"):
                    validated["expected_wanted"] = expected
            else:
                raise ValueError("Acción no permitida.")
            seen = self._load_seen_requests()
            # Keep a bounded replay window across daemon restarts.
            cutoff = time.time() - 300
            seen = {key: stamp for key, stamp in seen.items() if stamp >= cutoff}
            if request_id in seen:
                raise ValueError("Solicitud duplicada.")
            seen[request_id] = time.time()
            if len(seen) > 256:
                seen = dict(sorted(seen.items(), key=lambda item: item[1])[-256:])
            # If the replay guard cannot be persisted, fail closed and do not
            # apply the request. The fan-control loop itself remains unaffected.
            self._atomic_json(self.seen_path, seen)
            return validated
        except (json.JSONDecodeError, ValueError, TypeError, OSError):
            self._write_result(request_id, False, "Solicitud rechazada: formato, vigencia o modo no válido.")
            return None
        finally:
            try:
                processing_path.unlink()
            except OSError:
                pass

    def take_mode_request(self) -> dict[str, str] | None:
        """Legacy mode-only API; rejects OLED rather than handing it to old callers."""
        return self.take_request(modes_only=True)

    def acknowledge_oled_request(self, result: dict) -> bool:
        """Persist terminal result; never imply PWM ACK or pixel verification."""
        rid = result.get("request_id")
        if not isinstance(rid, str) or not _REQUEST_ID.fullmatch(rid):
            return False
        return self._write_result(rid, bool(result["ok"]), result["message"], extra={
            "action": "set_oled", "oled_command": result["oled_command"],
            "outcome": result["outcome"],
        })

    def acknowledge_mode_request(self, request_id: str, applied_mode: str,
                                 ok: bool = True, message: str | None = None) -> None:
        """Publish the result after the caller has actually handled the request."""
        if not isinstance(request_id, str) or not _REQUEST_ID.fullmatch(request_id):
            return
        if applied_mode not in ALLOWED_MODES and ok:
            ok = False
            message = "Modo aplicado no válido."
        self._write_result(request_id, ok,
                           message or ("Modo aplicado." if ok else "No se pudo aplicar el modo."),
                           applied_mode if ok else None)


def finalize_mode_request(runtime_ipc: RuntimeIPC, request: dict[str, str],
                          previous_mode: str, current_mode: str,
                          tx_ok: bool, fail_safe: bool) -> str:
    """Finalize a web mode request consistently with the serial outcome.

    A failed transmission must not leave the requested mode selected, because
    the normal loop would then transmit it later after reconnecting even though
    the UI already reported failure. Restore the previous mode when this
    request still owns CURRENT_MODE. Success means only that the serial write
    succeeded; the firmware currently has no acknowledgement protocol.
    """
    request_id = request.get("request_id")
    requested_mode = request.get("mode")

    if tx_ok and not fail_safe and current_mode == requested_mode:
        runtime_ipc.acknowledge_mode_request(
            request_id, requested_mode, True,
            "Modo aceptado por el daemon y transmitido por serie; el firmware no devuelve ACK."
        )
        return current_mode

    if current_mode == requested_mode:
        current_mode = previous_mode

    if not tx_ok or fail_safe:
        message = "El daemon no pudo transmitir el modo por serie; se mantiene fail-safe."
    else:
        message = "La solicitud fue sustituida antes de confirmar el modo transmitido."

    runtime_ipc.acknowledge_mode_request(
        request_id, requested_mode, False, message
    )
    return current_mode


def acknowledge_transmitted_mode(runtime_ipc: RuntimeIPC, request: dict[str, str],
                                 applied_mode: str, tx_ok: bool,
                                 fail_safe: bool) -> None:
    """Compatibility helper for callers that already finalized the mode.

    This confirms daemon acceptance and serial write only. It does not imply
    that the RP2040 received or acted on the packet; the current firmware has
    no response/ACK protocol.
    """
    request_id = request.get("request_id")
    if tx_ok and not fail_safe:
        runtime_ipc.acknowledge_mode_request(
            request_id, applied_mode, True,
            "Modo aceptado por el daemon y transmitido por serie; el firmware no devuelve ACK."
        )
    else:
        runtime_ipc.acknowledge_mode_request(
            request_id, applied_mode, False,
            "El daemon no pudo transmitir el modo por serie; se mantiene fail-safe."
        )
