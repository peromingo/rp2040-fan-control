# Validación de 0.8.0-source-rc3

Actualizado: 2026-11-27. RC3 es un candidato con validación funcional manual en dos
entornos Unraid. RC2 sigue siendo la prerelease publicada y el canal preview conserva
RC2; este registro no promociona ningún paquete ni modifica el firmware.

## Paquete y alcance

- Versión: `0.8.0-source-rc3`.
- SHA-256 del PLG: `c47776550584061234187ee419c58c4d52353b60d3fb6062e8e325a8ead3d9f2`.
- Archivo: `rp2040-fan-control-webui-integration-serial-v2-auditfix19.plg`.
- Fuentes del candidato: [commit 11b4d57](https://github.com/peromingo/rp2040-fan-control/commit/11b4d57c0c1d8e63831ff9425bf98e6ea20e4822).
- Payload: 62 archivos; las actualizaciones de este documento no regeneran el PLG.

Los resultados manuales proceden de salidas de comprobación y confirmaciones del
mantenedor. Se resumen sin publicar logs, capturas, nombres de equipos, direcciones
de red, identificadores de discos o placa, PID ni hashes de configuraciones locales.

## Cambios de RC3

- Copia del estado inmediatamente anterior a cada instalación, independiente de
  la copia histórica usada al desinstalar.
- Bloqueo compartido entre instalación y desinstalación; rechazo de diarios
  pendientes de otros candidatos.
- Licencias completas MIT y BSD de pyserial dentro del payload instalado.
- Identidad `rp2040-fan-control` y URL preview incorporadas desde el constructor;
  nombre del archivo PLG conservado para actualizar el plugin ya registrado.

El firmware, el protocolo serie, las curvas térmicas y los modos no cambian respecto
a RC2. La instalación manual no inicia el servicio, no graba firmware ni modifica
`/boot/config/go`.

## Comprobaciones automáticas del candidato

[CI de push](https://github.com/peromingo/rp2040-fan-control/actions/runs/43328020604)
y [CI de PR](https://github.com/peromingo/rp2040-fan-control/actions/runs/43328028406)
correctas para el commit del candidato: 98 pruebas por entorno Python 3.11/3.12,
con PHP, sintaxis shell, auditorías estructurales y construcción reproducible.

Las pruebas ejecutan los bloques reales del instalador en raíces temporales:
restauración de bytes y permisos tras fallos de copia y política, instalación
inicial fallida, interrupción mediante SIGKILL, recuperación del archivo local de
ejemplo, fallo de la propia restauración y reintento, bloqueo concurrente, rechazo
de diarios ajenos y textos completos de las licencias instaladas. Se conservan los
contratos de IPC, WebUI y configuración, y los escenarios de arranque simulado.

Las simulaciones no equivalen a una pérdida física de alimentación ni prueban las
salidas eléctricas. No se inyectaron estos fallos en los servidores.

## Comprobaciones manuales completadas

| Fecha | Entorno | Prueba | Resultado y límite |
| --- | --- | --- | --- |
| 2026-11-13 | Sin RP2040 | Actualización RC2 → RC3 desde Instalar plugin | Versión y checksum correctos; configuración conservada; PHP/sudoers válidos; servicio detenido, ENABLE ausente y ningún diario pendiente. Fue instalación explícita del candidato, no una oferta de actualización del canal preview. |
| 2026-11-13 | Sin RP2040 | Desinstalación y reinstalación de RC3 | Retirada del registro y reinstalación correctas; configuración, ajustes opcionales y logs conservados; sin recuperación pendiente. Al retirar RC3 se puede restaurar la base anterior de RC2. |
| 2026-11-13 | Sin RP2040 | Gancho startup sin ENABLE | El gancho está disponible y respeta el arranque deshabilitado. Es una prueba distinta del reinicio real posterior. |
| 2026-11-26 | Sin RP2040 | Reinicio real sin ENABLE | Tiempo de actividad de pocos minutos; RC3 instalado, servicio detenido, ENABLE ausente, sin procesos ni recuperación pendiente. No se atribuyeron como reinicios las salidas anteriores con varios días de actividad. |
| 2026-11-26 | Con RP2040 real | Actualización RC2 → RC3 | Descarga del mismo paquete, checksum y versión comprobados, copia previa, parada explícita y configuración/ajustes conservados. PHP/sudoers válidos; arranque explícito correcto tras instalar. |
| 2026-11-26 | Con RP2040 real | Estado, fuentes y comunicación serie | Estado reciente, AUTO, serie CONNECTED, envíos completados y lecturas térmicas válidas; tras la rampa de arranque, comandos coincidentes con los objetivos. Sin medición de RPM ni ACK del firmware. |
| 2026-11-26 | Con RP2040 real | WebUI y modos | El mantenedor confirma funcionamiento de refresco en directo, cambios SILENT/TURBO/AUTO y formularios sin página en blanco. El botón físico y la OLED tienen evidencia previa de RC2; no se registra aquí una nueva prueba específica de esos controles con RC3. |
| 2026-11-27 | Con RP2040 real | Reinicio real con ENABLE | RC3 activo tras el reinicio, ENABLE presente, un único proceso observado, estado reciente en AUTO y serie CONNECTED, sin fail-safe, avisos de fuentes ni recuperación pendiente. |

En el entorno sin controlador, una lista de puertos vacía es coherente con el
montaje; no demuestra el comportamiento ante una desconexión mientras se controla
hardware. La instalación limpia validada anteriormente corresponde a RC2: el ciclo
RC3 descrito aquí es actualización y reinstalación, no una instalación limpia de RC3.

## Pendientes y límites

- [ ] Preparar y probar un candidato separado de firmware con manejo robusto de
  errores y bloqueos; conservar copia recuperable y compatibilidad con dos canales,
  OLED, botón y secuencia SATA.
- [ ] Completar desconexión/reconexión física del RP2040 y observar el comportamiento
  de los ventiladores, primero con el firmware corregido y validado.
- [ ] Completar pérdida parcial y total de fuentes térmicas y su recuperación,
  incluida la comprobación física de las salidas.
- [ ] Revisar compatibilidad, dependencias, privacidad, materiales de terceros y
  alcance de las pruebas de instalación limpia del candidato final.
- [ ] Revisar la PR y decidir la publicación de canales o versión estable por separado.

Los porcentajes son órdenes de control, no RPM. CONNECTED y una escritura completa
no sustituyen a un ACK ni a una comprobación física del ventilador. La validación
del ciclo normal de RC3 no cierra los pendientes de seguridad del firmware.

La secuencia de trabajo se mantiene en [ROADMAP.md](ROADMAP.md).
