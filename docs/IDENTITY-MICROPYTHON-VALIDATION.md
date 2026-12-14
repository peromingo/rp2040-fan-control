# Identidad: validación aislada en MicroPython

Fecha: 2026-12-03. Candidato: 0.1.0-identity-rc1, sin cambios de código del addon.
**18 comprobaciones pasaron en MicroPython 1.29.0, puerto Unix, macOS.**
No se accedió a la placa, no se abrió serie y no se ejecutó el main.py privado.

## Intérprete y reproducción

Se descargó el [código oficial](https://github.com/micropython/micropython/tree/v1.29.0)
del tag v1.29.0, commit `0fd6c573ea815774668bbb16b8e197c8822368b2`, y se
compiló en un directorio temporal conforme al
[procedimiento del puerto Unix](https://github.com/micropython/micropython/blob/v1.29.0/ports/unix/README.md).
Se desactivaron FFI, SSL, btree y módulos congelados para evitar dependencias
externas innecesarias. El código upstream no se modificó ni se incorporó al repo.
No se distribuye el ejecutable construido.

```sh
make -j2 -C RUTA_MICROPYTHON/ports/unix VARIANT=standard \
  MICROPY_PY_FFI=0 MICROPY_PY_SSL=0 MICROPY_PY_BTREE=0 FROZEN_MANIFEST=
python3 tools/validate_identity_micropython.py \
  --micropython RUTA_MICROPYTHON/ports/unix/build-standard/micropython
```

El [validador](../tools/validate_identity_micropython.py) comprueba el checksum del
addon y concatena solo ese módulo público con
[las comprobaciones](../tests/micropython/identity_checks.py) en un archivo temporal.
Exige implementación MicroPython 1.29.0 y plataforma Unix: no se ofrece como prueba
a ejecutar en RP2040. Plazo del subproceso: 20 segundos. La CI repite el mismo
build fijado y el validador en Linux, en un trabajo independiente.

## Resultado y límites

Se comprobaron consulta exacta, silencio inicial, versión/capacidad de la respuesta,
límite de frecuencia, rollover con ticks_diff real, consulta de salida sin espera,
escritura parcial, errores de poll/write, hangup y desactivación de la ampliación.
Los errores y el stream ocupado se inyectaron mediante objetos simulados ejecutados
por MicroPython; no fueron fallos eléctricos. Además se recibió una respuesta real
con sys.stdout, select.poll(0)/POLLOUT y stream.write del puerto Unix.

Esto valida sintaxis y comportamiento del addon bajo ese intérprete y el sondeo
de stdout Unix. **No valida sys.stdout USB CDC de RPI_PICO, sus tiempos, el receptor
completo, GPIO, PWM, OLED, botones, SATA ni el main.py completo generado.** La
respuesta no es ACK de una orden térmica y no mide RPM. Una llamada nativa de
escritura todavía puede bloquear; no se garantiza un tiempo máximo en placa.

Siguiente gate: usar la [espera de almacenamiento](STORAGE-READINESS.md) en una
sesión de mantenimiento validada y preparar una prueba controlada del candidato
en la placa, con recuperación ya comprobada, array detenido y refrigeración
externa. No hay comandos de instalación en este registro y el N100 sigue con
su firmware anterior.
