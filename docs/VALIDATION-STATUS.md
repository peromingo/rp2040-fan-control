# Estado de validación y tareas pendientes

Actualizado el 2026-12-17. La [versión estable **v0.8.1**](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.1) quedó publicada y verificada desde Unraid en el equipo de validación con Intel N100. La [prerelease **0.8.0-source-rc7-status-display-r1**](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.0-source-rc7-status-display-r1) se distribuye por descarga directa. La actualización y el arranque automático se probaron en la unidad con RP2040. La instalación limpia, el reinicio deshabilitado y la vuelta a RC3 se probaron en otro entorno Unraid. RC2 continúa publicada como [prerelease](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.0-source-rc2) y en el canal preview.

## Alcance de la evidencia

Se distinguen las comprobaciones automáticas del repositorio y los resultados funcionales comunicados por el mantenedor durante las pruebas manuales. Estas últimas se realizaron en un entorno con RP2040 y en otro de pruebas sin RP2040. No constituyen una certificación de compatibilidad con todas las versiones de Unraid, revisiones de placa o situaciones de fallo.

Este resumen no incluye logs, capturas de los servidores, direcciones de red, nombres de equipos, identificadores de discos, PID ni hashes de configuraciones locales. Los hashes siguientes identifican exclusivamente paquetes públicos.

## Paquetes de referencia

| Paquete | SHA-256 | Alcance |
| --- | --- | --- |
| Estable 0.8.1 | `f723c6421821a143345edef8c99fabfa02b10a8505048bb946c83edb08f08d71` | PLG instalado y verificado en el N100. El canal estable devolvió los mismos bytes al comprobar actualizaciones desde Unraid. |
| RC7 probado en Unraid 7.4.1 | `26e59572d981c0b95bd3ce51aa74ed626938ae55cdd76410e7d2dba488662554` | Actualización, arranque habilitado, instalación limpia, reinicio deshabilitado y vuelta a RC3. |
| RC3 probado en ambos entornos | `c47776550584061234187ee419c58c4d52353b60d3fb6062e8e325a8ead3d9f2` | Actualización, reinstalación y reinicios con/sin ENABLE; pruebas funcionales con RP2040. |
| RC2 generado desde el código fuente | `1bfa566f2d378fe25831b87dae5c4753ba095c65cdfe058d007d5cbce935d273` | Base de las pruebas del candidato RC2. |
| RC2 publicado con metadatos preview | `117be7d210f87bb6041089835d142efd8455f7590edb462ace5928c27400bdfa` | PLG de la prerelease; usado en la instalación limpia y como destino de la actualización desde Plugins. |
| RC1 original | `69c17dbf3daad74054eaa5f7da914f8156f140fc252cedb0b986ea8cd4971065` | Versión anterior real utilizada para preparar el origen de la prueba de actualización. |
| RC1 adaptado para probar la actualización | `f68b683cf5bb6303ff4b2a65b9f3d4ac09ad1c5fa6e83ce8f52fbc809c00f1bd` | Conserva versión, payload y bloques ejecutables de RC1; adapta únicamente nombre interno y pluginURL. No es una release adicional. |

Nombre de archivo conservado: `rp2040-fan-control-webui-integration-serial-v2-auditfix19.plg`. La versión se obtiene de la cabecera PLUGIN, no del nombre del archivo.

El RC2 publicado añade pluginURL y normaliza el nombre interno a `rp2040-fan-control`. El verificador comprueba que revertir solo esos metadatos restaura exactamente el RC2 fuente. Sus scripts y payload son idénticos; no se atribuye a los candidatos históricos auditfix21–24 la correspondencia del nuevo generador.

## Validación actual de RC3

El [informe de RC3](VALIDATION-RC3.md) registra las comprobaciones manuales de noviembre de 2026: actualización en ambos entornos, desinstalación/reinstalación conservando datos en el entorno de pruebas, reinicio real sin ENABLE y reinicio real con ENABLE, además de WebUI, modos y comunicación serie con hardware real.

La [CI de push](https://github.com/peromingo/rp2040-fan-control/actions/runs/43328020604) y la [CI de PR](https://github.com/peromingo/rp2040-fan-control/actions/runs/43328028406) del candidato RC3 fueron correctas: 98 pruebas por entorno Python 3.11/3.12, PHP/shell, auditorías, construcción reproducible y arranque simulado. Debe comprobarse la CI de cada nueva revisión.

La unidad con hardware comenzó la validación del candidato OLED el 2026-12-10.
La [evidencia inicial](OLED-RECOVERY.md) y la [comprobación posterior de RC4 con la
corrección de apagado](../firmware/candidates/oled-powerfix-rc1/README.md) separan
los resultados. Los candidatos
las pruebas posteriores del firmware con protecciones safety están en el apartado de integración con OLED Powerfix. La [variante de Identity sobre Safety + OLED Powerfix](#identidad-serie-en-safety--oled-powerfix) se ha validado en placa. La instalación limpia comprobada corresponde a RC2, no se atribuye automáticamente a RC3. El orden de trabajo está en [ROADMAP.md](ROADMAP.md).

## Comprobaciones automáticas de RC2 (histórico)

Las ejecuciones de CI del [commit de referencia](https://github.com/peromingo/rp2040-fan-control/commit/6e25bf52dc77eed4ac4c90c7812d9b249f3a52d1) finalizaron correctamente: [ejecución de push](https://github.com/peromingo/rp2040-fan-control/actions/runs/43230283238) y [ejecución de PR](https://github.com/peromingo/rp2040-fan-control/actions/runs/43230293498). Cada matriz incluye Python 3.11 y 3.12. Las futuras revisiones deben comprobar la CI de su propio commit.

- [x] Compilación de sintaxis Python y validación de sintaxis PHP y shell.
- [x] Pruebas unitarias y contratos de configuración, bloqueo de instancia, IPC, publicación concurrente y formularios PHP.
- [x] Generación del PLG desde las fuentes y las plantillas de instalación/desinstalación.
- [x] Dependencia pyserial 3.5 fijada por SHA-256 y correspondencia de archivos y permisos del payload.
- [x] Comparación de generaciones reproducibles y auditoría estructural del árbol y del payload.
- [x] Simulaciones de instalación, recuperación y arranque en sistemas de archivos temporales.
- [x] Verificación del delta de metadatos preview y de un nombre interno válido para los selectores de Unraid.

Las simulaciones no sustituyen a un fallo físico del RP2040 ni a una revisión manual de seguridad.

## Comprobaciones manuales de RC2 (histórico)

| Prueba | Resultado y límite |
| --- | --- |
| Instalación del candidato RC2 | Instalación completada sin arrancar el daemon ni crear ENABLE. |
| Desinstalación y reinstalación de RC2 | Reversión verificada; configuración y logs, incluidos los rotados, conservados; sin recuperación pendiente. La prueba se hizo sobre RC2 fuente, cuyos scripts son idénticos a los de la variante publicada. |
| Instalación limpia del RC2 publicado | Archivos anteriores apartados en una copia fuera del plugin; nueva copia base formada solo por entradas NEW/NEW_APP; configuración de ejemplo y servicio deshabilitado. |
| Dependencias en el entorno de prueba | Python, pyserial incluido y smartctl detectados; sintaxis PHP y sudoers correctas. No implica que Python venga instalado en cualquier Unraid. |
| Arranque con ENABLE presente | El gancho startup y un reinicio real restauraron el servicio; estado actualizado y comunicación serie disponible. |
| Reinicio con ENABLE ausente | Reinicio real confirmado por el tiempo de actividad; plugin y gancho disponibles, sin ENABLE ni proceso del daemon y sin recuperación pendiente. |
| Actualización RC1 → RC2 desde Plugins | La WebUI ofreció RC2; tras actualizar, versión y hash del PLG correctos, configuración JSON idéntica, servicio detenido y ENABLE ausente. |
| Guardado de configuración | Asignaciones HDD/CPU persistentes y selección de puerto serie comprobadas. |
| WebUI y estado en directo | Página operativa, datos actualizados mediante el endpoint PHP directo y presentación de ventiladores corregida. |
| Modos y controles físicos | AUTO/SILENT/TURBO, botón de cambio de modo y apagado/encendido de OLED comprobados funcionalmente. Sin medición de RPM ni ACK del firmware. |
| Comunicación con RP2040 real | Puerto serie abierto mediante una ruta estable, estado conectado y envío de comandos. No equivale a una prueba de desconexión física. |
| Comprobador de actualizaciones | Descarga y comparación de versión correctas; estado visual actualizado tras corregir el nombre interno con espacios. |
| Publicación | Prerelease, tag y commit revisado correctos; ambos adjuntos descargados y checksum verificado. |

La instalación limpia se refiere al plugin, no a una instalación nueva del sistema operativo. La retirada manual del candidato antiguo para preparar esa prueba no se contabiliza como validación de su desinstalador.

## Pruebas de pérdida y recuperación con RC7

Ensayos del 2026-12-11 con `0.8.0-source-rc7-status-display`, Unraid 7.4.1 y el firmware OLED powerfix instalado en una Radxa X4. La columna de PWM corresponde a órdenes del daemon. La observación física de los ventiladores se indica por separado.

| Prueba | Método | Resultado |
| --- | --- | --- |
| Pérdida y recuperación del enlace serie | Se desvinculó la interfaz `cdc_acm` del RP2040 integrado durante 25 segundos con el array detenido. Después se volvió a enlazar. | El daemon detectó el corte y entró en `FAIL-SAFE` al 100 % en ambos canales. Se observó que ambos ventiladores aceleraron. La serie volvió a `CONNECTED`, el contador de reconexiones aumentó y los ventiladores volvieron a regular. Los seis discos originales estaban presentes al finalizar. |
| Pérdida parcial de fuentes térmicas de FAN1 | Se simuló un HDD ausente en la configuración temporal del daemon, con el array iniciado. | FAN1 conservó una lectura de 37 °C y un objetivo del 38 %. El PWM se acercó al objetivo con un único aviso de fuente ausente. El aviso desapareció al recuperar la configuración habitual. |
| Pérdida total de fuentes térmicas de FAN1 | Se simularon cuatro HDD ausentes y se excluyó la CPU de FAN1 en la configuración temporal, con el array detenido. | FAN1 se quedó sin temperatura válida y ordenó el 100 %. Se observó que aceleró. FAN2 conservó 31 °C y un objetivo del 31 % mientras el PWM bajaba tras reiniciar el daemon. En las muestras la serie siguió conectada y el fail-safe serie estuvo inactivo. Al restaurar se borraron los avisos y ambos canales alcanzaron sus objetivos del 38 % y el 31 %. |

El corte actuó sobre el enlace Linux con el RP2040 encendido. Los ensayos térmicos se hicieron con los discos conectados. Estos resultados corresponden al firmware OLED powerfix y deberán volver a comprobarse si se cambia el firmware que se vaya a publicar.

## Publicación estable y tareas abiertas

- [x] Comprobar la pérdida y recuperación de enlace serie y la pérdida parcial y total de fuentes térmicas con RC7 y el firmware instalado.
- [x] Registrar la declaración de autoría propia del mantenedor para su código y firmware; incluir las licencias completas MIT y BSD en RC3.
- [x] Probar en MicroPython y en la Radxa X4 la integración de las protecciones de safety-rc2 con OLED Powerfix, incluido su watchdog de comunicación, y verificar la instalación permanente en el equipo de prueba.
- [x] Validar RC7-r2 con el firmware integrado y repetir la pérdida parcial y total de fuentes térmicas con ambos.
- [x] Confirmar la versión `0.8.1` y el SHA-256 del PLG instalado y descargado desde el canal estable en el N100.
- [ ] Completar la revisión final del diff, materiales de terceros y privacidad.
- [ ] Completar la revisión de compatibilidad y de dependencias para las plataformas que se anuncien como soportadas.
- [x] Integrar el commit de v0.8.1 y su validación en main. [PR #2](https://github.com/peromingo/rp2040-fan-control/pull/2).
- [x] Publicar la versión `v0.8.1` con sus notas, el PLG y el archivo de checksum. Verificar el canal estable desde el N100.

La limpieza de candidatos y borradores antiguos es opcional. Debe conservar las referencias necesarias para reproducir o revisar las pruebas. Mientras los plugins instalados utilicen el canal preview, la rama source-tree-review debe seguir disponible.

## Límites permanentes de la interfaz actual

- El firmware no devuelve ACK: la confirmación de modo corresponde al daemon y a una escritura serie completada.
- Los porcentajes son comandos de salida; no son RPM medidas por tacómetro.
- La auditoría estructural automatizada no certifica ausencia de secretos ni derechos de publicación.

Consulta también la [lista de tareas de publicación](PUBLICATION-CHECKLIST.md), el [procedimiento de publicación](GITHUB-PUBLICATION.md) y la [revisión de correspondencia del paquete](SOURCE-PACKAGE-REVIEW.md).

## Seguimiento

[ROADMAP.md](ROADMAP.md) conserva la tabla de pasos y estados. Los resultados manuales de RC3 se documentan en [VALIDATION-RC3.md](VALIDATION-RC3.md); no se extrapolan a escenarios físicos o candidatos que aún no se han probado.

## Incremento OLED, 2026-12-10

- [x] Recuperación manual y automática ante excepción I2C inyectada en la placa.
- [x] Recuperación respetando el apagado y posterior encendido.
- [x] Comparación antes/después de PWM, niveles SATA, instante térmico y topología USB.
- [x] Instalación persistente con copia del original y lectura de verificación.
- [x] Reinicio MCU con arranque desde main.py; páginas actualizadas y ventiladores regulando confirmados por el mantenedor.
- [x] Seis discos presentes y tres muestras estables con daemon reciente tras el reinicio.
- [ ] Observación prolongada con array activo y fallo eléctrico real.
- [ ] Controles del plugin: recuperar y apagar/encender, por daemon y protocolo confirmado.

Las comparaciones de extremos no miden señales eléctricas de forma continua.
CONNECTED y command_percent siguen siendo estado/órdenes host, sin ACK térmico
ni RPM. La incidencia inicial de ejecución fallida y la posterior recuperación
quedan en [OLED-RECOVERY.md](OLED-RECOVERY.md). No se publicó la aplicación privada,
no cambió el PLG ni se promocionó un canal de distribución.

## Candidato de botones OLED, 2026-12-10

La [integración RC4](OLED-PLUGIN-INTEGRATION.md) añade recuperación y apagado/
encendido por daemon, capacidad/sesión, resultados explícitos y canales IPC
separados. Se construyó como candidato nuevo, conservando RC3 retenido y preview.

La prueba UART de oled-controls-rc1 en RAM pasó OFF, RECOVER apagada, ON y RECOVER
encendida, con estado final listo y apagado conservado por protocolo. El mantenedor
no observó físicamente el OFF/ON; esa parte no se marca completada. Sí confirmó
páginas actualizadas y ventiladores regulando tras volver al firmware instalado.
Se verificaron seis discos y el main.py que estaba instalado antes de aquel
ensayo. Los resultados de la instalación y la prueba visual posterior se recogen
a continuación.

## Incidencia visual de apagado, 2026-12-11

Instalación real de RC4/órdenes, readbacks, configuración, PHP/sudoers, arranque
persistente, capacidad y seis discos estables comprobados. OFF congela los datos
visibles; RECOVER apagada deja negro; ON y RECOVER encendida muestran páginas.
Powerfix agrupa dirección y parámetros I2C. Un modelo reproduce el fallo previo
y la corrección pasa 18 pruebas CPython y 10 comprobaciones MicroPython Unix.
En RAM y con RC4, el mantenedor confirmó apagado negro, recuperación apagada
con panel negro, encendido con páginas y recuperación encendida con parpadeo
y páginas. El registro de carga confirma seis discos, tres muestras estables,
array STOPPED y daemon RC4.

Después se instaló la misma corrección de forma persistente. La lectura de
`main.py` coincidió con el candidato probado, se reinició la RP2040 y RC4 volvió
con seis discos en tres muestras (10,12 s). El mantenedor confirmó otra vez
las cuatro acciones desde la WebUI, incluido el apagado completo.
[Registro de validación](../firmware/candidates/oled-powerfix-rc1/README.md).

## Vista previa OLED con RC6, 2026-12-11

La actualización desde RC5 superó la comprobación SHA-256 del PLG, guardó
el paquete anterior y recuperó el daemon. En la WebUI se observaron Resumen
→ Ventilación → Conexión, pantalla simulada negra al apagar la OLED y vuelta a
Resumen al encenderla. [Registro de la vista previa](OLED-VISUALS.md#vista-previa-en-la-webui).

## Formato de última actualización con RC7, 2026-12-11

Se actualizó de RC6 a RC7 en una unidad con Unraid 7.4.1. El PLG superó la
comprobación SHA-256, se guardó una copia de RC6 y el daemon arrancó tras la
instalación. La captura muestra la fecha, la hora y la antigüedad con un decimal
en una sola línea, con conexión serie activa y sin fail-safe. La página
Ventilación de la vista previa coincide con el comando y el objetivo de los
dos ventiladores que muestra el panel principal.

## Reinicio con RC7 y ENABLE presente, 2026-12-11

Se confirmó el reinicio de Unraid mediante el cambio del identificador de
arranque. El gancho startup registró el PID del daemon activo. RC7 mantuvo
la conexión serie y la WebUI actualizó el estado y alternó las páginas de
la vista previa. El array estaba iniciado.

Durante el intervalo de 90 s de la primera comprobación coincidieron
cinco de las seis identidades de la referencia. La WebUI avisó que FAN2 no
encontraba su HDD configurado y mostró un comando del 100 % para ese ventilador.
Una comparación posterior, con el array iniciado, detectó los seis discos por
identidad, sin entradas ausentes ni nuevas. Después, una lectura de estado de
0,3 s de antigüedad mostró FAN2 a 29 °C, un comando y objetivo del 30 % y
ningún aviso de fuente térmica. El ensayo confirma el arranque automático y
la recuperación posterior de los discos y de FAN2, con un retraso observado
respecto a la primera comprobación de almacenamiento.

## Instalación limpia y reversión de RC7, 2026-12-11

En el entorno de pruebas con Unraid 7.4.1 se respaldaron el PLG RC3 y el estado
persistente. Tras desinstalar RC3 se apartaron sus archivos y se instaló RC7.
El manifiesto de instalación marcó todos los archivos como nuevos y la
configuración local coincidió con el ejemplo. PHP y sudoers fueron válidos.
El daemon quedó detenido y ENABLE ausente.

Se verificó un reinicio real con RC7 y su gancho instalados. ENABLE siguió
ausente y el daemon detenido. Después se retiró RC7, se restauró la copia y se
reinstaló el PLG RC3 original. La configuración, el ajuste del puerto serie
y el contenido de los registros coincidieron con la copia previa. La
verificación terminó con el servicio detenido y sin recuperación pendiente.

## Revisión de distribución RC7-r1

El paquete RC7-r1 sustituye el icono del plugin por un dibujo original del
proyecto. Respecto al PLG RC7 probado, cambian el icono, los avisos de licencia,
la versión y el manifiesto. El código de la WebUI y del daemon conserva los
mismos bytes. Los ensayos de arranque, instalación limpia y reversión se hicieron
con RC7. La comprobación posterior de RC7-r1 en Unraid 7.4.1 confirmó el hash del
PLG y del icono instalado, la versión interna, ENABLE ausente y el daemon
detenido.

## Publicación y descarga de RC7-r1, 2026-12-11

La etiqueta `v0.8.0-source-rc7-status-display-r1` apunta al commit probado
`9b26c39fe4314f5c23523d88a0cc1357d41a33dc`. Se verificó la descarga directa
de los dos adjuntos de la prerelease en Unraid. El archivo `.sha256` coincidió
con su huella esperada y el PLG pasó la comprobación con ese archivo.
La publicación es una prerelease de descarga directa; el canal preview conserva RC2.

## Icono de Ajustes, candidato RC7-r2

En RC7-r1, el PNG original estaba instalado, pero la ficha de Ajustes seguía
mostrando el engranaje por la declaración `Icon="cog"`. El candidato RC7-r2
declara `Icon="fan.png"`, que el menú de Unraid 7.4.1 resuelve en el directorio
`images` del plugin. Se comprobó que la ruta apunta al PNG del paquete.
La comprobación posterior en Unraid 7.4.1 confirmó el icono del ventilador en Ajustes. Se verificaron la versión y el SHA-256 del PLG, con ENABLE ausente y el daemon detenido. RC7-r2 se probó también en la unidad con RP2040 y el firmware integrado.

## Integración de safety-rc2 con OLED Powerfix

La versión probada fue `0.1.0-oled-powerfix-safety-rc1` con el PLG `0.8.0-source-rc7-status-display`. El firmware de la unidad se preparó a partir de una copia privada y esta validación registra su comportamiento.

| Fecha | Prueba | Resultado |
| --- | --- | --- |
| 2026-12-11 | Simulación del programa completo en MicroPython 1.29.0 para Unix | Siete escenarios superados con periféricos simulados y tramas de RC7. Se conservaron las clases de control OLED y la secuencia SATA. Se comprobó el PWM de arranque, el rechazo de tramas, la protección de comunicación, el botón y la recuperación OLED. |
| 2026-12-11 | Ejecución en RAM en la Radxa X4 | Se comprobaron los controles de la OLED física, la regulación y los seis discos. Volvió a ejecutarse Powerfix y se verificó el SHA-256 del `main.py` almacenado antes y después. |
| 2026-12-11 | Corte serie de 25 segundos con el candidato en RAM | Se desvinculó solo la interfaz `cdc_acm`, con el array detenido. El mantenedor observó que ambos ventiladores aceleraron durante el corte y bajaron al reconectar. El mismo daemon recuperó la serie y la regulación. Después se restauró Powerfix, con el archivo almacenado verificado y los mismos seis discos. |
| 2026-12-13 | Instalación permanente y arranque del RP2040 | Se guardó y verificó Powerfix. Se cotejó el candidato instalado con el probado en RAM. La reenumeración USB confirmó el reinicio del RP2040. Volvieron la comunicación serie, la OLED con páginas físicas actualizadas y la regulación. Los seis discos coincidieron por identidad y se observaron en tres muestras consecutivas. A continuación el mantenedor inició el array. |

La prueba en placa comprobó el watchdog de comunicación por software. El tiempo exacto de activación y las RPM físicas no se midieron. El PLG RC7-r2 se comprobó después con el firmware integrado.

## RC7-r2 con el firmware integrado

| Fecha | Prueba | Resultado |
| --- | --- | --- |
| 2026-12-13 | Actualización del PLG en la Radxa X4 | SHA-256 del PLG verificado. Se conservaron la configuración térmica y el puerto serie. La OLED volvió a estar disponible y los mismos seis discos aparecieron antes y después. |
| 2026-12-14 | Pérdida parcial simulada con el array iniciado | FAN1 mantuvo una lectura de 35 °C y reguló al 35 % con un aviso por un disco ausente. FAN2 siguió regulando. Al restaurar se verificaron la configuración habitual y la desaparición del aviso. |
| 2026-12-14 | Pérdida total simulada con el array detenido | FAN1 se quedó sin temperatura válida, registró cuatro avisos y mantuvo la orden del 100 %. FAN2 conservó 29 °C y la orden del 30 %. Tras restaurar, FAN1 volvió a regular al 35 %, FAN2 siguió al 30 % y desaparecieron los avisos. |

Durante los ensayos se mantuvo el enlace serie. Las pérdidas se simularon con una configuración temporal del daemon. Los porcentajes son órdenes registradas por el daemon y las RPM físicas no se midieron.

## Publicación estable v0.8.1

| Fecha | Prueba | Resultado |
| --- | --- | --- |
| 2026-12-14 | Actualización de RC7-r2 a 0.8.1 en el N100 | SHA-256 instalado verificado. Se conservaron la configuración térmica y el puerto serie. La OLED y ambos ventiladores volvieron a funcionar y se detectaron los mismos seis discos. Se guardó una copia de RC7-r2. |
| 2026-12-14 | Publicación estable y comprobación del adjunto | La etiqueta `v0.8.1` apunta al commit `fe439d404e281cc433306b85f16df548365353ee`, con [CI aprobada](https://github.com/peromingo/rp2040-fan-control/actions/runs/49256324631). El canal estable sirvió el PLG publicado y su checksum. [Publicación](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.1) · [Verificación de los adjuntos](https://github.com/peromingo/rp2040-fan-control/actions/runs/49266710138) |
| 2026-12-14 | Comprobación del canal estable desde Unraid en el N100 | `plugin check` descargó el PLG y devolvió `0.8.1`. `sha256sum -c` devolvió `OK` con el SHA-256 de referencia. |

La verificación desde Unraid cierra la publicación estable de `v0.8.1`.

## Identidad serie en Safety + OLED Powerfix

Pruebas del 2026-12-14 y el 2026-12-15 en una Radxa X4 con RP2040 integrado, MicroPython 1.29.0 y un host Intel N100 con Unraid 7.4.1. La consulta `?IDENTITY` anuncia la versión de la ampliación, la versión de MicroPython, el protocolo y la capacidad `identity`.

| Etapa | Resultado |
| --- | --- |
| Programa completo en MicroPython Unix | 11 escenarios con serie, PWM, GPIO e I²C simulados. La consulta dejó intactos el PWM y el estado de la OLED. El watchdog conservó la gracia de arranque de 15 s y el plazo de 10 s sin trama térmica; una trama válida recuperó la regulación. Un error de escritura desactivó la consulta y el tráfico térmico y OLED siguió funcionando. |
| Ensayo en RAM con el array detenido | El RP2040 devolvió 11 respuestas por USB CDC durante una ventana de 22 s, incluida una a los 20,7 s. La OLED siguió mostrando datos. El mantenedor observó la aceleración de ambos ventiladores durante el corte de tramas térmicas y la vuelta a la regulación. Se cotejó el hash de `main.py` antes y después y se verificó la restauración de Safety + OLED Powerfix y de los seis discos. |
| Instalación permanente del firmware | Se guardó y verificó la copia de Safety + OLED Powerfix. La lectura de vuelta de `main.py` coincidió con el candidato ensayado en RAM. Tras reiniciar el RP2040, se observó su reenumeración USB y respondió a `?IDENTITY` antes de iniciar el daemon. La OLED, la regulación y los seis discos se recuperaron. El array volvió a funcionar. |
| Candidato de plugin `0.8.1-identity-rc1` | 113 pruebas locales de serie, OLED, WebUI, firmware simulado y empaquetado. El N100 pasó la comprobación de sintaxis PHP y nueve casos del indicador. La actualización conservó la configuración térmica y el puerto serie. Con el array iniciado se verificaron los mismos seis discos, la serie, la OLED y la regulación. La WebUI mostró `0.1.0-identity-rc1 · MicroPython 1.29.0`. Se guardó una copia verificada del PLG estable. |
| Reinicio de Unraid con `ENABLE`, 2026-12-15 | Se confirmó un nuevo arranque del N100. El PID activo del daemon `0.8.1-identity-rc1` coincidió con el registrado por el gancho `startup` en el tramo nuevo del log. Con el array iniciado se verificaron los mismos seis discos en tres muestras recientes, serie conectada, OLED lista y regulación de ambos ventiladores. La identidad volvió a mostrarse en la WebUI. |

El ensayo físico de corte comprobó la aceleración y la recuperación observadas. Los plazos exactos del watchdog se comprobaron en simulación. El firmware con Identity quedó instalado en ese equipo de pruebas. El PLG de Identity se probó como candidato local y el canal estable sigue publicando v0.8.1.

El ACK de las órdenes serie sigue pendiente.

## Histórico gráfico de la WebUI

Validación local del candidato `0.8.1-rc1-history` en el N100 con Unraid 7.4.1.

| Prueba | Resultado |
| --- | --- |
| Instalación y muestreo | Se verificó el PLG, la sintaxis PHP y la carga del gráfico. La serie, Identity, la OLED y la regulación funcionaron con los mismos seis discos. La cadencia observada fue de 30 s por muestra. |
| Ventana móvil de 24 h, 2026-12-16 | Dos tomas de la misma sesión, separadas por 60 s, tenían 2880 muestras ordenadas y 87,3 KiB. Entraron dos muestras y se retiraron dos. La cobertura fue de 23 h 59 min 30 s en la segunda toma. El archivo estaba en `/run` sobre `tmpfs`. |
| Vistas 1 h, 6 h y 24 h | Ambas gráficas cambiaron de tramo con la selección. En la vista de 6 h apareció una muestra nueva y se mantuvo el intervalo elegido. |

## OLED gráfica con nombres grandes en el N100

Validación de la variante OLED del firmware con Identity en la Radxa X4, MicroPython 1.29.0 y Unraid 7.4.1 el 2026-12-16.

| Prueba | Resultado |
| --- | --- |
| Legibilidad en la OLED física | El mantenedor confirmó que DejaVu Sans Mono Bold facilitaba la lectura de la temperatura de CPU y los porcentajes de PWM. Con una página por disco y los nombres a 16 píxeles, se leyeron mejor los cuatro nombres que transmite el protocolo actual. |
| Controles y retorno tras el ensayo en RAM | Apagar, recuperar apagada, encender y recuperar encendida funcionaron en la OLED física. El `main.py` leído después coincidió por SHA-256 con la copia original de Identity y volvieron los mismos seis discos. |
| Instalación permanente y arranque de la RP2040 | Se guardó y verificó una copia de Identity y del histórico. El `main.py` instalado coincidió con el candidato ensayado en RAM. La reenumeración USB confirmó el reinicio de la placa. |
| Comprobación tras el arranque y puesta en servicio | La comprobación de `STOPPED` del instalador interrumpió el procedimiento justo después de volver el USB. Con el array confirmado como detenido, se inició el daemon y se verificaron Identity, la OLED y PWM del 35 % y 33 % en sus respectivos objetivos. Los mismos seis discos aparecieron en tres muestras consecutivas. Después se inició el array. El mantenedor confirmó los seis discos y las páginas físicas con nombres grandes y datos actualizados. |

Los cuatro nombres que recorre la OLED corresponden a las ranuras de pantalla del protocolo. El inventario de seis discos se comprobó en Unraid. El ensayo corresponde al N100 y al candidato local de firmware.

## Selección de discos y páginas OLED en el N100

Validación del candidato `0.8.1-rc3-oled-selection` el 2026-12-17 en el N100 con Unraid 7.4.1 y la RP2040 integrada de la Radxa X4.

| Prueba | Resultado |
| --- | --- |
| Dos tablas y selección de páginas | En la WebUI se movieron discos entre «Disponibles» y «Mostrar en OLED». Tras guardar y recargar, la selección se conservó. El mantenedor confirmó que el Toshiba MQ01ABF050 y las páginas elegidas aparecían en la OLED física. La lectura de la rotación al detener el daemon mostró la rotación completa. |
| Retorno del ensayo en RAM | Se restauró el PLG `0.8.1-rc1-history` y se verificó por SHA-256 el `main.py` original. La serie y la OLED volvieron a estar disponibles y se confirmaron los mismos seis discos en tres muestras consecutivas. |
| Instalación permanente y arranque de la RP2040 | Se guardaron copias del PLG anterior, del `main.py` original y del histórico. La lectura de vuelta de `main.py` coincidió con el candidato ensayado en RAM y se verificó la reenumeración USB. El candidato inició con serie conectada, fail-safe desactivado, Identity disponible e histórico activo en la sesión nueva. |
| Regulación y puesta en servicio | Antes de iniciar el array, se verificaron los mismos seis discos en tres muestras consecutivas. FAN1 y FAN2 alcanzaron sus objetivos de PWM del 37 % y 32 %. Con el array iniciado, el mantenedor confirmó los seis discos, la regulación de ambos ventiladores y la pantalla física mostrando el Toshiba. |

Prueba cerrada para este candidato en el N100. La versión estable publicada sigue siendo `v0.8.1`.

## Candidato de integración RC4 en NAS-PERO y N100

Pruebas del 2026-12-17 y el 2026-12-18 con Unraid 7.4.1. El PLG declara la versión `0.8.1-rc4-integration` y su SHA-256 es `94143ee14fe939618490ea9049dfe1639747ddfa518134c32639e698233661a0`. La [CI del commit `cc7ebdf`](https://github.com/peromingo/rp2040-fan-control/actions/runs/50099724486) aprobó Python 3.11, Python 3.12 y MicroPython Unix, y reprodujo ese PLG.

| Prueba | Resultado |
| --- | --- |
| Instalación limpia en NAS-PERO | Se archivó el estado anterior y se comprobó el SHA-256 del PLG descargado y del instalado. El instalador creó la configuración de ejemplo. `ENABLE` siguió ausente y el daemon quedó detenido al terminar. |
| Actualización en el N100 | Se verificó el PLG nuevo y se guardó una copia del anterior, `0.8.1-rc3-oled-selection`, junto con la configuración y el histórico. Con el array detenido se comprobó el funcionamiento inicial del candidato y la presencia de los mismos seis discos. |
| Arranque automático del N100 después de reiniciar Unraid | El PID activo del daemon coincidió con el registrado por el gancho `startup` en el tramo nuevo del log. `ENABLE` y la selección OLED coincidieron con la copia anterior. Con el array iniciado se verificaron los mismos seis discos en tres tomas consecutivas. |
| Histórico, OLED y regulación después del reinicio | El histórico tenía 18 muestras de la nueva sesión, con un intervalo de 30 s. La OLED quedó lista y el mantenedor confirmó el Toshiba y las páginas elegidas en la pantalla física. La serie se conectó, Identity respondió y FAN1 y FAN2 alcanzaron sus objetivos de PWM del 38 % y el 33 %. |
| Controles de la OLED en el N100 | El mantenedor verificó con RC4 los cuatro pasos en la pantalla física: apagar, recuperar apagada, encender y recuperar encendida. |
| Reversión a `v0.8.1` | Se verificó el SHA-256 del PLG estable instalado. Se conservaron la configuración térmica, el puerto serie, la selección OLED y `ENABLE`. La serie se conectó con el fail-safe desactivado. FAN1 y FAN2 alcanzaron sus objetivos del 40 % y 33 %, con los mismos seis discos en tres tomas recientes. |
| Vuelta a `0.8.1-rc4-integration` | Se verificó el SHA-256 del candidato reinstalado, la configuración preservada y los mismos seis discos en tres tomas recientes. Identity respondió, ambos ventiladores volvieron a sus objetivos y el histórico registró tres muestras de la nueva sesión. Las 56 muestras anteriores quedaron archivadas. El mantenedor comprobó que la OLED volvió a mostrar el Toshiba y que el equipo siguió funcionando tras iniciar el array. |
| Publicación de la prerelease `v0.8.2-rc1` | Se publicó el PLG `0.8.1-rc4-integration` y su archivo SHA-256 el 2026-12-18. Se verificó que la etiqueta apunta al commit `cc7ebdf5d6c7c34588a2f81594413317625d53d3`, que pasó la CI. Los adjuntos descargados coincidieron con el PLG probado y su checksum. [Prerelease](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.2-rc1). |
| Descarga de la prerelease desde NAS-PERO | El 2026-12-18 se descargaron directamente desde GitHub el PLG y su archivo `.sha256`. El archivo de checksum coincidió con el valor fijado del candidato y `sha256sum -c` devolvió `OK` para el PLG. |


## Preparación y validación de v0.8.2

El PLG estable preparado declara `0.8.2`, con SHA-256 `4682bc7e012f3a36b9858fffb3b04e02571b2a14e61f0a849bae4d3efb94f72d`. La [CI del commit `3676aa3`](https://github.com/peromingo/rp2040-fan-control/actions/runs/50191201681) aprobó 390 pruebas en cada versión de Python, MicroPython Unix y la reconstrucción del paquete.

| Prueba | Resultado |
| --- | --- |
| Revisión de preparación | Se aisló la ejecución de Python en el auxiliar privilegiado y el wrapper y se añadieron tres pruebas de regresión. Se verificaron las licencias distribuidas, la dependencia fijada, el contenido publicable y la compatibilidad documentada. |
| Actualización en NAS-PERO, 2026-12-18 | Se verificó el SHA-256 del PLG `0.8.2` y de los dos scripts corregidos. Se archivó RC4 y se confirmó la versión instalada, `ENABLE` ausente y daemon detenido. |
| Actualización en el N100, 2026-12-18 | Se verificaron las copias de RC4 y de `0.8.2`, el PLG instalado y los dos scripts corregidos. Se comprobó que `nobody` carece de permiso de escritura en la aplicación, sus rutas padre y auxiliares. Se mantuvieron la configuración térmica, el puerto serie, la selección OLED y `ENABLE`. |
| Regulación y puesta en servicio en el N100 | Se confirmaron los mismos seis discos en tres tomas recientes, serie conectada y fail-safe desactivado. Identity respondió, la OLED quedó lista con el Toshiba visible, y FAN1 y FAN2 alcanzaron sus objetivos del 40 % y 33 %. El histórico registró tres muestras de la nueva sesión y las 142 anteriores quedaron archivadas. El mantenedor confirmó el funcionamiento tras iniciar el array. |
| Preparación del borrador estable `v0.8.2` | La [ejecución de preparación](https://github.com/peromingo/rp2040-fan-control/actions/runs/50194092067) reconstruyó el PLG exacto, verificó su SHA-256, creó el borrador con destino `3676aa30a17705b445b7319ab942bab564e4d5ae` y comprobó los dos adjuntos descargados. El canal estable permaneció en `v0.8.1` durante la preparación. |
| Publicación estable `v0.8.2`, 2026-12-18 | Se publicó la [versión estable](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.2). La [ejecución de publicación](https://github.com/peromingo/rp2040-fan-control/actions/runs/50194562122) comprobó que la etiqueta apunta a `3676aa30a17705b445b7319ab942bab564e4d5ae`, verificó ambos adjuntos y cotejó los bytes descargados tanto desde la versión etiquetada como desde el canal estable. |
| Verificación del canal estable desde el N100, 2026-12-18 | El mantenedor descargó el SHA-256 del canal estable y comprobó que coincide con el valor fijado `4682bc7e012f3a36b9858fffb3b04e02571b2a14e61f0a849bae4d3efb94f72d`. El comando `plugin check` descargó el PLG, informó de la versión `0.8.2` y `sha256sum -c` devolvió `OK`. El bloque terminó con `CANAL ESTABLE v0.8.2 VERIFICADO`. |

Publicación estable `v0.8.2` cerrada el 2026-12-18. Se completaron las pruebas del PLG corregido en los dos equipos, la verificación de la etiqueta y los adjuntos en GitHub y la comprobación del canal estable desde el N100.

## Reposo del ST1000NX y lectura SMART

Captura pasiva en el N100 el 2026-12-17, con el array y el daemon en marcha. El script leyó `disks.ini` y el estado del plugin en cada toma de 5 s. Se observaron tres ciclos en dos horas. Horas locales del servidor (UTC+1).

| Ciclo | Reposo en Unraid | Aviso de temperatura SMART ausente | Fuera de reposo en Unraid | Aviso retirado |
| --- | --- | --- | --- | --- |
| 1 | 01:06:08 | 01:06:23 | 01:15:13 | 01:15:13 |
| 2 | 01:30:10 | 01:30:25 | 01:43:16 | 01:43:21 |
| 3 | 02:21:39 | 02:21:54 | 02:24:59 | 02:25:04 |

De 1438 tomas, 306 registraron reposo y 299 el aviso. Ambas condiciones coincidieron en 297 tomas. Durante los episodios, FAN1 mantuvo temperatura de grupo de 34–35 °C y PWM enviado y objetivo del 38 %. La serie siguió conectada.

Las diferencias de 15 s hasta observar el aviso y de 0–5 s hasta observar su retirada se midieron entre tomas de dos cachés. El resultado documenta el comportamiento del ST1000NX en esta unidad. Queda definir y simular la política para lecturas caducadas, discos ausentes y discos activos sin temperatura.


## Telemetría SMART individual y reposo (paso 10)

El candidato `0.8.2-rc1-smart-telemetry` añade el diagnóstico SMART privado en RAM. Se construyó desde [`71a4124`](https://github.com/peromingo/rp2040-fan-control/commit/71a4124957d0285ecb24fd1c98a0ea87274d8d94), SHA-256 del PLG `432f9efff47831be6f73b7cbf093bbb754a4f128423ff0db54bf9caca1386fc6`. La [CI](https://github.com/peromingo/rp2040-fan-control/actions/runs/50277907917) aprobó 430 pruebas por entorno Python y MicroPython Unix.

| Prueba | Resultado |
| --- | --- |
| Instalación en el N100, 2026-12-18 | PLG verificado, configuración y ENABLE conservados. Se archivaron 1806 muestras del histórico anterior. Se confirmaron los mismos seis discos por identidad, la OLED lista, Identity y enlace serie sin fail-safe. |
| Telemetría individual | Se verificaron 26 snapshots recientes, seis resultados distintos para cada uno de los cinco HDD configurados y 100 incrementos de edad sobre la misma adquisición. Todas las lecturas finales eran válidas, con edades de 4,26–4,95 s. FAN1 y FAN2 alcanzaron 40 % y 33 %. |
| Captura pasiva de 120 min con el array iniciado | 1408 tomas válidas, 32 omitidas. En todas las tomas válidas la serie estaba conectada en AUTO, sin fail-safe. Cada HDD registró 664 resultados distintos. |
| ST1000NX | Se observaron seis transiciones en la caché, correspondientes a tres ciclos de reposo y actividad. De 768 tomas sin SMART, 767 coincidieron con reposo y una con actividad. La última lectura válida alcanzó 1622,82 s de edad; la edad máxima de lectura actual válida fue 17,75 s. |
| HDD restantes | Ninguna toma sin SMART. Edades máximas de lecturas válidas de 19,67 s (Toshiba), 17,60 s (ST500LT012), 17,24 s (HGST) y 16,76 s (ST4000LM024). El estado de energía del último era desconocido en la caché. |
| Caducidad y regulación | Ninguna lectura actual válida llegó a 30 s. FAN1 reguló a 34–45 % con 34–39 °C; FAN2 mantuvo 33 % con 32–33 °C. |
| Continuidad del histórico | 41 → 281 muestras, avance de la última de 7202 s, misma sesión y PID; configuración conservada y array iniciado. |

| Ciclo ST1000NX (hora local) | Reposo según caché | SMART ausente | Recuperación SMART |
| --- | --- | --- | --- |
| 1 | 17:03:11 | 17:03:26 | 17:30:11 |
| 2 | 17:45:42 | 17:45:57 | 18:07:07 |
| 3 | 18:22:07 | 18:22:17 | 18:40:57 |

La edad medida corresponde a las consultas del host y los estados de energía de la caché son indicativos. La coincidencia observada permite contrastar la política experimental; la fiabilidad por disco del estado de reposo y la integración del control siguen pendientes de prueba física.
