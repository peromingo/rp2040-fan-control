# Controles OLED del plugin

Actualizado: 2026-12-10. **Diseño aprobado como siguiente trabajo; aún no implementado
ni instalado.** El adaptador oled-recovery-rc1 ya está instalado y su arranque desde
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
| 3 | Candidato de protocolo sobre la aplicación con oled-recovery-rc1 | Pendiente; preparador offline debe verificar checksum y preservar el AST de la base al retirar las adiciones. No combinar identity/safety sin revisión. |
| 4 | Canal del daemon, recepción de capacidad/resultados y estado | Pendiente; propiedad única de serie, reconexión y tiempos límite. |
| 5 | IPC validado y WebUI con Recuperar y Apagar/Encender | Pendiente; protección CSRF, controles deshabilitados sin soporte y render después de POST. |
| 6 | Simulaciones y MicroPython Unix | Pendiente; IDs repetidos, trama rota, fallo I2C, apagado conservado, alerta, desconexión y no bloqueo del control térmico. |
| 7 | Prueba del candidato en placa | Pendiente; primera instalación con array detenido y copia recuperable. Verificar ambos canales, SATA, botón exterior y controles web. |
| 8 | Empaquetar candidato del plugin | Pendiente tras pruebas; no actualizar release/preview automáticamente. |

No se debe probar un fallo real de alimentación sobre el array activo. El desarrollo
de código y las simulaciones no necesitan interrumpir el NAS. La instalación del
futuro firmware sí requiere otra ventana de mantenimiento: ejecutar main.py o
reiniciar la RP2040 repite la secuencia SATA.
