# Publicación y revisión en GitHub

Actualizado el 2026-12-14.

## Estado actual

- Repositorio: peromingo/rp2040-fan-control.
- Rama de origen del canal preview: `source-tree-review`. Rama predeterminada: `main`.
- [Prerelease v0.8.0-source-rc2](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.0-source-rc2) publicada con PLG y checksum descargados y verificados.
- Versión estable [v0.8.1](https://github.com/peromingo/rp2040-fan-control/releases/tag/v0.8.1) publicada con el PLG y su SHA-256. El N100 verificó la actualización, la regulación y el paquete que devuelve `plugin check`.
- El [borrador #1](https://github.com/peromingo/rp2040-fan-control/pull/1) conserva la revisión original. La rama `integration/v0.8.1` reúne el commit etiquetado y su documentación para revisar la incorporación a `main`.
- Código, README y documentación posteriores pueden avanzar sin cambiar el tag ni los adjuntos ya publicados.

La evidencia vigente está en [VALIDATION-STATUS.md](VALIDATION-STATUS.md). El informe de noviembre sobre auditfix21 es histórico y no define los pendientes de RC2.

## Generación y verificación

La vía actual es tools/build_integration_plg.py, no los prototipos históricos de renderizado. El generador utiliza las fuentes, las plantillas transaccionales y pyserial fijado por hash. El README contiene los comandos y la opción de wheel sin conexión.

El generador incorpora el `pluginURL` estable en la definición de v0.8.1. El canal histórico de RC2 se genera por separado con `tools/prepare_update_manifest.py`, que añade su `pluginURL` y normaliza el nombre interno tras verificar el hash del paquete fuente. Consulta [SOURCE-PACKAGE-REVIEW.md](SOURCE-PACKAGE-REVIEW.md).

CI comprueba Python 3.11/3.12, PHP/shell, contratos y simulaciones, auditoría estructural, correspondencia del payload y generaciones reproducibles. Las ejecuciones de referencia están enlazadas en el resumen de validación. Para aprobar cambios nuevos, comprueba todos los trabajos del commit correspondiente, incluidos los omitidos o cancelados.

## Pruebas del plugin cerradas

- Instalación limpia del RC2 publicado con configuración inicial y servicio deshabilitado.
- Desinstalación y reinstalación del RC2 fuente, con los mismos scripts ejecutables que la variante publicada.
- Conservación de configuración/logs y ausencia de recuperación pendiente.
- Arranque con ENABLE y reinicio real sin ENABLE.
- Actualización real RC1 → RC2 desde Plugins, conservando exactamente la configuración.
- Flujo WebUI/IPC, modos, puerto serie y comunicación con el RP2040 en el montaje probado.
- Comprobación visual de actualizaciones y verificación de los adjuntos publicados.
- Corte lógico y reconexión serie, con aceleración de ambos ventiladores y retorno a la regulación.
- Pérdida parcial y total de fuentes de FAN1 y restauración en RC7-r2 con el firmware integrado.
- Actualización a v0.8.1 en el N100 y verificación de versión y SHA-256 desde su canal estable.

Estos resultados no certifican una instalación nueva del sistema operativo ni todas las versiones de Unraid. Python y smartctl siguen siendo requisitos externos; pyserial va incluido.

## Revisiones que siguen pendientes

- [ ] Revisar el diff completo contra main y la lista de archivos.
- [ ] Completar la revisión de procedencia y derechos de los materiales externos. El mantenedor ha declarado la autoría de su código y firmware. El PLG estable incorpora el icono original del proyecto. Los PLG históricos con el icono anterior, de procedencia por confirmar, se conservan en el archivo de `source-tree-review`.
- [ ] Revisar manualmente seguridad y privacidad; la auditoría estructural no sustituye una revisión de secretos o de contenido.
- [ ] Revisar compatibilidad y dependencias para las plataformas que se vayan a anunciar.
- [ ] Resolver hallazgos, revisar la PR y decidir su integración.

Las exclusiones de configuración local, logs, cachés, .env y dist/ están implementadas. Su existencia y los resultados automáticos se consideran comprobados; la revisión manual final de todo el contenido sigue pendiente. La licencia MIT está incluida, pero no sustituye la confirmación de derechos de cada componente.

## Procedimiento para futuras publicaciones

1. Identificar el commit revisado y ejecutar su CI completa.
2. Generar el PLG desde sus fuentes; verificar payload, scripts y dependencia fijada.
3. Preparar los metadatos del canal elegido y comprobar su URL antes de distribuir el PLG.
4. Repetir las pruebas afectadas por cambios de comportamiento; actualizar el resumen de validación sin incluir datos privados.
5. Crear el tag en el commit revisado y adjuntar únicamente el PLG y su checksum correspondientes.
6. Usar la marca prerelease mientras no se haya aprobado la promoción a estable.
7. Descargar los adjuntos publicados y verificar hash, versión, nombre interno y URL.

Publica un nuevo número de versión si cambia el ejecutable. Mantén las etiquetas de las versiones publicadas en sus commits originales.

## Canal de actualizaciones

El [canal estable](https://github.com/peromingo/rp2040-fan-control/releases/latest/download/rp2040-fan-control-webui-integration-serial-v2-auditfix19.plg) sirve el adjunto de la última versión estable de GitHub. RC2 consulta [su canal preview](https://github.com/peromingo/rp2040-fan-control/tree/source-tree-review/plugin/channels/preview) en `source-tree-review`, donde también se conservan [los PLG históricos y sus SHA-256](https://github.com/peromingo/rp2040-fan-control/tree/source-tree-review/plugin/candidates). La CI verifica RC2 con los archivos de una revisión fijada de esa rama. Conserva la rama mientras haya instalaciones que consulten su URL.

Comprobar actualizaciones no inicia ni reinstala el daemon. Instalar una actualización exige detener el servicio y retirar ENABLE mediante el auxiliar. La instalación conserva los ajustes y requiere un arranque explícito posterior.

## Referencias

- [Lista de tareas](PUBLICATION-CHECKLIST.md).
- [Estado de validación y límites](VALIDATION-STATUS.md).
- [Diseño del instalador actual](INSTALLER-DESIGN.md).
- [Notas de RC2](releases/v0.8.0-source-rc2.md).
