# Preparación del candidato de firmware

Fecha: 2026-11-27. Paso 5 del [seguimiento](ROADMAP.md): **en curso**.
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
| Continuidad del programa instalado | Confirmada por declaración | El mantenedor confirma el 2026-11-27 que no se modificaron main.py ni MicroPython desde la copia recuperada. No se presenta como una lectura nueva del dispositivo. |
| Nueva lectura del dispositivo | No realizada | El inventario del host y la verificación de la copia externa no acceden al puerto serie. |
| Inventario de boot.py, módulos y datos | Pendiente | La ausencia o presencia debe comprobarse; no se deduce de main.py. |
| Versión y compilación de MicroPython | Pendiente | No inferirlas de la versión Python del servidor ni del nombre USB. |
| Recuperación comprobada en esta placa | Pendiente | Preparar acceso al intérprete y ruta alternativa según la revisión de placa. |

Una copia de main.py no es un volcado completo de firmware. Para restaurar solamente
el programa sobre un intérprete intacto puede bastar el conjunto de archivos de
la aplicación; la recuperación de un intérprete dañado necesita además un método
y una imagen compatibles con la placa. No se presupone que un UF2 de otro
controlador sea adecuado.

## Base de trabajo confirmada

El 2026-11-27 se comprobó la copia externa de main.py: 18936 bytes y SHA-256
idéntico a la referencia pública. El mantenedor confirma que no ha cambiado el
programa ni ha reinstalado MicroPython desde la recuperación histórica. Esta
declaración permite fijar la base del desarrollo sin interrumpir el controlador.

La copia de aplicación queda conservada dentro y fuera del equipo. Sigue sin ser
un volcado completo de flash o una imagen del intérprete. La versión de MicroPython,
el inventario de arranque y la recuperación en la placa no se han verificado de
nuevo. Estos límites siguen abiertos antes de una intervención o grabación.

Puede avanzarse en el candidato y sus simulaciones offline sin dar por completadas
las condiciones de recuperación del paso 5 ni las pruebas físicas del paso 7.

## Contrato que debe conservarse

La referencia verificable y legible por herramientas está en
[reference-manifest.json](../firmware/rp2040/reference-manifest.json).

| Función | Contrato actual |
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
servicio. El paso 5 se cerrará cuando la copia actual y el método de recuperación
estén identificados y comprobados con el mantenedor.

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
