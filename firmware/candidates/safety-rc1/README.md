# Firmware 0.1.0-safety-rc1

Estado: **candidato de simulación; no aprobado para instalar en un equipo en servicio**.
Fecha: 2026-11-27. Este candidato es un archivo main.py independiente, no un UF2.
No incluye MicroPython ni está integrado en el PLG RC3. La referencia histórica
firmware/rp2040/main.py permanece sin cambios.

## Identidad

- Archivo: [main.py](main.py).
- SHA-256: `ad1cf59438d1e98bc060227a7d4f0d001156c3ac1f0c6399e83df128665d5a5c`.
- [Checksum](main.py.sha256) y [manifiesto](manifest.json).
- Referencia original: SHA-256 `1ad0cf8ef9a6b996bdc1c07c799d9c9c72f7aff159b1f933c3cb6ffd8a3e314f`.

## Cambios implementados

- Conserva GPIO14/24, niveles y esperas de la secuencia SATA de arranque en frío.
  Esa secuencia se ejecuta una vez al iniciar; un fallo no llama a machine.reset,
  BOOTSEL ni vuelve a ejecutar la secuencia SATA.
- Inicializa ambos PWM de GPIO13/19 a la orden de 100 %, a 25 kHz, después de SATA
  y antes de inicializar/resetear la OLED. La referencia arrancaba al 40 %.
  No garantiza niveles eléctricos durante reset, BOOTSEL o antes de inicializar PWM.
- Valida una trama completa antes de aplicar porcentajes, modo, páginas o renovar
  el watchdog. Admite las tramas normales generadas por RC3, sin añadir ACK.
- Limita cada línea a 1024 bytes y cada turno de recepción a 128 bytes/4 ms. Bytes
  no ASCII, controles u overflow descartan la línea hasta CR/LF y permiten resincronizar.
  El límite temporal no interrumpe una llamada de controlador que se quede bloqueada.
- Mantiene el límite aplicado de 10–100 %: una entrada 0 sigue significando 10 %,
  como en la referencia. Se rechazan porcentajes fuera de 0–100 y campos malformados.
- Una vez aceptada la primera trama, exige otra válida en 10 s. No amplía ese plazo
  con la gracia inicial. Sin tramas, mantiene orden de máximo desde la inicialización
  y pasa de WAITING a FAIL-SAFE a los 15 s. Son estados internos, no telemetría nueva.
- Aísla fallos de inicialización/renderizado OLED: desactiva el display y continúa
  la ventilación y su watchdog. El fallo de pantalla queda latched hasta reiniciar.
- Conserva botón corto/doble/largo, ocho páginas, modos, alertas y autoscroll.
  Reserva 14 caracteres del título normal para evitar invadir el indicador de modo.
  Las alertas repetidas conservan el estado de pantalla anterior a la primera alerta.
- Ante un fallo propagado, salida normal, KeyboardInterrupt o SystemExit, el finally
  intenta ordenar el máximo en cada PWM inicializado por separado. Los objetos PWM
  quedan referenciados globalmente para el modo de mantenimiento. Un error eléctrico
  o de escritura puede impedir establecer la salida: el software no lo garantiza.

## Recuperación y límites abiertos

No se arma ningún watchdog de hardware. Una llamada que no devuelve control o un
bloqueo completo sigue sin esa protección: primero hay que validar el efecto del
reset del RP2040 sobre SATA y completar la vía de recuperación.

Un error fatal propaga la excepción después del intento de salida segura; puede
terminar en REPL y requiere mantenimiento. No reinicia automáticamente el programa.
Sin ACK, el daemon puede seguir informando escrituras serie completadas aunque el
firmware ya no esté procesando órdenes. Los porcentajes no son RPM medidas.

Se ha identificado MicroPython 1.29.0 en la placa, pero este candidato no se ha
ejecutado en ese intérprete. Siguen sin comprobarse consumo de memoria, latencias
reales, niveles eléctricos, fallos de bus bloqueantes ni comportamiento
físico de ventiladores/SATA. La validación es CPython con periféricos simulados,
no ejecución en un intérprete MicroPython ni en una placa.

## Pruebas reproducibles sin hardware

Desde la raíz del repositorio:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src/unraid \
  python3 -m unittest discover -s tests -p test_firmware_safety_candidate.py -v
```

32 pruebas, con subcasos: constructor real de paquetes RC3, corrupción y overflow,
tramas incompletas, watchdog y rollover, presupuestos de recepción, OLED ausente o
averiada, botón, modos, alertas, errores PWM/USB y salida segura sin reiniciar SATA.
La CI también comprueba los hashes del candidato y de la referencia.

## Antes de cualquier prueba física

Completar [FIRMWARE-PREPARATION.md](../../../docs/FIRMWARE-PREPARATION.md): respaldo,
versión/runtime, recuperación y mantenimiento de almacenamiento/refrigeración.
Ejecutar main.py desde RAM también ejecutaría la secuencia SATA; no es una prueba
inocua en un controlador activo. No se ofrecen aquí comandos de instalación o reset.
Los pasos 5–7 del [seguimiento](../../../docs/ROADMAP.md) conservan sus límites.

## Lectura posterior del programa real

El readback del 2026-11-27 difiere de la referencia usada para diseñar este
candidato y ya incorpora parte de las mejoras. Debe completarse el contraste de
compatibilidad antes de instalarlo; las 32 simulaciones no prueban equivalencia
con esa base. Véase [FIRMWARE-READBACK-REVIEW.md](../../../docs/FIRMWARE-READBACK-REVIEW.md).

La decisión de formatos se resuelve en el candidato posterior
[safety-rc2](../safety-rc2/README.md), conservando este código para comparación.
