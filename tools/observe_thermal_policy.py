#!/usr/bin/env python3
"""Passive comparison with v0.8.2; only reads Unraid/plugin cached files."""

import argparse
from collections import Counter, defaultdict
import configparser
import csv
from datetime import datetime
import json
from math import isfinite
import os
from pathlib import Path
import re
import tempfile
import time

if __package__:
    from .thermal_policy import DiskObservation, PowerObservation, assess_disk
else:
    from thermal_policy import DiskObservation, PowerObservation, assess_disk

BASE = Path('/boot/config/plugins/rp2040-fan-control')
RUNTIME = Path('/var/run/rp2040-fan-control')
ARRAY = Path('/var/local/emhttp/var.ini')
CACHES = tuple(Path('/usr/local/emhttp/state') / name for name in ('disks.ini', 'devs.ini'))
FANS = ('fan1', 'fan2')
VERSION = '0.8.2'


def clean(value):
    return value.strip().strip('"').strip("'").strip()


def normalize_model(value):
    return re.sub(r'[\s_]+', '_', value.strip())


def read_cache(path, now):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        with path.open(encoding='utf-8', errors='replace') as stream:
            before = os.fstat(stream.fileno())
            parser.read_file(stream)
            after = os.fstat(stream.fileno())
        if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
            return []
    except (OSError, configparser.Error):
        return []
    age = now - after.st_mtime
    return [(path.name, age, {key: clean(value) for key, value in parser[section].items()})
            for section in parser.sections()]


def matches_identity(entry, identity):
    model, serial = identity
    # Prefer the exact model and serial pair; never identify by /dev/sdX.
    if entry.get('model') and entry.get('serial'):
        return (normalize_model(entry['model']) == normalize_model(model)
                and entry['serial'] == serial)
    for key in ('id', 'diskid'):
        value = entry.get(key, '')
        suffix = '_' + serial
        if value.endswith(suffix) and normalize_model(value[:-len(suffix)]) == normalize_model(model):
            return True
    return False


def cache_power(entry):
    value = entry.get('temp', '').strip()
    temperature = None
    if re.fullmatch(r'-?\d+', value):
        parsed = int(value)
        if -20 <= parsed <= 100 and parsed != 0:
            temperature = parsed
    flag = entry.get('spundown', '').lower()
    standby = flag in ('1', 'yes', 'true') or value == '*'
    active = flag in ('0', 'no', 'false') or temperature is not None
    if standby and active:
        return 'UNKNOWN', temperature
    return ('STBY' if standby else 'ACTIVE' if active else 'UNKNOWN'), temperature


def cache_evidence(rows, identity):
    matches = [(name, age, *cache_power(entry)) for name, age, entry in rows
               if matches_identity(entry, identity)]
    if not matches:
        return 'UNKNOWN', None, None, 'sin coincidencia'
    # Multiple cache records can disagree; preserve uncertainty in that case.
    states = {(power, temp) for _, _, power, temp in matches}
    if len(states) != 1:
        return 'UNKNOWN', None, None, 'cachés discrepantes'
    name, age, power, temp = min(matches, key=lambda match: abs(match[1]))
    return power, temp, age, name


def warning_for(warnings, identity):
    label = '%s (%s)' % identity
    absent = 'HDD configurado ausente: ' + label
    no_temp = 'HDD sin temperatura SMART válida: ' + label
    if absent in warnings:
        return 'AUSENTE'
    if no_temp in warnings:
        return 'SIN_SMART'
    return 'SIN_AVISO'


def classify(warning, power, cache_age, now):
    if warning == 'AUSENTE':
        return assess_disk(DiskObservation(False), now).state, 'absent'
    if warning == 'SIN_AVISO':
        return 'lectura aceptada por daemon; edad individual desconocida', 'no evaluable'
    # The current status proves a missing SMART reading, but contains no
    # per-disk acquisition timestamp. Cache mtime cannot confirm power age.
    conservative = assess_disk(DiskObservation(True), now).state
    if power in ('STBY', 'ACTIVE') and cache_age is not None and 0 <= cache_age < 30:
        conditional = assess_disk(DiskObservation(True, power=PowerObservation(power, now)), now).state
        return conservative, conditional
    return conservative, 'no evaluable'


def array_started():
    return [line for line in ARRAY.read_text().splitlines() if line.startswith('mdState=')] == ['mdState="STARTED"']


def read_status():
    data = json.loads((RUNTIME / 'status.json').read_text())
    if data.get('schema_version') != 1:
        raise ValueError('esquema de estado desconocido')
    daemon = data['daemon']
    if daemon['state'] != 'running' or daemon['version'] != VERSION:
        raise RuntimeError('el daemon v0.8.2 ya no está en marcha')
    if not isinstance(data.get('history_session'), str) or not data['history_session']:
        raise RuntimeError('sesión del histórico no disponible')
    age = time.time() - data['timestamp']
    if not isfinite(age) or not 0 <= age <= 10:
        raise ValueError('estado caducado o futuro')
    for fan in FANS:
        if not isinstance(data['source_warnings'][fan], list):
            raise ValueError('avisos no disponibles')
        metrics = data['fans'][fan]
        if any(type(metrics[key]) not in (int, float) or not 0 <= metrics[key] <= 100
               for key in ('command_percent', 'target_percent')):
            raise ValueError('PWM del estado no válido')
    return data, age


def history(session):
    data = json.loads((RUNTIME / 'history.json').read_text())
    if (data.get('schema_version') != 1 or data.get('session') != session
            or data.get('interval_seconds') != 30 or not data.get('samples')):
        raise RuntimeError('histórico sin muestras de la sesión esperada')
    samples = data['samples']
    if len(samples) > 2880:
        raise RuntimeError('histórico supera el límite esperado')
    return len(samples), samples[-1][0]


def read_config(raw):
    config = json.loads(raw)
    if config.get('schema_version') != 1 or set(config['fans']) != set(FANS):
        raise ValueError('configuración desconocida')
    result = {}
    identities = set()
    for fan in FANS:
        entry = config['fans'][fan]
        if not isinstance(entry['use_cpu'], bool):
            raise ValueError('selección CPU desconocida')
        disks = [(d['model'], d['serial']) for d in entry['disks']]
        if len(set(disks)) != len(disks) or identities.intersection(disks):
            raise ValueError('identidades duplicadas')
        identities.update(disks)
        result[fan] = (disks, entry['use_cpu'])
    return result


def display(value):
    return '—' if value is None else str(value)


def observe(minutes, interval):
    if not array_started():
        raise RuntimeError('el array debe estar iniciado para esta observación')
    config_path = BASE / 'config.json'
    raw_config = config_path.read_bytes()
    groups = read_config(raw_config)
    for attempt in range(15):
        try:
            initial, _ = read_status()
            break
        except (OSError, ValueError, KeyError, TypeError):
            if attempt == 14:
                raise
            time.sleep(2)
    pid, session = initial['daemon']['pid'], initial['history_session']
    first_history = history(session)
    labels = {(fan, identity): fan.upper() + ' HDD' + str(index + 1) + ' ' + identity[0]
              for fan, (disks, _) in groups.items() for index, identity in enumerate(disks)}
    counters = defaultdict(Counter)
    ranges = defaultdict(list)
    previous = {}
    serial_counts = Counter()
    mode_counts = Counter()
    samples = skipped = 0
    outcome = 'completada'
    deadline = time.monotonic() + minutes * 60
    print(f'Daemon {VERSION} | PID {pid} | array iniciado | histórico {first_history[0]} muestras')
    print('La clasificación condicional usa la caché como hipótesis; la edad individual SMART y de energía no está disponible.')
    print(f'Observación de {minutes:g} min, intervalo {interval:g} s. Ctrl+C termina y resume las tomas.')
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='', prefix='thermal-policy-', suffix='.csv', dir='/run', delete=False) as report:
        print(f'CSV privado en RAM: {report.name}')
        writer = csv.writer(report)
        writer.writerow(['hora', 'fuente', 'cache', 'edad_archivo_s', 'energia_cache', 'temperatura_cache', 'aviso_actual', 'politica_conservadora', 'politica_si_estado_confirmado', 'temperatura_grupo', 'pwm', 'objetivo', 'serie', 'fail_safe', 'modo', 'edad_estado_s'])
        try:
            while time.monotonic() < deadline:
                tick = time.monotonic()
                if not array_started():
                    outcome = 'interrumpida: array dejó de estar iniciado'
                    break
                try:
                    status, status_age = read_status()
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    skipped += 1
                    if skipped == 1:
                        print(f'Toma omitida: {exc}')
                else:
                    if status['daemon']['pid'] != pid or status['history_session'] != session:
                        outcome = 'interrumpida: cambió el daemon o la sesión del histórico'
                        break
                    samples += 1
                    wall = time.time()
                    rows = [record for path in CACHES for record in read_cache(path, wall)]
                    serial = status['serial']['state']
                    fail_safe = status['serial'].get('fail_safe')
                    mode = status.get('mode', 'UNKNOWN')
                    serial_counts[(serial, fail_safe)] += 1
                    mode_counts[mode] += 1
                    hour = datetime.now().astimezone().isoformat(timespec='seconds')
                    for fan, (disks, cpu) in groups.items():
                        fan_status = status['fans'][fan]
                        group_temp = fan_status['temperature_c']
                        pwm = fan_status['command_percent']
                        target = fan_status['target_percent']
                        for identity in disks:
                            label = labels[fan, identity]
                            warning = warning_for(status['source_warnings'][fan], identity)
                            power, temp, cache_age, source = cache_evidence(rows, identity)
                            conservative, conditional = classify(warning, power, cache_age, tick)
                            count = counters[label]
                            count['total'] += 1
                            count[warning] += 1
                            if warning == 'SIN_SMART':
                                count['sin_smart_' + power] += 1
                                count['hipotesis_' + conditional] += 1
                                if (power == 'STBY' and serial == 'CONNECTED' and fail_safe is False and group_temp is not None
                                        and isinstance(pwm, (int, float))):
                                    ranges[label].append((group_temp, pwm, target))
                            state = (warning, power, conditional, group_temp, pwm, target, serial, fail_safe, mode)
                            if previous.get(label) != state:
                                print(f'{hour} | {label} | caché {power} {display(temp)} °C | {warning} | si se confirma: {conditional} | {fan.upper()} {display(group_temp)} °C PWM {pwm}% objetivo {target}% | {serial} | {mode}')
                                previous[label] = state
                            writer.writerow([hour, label, source, '' if cache_age is None else round(cache_age, 1), power, temp, warning, conservative, conditional, group_temp, pwm, target, serial, fail_safe, mode, round(status_age, 1)])
                        if cpu:
                            count = counters[fan.upper() + ' CPU']
                            count['total'] += 1
                            count['sin_lectura' if status['cpu_temperature_c'] is None else 'lectura_reportada'] += 1
                    report.flush()
                time.sleep(max(0, min(interval - (time.monotonic() - tick), deadline - time.monotonic())))
        except KeyboardInterrupt:
            outcome = 'terminada por el usuario'
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            outcome = f'interrumpida: {exc}'
    print('\n=== RESUMEN ===')
    print(f'Observación {outcome} | tomas recientes {samples} | omitidas {skipped}')
    print('Serie y fail-safe:', dict(serial_counts), '| modos:', dict(mode_counts))
    for label, count in counters.items():
        if label.endswith(' CPU'):
            print(f'{label} | lecturas reportadas {count["lectura_reportada"]}/{count["total"]}')
            continue
        print(f'{label} | tomas {count["total"]} | sin aviso {count["SIN_AVISO"]} | ausente {count["AUSENTE"]} | sin SMART {count["SIN_SMART"]} (reposo caché {count["sin_smart_STBY"]}, actividad caché {count["sin_smart_ACTIVE"]}, desconocido {count["sin_smart_UNKNOWN"]}) | reposo hipotético con caché reciente {count["hipotesis_standby"]}')
        if ranges[label]:
            cols = list(zip(*ranges[label]))
            print('  Durante reposo y aviso, con grupo válido y serie conectada: '
                  + ' | '.join(f'{name} {min(values):g}–{max(values):g}' for name, values in zip(('T °C', 'PWM %', 'objetivo %'), cols)))
    try:
        final, _ = read_status()
        last_history = history(session)
        same = final['daemon']['pid'] == pid and final['history_session'] == session
        print(f'Histórico: {first_history[0]} → {last_history[0]} muestras | misma sesión y PID: {same} | avance de la última muestra: {last_history[1] - first_history[1]} s')
        print(f'Configuración conservada: {config_path.read_bytes() == raw_config} | array iniciado: {array_started()}')
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f'Continuidad final no confirmada: {exc}')
    print(f'CSV: {report.name}')
    print('La adquisición individual y su caducidad requieren una etapa posterior; los PWM mostrados son los de v0.8.2.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--minutes', type=float, default=120)
    parser.add_argument('--interval', type=float, default=5)
    args = parser.parse_args()
    if not (1 <= args.minutes <= 1440 and 5 <= args.interval <= 60):
        parser.error('duración 1–1440 min e intervalo 5–60 s')
    try:
        observe(args.minutes, args.interval)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        raise SystemExit(f'Observación no iniciada: {exc}') from exc


if __name__ == '__main__':
    main()
