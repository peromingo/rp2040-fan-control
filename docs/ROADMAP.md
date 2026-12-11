# Orden de trabajo y seguimiento

Actualizado: 2026-12-10. Esta tabla conserva la numeración acordada para poder
referenciar cada paso. Un estado completado se limita a su criterio y evidencia;
no equivale a aprobación de una versión estable.

**Completado**: existe evidencia para ese alcance. **En curso**: preparación parcial,
con verificaciones necesarias abiertas. **Pendiente**: falta trabajo o verificación. Las propuestas de mejora no son funciones implementadas.

| Orden | Paso | Criterio de finalización | Estado |
| --- | --- | --- | --- |
| 1 | Validar RC3 en el entorno de pruebas sin RP2040 | Actualizar RC2, desinstalar/reinstalar conservando configuración y logs, y reiniciar con ENABLE ausente. No incluye instalación limpia de RC3. | Completado |
| 2 | Actualizar RC3 en el entorno con RP2040 real | Paquete y configuración verificados; comunicación serie, temperaturas, modos y refresco de WebUI operativos. | Completado |
| 3 | Reiniciar con RC3 y ENABLE presente | Reinicio real, arranque automático, un proceso observado, estado reciente y serie conectada, sin recuperación pendiente. | Completado |
| 4 | Registrar los resultados de RC3 | Actualizar validación, tareas, README y notas del candidato con las pruebas comunicadas y sus límites. | Completado |
| 5 | Preparar el candidato de firmware | Conservar una copia recuperable del firmware instalado y un procedimiento de restauración; definir compatibilidad con FAN1/FAN2, OLED, botón, protocolo y líneas SATA. | Recuperación de la misma imagen completada el 2026-12-03; preparación específica de candidatos y espera de SATA en curso |
| 6 | Corregir la seguridad del firmware | Manejar entradas defectuosas, errores y bloqueos, establecer salida segura y evaluar watchdog de hardware considerando los efectos de reiniciar la placa. Generar un candidato separado; habilitar WDT solo después de validar el efecto del reset sobre SATA. | En curso — safety-rc2 separado con contrato de tramas revisado; equivalencia completa, WDT y validación física pendientes |
| 7 | Validar el firmware corregido | Simulaciones y después pruebas controladas de arranque, errores, bloqueo, comunicación y recuperación; comprobar ambos canales, OLED, botón y efectos sobre la secuencia SATA. | En curso — 59 pruebas simuladas (32 RC1 + 27 RC2); ejecución del candidato en MicroPython y hardware pendientes |
| 8 | Añadir confirmación serie e identidad | Diseñar y probar ACK, versión e identificador de placa, adaptar el daemon y distinguir enviado de aceptado, manteniendo una estrategia de compatibilidad. Un ACK no mide RPM. | En curso — identity-rc1 añade consulta de versión como parche separado sobre la copia real; 21 simulaciones, preparación AST local y 18 comprobaciones del addon en MicroPython Unix; sin prueba en placa ni ACK |
| 9 | Completar pruebas físicas aplazadas | Desconexión/reconexión del RP2040 y pérdida parcial/total de fuentes térmicas, con observación física y recuperación. Usar primero firmware corregido y validado. | Pendiente |
| 10 | Definir la política de sensores perdidos | Distinguir standby, lectura antigua, sensor ausente y disco activo sin temperatura. Simular alternativas antes de cambiar la política actual de fuentes válidas restantes. | Pendiente |
| 11 | Añadir histórico gráfico | Mostrar temperaturas, objetivos y comandos de FAN1/FAN2 con límites de memoria y retención; evitar escrituras frecuentes en el USB de arranque. | Pendiente |
| 12 | Configurar curvas en la WebUI | Exponer parámetros existentes con validación, límites de protección, copia y reversión. Las rampas y la histéresis ya existen. | Pendiente |
| 13 | Evaluar las temperaturas de Unraid | Comparar discos.ini con SMART, antigüedad, cobertura, standby y latencia; decidir si una solución híbrida mantiene la respuesta térmica necesaria. | Pendiente |
| 14 | Preparar una versión estable | Cerrar seguridad y pruebas necesarias, revisar compatibilidad, licencias, privacidad, alcance de instalación limpia y PR; decidir canales y publicación por separado. | Pendiente |

Las notas fechadas anteriores al 2026-12-03 conservan estados históricos; para
el estado actual, consultar la tabla y las evidencias del 2026-12-10 al final.

## Reglas para actualizar esta tabla

- Registrar fecha, candidato y alcance en [VALIDATION-RC3.md](VALIDATION-RC3.md) o en
  el informe del futuro candidato antes de dar por cerrada una prueba.
- Mantener separados el ciclo normal, las simulaciones y los ensayos físicos.
- Añadir tareas si aparece un fallo o un requisito nuevo, sin convertir propuestas
  en funciones existentes.
- Las mejoras de los pasos 10–13 pueden ir en versiones posteriores. No es necesario
  incluirlas todas para una primera versión estable; sí cerrar los requisitos de
  seguridad y validación que correspondan a esa versión.
- Actualizar documentación no cambia PLG, firmware, servidores ni el canal preview.

Las ideas de watchdog, protocolo con confirmación, histórico y lectura de Unraid se
contrastaron con [Fanbridge](https://github.com/RoBroLabs/fanbridge). No se ha integrado
su código ni su firmware. Su controlador documentado de un canal no sustituye
directamente al montaje de dos canales y OLED de este proyecto.

La evidencia detallada está en [VALIDATION-RC3.md](VALIDATION-RC3.md); los requisitos
de publicación, en [PUBLICATION-CHECKLIST.md](PUBLICATION-CHECKLIST.md).

La preparación del paso 5 se detalla en [FIRMWARE-PREPARATION.md](FIRMWARE-PREPARATION.md).
La referencia histórica verificada no se presenta como una nueva copia del dispositivo.

El 2026-11-27 una lectura directa mostró que el programa real difiere de la
referencia histórica; supera la declaración inicial de continuidad. Se verificaron
13 archivos dentro y fuera del equipo y se identificó MicroPython 1.29.0. Se
recuperó el servicio mediante reejecución del programa existente, sin grabar el
candidato. La comparación y los límites están en
[FIRMWARE-READBACK-REVIEW.md](FIRMWARE-READBACK-REVIEW.md).

El candidato [safety-rc1](../firmware/candidates/safety-rc1/README.md) solo está
validado con periféricos simulados. No sustituye a la referencia, no modifica el
PLG y no habilita el watchdog de hardware. El bloqueo completo del programa y la
seguridad del reset sobre SATA siguen abiertos.

El [candidato safety-rc2](../firmware/candidates/safety-rc2/README.md) resuelve el
contrato de entrada: arranque exacto de cuatro páginas al 100 %, trama normal de
ocho páginas con modo obligatorio, rechazo sin truncamiento y límite de 512 bytes.
El código anterior se conserva. Esto no cierra equivalencia funcional completa,
recuperación ni pruebas físicas de los pasos 5–7.

La [preparación de imagen de recuperación](FIRMWARE-RECOVERY-RUNTIME.md) conserva
separadas la inspección offline del UF2 y las pruebas físicas aún pendientes.
No se han ejecutado las líneas GPIO del ejemplo del fabricante en el servidor.

La [prueba del 2026-11-30](FIRMWARE-RECOVERY-VALIDATION.md) completó el ciclo de
entrada/salida BOOTSEL por software y lectura verificada de flash. No se confunde
con una recuperación de un intérprete averiado ni con una restauración escrita.

La copia completa externa pasó checksum, estructura UF2 y comparación offline:
región oficial del intérprete y 13 archivos del readback coinciden byte por byte.
Se completa esa parte del respaldo; la entrada independiente se comprobó después
con el botón físico. El paso 5 sigue en curso por la restauración escrita pendiente.

## Detalle de respaldo y recuperación del paso 5

| Orden | Trabajo | Estado y alcance |
| --- | --- | --- |
| 5.1 | Identificar intérprete y programa real | Completado: MicroPython 1.29.0/RPI_PICO y main.py distinto de la referencia histórica. |
| 5.2 | Copiar archivos de aplicación | Completado: 13 archivos verificados dentro y fuera del equipo. |
| 5.3 | Preparar intérprete de recuperación | Completado: imagen oficial inspeccionada y todos sus bytes de payload coincidentes con el volcado. |
| 5.4 | BOOTSEL por software y copia completa | Completado: entrada desde MicroPython, flash completa leída/verificada, copia externa inspeccionada y retorno al programa. |
| 5.5 | BOOTSEL independiente del intérprete | Completado: botón físico de la X4 detectado sin orden REPL, retorno por picotool y recuperación del servicio el 2026-11-30. |
| 5.6 | Probar restauración por escritura | Completado el 2026-12-03: lectura previa idéntica, carga verificada, segunda lectura idéntica y retorno; recuperación posterior de los discos confirmada. |
| 5.7 | Esperar recuperación de almacenamiento | Herramienta preparada con 24 pruebas simuladas; espera por identidad persistente, STOPPED y daemon reciente. Captura y espera reales comprobadas en el primer ensayo OLED en RAM; integración general y otros escenarios pendientes. |
| 5.8 | Recuperación aislada de OLED | oled-recovery-rc1 con 26 pruebas CPython y 16 checks MicroPython Unix simulados. Completadas recuperación manual y automática ante excepción I2C simulada, conservación de apagado, instalación permanente y arranque desde main.py tras reinicio MCU. Observación prolongada y fallos eléctricos reales pendientes. |
| 5.9 | Controles OLED en el plugin | Órdenes y RC4 instalados, arranque persistente y seis discos comprobados. Prueba visual: ON/RECOVER correctos, OFF congela imagen. Powerfix pasa las cuatro acciones visuales en RAM y recupera seis discos; instalación y arranque persistentes pendientes. Ver [incidencia](../firmware/candidates/oled-powerfix-rc1/README.md). |
| 5.10 | Gráficos y animaciones OLED | Propuesta pendiente: resumen con barras, histórico acotado en RAM e indicador de datos nuevos; animaciones opcionales después de medir carga. Separado del histórico WebUI y del ensayo de órdenes; ver [propuesta](OLED-VISUALS.md). |

Estos resultados no instalan el candidato safety ni habilitan WDT de hardware.
La revisión física de placa y las garantías eléctricas de reset/SATA siguen sin
calificar; un ciclo funcional no cubre fallos de alimentación ni todos los bloqueos.

El [controlador experimental de restauración](FIRMWARE-RESTORE-PROCEDURE.md) corrige
los supuestos de identidad/estado detectados en el intento del 2026-12-01. No se
había escrito flash; el programa y la detección de discos se recuperaron. Se exige
primero un ensayo real sin escritura de la revisión corregida, separado de 5.6.

El preflight posterior identificó soportes tmpfs auxiliares, que la revisión 0.2.1
admite sin excluir los posibles volúmenes de datos hijos. No se accedió a la placa
en ese preflight cancelado; ensayo real sin escritura y 5.6 siguen pendientes.


El ensayo 0.2.1 sí entró en BOOTSEL, pero se canceló en la identificación por un
filtro --ser incorrecto. No se escribió flash. Recuperación manual sin ese filtro,
servicio, detección de discos y posterior arranque del array confirmados por el
usuario. Causa revisada en picotool 2.3.1 y corregida en el controlador 0.2.2;
44 pruebas simuladas. El ensayo físico completo sin escritura sigue pendiente,
así como 5.6. Esta corrección no modifica el PLG ni el firmware instalado.


## Resultado del 2026-12-03 y siguiente incremento

La [restauración de la misma copia](FIRMWARE-RECOVERY-VALIDATION.md) completa 5.6.
Los HDD reaparecieron después de la pausa fija; añadir espera acotada por
identificadores persistentes y estado STOPPED es una tarea pendiente del bloque
de mantenimiento, no una función implementada por el firmware.

El [candidato identity-rc1](../firmware/candidates/identity-rc1/README.md) prepara
la parte de versión del paso 8 sin incorporar los cambios safety. Se genera
localmente sobre la copia privada actual, conserva su AST original y no se
instala ni ejecuta. Son 21 pruebas simuladas de la ampliación y del preparador.
ACK, integración del daemon, ejecución en MicroPython y hardware siguen pendientes.

## Validación aislada y espera preparadas, 2026-12-03

El addon identity-rc1 pasó [18 comprobaciones en MicroPython Unix](IDENTITY-MICROPYTHON-VALIDATION.md).
No se ha ejecutado el programa privado completo ni validado USB CDC de RPI_PICO.
La [herramienta de espera](STORAGE-READINESS.md) está implementada aparte del
controlador de flash, con 24 pruebas simuladas; validación en Unraid e integración
en los bloques de mantenimiento pendientes. No se ha interrumpido el NAS.

## Recuperación OLED y controles, 2026-12-10

La [evidencia OLED](OLED-RECOVERY.md) registra el incidente inicial, prueba RAM,
recuperación manual (765 ms), recuperación automática ante excepción software
(30 760 ms con backoff), conservación del apagado y aislamiento en comparaciones
antes/después. Se completaron instalación permanente con lectura verificada y
reinicio de la RP2040 arrancando desde main.py; el usuario confirmó páginas con
datos actualizados y ventiladores regulando. Seis discos estables, STOPPED y daemon
reciente en tres muestras después del reinicio; espera de 8,03 s sin error.

El primer intento de ejecución tras instalar dejó OLED_Direct y PWM máximo pese
a CONNECTED del host. No cuenta como arranque válido; su causa exacta no está
confirmada. El arranque correcto se observó después y se comprobó con reinicio.
No se promociona el PLG ni el firmware a estable. Observación prolongada y fallos
eléctricos reales permanecen pendientes.

La [espera de almacenamiento 0.1.1](STORAGE-READINESS.md), con exclusión de zram
comprobada por sysfs, funcionó en captura y recuperación de estas sesiones. Su
integración general y escenarios de fallos adicionales siguen abiertos.

Siguiente incremento: [controles OLED](OLED-CONTROLS.md), con Recuperar OLED y
Apagar/Encender OLED. La versión instalada aún no expone esas órdenes por serie;
no implementar el botón mediante REPL ni reinicio del firmware.

El candidato de [órdenes OLED](../firmware/candidates/oled-controls-rc1/README.md)
implementa consulta de capacidad/estado, recuperación y encendido/apagado explícito
con confirmación diferenciada. Está preparado y simulado, no instalado. Mantener
separado este alcance de la recuperación OLED ya comprobada en hardware.

La integración de botones OLED se prepara en 0.8.0-source-rc4-oled-buttons, sin
cambiar RC3 retenido ni preview. La prueba RAM UART del firmware pasó; el retorno
al instalado con páginas actualizadas, ventiladores regulando y seis discos se
confirmó. No se observó el OFF/ON visual y no se marca esa parte como cerrada.
