#!/bin/bash
# Maintenance orchestrator: stage privately, run RAM candidate, exercise UART,
# then run the verified installed application. No board file writes or MCU reset.
set -euo pipefail

usage() {
    echo "Uso: bash $0 --source-commit COMMIT --port BY_ID --base-main COPIA_LOCAL --expected-sha256 HASH --baseline REFERENCIA_DISCOS"
}
SOURCE=""; PORT=""; BASE_MAIN=""; EXPECTED=""; BASELINE=""
while [ "$#" -gt 0 ]; do
    [ "$#" -ge 2 ] || { usage; exit 1; }
    case "$1" in
        --source-commit) SOURCE="$2" ;;
        --port) PORT="$2" ;;
        --base-main) BASE_MAIN="$2" ;;
        --expected-sha256) EXPECTED="$2" ;;
        --baseline) BASELINE="$2" ;;
        *) usage; exit 1 ;;
    esac
    shift 2
done
[ -n "$SOURCE" ] && [ -n "$PORT" ] && [ -n "$BASE_MAIN" ] && [ -n "$EXPECTED" ] && [ -n "$BASELINE" ] || { usage; exit 1; }
[[ "$SOURCE" =~ ^[0-9a-f]{40}$ ]] || exit 1
[[ "$EXPECTED" =~ ^[0-9a-f]{64}$ ]] || exit 1
case "$PORT" in /dev/serial/by-id/*) ;; *) echo "Se requiere puerto by-id explícito."; exit 1 ;; esac

BASE="/boot/config/plugins/rp2040-fan-control"
VENV="/tmp/rp2040-oled-diag-venv"
PY="$VENV/bin/python"
MP="$VENV/bin/mpremote"
LOCK="/var/run/rp2040-fan-control/daemon.lock"
DAEMON="$BASE/app/rp2040_fan_control_webui_dev.py"
SAVE=""; PHASE="preparación"; SERVICE_STOPPED=0
umask 077
finish() {
    code=$?
    if [ "$code" -ne 0 ]; then
        echo "PRUEBA NO COMPLETADA. Fase: $PHASE; código: $code"
        echo "Registros: ${SAVE:-no se creó directorio}"
        if [ "$SERVICE_STOPPED" -eq 1 ]; then
            echo "Mantén el array detenido y refrigeración externa; no repitas el bloque ni pulses botones."
        else
            echo "Conserva la salida y comprueba el estado del servicio antes de continuar."
        fi
    fi
}
trap finish EXIT
array_stopped() { grep -qx 'mdState="STOPPED"' /var/local/emhttp/var.ini; }
no_daemon() {
    if pgrep -f "$DAEMON" >/dev/null; then
        echo "El daemon sigue activo; se cancela."
        return 1
    else
        result=$?
        [ "$result" -eq 1 ]
    fi
}
lock_daemon() {
    "$PY" - "$LOCK" <<'PY'
import os, stat, sys
p=sys.argv[1];s=os.lstat(p)
if not stat.S_ISREG(s.st_mode) or s.st_mode & 0o022 or s.st_uid != 0:
    raise SystemExit('Bloqueo de daemon inseguro; se cancela.')
PY
    exec 9<> "$LOCK"
    flock -n 9
    no_daemon
}
unlock_daemon() { flock -u 9; exec 9>&-; }
verify_main() { printf '%s  %s\n' "$EXPECTED" "$1" | sha256sum -c; }
usb_topology() {
    "$PY" - "$1" <<'PY'
import json, os, sys
from pathlib import Path
rows=[]
for p in Path('/sys/bus/usb/devices').iterdir():
    if (p/'idVendor').is_file():
        rows.append([p.name,(p/'idVendor').read_text().strip(),(p/'idProduct').read_text().strip()])
with os.fdopen(os.open(sys.argv[1],os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:
    json.dump(sorted(rows),f);f.write('\n')
PY
}

array_stopped
[ -x "$PY" ] && [ -x "$MP" ] && [ -c "$PORT" ]
[ -f "$BASE_MAIN" ] && [ -f "$BASELINE" ]
command -v timeout
command -v flock
command -v wget
verify_main "$BASE_MAIN"
"$PY" - <<'PY'
from importlib.metadata import version
for package,wanted in [('mpremote','1.26.0'),('pyserial','3.5'),('platformdirs','4.3.7')]:
    if version(package)!=wanted:raise SystemExit('Version aislada inesperada: '+package)
print('Herramientas aisladas verificadas.')
PY
SAVE="$(mktemp -d "$BASE/backup/oled-controls-ram-$(date +%Y%m%d-%H%M%S).XXXXXX")"
KIT="$SAVE/kit"
echo "Directorio de la prueba: $SAVE"
mkdir "$KIT"
"$PY" - "$SOURCE" "$KIT" <<'PY'
import hashlib, subprocess, sys
from pathlib import Path
files={
    'tools/prepare_oled_controls_candidate.py': '602473916ce468a84ab4ac7bd49cdc3326e46f942311946c4ec6cebfdd6c2d56',
    'tools/wait_for_storage.py': '39bd61fc97d54996b633a95761ed1ec753b38bba2046c16189c9bb112d042e95',
    'tools/check_oled_commands_serial.py': '7d2da085a876ae9cfd98e9d1e99a1a90cb6ddc8f4698a94f4e8bb991e126520a',
    'firmware/candidates/oled-recovery-rc1/oled_recovery.py': '34b221ecf3c9dce9703879d15f3feb7b47502f887d7ec789bf33dce36a8122d9',
    'firmware/candidates/oled-controls-rc1/oled_commands.py': '102c034a05e990950dd880d7b5a5bc0aee4e15b8622240827f5c0d6cc9f6476a',
}
root=Path(sys.argv[2]);prefix='https://raw.githubusercontent.com/peromingo/rp2040-fan-control/'+sys.argv[1]+'/'
for rel,expected in files.items():
    target=root/rel;target.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(['wget','--no-hsts','--timeout=20','--tries=2','-q','-O',str(target),prefix+rel],check=True,timeout=50)
    if hashlib.sha256(target.read_bytes()).hexdigest()!=expected:
        raise SystemExit('Checksum incorrecto: '+rel)
    print(rel+': OK',flush=True)
PY
cp "$BASE_MAIN" "$SAVE/main-host-before.py"
cp "$BASELINE" "$SAVE/disks-before.json"
"$PY" "$KIT/tools/prepare_oled_controls_candidate.py" --input "$SAVE/main-host-before.py" --expected-sha256 "$EXPECTED" --output "$SAVE/candidate"
"$PY" "$KIT/tools/wait_for_storage.py" --wait "$SAVE/disks-before.json" --timeout 30 --report "$SAVE/storage-before.json"

cat > "$SAVE/safe-pwm.py" <<'PY'
errors=[]
for name in ('fan1','fan2'):
    try:
        globals()[name].duty_u16(65535)
        print(name,': PWM ordenado al 100 %')
    except Exception as error:
        errors.append(name)
        print(name,'ERROR',repr(error))
if errors:raise RuntimeError('No se pudieron asegurar ambos PWM')
PY

PHASE="detener daemon y leer main.py"
array_stopped
/usr/local/sbin/rp2040-fan-control-webui stop
SERVICE_STOPPED=1
test ! -e "$BASE/ENABLE"
lock_daemon
array_stopped
timeout 30 "$MP" connect "$PORT" resume run "$SAVE/safe-pwm.py"
timeout 30 "$MP" connect "$PORT" resume fs cp :/main.py "$SAVE/main-device-before.py"
verify_main "$SAVE/main-device-before.py"
cmp "$SAVE/main-host-before.py" "$SAVE/main-device-before.py"

PHASE="ejecución del candidato en RAM"
timeout 30 "$MP" connect "$PORT" resume run --no-follow "$SAVE/candidate/main.py"
unlock_daemon
sleep 3
/usr/local/sbin/rp2040-fan-control-webui start
SERVICE_STOPPED=0
"$PY" "$KIT/tools/wait_for_storage.py" --wait "$SAVE/disks-before.json" --timeout 120 --report "$SAVE/storage-ram.json"

PHASE="órdenes OLED por serie; ventiladores al 100 %"
array_stopped
/usr/local/sbin/rp2040-fan-control-webui stop
SERVICE_STOPPED=1
no_daemon
usb_topology "$SAVE/usb-before-commands.json"
"$PY" -u "$KIT/tools/check_oled_commands_serial.py" --maintenance --port "$PORT" --report "$SAVE/serial-result.json"
usb_topology "$SAVE/usb-after-commands.json"
cmp "$SAVE/usb-before-commands.json" "$SAVE/usb-after-commands.json"
echo "Topología USB coincidente antes y después de las órdenes."

PHASE="volver al firmware instalado, sin escribir la placa"
array_stopped
lock_daemon
timeout 30 "$MP" connect "$PORT" resume run "$SAVE/safe-pwm.py"
timeout 30 "$MP" connect "$PORT" resume fs cp :/main.py "$SAVE/main-device-after.py"
verify_main "$SAVE/main-device-after.py"
cmp "$SAVE/main-device-before.py" "$SAVE/main-device-after.py"
timeout 30 "$MP" connect "$PORT" resume exec "globals().pop('_oled_commands', None); globals().pop('OLEDCommands', None); import gc; gc.collect()"
timeout 30 "$MP" connect "$PORT" resume run --no-follow "$SAVE/main-device-before.py"
unlock_daemon
sleep 3
/usr/local/sbin/rp2040-fan-control-webui start
SERVICE_STOPPED=0
"$PY" "$KIT/tools/wait_for_storage.py" --wait "$SAVE/disks-before.json" --timeout 120 --report "$SAVE/storage-return.json"
/usr/local/sbin/rp2040-fan-control status
grep -E '^mdState=' /var/local/emhttp/var.ini
echo "Ensayo terminado; main.py persistente conservado. Registros: $SAVE"
echo "Confirma OLED con datos actualizados y ventiladores regulando. Mantén el array detenido hasta revisar."
