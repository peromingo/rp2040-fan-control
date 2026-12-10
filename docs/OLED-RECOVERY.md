# OLED: incidente, recuperación y candidato

Fecha de evidencia comunicada: 2026-12-10. Tras un problema de alimentación, la
pantalla quedó negra; ventiladores y discos seguían presentes. Estado del daemon
reciente, serie conectada y sin fail-safe. Eso solo acredita el lado host, sin ACK
ni telemetría de pantalla. Un clic simple cambia de página; el doble clic controla
apagado/encendido. Las pulsaciones realizadas no recuperaron la imagen.

## Mantenimiento observado

Con el array STOPPED, daemon detenido y PWM ordenado al 100 %, mpremote resume
interrumpió el programa sin soft reset automático. Se observaron display_on=False,
oled_available=True, objeto OLED_Direct, reset OLED alto y ACK en 0x3c. La bandera
antigua no prueba salud de imagen: write_cmd/show ocultan errores I2C. No se
identificó ni manipuló el segundo dispositivo observado en el bus.

Una inicialización de pantalla sin reset mostró puntos según el usuario. Tras
reset exclusivo OLED y comandos comprobados, se mostraron negro y dos mitades;
el usuario describió rayas. La prueba posterior de texto grande fue legible.
Estas pruebas confirman que el panel pudo volver a dibujar, sin establecer la
causa eléctrica exacta ni demostrar ausencia de futuros fallos.

Antes de reejecutar, main.py se leyó y su hash coincidió con la copia privada
verificada. No se modificó ni grabó firmware. La reejecución del programa original
repitió su secuencia SATA; el bloque esperó los seis discos por sus series, STOPPED
y estado reciente/conectado del daemon en tres muestras consecutivas. Se recuperó
el proceso, sin avisos de fuentes; la diferencia inicial entre comando y objetivo
se corresponde con la rampa de arranque. El usuario confirmó páginas normales
actualizándose y comunicó después que iba arrancando el array. No se infiere una
validación completa de almacenamiento o un nuevo test del helper de espera genérico.

Los archivos leídos, hashes de la copia activa, identificadores y logs brutos
permanecen privados. La recuperación se hizo con el programa antiguo: no demuestra
la recuperación automática del nuevo candidato.

## Mejora preparada

El [candidato oled-recovery-rc1](../firmware/candidates/oled-recovery-rc1/README.md)
añade recuperación aislada con reintentos limitados, reset de pantalla programado,
transferencias comprobadas y dibujo fragmentado. El parche conserva el AST original
al retirar sus adiciones y no modifica las órdenes PWM, tramas térmicas, watchdog
de comunicación o secuencia SATA. No reinicia el MCU ni ejecuta de nuevo main.py.
El incremento está separado de identity/safety y no está instalado en el NAS.

La alternativa recomendada combina automático para errores I2C y una acción manual
para imágenes incorrectas con ACK. La API manual del adaptador está probada en
simulación; el botón de Unraid requiere un protocolo y backend posteriores:
capacidad comprobada, el daemon como único dueño de la serie, confirmación de
recepción y resultado por estado. Aceptar la petición no significa reparar píxeles.
Si el usuario apagó la pantalla, se conserva esa intención. No se debe ofrecer un
botón que reinicie servicio/MCU ni un acceso REPL para recuperar solo la OLED.

## Estado de validación

- 26 pruebas CPython del adaptador y preparador offline.
- 16 comprobaciones del módulo en MicroPython 1.29.0 Unix con bus/reset simulados.
- Generación sobre la copia real, sin ejecución de ese main.py privado.
- Sin instalación, prueba de I2C real, medición de latencias o nueva validación
  de ventiladores/discos en placa. Tampoco hay todavía botón ni comando UART.

La CI ejecuta las mismas pruebas. Fuente MicroPython fijada al commit usado para
identity-rc1; no se modifica el intérprete ni se distribuye su ejecutable. Próximo
gate: revisión del candidato y una sesión de mantenimiento acordada para validarlo
físicamente antes de ofrecer recuperación desde la WebUI con el array activo.

## Primer arranque del candidato en RAM, 2026-12-10

Tras corregir el zram virtual, wait_for_storage 0.1.1 capturó los seis discos y
confirmó STOPPED, daemon reciente y tres muestras estables en 4,02 s. Se verificaron
las herramientas, el manifiesto privado y el main.py original leído de la placa.
Con el daemon detenido se ordenó PWM máximo y se ejecutó el candidato completo
mediante mpremote resume run --no-follow desde RAM, sin copiarlo a la flash.
Se arrancó el daemon y la espera posterior confirmó seis discos, sin ausentes o
adicionales, STOPPED y tres muestras estables en 8,03 s. El usuario confirmó páginas
normales actualizándose y ventiladores girando. El main.py persistente sigue siendo
el original; no se infiere cualificación de fallos o de tiempos por este arranque.

La [comprobación de dispositivo](../tools/check_oled_recovery_on_device.py) prepara
la siguiente fase: con array detenido y daemon parado, la entrada REPL interrumpe
el candidato y se ordena PWM máximo en ambos canales. Exige la versión del adaptador
esperada; solicita recuperación manual, inyecta una excepción software en el bus
sin desconectar nada y espera el backoff real de 30 s y un frame completo con ACK.
Después comprueba recuperación conservando apagado y vuelta a encendido. Lee los
niveles SATA/PWM y el instante de última trama antes/después, sin escribir GPIO14/24
ni renovar el watchdog térmico. Los niveles coincidentes al final no sustituyen a
una medida eléctrica continua. Tampoco simula un fallo de alimentación o cable.

Tres regresiones del procedimiento con periféricos artificiales validan el flujo,
rechazo de versión incorrecta y fallo PWM intentando ambos canales. La ejecución
física de esta siguiente comprobación sigue pendiente. Se necesita un indicador
explícito de mantenimiento para ejecutar el archivo; no debe instalarse como main.py,
usarse con array activo ni incorporarse al botón del plugin. El host debe verificar
STOPPED y propiedad exclusiva del puerto; el indicador no detecta el array por sí mismo.
