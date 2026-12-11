# OLED powerfix rc1: transición de apagado durante el dibujo

Fecha: 2026-12-11. **Cuatro acciones de RC4 comprobadas visualmente en RAM.
Instalación persistente pendiente.** Adaptador OLEDRecovery 0.1.1-oled-recovery-rc2,
manteniendo el contrato
serie 0.1.0-oled-controls-rc1 para que el PLG RC4 existente siga siendo compatible.
El nombre de la API serie no identifica la revisión completa de la aplicación.

## Incidencia observada

Tras instalar firmware y RC4, el mantenedor observó:

| Acción en WebUI | Observación visual |
| --- | --- |
| Apagar OLED | La imagen queda congelada con los últimos datos; no queda negra. **Fallo.** |
| Recuperar después de apagar | Pantalla completamente negra. |
| Encender | Vuelven las páginas. |
| Recuperar encendida | Parpadeo y páginas visibles. |

La instalación había verificado hashes/lecturas, arranque persistente, seis discos
y capacidad/estado recientes del firmware. Eso no prueba apagado físico. No se
aportó aquí una captura del resultado IPC de ese clic; no se atribuye al usuario
una confirmación DONE que no comunicó. Tampoco se registró una traza eléctrica I2C.

## Fallo de código reproducido y cambio

El adaptador anterior transmite WINDOW como seis llamadas: 0x21, inicio/fin de
columna, 0x22, inicio/fin de página. Entre ellas el bucle puede recibir OFF y enviar
0xAE, marcar powered=False y suspender dibujo. Si el controlador estaba esperando
un parámetro, puede aceptar 0xAE como ese parámetro, sin ejecutar Display OFF.
El software ve ACK, pero el panel puede conservar la imagen anterior encendida.

El [datasheet SSD1306 de Solomon Systech](https://cdn-shop.adafruit.com/datasheets/SSD1306.pdf),
secciones 10.1.4/10.1.5 y 10.1.12, define 0x21 y 0x22 como comandos de tres bytes y
0xAE/0xAF como apagado/encendido. Un modelo de comandos con ese estado reproduce
el fallo del driver anterior. Es un contraejemplo de software plausible para lo
observado, **no una demostración de la causa física exacta en este panel**.

La corrección envía los seis bytes de dirección juntos en una transferencia I2C
con control 0x00: siete bytes en total. No se inserta apagado entre parámetros.
Al cambiar encendido/apagado se descarta el frame parcial y se programa una nueva
instantánea y ventana completa para el siguiente dibujo. Se mantienen una sola
operación por turno, píxeles en fragmentos de 32 bytes, reset exclusivo OLED,
backoff/reintentos limitados y watchdog/control térmico de la base.

INIT permanece secuenciado: el controlador no acepta una orden de potencia dentro
de sus parámetros, porque esas transiciones solo se aplican en etapa ready; la
intención se respeta al finalizar INIT. La lógica de comandos y las tramas serie
no cambian, excepto la guardia del constructor para exigir el nuevo adaptador.
No se modifica el PLG, PWM, SATA ni se reinicia el MCU desde una acción OLED.

## Preparación y alcance

[prepare_oled_powerfix_candidate.py](../../../tools/prepare_oled_powerfix_candidate.py)
requiere el checksum privado explícito y las clases exactas de los módulos
anteriores, cuyos bytes se conservan. Sustituye OLEDRecovery y solo la constante
de versión requerida en el constructor de OLEDCommands. Restaurar esas dos clases
debe reproducir el AST completo original. La salida privada queda fuera del repo,
con directorio 0700 y archivos 0600. No importa ni ejecuta la aplicación privada.
La preparación sobre la copia del firmware instalado pasó offline.

18 pruebas CPython incluyen el contraejemplo del driver anterior, apagado correcto
en 26 posiciones de dibujo, ventana completa y parcial, frame de 512 bytes,
límite por turno, encendido fresco, recuperación apagada, preservación de código,
recorrido serie completo con controlador artificial y preflight del runner.
Diez comprobaciones en MicroPython 1.29.0 Unix usan un controlador artificial con
estado de parámetros; no acceden a una placa ni ejecutan la aplicación privada.
El modelo no representa toda la electrónica ni mide píxeles, tiempos o señales.

[run_oled_powerfix_ram_test.sh](../../../tools/run_oled_powerfix_ram_test.sh)
prepara la prueba visual con array STOPPED y copia privada verificada: comprueba
almacenamiento, bloquea el daemon, ordena PWM máximo y ejecuta la corrección en RAM.
Luego recupera el daemon RC4, espera discos y capacidad serie y deja el candidato
en ejecución para que el mantenedor pruebe los botones. No cambia main.py ni
instala otro PLG; reiniciar la placa devuelve el firmware persistente anterior.
Ejecutar el programa en RAM sí repite la secuencia SATA durante mantenimiento.

## Prueba visual en RAM del 2026-12-11

El mantenedor confirmó las cuatro acciones desde la WebUI: apagar deja el panel
negro, recuperar apagada conserva el negro, encender devuelve las páginas y
recuperar encendida produce un parpadeo seguido de las páginas. El registro al
terminar la carga en RAM muestra seis discos por identidad durante tres muestras,
array STOPPED, daemon RC4 reciente y capacidad OLED lista. La prueba cubre una
unidad y cuatro acciones; quedan pendientes el botón exterior y la prueba tras
arranque persistente.

[install_oled_powerfix.sh](../../../tools/install_oled_powerfix.sh) toma la copia
privada usada en ese ensayo y su SHA-256 esperado. Comprueba RC4 y el inventario,
respalda main.py, verifica por lectura el archivo temporal de la placa y vuelve
a comparar tras sustituir main.py. Después solicita un reinicio de la RP2040,
recupera el daemon y espera discos y estado OLED. Los cuatro pasos visuales se
repiten tras el arranque para confirmar el resultado persistente.
