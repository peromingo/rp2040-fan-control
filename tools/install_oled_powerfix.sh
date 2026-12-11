#!/bin/bash
# Install the exact OLED firmware already tested in RAM. RC4 is required.
set -euo pipefail

usage() {
    echo "Uso: bash $0 --install --host HOST --port BY_ID --trial DIR --baseline JSON --base-sha256 HASH --candidate-sha256 HASH"
}

INSTALL=0
EXPECT_HOST=""
PORT=""
TRIAL=""
BASELINE=""
BASE_SHA=""
CANDIDATE_SHA=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --install)
            INSTALL=1
            shift
            ;;
        --host|--port|--trial|--baseline|--base-sha256|--candidate-sha256)
            [ "$#" -ge 2 ] || { usage; exit 2; }
            case "$1" in
                --host) EXPECT_HOST="$2" ;;
                --port) PORT="$2" ;;
                --trial) TRIAL="$2" ;;
                --baseline) BASELINE="$2" ;;
                --base-sha256) BASE_SHA="$2" ;;
                --candidate-sha256) CANDIDATE_SHA="$2" ;;
            esac
            shift 2
            ;;
        *) usage; exit 2 ;;
    esac
done
[ "$INSTALL" -eq 1 ] && [ -n "$EXPECT_HOST" ] && [ -n "$TRIAL" ] && [ -n "$BASELINE" ] || { usage; exit 2; }
[[ "$BASE_SHA" =~ ^[0-9a-f]{64}$ && "$CANDIDATE_SHA" =~ ^[0-9a-f]{64}$ && "$BASE_SHA" != "$CANDIDATE_SHA" ]] || {
    echo "Hashes de firmware no válidos."
    exit 2
}
case "$PORT" in
    /dev/serial/by-id/?*) ;;
    *) echo "Se requiere un puerto by-id explícito."; exit 2 ;;
esac

BASE="/boot/config/plugins/rp2040-fan-control"
REGISTERED="/var/log/plugins/rp2040-fan-control-webui-integration-serial-v2-auditfix19.plg"
RC4="0.8.0-source-rc4-oled-buttons"
PLG_SHA="d7be2ff844394a7e0acd84a28fdc14967ae5ab1728e236e4ff6db13a5adc3b29"
WAIT_SHA="39bd61fc97d54996b633a95761ed1ec753b38bba2046c16189c9bb112d042e95"
LOCK="/var/run/rp2040-fan-control/daemon.lock"
DAEMON="$BASE/app/rp2040_fan_control_webui_dev.py"
VENV="/tmp/rp2040-oled-diag-venv"
PY="$VENV/bin/python"
MP="$VENV/bin/mpremote"
PENDING="/main-oled-powerfix-rc1.pending.py"
PHASE="comprobaciones previas"
SAVE=""
umask 077

finish() {
    local code=$?
    if [ "$code" -ne 0 ]; then
        echo "Instalación incompleta. Fase: $PHASE; código: $code."
        echo "Copias y registros: ${SAVE:-no se creó un directorio}."
        echo "Mantén el array detenido y conserva la salida antes de continuar."
    fi
}
trap finish EXIT

stopped() { grep -qx 'mdState="STOPPED"' /var/local/emhttp/var.ini; }
verify() { printf '%s  %s\n' "$1" "$2" | sha256sum -c; }
remote() { timeout 30 "$MP" connect "$PORT" resume "$@"; }

stopped
test "$(hostname -s)" = "$EXPECT_HOST"
test -c "$PORT"
test -x "$PY"
test -x "$MP"
test -L "$REGISTERED"
test "$(/usr/local/sbin/plugin version "$REGISTERED")" = "$RC4"
verify "$PLG_SHA" "$REGISTERED"
RECOVERY="$(find "$BASE/backup" -name recovery-pending -print -quit)"
[ -z "$RECOVERY" ] || { echo "Existe una recuperación pendiente."; exit 1; }

"$PY" - "$BASELINE" "$RC4" <<'PY'
import json
import sys
from importlib.metadata import version
from pathlib import Path

for package, expected in (("mpremote", "1.26.0"), ("pyserial", "3.5"), ("platformdirs", "4.3.7")):
    if version(package) != expected:
        raise SystemExit("Versión inesperada: " + package)
baseline = json.loads(Path(sys.argv[1]).read_text())
if baseline.get("daemon_version") != sys.argv[2]:
    raise SystemExit("La referencia de discos debe corresponder al daemon RC4.")
PY

SAVE="$(mktemp -d "$BASE/backup/install-oled-powerfix-$(date +%Y%m%d-%H%M%S).XXXXXX")"
echo "Copias y registros: $SAVE"
cp "$TRIAL/candidate/main.py" "$SAVE/main-tested-in-ram.py"
cp "$TRIAL/main-device-before.py" "$SAVE/main-reference-before.py"
cp "$TRIAL/kit/tools/wait_for_storage.py" "$SAVE/wait_for_storage.py"
cp "$BASELINE" "$SAVE/disks-expected.json"
verify "$CANDIDATE_SHA" "$SAVE/main-tested-in-ram.py"
verify "$BASE_SHA" "$SAVE/main-reference-before.py"
verify "$WAIT_SHA" "$SAVE/wait_for_storage.py"
"$PY" "$SAVE/wait_for_storage.py" --wait "$SAVE/disks-expected.json" --timeout 30 --report "$SAVE/storage-before.json"

PHASE="detener el daemon y guardar main.py"
stopped
/usr/local/sbin/rp2040-fan-control-webui stop
test ! -e "$BASE/ENABLE"
"$PY" - "$LOCK" <<'PY'
import os
import stat
import sys

info = os.lstat(sys.argv[1])
if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022 or info.st_uid != 0:
    raise SystemExit("Bloqueo del daemon inesperado.")
PY
exec 9<> "$LOCK"
flock -n 9
if pgrep -f "$DAEMON" >/dev/null; then
    echo "El daemon sigue activo."
    exit 1
else
    [ "$?" -eq 1 ]
fi
stopped

cat > "$SAVE/safe-pwm.py" <<'PY'
errors = []
for name in ("fan1", "fan2"):
    try:
        globals()[name].duty_u16(65535)
        print(name, ": PWM ordenado al 100 %")
    except Exception as error:
        errors.append(name)
        print(name, "ERROR", repr(error))
if errors:
    raise RuntimeError("No se pudieron asegurar ambos PWM")
PY
remote run "$SAVE/safe-pwm.py"
remote fs cp :/main.py "$SAVE/main-device-before.py"
cmp "$SAVE/main-device-before.py" "$SAVE/main-reference-before.py"

PHASE="preparar y verificar el archivo en la placa"
stopped
remote exec "import os; assert '${PENDING#/}' not in os.listdir('/'), 'Existe un candidato pendiente'"
remote fs cp "$SAVE/main-tested-in-ram.py" ":$PENDING"
remote fs cp ":$PENDING" "$SAVE/staged-readback.py"
cmp "$SAVE/main-tested-in-ram.py" "$SAVE/staged-readback.py"

PHASE="sustituir y verificar main.py"
stopped
remote exec "import os; os.rename('$PENDING', '/main.py')"
remote fs cp :/main.py "$SAVE/main-installed-readback.py"
cmp "$SAVE/main-tested-in-ram.py" "$SAVE/main-installed-readback.py"
verify "$CANDIDATE_SHA" "$SAVE/main-installed-readback.py"

PHASE="reiniciar la RP2040"
stopped
RESET_RESULT=0
timeout 20 "$MP" connect "$PORT" resume exec --no-follow "import machine; machine.reset()" > "$SAVE/reset.log" 2>&1 || RESET_RESULT=$?
cat "$SAVE/reset.log"
echo "Código del comando de reinicio: $RESET_RESULT"
sleep 5
"$PY" - "$PORT" <<'PY'
import sys
import time
from pathlib import Path

port = Path(sys.argv[1])
deadline = time.monotonic() + 90
while time.monotonic() < deadline:
    if port.is_char_device():
        print("Puerto serie disponible.")
        break
    time.sleep(0.5)
else:
    raise SystemExit("Puerto serie no recuperado.")
PY
flock -u 9
exec 9>&-
/usr/local/sbin/rp2040-fan-control-webui start

PHASE="comprobar discos, daemon y OLED"
"$PY" "$SAVE/wait_for_storage.py" --wait "$SAVE/disks-expected.json" --timeout 120 --report "$SAVE/storage-after.json"
"$PY" - "$RC4" <<'PY'
import json
import sys
import time
from pathlib import Path

status = Path("/var/run/rp2040-fan-control/status.json")
deadline = time.monotonic() + 90
while time.monotonic() < deadline:
    try:
        state = json.loads(status.read_text())
        oled = state["oled"]
        serial = state["serial"]
        if (0 <= time.time() - state["timestamp"] <= 10
                and state["daemon"]["version"] == sys.argv[1]
                and serial.get("connected") is True
                and serial.get("fail_safe") is False
                and oled.get("firmware") == "0.1.0-oled-controls-rc1"
                and oled.get("supported") is True
                and oled.get("fresh") is True
                and oled.get("available") is True
                and oled.get("stage") == "ready"):
            print("OLED:", {key: value for key, value in oled.items() if key != "session"})
            print("Ventiladores:", state.get("fans"))
            break
    except (OSError, ValueError, KeyError, TypeError):
        pass
    time.sleep(2)
else:
    raise SystemExit("El estado OLED no se confirmó tras el reinicio.")
PY
/usr/local/sbin/rp2040-fan-control status
stopped
echo 'mdState="STOPPED"'
echo "Firmware instalado y verificado. Copias y registros: $SAVE"
echo "Comprueba los cuatro pasos en la WebUI con el array detenido."
