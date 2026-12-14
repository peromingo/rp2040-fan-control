# Validación de acceso, copia y restauración de flash

**Estado actual, 2026-12-03:** ensayo sin escritura y restauración de la misma
copia completa comprobados con 0.2.2. Véase el resultado al final. Las secciones
fechadas anteriores conservan la evidencia y límites de cada intervención.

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
| Archivo UF2 generado | 4194304 bytes; renombrado de parcial a final tras éxito | Copia externa, estructura y contenido inspeccionados posteriormente; véase resultado offline |
| Salida del cargador | picotool reboot -a y puerto serie recuperado | Ejecuta el programa existente y su secuencia SATA |
| Recuperación del daemon RC3 | Proceso activo, serie conectada, fail-safe desactivado y lecturas térmicas en el primer ciclo | Sin ACK del firmware ni RPM medidas; observación física tras este ciclo por confirmar |

El formato UF2 añade cabeceras y relleno por bloque. El tamaño comunicado de 4 MiB
es consistente con 2 MiB de flash usando bloques de 512 bytes con 256 de payload;
no significa que la capacidad física sea 4 MiB. La inspección posterior confirmó además esos bloques y cobertura completa;
la consistencia de tamaño por sí sola no habría sido suficiente.

La copia incluye la flash completa del dispositivo, a diferencia del UF2 oficial
que contiene el intérprete para recuperación. Debe conservarse como material
privado: puede contener aplicación, módulos, datos y configuración. No se publica
su binario, hash, identificador de flash ni logs brutos en GitHub.

El script generó un SHA-256 local del archivo final. Posteriormente se recibió
evidencia de transferencia y checksum correcto fuera del NAS, y se comprobó
directamente esa copia externa durante la inspección siguiente.

## Vías de recuperación y pendientes

En esta instalación no se observaron gpiochips ni controladores de pines GPIO
utilizables mediante el inventario del host; tampoco estaban las herramientas
gpiodetect/gpioinfo/gpioset. No se han instalado controladores ni ejecutado la
secuencia GPIO del ejemplo del fabricante. Esta observación no demuestra ausencia
física de señales ni imposibilidad con otro kernel.

La entrada por MicroPython y salida por picotool ya están comprobadas en el equipo.
El botón BOOTSEL físico se comprobó posteriormente sin usar comandos del
intérprete para entrar; véase el ciclo siguiente. Siguen sin comprobarse recuperación
por escritura, revisión de la placa y efectos eléctricos de reset sobre SATA. Un retorno funcional observado no califica todos
los escenarios de bloqueo o pérdida de alimentación.

Orden siguiente:

1. Copia externa y checksum: completados el 2026-11-30.
2. Inspección offline y comparación con los 13 archivos anteriores: completadas
   el 2026-11-30; se conserva el material bruto privado.
3. Vía independiente por botón físico: comprobada en el ciclo posterior. Preparar
   una sesión de restauración escrita separada; no regrabar como parte de copiar/verificar.
4. Mantener los candidatos limitados a simulación y WDT de hardware desarmado hasta
   cerrar recuperación y ensayos físicos relevantes.

Véanse [imagen propuesta](FIRMWARE-RECOVERY-RUNTIME.md),
[preparación](FIRMWARE-PREPARATION.md) y [seguimiento](ROADMAP.md).

## Inspección offline completada el 2026-11-30

Se comprobó directamente el archivo transferido fuera del NAS, sin ejecutar el
firmware ni acceder al dispositivo:

- Checksum de la copia externa correcto; UF2 de 4194304 bytes.
- 8192 bloques con cabeceras/final UF2 válidos, familia RP2040, 256 bytes de
  payload, orden y total correctos, sin duplicados ni huecos. Cobertura exacta de
  [0x10000000, 0x10200000): 2097152 bytes de flash.
- Todos los 340480 bytes de payload de los 1330 bloques del UF2 oficial
  RPI_PICO-20260824-v1.29.0 coinciden byte por byte con las mismas direcciones del
  volcado. La igualdad se limita a la región que proporciona la imagen oficial;
  no se afirma que el UF2 oficial contenga todo el sistema de archivos.
- Se pudo montar el LittleFS desde una copia en memoria a partir del offset de
  flash 0xA0000, bloques de 4096 bytes y 352 bloques. Se usó littlefs-python 0.19.0
  en un entorno temporal aislado, con montaje explícito sin autoformato y callbacks
  de programación/borrado que rechazaban cualquier intento. No se llamó a esos
  callbacks y se comprobó que la imagen en memoria conservaba sus bytes.
- Los 13 archivos recuperados son idénticos byte por byte a las copias leídas
  directamente del dispositivo el 2026-11-27. main.py conserva 27650 bytes; boot.py
  no está en la raíz. No se ejecutaron los archivos extraídos.
- Los binarios, archivos de aplicación y sus hashes privados siguen fuera de
  GitHub. El informe público conserva solo el método, resultados agregados y límites.

Esta evidencia da una copia completa e inspeccionada del intérprete y archivos,
dentro y fuera del NAS. **No prueba una restauración escrita** ni valida el candidato safety en hardware.
La entrada física independiente se comprobó después, como se detalla a continuación.

## Entrada física independiente comprobada el 2026-11-30

El mantenedor localizó BOOTSEL en la propia X4 y ejecutó el comprobador preparado:

1. El bloque exigía array detenido, preservaba configuración/ENABLE y detenía el
   daemon antes de esperar la pulsación. Se indicó refrigeración externa.
2. El comprobador capturó la conexión USB del puerto serie explícito. No abrió
   REPL, no ejecutó machine.bootloader ni conmutó GPIO del host para entrar.
3. Al pulsar y soltar BOOTSEL se observó el cargador RP2040 en esa misma conexión.
   Se leyó información con picotool, restringido por bus/dirección e identidad USB.
4. picotool reboot -a devolvió el dispositivo al programa existente; se comprobó
   la vuelta de la identidad USB inicial y del puerto serie, y se inició RC3.
5. La salida comunicada mostró proceso activo, serie conectada sin fail-safe y
   lecturas SMART/objetivos de los dos grupos en el primer ciclo.

La prueba cierra el acceso físico al cargador sin depender de una orden de
MicroPython. No se corrompió deliberadamente el intérprete, no se escribió flash,
no se instaló un candidato y no se calificaron niveles eléctricos o fallos de
alimentación/SATA. La observación física de OLED/ventiladores tras este ciclo aún
requiere confirmación del mantenedor; los comandos serie no son medidas de RPM.

El paso 5.5 queda completado. El paso 5.6 —restauración por escritura— sigue
pendiente y debe distinguirse de todos los ciclos de lectura/reinicio anteriores.

## Intento cancelado antes de escritura y recuperación, 2026-12-01

El primer controlador de restauración pasó comprobaciones iniciales con STOPPED,
pero rechazó el cargador porque asumía que su serie USB sería igual a la serie en
MicroPython. La evidencia posterior mostró el dispositivo en BOOTSEL con otra
serie USB. El resultado mantuvo before_read_matches_snapshot=false y
write_may_have_started=false: no se había emitido una carga de firmware.

Durante esa permanencia en BOOTSEL, Unraid mostró
ERROR:TOO_MANY_MISSING_DISKS, sin puerto serie y con el daemon detenido. Un bloque
que exigía estrictamente STOPPED abortó antes de recuperar el programa. Después
se seleccionó la conexión USB identificada, se leyó con picotool el identificador
físico de flash esperado y se reinició al programa existente sin load/erase.
Volvieron el puerto y el daemon; Unraid informó STOPPED y se detectaron los cinco
HDD y el NVMe. Las letras /dev/sdX habían cambiado. Las asignaciones persistentes
y el estado de los sistemas de archivos no se deducen de ese listado de dispositivos.

La recuperación observada no prueba que una restauración escrita funcione ni que
los resets sean seguros para SATA con el array activo. El incidente refuerza la
necesidad de refrigeración y almacenamiento en mantenimiento; no habilita WDT.
No se modificaron las asignaciones mediante estos comandos ni se aplicó un candidato.

La [revisión 0.2.0 del controlador](FIRMWARE-RESTORE-PROCEDURE.md) sustituye la
suposición de series iguales por conexión seleccionada e identificador físico,
y distingue el estado inicial de la transición de BOOTSEL. Tiene 36 pruebas
simuladas; ensayo real sin escritura y restauración escrita siguen pendientes.
No debe repetirse el bloque del controlador anterior.

El preflight de la revisión 0.2.0 se canceló también antes de acceder a la placa al
clasificar /mnt/disks como datos. Un inventario posterior mostró tmpfs en ese
soporte y en /mnt/remotes, /mnt/addons y /mnt/rootshare, rootfs en /mnt y ZFS en
/boot. No se observaron montajes de datos bajo las rutas /mnt consultadas. La
revisión 0.2.1 distingue por tipo y ruta esos soportes y mantiene la comprobación
de cada volumen hijo, con cinco regresiones adicionales (41 pruebas del controlador).
No se ha aplicado una imagen ni completado todavía el ensayo real corregido.


### Ensayo 0.2.1 y recuperación, 2026-12-01

El ensayo sin escritura alcanzó BOOTSEL, pero falló en info -d y en el retorno:
la selección incluía --ser con el descriptor USB del cargador, mientras picotool
2.3.1 compara ese argumento con el identificador físico de flash en RP2040.
No hubo lectura previa ni escritura de flash. Se recuperó con selección por
conexión/bus/dirección, comprobación del ID físico y reboot -a sin --ser.
Volvieron el puerto, el daemon y los cinco discos USB más el NVMe; el usuario
confirmó después el arranque del array y funcionamiento normal de momento.
No se deduce de ello una verificación de integridad de archivos o paridad.

El [controlador 0.2.2](FIRMWARE-RESTORE-PROCEDURE.md) corrige ese argumento y añade
tres regresiones (44 pruebas simuladas). Su ensayo real completo sin escritura
y la restauración por escritura siguen pendientes. El PLG RC3 y el firmware
instalado permanecen sin cambios por esta corrección.


## Restauración completa comprobada, 2026-12-03

El controlador 0.2.2 completó un ensayo sin escritura y después la restauración de
la misma copia privada de flash. Se verificaron identidad física, tipo y capacidad;
la lectura previa coincidió con el respaldo; load -v terminó con OK; una segunda
lectura completa coincidió con el contenido respaldado. El informe devolvió
load_verified=true, after_read_matches_snapshot=true, returned_to_application=true,
complete=true, error=null y salida 0. Hubo escritura de la copia original, sin
instalar safety-rc1, safety-rc2 ni un firmware nuevo.

El puerto serie y el daemon volvieron antes que todos los discos SATA. La pausa
fija de 15 segundos terminó con dos HDD todavía ausentes y el estado transitorio
ERROR:TOO_MANY_MISSING_DISKS. Una consulta posterior confirmó STOPPED, los cuatro
HDD del HAT, el quinto disco USB y el NVMe, estado del controlador de 0,2 s, serie
conectada sin fail-safe, sin avisos de fuentes y órdenes PWM de 55/30 %. El usuario
comunicó después que había iniciado el array para comprobarlo; el funcionamiento
completo tras ese arranque y OLED/botón no se deducen de ese mensaje.

Se conservan los intentos previos cancelados antes de escribir. El usuario aclaró
que había pulsado BOOTSEL dos veces también en el ensayo inicialmente descrito
como de una sola pulsación. No se clasifica como fallo USB espontáneo demostrado;
la relación causal exacta no se midió. La instrucción es pulsar y soltar una vez
al aparecer PREPARADO y no volver a tocarlo durante lectura, carga o verificación.

La restauración escrita de esta misma imagen queda comprobada en esta placa.
No equivale a recuperación tras corte de alimentación, intérprete deliberadamente
corrupto, arranque en frío o validación de los candidatos. WDT de hardware sigue
sin habilitarse. Las copias completas, sus hashes, identificadores físicos y logs
brutos permanecen privados.

### Pendiente del procedimiento: esperar al almacenamiento

El resultado complete del controlador acredita restauración de flash y retorno
del puerto, no disponibilidad de SATA ni integridad de sus sistemas de archivos.
Hay que sustituir la pausa fija del bloque de mantenimiento por una espera acotada
que compare los identificadores persistentes capturados antes de BOOTSEL, confirme
STOPPED y verifique estado reciente del daemon. No se ha implementado esa espera
en 0.2.2. No usar letras /dev/sdX ni iniciar el array automáticamente.

## Espera preparada tras la restauración

La [herramienta de espera de almacenamiento](STORAGE-READINESS.md) ya está
implementada por separado con 17 pruebas simuladas. El controlador 0.2.2 no cambia:
complete sigue acreditando flash y puerto, no SATA. Captura/espera en el N100 e
integración en los bloques de mantenimiento siguen pendientes.
