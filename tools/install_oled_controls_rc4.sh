#!/bin/bash
# Explicit stopped-array installation of the pinned OLED controls firmware/RC4.
# Private application checksums and hardware identity are supplied by the operator.
set +e
(
set -eu
umask 077
INSTALL_OPT=0; EXPECT_HOST=""; PORT=""; PREVIOUS_INSTALL=""; OLD_SHA=""; NEW_SHA=""
usage() { echo "Uso: bash $0 --install --host HOST --port BY_ID --previous-install DIRECTORIO --expected-base-sha256 HASH --expected-candidate-sha256 HASH"; }
while [ "$#" -gt 0 ]; do
    case "$1" in
        --install) INSTALL_OPT=1; shift ;;
        --host|--port|--previous-install|--expected-base-sha256|--expected-candidate-sha256)
            [ "$#" -ge 2 ] || { usage; exit 2; }
            case "$1" in
                --host) EXPECT_HOST="$2" ;;
                --port) PORT="$2" ;;
                --previous-install) PREVIOUS_INSTALL="$2" ;;
                --expected-base-sha256) OLD_SHA="$2" ;;
                --expected-candidate-sha256) NEW_SHA="$2" ;;
            esac
            shift 2 ;;
        *) usage; exit 2 ;;
    esac
done
[ "$INSTALL_OPT" -eq 1 ] && [ -n "$EXPECT_HOST" ] && [ -n "$PORT" ] && [ -n "$PREVIOUS_INSTALL" ] || { usage; exit 2; }
[[ "$OLD_SHA" =~ ^[0-9a-f]{64}$ ]] && [[ "$NEW_SHA" =~ ^[0-9a-f]{64}$ ]] || { echo "Hashes privados no validos."; exit 2; }
case "$PORT" in /dev/serial/by-id/*) ;; *) echo "Se requiere puerto by-id explícito."; exit 2 ;; esac

BASE="/boot/config/plugins/rp2040-fan-control"
OLD="$PREVIOUS_INSTALL"
NAME="rp2040-fan-control-webui-integration-serial-v2-auditfix19.plg"
REG="/var/log/plugins/$NAME"
COMMIT="7a9a147b7f68f22a5696419fc2eb9610eb10299a"
URL="https://raw.githubusercontent.com/peromingo/rp2040-fan-control/$COMMIT"
VENV="/tmp/rp2040-oled-diag-venv"
PY="$VENV/bin/python"
MP="$VENV/bin/mpremote"
PLG_SHA="d7be2ff844394a7e0acd84a28fdc14967ae5ab1728e236e4ff6db13a5adc3b29"
PHASE="preparación"
SAVE=""
trap 'rc=$?; if [ "$rc" -ne 0 ]; then echo "ERROR en fase: $PHASE. Registros: $SAVE"; echo "Mantén el array detenido; no repitas el bloque ni pulses botones."; fi' EXIT

stopped() { grep -qx 'mdState="STOPPED"' /var/local/emhttp/var.ini; }
no_daemon() {
    if pgrep -f "$BASE/app/rp2040_fan_control_webui_dev.py" >/dev/null; then
        echo "El daemon sigue activo; se cancela."
        return 1
    else
        pgrep_result=$?
        [ "$pgrep_result" -eq 1 ]
    fi
}
stopped
test "$(hostname)" = "$EXPECT_HOST"
test -L "$REG"
test "$(/usr/local/sbin/plugin version "$REG")" = "0.8.0-source-rc3"
test -c "$PORT"
test -f "$BASE/config.json"
test -f "$OLD/disks-before.json"
echo "$OLD_SHA  $OLD/main-installed-readback.py" | sha256sum -c
command -v timeout
command -v flock
command -v pgrep
command -v php
command -v visudo

if [ ! -x "$MP" ]; then
    python3 -m venv "$VENV"
    "$PY" -m pip install --disable-pip-version-check mpremote==1.26.0 pyserial==3.5 platformdirs==4.3.7
fi
"$PY" - <<'PY'
from importlib.metadata import version
for name,wanted in [('mpremote','1.26.0'),('pyserial','3.5'),('platformdirs','4.3.7')]:
    if version(name)!=wanted:raise SystemExit('Versión aislada inesperada: '+name)
print('Herramientas aisladas verificadas.')
PY
if find "$BASE/backup" -name recovery-pending -print -quit | grep -q .; then
    echo "Existe recuperación pendiente; se cancela."
    exit 1
fi

SAVE="$(mktemp -d "$BASE/backup/install-rc4-$(date +%Y%m%d-%H%M%S).XXXXXX")"
KIT="$SAVE/kit"
mkdir -p "$KIT/tools" "$KIT/firmware/candidates/oled-controls-rc1" "$KIT/firmware/candidates/oled-recovery-rc1"
echo "Copia y registros: $SAVE"
cp -L "$REG" "$SAVE/previous.plg"
cp -a "$BASE/config.json" "$SAVE/config.json"
[ ! -f "$BASE/serial_port.conf" ] || cp -a "$BASE/serial_port.conf" "$SAVE/serial_port.conf"
cp "$OLD/disks-before.json" "$SAVE/disks-before.json"
cp "$OLD/main-installed-readback.py" "$SAVE/main-host-before.py"

"$PY" - "$URL" "$KIT" <<'PY'
import hashlib,subprocess,sys
from pathlib import Path
files={
 'tools/prepare_oled_controls_candidate.py':'602473916ce468a84ab4ac7bd49cdc3326e46f942311946c4ec6cebfdd6c2d56',
 'tools/wait_for_storage.py':'39bd61fc97d54996b633a95761ed1ec753b38bba2046c16189c9bb112d042e95',
 'firmware/candidates/oled-controls-rc1/oled_commands.py':'102c034a05e990950dd880d7b5a5bc0aee4e15b8622240827f5c0d6cc9f6476a',
 'firmware/candidates/oled-recovery-rc1/oled_recovery.py':'34b221ecf3c9dce9703879d15f3feb7b47502f887d7ec789bf33dce36a8122d9',
}
for rel,expected in files.items():
    p=Path(sys.argv[2])/rel
    subprocess.run(['wget','--no-hsts','--timeout=20','--tries=2','-q','-O',str(p),sys.argv[1]+'/'+rel],check=True,timeout=50)
    if hashlib.sha256(p.read_bytes()).hexdigest()!=expected:raise SystemExit('Checksum incorrecto: '+rel)
    print(rel+': OK',flush=True)
PY
wget --no-hsts --timeout=20 --tries=2 -O "$SAVE/$NAME" "$URL/plugin/candidates/source-rc4-oled-buttons/$NAME"
echo "$PLG_SHA  $SAVE/$NAME" | sha256sum -c
"$PY" "$KIT/tools/prepare_oled_controls_candidate.py" --input "$SAVE/main-host-before.py" --expected-sha256 "$OLD_SHA" --output "$SAVE/candidate"
echo "$NEW_SHA  $SAVE/candidate/main.py" | sha256sum -c
"$PY" "$KIT/tools/wait_for_storage.py" --wait "$SAVE/disks-before.json" --timeout 30

PHASE="instalar PLG RC4"
stopped
/usr/local/sbin/rp2040-fan-control-webui stop
test ! -e "$BASE/ENABLE"
no_daemon
/usr/local/sbin/plugin install "$SAVE/$NAME"
test "$(/usr/local/sbin/plugin version "$REG")" = "0.8.0-source-rc4-oled-buttons"
echo "$PLG_SHA  $REG" | sha256sum -c
cmp "$SAVE/config.json" "$BASE/config.json"
[ ! -f "$SAVE/serial_port.conf" ] || cmp "$SAVE/serial_port.conf" "$BASE/serial_port.conf"
php -l /usr/local/emhttp/plugins/rp2040-fan-control/pages/index.php
visudo -c
test ! -e "$BASE/ENABLE"

PHASE="guardar y sustituir main.py"
stopped
LOCK="/var/run/rp2040-fan-control/daemon.lock"
"$PY" - "$LOCK" <<'PY'
import os,stat,sys
s=os.lstat(sys.argv[1])
if not stat.S_ISREG(s.st_mode) or s.st_mode & 0o022 or s.st_uid!=0:
    raise SystemExit('Bloqueo de daemon inseguro.')
PY
exec 9<> "$LOCK"
flock -n 9
no_daemon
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
timeout 30 "$MP" connect "$PORT" resume run "$SAVE/safe-pwm.py"
timeout 30 "$MP" connect "$PORT" resume fs cp :/main.py "$SAVE/main-device-before.py"
echo "$OLD_SHA  $SAVE/main-device-before.py" | sha256sum -c
cmp "$SAVE/main-host-before.py" "$SAVE/main-device-before.py"
timeout 30 "$MP" connect "$PORT" resume exec "import os; assert 'main-oled-controls-rc1.pending.py' not in os.listdir('/'), 'Existe un candidato pendiente'"
timeout 30 "$MP" connect "$PORT" resume fs cp "$SAVE/candidate/main.py" :/main-oled-controls-rc1.pending.py
timeout 30 "$MP" connect "$PORT" resume fs cp :/main-oled-controls-rc1.pending.py "$SAVE/staged-readback.py"
echo "$NEW_SHA  $SAVE/staged-readback.py" | sha256sum -c
stopped
timeout 30 "$MP" connect "$PORT" resume exec "import os; os.rename('/main-oled-controls-rc1.pending.py','/main.py')"
timeout 30 "$MP" connect "$PORT" resume fs cp :/main.py "$SAVE/main-installed-readback.py"
echo "$NEW_SHA  $SAVE/main-installed-readback.py" | sha256sum -c

PHASE="reiniciar RP2040 y arrancar RC4"
RESET_RESULT=0
timeout 20 "$MP" connect "$PORT" resume exec --no-follow "import machine; machine.reset()" > "$SAVE/reset.log" 2>&1 || RESET_RESULT=$?
cat "$SAVE/reset.log"
echo "Código del comando de reinicio: $RESET_RESULT; no se repite."
sleep 5
"$PY" - "$PORT" <<'PY'
from pathlib import Path
import sys,time
p=Path(sys.argv[1]);deadline=time.monotonic()+90
while time.monotonic()<deadline:
    if p.is_char_device():print('Puerto serie recuperado.');break
    time.sleep(0.5)
else:raise SystemExit('Puerto no recuperado; mantener array detenido.')
PY
flock -u 9
exec 9>&-
/usr/local/sbin/rp2040-fan-control-webui start
"$PY" - "$SAVE" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]);b=json.loads((p/'disks-before.json').read_text())
b['daemon_version']='0.8.0-source-rc4-oled-buttons'
with (p/'disks-expected-rc4.json').open('x') as f:json.dump(b,f,indent=2)
PY
"$PY" "$KIT/tools/wait_for_storage.py" --wait "$SAVE/disks-expected-rc4.json" --timeout 120 --report "$SAVE/storage-after.json"

PHASE="confirmar capacidad OLED y estado reciente"
"$PY" - <<'PY'
import json,time
from pathlib import Path
p=Path('/var/run/rp2040-fan-control/status.json');deadline=time.monotonic()+90
while time.monotonic()<deadline:
    try:
        s=json.loads(p.read_text());o=s.get('oled',{});ser=s.get('serial',{})
        if (0<=time.time()-s['timestamp']<=10
            and s['daemon']['version']=='0.8.0-source-rc4-oled-buttons'
            and ser.get('connected') is True and ser.get('fail_safe') is False
            and o.get('firmware')=='0.1.0-oled-controls-rc1'
            and o.get('supported') is True and o.get('fresh') is True
            and o.get('available') is True and o.get('stage')=='ready'):
            print('Firmware OLED confirmado desde arranque persistente.')
            print('OLED:',{k:v for k,v in o.items() if k!='session'})
            print('Ventiladores:',s.get('fans'))
            break
    except (OSError,ValueError,KeyError,TypeError):pass
    time.sleep(2)
else:raise SystemExit('Capacidad OLED no confirmada. Mantén el array detenido y conserva la salida.')
PY
/usr/local/sbin/rp2040-fan-control status
grep -E '^mdState=' /var/local/emhttp/var.ini
if find "$BASE/backup" -name recovery-pending -print -quit | grep -q .; then
    echo "Existe recuperación pendiente; conservar salida."
    exit 1
fi
echo "Instalación completada. Copias y registros: $SAVE"
echo "Mantén el array detenido y prueba los botones desde la WebUI."
)
