# Lectura actual y contraste del candidato de firmware

Fecha: 2026-11-27. Alcance: evidencia de mantenimiento y revisión estática.
El código leído del dispositivo y sus hashes quedan en las copias privadas del
mantenedor. No se incorporan a GitHub de forma automática.

## Evidencia comprobada

- La referencia pública histórica sigue intacta: 18936 bytes y el hash publicado
  en [su manifiesto](../firmware/rp2040/reference-manifest.json).
- El main.py actual leído del RP2040 tiene 27650 bytes y es distinto de esa
  referencia, también al comparar su árbol de sintaxis. La declaración anterior
  de continuidad queda superada por esta lectura directa.
- Se copiaron los 13 archivos regulares de la raíz al host y a un segundo equipo.
  Se verificaron los 13 SHA-256 en la copia externa y la igualdad entre las dos
  copias independientes de main.py. boot.py no aparece en el listado de raíz.
  Esta evidencia no inventaría módulos congelados ni representa un volcado de flash.
- El intérprete informa MicroPython v1.29.0, 2026-08-24, rp2, RPI_PICO,
  Raspberry Pi Pico with RP2040. No se ha comparado su binario con un UF2 oficial.
- La inspección del main.py actual encontró importaciones de machine, time,
  framebuf, sys y uselect; no importa el ssd1306.py auxiliar presente en la copia.
  El código se analizó sin ejecutarlo en el equipo de revisión.

Durante la intervención, el array estaba detenido y había refrigeración externa.
Se detuvo el daemon y se accedió con puerto explícito y mpremote 1.26.0 usando
resume, que evita el soft reset automático de esa herramienta pero interrumpe el
programa para acceder a REPL. Se ordenó 100 % a los dos objetos PWM existentes.
Después se reejecutó el mismo programa almacenado, incluida su secuencia SATA,
y se arrancó RC3. El estado observado fue reciente, AUTO y serie conectada sin
fail-safe. El mantenedor confirmó que OLED y ventiladores funcionaban.

No se escribió firmware, no se instaló safety-rc1 y no se ensayó BOOTSEL. El estado
CONNECTED acredita el lado host; no existe ACK del firmware ni lectura de RPM.
La reejecución observada no prueba una restauración por escritura ni un arranque
en frío. Tampoco acredita que el array se haya iniciado después.

## Contraste estático

Esta tabla compara el main.py privado leído con el candidato público
[0.1.0-safety-rc1](../firmware/candidates/safety-rc1/README.md).
No sustituye a pruebas del candidato en MicroPython o hardware.

| Aspecto | Programa actual leído | Candidato safety-rc1 | Decisión o prueba pendiente |
| --- | --- | --- | --- |
| Secuencia SATA | GPIO14/24 con esperas 200/400/1500 ms | Conserva niveles y esperas | Medir efectos eléctricos de reset; no armar WDT de hardware |
| Orden inicial PWM | 40 %, después del reset OLED | 100 %, antes del reset OLED, ambos después de SATA | Validar arranque, alimentación y ambos ventiladores |
| Validación de tramas | Valida antes de aplicar; trama normal exige ocho páginas y un modo; excepción exacta para el arranque de cuatro páginas | Admite páginas y modo opcionales, hasta ocho páginas, incluidos comandos solo PWM | Resolver la política de formatos; no presentar mayor permisividad como mejora de seguridad |
| Límite de entrada | 512 caracteres; descarta exceso y bytes no ASCII hasta terminador | 1024 bytes; descarta exceso, no ASCII y controles | Validar tamaño máximo del host y decidir qué controles se admiten |
| Presupuesto RX | 64 bytes por ciclo | 128 bytes o 4 ms por ciclo | Medir respuesta real a tramas largas, botón y watchdog |
| Aplicación PWM | Intenta ambos canales; ante fallo intenta máximo en cada uno; solo renueva temporizador tras aplicación correcta | Aplicación validada y salida segura ante error; temporizador tras aplicación correcta | Ensayar fallos simulados relevantes de la base actual y después periféricos físicos |
| OLED | Implementaciones nulas ante fallo de inicialización; captura errores de escrituras I2C | Aislamiento y desactivación de la pantalla ante errores propagados | Comprobar pérdidas de bus y llamadas bloqueantes; no prometer recuperación de bloqueo total |
| Gracia inicial | Al habilitar el watchdog después de 15 s vuelve a fijar la última trama al instante actual | Tras primera trama exige otra en 10 s; sin tramas mantiene máximo y cambia estado a los 15 s | Acordar y probar el cambio de plazo |
| Salida fatal | Captura Exception e intenta máximo en cada PWM | finally para salida normal, Exception y BaseException, incluidos KeyboardInterrupt/SystemExit | Validar comportamiento en MicroPython; una escritura fallida no garantiza salida eléctrica |
| Identidad y ACK | Sin respuesta ACK ni identidad de versión propia | Sin ACK nuevo | Paso independiente de protocolo y daemon |
| WDT de hardware | No encontrado en la inspección | No implementado ni armado | Recuperación y comportamiento SATA antes de habilitarlo |

Las 32 pruebas simuladas publicadas siguen siendo válidas para su candidato y
la compatibilidad con las tramas generadas por RC3. No demuestran equivalencia
funcional completa con el programa privado leído, ni prueban rechazo de todas
las entradas que ese programa rechaza. Debe añadirse esa decisión de contrato
antes de aprobar un siguiente candidato.

## Resolución de la política de tramas

El candidato posterior [safety-rc2](../firmware/candidates/safety-rc2/README.md)
conserva la forma observada: arranque exacto de cuatro páginas al 100 % o tramas
normales de ocho páginas con modo obligatorio. Rechaza campos largos en vez de
truncarlos, exige alertas completas y vuelve a límites de 512 bytes/64 bytes por
turno. Conserva el presupuesto temporal de 4 ms y endurece tokens de porcentajes
sin signos/espacios y caracteres de control. Estas restricciones deliberadas no
pretenden igualdad con todas las entradas toleradas por el programa actual.

27 pruebas nuevas, más las 32 de safety-rc1, validan la política en simulación y
las tramas producidas por RC3. Se cierra esa decisión de formato; siguen abiertos
el contraste completo de funciones, la ejecución en MicroPython y los ensayos de
recuperación. La tabla anterior describe la comparación histórica con safety-rc1.

## Qué sigue abierto

1. Completar el contraste de funciones más allá del contrato de tramas resuelto; mantener
   separadas las mejoras ya existentes y los cambios deliberados del candidato.
2. Preparar una imagen de recuperación correspondiente al intérprete identificado,
   con procedencia, versión y hash verificados; no asumir copia binaria del instalado.
3. Comprobar acceso BOOTSEL y recuperación en la revisión física de la X4 durante
   mantenimiento. No confundir el botón de la Top Board con BOOTSEL.
4. Ensayar restauración de archivos y validación tras arranque controlado. El paso
   observado solo reejecutó archivos que seguían presentes.
5. Ejecutar las pruebas del candidato en MicroPython y después en hardware con
   protección del almacenamiento y refrigeración. Mantener WDT de hardware desarmado.

El PLG RC3, preview, referencia histórica y candidato permanecen sin cambios de
código por este registro. Los pasos 5–7 del [seguimiento](ROADMAP.md) siguen en curso.

La [imagen propuesta de recuperación](FIRMWARE-RECOVERY-RUNTIME.md) está descargada
e inspeccionada con procedencia y hash registrados. Identificación de GPIO del
host, revisión física y pruebas de entrada/salida BOOTSEL y restauración escrita
siguen pendientes; no se ha accedido al dispositivo durante esa preparación.

## Evidencia posterior de flash completa

El [ciclo del 2026-11-30](FIRMWARE-RECOVERY-VALIDATION.md) verificó entrada BOOTSEL
por MicroPython, lectura completa de 2048 KiB de flash con picotool y retorno al
programa existente. La copia externa pasó checksum y estructura UF2. La inspección
offline confirmó que los 13 archivos coinciden byte por byte con el readback
anterior y que todos los bytes cubiertos por el UF2 oficial de MicroPython 1.29.0
coinciden en las mismas direcciones del volcado completo. No se ha probado
escritura/restauración ni ejecutado un candidato safety en hardware.

La entrada BOOTSEL independiente se comprobó también el 2026-11-30 mediante el
botón físico de la X4, seguida de retorno y recuperación del servicio. Se cierra
esa parte de la preparación; restauración escrita y pruebas de candidatos siguen
pendientes. Véase [el ciclo físico](FIRMWARE-RECOVERY-VALIDATION.md).


## Actualización del 2026-12-03

La [restauración escrita de la misma imagen](FIRMWARE-RECOVERY-VALIDATION.md) ya
se comprobó con retorno al programa y recuperación posterior de todos los discos.
El incremento [identity-rc1](../firmware/candidates/identity-rc1/README.md) se preparó
localmente sobre el readback privado sin ejecutarlo: su AST original se conserva
al retirar las tres adiciones de identidad. No incorpora los cambios safety ni
publica el readback. Instalación, prueba en MicroPython y consulta real pendientes.
