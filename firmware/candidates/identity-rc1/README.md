# Candidato 0.1.0-identity-rc1

Estado: **addon validado en MicroPython Unix; no instalado ni aprobado para la placa**.
Fecha: 2026-12-03. Incremento de identidad sobre la copia real, independiente de
safety-rc1/rc2 y del PLG RC3. No modifica canales de actualización ni releases.

## Qué añade

Una consulta de línea completa `?IDENTITY`, terminada por CR o LF, puede responder:

```text
!IDENTITY|rp2040-fan-control|fw=0.1.0-identity-rc1|proto=1|mp=1.29.0|caps=identity
```

La versión mp se obtiene del intérprete que ejecute el candidato; no se fija a
1.29.0. fw identifica esta ampliación, no la referencia histórica ni la versión
del PLG. No se divulgan ID de flash, serie USB, discos o datos del host. No hay
respuesta espontánea al arrancar. La capacidad identity no implica ACK: la
respuesta no confirma órdenes PWM ni mide RPM. No hay un número de serie único
ni identificación de revisión física en esta primera consulta.

Solo se consume la consulta exacta. Las tramas antiguas conservan su recorrido;
la consulta no actualiza la última trama válida, PWM, modos, páginas o watchdog.
Se limita a un intento por segundo con ticks_diff, sin cola de respuestas ni
reintentos en el mismo turno. Solo se intenta escribir tras POLLOUT y poll(0);
si la salida no está lista, se omite la respuesta. Un error o escritura parcial
deshabilita la identidad para esa ejecución sin cerrar stdout ni propagar el error
al control. Un host futuro tendrá que gestionar respuestas ausentes o incompletas.

Se usa la semántica documentada de [select de MicroPython 1.29.0](https://docs.micropython.org/en/v1.29.0/library/select.html).
La compatibilidad concreta de sys.stdout con POLLOUT sigue pendiente en la placa.
Si no se puede registrar, la consulta queda desactivada. Un poll de salida lista
no garantiza que una escritura nativa no pueda bloquearse: no se ofrece una cota
estricta de tiempo ni protección ante bloqueo total.

El [gestor serie de RC3](../../../src/unraid/fan_control/serial_manager.py) solo
interpreta las líneas !MODE conocidas y descarta otras líneas completas. RC3 no
solicita esta identidad ni la muestra. **No se debe abrir un segundo cliente del
puerto mientras el daemon lo usa.** La consulta real tendrá una sesión posterior
de mantenimiento o integración explícita con el propietario del puerto.

## Preparación conservando el programa actual

No se publica un main.py basado en el readback privado. El módulo público
[identity.py](identity.py), su [checksum](identity.py.sha256) y el
[preparador offline](../../../tools/prepare_identity_candidate.py) permiten generar
un candidato local en un directorio nuevo fuera del repositorio:

```text
python3 tools/prepare_identity_candidate.py \
  --input COPIA_PRIVADA_MAIN_PY \
  --expected-sha256 HASH_LOCAL_VERIFICADO \
  --output DIRECTORIO_PRIVADO_NUEVO_FUERA_DEL_REPOSITORIO
```

El preparador exige checksum, importaciones y disposición de receptor esperadas
(512 caracteres, 64 bytes por ciclo y punto de validación único). Añade solo la
clase de identidad, su instancia junto al receptor y la interceptación de la
consulta antes de validar tramas. Al retirar esas tres adiciones debe recuperar
el AST completo de la base; cualquier discrepancia cancela la preparación.
No se interpretan ni ejecutan los archivos de entrada. Una segunda aplicación del
parche se rechaza; la entrada no se modifica. La salida nueva tiene permisos
0700 y main.py/manifest.json, 0600. Ese manifiesto contiene hashes privados:
**no subir al repositorio ni distribuir la salida privada automáticamente**.

Se preparó offline sobre la copia real recuperada y restaurada, con conservación
del AST verificada. No se ha ejecutado ese programa, enviado consultas al N100,
detenido servicios ni escrito firmware durante esta preparación. La secuencia
SATA, PWM inicial, OLED, botones, modos y watchdog quedan como en la base original;
no se importan los cambios de safety-rc2 ni se habilita WDT de hardware.

## Pruebas y próximos pasos

21 pruebas nuevas con streams, reloj, poll y receptor artificial. Cubren consulta
exacta, versión, respuesta acotada, límite de frecuencia, rollover, salida ocupada,
registro/poll/escritura fallidos, escritura parcial, ausencia de GPIO/reset,
conservación de tramas y temporizador de control, checksum, aplicación repetida,
disposición rechazada y preparación privada sin ejecución. El readback real no
se publica ni se utiliza como fixture de ejecución.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src/unraid \
  python3 -m unittest discover -s tests -p test_firmware_identity_candidate.py -v
```

El addon pasó [18 comprobaciones en MicroPython 1.29.0 Unix](../../../docs/IDENTITY-MICROPYTHON-VALIDATION.md),
incluido POLLOUT real de stdout Unix. No se ejecutó el main.py privado completo.

Pendientes: comprobar POLLOUT de USB CDC y tiempos en RPI_PICO, contrastar
entrada fragmentada/CRLF en el receptor real y realizar una instalación controlada
con copia externa, array detenido y refrigeración independiente. Después comprobar
consulta, control anterior, ambos ventiladores, OLED y botón. ACK y presentación
de identidad en el daemon/WebUI son incrementos posteriores. La restauración de
la misma copia ya está [verificada](../../../docs/FIRMWARE-RECOVERY-VALIDATION.md);
no califica este candidato ni permite reiniciar el RP2040 con el array activo.
