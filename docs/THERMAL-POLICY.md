# Política experimental de fuentes térmicas (paso 10)

Propuesta para una versión posterior a v0.8.2. La implementación de referencia inicial estaba en `tools/thermal_policy.py`; ahora el modelo compartido está en `src/unraid/fan_control/thermal_policy.py`. Se ejecuta con datos simulados y se comprueba
con el `FanController` de v0.8.2. La versión experimental inicial quedaba fuera del PLG distribuido; la integración posterior se documenta al final.

## Evidencia y decisión

En la captura pasiva de 120 minutos del ST1000NX hubo 1438 tomas, 306 en reposo,
299 con el aviso SMART y 297 en ambas condiciones. El aviso apareció 15 s tras
observar reposo y desapareció entre 0 y 5 s después de observar actividad. FAN1
mantuvo PWM y objetivo al 38 %, con las temperaturas válidas restantes.
Los datos provienen de dos cachés y el resultado corresponde a esa unidad.

Se propone conservar la regulación por máximo de las fuentes válidas de cada
ventilador. Se añade una distinción explícita entre reposo, falta de lectura,
caducidad, ausencia e inventario sin verificar. La ausencia de una lectura
mientras hay evidencia fiable y reciente de reposo se presenta como información.

## Reglas de decisión

| Situación del HDD | Estado | Temperatura utilizable | Aviso individual |
| --- | --- | --- | --- |
| Identidad presente y muestra SMART válida reciente | `valid` | Sí, valor medido | No |
| Presente, sin lectura reciente y reposo confirmado reciente | `standby` | No | No, estado informativo |
| Presente y sin lectura, con actividad confirmada reciente | `active_no_temperature` | No | Sí |
| Presente y sin lectura, con estado de energía desconocido o caducado | `unknown_no_temperature` | No | Sí |
| Presente y muestra antigua, con reposo sin confirmar | `stale` | No | Sí |
| Presente, muestra reciente con valor inválido | `invalid` | No | Sí, incluso si hay evidencia de reposo |
| Ausencia confirmada por identidad | `absent` | No | Sí |
| Presencia sin verificar | `unverified` | No | Sí |

La antigüedad máxima propuesta es de **30 s**, tanto para la temperatura como
para la evidencia de energía. Equivale a tres intervalos nominales de lectura
SMART (10 s). Se mide desde el instante real de adquisición mediante un reloj
monotónico. A partir de 30 s, o con una marca temporal futura o inválida, la
observación caduca. Volver a consultar una caché no renueva ese instante.
Una lectura fallida sustituye inmediatamente el resultado anterior; una muestra
antigua se conserva únicamente como información de caducidad.

Se admite el rango de HDD de -20 a 100 °C y el de CPU de -20 a 120 °C, excluyendo
el cero usado como posible valor centinela en la configuración existente y los
valores no numéricos, booleanos o no finitos. La CPU se usa solo en los grupos
que la tienen configurada y se somete al mismo límite de antigüedad.

El reposo exige presencia confirmada por modelo y serie y evidencia fiable del
estado de energía. Un estado desconocido, ambiguo o caducado conserva el aviso.
Si existe una lectura SMART válida reciente, se utiliza incluso ante una
indicación de reposo contradictoria. La evaluación conserva la clasificación
individual de la lectura; un valor caducado durante el reposo sigue identificado
como caducado y queda excluido del máximo del grupo.

| Situación del grupo | Política de ventilación |
| --- | --- |
| Una o más temperaturas válidas | Máximo de las lecturas válidas seleccionadas, con curva, modo, histéresis y rampas actuales |
| Pérdida parcial, con alguna fuente válida | Las fuentes restantes siguen regulando; los avisos indican el motivo de la pérdida |
| Todos los HDD en reposo, con CPU configurada válida | Regula con la CPU |
| Ninguna fuente válida, incluido reposo de todos los HDD | Temperatura de grupo `None`, aviso de grupo y orden inmediata del 100 % |
| Temperatura válida que alcanza el límite de alerta | Orden inmediata del 100 %, también en SILENT |
| Recuperación de lectura válida | Vuelve al máximo válido y a la regulación normal con rampa de bajada |

FAN1 y FAN2 se evalúan independientemente. Las protecciones existentes de enlace
serie, firmware, modos de ventilación y alertas conservan su propio funcionamiento.
Las temperaturas caducadas nunca son una fuente de regulación. Se mantiene la
protección verificada de v0.8.2 ante pérdida total, incluso si las fuentes están
legítimamente en reposo. Así se evita depender de una temperatura histórica como
única evidencia térmica.

## Simulaciones realizadas

El comando de prueba, desde la raíz del repositorio:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src/unraid python3 -m unittest discover -s tests -p test_thermal_policy.py -v
```

22 pruebas unitarias, con escenarios parametrizados, verifican la clasificación
individual, límites de caducidad, datos inválidos, CPU opcional, independencia de
los grupos y el comportamiento de la curva y las protecciones existentes.

| Ensayo | Resultado esperado y comprobado |
| --- | --- |
| Tres ciclos de reposo/actividad con duraciones similares al ST1000NX | FAN1 mantiene el 38 %; reposo confirmado sin aviso individual; aviso durante la transición activa sin temperatura y retirada al recuperar |
| Pérdida parcial y lectura caducada | Temperatura máxima de las fuentes restantes; aviso correspondiente |
| Pérdida total de FAN1 | Orden 100 % inmediata; FAN2 permanece al 33 % |
| Restauración de FAN1 | 90, 80, 70, 60, 50 y 40 % hasta el objetivo, sin avisos |
| Todos los HDD en reposo | 100 % inmediato si no hay CPU válida; CPU válida regula el grupo cuando está seleccionada |
| Alerta térmica | 100 % inmediato pese al modo SILENT |

## Siguiente comprobación en el N100

La siguiente etapa es contrastar esta política mediante observación pasiva con
`v0.8.2` en funcionamiento. Antes de conectarla al bucle de control, hace falta
obtener evidencia por disco de identidad, resultado de lectura y antigüedad de
la muestra, y contrastar el estado de energía. El snapshot actual solo ofrece
la temperatura máxima de cada grupo y avisos, por lo que la antigüedad individual
requiere instrumentación o una fuente que conserve ese dato. La lectura de
cachés por sí sola puede dejar el estado de energía como desconocido.

La captura pasiva comparará el diagnóstico propuesto y el PWM real comandado
por v0.8.2, sin emitir nuevas consultas SMART, órdenes de energía ni comandos
serie. El paso 13 conserva la evaluación de fuentes de Unraid y SMART y su
latencia. La aceptación de los límites propuestos y la integración del nuevo
control quedan sujetas al resultado de estas pruebas sobre el equipo real.

El observador `tools/observe_thermal_policy.py` lee `config.json`, `status.json`,
`history.json`, `var.ini` y las cachés `disks.ini` y `devs.ini`. El informe CSV se
guarda en `/run` con permisos privados. Ocho pruebas de captura con archivos
sintéticos comprueban las identidades, el análisis INI, los estados discrepantes,
los avisos y la conservación exacta de los archivos fuente. El observador indica
por separado la evaluación conservadora y lo que decidiría la política si el
estado de energía mostrado por una caché reciente se confirmara. La fecha del
archivo completo es una condición necesaria de esa hipótesis, y la edad de la
lectura individual sigue pendiente de instrumentación. El resumen muestra los
PWM y objetivos reales del daemon, los modos, los estados de serie y fail-safe,
y la continuidad del histórico y la configuración. Se propone observar 120
minutos a intervalos de 5 s con el array iniciado.

## Instrumentación SMART individual del daemon

El candidato de plugin `0.8.2-rc1-smart-telemetry` mide las consultas SMART
que ya realiza el daemon. El mapa de temperaturas usado en la regulación
conserva su comportamiento, incluida la desaparición inmediata del valor de
un disco cuando falla su consulta. No se aplica todavía la política experimental.

Cada ciclo de medición registra, por identidad persistente (modelo y serie), el
instante monotónico al comenzar y terminar la lectura SMART existente. El
archivo `/var/run/rp2040-fan-control/smart-telemetry.json` se reemplaza
atómicamente, con permisos `0600`, después de publicar el estado y el histórico.
Contiene el PID, la versión, la sesión del histórico y sendas marcas de tiempo
monotónica y de calendario del snapshot. La prueba en el N100 deberá comprobar
su coincidencia con el daemon y la sesión activos y la frescura del snapshot.

| Campo individual | Significado |
| --- | --- |
| `state` | `pending` antes de una adquisición, `valid` si se aceptó la lectura, `no_temperature` si la lectura no devolvió un valor válido, `not_detected` si la identidad no se resolvió durante la detección |
| `temperature_c` | Lectura válida del último ciclo, o `null` |
| `reading_age_seconds` | Tiempo desde el comienzo de la consulta que aportó la lectura válida del último ciclo; `null` si no existe |
| `result_age_seconds` | Tiempo desde la finalización de la consulta o desde la detección que no resolvió la identidad |
| `read_duration_seconds` | Duración de la consulta SMART del ciclo, o `null` si no se realizó |
| `last_valid_temperature_c` / `last_valid_age_seconds` | Última adquisición correcta en la misma instancia del daemon y su edad, conservadas con fines de diagnóstico |

Se usa el inicio de la consulta como referencia conservadora dentro de la
ventana de adquisición del host. El firmware del disco o el puente USB puede
entregar su propia temperatura almacenada; su antigüedad interna sigue sin
conocerse. La edad aumenta entre publicaciones del snapshot. Una nueva consulta
fallida jamás renueva la edad de la última lectura correcta. El reloj monotónico
evita que los ajustes del reloj de calendario cambien estas edades.

La instrumentación no emite consultas SMART adicionales ni operaciones de energía,
no cambia las curvas ni el protocolo del RP2040 y no requiere cambios en el
firmware. El diagnóstico se conserva únicamente en el runtime en RAM; sus
fallos de escritura se aíslan del estado principal y del histórico. La lectura
privada de este archivo no se incorpora al endpoint de la WebUI.

Diez pruebas nuevas simulan adquisición secuencial con tiempos distintos,
lectura caducada, consulta fallida, identidad sin detectar, reaparición con
ruta de dispositivo distinta, pérdida total de fuentes y restauración. Se ha
verificado el bucle real del daemon con serie, CPU, SMART y estados de disco
simulados. FAN1 alcanza el 100 % al perder todas sus fuentes, FAN2 mantiene
su objetivo y la recuperación usa la rampa existente. Un fallo simulado de
publicación del diagnóstico deja operativos el histórico y los envíos serie.

La siguiente prueba en el N100 contrastará la edad medida en este archivo con
las cachés de Unraid y los avisos y PWM del daemon. La clasificación de reposo y
la caducidad que modificarían el control se evaluarán con esos datos.


## Integración de la política con las edades SMART reales

La prueba física de Smart Telemetry del 2026-12-18 registró 1408 tomas válidas
en dos horas, 32 omitidas y 664 resultados distintos por HDD. En el ST1000NX,
767 de las 768 tomas sin SMART coincidieron con el reposo indicado por la
caché. La última temperatura válida alcanzó 1622,82 s de edad; ninguna
lectura actual válida de ningún HDD alcanzó 30 s. Se verificaron la regulación,
la conexión serie y la continuidad del histórico.

El candidato `0.8.2-rc2-thermal-policy` incorpora el mismo módulo de decisión
previamente simulado a `src/unraid/fan_control/thermal_policy.py`. En cada
ciclo, evalúa los resultados SMART de la última adquisición con su instante
monotónico de inicio, tras finalizar las consultas de discos y recopilar los
datos de pantalla que pueden bloquear. La planificación de SMART usa también
el reloj monotónico. Una lectura de edad igual o superior a 30 s queda excluida
del máximo del grupo. Una consulta fallida deja el valor anterior disponible
para diagnóstico exclusivamente. Un resultado sin identidad resuelta se trata
como presencia sin verificar. La lectura válida de CPU se evalúa únicamente en
los grupos que la tienen configurada para decidir la ventilación. Las rampas,
la histéresis y el fail-safe serie mantienen su implementación.

Los avisos de la WebUI, el PWM, el histórico y los valores de disco enviados a
la OLED se originan en la misma evaluación. El diagnóstico privado añade
`policy_state`, `policy_temperature_c` e `policy_monotonic_timestamp`, que
permiten contrastar la decisión de control con la edad real y el último
resultado SMART. El resultado SMART `valid` puede coexistir con la decisión
`stale` cuando ha caducado al evaluar el grupo. El candidato conserva las
consultas existentes y sus intervalos, sin comandos de energía adicionales.

La adquisición USB de este montaje aún no permite acreditar el estado de
energía por disco. El control deja la evidencia de energía como desconocida;
con una lectura ausente conserva el aviso de reposo sin confirmar. La rama de
reposo confirmado del modelo sigue cubierta por simulaciones y se habilitará
cuando se valide una evidencia fiable. La caché permanece como indicación
observacional. Con una fuente válida restante, el grupo sigue regulando; con
cero fuentes válidas ordena el 100 % en el ciclo de control.

El bucle real simulado comprueba que una consulta lenta puede caducar una
fuente parcial o todas las de FAN1 mientras FAN2 regula, que la recuperación
respeta la rampa, que se suma el tiempo de adquisición de los datos de OLED,
que una CPU válida sigue disponible si caducan todos los HDD y que un salto
del reloj de calendario no retrasa la adquisición SMART. Se verifican además
la pérdida y recuperación de fuentes, el histórico y el contrato de los
paquetes OLED con el firmware simulado.

Queda probar este candidato en el N100. La versión estable 0.8.2 y el firmware
instalado permanecen como referencia de recuperación.
