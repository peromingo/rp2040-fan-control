# Mejoras visuales de la OLED

Revisado el 2026-12-16. Se validó en el N100 un resumen con temperatura de CPU y
modo de ventilación, barras de PWM, cuatro páginas de discos con DejaVu Sans Mono
Bold y una pantalla de alerta. Los nombres de los discos se dibujan a 16 píxeles,
con la temperatura o el estado en la segunda línea. La legibilidad y las cuatro
operaciones de pantalla se comprobaron en RAM. Tras la instalación permanente y
el arranque del array, se verificaron la actualización de las páginas y los seis
discos. [Resultados del N100](VALIDATION-STATUS.md#oled-gráfica-con-nombres-grandes-en-el-n100).

## Orden propuesto para el panel 128×32

| Orden | Mejora | Qué mostraría | Estado |
| --- | --- | --- | --- |
| 1 | Resumen, barras y discos | Temperatura de CPU y modo, órdenes de PWM de FAN1/FAN2 y cuatro páginas individuales de discos. | Validado en el N100 el 2026-12-16. |
| 2 | Histórico pequeño | Temperaturas de ambos grupos con muestras limitadas en RAM, por ejemplo 64 puntos cada 10 s, unos diez minutos. | Propuesta; verificar memoria y forma de transmitir datos antes de implementar. |
| 3 | Indicador discreto de actualización | Un cambio breve cuando llega una trama térmica válida nueva; se congela o muestra aviso si los datos caducan. | Propuesta; no debe aparentar salud solo porque el bucle sigue vivo. |
| 4 | Transiciones/animaciones opcionales | Transición corta entre páginas o indicador de actividad, desactivable. | Menor prioridad; evaluar legibilidad y coste en placa. |

Un icono de ventilador animado no debe presentarse como prueba de giro o RPM:
actualmente se dispone de órdenes PWM, no de tacómetro. Mostrar esa distinción en
la leyenda. El gráfico requiere datos numéricos identificados y su antigüedad;
no extraer números de textos arbitrarios de páginas ni inventar muestras perdidas.

## Presupuesto y comportamiento

- Mantener las páginas de texto disponibles; fallos gráficos no deben detener el
  control térmico. Conservar prioridad de alertas, apagado manual y botón exterior.
- Sin historial ni ajustes grabados periódicamente en flash. Memoria acotada,
  buffers reutilizados y última imagen pendiente reemplazable, sin cola infinita.
- Primera versión: actualizar resumen/gráfico como máximo una vez por segundo.
  Animaciones, si se justifican, inicialmente a un máximo propuesto de dos frames
  por segundo. Son objetivos de diseño, no garantías temporales ya medidas.
- Reutilizar el dibujo fragmentado y reset exclusivo de OLED; no reiniciar MCU,
  tocar PWM, SATA ni renovar el watchdog por una animación.
- Medir latencia del bucle/serie y memoria libre con el firmware completo antes de
  fijar límites definitivos. Una escritura I2C nativa no es preemptible por Python.
- El candidato visual se ensayó en RAM con las cuatro operaciones de OLED antes
  de la instalación permanente. El ensayo verificó la restauración de Identity
  antes de pasar a la instalación.

La [recuperación OLED](OLED-RECOVERY.md), los [controles](OLED-CONTROLS.md) y el
[histórico de WebUI](ROADMAP.md) tienen criterios de prueba distintos. No se dan
por completados gráficos OLED por haber probado cualquiera de esos otros pasos.

## Vista previa en la WebUI

La vista previa es un rectángulo 4:1 junto a los controles. RC6 alterna tres
páginas con cada refresco válido de la WebUI (cada cinco segundos):

- **Resumen** con temperatura de CPU, modo y temperatura y PWM de ambos ventiladores.
- **Ventilación** con PWM ordenado y objetivo para cada ventilador.
- **Conexión** con estado serie, antigüedad del último envío y reconexiones.

La vista previa se dibuja en el navegador con los datos que ya recibe. El
interior queda negro al confirmarse el apagado. El estado caducado o perdido
deja el rectángulo vacío y muestra un aviso fuera. Al encender o recuperar
estado reciente, la secuencia vuelve a Resumen.

El 2026-12-11 se confirmó en Unraid que RC5 deja el rectángulo negro al apagar
y recupera las lecturas al encender. La vista usa siempre las mismas tres filas;
cambian los valores cuando el daemon entrega datos distintos. «Última
actualización» permite comprobar el refresco aunque las lecturas se mantengan.
La prueba con sucesivas respuestas en simulación verificó que los valores
cambian sin pulsar los botones. En RC6, la prueba del navegador simulado
verifica además el ciclo completo, el negro sostenido durante el apagado y el
regreso al resumen al encender.

El 2026-12-11 se instaló RC6 en una unidad con Unraid. El paquete superó la
comprobación SHA-256, se guardó una copia de RC5 y el daemon volvió a arrancar.
El mantenedor confirmó el ciclo de tres páginas, el rectángulo negro con la
OLED apagada y el regreso a **1/3 Resumen** al encender.

Para reflejar la última página que el RP2040 dibujó, el firmware tendría que
informar la página o sus tres líneas de texto. Hoy el estado OLED transmite
encendido, fase y alerta, pero no comunica la página del panel. Si se necesita
esa fidelidad, preferir una respuesta opcional corta a enviar todos los píxeles
continuamente.
