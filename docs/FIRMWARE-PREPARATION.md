# Preparación del candidato de firmware

Actualizado: 2026-12-03. Recuperación por restauración de la misma copia
**completada**; preparación y validación de nuevos candidatos **en curso**.
Las secciones históricas conservan sus fechas y limitaciones.
Esta preparación conserva el firmware de referencia y no graba, reinicia ni
interrumpe ningún RP2040. Existe un [candidato separado del paso 6](../firmware/candidates/safety-rc1/README.md),
validado solo mediante simulación en CPython; no está aprobado para instalar en la placa.

## Estado de la copia y recuperación

| Elemento | Estado | Alcance |
| --- | --- | --- |
| Referencia histórica de main.py | Verificada | Hash público y tamaño comprobados; archivo conservado byte por byte. |
| Contrato de pines, protocolo y funciones | Preparado | Extraído del firmware y del gestor serie de RC3. |
| Localizador de copias en el host | Preparado | Solo lee archivos regulares de las rutas indicadas; no abre USB ni ejecuta los archivos encontrados. |
| Copias adicionales de main.py | Verificadas | Copia en el equipo y copia externa: 18936 bytes, ambas idénticas al hash público de referencia. |
| Continuidad con la referencia histórica | Descartada por lectura reciente | La declaración inicial queda superada: el main.py leído de la placa es distinto de la referencia de 18936 bytes. |
| Nueva lectura del dispositivo | Comprobada | Lectura durante mantenimiento y segunda copia fuera del equipo; 13 archivos verificados localmente por SHA-256. |
| Inventario de boot.py, módulos y datos | Comprobado para la raíz observada | 13 archivos regulares copiados; boot.py ausente en ese listado. No es un volcado de flash ni inventario de módulos congelados. |
| Versión y compilación de MicroPython | Leídas del intérprete | MicroPython 1.29.0, 2026-08-24, rp2, compilación RPI_PICO. |
| Recuperación comprobada en esta placa | Misma imagen restaurada | Lectura previa, carga verificada, segunda lectura idéntica y retorno comprobados el 2026-12-03. Los discos se confirmaron después; no prueba recuperación tras corte de alimentación. |

Una copia de main.py no es un volcado completo de firmware. Para restaurar solamente
el programa sobre un intérprete intacto puede bastar el conjunto de archivos de
la aplicación; la recuperación de un intérprete dañado necesita además un método
y una imagen compatibles con la placa. No se presupone que un UF2 de otro
controlador sea adecuado.

## Base de trabajo confirmada

El 2026-11-27 se verificó primero una copia histórica idéntica a la referencia
pública y se recibió una declaración de continuidad. Una lectura posterior del
RP2040 durante mantenimiento mostró un main.py de **27650 bytes**, distinto de
esa referencia. La lectura directa prevalece sobre la declaración anterior.

Se copiaron los 13 archivos de la raíz, incluidos módulos y archivos auxiliares,
al equipo y fuera de él. Se verificaron todos los hashes de la copia externa y la
igualdad entre las dos lecturas de main.py. El código se inspeccionó estáticamente;
no se ejecutó en el ordenador. El material bruto, hashes privados y datos del
equipo no se publican automáticamente.

El intérprete informa MicroPython **v1.29.0**, fecha **2026-08-24**, puerto **rp2**,
compilación **RPI_PICO** y máquina Raspberry Pi Pico with RP2040. Esto identifica
lo que comunica el intérprete; no demuestra igualdad binaria con un UF2 descargado.

Con el array detenido y refrigeración externa, se accedió con mpremote 1.26.0,
resume y puerto explícito. El programa quedó interrumpido; se ordenó el máximo a
ambos objetos PWM existentes. Después se reejecutó el mismo main.py almacenado,
incluida su secuencia SATA, y se inició de nuevo el daemon RC3. Se observó estado
reciente en AUTO, serie conectada sin fail-safe; el mantenedor confirmó OLED y
ventiladores funcionando. No se escribió firmware ni se instaló el candidato.
No se infiere que el array se haya iniciado después de esa confirmación.

La reejecución no prueba una restauración mediante escritura, un arranque en frío
ni la recuperación de un intérprete averiado. La copia de archivos tampoco incluye
MicroPython ni toda la flash. Continúan pendientes la imagen de recuperación y
la vía BOOTSEL/reset en la revisión física de la placa.

La [comparación con el programa actual](FIRMWARE-READBACK-REVIEW.md) registra mejoras
ya presentes y diferencias que deben revisarse antes de aprobar safety-rc1. Las
simulaciones existentes no acreditan equivalencia con esta nueva base observada.

## Contrato de la referencia histórica

La referencia verificable y legible por herramientas está en
[reference-manifest.json](../firmware/rp2040/reference-manifest.json).

| Función | Contrato de la referencia histórica |
| --- | --- |
| FAN1 / FAN2 | GPIO13 / GPIO19, PWM de 25 kHz; dos salidas independientes. |
| SATA | GPIO14 y GPIO24 bajos, 200 ms; GPIO14 alto, 400 ms; GPIO24 alto, 1500 ms de estabilización. |
| OLED | SoftI2C en GPIO28/29, 100 kHz, dirección 0x3c, 128×32, reset GPIO22. |
| Botón | GPIO5 con pull-up; pulsación corta cambia página, doble pulsación conmuta OLED y pulsación de al menos 2 s solicita modo. |
| Páginas y modos | Ocho páginas; AUTO/SILENT/TURBO; indicador de modo y alertas térmicas. |
| Trama recibida | Páginas separadas por # y campos por &#124;, opcionales !ALERT/!MODE, sufijo @fan1,fan2 y final de línea. |
| Porcentajes actuales | Entrada 0–100; aplicación limitada a 10–100. El arranque de referencia usa 40 %. |
| Respuesta al daemon | Peticiones de botón !MODE; no hay ACK de las órdenes de ventilación. |
| Watchdog de comunicación | Software en el bucle principal; gracia inicial de 15 s y umbral de 10 s, renovado por una trama FAN válida. |

No se cambiarán los GPIO por los de un controlador RP2040-Zero ajeno. Cualquier
cambio de semántica, límites o tiempos debe declararse y probarse; no queda aprobado
por actualizar esta tabla.

## Punto de diseño: reinicio del RP2040 y SATA

El código de referencia actúa sobre GPIO14 y GPIO24 en cada ejecución inicial.
Por ello, **se debe estudiar y medir el efecto de un reset del microcontrolador
sobre el SATA HAT** antes de habilitar un watchdog de hardware en servicio.

Detectar la causa de reset y omitir una secuencia no demuestra que los niveles
eléctricos se hayan mantenido durante el reset. Deben comprobarse el estado de los
GPIO, los componentes externos y el comportamiento del HAT en el montaje real.
Un watchdog de hardware no se habilitará por defecto mientras esta condición no
esté validada.

El watchdog de comunicación y el watchdog de hardware tienen fines distintos:
la pérdida de comunicación debe llevar a la salida segura sin provocar reinicios
innecesarios; un bloqueo del programa requiere otra estrategia de recuperación.
No se debe copiar el umbral de 10 s al constructor WDT: la documentación RP2040
indica un máximo de 8388 ms, y el WDT no puede detenerse una vez iniciado.
La versión concreta del intérprete debe verificarse antes de elegir sus parámetros.

## Alcance del candidato de seguridad y pendientes

- Establecer una orden segura en ambos PWM desde que estén disponibles; la propuesta
  de arrancar al máximo debe probarse eléctricamente antes de declararse validada.
- Validar la trama completa antes de aplicar porcentajes, modo o renovación del
  watchdog; rechazar entradas inválidas sin dejar inactivo el control.
- Acotar tamaño de trama y trabajo de recepción por iteración. Comprobar que las
  tramas normales de RC3 se consumen a tiempo sin retrasar botón o protección.
- Separar los fallos de OLED de la ventilación. Ante un error fatal recuperable,
  establecer la orden segura sin reiniciar a ciegas las líneas SATA.
- Mantener protocolo y control físico compatibles con RC3 en esta primera fase;
  ACK e identidad de placa pertenecen al paso 8.
- Diseñar una vía de mantenimiento y recuperación antes de armar un WDT que ya no
  pueda detenerse. Su habilitación exige superar la comprobación SATA anterior.

El candidato safety-rc1 implementa la validación/recepción acotada, aislamiento de
OLED y salida segura tras fallos propagados, con 32 pruebas de simulación. Su README
detalla los cambios de arranque, tiempos y validación de campos respecto a la
referencia. No implementa ni arma WDT de hardware y no demuestra protección ante
una llamada bloqueante o un bloqueo total. Las garantías eléctricas, la recuperación
y la compatibilidad real con MicroPython siguen pendientes.

## Obtención de copia actual: condiciones previas

Primero se buscan copias existentes en el host. El localizador no extrae archivos
de ZIP/TAR ni recorre todo el servidor: no encontrar una copia en sus rutas acotadas
no demuestra que no exista en otro lugar. Tampoco determina la versión del
intérprete del microcontrolador.

Si hace falta leer el dispositivo mediante REPL, preparar una ventana de
mantenimiento con:

1. Copia de configuración y paquete RC3, y control explícito del estado del servicio.
2. Discos y array sin actividad incompatible con un reset del HAT, junto con la
   refrigeración asegurada durante la intervención. La preparación no detiene el array.
3. Puerto explícito y un único propietario; no usar autodetección ni abrir el mismo
   puerto simultáneamente desde el daemon y una herramienta de mantenimiento.
4. Versión de mpremote documentada. Sus acciones pueden interrumpir main.py y, en
   versiones como la documentada en MicroPython 1.26, provocar un soft reset.
   La opción resume de esa herramienta no garantiza continuidad del programa.
5. Lectura e inventario de main.py, boot.py si existe, módulos y datos necesarios;
   versión/compilación de MicroPython y hashes locales de los archivos.
6. Segunda copia fuera del equipo y procedimiento de restauración revisado.

La captura de archivos, versiones y hashes del dispositivo es material local de
recuperación; no se publicará automáticamente como evidencia del repositorio.

## Recuperación que debe quedar preparada

- **Con intérprete accesible:** seleccionar la placa y el puerto correctos; restaurar
  solo los archivos respaldados mediante un procedimiento de copia y verificación,
  con refrigeración y almacenamiento en condiciones de mantenimiento.
- **Con intérprete o arranque inaccesibles:** usar la vía de recuperación documentada
  para esa revisión de placa y una imagen compatible y verificada. BOOTSEL expone
  el cargador para UF2; no es el sistema de archivos donde se copia main.py.
- El botón de la Top Board usado por la aplicación no se considera BOOTSEL.
- Reiniciar únicamente en la fase controlada de verificación; comprobar SATA,
  arranque del programa, dos ventiladores, comunicación, OLED, botón y modos.

No se incluyen todavía comandos de escritura, reset o BOOTSEL para el equipo en
servicio. El paso 5 sigue abierto: la copia actual y el intérprete ya se identificaron;
falta completar y comprobar el método de recuperación con el mantenedor.

## Fuentes y límites

- [Referencia de este proyecto](../firmware/rp2040/README.md).
- [mpremote, documentación MicroPython 1.26](https://docs.micropython.org/en/v1.26.0/reference/mpremote.html).
- [mpremote, documentación de desarrollo](https://docs.micropython.org/en/latest/reference/mpremote.html):
  el comportamiento puede variar; fijar la herramienta antes de intervenir.
- [WDT de MicroPython 1.26](https://docs.micropython.org/en/v1.26.0/library/machine.WDT.html).
- [Secuencia de reset y arranque](https://docs.micropython.org/en/latest/reference/reset_boot.html).

Estas fuentes orientan el diseño; no certifican la versión instalada ni el
comportamiento eléctrico del montaje. Las pruebas físicas se registrarán por
separado del análisis de código y de las simulaciones.

## Candidato posterior con contrato revisado

[safety-rc2](../firmware/candidates/safety-rc2/README.md) resuelve la política de
tramas descrita en la comparación: conserva el arranque exacto de cuatro páginas
al 100 % y las ocho páginas con modo obligatorio del funcionamiento normal.
27 pruebas específicas y las 32 anteriores pasan en simulación. Los requisitos
de recuperación y ejecución real de este documento siguen abiertos; no se ha
grabado el candidato ni habilitado WDT de hardware.

La [imagen propuesta de recuperación](FIRMWARE-RECOVERY-RUNTIME.md) está descargada
e inspeccionada con procedencia y hash registrados. Identificación de GPIO del
host, revisión física y pruebas de entrada/salida BOOTSEL y restauración escrita
siguen pendientes; no se ha accedido al dispositivo durante esa preparación.

## Ciclo posterior de BOOTSEL y lectura de flash

El 2026-11-30 se comprobó la entrada desde MicroPython al cargador, selección por
la misma conexión USB, copia completa de flash con verificación y retorno mediante
picotool al programa existente, seguido del arranque de RC3. No se grabó firmware.
La [validación detallada](FIRMWARE-RECOVERY-VALIDATION.md) mantiene pendientes la
segunda copia del volcado, su inspección offline, entrada independiente del
intérprete y restauración escrita. Los candidatos siguen sin ejecución en placa.

## Copia completa externa inspeccionada

El 2026-11-30 se verificaron el checksum y la estructura del UF2 completo fuera del
NAS, la igualdad de la región de intérprete con el UF2 oficial y la coincidencia
byte por byte de sus 13 archivos con el readback anterior. El
[informe de validación](FIRMWARE-RECOVERY-VALIDATION.md) detalla la lectura offline
sin escrituras ni ejecución del firmware. La copia externa del volcado queda
completada; siguen abiertos entrada independiente del intérprete y restauración
por escritura. No se ha probado el candidato en MicroPython o hardware.

## Acceso físico independiente completado

El ciclo físico del 2026-11-30 identificó BOOTSEL tras pulsar el botón de la propia
X4 y volvió al programa existente mediante picotool. La entrada no usó REPL ni
GPIO del host. Se completa el paso 5.5; el paso 5.6 de restauración escrita sigue
abierto. El [informe](FIRMWARE-RECOVERY-VALIDATION.md) conserva los límites y la
evidencia de recuperación del servicio. Los candidatos continúan sin instalarse.

## Revisión del procedimiento de restauración

El intento del 2026-12-01 se canceló antes de leer/escribir flash por una suposición
incorrecta de identidad USB. Mientras el RP2040 permanecía en BOOTSEL se observó
un error de discos ausentes; al recuperar el programa existente reaparecieron los
discos y STOPPED. La [incidencia](FIRMWARE-RECOVERY-VALIDATION.md) y el
[controlador revisado](FIRMWARE-RESTORE-PROCEDURE.md) separan identidad física,
series USB por modo y estado de mantenimiento. Restauración escrita sigue pendiente.


## Actualización del 2026-12-03

La [restauración completa de la misma imagen](FIRMWARE-RECOVERY-VALIDATION.md)
quedó verificada. La espera del almacenamiento debe ampliarse por condición en
vez de una pausa fija. El candidato [identity-rc1](../firmware/candidates/identity-rc1/README.md)
es un incremento independiente generado sobre la copia real, sin cambios safety;
no se ha instalado. Las declaraciones de pendientes anteriores son históricas.
