# Controlador experimental de restauración del mismo respaldo

Actualizado: 2026-12-03. Herramienta: [restore_same_snapshot.py](../tools/restore_same_snapshot.py),
versión 0.2.2. No forma parte del PLG y no instala un candidato safety.
El 2026-12-03 se completaron el ensayo sin escritura y la restauración de la
misma copia con verificación de carga y segunda lectura. El retorno de todos los
discos tardó más que el puerto serie; sigue pendiente una espera por identidad
persistente. La [validación](FIRMWARE-RECOVERY-VALIDATION.md) registra el alcance.
Las secciones históricas siguientes conservan los fallos y correcciones previos.

## Motivo de la revisión

El primer intento de restauración se canceló antes de leer o escribir la flash:
la serie USB del cargador era distinta de la que comunicaba MicroPython. El
comprobador anterior asumía igualdad entre ambas y también exigía STOPPED para
salir del cargador. Durante BOOTSEL se observó ERROR:TOO_MANY_MISSING_DISKS, por lo
que ese segundo control impidió el retorno automático. Se recuperó el equipo
leyendo el identificador físico de flash con picotool y reiniciando la placa al
programa existente. Reaparecieron cinco HDD y un NVMe, y Unraid volvió a STOPPED.

No se debe eliminar el control de identidad ni aceptar cualquier estado de Unraid.
La revisión separa la serie USB de cada modo, el identificador físico de flash,
la conexión USB seleccionada y el estado de mantenimiento.

## Condiciones y protecciones

- Copia completa fuera del NAS, checksum y estructura UF2 previamente verificados.
  La herramienta acepta solo un volcado completo RP2040 de 2 MiB de flash: 8192
  bloques UF2 contiguos, 256 bytes de payload y hash fijado por el operador.
- Inicio estricto con STOPPED y sin volúmenes locales de datos montados, incluidos
  discos del array, Unassigned Devices y pools. No desmonta nada automáticamente.
  Las comprobaciones de montajes siguen activas durante toda la sesión.
- Los soportes tmpfs exactamente en /mnt/disks, /mnt/remotes, /mnt/addons y
  /mnt/rootshare se admiten como directorios auxiliares. Cada montaje hijo se
  revisa de forma independiente; un XFS/Btrfs/ZFS en esas rutas o debajo se rechaza.
  No se permite cualquier sistema de archivos por llamarse /mnt/disks.
- Refrigeración externa, almacenamiento en mantenimiento y daemon detenido antes
  de pulsar BOOTSEL. La herramienta no detiene ni inicia servicios automáticamente.
- Puerto explícito y misma conexión USB física, con VID/PID, bus/dirección y serie
  USB propios del modo seleccionado. No exige que la serie de BOOTSEL coincida con
  la de MicroPython ni la trata como identificador físico de la flash.
- Antes de leer, escribir o reiniciar: picotool debe confirmar RP2040, capacidad
  2048K e identificador físico de flash esperado. La selección se mantiene ligada
  a la conexión y descriptor verificados; un cambio de dirección o descriptor se rechaza.
- El error concreto TOO_MANY_MISSING_DISKS solo se admite **después** de comprobar
  STOPPED, entrar en BOOTSEL y verificar la flash correcta, manteniendo desmontados
  los volúmenes locales de datos. No permite comenzar una sesión desde ese error,
  un array STARTED ni otros estados desconocidos.
- Se guarda una lectura completa nueva antes de cualquier escritura. Debe ser
  idéntica en sus 2 MiB de payload al respaldo fijado. Si difiere, no se escribe:
  hay que preservar y revisar el cambio, no descartar datos más recientes.
- Una escritura futura requiere la opción explícita --write-same-snapshot. Usa
  load -v y después otra lectura completa comparada con el respaldo. No usa la
  opción de omitir sectores iguales como sustituto de probar la escritura.
- Ante una escritura iniciada pero no verificada, no reinicia automáticamente ni
  arranca el daemon: conserva BOOTSEL para recuperación controlada. Si no se había
  escrito, solo vuelve al programa tras comprobar de nuevo identidad y condiciones.

El reinicio sigue ejecutando el programa almacenado y su secuencia SATA. El ciclo
puede ocultar temporalmente discos y reordenar letras /dev/sdX. Deben comprobarse
las asignaciones por identificación persistente en Unraid antes de iniciar el array.
Esto no autoriza cambios de asignaciones, New Config o formateo.

## Modos separados

La herramienta exige exactamente una de estas opciones:

| Modo | Acción | Escritura de flash |
| --- | --- | --- |
| --check-only | Comprueba imagen/hash, estado/montajes, herramienta y puerto; no entra en REPL ni BOOTSEL | Ninguna |
| --verify-cycle-only | Espera botón físico, identifica flash, lee/compara el respaldo actual y vuelve al programa | Ninguna |
| --write-same-snapshot | Mismo ciclo, seguido de escritura verificada y lectura completa posterior si todo coincide | Sí; modo aún sin validar en placa |

Los argumentos requieren puerto explícito, ruta a picotool 2.3.1, respaldo,
SHA-256 fijado, identificador físico de flash conocido y directorio nuevo de salida.
No se publican hashes privados del volcado ni IDs del equipo en ejemplos.
La herramienta no descubre ni instala dependencias y no cambia ENABLE/config.json.

El resultado JSON separa operation, cycle_check_complete, write_may_have_started,
load_verified, after_read_matches_snapshot, returned_to_application y complete.
Un ensayo sin escritura puede tener cycle_check_complete=true, pero complete
permanece false: no acredita la restauración por escritura del paso 5.6.

## Pruebas y estado

44 pruebas simuladas cubren formato/checksum, imagen idéntica/diferente, cambio de
identidad, series USB distintas entre modos, lectura del identificador físico,
estados STOPPED/error/STARTED, montajes locales, fallo/interrupción de carga,
lectura posterior distinta, cambios de entrada y retorno al programa. Cinco casos
adicionales cubren los soportes tmpfs reales, volúmenes hijos y sistemas de datos
en rutas auxiliares, incluidos el arranque ZFS y el ciclo de lectura con error transitorio.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src/unraid \
  python3 -m unittest discover -s tests -p test_restore_same_snapshot.py -v
```

Estas pruebas no son una ejecución real de la revisión 0.2.2 ni prueban tolerancia
a pérdida de alimentación. Deben registrarse por separado el ensayo real sin
escritura y, solo después de revisarlo, la restauración escrita. Véanse
[validación](FIRMWARE-RECOVERY-VALIDATION.md) y [seguimiento](ROADMAP.md).

## Ajuste de montajes auxiliares, 2026-12-01

El check-only de 0.2.0 se canceló antes de acceder al dispositivo porque trataba
/mnt/disks como datos persistentes sin distinguir su tipo. El inventario aportado
mostró soportes tmpfs en los cuatro directorios auxiliares, rootfs en /mnt y ZFS
en /boot; no mostró volúmenes de datos bajo /mnt en ese momento. La revisión
0.2.1 admite solo esos soportes tmpfs exactos y sigue recorriendo todos los hijos.
El ensayo real de esta revisión y la restauración escrita siguen pendientes.


## Corrección de selección USB, 2026-12-01

El ensayo real de 0.2.1 entró en BOOTSEL, pero picotool no encontró el dispositivo
con la selección suministrada. No se realizó la lectura previa ni se escribió
flash; el retorno automático tampoco se completó. Una recuperación manual sin
el filtro --ser verificó el identificador físico, volvió al programa existente
y recuperó el daemon y los discos. El usuario confirmó después el array iniciado
y funcionando; esto no constituye una comprobación de integridad del almacenamiento.

La causa está confirmada en la [implementación oficial de picotool 2.3.1](https://github.com/raspberrypi/picotool/blob/2.3.1/picoboot_connection/picoboot_connection.c):
para RP2040 en BOOTSEL, --ser se compara con el identificador de flash, no con el
descriptor de serie USB. El controlador pasaba este último y rechazaba su propia
placa. Esta suposición del controlador no estaba cubierta correctamente por las
pruebas anteriores.

La revisión 0.2.2 retira --ser y conserva bus, dirección, VID/PID y la conexión
física seleccionada. Antes de save/load/reboot sigue siendo obligatorio comprobar
el identificador físico esperado, RP2040 y capacidad de 2048K mediante info -d.
También se conserva el rechazo de cambios de descriptor y dirección tras verificar.
No se han añadido reintentos de escritura ni se han relajado las condiciones del array.
Tres regresiones nuevas comprueban los argumentos reales enviados a subprocess,
la verificación sin ese filtro y el bloqueo de operaciones ante un ID incorrecto.
Son 44 pruebas simuladas; el ensayo físico completo de 0.2.2 sigue pendiente.


## Resultado posterior y regla de operación

El ensayo sin escritura y la restauración escrita del 2026-12-03 terminaron
correctamente con 0.2.2; el programa original y daemon volvieron. Los HDD tardaron
más que los 15 segundos del bloque de mantenimiento y se confirmaron después.
Véase la [evidencia y mejora pendiente](FIRMWARE-RECOVERY-VALIDATION.md).
Pulsar y soltar BOOTSEL una sola vez cuando se solicite; después esperar sin tocar
el botón. Una segunda pulsación puede interrumpir una operación en curso.
No repetir intentos de escritura ni reiniciar tras una carga no verificada.

## Espera preparada tras la restauración

La [herramienta de espera de almacenamiento](STORAGE-READINESS.md) ya está
implementada por separado con 17 pruebas simuladas. El controlador 0.2.2 no cambia:
complete sigue acreditando flash y puerto, no SATA. Captura/espera en el N100 e
integración en los bloques de mantenimiento siguen pendientes.
