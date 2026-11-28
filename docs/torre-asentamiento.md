# Torre del asentamiento

Decisión del dueño (28-nov): las ciudades son asentamientos, un recinto de pasto y tierra con una torre en el
centro (`Plano:asentamiento`, `plano.torre` = { x, y, z } en px). En la torre está la sala de control, desde
donde se construye lo demás. Vale para todas las ciudades, de jugadores y de NPC: se ve al entrar y en la batalla.

Nivel pedido: profesional, nada liso ni de maqueta. Lleva:
- cristal de verdad;
- texturas PBR reales;
- puertas que se abren solas;
- colisión;
- luces como las del almacén;
- luces de colores en la antena;
- detalle por todas partes: cables y bandejas, racks, ventiladores, aires acondicionados, vitrinas, rejillas, pernos.

## Quién hace qué
- **Camila, el modelo** (Blender, por script):
  - `tools/blender/torre_modelo.py`, la torre común;
  - `tools/blender/torre_3d.py`, el glb;
  - `tools/blender/hito_mapa.py`, el render del mapa;
  - `assets/batalla/torre/` y `assets/mapa/hito/`.
- **Valeria, el juego**:
  - `batalla/dream/torre_sitio.lua`;
  - la colisión con el mundo de los robots;
  - las luces, las puertas y el cristal en 3Dream.

## Contrato del modelo

Unidades y ejes:
- Metros. En Blender, X al este, Y al norte y Z arriba.
- El pie del rascacielos está en el origen y el suelo de la plaza en z = 0.
- El glTF sale con Y arriba y Z al sur, como la escena de 3Dream.

`assets/batalla/torre/torre.glb` (cerca, hasta unos 150 m):
- **Fijo:** un objeto por material.
  - Los materiales de la biblioteca de la casa se nombran `base*` (`assets/base/materiales`).
  - Los propios se nombran `torre*`, con sus texturas en `assets/batalla/torre/materiales/<nombre>/` (albedo,
    normal y material, como la biblioteca).
  - Si un objeto tiene más de unos 60 000 vértices, se parte por zonas: `fachada`, `zocalo`, `interior`, `azotea`.
- **Cristales:** van aparte, con el material `torreVidrio` (fachada) y `torreVidrioInterior` (vitrinas y mamparas). El
  juego les da transparencia y reflejo.
- **Puertas automáticas:** `puertaIzq` y `puertaDer`, objetos sueltos con el origen en su sitio cerrado. Se deslizan en
  X, -2,4 m y +2,4 m.
- **Pantallas:** `pantalla*` como objetos sueltos (en el almacén, `almacen/sala.lua` les pone la imagen viva).
- **Antena:** las piezas que giran, como el radar, van sueltas con el origen en su eje (`giro*`).

Planta baja (`tools/blender/torre_sala.py`): detrás del mostrador hay dos salas de cristal a los lados del pasillo de
los ascensores (|x| < 9 libre), visibles desde la puerta:
- oeste, sala de control (x -27..-9, y -16..-2): muro de 10 `pantallaMuro1..10`, 8 puestos con su `pantallaPC1..8`,
  casetes y splits de aire, rejillas, bandejas de cables con bajadas a cada puesto;
- este, sala de servidores (x 9..27): 20 racks con LEDs, 2 climatizadoras de precisión, armarios de SAI, bandejas.
Cada sala tiene su falso techo a z = 6,2 (`ZSALA`) y 3 a 5 luces `'techo'` en `torre.lua`; los muros, las mamparas (con
hueco de puerta), el muro de pantallas, los puestos, las filas de racks y las climatizadoras llevan caja de colisión.
El modelo de cerca pesa unos 306 000 triángulos (antes 1 035 000): lados de cilindro por radio, biseles solo donde se
ven y puestos con el detalle reducido de `sala_puesto.BAJO`.

`assets/batalla/torre/torre_lejos.glb` (desde unos 150 m): la misma silueta sin el interior ni lo pequeño, con unos
15 000 triángulos.

`assets/batalla/torre/torre.lua`:

```lua
return {
    entrada = { x, y, z },              -- delante de las puertas, por fuera
    puertas = { { nombre = 'puertaIzq', eje = 'x', recorrido = -2.4 }, { nombre = 'puertaDer', eje = 'x', recorrido = 2.4 } },
    colisiones = { { cx, cy, cz, hx, hy, hz }, ... }, -- cajas (centro y medio lado), las puertas aparte
    colisionesPuertas = { puertaIzq = { cx, cy, cz, hx, hy, hz }, puertaDer = { ... } },
    luces = { { x, y, z, r, g, b, alcance, tipo }, ... }, -- tipo 'techo' | 'baliza' | 'pantalla' | 'foco'
    balizas = { { x, y, z, r, g, b, ritmo }, ... },        -- las de colores de la antena
    giros = { { nombre, eje = 'z', velocidad }, ... },
    camaraEntrada = { x, y, z },                           -- un buen sitio para mirar la entrada
}
```

`hito_mapa.py` renderiza para el mapa el mismo modelo de `torre_modelo.py`: lo que se ve de lejos coincide con
lo de cerca.
