# Lista de pruebas y tareas de publicación

Actualizada: 2026-11-27. Estado actual: **RC3 con ciclo funcional probado en ambos entornos; RC2 sigue publicada y en preview**. Una casilla completada se limita al alcance indicado; no implica compatibilidad universal ni aprobación de una versión estable. La evidencia y los hashes públicos se resumen en [VALIDATION-STATUS.md](VALIDATION-STATUS.md).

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

## Pruebas aplazadas

- [ ] Desconexión/reconexión del RP2040 real y comprobación física del comportamiento de los ventiladores.
- [ ] Pérdida parcial y total de fuentes térmicas de un grupo y comprobación del fallback físico.

## Repositorio y documentación

- [x] Repositorio y rama de trabajo publicados; CI ejecutada en GitHub.
- [x] Autoría propia declarada por el mantenedor; licencia MIT del proyecto y BSD de pyserial incluidas completas en RC3. Los materiales externos conservan sus derechos.
- [x] Guías de contribución y seguridad, plantilla de incidencias y exclusiones de archivos locales incluidas.
- [x] README en español, fotografías de referencia y tabla de pines/comunicaciones.
- [x] Documentación de validación y tareas actualizada, con históricos separados del estado actual.
- [x] Prerelease v0.8.0-source-rc2 publicada con PLG y checksum verificados.

## Revisión y promoción a estable

- [x] Registrar la declaración del mantenedor sobre autoría de su código y firmware.
- [ ] Completar la revisión de procedencia y derechos de materiales externos y conservar sus atribuciones.
- [ ] Cerrar el candidato de seguridad del firmware y sus pruebas antes de promover a estable.
- [ ] Revisar manualmente seguridad, privacidad y archivos comprometidos, además de la auditoría automática.
- [ ] Revisar compatibilidad y dependencias para las plataformas que se anuncien como soportadas.
- [ ] Completar los dos ensayos de hardware aplazados.
- [ ] Revisar la PR y decidir su integración en main.
- [ ] Definir y verificar la URL del canal estable, su versión y sus notas de publicación.

La comprobación de CI debe repetirse sobre el commit que se vaya a aprobar. Ni la prerelease ni esta lista autorizan por sí mismas una promoción a estable.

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
