# Firmware 0.1.0-safety-rc2

Estado: **candidato de simulación; no aprobado para instalar en la placa**.
Fecha: 2026-11-27. Es main.py independiente, no UF2. No se incluye en el PLG RC3.
MicroPython 1.29.0 / RPI_PICO se ha identificado en el equipo, pero este candidato
no se ha ejecutado en ese intérprete ni en hardware.

## Identidad y alcance

- [main.py](main.py), SHA-256: `1ff121ded7efa8ef97d18bb26a3067a501b3ea89643cad3c4d42752aca28eadd`.
- [Checksum](main.py.sha256) y [manifiesto](manifest.json).
- Parte del candidato [safety-rc1](../safety-rc1/README.md), cuyo código se conserva.
- La [referencia histórica](../../rp2040/README.md) también conserva sus bytes.
- La base real fue contrastada mediante [lectura y revisión estática](../../../docs/FIRMWARE-READBACK-REVIEW.md).
  El programa privado leído no se publica automáticamente ni se sustituye.

Este cambio resuelve la política de tramas del candidato, no una equivalencia
completa de comportamiento con el programa instalado. Mantiene las protecciones
y los cambios deliberados de arranque/watchdog de safety-rc1.

## Contrato de entrada

| Elemento | Política de safety-rc2 |
| --- | --- |
| Trama normal | Exactamente ocho páginas, cada una con tres campos de hasta 16 caracteres; campos de página vacíos permitidos. |
| Modo | Exactamente un sufijo !MODE con AUTO, SILENT o TURBO después de las páginas y de la alerta opcional. Obligatorio en la trama normal. |
| Alerta | Opcional; una sola !ALERT con exactamente tres campos no vacíos de hasta 16 caracteres, antes del modo. |
| Arranque | Única excepción sin modo: cuerpo exacto de cuatro páginas emitido por RC3 y FAN1/FAN2 al 100 %. Se admite repetición al reconectar el host; no cambia el modo aplicado. |
| Porcentajes | Dos valores decimales ASCII de uno a tres dígitos, 0–100. Sin signo ni espacios; ceros iniciales permitidos. Aplicación mínima de 10 %, como antes. |
| Entrada | ASCII imprimible; CR/LF terminan la línea. Controles, no ASCII y exceso descartan hasta el siguiente terminador. |
| Límite | 512 bytes por línea, 64 bytes o 4 ms por turno. El presupuesto temporal no interrumpe llamadas nativas bloqueadas. |
| Rechazo | Sin modificar PWM, páginas, modo, alerta ni instante de última trama válida. El watchdog continúa supervisando. |

No se aceptan órdenes solo @fan1,fan2 ni páginas/modo opcionales como en safety-rc1.
Los campos largos se rechazan en vez de truncarse. El límite de 512 y el presupuesto
de 64 bytes coinciden con los observados en el programa actual; se conserva además
el presupuesto temporal del candidato. Las pruebas incluyen las tramas del
constructor real de RC3 y su literal de arranque, sin modificar el host.

El programa actual usaba conversión int para porcentajes. La exigencia de tokens
ASCII sin signo/espacios es una restricción deliberada del candidato, compatible
con el emisor RC3; no se afirma identidad para toda entrada tolerada por el actual.
El rechazo de controles también es deliberadamente más estricto.

## Protecciones conservadas y límites

Se conservan el arranque PWM al 100 % después de SATA y antes de OLED, validación
antes de aplicar, aislamiento de fallos OLED, salida segura en finally y temporizador
de 10 s desde una trama válida sin ampliar el plazo con la gracia de arranque.
También se conservan los GPIO y esperas SATA, botón, modos y alertas del candidato
anterior. El presupuesto y el parser son los únicos cambios de control en RC2.

No hay WDT de hardware, ACK ni reinicio automático. Una orden PWM no mide RPM.
Se intenta el máximo en cada canal inicializado; un error eléctrico/de escritura
puede impedirlo. No hay garantía antes de inicializar PWM, durante reset/BOOTSEL
ni ante un bloqueo total o una llamada que no devuelve control.

La reejecución del programa previo durante mantenimiento no prueba este candidato,
una restauración escrita, arranque en frío ni recuperación BOOTSEL. Esos ensayos,
la imagen de recuperación, los efectos eléctricos sobre SATA, memoria y tiempos
reales continúan pendientes. No se ofrecen comandos de instalación.

## Pruebas sin placa

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src/unraid \
  python3 -m unittest discover -s tests -p 'test_firmware_safety*.py' -v
```

59 pruebas simuladas: 32 del candidato anterior y 27 específicas de RC2. Estas
últimas cubren tramas reales de RC3, formato máximo de pantalla, órdenes y alertas
inválidas, rechazo sin cambios, expiración con tráfico inválido, fragmentación,
resincronización, límites RX, rollover, fallos OLED/PWM/USB, botón y salida fatal
sin repetir SATA ni armar WDT. El código del dispositivo no se usa como fixture.

Seguir [preparación y recuperación](../../../docs/FIRMWARE-PREPARATION.md) y el
[orden de trabajo](../../../docs/ROADMAP.md) antes de cualquier ensayo físico.

El intento de preparación del 2026-12-01 dejó temporalmente discos ausentes en
BOOTSEL y recuperó su detección al volver al programa existente. Ese caso no
califica los efectos de un reset breve por WDT: la protección de SATA sigue
pendiente y el candidato no lo arma. La [incidencia y procedimiento revisado](../../../docs/FIRMWARE-RESTORE-PROCEDURE.md)
no instalaron este candidato ni completaron restauración escrita.
