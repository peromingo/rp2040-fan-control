# Lista de pruebas y tareas de publicación

Actualizada el 2026-12-18. La prerelease [v0.8.2-rc1](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.2-rc1) se verificó desde NAS-PERO. La [estable v0.8.1](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.1) quedó publicada y su canal se verificó desde el N100. RC7-r1 está publicada como prerelease de descarga directa. RC2 sigue en el canal preview. Una casilla completada se limita al alcance indicado; no implica compatibilidad universal ni aprobación de una versión estable. La evidencia y los hashes públicos se resumen en [VALIDATION-STATUS.md](VALIDATION-STATUS.md).

## Implementación y paquete

- [x] Consolidar configuración JSON HDD/CPU, selección serie, WebUI y auxiliar privilegiado en el árbol fuente.
- [x] Generar el PLG instalable desde las fuentes y las plantillas revisables.
- [x] Verificar correspondencia del payload, permisos y scripts con sus fuentes.
- [x] Fijar pyserial 3.5 por SHA-256 y distribuirlo dentro del paquete.
- [x] Mantener la configuración local fuera de los archivos del payload distribuido.
- [x] Incluir el firmware de referencia y su hash sin grabarlo durante la instalación del plugin.
- [x] Implementar IPC mediante acciones limitadas del auxiliar y política sudoers, sin abrir permisos globales para PHP.

## Pruebas completadas de RC2 (histórico)

- [x] CI en Python 3.11 y 3.12, sintaxis PHP/shell y contratos IPC/configuración/bloqueo.
- [x] Auditoría estructural y comparación de generaciones reproducibles.
- [x] Instalación limpia del plugin RC2 publicado con estado inicial deshabilitado.
- [x] Desinstalación y reinstalación del RC2 fuente; scripts idénticos a la variante publicada.
- [x] Conservación de configuración y logs en el ciclo de reinstalación.
- [x] Arranque automático con ENABLE y reinicio real sin ENABLE.
- [x] Actualización RC1 → RC2 mediante Plugins, conservando exactamente la configuración.
- [x] Modos de ventilación, botón, OLED y comunicación serie con RP2040 en el montaje probado.
- [x] Guardado de configuración, selección serie y estado en directo de la WebUI.
- [x] Comprobador de actualizaciones y corrección del nombre interno del plugin.
- [x] Descarga de los adjuntos de la prerelease y verificación del checksum.

## Pruebas de pérdida y recuperación con RC7

- [x] Cortar y recuperar el enlace serie del RP2040 integrado mediante `cdc_acm`, con aceleración y vuelta a la regulación observadas en los dos ventiladores.
- [x] Simular la pérdida parcial de fuentes térmicas de FAN1. Conservó la lectura y la regulación, y el aviso desapareció al restaurar.
- [x] Simular la pérdida total de fuentes térmicas de FAN1. Se observó la aceleración al ordenar el 100 %, FAN2 siguió regulando y ambos canales volvieron a sus objetivos al restaurar.

Los resultados corresponden a RC7 con el firmware OLED powerfix. El método y los límites de cada ensayo constan en el [registro de validación](VALIDATION-STATUS.md#pruebas-de-pérdida-y-recuperación-con-rc7).

## Repositorio y documentación

- [x] Repositorio y rama de trabajo publicados; CI ejecutada en GitHub.
- [x] Autoría propia declarada por el mantenedor; licencia MIT del proyecto y BSD de pyserial incluidas completas en RC3. Los materiales externos conservan sus derechos.
- [x] Guías de contribución y seguridad, plantilla de incidencias y exclusiones de archivos locales incluidas.
- [x] README en español, fotografías de referencia y tabla de pines/comunicaciones.
- [x] Documentación de validación y tareas actualizada, con históricos separados del estado actual.
- [x] Prerelease v0.8.0-source-rc2 publicada con PLG y checksum verificados.

## Publicación estable y tareas abiertas

- [x] Registrar la declaración del mantenedor sobre autoría de su código y firmware.
- [ ] Completar la revisión de procedencia y derechos de materiales externos y conservar sus atribuciones.
- [x] Validar la integración de safety-rc2 y OLED Powerfix en MicroPython y en la Radxa X4, incluido el corte serie en RAM y el arranque con instalación permanente. Véase el [registro del firmware integrado](VALIDATION-STATUS.md#integración-de-safety-rc2-con-oled-powerfix).
- [x] Probar RC7-r2 con el firmware integrado en la Radxa X4, incluidas la pérdida parcial y total de fuentes térmicas. [Resultados](VALIDATION-STATUS.md#rc7-r2-con-el-firmware-integrado).
- [ ] Revisar manualmente seguridad, privacidad y archivos comprometidos, además de la auditoría automática.
- [ ] Revisar compatibilidad y dependencias para las plataformas que se anuncien como soportadas.
- [x] Comprobar el enlace serie y la pérdida parcial y total de fuentes térmicas con RC7 y el firmware instalado.
- [x] Integrar v0.8.1 y la validación del N100 en main. [PR #2](https://github.com/peromingo/rp2040-fan-control/pull/2).
- [x] Verificar la actualización al PLG exacto `0.8.1` en el N100, con su SHA-256, la configuración, la serie, la OLED y los seis discos.
- [x] Publicar `v0.8.1` desde el commit con CI aprobada y adjuntar el PLG y su archivo SHA-256.
- [x] Comprobar el canal estable con `plugin check` desde Unraid en el N100. El PLG descargado devolvió `0.8.1` y el SHA-256 coincidió. [Resultados](VALIDATION-STATUS.md#publicación-estable-v081)

Publicación de `v0.8.1` cerrada con la comprobación del canal desde el N100. Para futuras publicaciones, la CI debe comprobar el commit elegido para el lanzamiento.

## Candidato de Identity

- [x] Validar el firmware con Identity en MicroPython Unix y en RAM en el N100. Comprobar la restauración del firmware de producción tras la prueba en RAM.
- [x] Verificar la instalación permanente en el RP2040 y la respuesta a `?IDENTITY` tras reiniciar la placa.
- [x] Verificar el PHP y la WebUI del PLG local `0.8.1-identity-rc1`, con el array iniciado y los mismos seis discos.
- [x] Reiniciar el N100 con `ENABLE`. El gancho de arranque inició el daemon y reaparecieron la identidad en la WebUI, la OLED, la regulación y los mismos seis discos.

[Resultados y alcance de Identity](VALIDATION-STATUS.md#identidad-serie-en-safety--oled-powerfix).

## Prerelease v0.8.2-rc1 y preparación de v0.8.2 estable

- [x] Integrar Identity, histórico gráfico y selección OLED. La [CI del commit `cc7ebdf`](https://github.com/peromingo/rp2040-fan-control/actions/runs/50099724486) aprobó Python, MicroPython Unix y la reconstrucción del PLG.
- [x] Verificar la instalación limpia de RC4 Integration en NAS-PERO con `ENABLE` ausente y el daemon detenido.
- [x] Verificar la actualización y el arranque automático del N100 con `ENABLE`, recuperación del histórico, selección OLED, regulación y seis discos.
- [x] Comprobar los cuatro controles OLED, la reversión a `v0.8.1` y la vuelta a RC4 conservando la configuración.
- [x] Publicar la [prerelease v0.8.2-rc1](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.2-rc1) con el PLG `0.8.1-rc4-integration` y su SHA-256. Etiqueta verificada en `cc7ebdf5d6c7c34588a2f81594413317625d53d3`.
- [x] Descargar ambos adjuntos desde la prerelease en NAS-PERO. El SHA-256 del PLG coincide con `94143ee14fe939618490ea9049dfe1639747ddfa518134c32639e698233661a0`.
- [x] Preparar el PLG exacto `0.8.2` y verificar el diff. La [CI del commit `3676aa3`](https://github.com/peromingo/rp2040-fan-control/actions/runs/50191201681) aprobó 390 pruebas por entorno Python, MicroPython Unix y la reconstrucción del PLG.
- [x] Completar la revisión de seguridad, licencias, dependencias y compatibilidad para el PLG `0.8.2`. Se aisló la ejecución de Python del auxiliar privilegiado y el wrapper, se añadieron pruebas de regresión y se reconstruyó el PLG con su SHA-256 definitivo.
- [x] Comprobar el PLG `0.8.2` corregido en NAS-PERO y el N100. SHA-256: `4682bc7e012f3a36b9858fffb3b04e02571b2a14e61f0a849bae4d3efb94f72d`. En NAS-PERO se conservaron `ENABLE` ausente y daemon detenido; en el N100 se verificaron los scripts, permisos, configuración, serie, seis discos, histórico, OLED y regulación y el mantenedor confirmó el funcionamiento con el array iniciado. [Resultados](VALIDATION-STATUS.md#preparación-y-validación-de-v082).
- [x] Preparar el borrador estable `v0.8.2` con los dos adjuntos y el destino fijado al commit aprobado. La [ejecución de preparación](https://github.com/peromingo/rp2040-fan-control/actions/runs/50194092067) reconstruyó el paquete exacto y cotejó ambos adjuntos descargados. Durante la preparación, el canal estable permaneció en `v0.8.1`.
- [x] Publicar la [estable `v0.8.2`](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.2). La [ejecución de publicación](https://github.com/peromingo/rp2040-fan-control/actions/runs/50194562122) confirmó la etiqueta en `3676aa30a17705b445b7319ab942bab564e4d5ae` y ambos adjuntos descargados desde la versión y el canal estable, con el SHA-256 probado.
- [x] Verificar la consulta del canal estable desde el N100. El 2026-12-18 `plugin check` descargó el PLG e informó de `0.8.2`. El checksum del canal coincidió con el valor fijado y `sha256sum -c` devolvió `OK` para el PLG. [Resultados](VALIDATION-STATUS.md#preparación-y-validación-de-v082).

Publicación estable `v0.8.2` cerrada el 2026-12-18 con la verificación del canal desde el N100.

[Registro de validación de RC4](VALIDATION-STATUS.md#candidato-de-integración-rc4-en-nas-pero-y-n100).

## Seguimiento RC3 (actualizado 2026-11-27)

- [x] Paquete fuente RC3 con recuperación por transacción, bloqueo de operaciones y licencias completas.
- [x] CI del candidato: Python 3.11/3.12, 98 pruebas por entorno, PHP, auditorías y construcción reproducible.
- [x] Actualización RC2 → RC3 en los entornos con y sin RP2040; checksum, configuración y política sudoers comprobados.
- [x] Desinstalación/reinstalación de RC3 en el entorno de pruebas, conservando configuración, ajustes opcionales y logs.
- [x] Reinicio real sin ENABLE: RC3 instalado y servicio detenido.
- [x] WebUI, modos y comunicación serie con RP2040 real.
- [x] Reinicio real con ENABLE: RC3 activo, un proceso observado, estado reciente y serie conectada, sin recuperación pendiente.
- [x] Documentación de resultados y tabla de seguimiento actualizadas.
- [ ] Preparar copia recuperable y candidato separado de firmware.
- [ ] Completar los ensayos físicos aplazados y la revisión final de publicación.
- [ ] Revisar el alcance de instalación limpia del candidato final; la prueba limpia previa es RC2.
- [ ] Decidir la promoción a preview o una release RC3. Este registro mantiene RC2 en preview.

La evidencia y los límites están en [VALIDATION-RC3.md](VALIDATION-RC3.md); el orden
de los siguientes pasos, en [ROADMAP.md](ROADMAP.md).
