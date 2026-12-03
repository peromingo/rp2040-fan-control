# Preparación de recuperación de MicroPython 1.29.0

Fecha: 2026-11-27. Estado: **imagen descargada e inspeccionada; recuperación escrita en
placa pendiente**. No se ha accedido al USB ni cambiado firmware al preparar estos
archivos. El PLG RC3 y los candidatos de aplicación permanecen separados.

## Imagen propuesta y procedencia

Se ha descargado desde la [página oficial RPI_PICO](https://micropython.org/download/RPI_PICO/)
el archivo [RPI_PICO-20260824-v1.29.0.uf2](https://micropython.org/resources/firmware/RPI_PICO-20260824-v1.29.0.uf2).
Su versión, fecha y cadenas de máquina/compilador coinciden con las comunicadas por
el intérprete observado. Esto no demuestra igualdad binaria con el instalado ni
identidad de sus módulos congelados. No es un volcado de la flash del dispositivo.

- Tamaño: 680960 bytes.
- SHA-256 calculado: `e1160e602e277d85920adb5fe741435edccba9ba6ecadc85fdab75252eeff4e9`.
- [Manifiesto de procedencia e inspección](../firmware/recovery/RPI_PICO-1.29.0.json).

El hash se calculó sobre la descarga HTTPS oficial; no se presenta como una firma
del fabricante ni como un checksum publicado por él. El binario no se incorpora al
repositorio ni al PLG; se conserva en el kit local y puede descargarse del origen.

La inspección comprobó 1330 bloques UF2 de 512 bytes, cabeceras y final, numeración
y total, familia RP2040 0xe48bff56, payloads de 256 bytes y direcciones contiguas
sin duplicados en [0x10000000, 0x10053200). No prueba que la imagen arranque ni que
preserve archivos al instalarla. Debe conservarse la copia privada de los 13
archivos y verificarse su restauración por separado.

## Vías de entrada y salida que hay que calificar

La [documentación de Radxa X4](https://docs.radxa.com/en/x/x4/software/flash)
describe un botón BOOTSEL propio de la X4 y una alternativa mediante GPIO del host
que conmuta reset/BOOTSEL. No es la activación de otro puerto tty ni el botón de
la OLED. El [tutorial MicroPython de Radxa](https://docs.radxa.com/en/x/x4/software/micro_python)
remite a imágenes Pico; su recomendación histórica 1.22 no identifica la versión
real, que se leyó como 1.29.0 durante nuestro mantenimiento.

**No ejecutar literalmente usb.sh ni copiar números gpiochip/línea del ejemplo**:
primero identificar la revisión física, chips/líneas disponibles y correspondencia
del kernel de Unraid con las señales. Números de GPIO del host no son GPIO14/24 del
RP2040 ni números físicos del conector. No se han validado en este equipo.

machine.bootloader() es otra entrada posible desde un intérprete que responda;
no demuestra recuperación cuando el intérprete está averiado. Ninguna vía se prueba
en esta preparación. Debe establecerse también la salida del cargador y retorno
al programa existente antes de entrar: no dejar el equipo sin un método revisado
de reinicio y con el control de ventilación interrumpido.

Las pruebas físicas requieren array y cargas detenidos, copia externa verificada,
refrigeración independiente y control del daemon/ENABLE. Reset y reejecución pueden
afectar SATA. Verificar la identidad del dispositivo antes de cualquier montaje o
copia; no usar rutas /dev/sdX adivinadas ni herramientas de borrado general.

## Orden de la siguiente comprobación

1. Archivar la imagen y checksum dentro y fuera del equipo. Preparación offline,
   sin detener servicios ni entrar en BOOTSEL.
2. Inventariar gpiochips y versiones de herramientas, solo lectura; comprobar la
   revisión y señales de la placa antes de elegir la vía por GPIO del host.
3. Preparar una sesión de mantenimiento con un método de entrada **y salida**.
   Comprobar enumeración del cargador sin copiar UF2 como primera prueba controlada.
4. Programar por separado una restauración con escritura y validación de los
   archivos respaldados, arranque del programa, SATA, OLED y ambos ventiladores.
5. Solo después, decidir pruebas del candidato de aplicación; WDT de hardware
   permanece desarmado hasta calificar reset/SATA y recuperación.

Este documento no ofrece comandos de GPIO, reset ni escritura de UF2 para el
servidor activo. La entrada desde MicroPython y salida por picotool se comprobaron posteriormente
el 2026-11-30, con copia completa de flash verificada en el dispositivo. La
[validación del ciclo](FIRMWARE-RECOVERY-VALIDATION.md) distingue ese resultado de
la regrabación/restauración y de una vía independiente del intérprete, aún pendientes.
La preparación no cierra el paso 5 del [seguimiento](ROADMAP.md).

Referencias de formato: [especificación UF2](https://github.com/microsoft/uf2/blob/master/README.md)
y [familias UF2](https://github.com/microsoft/uf2/blob/master/utils/uf2families.json).

## Herramienta de mantenimiento verificada

picotool 2.3.1, Linux x86-64, se descargó de los
[binarios oficiales de Raspberry Pi](https://github.com/raspberrypi/pico-sdk-tools/releases/tag/v2.3.1-0).
El paquete picotool-2.3.1-x86_64-lin.tar.gz pasó el SHA-256 publicado por GitHub:
`878a1a1e7d8336b8be60300c7218f366d9790c0d3a211b181d6d172e80b1248e`.
Su versión/ayuda se ejecutaron en el host y después se usó para el ciclo documentado.
No se integró en el PLG ni se usaron load, erase o comandos de escritura de firmware.

## Comparación posterior con la flash instalada

La [inspección de la copia externa del 2026-11-30](FIRMWARE-RECOVERY-VALIDATION.md)
confirmó que los 340480 bytes cubiertos por los 1330 bloques de esta imagen oficial
coinciden con las mismas direcciones de la flash respaldada. Se acota así la
igualdad binaria a la región del intérprete incluida en el UF2 oficial; el sistema
de archivos se preserva mediante el volcado completo y la copia de 13 archivos.
Esto no equivale a haber instalado ni probado restaurar el UF2 oficial.

## Vía física comprobada

Posteriormente, el 2026-11-30, se observó entrada en BOOTSEL mediante el botón de la
X4, sin órdenes de entrada desde MicroPython ni GPIO del host. picotool devolvió
la placa al programa existente y RC3 recuperó comunicación/lecturas térmicas.
La [validación](FIRMWARE-RECOVERY-VALIDATION.md) cierra esa vía independiente;
restauración por escritura y calificación eléctrica de SATA continúan pendientes.

La incidencia del 2026-12-01 confirmó que la serie USB de BOOTSEL no debe asumirse
igual a la de MicroPython. La selección e identidad para restauración se describen
en [el controlador revisado](FIRMWARE-RESTORE-PROCEDURE.md). El intento se canceló
antes de escribir y el retorno al programa existente recuperó los discos; no
constituye una prueba de instalación de esta imagen oficial.


## Actualización del 2026-12-03

Se completó la [restauración de la misma copia completa](FIRMWARE-RECOVERY-VALIDATION.md),
con carga verificada, segunda lectura idéntica, retorno y recuperación posterior
de los discos. No fue una instalación aislada del UF2 oficial ni una prueba de
arranque con intérprete deliberadamente corrupto. La preparación histórica queda
superada solo para el alcance de restauración de esa imagen privada.
