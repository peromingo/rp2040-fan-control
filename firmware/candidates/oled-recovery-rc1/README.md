# Candidato OLED 0.1.0-oled-recovery-rc1

Fecha: 2026-12-10. **Preparado offline; no instalado ni aprobado para la placa.**
26 pruebas CPython y 16 comprobaciones del módulo en MicroPython 1.29.0 Unix con
I2C/reset simulados. El primer arranque completo en RAM en RP2040 fue observado con
páginas actualizándose, ventiladores girando y seis discos recuperados. La
recuperación automática/manual en hardware y sus tiempos siguen pendientes. Es independiente de identity-rc1 y safety-rc1/rc2; no cambia el PLG.

## Decisión: automático y manual como complemento

El incidente de la OLED quedó recuperado con reinicialización, reset exclusivo de
pantalla y prueba de texto, conservando el mismo main.py verificado. La OLED
respondía en I2C y el programa tenía display_on=False. Esas observaciones no prueban
la causa exacta de la alimentación ni permiten atribuir el fallo inicial solo al
apagado lógico. La [evidencia](../../../docs/OLED-RECOVERY.md) distingue lo observado.

La recuperación automática sirve para fallos detectables de I2C; no puede saber si
los píxeles muestran una imagen correcta cuando todas las escrituras tienen ACK.
Por eso se prepara además request_recovery(now), una operación manual del adaptador
que permite reconfigurar una OLED aparentemente conectada. Devuelve aceptado/en
cola, no confirma éxito visual. status() muestra etapa, disponibilidad de transporte,
intentos, errores, inicializaciones y frames completos enviados con ACK.

El botón futuro **Recuperar OLED** debe usar el daemon propietario de la serie,
negociar capacidad con el firmware y distinguir solicitado, en progreso y resultado.
No debe abrir otro cliente serie, entrar en REPL, reiniciar el daemon, ejecutar
main.py ni resetear el RP2040. Su backend/IPC/orden serie y confirmación siguen
pendientes: **este candidato no expone comandos UART ni añade aún el botón**.
No usar el estado CONNECTED del host como confirmación de recuperación de pantalla.

## Recuperación y dibujo

- El mismo bytearray de 512 bytes sigue unido al FrameBuffer original. show()
  conserva una instantánea en RAM; solo se guarda el último frame pendiente.
- service(now, display_on) hace una transición o una transferencia pequeña por
  turno; como máximo 32 bytes de píxeles por transferencia, solo a 0x3c. No hace
  escrituras a otros dispositivos del bus.
- Se exige ACK de cada comando y de cada fragmento completo. Un error o escritura
  parcial marca la OLED no disponible sin lanzar el error al control térmico.
- Reintentos espaciados 30 s, hasta tres por episodio; después se deshabilita la
  recuperación automática hasta una petición manual o un apagado/encendido explícito.
- Los pulsos del reset OLED conservan 100 ms bajo y 100 ms alto, programados por
  etapas con ticks_diff, sin sleep. Solo se usa el objeto GPIO22 ya existente.
- La fábrica del bus usa únicamente GPIO28/29, 100 kHz y timeout SCL de 5000 us.
  No recrea PWM ni manipula GPIO14/24, SATA, reloj del controlador o WDT.
- Respeta display_on=False: no comienza un reintento automático mientras está apagada.
  Si se solicita recuperación manual, termina configurada y apagada. No modifica
  display_on ni interpreta la consulta como una trama térmica válida.
- La operación manual no hace IO de inmediato, se rechaza mientras hay recuperación
  en progreso y se limita a una petición aceptada por cada cinco segundos.

Los fragmentos requieren varios turnos para completar un frame; se conserva una
instantánea para evitar mezclar datos de dos páginas. Dibujo y nuevos estados de
recuperación son cambios deliberados, pendientes de tiempos y validación física.
Un timeout de SCL no es un límite absoluto de duración de toda llamada nativa:
no se garantiza preempción de un bloqueo total ni ausencia absoluta de variación
de latencia. El firmware original mantiene su watchdog de comunicación y su
manejador fatal, sin armar un watchdog de hardware.

## Preparación local

El [preparador](../../../tools/prepare_oled_candidate.py) recibe una copia privada y
su checksum explícito. Rechaza disposición o uso de OLED no reconocidos. Inserta
la clase del adaptador, sustituye el objeto OLED conservando su buffer y añade
service/actualización de oled_available en el bucle. Al retirar esas cuatro
adiciones, debe reproducirse todo el AST de la base original. Eso conserva los
nodos de control térmico, parser, watchdog, botón, modos y secuencia SATA; no
prueba equivalencia temporal ni funcionamiento eléctrico del nuevo adaptador.

```text
python3 tools/prepare_oled_candidate.py \
  --input COPIA_PRIVADA_MAIN_PY \
  --expected-sha256 HASH_LOCAL_VERIFICADO \
  --output DIRECTORIO_PRIVADO_NUEVO_FUERA_DEL_REPOSITORIO
```

La preparación sobre el readback real pasó sin ejecutar ni publicar la base.
La salida nueva usa permisos 0700 y main.py/manifest.json, 0600; no sobrescribe la
entrada. Ese main.py y sus hashes privados no se suben al repositorio.
Los candidatos identity y safety existentes conservan sus bytes; no se combinan
automáticamente. No hay órdenes de instalación en este documento.

## Pruebas y próximos gates

26 pruebas cubren inicio, turnos presupuestados, dibujo fragmentado, instantáneas y
coalescencia, ACK parcial, fallos de bus/reset, límite de reintentos, apagado manual,
petición en cola, petición con OLED conectada, rearme, rollover, controles originales
ejecutándose pese al fallo de pantalla en un fixture público y conservación AST.
Se ejecutan aparte 16 comprobaciones en MicroPython Unix, con reloj modular real
y periféricos simulados; no son pruebas físicas de I2C.

Pendiente: validar en la placa durante mantenimiento con recuperación de la copia
original, observar ventiladores/discos/OLED/botón y medir latencias; después diseñar
el protocolo de capacidad/estado/confirmación y el botón del plugin. La recuperación
manual de la OLED antigua no valida este candidato. El NAS sigue ejecutando su
programa original mientras se prepara esta ampliación.

Contrato de timeout SCL y ACK de writeto: [documentación oficial de MicroPython
1.29.0](https://docs.micropython.org/en/v1.29.0/library/machine.I2C.html).

La [evidencia del primer arranque en RAM](../../../docs/OLED-RECOVERY.md) no
modificó main.py en flash ni instala el candidato permanentemente. La siguiente
comprobación física está preparada como procedimiento separado de mantenimiento;
no se usa como mecanismo del futuro botón con el array activo.
