# Selección de páginas OLED sobre firmware Identity

La ampliación reúne el diseño OLED de 128×32 con nombres grandes y la selección
de páginas del plugin. Se aplica a una copia local del firmware que ya incluye
Safety, OLED Powerfix e Identity. Conserva el protocolo térmico, el control de
ventiladores y el watchdog. El plugin selecciona hasta cuatro discos entre las
fuentes térmicas ya asignadas y conserva esta selección en `oled-display.json`.

El firmware compatible interpreta los dos dígitos hexadecimales del título
`UNRAID SYSTEM XX` como una máscara de páginas. Los títulos sin máscara
seleccionan todas las categorías disponibles. Las ranuras sin disco se omiten.

Genera la variante fuera del repositorio con una copia verificada de Identity y
su SHA-256 local.

```bash
python3 tools/prepare_oled_selection_candidate.py \
  --input /ruta/local/identity/main.py \
  --expected-sha256 "$IDENTITY_SHA256" \
  --output /ruta/privada/nuevo-candidato-oled
```

El preparador solo genera `main.py` en el directorio indicado. El PLG y el
preparador funcionan por separado. La instalación del PLG conserva el firmware
de la placa.

[Resultados en el N100](../../../docs/VALIDATION-STATUS.md#selección-de-discos-y-páginas-oled-en-el-n100)
· [Licencia de DejaVu Sans Mono Bold](DEJAVU-LICENSE.txt)
