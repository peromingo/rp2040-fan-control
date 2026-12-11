# Controles OLED del plugin

Actualizado: 2026-12-10. **Órdenes y RC4 instalados en una unidad; el apagado visual normal falla
y hay una corrección separada pendiente de prueba en RAM.** El adaptador oled-recovery-rc1 ya está instalado y su arranque desde
main.py está comprobado en una unidad, pero no entiende órdenes UART para estos
controles. Mostrar botones activos sobre ese firmware daría una confirmación falsa.

## Acciones acordadas

| Control | Comportamiento | Confirmación |
| --- | --- | --- |
| Recuperar OLED | Reinicializa únicamente pantalla y bus OLED a través de la API existente; conserva intención de encendido/apagado. | En progreso hasta inicialización terminada; si está encendida, esperar frame completo; si está apagada, confirmar que termina apagada. No acredita píxeles correctos. |
| Apagar OLED | Fija apagado explícito, con el efecto visible del doble clic exterior. No detiene páginas/datos del daemon ni ventiladores. | Firmware confirma pantalla apagada después de aplicar el comando de pantalla. |
| Encender OLED | Fija encendido explícito y dibuja información actual. La recuperación de I2C sigue el presupuesto del adaptador. | Firmware confirma encendido y frame completo, o devuelve fallo/plazo agotado. |

La WebUI puede usar un único botón que cambie entre Apagar OLED y Encender OLED
según el estado confirmado. Internamente se envía ON u OFF, **no TOGGLE**, para
que un doble envío/reintento no invierta dos veces la pantalla. Si el estado es
desconocido se muestra como desconocido y no se deduce de CONNECTED del host.
El botón Recuperar OLED se distingue de Reiniciar servicio y no reinicia el MCU.

## Transporte y compatibilidad

- El daemon sigue siendo el único propietario de la serie. PHP publica peticiones
  IPC estrictas; no ejecuta mpremote, entra en REPL, abre el puerto ni reinicia nada.
- Añadir consulta inocua de capacidad versionada, sin asumir que todos los firmware
  la implementan. Sin respuesta válida reciente, controles deshabilitados con
  explicación; los comandos térmicos antiguos continúan funcionando.
- ID de petición, sesión de conexión y tiempos límite. Rechazar respuestas tardías
  o de otra sesión; al reconectar se invalida la capacidad/estado previo y no se
  repite una acción pendiente automáticamente.
- Una escritura al puerto no es aceptación por el firmware. Separar solicitado,
  aceptado, en progreso, aplicado, fallo, desconocido por desconexión y no soportado.
- Una sola acción pendiente; repetición del mismo ID debe devolver el resultado
  previo o en progreso, sin iniciar otra recuperación. Límite de frecuencia y
  memoria acotada; IDs diferentes recibidos mientras está ocupado devuelven ocupado.
- La capacidad solo anuncia controles OLED, no ACK de PWM ni medición de RPM.
- Receptor y respuestas acotados, sin bloquear a la espera de bytes, sin sleeps ni
  bucles de espera en el control. Preservar el presupuesto del parser existente.
  Las consultas/acciones OLED no renuevan el watchdog de comunicación térmica.

## Coherencia con controles físicos y alarmas

El doble clic exterior debe seguir funcionando; su cambio se refleja en estado
confirmado publicado por firmware. La UI no debe conservar un ON/OFF inventado al
recargar ni escribir preferencias a flash en cada clic. Apagado no es deshabilitar
la recuperación para siempre: se mantiene el comportamiento del adaptador vigente.

La base tiene avisos térmicos que fuerzan la pantalla y restauran después su estado
anterior. No sobrescribir esa intención desde una orden tardía. En el primer
incremento, ON/OFF durante una alerta térmica activa se rechazan con una respuesta
explicativa; la alerta tiene prioridad. Recuperación OLED debe conservar el estado
vigente, sin borrar ni renovar la alerta, ni modificar sus tiempos.

## Implementación y gates

| Orden | Entrega | Estado |
| --- | --- | --- |
| 1 | Registrar ensayo, instalación y arranque del adaptador | Completado; [evidencia](OLED-RECOVERY.md). |
| 2 | Definir acciones, compatibilidad, estados, alarmas y límites | Diseño documentado aquí. |
| 3 | Candidato de protocolo sobre la aplicación con oled-recovery-rc1 | Preparado offline: [oled-controls-rc1](../firmware/candidates/oled-controls-rc1/README.md), con checksum y conservación AST sobre copia privada. Sin instalación ni mezcla con identity/safety. |
| 4 | Canal del daemon, recepción de capacidad/resultados y estado | Implementado en candidato RC4; simulaciones y recepción acotada, una sesión por conexión. Sin prueba del plugin en placa. |
| 5 | IPC validado y WebUI con Recuperar y Apagar/Encender | Implementado en candidato RC4; IPC OLED separado de modos, CSRF/POST protegido, gates de capacidad y render/GET. Prueba real pendiente. |
| 6 | Simulaciones y MicroPython Unix | Firmware: 38 pruebas CPython y 19 checks MicroPython 1.29.0 Unix con IO artificial, completados. Integración del daemon/IPC/UI preparada en candidato RC4, con pruebas específicas adicionales. |
| 7 | Prueba del candidato en placa | Instalación, arranque persistente y UART correctos. Prueba visual: ON/RECOVER correctos; OFF congela. Powerfix y botón exterior pendientes. |
| 8 | Empaquetar candidato del plugin | RC4 preparado desde fuentes, sin instalar ni promocionar release/preview. Ver [integración](OLED-PLUGIN-INTEGRATION.md). |

No se debe probar un fallo real de alimentación sobre el array activo. El desarrollo
de código y las simulaciones no necesitan interrumpir el NAS. La instalación del
futuro firmware sí requiere otra ventana de mantenimiento: ejecutar main.py o
reiniciar la RP2040 repite la secuencia SATA.

## Candidato de órdenes preparado, 2026-12-10

El [contrato UART y sus límites](../firmware/candidates/oled-controls-rc1/README.md)
están implementados en el candidato, no en la placa. Incluye CAPS/STATUS,
RECOVER/ON/OFF, sesión lógica, IDs, aceptado frente a terminado, caché/colas
acotadas y prioridad de alerta/botón físico. La preparación sobre la copia real
conserva todo el AST de oled-recovery-rc1 al retirar las cuatro adiciones; no la
ejecuta ni instala. Las garantías temporales y eléctricas requieren ensayo en
placa. El firmware instalado y el plugin siguen sin estos controles nuevos.

## Ensayo RAM preparado, aún sin ejecución física

[run_oled_controls_ram_test.sh](../tools/run_oled_controls_ram_test.sh) descarga
herramientas fijadas por checksum desde un commit explícito. Requiere array
STOPPED, puerto by-id explícito, copia local verificada del main.py instalado,
referencia de discos y herramientas aisladas. Conserva una lectura fresca y no
escribe archivos de la placa. Ejecutar el candidato y volver al instalado repite
la secuencia SATA: solo durante mantenimiento, nunca con el array activo.

La [comprobación serie](../tools/check_oled_commands_serial.py) toma el bloqueo del
daemon, comprueba STOPPED/ausencia del daemon antes de escribir y envía mensajes
reales por CDC, sin REPL: CAPS/STATUS, OFF, RECOVER apagada, ON y RECOVER encendida.
Espera aceptación y final de la misma sesión/ID y verifica estado, con pausas
visibles. Durante el ensayo envía cada segundo la trama de arranque exacta que la
base acepta con ambos ventiladores al 100 %. Esto renueva intencionadamente el
watchdog térmico mediante tramas válidas; las órdenes OLED por sí solas no lo hacen.
No se inventan temperaturas ni se introducen nuevos comandos PWM del protocolo.

Diez regresiones del cliente usan periféricos/serie artificiales: flujo completo,
respuestas ausentes/incorrectas, DONE sin aceptación, fallo de escritura, límites
de entrada, puerta de mantenimiento y exclusión por bloqueo sin truncarlo. No
constituyen evidencia de funcionamiento de USB/I2C en el hardware real.

Después del ensayo correcto se compara la topología USB, se relee main.py sin
cambios y se vuelve a ejecutar la lectura instalada mediante mpremote run; se
recupera el daemon y se esperan los discos por identidad. Hay que confirmar
visualmente páginas actualizadas y ventiladores regulando antes de arrancar el
array. Una ejecución fallida se detiene, conserva la fase/registros y requiere
revisión; no repite acciones, no pulsa BOOTSEL ni restaura flash automáticamente.

Los [gráficos y animaciones OLED](OLED-VISUALS.md) quedan registrados como otro
incremento. No se añaden a este ensayo para poder valorar los controles por separado.

## Ensayo UART real completado en RAM, 2026-12-10

El mantenedor ejecutó el ensayo con array STOPPED. La placa confirmó capacidad,
aceptación y terminación de OFF (60 ms), RECOVER apagada (530 ms), ON (359 ms) y
RECOVER encendida (846 ms). Son observaciones de una ejecución, no límites máximos.
Estado final ON/ON, ready, disponible y frames completos; se confirmó por protocolo
que recuperar apagada conserva apagado. El mantenedor indicó que **no observó** el
apagado/encendido: no se marca esa comprobación visual como completada.

Topología USB coincidente antes/después, main.py persistente releído sin cambios
y seis discos/STOPPED/daemon reciente en tres muestras antes del ensayo, tras
arrancar RAM y tras volver al instalado. Se recuperó el daemon; el mantenedor sí
confirmó páginas actualizadas y ventiladores regulando al final, y comunicó que
iba iniciando el array. No se infiere prueba de IO de discos o medición continua
de PWM/SATA. Las tramas de mantenimiento ordenaron ambos ventiladores al 100 %.

El equipo volvió a oled-recovery-rc1 persistente, sin estas órdenes nuevas. El
[candidato del plugin](OLED-PLUGIN-INTEGRATION.md) añade ahora botones y backend;
su instalación/prueba en Unraid con el nuevo firmware sigue pendiente.

## Botones en placa: apagado normal no cualificado, 2026-12-11

La instalación persistente de órdenes y RC4, hash/readbacks, arranque MCU,
capacidad y seis discos se comprobaron. En la prueba visual, apagar dejó la imagen
congelada; recuperar apagada sí dejó negro, encender mostró páginas y recuperar
encendida volvió a dibujar. El apagado normal permanece fallido. La
[corrección powerfix](../firmware/candidates/oled-powerfix-rc1/README.md) reproduce
un caso de parámetro interrumpido en modelo, mantiene la API de RC4 y espera prueba
visual en RAM. La evidencia UART previa no equivale a píxeles apagados.
