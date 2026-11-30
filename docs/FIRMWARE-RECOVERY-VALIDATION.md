# Validación de acceso al cargador y copia de flash

Fecha de la prueba comunicada: **2026-11-30**. Alcance: entrada desde un intérprete
operativo, lectura de flash y retorno al programa existente. No se grabó UF2 ni se
instaló ninguno de los candidatos safety.

## Evidencia observada

| Comprobación | Resultado | Límite |
| --- | --- | --- |
| picotool 2.3.1 en el host | Versión y ayuda operativas | Herramienta preparada aparte del PLG |
| Array detenido | Guardado por el bloque antes de detener el daemon | No se infiere que se iniciara después |
| Selección de dispositivo | Misma conexión USB física que el puerto serie inicial | No se eligió el primer dispositivo disponible |
| Entrada BOOTSEL | Identificada tras machine.bootloader desde MicroPython | Requiere intérprete que responda; no prueba rescate de uno averiado |
| Tipo y capacidad | RP2040, flash de 2048 KiB | No identifica la revisión de la X4 |
| Copia completa | picotool save -a -v terminó con verificación OK | No es una prueba de escritura/restauración |
| Archivo UF2 generado | 4194304 bytes; renombrado de parcial a final tras éxito | Estructura, contenido y copia externa aún no inspeccionados en el equipo de revisión |
| Salida del cargador | picotool reboot -a y puerto serie recuperado | Ejecuta el programa existente y su secuencia SATA |
| Recuperación del daemon RC3 | Proceso activo, serie conectada, fail-safe desactivado y lecturas térmicas en el primer ciclo | Sin ACK del firmware ni RPM medidas; observación física tras este ciclo por confirmar |

El formato UF2 añade cabeceras y relleno por bloque. El tamaño comunicado de 4 MiB
es consistente con 2 MiB de flash usando bloques de 512 bytes con 256 de payload;
no significa que la capacidad física sea 4 MiB. Esta consistencia no sustituye a
inspeccionar el archivo copiado ni a verificar su checksum fuera del equipo.

La copia incluye la flash completa del dispositivo, a diferencia del UF2 oficial
que contiene el intérprete para recuperación. Debe conservarse como material
privado: puede contener aplicación, módulos, datos y configuración. No se publica
su binario, hash, identificador de flash ni logs brutos en GitHub.

El script generó un SHA-256 local del archivo final. La segunda copia fuera del
NAS y su verificación siguen pendientes hasta recibir evidencia; no se deducen de
las copias anteriores de los 13 archivos ni del éxito de picotool.

## Vías de recuperación y pendientes

En esta instalación no se observaron gpiochips ni controladores de pines GPIO
utilizables mediante el inventario del host; tampoco estaban las herramientas
gpiodetect/gpioinfo/gpioset. No se han instalado controladores ni ejecutado la
secuencia GPIO del ejemplo del fabricante. Esta observación no demuestra ausencia
física de señales ni imposibilidad con otro kernel.

La entrada por MicroPython y salida por picotool ya están comprobadas en el equipo.
Siguen sin comprobarse botón BOOTSEL físico o control externo independiente cuando
MicroPython no responda, recuperación por escritura, revisión de la placa y efectos
eléctricos de reset sobre SATA. Un retorno funcional observado no califica todos
los escenarios de bloqueo o pérdida de alimentación.

Orden siguiente:

1. Copiar fuera del NAS el directorio del ciclo y verificar full-flash.uf2.sha256.
2. Inspeccionar offline la estructura del UF2 completo y preservar su relación con
   los 13 archivos leídos anteriormente; no asumir igualdad sin comparación.
3. Definir la vía independiente de MicroPython para un fallo del intérprete y una
   sesión de restauración escrita separada; no regrabar como parte de copiar/verificar.
4. Mantener los candidatos limitados a simulación y WDT de hardware desarmado hasta
   cerrar recuperación y ensayos físicos relevantes.

Véanse [imagen propuesta](FIRMWARE-RECOVERY-RUNTIME.md),
[preparación](FIRMWARE-PREPARATION.md) y [seguimiento](ROADMAP.md).
