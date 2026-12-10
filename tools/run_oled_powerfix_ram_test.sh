#!/bin/bash
# Stopped-array visual RAM trial of OLED power fix. No board file writes or MCU reset.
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
SAVE="$(mktemp -d "$BASE/backup/oled-powerfix-ram-$(date +%Y%m%d-%H%M%S).XXXXXX")"
KIT="$SAVE/kit"
echo "Directorio de la prueba: $SAVE"
mkdir "$KIT"
"$PY" - "$SOURCE" "$KIT" <<'PY'
import hashlib, subprocess, sys
from pathlib import Path
files={
    'tools/prepare_oled_powerfix_candidate.py': '6d7ab54de0101a60446b9ea7ebd75331971a49bf94c2ea20fc32ebfa6ec37726',
    'tools/wait_for_storage.py': '39bd61fc97d54996b633a95761ed1ec753b38bba2046c16189c9bb112d042e95',
    'firmware/candidates/oled-recovery-rc1/oled_recovery.py': '34b221ecf3c9dce9703879d15f3feb7b47502f887d7ec789bf33dce36a8122d9',
    'firmware/candidates/oled-controls-rc1/oled_commands.py': '102c034a05e990950dd880d7b5a5bc0aee4e15b8622240827f5c0d6cc9f6476a',
    'firmware/candidates/oled-powerfix-rc1/oled_recovery.py': '5f739408047255c88206bab91782922aa1be53e4b2a77df7d0241c276a2a7348',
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
"$PY" "$KIT/tools/prepare_oled_powerfix_candidate.py" --input "$SAVE/main-host-before.py" --expected-sha256 "$EXPECTED" --output "$SAVE/candidate"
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

PHASE="ejecución del candidato corregido en RAM"
timeout 30 "$MP" connect "$PORT" resume exec "globals().pop('_oled_commands', None); globals().pop('OLEDCommands', None); import gc; gc.collect()"
timeout 30 "$MP" connect "$PORT" resume run --no-follow "$SAVE/candidate/main.py"
unlock_daemon
sleep 3
/usr/local/sbin/rp2040-fan-control-webui start
SERVICE_STOPPED=0
"$PY" "$KIT/tools/wait_for_storage.py" --wait "$SAVE/disks-before.json" --timeout 120 --report "$SAVE/storage-ram.json"

PHASE="confirmar capacidad y dejar preparada la prueba visual"
"$PY" - <<'PY'
import json,time
from pathlib import Path
p=Path('/var/run/rp2040-fan-control/status.json');deadline=time.monotonic()+90
while time.monotonic()<deadline:
    try:
        s=json.loads(p.read_text());o=s.get('oled',{})
        if (0<=time.time()-s['timestamp']<=10
                and s['serial'].get('connected') is True and s['serial'].get('fail_safe') is False
                and o.get('firmware')=='0.1.0-oled-controls-rc1'
                and o.get('supported') is True and o.get('fresh') is True
                and o.get('available') is True and o.get('stage')=='ready'):
            print('Capacidad de órdenes compatible con RC4 confirmada.')
            print('OLED:',{k:v for k,v in o.items() if k!='session'})
            print('Ventiladores:',s.get('fans'))
            break
    except (OSError,ValueError,TypeError,KeyError):pass
    time.sleep(2)
else:raise SystemExit('Capacidad no confirmada; mantener array detenido y conservar salida.')
PY
/usr/local/sbin/rp2040-fan-control status
grep -E '^mdState=' /var/local/emhttp/var.ini
echo "Candidato de corrección ejecutado en RAM. Registros: $SAVE"
echo "No se escribió main.py; la corrección se pierde al reiniciar la placa."
echo "Mantén el array detenido y prueba Apagar/Encender/Recuperar en la WebUI."
