# Botones OLED: candidato de plugin

Fecha: 2026-12-10. Candidato **0.8.0-source-rc4-oled-buttons**, preparado para
revisión y pruebas. Instalado en una unidad para mantenimiento el 2026-12-11; fallo de apagado
visual registrado abajo. No publicado como release ni cambiado el canal preview. El PLG no instala ni modifica firmware de la placa.

## Comportamiento

- Pantalla OLED muestra estado confirmado Encendida, Apagada o Desconocido.
- Recuperar OLED solicita RECOVER y conserva intención de apagado del firmware.
- El otro botón muestra Apagar OLED o Encender OLED según la intención reciente
  confirmada. Envía OFF/ON explícito, no TOGGLE. El doble clic exterior se mantiene
  y su efecto llega a la UI mediante STATUS.
- El firmware debe anunciar oled-controls-rc1 y devolver estado reciente. Sin ello
  los botones permanecen deshabilitados con explicación. CONNECTED, por sí solo,
  no habilita controles. El firmware persistente del equipo de pruebas aún es
  oled-recovery-rc1, por lo que allí se espera este estado deshabilitado.
- Alerta activa: apagar/encender deshabilitado; recuperar sigue conservando la
  alerta. Estado caducado, desconexión, respuesta ausente o fallo del refresco web
  deshabilitan controles y no inventan que la pantalla está encendida/apagada.
- Formulario protegido por el gateway CSRF de Unraid; POST directo al endpoint
  PHP prohibido. La publicación conserva link atómico sin sobrescribir pendientes
  y la navegación GET después de POST evita la página en blanco/reenvío del form.

## Propiedad de serie y control térmico

El [canal OLED](../src/unraid/fan_control/oled_channel.py) no abre puertos, reinicia
servicios ni ejecuta REPL. SerialManager conserva un único dueño del puerto y
multiplexa MODE/OLED en recepción con límites de bytes y línea. Tras enviar la
trama térmica puede transmitir como máximo una línea OLED opcional por vuelta.
Las escrituras OLED no actualizan last_tx_ok ni limpian fail-safe térmico.
Un error real de escritura serie invalida conexión/capacidad; no se reenvía la
acción. Un error del decodificador opcional no debe eliminar los modos físicos.
No se añade WDT, reset MCU ni modificación de PWM/SATA por los botones.

CAPS se consulta como máximo cada 20 s y STATUS cada 2 s, según las vueltas del
bucle existente. No hay sleeps ni espera síncrona de respuestas en el canal.
La escritura nativa conserva write_timeout del gestor y puede demorar el bucle;
no se promete latencia absoluta ni equivalencia temporal sin medida en placa.
El tráfico se limita a firmware que confirme capacidad; un firmware antiguo solo
recibe la consulta opcional inocua y sigue recibiendo las tramas térmicas normales.

Sesión nueva por conexión; estado/capacidad invalidado al desconectar. Consultas
caducan en 20 s; capacidad a los 45 s y estado a los 15 s. La aceptación no implica
terminación; DONE exige sesión, ID y acción coincidentes y ACCEPTED previo.
El host permite hasta 35 s por los tiempos de SMART/observación del bucle; el
límite de operación del firmware sigue siendo 5 s. Respuestas fuera de plazo o
sesión se ignoran, no se reintenta automáticamente y se muestra resultado
DESCONOCIDO. Después de DONE/ERROR se vuelve a consultar STATUS.

## IPC separado

| Canal | Petición | Resultado | Repeticiones |
| --- | --- | --- | --- |
| Modos existentes | command.json | command-result.json | seen-requests.json |
| OLED | oled-command.json | oled-result.json | oled-seen-requests.json |

Se conservan permisos y validación de directorio root sin escritura de grupo/otros.
Una petición OLED incluye versión 1, ID, tiempo, set_oled, comando y sesión; ON/OFF
además incluyen intención previa. El daemon vuelve a validar sesión/frescura/estado
antes de enviar. Las respuestas usan solo campos acotados, sin publicar errores
arbitrarios del firmware. Una publicación fallida se reintenta sin repetir la
orden. Una espera o fallo de resultado OLED no ocupa el IPC de TURBO/AUTO/SILENT.

## Validación

- Pruebas del canal: capacidad/estado, firmware antiguo, sesión incorrecta,
  entrada malformada, aceptación/final, plazo, reconexión, estado físico/alerta,
  caché de resultado, aislamiento del watchdog, límite de RX e IPC separado.
- Simulación que une el IPC real, SerialManager, controlador de firmware público
  y periféricos artificiales; una operación OLED no bloquea la petición de modo.
- Ejecución del JavaScript real en DOM artificial: etiqueta ON/OFF, estado viejo,
  firmware no compatible, fallo de fetch y deshabilitado al enviar.
- Contratos PHP ejecutados en CI: gates, publicación aislada, formulario completo,
  resultado correcto sin anunciar un cambio de modo, caducidad acumulada y POST
  directo rechazado. No equivalen a una prueba visual dentro de Unraid.
- PLG construido desde fuentes y wheel fijada, verificación de payload, licencias,
  hashes y construcción reproducible. Revisar la CI del commit concreto.

Pendiente: instalar el candidato del plugin durante mantenimiento, comprobar con
firmware antiguo que los controles quedan deshabilitados y probarlos en Unraid
con oled-controls-rc1 activo. Confirmar visualmente apagado/encendido, recuperación,
botón físico, alertas, ventiladores y discos. El ensayo UART previo no sustituye
esa prueba del plugin. Los gráficos/animaciones siguen en otro incremento.

## Instalación controlada preparada, 2026-12-11

[install_oled_controls_rc4.sh](../tools/install_oled_controls_rc4.sh) fija fuentes y
PLG al commit revisado y verifica sus hashes públicos. Requiere --install, host,
puerto by-id explícito, directorio de copia anterior y checksums privados de base
/candidato aportados por el operador. Sin argumentos no entra en mantenimiento.
No se publican hashes de la aplicación privada ni identificadores del dispositivo.

Comprueba STOPPED, versión anterior RC3, configuración, herramientas y referencia
de discos antes de detener el servicio. Guarda paquete/configuración anteriores,
genera el candidato privado con AST conservado y verifica su hash esperado.
Instala RC4 con el daemon detenido, comprueba sintaxis PHP/sudoers y configuración
conservada; después toma el bloqueo del daemon y ordena PWM máximo en ambos
canales. Lee y verifica main.py actual antes de subir un archivo temporal; verifica
su lectura antes de rename, y vuelve a leer/verificar main.py definitivo.

Solicita un único machine.reset() para probar arranque persistente, espera el
puerto, inicia RC4 y verifica discos/daemon. La referencia de discos se conserva;
solo se cambia explícitamente la versión esperada del daemon en otra copia para
la actualización. Finalmente exige capacidad y estado OLED recientes del firmware.
No inicia el array ni pulsa los botones por el usuario; la prueba visual posterior
se hace en la WebUI con el array todavía detenido. Los fallos no repiten reset ni
reinstalan/restauran automáticamente: conservan fase, copias y salida para revisión.

La instalación real de este conjunto y la observación de los botones continúan
pendientes hasta recibir los resultados del mantenedor. Cuatro comprobaciones de
sintaxis/preflight/orden de verificación del runner no son una simulación completa
de escritura física o corte de alimentación.

## Instalación real y resultado visual, 2026-12-11

RC4 instalado con hash correcto; PHP y sudoers válidos, configuración conservada.
main.py anterior, temporal y definitivo releídos/verificados; un reinicio de la
RP2040 confirmó arranque persistente de las órdenes. Seis discos por identidad,
STOPPED y daemon RC4 reciente en tres muestras (10,12 s), capacidad y estado OLED
ready/ON recientes y controles habilitados. El mantenedor probó los cuatro pasos:
OFF dejó imagen congelada; RECOVER apagada dejó negro; ON y RECOVER encendida
mostraron páginas. **El criterio visual de apagado normal falla.** No se considera
completada la cualificación de los botones ni se promociona RC4.

La [corrección separada](../firmware/candidates/oled-powerfix-rc1/README.md) agrupa
comando de dirección y parámetros para impedir un OFF intercalado. Un modelo con
estado reproduce el contraejemplo anterior; la causa eléctrica exacta no está
confirmada. El ensayo en RAM con el PLG RC4 pasó los cuatro pasos. Apagar deja negro,
recuperar apagada conserva el negro, encender devuelve las páginas y recuperar
encendida las devuelve tras un parpadeo. Se recuperaron los seis discos y el
daemon al cargar el candidato. Pendientes instalación persistente y comprobación
visual después del reinicio.
