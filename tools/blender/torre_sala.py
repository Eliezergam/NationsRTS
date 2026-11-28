# Las dos salas de cristal de la planta baja de la torre del asentamiento
# (docs/torre-asentamiento.md), detrás del mostrador y a los lados del pasillo
# de los ascensores, para que se vean desde la puerta:
#
#   * oeste, la sala de control: muro de pantallas en la pared del fondo,
#     8 puestos de sala_puesto.py mirando a las pantallas, aire acondicionado
#     de techo (casete) y de pared (split), rejillas, bandejas de cables
#     colgadas del techo con mazos que bajan a cada puesto;
#   * este, la sala de servidores: 2 filas de racks con la puerta de cristal
#     hacia la entrada (LEDs, paneles de parcheo), armarios de SAI, 2
#     unidades de climatización de precisión, bandejas sobre cada fila con
#     mazos que bajan a los racks, baldosas perforadas en el pasillo frío.
#
# Se llama desde torre_modelo.construir (torre_sala.salas()). Medidas:
# rack de 42U de 0,6 x 1,07 x 2 m, puesto de 1,8 x 0,8 m, pantalla del
# muro de 2,2 x 1,25 m (un 98", como los de las salas de operaciones).

import math
import random

from mathutils import Matrix, Vector

import sala_puesto
import torre_modelo as T

S0 = T.S0
TECHO = T.TECHO
ZS = T.ZSALA


class Local:
    """Sistema de ejes de una pieza: `u` hacia donde mira, `v` a su izquierda
    (como el que la ve de frente la tiene a su derecha) y z arriba."""

    def __init__(self, origen, mira):
        self.o = Vector((origen[0], origen[1]))
        f = Vector((mira[0], mira[1])).normalized()
        self.f = f
        self.l = Vector((-f.y, f.x))

    def p(self, u, v, z):
        q = self.o + self.f * u + self.l * v
        return (q.x, q.y, z)

    def caja(self, material, u0, v0, z0, u1, v1, z1, bisel=0.0, segmentos=2):
        a = self.p(u0, v0, z0)
        b = self.p(u1, v1, z1)
        T.cajaEntre(material, a[0], a[1], a[2], b[0], b[1], b[2], bisel, segmentos)

    def quad(self, material, u, v0, z0, v1, z1):
        """Cara plana en el plano u (mira hacia +u), de v0 a v1 (v0 < v1)."""
        uv = ((0, 0), (0.05, 0), (0.05, 0.05), (0, 0.05)) if material in ('salaPlastico', 'torreRanura') else ((0, 0), (1, 0), (1, 1), (0, 1))
        T.quad(material, (self.p(u, v0, z0), self.p(u, v1, z0), self.p(u, v1, z1), self.p(u, v0, z1)), uv)

    def colision(self, u0, v0, z0, u1, v1, z1):
        a = self.p(u0, v0, z0)
        b = self.p(u1, v1, z1)
        T.colisionCaja(a[0], a[1], a[2], b[0], b[1], b[2])

    def cilindro(self, material, u, v, z, radio, alto, eje=(0, 0, 1), lados=24):
        e = self.f * eje[0] + self.l * eje[1]
        T.cilindro(material, self.p(u, v, z), radio, alto, eje=(e.x, e.y, eje[2]), lados=lados)


# Paredes ----------------------------------------------------------------------------------

def _caja(eje, t0, f0, z0, t1, f1, z1, material, bisel=0.0):
    """Caja con `t` a lo largo de la pared y `f` a lo ancho."""
    if eje == 'x':
        T.cajaEntre(material, t0, f0, z0, t1, f1, z1, bisel)
    else:
        T.cajaEntre(material, f0, t0, z0, f1, t1, z1, bisel)


def _colision(eje, t0, f0, z0, t1, f1, z1):
    if eje == 'x':
        T.colisionCaja(t0, f0, z0, t1, f1, z1)
    else:
        T.colisionCaja(f0, t0, z0, f1, t1, z1)


def muro(eje, f, a, b, z0, z1, grueso=0.16, material='torreYeso'):
    """Muro de yeso con zócalo de goma."""
    _caja(eje, a, f - grueso / 2, z0, b, f + grueso / 2, z1, material)
    for lado in (-1, 1):
        borde = f + lado * grueso / 2
        _caja(eje, a, min(borde, borde + lado * 0.008), z0, b, max(borde, borde + lado * 0.008), z0 + 0.1, 'torreMetalOscuro')
    _colision(eje, a, f - grueso / 2, z0, b, f + grueso / 2, z1)


def mampara(eje, f, a, b, hueco=None, modulo=1.5):
    """Tabique de vidrio de suelo a ZS con montantes de aluminio, con un
    hueco de puerta (h0, h1) y, encima, una banda de yeso hasta el techo."""
    z0 = S0
    z1 = ZS
    tramos = [(a, b)] if hueco is None else [(a, hueco[0]), (hueco[1], b)]
    for t0, t1 in tramos:
        n = max(1, round((t1 - t0) / modulo))
        paso = (t1 - t0) / n
        for k in range(n):
            _caja(eje, t0 + paso * k + 0.03, f - 0.006, z0 + 0.1, t0 + paso * (k + 1) - 0.03, f + 0.006, z1 - 0.06, 'torreVidrioInterior')
        for k in range(n + 1):
            t = t0 + paso * k
            _caja(eje, t - 0.03, f - 0.04, z0, t + 0.03, f + 0.04, z1, 'salaAluminio', 0.003)
        _caja(eje, t0, f - 0.04, z0, t1, f + 0.04, z0 + 0.1, 'salaAluminio', 0.003)
        _caja(eje, t0, f - 0.04, z1 - 0.06, t1, f + 0.04, z1, 'salaAluminio', 0.003)
        _colision(eje, t0, f - 0.05, z0, t1, f + 0.05, z1)
    if hueco is not None:
        # Travesaño sobre la puerta y montante fijo de vidrio hasta arriba
        # (antes, un bloque macizo de aluminio que tapaba el muro de pantallas).
        _caja(eje, hueco[0], f - 0.05, S0 + 2.4, hueco[1], f + 0.05, S0 + 2.5, 'salaAluminio', 0.003)
        _caja(eje, hueco[0] + 0.03, f - 0.006, S0 + 2.5, hueco[1] - 0.03, f + 0.006, z1 - 0.06, 'torreVidrioInterior')
        _caja(eje, hueco[0], f - 0.04, z1 - 0.06, hueco[1], f + 0.04, z1, 'salaAluminio', 0.003)
        for t in hueco:
            _caja(eje, t - 0.04, f - 0.05, z0, t + 0.04, f + 0.05, S0 + 2.4, 'salaAluminio', 0.003)
    # Banda opaca hasta el techo del vestíbulo.
    _caja(eje, a, f - 0.08, z1, b, f + 0.08, TECHO, 'torreYeso')
    _colision(eje, a, f - 0.08, z1, b, f + 0.08, TECHO)


def techoSala(caja_, columnas=6, filas=4):
    """Falso techo de la sala a ZS: placas con perfilería cada 60 cm,
    luminarias de 60 x 60 en rejilla, rociadores y casetes de aire."""
    x0, y0, x1, y1 = caja_
    T.cajaEntre('torreYeso', x0, y0, ZS, x1, y1, ZS + 0.02)
    x = x0 + 0.6
    while x < x1 - 0.1:
        T.cajaEntre('torrePintura', x - 0.012, y0, ZS - 0.012, x + 0.012, y1, ZS)
        x += 0.6
    y = y0 + 0.6
    while y < y1 - 0.1:
        T.cajaEntre('torrePintura', x0, y - 0.012, ZS - 0.013, x1, y + 0.012, ZS - 0.001)
        y += 0.6
    for i in range(columnas):
        for j in range(filas):
            x = x0 + (i + 0.5) * (x1 - x0) / columnas
            y = y0 + (j + 0.5) * (y1 - y0) / filas
            _luminaria(x, y)
            rociador(x + 1.5, y + 1.5)


def _luminaria(x, y):
    T.cajaEntre('salaAluminio', x - 0.3, y - 0.3, ZS - 0.018, x + 0.3, y + 0.3, ZS - 0.004)
    T.cajaEntre('torreLuminaria', x - 0.28, y - 0.28, ZS - 0.02, x + 0.28, y + 0.28, ZS - 0.012)


def rociador(x, y):
    T.cilindro('salaAluminio', (x, y, ZS - 0.03), 0.012, 0.03, lados=8)
    T.cilindro('salaAluminio', (x, y, ZS - 0.035), 0.03, 0.004, lados=16)


# Aire acondicionado -----------------------------------------------------------------------

def casete(x, y):
    """Casete de techo de 4 vías (0,84 x 0,84 m, empotrado): marco, rejilla
    de aspiración central y 4 salidas con lamas."""
    T.cajaEntre('salaAluminio', x - 0.475, y - 0.475, ZS - 0.03, x + 0.475, y + 0.475, ZS + 0.002)
    T.cajaEntre('torrePintura', x - 0.42, y - 0.42, ZS - 0.04, x + 0.42, y + 0.42, ZS - 0.025, bisel=0.01)
    T.cajaEntre('torreRejilla', x - 0.2, y - 0.2, ZS - 0.045, x + 0.2, y + 0.2, ZS - 0.04)
    for lado in (-1, 1):
        T.cajaEntre('torreRanura', x - 0.36, y + lado * 0.3 - 0.03, ZS - 0.042, x + 0.36, y + lado * 0.3 + 0.03, ZS - 0.04)
        T.cajaEntre('torreRanura', x + lado * 0.3 - 0.03, y - 0.36, ZS - 0.042, x + lado * 0.3 + 0.03, y + 0.36, ZS - 0.04)
        for k in (-1, 0, 1):
            T.cajaEntre('torrePintura', x - 0.34, y + lado * 0.3 + k * 0.016 - 0.003, ZS - 0.046, x + 0.34, y + lado * 0.3 + k * 0.016 + 0.003, ZS - 0.04)
    T.cajaEntre('torreLedVerde', x + 0.36, y - 0.42, ZS - 0.045, x + 0.38, y - 0.40, ZS - 0.04)
    T.cajaEntre('torreLedAmbar', x + 0.39, y - 0.42, ZS - 0.045, x + 0.41, y - 0.40, ZS - 0.04)


def split(p, mira):
    """Unidad interior de pared (split de 0,95 x 0,3 x 0,22 m): carcasa
    redondeada, lama de salida, filtro, pantallita con LEDs, y la conducción
    de las tuberías que baja por la pared."""
    L = Local((p[0], p[1]), mira)
    z = p[2]
    L.caja('torrePintura', 0.0, -0.475, z - 0.15, 0.22, 0.475, z + 0.15, bisel=0.02, segmentos=3)
    L.caja('torreRejilla', 0.02, -0.4, z + 0.12, 0.2, 0.4, z + 0.155)
    L.caja('torrePintura', 0.19, -0.44, z - 0.14, 0.235, 0.44, z - 0.1, bisel=0.012, segmentos=2)
    L.caja('torreRanura', 0.205, -0.43, z - 0.115, 0.23, 0.43, z - 0.105)
    L.caja('torreMetalOscuro', 0.22, 0.30, z + 0.0, 0.226, 0.42, z + 0.06)
    L.caja('torreLedVerde', 0.226, 0.36, z + 0.02, 0.23, 0.38, z + 0.04)
    L.caja('torreLedAmbar', 0.226, 0.395, z + 0.02, 0.23, 0.415, z + 0.04)
    L.cilindro('torrePintura', 0.04, 0.43, z - 0.15, 0.03, z - 0.15 - S0 - 0.2, eje=(0, 0, -1), lados=12)


def crac(L, indice):
    """Climatización de precisión en fila (0,6 x 1,07 x 2 m), con su pantalla
    de control, rejilla de retorno y conducto al techo."""
    L.caja('torrePintura', -1.07, -0.3, 0.03, 0.0, 0.3, 2.03, bisel=0.01, segmentos=2)
    L.caja('salaAluminio', 0.0, -0.28, 0.1, 0.014, 0.28, 1.95, bisel=0.004)
    L.caja('torreRejilla', 0.014, -0.26, 0.15, 0.018, 0.26, 0.9)
    for k in range(6):
        L.caja('torreMetalOscuro', 0.014, -0.26, 0.95 + k * 0.1, 0.03, 0.26, 0.98 + k * 0.1)
    L.caja('torreMetalOscuro', 0.014, -0.2, 1.6, 0.02, 0.2, 1.85, bisel=0.004)
    L.caja('torrePantalla', 0.02, -0.17, 1.64, 0.022, 0.17, 1.81)
    L.caja('torreLedVerde', 0.02, 0.2, 1.9, 0.024, 0.23, 1.93)
    L.caja('torreLedAmbar', 0.02, 0.24, 1.9, 0.024, 0.27, 1.93)
    L.caja('torrePintura', -0.9, -0.25, 2.03, -0.2, 0.25, ZS - S0 - 0.06)
    L.colision(-1.07, -0.3, -0.03, 0.03, 0.3, 2.03)


# Muro de pantallas y puestos --------------------------------------------------------------

def muroPantallas(xc, ym, mira=(0, -1)):
    """Bastidor y pantallas de 2,2 x 1,25 m (3 x 2) con 4 más estrechas a los
    lados, a 1,45 m del suelo, con su repisa de equipos detrás."""
    an, al = 2.2, 1.25
    zc = S0 + 2.7
    ancho = 3 * (an + 0.04)
    T.cajaEntre('torreMetalOscuro', xc - ancho / 2 - 1.75, ym, zc - al - 0.15, xc + ancho / 2 + 1.75, ym + 0.12, zc + al + 0.15, bisel=0.01)
    pantallas = []
    k = 1
    for fila in range(2):
        for col in range(3):
            pantallas.append((xc + (col - 1) * (an + 0.04), zc + (0.5 - fila) * (al + 0.04), an, al))
    for lado in (-1, 1):
        for fila in range(2):
            pantallas.append((xc + lado * (ancho / 2 + 0.04 + 0.8), zc + (0.5 - fila) * (al + 0.04), 1.6, al))
    for cx, cz, a, h in pantallas:
        T.cajaEntre('torreMetalOscuro', cx - a / 2 - 0.012, ym - 0.04, cz - h / 2 - 0.012, cx + a / 2 + 0.012, ym, cz + h / 2 + 0.012, bisel=0.004)
        with T.suelta('pantallaMuro%d' % k, (cx, ym - 0.041, cz)):
            T.quad('torrePantalla', T.esquinasPantalla((cx, ym - 0.041, cz), mira, a, h))
        k += 1
    # Barra de sonido y focos de la repisa.
    T.cajaEntre('torreMetalOscuro', xc - 2.0, ym - 0.1, zc - al - 0.3, xc + 2.0, ym, zc - al - 0.17, bisel=0.01)
    T.cajaEntre('torreRejilla', xc - 1.9, ym - 0.102, zc - al - 0.27, xc + 1.9, ym - 0.1, zc - al - 0.2)
    T.colisionCaja(xc - ancho / 2 - 1.75, ym - 0.1, S0, xc + ancho / 2 + 1.75, ym + 0.12, zc + al + 0.15)
    T.luz((xc, ym - 1.2, zc), (0.45, 0.65, 1.0), 9.0, 'pantalla')


def plantillaPuesto():
    """Un puesto completo (sala_puesto.py con el detalle de la torre) en el
    origen, para copiarlo: construirlo cuesta lo mismo que 10 copias."""
    ctx = {'m': T.MaterialesPuesto(T._MATS[0]), 'col': T.bpy.context.scene.collection, 'piezas': []}
    monitores = []
    sala_puesto.puesto(ctx, 0.0, 0.0, 0, monitores, 0.0, T.esquinasPantalla)
    sala_puesto.terminar(ctx)
    return ctx['piezas'], monitores[0][0]


def copiarPuesto(plantilla, x, y, z, giro=0.0):
    piezas, esquinas = plantilla
    m = Matrix.Translation((x, y, z)) @ Matrix.Rotation(giro, 4, 'Z')
    for o in piezas:
        n = T.bpy.data.objects.new(o.name, o.data.copy())
        T.bpy.context.scene.collection.objects.link(n)
        n.matrix_world = m @ o.matrix_world
        T.E.puestos.append(n)
    return [tuple(m @ Vector(e)) for e in esquinas]


def mazo(arriba, abajo, materiales=('salaGoma', 'torreCableAzul', 'torreCableAmarillo'), radio=0.011, separacion=0.022, holgura=0.12):
    """Bajada de cables desde una bandeja: una funda corrugada gruesa con su
    abrazadera arriba y, donde acaba, los tres cables sueltos hasta el equipo."""
    a = Vector(arriba)
    b = Vector(abajo)
    z = a.z - 0.62 * (a.z - b.z)
    T.cilindro('salaGoma', (a.x, a.y, z), 0.032, a.z - z, lados=12)
    T.cilindro('salaAluminio', (a.x, a.y, z - 0.01), 0.036, 0.025, lados=12)
    T.cilindro('salaAluminio', (a.x, a.y, a.z - 0.1), 0.036, 0.025, lados=12)
    for j, mat in enumerate(materiales):
        off = Vector(((j - 1) * separacion * 0.6, 0.0, 0))
        pts = [Vector((a.x, a.y, z)) + off, (Vector((a.x, a.y, z)) + b) / 2 + off + Vector((0, holgura * (1 - j * 0.5), 0)), b + off + Vector((0, 0, 0.25)), b + off]
        T.tubo(mat, pts, radio, lados=6, pasos=2)


def columnaServicio(x, y, zMesa, zBandeja, cables=('torreCableAzul', 'torreCableAmarillo', 'salaGoma')):
    """Columna de servicio de oficina (poste de electrificación): perfil de
    aluminio de 7 x 4 cm de la mesa a la bandeja del techo, con los cables
    dentro. Lleva su pie atornillado a la mesa, la brida a la bandeja, dos
    placas de enchufes y red a media altura y los cables que salen abajo
    hacia el pasacables. Sustituye a los mazos colgados en el aire."""
    an, fo = 0.035, 0.02
    T.cajaEntre('salaAluminio', x - an, y - fo, zMesa, x + an, y + fo, zBandeja, bisel=0.004)
    # Ranura frontal por donde se ve la tapa del canal.
    T.cajaEntre('torreRanura', x - an * 0.55, y - fo - 0.001, zMesa + 0.12, x + an * 0.55, y - fo, zBandeja - 0.08)
    # Pie sobre la mesa y brida a la bandeja.
    T.cajaEntre('torreMetalOscuro', x - 0.06, y - 0.045, zMesa, x + 0.06, y + 0.045, zMesa + 0.012, bisel=0.003)
    T.cajaEntre('torreMetalOscuro', x - 0.05, y - 0.035, zBandeja - 0.03, x + 0.05, y + 0.035, zBandeja, bisel=0.003)
    # Placas de enchufes y de red, de cara al puesto.
    for z, mat in ((zMesa + 0.32, 'salaPlastico'), (zMesa + 0.5, 'salaPlastico')):
        T.cajaEntre(mat, x - 0.03, y - fo - 0.008, z, x + 0.03, y - fo, z + 0.12, bisel=0.002)
        T.cajaEntre('torreRanura', x - 0.012, y - fo - 0.009, z + 0.03, x + 0.012, y - fo - 0.008, z + 0.09)
    # Cables que salen por abajo hacia el pasacables de la mesa.
    for j, mat in enumerate(cables):
        dx = (j - 1) * 0.016
        pts = [Vector((x + dx, y - fo, zMesa + 0.1)), Vector((x + dx, y - fo - 0.05, zMesa + 0.04)), Vector((x + dx - 0.12, y - fo - 0.1, zMesa + 0.008))]
        T.tubo(mat, pts, 0.005, lados=6, pasos=3)


def salaControl(caja_, plantilla):
    x0, y0, x1, y1 = caja_
    xc = (x0 + x1) / 2
    ym = y1 - 0.2   # el bastidor de las pantallas, pegado al muro
    # Muros: oeste y norte de yeso; el sur (a la entrada) y el este (al pasillo) de vidrio.
    muro('y', x0, y0, y1, S0, TECHO)
    muro('x', y1, x0, x1, S0, TECHO)
    mampara('x', y0, x0, x1, hueco=(xc - 0.6, xc + 0.6))
    mampara('y', x1, y0, y1, hueco=(y0 + 3.0, y0 + 4.2))
    T.cartel('sala', (xc, y0 - 0.082, ZS + 0.7), (0, -1), 1.4)
    T.cartel('personal', (xc + 1.35, y0 - 0.052, S0 + 1.5), (0, -1), 0.36)
    techoSala(caja_)
    casete(xc - 4.5, (y0 + y1) / 2 + 1.0)
    casete(xc + 4.5, (y0 + y1) / 2 + 1.0)
    # Split de pared sobre el muro oeste y rejillas de retorno en el norte.
    split((x0 + 0.08, (y0 + y1) / 2, S0 + 3.7), (1, 0))
    split((x0 + 0.08, (y0 + y1) / 2 + 5.0, S0 + 3.7), (1, 0))
    for x in (xc - 7.0, xc + 7.0):
        T.rejillaPared((x, y1 - 0.08, S0 + 3.9), (0, -1), ancho=1.2, alto=0.5)
    T.rejillaPared((x0 + 0.08, y0 + 2.3, S0 + 3.9), (1, 0), ancho=1.2, alto=0.5)
    muroPantallas(xc, ym)
    # Puestos de 2 filas de 4 mirando a las pantallas.
    filas = (y0 + 5.5, y0 + 9.3)
    xs = (xc - 3.6, xc - 1.2, xc + 1.2, xc + 3.6)
    k = 1
    mesas = []
    for yf in filas:
        for xp in xs:
            esquinas = copiarPuesto(plantilla, xp, yf, S0 + 0.03)
            c = sum((Vector(e) for e in esquinas), Vector()) / 4
            with T.suelta('pantallaPC%d' % k, c):
                T.quad('torrePantalla', esquinas)
            # Para usar el PC en el juego (batalla/torre_uso_pc.lua): centro de
            # la pantalla, hacia dónde mira y su alto.
            e0, e1, e3 = Vector(esquinas[0]), Vector(esquinas[1]), Vector(esquinas[3])
            normal = (e1 - e0).cross(e3 - e0).normalized()
            T.E.datos.setdefault('puestos', []).append(
                tuple(round(v, 3) for v in (c.x, c.y, c.z, normal.x, normal.y, (e3 - e0).length)))
            T.colisionCaja(xp - 0.9, yf - 0.4, S0, xp + 0.9, yf + 0.4, S0 + 0.8)
            mesas.append((xp, yf))
            k += 1
    # Bandejas colgadas del techo: una por fila de puestos y un ramal al muro de pantallas.
    zb = ZS - 0.55
    ancho = 3 * 2.24
    T.bandejaCables((x0 + 0.8, y1 - 0.7, zb), (xc - ancho / 2 - 2.2, y1 - 0.7, zb), ancho=0.4, techo=ZS)
    T.bandejaCables((xc + ancho / 2 + 2.2, y1 - 0.7, zb), (x1 - 0.8, y1 - 0.7, zb), ancho=0.4, techo=ZS)
    for yf in filas:
        T.bandejaCables((xc - 5.2, yf + 0.55, zb), (xc + 5.2, yf + 0.55, zb), ancho=0.4, techo=ZS)
    T.bandejaCables((xc - 5.2, filas[0] + 0.55, zb), (xc - 5.2, y1 - 0.7, zb), ancho=0.3, techo=ZS, colores=('salaGoma', 'torreCableAmarillo'))
    T.bandejaCables((xc + 5.2, filas[0] + 0.55, zb), (xc + 5.2, y1 - 0.7, zb), ancho=0.3, techo=ZS, colores=('salaGoma', 'torreCableAmarillo'))
    T.bandejaCables((x0 + 0.8, y0 + 1.0, zb), (x0 + 0.8, y1 - 0.7, zb), ancho=0.3, techo=ZS, colores=('salaGoma', 'torreCableAzul'))
    T.bandejaCables((x0 + 0.8, y0 + 1.0, zb), (x1 - 0.8, y0 + 1.0, zb), ancho=0.3, techo=ZS, colores=('salaGoma', 'torreCableNaranja'))
    for xp, yf in mesas:
        columnaServicio(xp + 0.35, yf + 0.33, S0 + 0.03 + 0.66, zb)
    for dx in (-5.4, 5.4):
        # Las repisas de equipos del muro: canal vertical por la pared.
        T.cajaEntre('salaAluminio', xc + dx - 0.05, y1 - 0.07, S0 + 0.6, xc + dx + 0.05, y1 - 0.01, zb, bisel=0.004)
        T.cajaEntre('salaAluminio', xc + dx - 0.05, ym - 0.3, S0 + 0.6, xc + dx + 0.05, y1 - 0.07, S0 + 0.66, bisel=0.004)
        T.bandejaCables((xc + dx, y1 - 0.7, zb), (xc + dx, y1 - 0.08, zb), ancho=0.12, techo=ZS)
        T.cajaEntre('torreMetalOscuro', xc + dx - 0.2, ym - 0.5, S0 + 0.03, xc + dx + 0.2, ym - 0.1, S0 + 0.6, bisel=0.01)
    # Equipamiento de pared.
    T.extintor((x1 - 0.08 + 0.08, y1 - 0.5, S0), (-1, 0))
    T.extintor((x0 + 0.08, y0 + 1.0, S0), (1, 0))
    T.cartel('extintor', (x0 + 0.085, y0 + 1.1, S0 + 2.0), (1, 0), 0.3)
    T.luz((xc - 4.5, (y0 + y1) / 2, ZS - 0.3), (1.0, 0.95, 0.88), 9.0, 'techo')
    T.luz((xc + 4.5, (y0 + y1) / 2, ZS - 0.3), (1.0, 0.95, 0.88), 9.0, 'techo')
    T.luz((xc, (y0 + y1) / 2 + 3.0, ZS - 0.3), (1.0, 0.95, 0.88), 9.0, 'techo')


# Rack -------------------------------------------------------------------------------------

# Equipos de un rack (alto en U): servidores de 1U y 2U, conmutadores, un
# panel de parcheo (P), un almacenamiento de 4U y un SAI (S) abajo.
EQUIPOS = ('S', 2, 2, 1, 'P', 2, 4, 1, 2, 'P', 1, 2, 2, 1, 2, 1, 4)
U_ALTO = 0.0445


def rack(L, azar):
    """Rack de 42U de 0,6 x 1,07 x 2 m. Local: u hacia el frente (la puerta
    de cristal), el rack ocupa u de -1,07 a 0. Lo plano del frente (bahías,
    LEDs, puertos) son caras sueltas pegadas a los equipos."""
    # Cuerpo macizo por detrás y, por delante, la caja abierta (laterales,
    # techo y suelo) donde se ven los equipos.
    L.caja('torreMetalOscuro', -1.07, -0.3, 0.03, -0.12, 0.3, 2.03, bisel=0.006)
    L.caja('torrePerforada', -1.074, -0.28, 0.08, -1.069, 0.28, 1.98)
    for v0, v1 in ((-0.3, -0.26), (0.26, 0.3)):
        L.caja('torreMetalOscuro', -0.12, v0, 0.03, 0.0, v1, 2.03)
    L.caja('torreMetalOscuro', -0.12, -0.26, 0.03, 0.0, 0.26, 0.1)
    L.caja('torreMetalOscuro', -0.12, -0.26, 1.96, 0.0, 0.26, 2.03)
    L.quad('torreRanura', -0.1199, -0.26, 0.1, 0.26, 1.96)
    z = 0.15
    uf = -0.0295
    for e in EQUIPOS:
        if e == 'P':
            alto = U_ALTO
            L.caja('salaAluminio', -0.115, -0.24, z + 0.002, -0.03, 0.24, z + alto - 0.002)
            for j in range(6):
                L.quad('torreRanura', uf, -0.2 + j * 0.075, z + 0.012, -0.2 + j * 0.075 + 0.045, z + alto - 0.012)
            for j, mat in enumerate(('torreCableAzul', 'torreCableAmarillo')):
                v = -0.12 + j * 0.2
                T.tubo(mat, [L.p(uf, v, z + alto / 2), L.p(0.016, v + 0.03, z - 0.05), L.p(-0.02, -0.22, z - 0.1)], 0.003, lados=5, pasos=2)
            z += alto + 0.004
            continue
        if e == 'S':
            alto = U_ALTO * 3
            L.caja('torreMetalOscuro', -0.115, -0.24, z + 0.002, -0.03, 0.24, z + alto - 0.002, bisel=0.004)
            L.quad('torrePantalla', uf, -0.1, z + 0.04, 0.1, z + 0.09)
            L.quad('torreLedVerde', uf, 0.15, z + 0.06, 0.17, z + 0.075)
            z += alto + 0.004
            continue
        alto = U_ALTO * e
        zc = z + alto / 2
        L.caja('torreMetalOscuro', -0.115, -0.24, z + 0.002, -0.03, 0.24, z + alto - 0.002)
        L.quad('salaPlastico', uf, -0.22, z + 0.006, 0.1, z + alto - 0.006)
        L.quad('torreRanura', uf - 0.0001, -0.2, zc - 0.004, 0.08, zc + 0.004)
        for j, mat in enumerate(('torreLedVerde', 'torreLedAzul' if azar.random() > 0.3 else 'torreLedVerde', 'torreLedAmbar' if azar.random() > 0.85 else 'torreLedApagado')):
            L.quad(mat, uf - 0.0001, 0.12 + j * 0.035, zc - 0.004, 0.14 + j * 0.035, zc + 0.004)
        z += alto + 0.004
    # Puerta de cristal con marco y maneta.
    L.caja('torreVidrioInterior', 0.01, -0.27, 0.1, 0.016, 0.27, 1.96)
    for v0, v1, z0, z1 in ((-0.29, -0.26, 0.08, 1.98), (0.26, 0.29, 0.08, 1.98), (-0.26, 0.26, 0.08, 0.11), (-0.26, 0.26, 1.95, 1.98)):
        L.caja('torreMetalOscuro', 0.005, v0, z0, 0.022, v1, z1)
    L.caja('salaAluminio', 0.022, 0.23, 1.0, 0.034, 0.255, 1.2)
    # Ventilador de techo del rack.
    L.cilindro('torreRanura', -0.535, 0.0, 2.03, 0.1, 0.004, lados=16)
    L.caja('salaGoma', -0.9, -0.15, 2.03, -0.2, 0.15, 2.04)


def salaServidores(caja_):
    x0, y0, x1, y1 = caja_
    xc = (x0 + x1) / 2
    muro('y', x1, y0, y1, S0, TECHO)
    muro('x', y1, x0, x1, S0, TECHO)
    mampara('x', y0, x0, x1, hueco=(xc + 6.0, xc + 7.2))
    mampara('y', x0, y0, y1, hueco=(y0 + 3.0, y0 + 4.2))
    T.cartel('electrico', (xc, y0 - 0.082, ZS + 0.7), (0, -1), 1.4)
    techoSala(caja_)
    casete(xc - 4.5, y0 + 2.2)
    casete(xc + 4.5, y0 + 2.2)
    casete(xc, y1 - 1.8)
    azar = random.Random(7)
    cuenta = 10
    xr0 = xc - cuenta * 0.3
    filas = (y0 + 3.0, y0 + 6.5)   # frente de cada fila (mira al sur)
    zb = ZS - 0.55
    for yf in filas:
        for k in range(cuenta):
            L = Local((xr0 + 0.3 + k * 0.6, yf), (0, -1))
            # El origen z es el suelo técnico.
            rack(_alzar(L), azar)
        T.colisionCaja(xr0, yf, S0, xr0 + cuenta * 0.6, yf + 1.1, S0 + 2.04)
        # Bandeja sobre la fila, con mazos a cada rack par.
        T.bandejaCables((xr0 - 0.3, yf + 0.55, zb), (xr0 + cuenta * 0.6 + 0.3, yf + 0.55, zb), ancho=0.5, techo=ZS)
        for k in range(0, cuenta, 2):
            mazo((xr0 + 0.6 + k * 0.6, yf + 0.3, zb + 0.03), (xr0 + 0.6 + k * 0.6, yf + 0.3, S0 + 0.03 + 2.04), radio=0.012)
        # Baldosas perforadas del pasillo frío.
        for k in range(cuenta):
            T.cajaEntre('torrePerforada', xr0 + k * 0.6 + 0.02, yf - 1.2, S0 + 0.03, xr0 + k * 0.6 + 0.58, yf - 0.6, S0 + 0.034)
    # Unidades de climatización de precisión en los extremos de las filas.
    for yf in filas:
        for lado in (-1, 1):
            x = xr0 - 0.3 if lado < 0 else xr0 + cuenta * 0.6 + 0.3
            crac(_alzar(Local((x, yf), (0, -1))), 0)
    # Bandeja principal al fondo y a la puerta, y armarios de SAI al fondo.
    T.bandejaCables((xr0 - 0.3, y1 - 1.2, zb), (xr0 + cuenta * 0.6 + 0.3, y1 - 1.2, zb), ancho=0.5, techo=ZS)
    T.bandejaCables((xr0 - 0.3, filas[0] + 0.55, zb), (xr0 - 0.3, y1 - 1.2, zb), ancho=0.4, techo=ZS)
    T.bandejaCables((xr0 + cuenta * 0.6 + 0.3, filas[0] + 0.55, zb), (xr0 + cuenta * 0.6 + 0.3, y1 - 1.2, zb), ancho=0.4, techo=ZS)
    for k in range(4):
        T.armario(x1 - 0.08, y1 - 1.0 - k * 0.85 - 0.4)
    T.cartel('electrico', (x1 - 0.09, y1 - 5.0, S0 + 1.6), (-1, 0), 0.3)
    for k in range(3):
        mazo((xc - 3.0 + k * 3.0, y1 - 1.2, zb + 0.03), (xc - 3.0 + k * 3.0, y1 - 0.5, S0 + 2.3), radio=0.012)
    split((x1 - 0.08, (y0 + y1) / 2 - 3.0, S0 + 3.7), (-1, 0))
    T.rejillaPared((x1 - 0.08, y1 - 7.0, S0 + 3.9), (-1, 0), ancho=1.2, alto=0.5)
    T.rejillaPared((xc - 4.0, y1 - 0.08, S0 + 3.9), (0, -1), ancho=1.2, alto=0.5)
    T.extintor((x1 - 0.08, y0 + 1.0, S0), (-1, 0))
    T.cartel('extintor', (x1 - 0.085, y0 + 1.1, S0 + 2.0), (-1, 0), 0.3)
    for dx, dy in ((-4.5, 2.0), (4.5, 2.0), (0.0, 5.0), (-4.5, 8.0), (4.5, 8.0)):
        T.luz((xc + dx, y0 + dy, ZS - 0.3), (0.95, 0.97, 1.0), 9.0, 'techo')
    T.luz((xc, y0 + 3.0, S0 + 1.5), (0.2, 0.5, 1.0), 6.0, 'pantalla')


def _alzar(L):
    """Local con el suelo técnico como cero de z (todas sus z van sumadas)."""
    p = L.p

    def p2(u, v, z):
        q = p(u, v, z)
        return (q[0], q[1], q[2] + S0 + 0.03)

    L.p = p2
    return L


def salas():
    with T.zona('interior'):
        plantilla = plantillaPuesto()
        salaControl(T.SALAS[0], plantilla)
        salaServidores(T.SALAS[1])
        for o in plantilla[0]:
            T.bpy.data.objects.remove(o)
