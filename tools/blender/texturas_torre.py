# Texturas propias de la torre del asentamiento (docs/torre-asentamiento.md):
# fotos PBR reales CC0 de ambientCG (https://ambientcg.com), descargas 2K-JPG
# en ~/.cache/nations-texturas (no van en el repositorio), llevadas al
# formato de la biblioteca (batalla/dream/biblioteca_pbr.lua).
#
#     python3 tools/blender/texturas_torre.py
#
# Deja cada material en assets/batalla/torre/materiales/<nombre>/:
# albedo.jpg (sRGB), normal.jpg (OpenGL, lineal), material.jpg (R metálico,
# G rugosidad, B oclusión, lineal), emision.jpg si brilla y material.lua.
#
# El color de la foto se respeta (césped, granito, terrazo, yeso, rejillas):
# solo se cambia el de la pintura (Metal034 es amarillo; aquí gris RAL 7035
# de las enfriadoras, rojo de extintores y blanco de la corona, que el juego
# tiñe con el color del país), llevando la mediana al color buscado y
# conservando la variación de la foto. Las juntas de las losas y del chapado
# son una máscara dibujada encima de la foto real (lo procedural, solo de
# máscara). La señalética es texto propio, sin logos ni marcas.
#
# Licencias: todo CC0 1.0 (ambientCG). Assets usados:
#   Grass004, Granite005A, Granite003A, Terrazzo005, Plaster001,
#   MetalWalkway003, SheetMetal001, Metal034, Metal027, Fabric030, Tiles107,
#   Rubber004.

import io
import math
import os
import sys
import urllib.request
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import torre_medidas as M  # noqa: E402

RAIZ = os.path.abspath(os.path.join(AQUI, '..', '..'))
DESTINO = os.path.join(RAIZ, 'assets', 'batalla', 'torre', 'materiales')
CACHE = os.path.expanduser('~/.cache/nations-texturas')
TAMANO = 1024
FUENTE = '/usr/share/fonts/noto/NotoSans-Bold.ttf'

# nombre: (asset, color lineal buscado o None, factor de rugosidad o
# ('media', r) para llevar su media a r, metálico
# si la foto no trae, fuerza de la normal, extra)
FOTOS = {
    # Césped de la plaza (verde de la foto, sin tocar).
    'torreCesped': ('Grass004', None, ('media', 0.85), 0.0, 1.0, None),
    # Chapado de granito del zócalo: piezas de 1,2 x 0,6 m (textura de 2,4 m).
    'torreChapado': ('Granite005A', None, ('media', 0.35), 0.0, 0.7, ('juntas', 2, 4)),
    # Granito liso: peldaños, albardillas, mostrador.
    'torreGranito': ('Granite005A', None, ('media', 0.4), 0.0, 0.7, None),
    # Losas de la plaza: granito flameado de 1,2 x 1,2 (textura de 2,4 m).
    'torreLosa': ('Granite003A', None, ('media', 0.7), 0.0, 0.9, ('juntas', 2, 2)),
    # Suelo del vestíbulo.
    'torreTerrazo': ('Terrazzo005', None, 1.0, 0.0, 0.5, None),
    # Paredes y placas del falso techo.
    'torreYeso': ('Plaster001', None, 1.0, 0.0, 0.6, None),
    # Rejilla de pasarelas y tapas (los huecos, oscuros: se ve el fondo).
    'torreRejilla': ('MetalWalkway003', None, 1.0, 1.0, 1.0, 'huecos'),
    # Chapa perforada de las puertas de los racks.
    'torrePerforada': ('SheetMetal001', None, 1.0, 1.0, 1.0, 'huecos'),
    # Pintura de equipos: gris claro RAL 7035 (0,78 sRGB).
    'torrePintura': ('Metal034', (0.56, 0.57, 0.55), ('media', 0.42), 0.0, 0.8, None),
    # Rojo señal RAL 3000 de extintores y pulsadores.
    'torreRojo': ('Metal034', (0.42, 0.02, 0.015), ('media', 0.35), 0.0, 0.8, None),
    # Amarillo de seguridad (el de la foto): barandillas, escaleras de gato, rodapiés.
    'torreAmarillo': ('Metal034', None, ('media', 0.4), 0.0, 0.8, None),
    # Corona: blanca, el juego la tiñe con el color del país.
    'torreCorona': ('Metal034', (0.78, 0.78, 0.78), ('media', 0.35), 0.0, 0.6, None),
    # Metal pintado oscuro: bastidores de racks, cajas, antepechos.
    'torreMetalOscuro': ('Metal027', None, 1.0, 1.0, 0.8, None),
    'torreAntepecho': ('Metal027', None, 0.55, 1.0, 0.5, None),
    # Estores de tela gris claro tras el vidrio.
    'torreEstor': ('Fabric030', (0.32, 0.32, 0.31), 1.0, 0.0, 0.5, None),
    # Suelo técnico de losetas de 60 cm (8 losetas en 4,8 m).
    'torreSueloTecnico': ('Tiles107', (0.16, 0.165, 0.17), ('media', 0.5), 0.0, 0.6, None),
    # Cables de color de los mazos.
    'torreCableAzul': ('Rubber004', (0.02, 0.09, 0.32), 1.0, 0.0, 0.5, None),
    'torreCableNaranja': ('Rubber004', (0.5, 0.12, 0.01), 1.0, 0.0, 0.5, None),
    'torreCableAmarillo': ('Rubber004', (0.55, 0.42, 0.02), 1.0, 0.0, 0.5, None),
}

# Lisos de verdad (luces, pantallas, vidrio): color lineal, rugosidad,
# metálico, emisión lineal o None, alpha o None.
LISOS = {
    'torreVidrio': ((0.30, 0.37, 0.40), 0.04, 0.0, None, 0.32),
    'torreVidrioInterior': ((0.62, 0.68, 0.68), 0.03, 0.0, None, 0.18),
    'torrePantalla': ((0.008, 0.01, 0.012), 0.25, 0.0, None, None),
    'torreLuminaria': ((0.9, 0.9, 0.88), 0.5, 0.0, (1.0, 0.97, 0.92), None),
    'torreLedVerde': ((0.05, 0.6, 0.12), 0.3, 0.0, (0.1, 1.0, 0.25), None),
    'torreLedAzul': ((0.03, 0.12, 0.7), 0.3, 0.0, (0.1, 0.35, 1.0), None),
    'torreLedAmbar': ((0.7, 0.3, 0.02), 0.3, 0.0, (1.0, 0.45, 0.05), None),
    'torreLedRojo': ((0.7, 0.02, 0.02), 0.3, 0.0, (1.0, 0.05, 0.03), None),
    'torreLedBlanco': ((0.85, 0.9, 0.95), 0.3, 0.0, (0.9, 0.95, 1.0), None),
    'torreLedApagado': ((0.02, 0.04, 0.03), 0.3, 0.0, None, None),
    'torreRanura': ((0.004, 0.004, 0.005), 0.85, 0.0, None, None),
}


def bajar(asset):
    os.makedirs(CACHE, exist_ok=True)
    zipRuta = os.path.join(CACHE, asset + '_2K-JPG.zip')
    if not os.path.exists(zipRuta):
        url = 'https://ambientcg.com/get?file=%s_2K-JPG.zip' % asset
        peticion = urllib.request.Request(url, headers={'User-Agent': 'texturas-torre'})
        with urllib.request.urlopen(peticion) as r, open(zipRuta, 'wb') as f:
            f.write(r.read())
    archivos = {}
    with zipfile.ZipFile(zipRuta) as z:
        for nombre in z.namelist():
            for clave in ('Color', 'NormalGL', 'Roughness', 'Metalness', 'AmbientOcclusion', 'Opacity'):
                if nombre.endswith('_%s.jpg' % clave):
                    modo = 'RGB' if clave in ('Color', 'NormalGL') else 'L'
                    imagen = Image.open(io.BytesIO(z.read(nombre))).convert(modo)
                    archivos[clave] = imagen.resize((TAMANO, TAMANO), Image.LANCZOS)
    return archivos


def lineal(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def guardar(carpeta, albedo, normal, mat, emision=None, alpha=None, origen=''):
    os.makedirs(carpeta, exist_ok=True)
    Image.fromarray((srgb(albedo) * 255 + 0.5).astype(np.uint8)).save(os.path.join(carpeta, 'albedo.jpg'), quality=92)
    Image.fromarray(((normal + 1) / 2 * 255 + 0.5).astype(np.uint8)).save(os.path.join(carpeta, 'normal.jpg'), quality=95)
    Image.fromarray((np.clip(mat, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(carpeta, 'material.jpg'), quality=95)
    ruta = os.path.join(carpeta, 'emision.jpg')
    if emision is not None:
        Image.fromarray((srgb(emision) * 255 + 0.5).astype(np.uint8)).save(ruta, quality=95)
    elif os.path.exists(ruta):
        os.remove(ruta)
    with open(os.path.join(carpeta, 'material.lua'), 'w') as f:
        f.write('-- Generado por tools/blender/texturas_torre.py%s: no editar a mano.\n' % origen)
        f.write('return {\n    roughness = 1,\n    metallic = 1,\n')
        if alpha is not None:
            f.write('    alpha = %.2f,\n' % alpha)
        f.write('}\n')


def juntas(albedo, normal, rug, columnas, filas):
    """Juntas de 6 mm (3 px en 2,4 m) entre `columnas` x `filas` piezas, con
    el canto de cada pieza un poco caído (la normal mira hacia la junta)."""
    t = TAMANO
    ys, xs = np.mgrid[0:t, 0:t]
    paso = (t / columnas, t / filas)
    du = np.minimum(xs % paso[0], paso[0] - xs % paso[0])
    dv = np.minimum(ys % paso[1], paso[1] - ys % paso[1])
    junta = (du < 1.5) | (dv < 1.5)
    albedo[junta] = albedo[junta] * 0.25 + np.array([0.025, 0.024, 0.022]) * 0.75
    rug[junta] = 0.95
    # Canto: 4 px a cada lado inclinados hacia la junta.
    for d, eje, signo in ((du, 0, np.sign((xs % paso[0]) - paso[0] / 2)), (dv, 1, np.sign((ys % paso[1]) - paso[1] / 2))):
        canto = (d >= 1.5) & (d < 5)
        normal[..., eje][canto] += 0.35 * signo[canto] * (-1 if eje == 1 else 1)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)


def hacerFoto(nombre, asset, color, factorRug, metalico, fuerzaNormal, extra):
    t = bajar(asset)
    albedo = lineal(np.asarray(t['Color'], dtype=np.float64) / 255)
    if color is not None:
        luz = albedo.mean(axis=2) / max(np.median(albedo.mean(axis=2)), 1e-4)
        luz = np.clip(1 + (luz - 1) * 0.6, 0.8, 1.2)
        albedo = luz[..., None] * np.array(color)[None, None, :]
    n = np.asarray(t['NormalGL'], dtype=np.float64) / 255 * 2 - 1
    n[..., 0] *= fuerzaNormal
    n[..., 1] *= fuerzaNormal
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    unos = np.ones((TAMANO, TAMANO))
    rug = np.asarray(t['Roughness'], dtype=np.float64) / 255 if 'Roughness' in t else unos * 0.6
    if isinstance(factorRug, tuple):
        # Rugosidad media buscada, con la variación de la foto.
        rug = rug - rug.mean() + factorRug[1]
    else:
        rug = rug * factorRug
    rug = np.clip(rug, 0.04, 1)
    met = np.asarray(t['Metalness'], dtype=np.float64) / 255 if 'Metalness' in t else unos * metalico
    ao = np.asarray(t['AmbientOcclusion'], dtype=np.float64) / 255 if 'AmbientOcclusion' in t else unos.copy()
    if extra == 'huecos' and 'Opacity' in t:
        hueco = np.asarray(t['Opacity'], dtype=np.float64) / 255 < 0.5
        albedo[hueco] = 0.012
        n[hueco] = (0, 0, 1)
        rug[hueco] = 1
        met[hueco] = 0
        ao[hueco] = 0.2
    if isinstance(extra, tuple) and extra[0] == 'juntas':
        juntas(albedo, n, rug, extra[1], extra[2])
    mat = np.stack([met, rug, ao], axis=2)
    guardar(os.path.join(DESTINO, nombre), albedo, n, mat, origen=' (ambientCG %s, CC0)' % asset)
    print(nombre, asset, 'albedo mediana', np.round(np.median(albedo.reshape(-1, 3), axis=0), 3), 'rug %.2f' % rug.mean())


def hacerLiso(nombre, color, rug, met, emision, alpha):
    t = 16
    albedo = np.ones((t, t, 3)) * np.array(color)
    n = np.zeros((t, t, 3))
    n[..., 2] = 1
    mat = np.stack([np.full((t, t), met), np.full((t, t), rug), np.ones((t, t))], axis=2)
    em = None if emision is None else np.ones((t, t, 3)) * np.array(emision)
    guardar(os.path.join(DESTINO, nombre), albedo, n, mat, em, alpha)


# Señalética: atlas de 2 x 4 carteles de 512 x 256 px. Cada uno: fondo,
# texto, pictograma sencillo dibujado aquí (flecha, rayo, llama), sin logos.
SENALES = [
    ('SALIDA', (0.0, 0.35, 0.12), (1, 1, 1), 'flecha', True),
    ('EXTINTOR', (0.55, 0.02, 0.02), (1, 1, 1), 'llama', True),
    ('SALA DE CONTROL', (0.06, 0.07, 0.08), (1, 1, 1), None, False),
    ('ASCENSORES', (0.06, 0.07, 0.08), (1, 1, 1), 'flecha', False),
    ('RIESGO ELÉCTRICO', (0.85, 0.65, 0.0), (0.02, 0.02, 0.02), 'rayo', False),
    ('CUBIERTA', (0.06, 0.07, 0.08), (1, 1, 1), 'flecha', False),
    ('RECEPCIÓN', (0.06, 0.07, 0.08), (1, 1, 1), None, False),
    ('SOLO PERSONAL', (0.9, 0.9, 0.9), (0.6, 0.02, 0.02), None, False),
]


def hacerSenales():
    imagen = Image.new('RGB', (1024, 1024))
    brillo = Image.new('RGB', (1024, 1024))
    dibujo = ImageDraw.Draw(imagen)
    dibujoBrillo = ImageDraw.Draw(brillo)
    fuente = ImageFont.truetype(FUENTE, 62)
    for k, (texto, fondo, tinta, picto, luce) in enumerate(SENALES):
        x0 = (k % 2) * 512
        y0 = (k // 2) * 256
        cFondo = tuple(int(srgb(np.array(fondo))[i] * 255) for i in range(3))
        cTinta = tuple(int(srgb(np.array(tinta))[i] * 255) for i in range(3))
        dibujo.rectangle((x0, y0, x0 + 511, y0 + 255), fill=cFondo)
        dibujo.rectangle((x0 + 10, y0 + 10, x0 + 501, y0 + 245), outline=cTinta, width=6)
        izquierda = x0 + 40
        if picto == 'flecha':
            cy = y0 + 128
            dibujo.polygon([(x0 + 40, cy - 14), (x0 + 110, cy - 14), (x0 + 110, cy - 44), (x0 + 160, cy), (x0 + 110, cy + 44), (x0 + 110, cy + 14), (x0 + 40, cy + 14)], fill=cTinta)
            izquierda = x0 + 180
        elif picto == 'rayo':
            dibujo.polygon([(x0 + 100, y0 + 40), (x0 + 30, y0 + 216), (x0 + 170, y0 + 216)], outline=cTinta, width=10)
            dibujo.polygon([(x0 + 108, y0 + 92), (x0 + 82, y0 + 150), (x0 + 102, y0 + 150), (x0 + 90, y0 + 200), (x0 + 124, y0 + 136), (x0 + 104, y0 + 136)], fill=cTinta)
            izquierda = x0 + 190
        elif picto == 'llama':
            dibujo.ellipse((x0 + 50, y0 + 110, x0 + 130, y0 + 210), fill=cTinta)
            dibujo.polygon([(x0 + 52, y0 + 160), (x0 + 90, y0 + 40), (x0 + 128, y0 + 160)], fill=cTinta)
            dibujo.ellipse((x0 + 72, y0 + 150, x0 + 108, y0 + 200), fill=cFondo)
            izquierda = x0 + 170
        ancho = dibujo.textlength(texto, font=fuente)
        tam = 62
        while ancho > x0 + 480 - izquierda and tam > 30:
            tam -= 4
            fuente = ImageFont.truetype(FUENTE, tam)
            ancho = dibujo.textlength(texto, font=fuente)
        dibujo.text((izquierda + (x0 + 480 - izquierda - ancho) / 2, y0 + 128), texto, font=fuente, fill=cTinta, anchor='lm')
        fuente = ImageFont.truetype(FUENTE, 62)
        if luce:
            brillo.paste(imagen.crop((x0, y0, x0 + 512, y0 + 256)), (x0, y0))
    albedo = lineal(np.asarray(imagen, dtype=np.float64) / 255)
    emision = lineal(np.asarray(brillo, dtype=np.float64) / 255)
    n = np.zeros((1024, 1024, 3))
    n[..., 2] = 1
    mat = np.stack([np.zeros((1024, 1024)), np.full((1024, 1024), 0.35), np.ones((1024, 1024))], axis=2)
    guardar(os.path.join(DESTINO, 'torreSenales'), albedo, n, mat, emision, origen=' (texto propio)')
    print('torreSenales', len(SENALES), 'carteles')


def rejillaLejos():
    """La fachada para torre_lejos.glb: un módulo de ancho por un piso de alto
    (u de 0 a 1 = un módulo, v de 0 a 1 = un piso, de abajo arriba), con las
    mismas bandas que la geometría de cerca (torre_medidas.py): banda del
    forjado, antepecho, travesaño, visión y la tapa del montante en el borde.
    Rellenos con las fotos de aluminio (Metal009) y metal oscuro (Metal027)."""
    an = 256
    al = 704  # 4,2 m / 1,5 m de ancho: 1:2,75 aprox.
    ancho = M.MODULO
    alu = bajar('Metal009')
    oscuro = bajar('Metal027')
    aluAlb = lineal(np.asarray(alu['Color'].resize((an, al)), dtype=np.float64) / 255)
    oscAlb = lineal(np.asarray(oscuro['Color'].resize((an, al)), dtype=np.float64) / 255)
    ys, xs = np.mgrid[0:al, 0:an]
    z = (al - 0.5 - ys) / al * M.ALTO_PISO      # m sobre el forjado
    x = (xs + 0.5) / an * ancho                 # m desde el eje del montante
    dx = np.minimum(x, ancho - x)
    albedo = np.zeros((al, an, 3))
    met = np.zeros((al, an))
    rug = np.zeros((al, an))
    ao = np.ones((al, an))
    n = np.zeros((al, an, 3))
    n[..., 2] = 1
    # Visión: lo que se ve de cerca (TorreSitio.vidrioFachada, gris verdoso al
    # 38 % sobre el interior iluminado) mezclado en un color opaco; con el
    # vidrio casi negro de antes la torre salía negra de lejos (28-nov).
    vidrio = np.array([0.2, 0.25, 0.27])
    albedo[:] = vidrio
    met[:] = 0.25
    rug[:] = 0.06
    medio = M.FORJADO_ALTO / 2
    antepecho = (z < medio + M.ANTEPECHO_ALTO) | (z > M.ALTO_PISO - medio)
    albedo[antepecho] = oscAlb[antepecho]
    met[antepecho] = 0.8
    rug[antepecho] = 0.3
    forjado = (z < medio) | (z > M.ALTO_PISO - medio)
    albedo[forjado] = aluAlb[forjado]
    met[forjado] = 1
    rug[forjado] = 0.35
    # Sombra bajo la banda del forjado (sale 85 mm).
    sombra = (z >= medio) & (z < medio + 0.06)
    ao[sombra] = 0.5
    travesano = np.abs(z - (medio + M.ANTEPECHO_ALTO)) < M.TRAVESANO_VISTA / 2
    albedo[travesano] = aluAlb[travesano]
    met[travesano] = 1
    rug[travesano] = 0.35
    montante = dx < M.TAPA_VISTA / 2
    albedo[montante] = aluAlb[montante]
    met[montante] = 1
    rug[montante] = 0.35
    junta = (dx >= M.TAPA_VISTA / 2) & (dx < M.TAPA_VISTA / 2 + M.JUNTA)
    albedo[junta] = 0.015
    rug[junta] = 0.9
    met[junta] = 0
    # Normales: cantos de la tapa y de la banda del forjado.
    canto = (dx < M.TAPA_VISTA / 2) & (dx > M.TAPA_VISTA / 2 - 0.012)
    lado = np.where(x < ancho / 2, 1.0, -1.0)
    n[..., 0][canto] = 0.6 * lado[canto]
    for borde, signo in ((medio, 1.0), (M.ALTO_PISO - medio, -1.0)):
        cantoF = np.abs(z - borde) < 0.015
        n[..., 1][cantoF] = 0.6 * signo
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    mat = np.stack([met, rug, ao], axis=2)
    guardar(os.path.join(DESTINO, 'torreFachadaLejos'), albedo, n, mat, origen=' (ambientCG Metal009 y Metal027, CC0)')
    print('torreFachadaLejos', an, 'x', al)


if __name__ == '__main__':
    for nombre, datos in FOTOS.items():
        hacerFoto(nombre, *datos)
    for nombre, datos in LISOS.items():
        hacerLiso(nombre, *datos)
    hacerSenales()
    rejillaLejos()
