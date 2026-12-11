# Firmware RP2040 de referencia

Actualizado: 2026-11-27.

`main.py` conserva sin cambios los bytes del readback recuperado y verificado
durante la revisión inicial. Su huella pública es:

`1ad0cf8ef9a6b996bdc1c07c799d9c9c72f7aff159b1f933c3cb6ffd8a3e314f`

Tamaño: 18936 bytes. La preparación del siguiente candidato no modifica este archivo.

## Qué acredita esta referencia

La copia histórica se mantiene verificable, pero **no coincide con el programa
actual leído de la placa el 2026-11-27**. Esa lectura contiene 27650 bytes y supera
la declaración inicial de continuidad. Se verificaron los 13 archivos copiados
fuera del equipo y se identificó MicroPython 1.29.0, compilación RPI_PICO.
El programa real no se publica automáticamente ni sustituye esta referencia.
Véase la [comparación y evidencia](../../docs/FIRMWARE-READBACK-REVIEW.md).

Este archivo es una referencia de código fuente, no un UF2 ni una copia completa de
la memoria flash o del sistema de archivos del RP2040.

[reference-manifest.json](reference-manifest.json) registra el hash, los pines, el
protocolo y el estado de las verificaciones pendientes. No contiene identificadores
de los equipos ni hashes privados de la lectura actual.

## Preparación y recuperación

El contrato y las condiciones para obtener una copia actual y recuperarla están en
[FIRMWARE-PREPARATION.md](../../docs/FIRMWARE-PREPARATION.md).
El inventario de archivos del host puede hacerse con
[locate_firmware_backups.py](../../tools/locate_firmware_backups.py), sin abrir
puertos serie ni ejecutar comandos en el microcontrolador.

El RP2040 participa también en el encendido SATA. El acceso al REPL, los reinicios
y BOOTSEL deben planificarse con el estado de los discos y la refrigeración
controlados. El botón de la OLED no se presupone equivalente a BOOTSEL.

El plugin RC3 no instala este archivo ni modifica el firmware. Un candidato de
firmware se generará y validará por separado.
