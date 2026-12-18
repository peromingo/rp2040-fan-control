# Licencias y componentes de terceros

El código propio de RP2040 Fan Control se distribuye bajo MIT; véase `LICENSE`.
El autor ha confirmado que es código propio desarrollado con ayuda de ChatGPT.

## pyserial 3.5

El paquete incluye pyserial 3.5, copyright Chris Liechti, bajo BSD de tres cláusulas.
La licencia íntegra está en `third_party/pyserial/LICENSE.txt` y se instala en
`app/LICENSES/pyserial-3.5-BSD-3-Clause.txt`. La licencia MIT del proyecto se instala
como `app/LICENSES/project-MIT.txt`.

- Código original: https://github.com/pyserial/pyserial/tree/v3.5
- Licencia original: https://github.com/pyserial/pyserial/blob/v3.5/LICENSE.txt
- Wheel: `pyserial-3.5-py2.py3-none-any.whl`
- SHA-256 del wheel: `c4451db6ba391ca6ca299fb3ec7bae67a5c55dde170964c7a14ceefec02f2cf0`

## Documentación y entorno

Las fotografías enlazadas del hardware conservan sus derechos originales y sus
fuentes se indican en el README; no forman parte del payload del PLG.
Unraid y MicroPython no se redistribuyen dentro de este paquete.

## Icono del plugin

El archivo `fan.png` de RC7-r1 es un dibujo geométrico original creado
para RP2040 Fan Control. Forma parte del proyecto y se distribuye bajo
su licencia MIT.

## Tipografía de la OLED

El candidato de firmware OLED usa mapas de píxeles derivados de DejaVu Sans
Mono Bold. Su [licencia completa](firmware/candidates/oled-selection-rc1/DEJAVU-LICENSE.txt)
acompaña al código de dibujo del candidato.
