# Órdenes OLED 0.1.0-oled-controls-rc1

Fecha: 2026-12-10. **Instalado en una unidad; fallo de apagado visual normal registrado el 2026-12-11.**
Se añade sobre la aplicación privada que ya contiene el adaptador exacto
[oled-recovery-rc1](../oled-recovery-rc1/README.md). No combina identity o safety,
no cambia el firmware público histórico ni el PLG vigente. El candidato RC4
añade daemon/WebUI para estas órdenes; su instalación y prueba reales siguen pendientes.

## Órdenes y confirmación

Cada petición es ASCII, termina en un único LF y contiene cinco campos:

```text
?OLED|1|SESION|ID|CAPS
?OLED|1|SESION|ID|STATUS
?OLED|1|SESION|ID|RECOVER
?OLED|1|SESION|ID|OFF
?OLED|1|SESION|ID|ON
```

SESION e ID son 16 caracteres hexadecimales minúsculos, distintos de todo ceros.
El futuro daemon debe generar una sesión nueva por conexión e IDs nuevos por
petición; el mismo ID se reutiliza solo para consultar una acción incierta, no
para enviar otra distinta. Estos campos correlacionan respuestas: no autentican
clientes ni identifican físicamente una placa.

Primero se solicita CAPS. Una respuesta válida establece una sesión lógica de
60 s, renovada por órdenes válidas de esa sesión. Sin esa consulta o con sesión
incorrecta/caducada, no se acepta ninguna acción. El host debe invalidar sus datos
al desconectar/reiniciar y negociar de nuevo; no hay detección de conexiones CDC
ni autenticación añadida por el módulo. Otra sesión no puede apropiarse de una
acción pendiente. El dispositivo no genera respuestas espontáneas.

Respuestas, siempre con sesión e ID de la petición:

```text
!OLED|1|SESION|ID|CAPS|0.1.0-oled-controls-rc1|recover,on,off,status
!OLED|1|SESION|ID|ACCEPTED|RECOVER
!OLED|1|SESION|ID|DONE|RECOVER
!OLED|1|SESION|ID|ERROR|I2C
!OLED|1|SESION|ID|STATUS|ON|ON|ready|1|0|12
```

STATUS contiene intención ON/OFF, alimentación lógica confirmada ON/OFF/UNKNOWN,
etapa del adaptador, disponible 1/0, alerta térmica activa 1/0 y contador de frames
completos. UNKNOWN se usa si el adaptador no está disponible; no se confía en un
estado de alimentación antiguo. No son mediciones eléctricas ni prueba visual.
La consulta refleja los cambios del botón exterior; el futuro daemon deberá
consultarla como máximo una vez por segundo. CAPS y STATUS comparten ese límite.

ACCEPTED significa en cola del controlador opcional. DONE se produce después de
la operación comprobada por I2C, no solo por haber escrito al puerto. Para ON se
requiere un nuevo frame; si había un frame previo en vuelo se espera también su
terminación para no confundirlo con el nuevo dibujo. Para OFF se comprueba que el
adaptador aplicó apagado. Para RECOVER se exige una nueva inicialización y estado
coherente con la intención vigente; si sigue encendida, también un frame completo.
Mientras está apagada no se exige dibujar para declarar terminada la recuperación.
ACK y DONE no demuestran que los píxeles sean correctos ni confirman PWM/RPM.

Errores definidos: NO_SESSION, BUSY, ID_REUSE, RATE_LIMIT, ALERT_ACTIVE,
SUPERSEDED, I2C, TIMEOUT e INTERNAL. Un fallo de transmisión deja el resultado
host desconocido; no debe interpretarse como fallo de pantalla ni repetirse
ciegamente la operación. Los errores sintácticos/versiones desconocidas se
consumen sin respuesta para no reflejar entradas arbitrarias. Se reserva ?OLED|;
las demás tramas pasan al parser anterior.

## Efectos y límites

- RECOVER solo solicita la API del adaptador existente; conserva intención de
  pantalla y alertas. No vuelve a ejecutar main.py ni reinicia la RP2040.
- ON/OFF son asignaciones explícitas; no existe TOGGLE, para evitar dobles
  inversiones ante reintentos. ON dibuja la página actual; OFF borra el buffer
  y el adaptador aplica apagado, como el efecto del doble clic exterior.
- Alerta térmica activa: ON/OFF devuelven ALERT_ACTIVE. Si aparece durante una
  acción pendiente, tiene prioridad. RECOVER no modifica la alerta ni sus tiempos.
- Un cambio del botón físico que contradiga un ON/OFF pendiente da SUPERSEDED;
  el controlador no vuelve a imponer la orden antigua.
- No se importan machine ni otros módulos de hardware, crean GPIO/PWM, escriben
  líneas SATA, manipulan watchdog, cambian modo térmico o actualizan last_valid_packet.
  Acceso de escritura a la base: display_on y last_scroll_time; para dibujar se
  usa su función original render_current_page y la API de buffer del adaptador.
- Una acción pendiente, cuatro resultados terminales y cuatro líneas de salida
  como máximo. Repeticiones del mismo par sesión/ID y acción devuelven en curso o
  el resultado guardado; otro uso del mismo ID devuelve ID_REUSE. La ventana de
  deduplicación es finita y no persiste tras reset: no se promete exactamente una
  ejecución para siempre. Consultas CAPS/STATUS no se guardan en esa caché.
- Una acción nueva aceptada por segundo como máximo; el adaptador conserva además
  su separación de 5 s entre recuperaciones manuales. Una acción expira a los 5 s;
  un reintento automático de I2C posterior es independiente y no convierte un
  ERROR previo en DONE. La intención ON/OFF ya aplicada no se revierte al caducar.
- Si la cola de salida está llena no se aceptan nuevas acciones; un resultado
  terminal no transmitido puede consultarse repitiendo el mismo ID mientras siga
  en la caché. No hay reenvío automático de acciones ni bucles esperando respuesta.
- Como máximo una escritura de hasta 160 caracteres por turno, separada al menos
  20 ms y precedida de poll(0)/POLLOUT. Error/HUP/escritura parcial deshabilita
  nuevas órdenes hasta reiniciar el programa. Una acción aceptada puede haber
  cambiado ya la intención: el host debe declarar resultado desconocido si pierde
  el transporte. No bloquea esperando al host; las llamadas nativas, sin embargo,
  no son preemptibles y no se garantiza una latencia máxima absoluta.

El presupuesto original de recepción de 64 bytes por vuelta y máximo 512 caracteres
se conserva. Las órdenes OLED no cuentan como tramas térmicas ni renuevan su
watchdog: sin mensajes de control, la protección de ventiladores sigue siendo la
de la base. El código opcional añade trabajo, memoria y escritura CDC; conservar
AST y simular aislamiento no prueba equivalencia temporal ni eléctrica en placa.

## Preparación privada

[prepare_oled_controls_candidate.py](../../../tools/prepare_oled_controls_candidate.py)
verifica checksum explícito de entrada, clase OLEDRecovery exacta, configuración
I2C OLED conocida, límites del parser y disposición del bucle. Inserta una clase,
una instancia, un servicio por vuelta y un interceptor antes del parser térmico.
Retirar esas cuatro adiciones debe recuperar todo el AST original.

```text
python3 tools/prepare_oled_controls_candidate.py \
  --input COPIA_PRIVADA_DEL_MAIN_CON_RECUPERACION_OLED \
  --expected-sha256 HASH_LOCAL_VERIFICADO \
  --output DIRECTORIO_PRIVADO_NUEVO_FUERA_DEL_REPOSITORIO
```

Se verificó la preparación sobre la copia local del candidato instalado y la
salida es determinista. No se ejecutó esa aplicación privada ni se accedió a la
placa. Salida 0700, archivos 0600; no se publica main.py ni hashes privados.

## Validación y trabajo pendiente

38 pruebas CPython comprueban sintaxis/sesión, aceptación/fin, apagado conservado,
frame previo en vuelo, conflictos físicos/alertas, repetición/ID reutilizado,
backpressure, límites de memoria/frecuencia, rollover, fallos I2C/render/serie,
parser legado del host y conservación AST/temporizador térmico en fixture público.
19 comprobaciones adicionales en MicroPython 1.29.0 Unix usan reloj modular real
y periféricos artificiales. No son una prueba real de I2C, USB CDC de la RP2040,
memoria disponible ni latencias del programa completo. La CI repite ambas fases.

Pendiente: observación visual de OFF/ON, medición ampliada y botón físico;
instalación y prueba real del candidato de plugin con su daemon/IPC/WebUI. No enviar estas órdenes desde una segunda aplicación serie con el array
activo. Ninguno de los botones nuevos está disponible en el plugin instalado.

El [ensayo RAM y cliente de mantenimiento](../../../docs/OLED-CONTROLS.md) están
preparados con diez regresiones de serie/periféricos artificiales. Usan bloqueo
compartido con el daemon, tramas de mantenimiento al 100 % y verificación de
aceptación/final de cada orden. La ejecución UART RAM posterior se registra a continuación; no se atribuyen
resultados del adaptador anterior a estas nuevas órdenes. Las propuestas de
[gráficos/animaciones](../../../docs/OLED-VISUALS.md) se mantienen independientes.

Resultado RAM real: OFF/RECOVER apagada/ON/RECOVER encendida confirmados por serie;
se preservó apagado por estado del firmware, sin observación visual de OFF/ON.
USB coincidente y main.py persistente sin cambios; retorno a seis discos, daemon,
páginas actualizadas y ventiladores regulando. Véase [evidencia y límites](../../../docs/OLED-CONTROLS.md).

La instalación persistente con RC4 y arranque se verificó posteriormente. La prueba
visual mostró OFF congelado, RECOVER apagada negra, ON y RECOVER encendida con
páginas. Se conserva este candidato como base y evidencia; el fallo OFF no está
cualificado. [oled-powerfix-rc1](../oled-powerfix-rc1/README.md) prepara su corrección
sin modificar los bytes de estos módulos anteriores ni el PLG RC4.
