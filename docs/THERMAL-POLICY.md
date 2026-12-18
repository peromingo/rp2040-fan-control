# Política experimental de fuentes térmicas (paso 10)

Propuesta para una versión posterior a v0.8.2. La implementación de referencia
está en `tools/thermal_policy.py`. Se ejecuta con datos simulados y se comprueba
con el `FanController` de v0.8.2. El módulo queda fuera del PLG distribuido.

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
