# Espera de discos tras mantenimiento del RP2040

Preparado el 2026-12-03; actualizado el 2026-12-10, herramienta 0.1.1. Herramienta: [wait_for_storage.py](../tools/wait_for_storage.py).
**24 pruebas simuladas; captura/espera satisfactoria en el N100 pendiente.** No es una modificación
del firmware, del controlador 0.2.2 ni del PLG. No se ha usado con el array activo.

## Motivo y alcance

En la restauración comprobada volvió el puerto serie antes que todos los HDD.
La pausa fija de 15 segundos terminó con dos discos todavía ausentes; una consulta
posterior confirmó todos y STOPPED. El indicador complete del controlador de
restauración acredita la flash y el puerto, no el almacenamiento. Esta herramienta
añade una condición separada antes de devolver el equipo al uso normal.

1. Con array detenido, discos presentes y daemon conectado/reciente, capturar el
   inventario ANTES de detener el servicio y entrar en BOOTSEL.
2. Ejecutar el mantenimiento con sus propias protecciones y copia recuperable.
3. Solo si se confirma el retorno del programa, arrancar el daemon.
4. Esperar con el inventario capturado. Declarar listo solo tras tres muestras
   consecutivas correctas, separadas por dos segundos, con plazo por defecto de
   120 segundos. Salida 0 significa listo; 2, plazo agotado.
5. Revisar también Principal y las asignaciones antes de iniciar el array manualmente.

La espera compara TODOS los discos físicos capturados (incluidos NVMe y cualquier
USB de arranque visible como disk), sin depender de letras /dev/sdX ni orden.
Prefiere WWN; si falta, exige serie más modelo normalizados por espacios y caja.
Un identificador ausente o duplicado impide capturar. Durante la espera, discos
faltantes, adicionales, ambiguos o sin identificación impiden declarar listo.
No se rebaja de WWN a serie después del reinicio ni se sustituye el inventario
por uno nuevo cuando faltan discos.

También exige exactamente STOPPED, PID vivo con el comando del daemon esperado,
la misma versión del daemon, estado JSON de hasta 15 segundos sin fecha futura,
serie CONNECTED sin fail-safe y último envío de hasta 10 segundos. Una consulta
fallida reinicia la cuenta de muestras estables; no se interpreta como éxito.
La espera puede agotar el plazo si hay un problema independiente de conectividad
serie o un disco con identificadores de puente no estables: se revisa el caso,
no se ignora ni reasigna automáticamente.

## Uso futuro en mantenimiento

Estos son los dos puntos de integración, no una orden de comenzar mantenimiento
con el array activo. El directorio privado debe existir y las rutas ser nuevas.

```sh
# Antes de detener el daemon/entrar en BOOTSEL, con array STOPPED:
python3 tools/wait_for_storage.py --capture DIRECTORIO_PRIVADO/disks-before.json

# Después del retorno confirmado del programa y del arranque del daemon:
python3 tools/wait_for_storage.py --wait DIRECTORIO_PRIVADO/disks-before.json \
  --timeout 120 --report DIRECTORIO_PRIVADO/storage-result.json
```

La referencia se escribe con permisos 0600 y sin sobrescribir. Contiene
identificadores privados: no publicarla, ni incluirla en commits o artefactos CI.
El informe muestra recuentos/condiciones, no series. Tampoco se sobrescribe.
No abre el puerto serie, no ejecuta SMART, no monta volúmenes, no arranca/detiene
servicios o arrays, ni aplica GPIO/reset/firmware. Usa consultas lsblk, proc y
archivos de estado. No sustituye a la comprobación de montajes del controlador
antes de escribir flash. Un resultado listo no acredita integridad de archivos,
paridad, montaje correcto de cada volumen ni seguridad ante corte eléctrico.

## Pruebas y estado

Las 24 pruebas usan inventarios y reloj artificiales: cambios de letras/orden,
WWN frente a serie de puente, normalización, identificadores ausentes/duplicados,
discos tardíos, error transitorio del array, tres muestras estables, sustitución o
adición de discos, array activo, estado antiguo/futuro, fail-safe/desconexión,
PID, versión distinta, plazo agotado, referencia inválida, permisos y no sobrescritura.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src/unraid \
  python3 -m unittest discover -s tests -p test_storage_readiness.py -v
```

Pendiente: comprobar captura y espera en Linux/Unraid con los identificadores
reales durante una sesión acordada; después incorporar esos puntos a los bloques
de mantenimiento que sustituyen la pausa fija. No se han ejecutado esas órdenes
en el servidor ni se declara cerrada la validación física de esta mejora.

## Primer preflight en Unraid y zram, 2026-12-10

La captura real se canceló antes de crear la referencia porque lsblk informa
zram0 como TYPE=disk, sin modelo, serie ni WWN. La consulta del kernel confirmó
su enlace a /sys/devices/virtual/block/zram0. Estaban presentes los seis discos
persistentes y el daemon seguía activo con el array STOPPED. No se entró en REPL,
no se ejecutó el candidato OLED y no se escribió firmware por ese bloque.

La herramienta 0.1.1 excluye solo nombres zram seguidos de dígitos cuya ruta de
/sys/class/block resuelva exactamente al directorio virtual correspondiente del
kernel. No basta el nombre, tamaño cero, TYPE=disk o falta de identificadores.
Si sysfs no puede comprobarse, se mantiene la exigencia de identidad; ningún
otro dispositivo virtual o disco físico sin ID se omite por esta corrección.
También se excluye un zram configurado de tamaño no cero: sigue siendo memoria,
no un disco persistente que deba volver tras BOOTSEL. La referencia continúa
requiriendo al menos un disco persistente y no acepta duplicados.

Siete regresiones nuevas cubren el inventario de seis discos más zram tipado
como disk, zram configurado, nombres semejantes, rutas físicas, sysfs ausente o
roto, discos físicos de tamaño cero y un inventario compuesto solo por zram.
No se publican las series/WWN ni la referencia de producción. La captura y espera
completas deben repetirse en el host antes de interrumpir el daemon.

## Captura y espera comprobadas en Unraid, 2026-12-10

La revisión 0.1.1 capturó seis discos y completó tres muestras estables en
4,02 s. Después del primer arranque OLED en RAM, la misma referencia completó
la espera de seis discos, STOPPED y daemon reciente en 8,03 s, sin ausentes o
adicionales. Se cierra esa captura/espera real observada, no todas las pruebas de
desconexión o almacenamiento. El bloque RAM invocó la herramienta; no se modifica
por ello el instalador ni se arranca el array automáticamente.

La misma revisión completó también las esperas tras instalar main.py y tras
reiniciar la RP2040 para comprobar su arranque automático, el 2026-12-10: seis
discos, tres muestras estables, STOPPED y daemon reciente, en 8,03 s. La OLED
actualizada y los ventiladores regulando fueron confirmados por el mantenedor,
por separado del estado host. Véase [OLED-RECOVERY.md](OLED-RECOVERY.md).
