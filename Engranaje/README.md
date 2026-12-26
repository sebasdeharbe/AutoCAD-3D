# Engranaje de 32 dientes

Diámetro 68,1 mm, altura total 28,3 mm. Pieza original en PA6 + 15% GF.

- `engranaje.py`: genera las piezas en AutoCAD (tiene que estar abierto; requiere `pywin32`).
- `modelos/engranaje.*`: versión con cúpula hueca y barra.
- `modelos/engranaje_macizo.*`: versión con la cúpula rellena.
- `imagenes/`: vistas del modelo hueco y medidas tomadas sobre la pieza.

El script genera la versión maciza; con la variable de entorno `MACIZA=0` genera la hueca.

Algunas cotas son estimadas de las fotos (ver comentarios en el script): radios de la cúpula,
diámetro superior del resalte, ancho del aro y altura de la saliente.
