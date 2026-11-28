# La torre del asentamiento (docs/torre-asentamiento.md), común al render
# del mapa (hito_mapa.py) y a la escena 3D (torre_3d.py): lo que se ve de
# lejos es lo mismo que de cerca.
#
#   import torre_modelo
#   datos = torre_modelo.construir()          # la torre completa (cerca)
#   torre_modelo.construirLejos()             # la silueta ligera (desde 150 m)
#
# Metros; X al este, Y al norte, Z arriba; el pie del rascacielos en el
# origen y el suelo de la plaza en z = 0. La entrada mira al sur (-Y).
#
# Volumen: plaza de 96 m con césped en las esquinas, zócalo de 68 m con el
# vestíbulo de cristal de 6 m de alto (suelo a 2 m, escalinata al sur),
# cornisa, segundo cuerpo de 54 m con una banda de cristal, fuste de cristal
# en tres tramos (34, 28 y 22 m) con retranqueos a 83,6 y 117,2 m hasta
# 134 m, corona del color del país, azotea con máquinas y la antena hasta
# 167 m.
#
# Muro cortina de verdad (torre_medidas.py, con sus fuentes): montantes y
# travesaños de aluminio con sección (tapa, juntas de goma y cuerpo por
# dentro), vidrio aislante de 25 mm por piso, antepecho opaco, banda del
# forjado en cada piso y postes de esquina con bisel de 25 mm. Detrás del
# vidrio, forjados, techos con luminarias, pilares, núcleo y estores.
#
# Geometría: cada pieza va a un «lote» (una malla por material y zona);
# al terminar, un objeto por material (partido por zonas si pasa de unos
# 60 000 vértices), normales ponderadas por el área (planos planos, biseles
# suaves) y UV de caja en metros del mundo con la repetición de cada
# material (REPETICION). Las piezas sueltas del contrato (puertas,
# pantallas, giros) van en su propio objeto con el origen en su sitio.

import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import sala_puesto  # noqa: E402
import torre_medidas as M  # noqa: E402

RAIZ = os.path.abspath(os.path.join(AQUI, '..', '..'))
CARPETA_BASE = os.path.join(RAIZ, 'assets', 'base', 'materiales')
CARPETA_TORRE = os.path.join(RAIZ, 'assets', 'batalla', 'torre', 'materiales')

LIMITE_VERTICES = 58000

# m que mide cada repetición de la textura de cada material (en las de
# juntas, 2,4 m: dos piezas de 1,2 m).
REPETICION = {
    'torreCesped': 2.0,
    'torreChapado': 2.4,
    'torreGranito': 1.5,
    'torreLosa': 2.4,
    'torreTerrazo': 2.0,
    'torreYeso': 2.0,
    'torreRejilla': 0.6,
    'torrePerforada': 0.4,
    'torrePintura': 1.0,
    'torreRojo': 0.5,
    'torreCorona': 2.0,
    'torreAmarillo': 1.0,
    'torreMetalOscuro': 1.0,
    'torreAntepecho': 2.0,
    'torreEstor': 0.8,
    'torreSueloTecnico': 4.8,
    'salaAluminio': 1.0,
    'baseAcero': 1.5,
    'baseHormigon': 3.0,
    'salaGoma': 0.5,
    'salaLaminado': 1.0,
    'salaPlastico': 0.5,
}
REPETICION_DEFECTO = 1.0

# Los de sala_puesto.py que no son de la biblioteca: a cuál de la torre van.
ALIAS_PUESTO = {
    'ranura': 'torreRanura',
    'cromo': 'salaAluminio',
    'leyenda': 'salaLaminado',
    'ledFijo': 'torreLedVerde',
    'ledApagado': 'torreLedApagado',
    'ledBlanco': 'torreLedBlanco',
    'cable': 'salaGoma',
    'cableAzul': 'torreCableAzul',
    'grisBanco': 'torrePintura',
}

# Fuerza de la emisión en Cycles (el juego usa la textura emision).
EMISION = {
    'torreLuminaria': 6.0,
    'torreLedVerde': 8.0,
    'torreLedAzul': 8.0,
    'torreLedAmbar': 8.0,
    'torreLedRojo': 10.0,
    'torreLedBlanco': 8.0,
    'torreSenales': 1.5,
}


# Estado de la construcción ----------------------------------------------------------------

class Lote:
    """Una malla en construcción: un material y una zona."""

    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.fija = self.bm.faces.layers.int.new('uvFija')


class Estado:
    def __init__(self):
        self.lotes = {}         # (material, zona, parte) -> Lote
        self.partes = {}        # (material, zona) -> parte en curso
        self.zonas = ['zocalo']
        self.sueltas = {}       # nombre -> origen
        self.puestos = []       # objetos de sala_puesto.py
        self.plantillas = {}
        self.datos = {
            'colisiones': [],
            'colisionesPuertas': {},
            'luces': [],
            'balizas': [],
            'giros': [],
            'puertas': [],
        }


E = Estado()


def reiniciar():
    global E
    E = Estado()


class zona:
    """with zona('azotea'): lo de dentro va a esa zona."""

    def __init__(self, nombre):
        self.nombre = nombre

    def __enter__(self):
        E.zonas.append(self.nombre)

    def __exit__(self, *_):
        E.zonas.pop()


class suelta:
    """with suelta('puertaIzq', origen): un objeto aparte con su origen."""

    def __init__(self, nombre, origen):
        self.nombre = nombre
        E.sueltas[nombre] = Vector(origen)

    def __enter__(self):
        E.zonas.append('@' + self.nombre)

    def __exit__(self, *_):
        E.zonas.pop()


def lote(material):
    z = E.zonas[-1]
    clave = (material, z)
    parte = E.partes.get(clave, 0)
    l = E.lotes.get((material, z, parte))
    if l is not None and len(l.bm.verts) > LIMITE_VERTICES and not z.startswith('@'):
        parte += 1
        E.partes[clave] = parte
        l = None
    if l is None:
        l = Lote()
        E.lotes[(material, z, parte)] = l
    return l


# Datos del contrato -----------------------------------------------------------------------

def colision(centro, medio):
    E.datos['colisiones'].append(tuple(round(v, 3) for v in (*centro, *medio)))


def colisionCaja(x0, y0, z0, x1, y1, z1):
    colision(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (abs(x1 - x0) / 2, abs(y1 - y0) / 2, abs(z1 - z0) / 2))


def luz(p, color, alcance, tipo):
    E.datos['luces'].append((round(p[0], 3), round(p[1], 3), round(p[2], 3), *color, alcance, tipo))


def baliza(p, color, ritmo):
    E.datos['balizas'].append((round(p[0], 3), round(p[1], 3), round(p[2], 3), *color, ritmo))
    luz(p, color, 6.0, 'baliza')


# Primitivas -------------------------------------------------------------------------------

def _matriz(centro, giro=None):
    m = Matrix.Translation(Vector(centro))
    if giro is not None:
        if isinstance(giro, (int, float)):
            giro = Matrix.Rotation(giro, 4, 'Z')
        elif len(giro) == 3:
            giro = giro.to_4x4()
        m = m @ giro
    return m


def _pegar(material, fuente, matriz):
    """Copia la malla `fuente` (bmesh) al lote de `material` con `matriz`."""
    l = lote(material)
    bm = l.bm
    nuevos = [bm.verts.new(matriz @ v.co) for v in fuente.verts]
    for cara in fuente.faces:
        try:
            f = bm.faces.new([nuevos[v.index] for v in cara.verts])
            f.smooth = True
        except ValueError:
            pass
    return nuevos


def _plantillaCaja(tam, bisel, segmentos):
    clave = ('caja', round(tam[0], 4), round(tam[1], 4), round(tam[2], 4), round(bisel, 4), segmentos)
    bm = E.plantillas.get(clave)
    if bm is None:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=Vector(tam), verts=bm.verts)
        if bisel > 0:
            b = min(bisel, min(tam) * 0.45)
            bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=b, offset_type='OFFSET', segments=segmentos,
                            profile=0.5, affect='EDGES', clamp_overlap=True)
        bm.verts.index_update()
        E.plantillas[clave] = bm
    return bm


def caja(material, centro, tam, bisel=0.0, segmentos=2, giro=None):
    """Caja de `tam` (x, y, z) centrada en `centro`, con bisel real."""
    _pegar(material, _plantillaCaja(tam, bisel, segmentos), _matriz(centro, giro))


def cajaEntre(material, x0, y0, z0, x1, y1, z1, bisel=0.0, segmentos=2):
    caja(material, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)), bisel, segmentos)


def _giroEje(eje):
    return Vector((0, 0, 1)).rotation_difference(Vector(eje).normalized()).to_matrix().to_4x4()


def cilindro(material, base, radio, alto, eje=(0, 0, 1), lados=32, radioArriba=None, giroZ=0.0):
    """Cilindro (o tronco de cono) que sale de `base` por `eje`."""
    l = lote(material)
    e = Vector(eje).normalized()
    m = Matrix.Translation(Vector(base) + e * (alto / 2)) @ _giroEje(e) @ Matrix.Rotation(giroZ, 4, 'Z')
    r2 = radio if radioArriba is None else radioArriba
    res = bmesh.ops.create_cone(l.bm, cap_ends=True, cap_tris=False, segments=lados, radius1=radio, radius2=r2, depth=alto, matrix=m)
    for v in res['verts']:
        for f in v.link_faces:
            f.smooth = True


def barra(material, p0, p1, radio, lados=8):
    p0 = Vector(p0)
    p1 = Vector(p1)
    d = p1 - p0
    if d.length < 1e-6:
        return
    cilindro(material, p0, radio, d.length, eje=d, lados=lados)


def perno(material, centro, eje=(0, 0, 1), diametro=0.024, largo=0.016):
    """Tuerca hexagonal con su arandela y la punta del espárrago."""
    e = Vector(eje).normalized()
    c = Vector(centro)
    cilindro(material, c, diametro * 1.05, 0.003, eje=e, lados=16)
    cilindro(material, c + e * 0.003, diametro * 0.866, largo * 0.8, eje=e, lados=6)
    cilindro(material, c + e * (0.003 + largo * 0.8), diametro * 0.32, largo * 0.5, eje=e, lados=8)


def solido(material, anillos, cerrar=True, cerrado=True):
    """Une anillos de puntos (mismo número) con caras; `cerrado`: cada anillo
    es un contorno cerrado; `cerrar`: tapa el primero y el último."""
    l = lote(material)
    bm = l.bm
    vs = [[bm.verts.new(Vector(p)) for p in a] for a in anillos]
    n = len(anillos[0])
    nuevas = []
    for a, b in zip(vs, vs[1:]):
        for k in range(n if cerrado else n - 1):
            j = (k + 1) % n
            try:
                nuevas.append(bm.faces.new((a[k], a[j], b[j], b[k])))
            except ValueError:
                pass
    if cerrar and cerrado:
        for anillo in (vs[0], vs[-1]):
            try:
                nuevas.append(bm.faces.new(anillo))
            except ValueError:
                pass
    for f in nuevas:
        f.smooth = True
    if cerrar and cerrado:
        bmesh.ops.recalc_face_normals(bm, faces=nuevas)
    return nuevas


def prisma(material, seccion, p0, p1, arriba=(0, 0, 1)):
    """Extruye la `seccion` [(a, b)] de `p0` a `p1`: a va por el lado
    (arriba x dirección) y b por `arriba` (proyectado)."""
    p0 = Vector(p0)
    p1 = Vector(p1)
    d = (p1 - p0).normalized()
    up = Vector(arriba)
    up = (up - d * up.dot(d)).normalized()
    lado = up.cross(d)
    anillos = []
    for p in (p0, p1):
        anillos.append([p + lado * a + up * b for a, b in seccion])
    solido(material, anillos)


def catmull(puntos, pasos):
    p = [Vector(x) for x in puntos]
    curva = []
    for i in range(len(p) - 1):
        p0, p1, p2, p3 = p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, len(p) - 1)]
        for k in range(pasos):
            t = k / pasos
            curva.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    curva.append(p[-1])
    return curva


def tubo(material, puntos, radio, lados=10, pasos=6, suave=True):
    """Cable o barandilla redonda por `puntos` (curva suave si `suave`)."""
    curva = catmull(puntos, pasos) if suave else [Vector(x) for x in puntos]
    anillos = []
    normal = None
    for i, c in enumerate(curva):
        t = (curva[min(i + 1, len(curva) - 1)] - curva[max(i - 1, 0)]).normalized()
        if normal is None:
            normal = t.orthogonal().normalized()
        normal = (normal - t * normal.dot(t)).normalized()
        b = t.cross(normal)
        anillos.append([c + (normal * math.cos(a) + b * math.sin(a)) * radio for a in (2 * math.pi * k / lados for k in range(lados))])
    solido(material, anillos)


def toro(material, centro, radioMayor, radioMenor, eje=(0, 0, 1), arco=2 * math.pi, inicio=0.0, segmentos=48, lados=10):
    """Aro (o arco de aro) en el plano normal a `eje`."""
    giro = _giroEje(eje)
    c = Vector(centro)
    completo = arco >= 2 * math.pi - 1e-6
    n = segmentos if completo else segmentos + 1
    anillos = []
    for i in range(n):
        a = inicio + arco * i / segmentos
        radial = Vector((math.cos(a), math.sin(a), 0))
        tang = Vector((-math.sin(a), math.cos(a), 0))
        nz = Vector((0, 0, 1))
        anillo = []
        for k in range(lados):
            b = 2 * math.pi * k / lados
            p = radial * (radioMayor + radioMenor * math.cos(b)) + nz * (radioMenor * math.sin(b))
            anillo.append(c + (giro @ p.to_4d()).to_3d())
        anillos.append(anillo)
        del tang
    if completo:
        anillos.append(anillos[0])
        l = lote(material)
        bm = l.bm
        vs = [[bm.verts.new(p) for p in a] for a in anillos[:-1]]
        vs.append(vs[0])
        for a, b in zip(vs, vs[1:]):
            for k in range(lados):
                j = (k + 1) % lados
                try:
                    f = bm.faces.new((a[k], a[j], b[j], b[k]))
                    f.smooth = True
                except ValueError:
                    pass
    else:
        solido(material, anillos)


def revolucion(material, perfil, centro, eje=(0, 0, 1), lados=32):
    """Superficie de revolución del `perfil` [(r, z)] alrededor de `eje`
    (los puntos con r = 0 cierran en el eje)."""
    giro = _giroEje(eje)
    c = Vector(centro)
    anillos = []
    for r, z in perfil:
        r = max(r, 1e-4)
        anillos.append([c + (giro @ Vector((r * math.cos(2 * math.pi * k / lados), r * math.sin(2 * math.pi * k / lados), z, 1))).to_3d() for k in range(lados)])
    solido(material, anillos, cerrar=True)


def quad(material, esquinas, uv=((0, 0), (1, 0), (1, 1), (0, 1))):
    """Cara de 4 esquinas (abajo-izq, abajo-der, arriba-der, arriba-izq,
    vista de frente) con su UV fija (pantallas, carteles)."""
    l = lote(material)
    bm = l.bm
    vs = [bm.verts.new(Vector(e)) for e in esquinas]
    f = bm.faces.new(vs)
    f[l.fija] = 1
    for bucle, coord in zip(f.loops, uv):
        bucle[l.uv].uv = coord
    return f


def contornoCuadrado(medio, chaflan=0.0, segmentos=3, centro=(0, 0), medioY=None):
    """Contorno antihorario de un rectángulo con las esquinas redondeadas."""
    mx = medio
    my = medio if medioY is None else medioY
    cx, cy = centro
    if chaflan <= 0:
        return [(cx + mx, cy - my), (cx + mx, cy + my), (cx - mx, cy + my), (cx - mx, cy - my)]
    puntos = []
    for (sx, sy, a0) in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
        ex = cx + sx * (mx - chaflan)
        ey = cy + sy * (my - chaflan)
        for k in range(segmentos + 1):
            a = math.radians(a0 + 90 * k / segmentos)
            puntos.append((ex + chaflan * math.cos(a), ey + chaflan * math.sin(a)))
    return puntos


def placa(material, contorno, z0, z1):
    solido(material, [[(x, y, z0) for x, y in contorno], [(x, y, z1) for x, y in contorno]])


def placaHueco(material, fuera, dentro, z0, z1):
    """Placa con hueco: dos contornos con el mismo número de puntos."""
    l = lote(material)
    bm = l.bm
    n = len(fuera)
    fa = [bm.verts.new((x, y, z0)) for x, y in fuera]
    fb = [bm.verts.new((x, y, z1)) for x, y in fuera]
    da = [bm.verts.new((x, y, z0)) for x, y in dentro]
    db = [bm.verts.new((x, y, z1)) for x, y in dentro]
    caras = []
    for k in range(n):
        j = (k + 1) % n
        caras.append(bm.faces.new((fa[k], fa[j], fb[j], fb[k])))
        caras.append(bm.faces.new((db[k], db[j], da[j], da[k])))
        caras.append(bm.faces.new((fb[k], fb[j], db[j], db[k])))
        caras.append(bm.faces.new((da[k], da[j], fa[j], fa[k])))
    for f in caras:
        f.smooth = True


def anilloCuadrado(material, medioFuera, medioDentro, z0, z1, chaflan=0.0, segmentos=3, centro=(0, 0)):
    """Marco cuadrado (banda de forjado, albardilla): por fuera con las
    esquinas redondeadas `chaflan`, por dentro con la mitad."""
    dentro = chaflan * 0.5 if chaflan > 0 else 0.0
    placaHueco(material, contornoCuadrado(medioFuera, chaflan, segmentos, centro), contornoCuadrado(medioDentro, dentro, segmentos, centro), z0, z1)


# Caras de la fachada ----------------------------------------------------------------------
# Cara s: 0 sur, 1 este, 2 norte, 3 oeste. n = normal hacia fuera, t = n x z
# (en la cara sur, t va hacia el oeste). Un punto (t, w, z) de la cara a d m
# del eje es n * (d + w) + t * t + z.

NORMALES = (Vector((0, -1, 0)), Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((-1, 0, 0)))


def marco(s):
    n = NORMALES[s]
    t = n.cross(Vector((0, 0, 1)))
    return n, t


def puntoCara(s, d, t, w, z, centro=(0, 0)):
    n, tg = marco(s)
    return Vector((centro[0], centro[1], 0)) + n * (d + w) + tg * t + Vector((0, 0, z))


def giroCara(s):
    """Matriz que lleva x local a t, y local a n y z a z."""
    n, t = marco(s)
    m = Matrix((t, n, Vector((0, 0, 1)))).transposed()
    return m.to_4x4()


def cajaCara(material, s, d, t, w, z, st, sw, sz, bisel=0.0, segmentos=2, centro=(0, 0)):
    caja(material, puntoCara(s, d, t, w, z, centro), (st, sw, sz), bisel, segmentos, giro=giroCara(s))


def montanteCara(material, s, d, t, z0, z1, seccion, centro=(0, 0)):
    """Perfil vertical de `seccion` [(a, w)] (a a lo largo de t) en la cara."""
    n, tg = marco(s)
    base = Vector((centro[0], centro[1], 0))
    anillos = []
    for z in (z0, z1):
        anillos.append([base + n * (d + w) + tg * (t + a) + Vector((0, 0, z)) for a, w in seccion])
    solido(material, anillos)


def travesanoCara(material, s, d, t0, t1, z, seccion, centro=(0, 0)):
    """Perfil horizontal de `seccion` [(b, w)] (b en altura) de t0 a t1."""
    n, tg = marco(s)
    base = Vector((centro[0], centro[1], 0))
    anillos = []
    for t in (t0, t1):
        anillos.append([base + n * (d + w) + tg * t + Vector((0, 0, z + b)) for b, w in seccion])
    solido(material, anillos)


def seccionTapa(vista, sale, atras=-0.006, chaflan=0.004):
    """Tapa exterior: rectángulo de `vista` x (atras..sale) con los cantos de
    fuera achaflanados (en sentido antihorario en el plano a, w)."""
    v = vista / 2
    return [(-v, atras), (v, atras), (v, sale - chaflan), (v - chaflan, sale), (-v + chaflan, sale), (-v, sale - chaflan)]


def seccionRect(a0, a1, w0, w1):
    return [(a0, w0), (a1, w0), (a1, w1), (a0, w1)]


# Normales, UV y objetos -------------------------------------------------------------------

def _aplicarModificadores(objeto):
    dg = bpy.context.evaluated_depsgraph_get()
    nueva = bpy.data.meshes.new_from_object(objeto.evaluated_get(dg))
    vieja = objeto.data
    objeto.modifiers.clear()
    objeto.data = nueva
    nueva.name = objeto.name
    if vieja.users == 0:
        bpy.data.meshes.remove(vieja)


def _uvMundo(objeto, tam):
    """UV de caja en metros del mundo (las caras con uvFija se respetan)."""
    malla = objeto.data
    if not malla.uv_layers:
        malla.uv_layers.new(name='UVMap')
    capa = malla.uv_layers[0]
    fija = malla.attributes.get('uvFija')
    fijas = [0] * len(malla.polygons)
    if fija is not None:
        fija.data.foreach_get('value', fijas)
    mw = objeto.matrix_world
    giro = mw.to_3x3()
    verts = malla.vertices
    for cara in malla.polygons:
        if fijas[cara.index]:
            continue
        n = giro @ cara.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for k in cara.loop_indices:
            p = mw @ verts[malla.loops[k].vertex_index].co
            if ax == 0:
                u, v = (p.y if n.x > 0 else -p.y), p.z
            elif ax == 1:
                u, v = (-p.x if n.y > 0 else p.x), p.z
            else:
                u, v = p.x, p.y
            capa.data[k].uv = (u / tam, v / tam)
    if fija is not None:
        malla.attributes.remove(fija)


def _suavizar(objeto, angulo=30.0):
    malla = objeto.data
    malla.set_sharp_from_angle(angle=math.radians(angulo))
    mod = objeto.modifiers.new('normales', 'WEIGHTED_NORMAL')
    mod.keep_sharp = True
    mod.mode = 'FACE_AREA'
    _aplicarModificadores(objeto)


def _objetoDeLote(nombre, material, l, coleccion):
    bm = l.bm
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.00005)
    malla = bpy.data.meshes.new(nombre)
    bm.to_mesh(malla)
    bm.free()
    objeto = bpy.data.objects.new(nombre, malla)
    objeto.data.materials.append(material)
    coleccion.objects.link(objeto)
    return objeto


def _unir(objetos, nombre):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objetos:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objetos[0]
    if len(objetos) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = nombre
    o.data.name = nombre
    return o


def terminar(mats, coleccion=None):
    """Convierte los lotes en objetos (uno por material, partido por zonas si
    hace falta), con normales y UV; luego las piezas de los puestos y las
    sueltas. Devuelve la lista de objetos."""
    coleccion = coleccion or bpy.context.scene.collection
    porMaterial = {}
    for (material, z, parte), l in E.lotes.items():
        porMaterial.setdefault(material, []).append((z, parte, l))
    hechos = []
    sueltasPorNombre = {}
    for material, lista in porMaterial.items():
        fijas = [x for x in lista if not x[0].startswith('@')]
        total = sum(len(l.bm.verts) for _, _, l in fijas)
        for z, parte, l in lista:
            if z.startswith('@'):
                o = _objetoDeLote('%s_%s' % (z[1:], material), mats[material], l, coleccion)
                _suavizar(o)
                _uvMundo(o, REPETICION.get(material, REPETICION_DEFECTO))
                sueltasPorNombre.setdefault(z[1:], []).append(o)
                continue
            if total <= LIMITE_VERTICES * 1.05 and len(fijas) > 0:
                nombre = '%s__%s_%d' % (material, z, parte)
            else:
                nombre = '%s_%s' % (material, z) + ('' if parte == 0 else '_%d' % (parte + 1))
            o = _objetoDeLote(nombre, mats[material], l, coleccion)
            _suavizar(o)
            _uvMundo(o, REPETICION.get(material, REPETICION_DEFECTO))
            hechos.append(o)
    E.lotes.clear()
    # Los que caben enteros: un solo objeto con el nombre del material.
    grupos = {}
    for o in hechos:
        if '__' in o.name:
            grupos.setdefault(o.name.split('__')[0], []).append(o)
    finales = [o for o in hechos if '__' not in o.name]
    for material, lista in grupos.items():
        finales.append(_unir(lista, material))
    # Piezas de los puestos (ya con normales y UV de sala_puesto.py), por
    # material, en tandas de hasta LIMITE_VERTICES.
    porMat = {}
    for o in E.puestos:
        if o.type == 'MESH' and o.data.materials:
            porMat.setdefault(o.data.materials[0].name, []).append(o)
    for material, lista in porMat.items():
        destino = next((o for o in finales if o.data.materials and o.data.materials[0].name == material
                        and len(o.data.vertices) + sum(len(p.data.vertices) for p in lista) <= LIMITE_VERTICES * 1.05), None)
        if destino is not None:
            i = finales.index(destino)
            finales[i] = _unir([destino] + lista, destino.name)
            continue
        tanda = []
        cuenta = 0
        k = 1
        for p in lista + [None]:
            if p is None or (cuenta + len(p.data.vertices) > LIMITE_VERTICES and tanda):
                finales.append(_unir(tanda, '%s_puestos%s' % (material, '' if k == 1 else '_%d' % k)))
                k += 1
                tanda = []
                cuenta = 0
            if p is not None:
                tanda.append(p)
                cuenta += len(p.data.vertices)
    E.puestos.clear()
    # Sueltas: un objeto por nombre con el origen en su sitio.
    for nombre, lista in sueltasPorNombre.items():
        o = _unir(lista, nombre)
        origen = E.sueltas[nombre]
        o.data.transform(Matrix.Translation(-origen))
        o.location = origen
        finales.append(o)
    return finales


# Materiales de Blender (para Cycles; el juego los toma por nombre de la biblioteca) --------

def carpetaMaterial(nombre):
    for carpeta in (CARPETA_TORRE, CARPETA_BASE):
        ruta = os.path.join(carpeta, nombre)
        if os.path.isdir(ruta):
            return ruta
    raise KeyError('Material sin carpeta: ' + nombre)


def _imagen(nodos, ruta, color):
    imagen = bpy.data.images.load(ruta, check_existing=True)
    if not color:
        imagen.colorspace_settings.name = 'Non-Color'
    n = nodos.new('ShaderNodeTexImage')
    n.image = imagen
    n.interpolation = 'Cubic' if not color else 'Linear'
    return n


def _buscar(carpeta, nombre):
    for ext in ('jpg', 'png'):
        ruta = os.path.join(carpeta, nombre + '.' + ext)
        if os.path.exists(ruta):
            return ruta
    return None


def materialBlender(nombre):
    m = bpy.data.materials.get(nombre)
    if m is not None:
        return m
    carpeta = carpetaMaterial(nombre)
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    nodos = m.node_tree.nodes
    enlaces = m.node_tree.links
    bsdf = next(n for n in nodos if n.type == 'BSDF_PRINCIPLED')
    albedo = _imagen(nodos, _buscar(carpeta, 'albedo'), True)
    enlaces.new(albedo.outputs['Color'], bsdf.inputs['Base Color'])
    mapa = _buscar(carpeta, 'material')
    if mapa:
        nm = _imagen(nodos, mapa, False)
        sep = nodos.new('ShaderNodeSeparateColor')
        enlaces.new(nm.outputs['Color'], sep.inputs['Color'])
        enlaces.new(sep.outputs[0], bsdf.inputs['Metallic'])
        enlaces.new(sep.outputs[1], bsdf.inputs['Roughness'])
    normal = _buscar(carpeta, 'normal')
    if normal:
        nn = _imagen(nodos, normal, False)
        nodoNormal = nodos.new('ShaderNodeNormalMap')
        enlaces.new(nn.outputs['Color'], nodoNormal.inputs['Color'])
        enlaces.new(nodoNormal.outputs['Normal'], bsdf.inputs['Normal'])
    emision = _buscar(carpeta, 'emision')
    if emision:
        ne = _imagen(nodos, emision, True)
        enlaces.new(ne.outputs['Color'], bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = EMISION.get(nombre, 4.0)
    if nombre in ('torreVidrio', 'torreVidrioInterior'):
        # Vidrio de verdad en Cycles (en el juego, alpha y reflejo).
        for enlace in list(bsdf.inputs['Metallic'].links) + list(bsdf.inputs['Roughness'].links):
            enlaces.remove(enlace)
        bsdf.inputs['Metallic'].default_value = 0.0
        bsdf.inputs['Roughness'].default_value = 0.02
        bsdf.inputs['Transmission Weight'].default_value = 1.0
        bsdf.inputs['IOR'].default_value = 1.52
    return m


class Materiales(dict):
    """Diccionario que crea el material de Blender al pedirlo."""

    def __missing__(self, nombre):
        m = materialBlender(nombre)
        self[nombre] = m
        return m


class MaterialesPuesto(dict):
    """Para sala_puesto.py: sus nombres, llevados a los de la torre."""

    def __init__(self, mats):
        super().__init__()
        self.mats = mats

    def __missing__(self, nombre):
        m = self.mats[ALIAS_PUESTO.get(nombre, nombre)]
        self[nombre] = m
        return m


# Plaza ------------------------------------------------------------------------------------

PLAZA = 48.0  # medio lado
CESPED = 10.0  # medio lado de cada parterre
CESPED_CENTRO = 36.0


def plaza():
    with zona('zocalo'):
        # Losas de granito flameado de 1,2 m (juntas en la textura), con
        # bordillo de granito liso alrededor.
        cajaEntre('torreLosa', -PLAZA + 0.3, -PLAZA + 0.3, -0.4, PLAZA - 0.3, PLAZA - 0.3, 0.0)
        anilloCuadrado('torreGranito', PLAZA, PLAZA - 0.3, -0.45, 0.02, chaflan=0.02, segmentos=2)
        colision((0, 0, -0.2), (PLAZA, PLAZA, 0.2))
        # Parterres de césped en las esquinas, con bordillo de 20 cm.
        for sx in (-1, 1):
            for sy in (-1, 1):
                c = (sx * CESPED_CENTRO, sy * CESPED_CENTRO)
                anilloCuadrado('torreGranito', CESPED, CESPED - 0.2, -0.05, 0.45, chaflan=0.03, segmentos=2, centro=c)
                cajaEntre('torreCesped', c[0] - CESPED + 0.2, c[1] - CESPED + 0.2, -0.05, c[0] + CESPED - 0.2, c[1] + CESPED - 0.2, 0.38)
                colision((c[0], c[1], 0.225), (CESPED, CESPED, 0.225))
        # Farolas: 8 alrededor del zócalo.
        for x, y in ((-14, -43), (14, -43), (-43, -14), (43, -14), (-43, 14), (43, 14), (-14, 43), (14, 43)):
            farola(x, y)
        # Bolardos de acero delante de la escalinata.
        for k in range(11):
            x = -15 + k * 3.0
            cilindro('salaAluminio', (x, -45.5, 0.0), 0.1, 0.85, lados=24)
            cilindro('salaAluminio', (x, -45.5, 0.85), 0.1, 0.04, lados=24, radioArriba=0.07)
            cilindro('torreLedBlanco', (x, -45.5, 0.7), 0.101, 0.02, lados=24)
            colision((x, -45.5, 0.45), (0.1, 0.1, 0.45))


def farola(x, y):
    """Farola de 6 m: placa con 4 pernos, fuste troncocónico, brazo y
    luminaria LED con su difusor."""
    cajaEntre('torreMetalOscuro', x - 0.2, y - 0.2, 0.0, x + 0.2, y + 0.2, 0.02, bisel=0.004)
    for dx in (-0.15, 0.15):
        for dy in (-0.15, 0.15):
            perno('baseAcero', (x + dx, y + dy, 0.02), diametro=0.03, largo=0.03)
    cilindro('torreMetalOscuro', (x, y, 0.02), 0.09, 6.0, lados=24, radioArriba=0.055)
    # Brazo hacia el edificio.
    hacia = Vector((-x, -y, 0)).normalized()
    p0 = Vector((x, y, 5.8))
    p1 = p0 + hacia * 0.9 + Vector((0, 0, 0.15))
    tubo('torreMetalOscuro', [p0, p0 + hacia * 0.4 + Vector((0, 0, 0.12)), p1], 0.035, lados=12)
    giro = math.atan2(hacia.y, hacia.x)
    caja('torreMetalOscuro', p1 + hacia * 0.3, (0.7, 0.28, 0.08), bisel=0.02, giro=giro)
    caja('torreLuminaria', p1 + hacia * 0.3 - Vector((0, 0, 0.041)), (0.56, 0.2, 0.004), giro=giro)
    luz(p1 + hacia * 0.3 - Vector((0, 0, 0.1)), (1.0, 0.92, 0.8), 16.0, 'foco')
    colision((x, y, 3.0), (0.1, 0.1, 3.0))


# Zócalo -----------------------------------------------------------------------------------

def zocalo():
    with zona('zocalo'):
        Z = M.ZOCALO_LADO / 2
        s = M.SUELO_VESTIBULO
        # Cuerpo de granito chapado (piezas de 1,2 x 0,6), con un zócalo de
        # 15 cm de granito liso abajo.
        cajaEntre('torreChapado', -Z, -Z, 0.15, Z, Z, s - 0.1, bisel=0.02)
        anilloCuadrado('torreGranito', Z + 0.02, Z - 0.5, 0.0, 0.15, chaflan=0.02, segmentos=2)
        # Terraza alrededor del vestíbulo: albardilla de granito que vuela 5 cm.
        anilloCuadrado('torreGranito', Z + 0.05, M.VESTIBULO_LADO / 2 - 0.02, s - 0.1, s, chaflan=0.02, segmentos=2)
        colision((0, 0, s / 2), (Z, Z, s / 2))
        # Barandilla de vidrio en el borde de la terraza (menos en la escalinata).
        barandillaTerraza(Z - 0.25, s)
    with zona('fachada'):
        # Cornisa sobre el vestíbulo, segundo cuerpo con banda de cristal y
        # cornisa de aluminio bajo el fuste.
        z0 = s + M.ALTO_VESTIBULO
        cajaEntre('torreChapado', -33, -33, z0, 33, 33, z0 + 1.4, bisel=0.02)
        anilloCuadrado('salaAluminio', 33.08, 32.6, z0 + 1.4, z0 + 1.5, chaflan=0.03)
        colision((0, 0, z0 + 0.75), (33, 33, 0.75))
        # Cubierta del vestíbulo (anillo entre 33 y 27 m): losas.
        anilloCuadrado('torreLosa', 32.6, 27.0, z0 + 1.38, z0 + 1.46)
        cuerpo2(z0 + 1.4)


def barandillaTerraza(d, z):
    """Antepecho de vidrio de 1,1 m con pasamanos de acero y canal de base."""
    for s in range(4):
        tramos = [(-d, d)]
        if s == 0:
            tramos = [(-d, -9.6), (9.6, d)]
        for t0, t1 in tramos:
            a, b = min(t0, t1), max(t0, t1)
            n = max(1, round((b - a) / 1.5))
            paso = (b - a) / n
            # Canal de aluminio y pasamanos redondo.
            travesanoCara('salaAluminio', s, d, a, b, z, seccionRect(0.0, 0.12, -0.06, 0.06))
            p0 = puntoCara(s, d, a, 0, z + 1.1)
            p1 = puntoCara(s, d, b, 0, z + 1.1)
            barra('salaAluminio', p0, p1, 0.025, lados=16)
            for k in range(n):
                t = a + paso * (k + 0.5)
                cajaCara('torreVidrio', s, d, t, 0, z + 0.1 + 0.48, paso - 0.02, 0.012, 0.96)
            for k in range(n + 1):
                t = a + paso * k
                # Pinza del vidrio bajo el pasamanos.
                cajaCara('salaAluminio', s, d, t, 0, z + 1.06, 0.05, 0.03, 0.05, bisel=0.005)
            c = (p0 + p1) / 2
            n0, tg = marco(s)
            medio = tg * ((b - a) / 2) + n0 * 0.06
            colision((c.x, c.y, z + 0.55), (abs(medio.x) + 0.03, abs(medio.y) + 0.03, 0.55))


def cuerpo2(z0):
    """Segundo cuerpo de 54 m: granito chapado con una banda de muro
    cortina de 3,6 m en las cuatro caras."""
    d = 27.0
    z1 = z0 + 6.0
    cajaEntre('torreChapado', -d, -d, z0, d, d, z0 + 1.2, bisel=0.02)
    cajaEntre('torreChapado', -d, -d, z0 + 4.8, d, d, z1, bisel=0.02)
    # Dentro de la banda: forjado, techo y núcleo para que no se vea vacío.
    cajaEntre('baseHormigon', -d + 0.3, -d + 0.3, z0 + 1.0, d - 0.3, d - 0.3, z0 + 1.2)
    cajaEntre('torreYeso', -d + 0.3, -d + 0.3, z0 + 4.5, d - 0.3, d - 0.3, z0 + 4.8)
    muroCortina(d - 0.15, z0 + 1.2, z0 + 4.8, [z0 + 1.2], visionDesde=0.0, pisosInterior=False)
    anilloCuadrado('salaAluminio', 28.0, 26.0, z1, z1 + 1.0, chaflan=0.05)
    colision((0, 0, (z0 + z1 + 1.0) / 2), (28.0, 28.0, (z1 + 1.0 - z0) / 2))
    # Cubierta del segundo cuerpo (entre 28 y el fuste).
    anilloCuadrado('torreLosa', 27.9, 17.2, z1 + 0.98, z1 + 1.04)


# Entrada ----------------------------------------------------------------------------------

CARA_SUR = -M.VESTIBULO_LADO / 2  # plano del vidrio del vestíbulo
ESCALON = 0.25
HUELLA = 0.4
PELDANOS = 8


def escalinata():
    with zona('zocalo'):
        frente = -M.ZOCALO_LADO / 2  # -34
        for k in range(PELDANOS):
            alto = ESCALON * (k + 1)
            y0 = frente - HUELLA * (PELDANOS - k)
            cajaEntre('torreGranito', -9, y0, alto - ESCALON - 0.02 if k else 0.0, 9, frente, alto, bisel=0.008, segmentos=2)
            # Banda antideslizante de goma en el canto, 3 mm por encima.
            cajaEntre('salaGoma', -8.9, y0 + 0.03, alto, 8.9, y0 + 0.08, alto + 0.003)
            colisionCaja(-9, y0, 0, 9, frente, alto)
        # Zancas de granito a los lados, con la cara de arriba en pendiente.
        y0 = frente - HUELLA * PELDANOS
        for x in (-9.6, 9.0):
            anillos = []
            for xx in (x, x + 0.6):
                anillos.append([(xx, y0 - 0.05, 0.0), (xx, frente, 0.0), (xx, frente, M.SUELO_VESTIBULO + 0.95), (xx, y0 - 0.05, 0.95)])
            solido('torreGranito', anillos)
            colisionCaja(x, y0, 0, x + 0.6, frente, M.SUELO_VESTIBULO + 0.95)
        # Pasamanos de acero: en las zancas y dos intermedios.
        for x in (-9.3, -3.0, 3.0, 9.3):
            sobre = 0.95 if abs(x) > 9 else 0.0
            pts = []
            for k in range(PELDANOS + 1):
                y = y0 + HUELLA * k
                pts.append((x, y, ESCALON * k + sobre + 0.9))
            p0 = Vector((x, y0 - 0.3, sobre + 0.9))
            p1 = Vector((x, frente + 0.3, M.SUELO_VESTIBULO + sobre + 0.9))
            tubo('salaAluminio', [p0, Vector(pts[0]), Vector(pts[-1]), p1], 0.024, lados=16, suave=False)
            for k in range(0, PELDANOS + 1, 2):
                y = y0 + HUELLA * k + 0.2
                zb = ESCALON * (k + 1) + sobre if k < PELDANOS else M.SUELO_VESTIBULO + sobre
                barra('salaAluminio', (x, y, zb), (x, y, zb + 0.9 + 0.05), 0.02, lados=12)
                cilindro('salaAluminio', (x, y, zb), 0.045, 0.012, lados=16)
                if sobre == 0.0:
                    colision((x, y, zb + 0.45), (0.03, 0.03, 0.45))


def marquesina():
    """Marquesina de 20 x 7 m volada desde la fachada: losa revestida de
    aluminio, faldón, plafones con focos, dos pilares y tirantes."""
    with zona('zocalo'):
        z = M.SUELO_VESTIBULO + 4.4
        y0 = CARA_SUR - 7.0
        y1 = CARA_SUR - 0.07
        cajaEntre('salaAluminio', -10, y0, z, 10, y1, z + 0.5, bisel=0.03)
        # Plafones del techo: bandejas de 1,2 m con junta.
        for k in range(16):
            x = -9.6 + k * 1.2 + 0.6
            for j in range(5):
                y = y0 + 0.4 + j * 1.3 + 0.65
                if y > CARA_SUR - 0.2:
                    continue
                cajaEntre('salaAluminio', x - 0.58, y - 0.63, z - 0.01, x + 0.58, y + 0.63, z, bisel=0.002, segmentos=1)
        for k in range(6):
            x = -7.5 + k * 3.0
            y = CARA_SUR - 3.6
            cilindro('salaAluminio', (x, y, z - 0.03), 0.11, 0.03, lados=24)
            cilindro('torreLuminaria', (x, y, z - 0.032), 0.08, 0.003, lados=24)
            luz((x, y, z - 0.2), (1.0, 0.93, 0.82), 9.0, 'foco')
        colisionCaja(-10, y0, z, 10, y1, z + 0.5)
        # Pilares delante, sobre la plaza, con placa y 6 pernos.
        for x in (-9.6, 9.6):
            y = y0 + 0.5
            cilindro('salaAluminio', (x, y, 0.0), 0.18, z, lados=32)
            cajaEntre('torreMetalOscuro', x - 0.3, y - 0.3, 0.0, x + 0.3, y + 0.3, 0.03, bisel=0.005)
            for k in range(6):
                a = 2 * math.pi * k / 6
                perno('baseAcero', (x + 0.24 * math.cos(a), y + 0.24 * math.sin(a), 0.03), diametro=0.03, largo=0.03)
            colision((x, y, z / 2), (0.18, 0.18, z / 2))
        # Tirantes desde la fachada hasta el canto.
        for x in (-6.0, 6.0):
            barra('baseAcero', (x, -33.05, z + 2.3), (x, y0 + 0.4, z + 0.5), 0.022, lados=12)
            cajaEntre('baseAcero', x - 0.08, -33.03, z + 2.2, x + 0.08, -33.0, z + 2.4, bisel=0.005)


def puertas():
    """Puertas automáticas de 2 hojas de 2,4 m (contrato): marco, cajón del
    motor con su sensor, fijos laterales por dentro y las hojas sueltas."""
    s = M.SUELO_VESTIBULO
    h = M.PUERTA_ALTO
    hoja = M.PUERTA_HOJA
    y = CARA_SUR + 0.05
    with zona('zocalo'):
        # Marco perimetral y cajón del motor (de 4,9 m a cada lado).
        for x in (-4.95, 4.95):
            cajaEntre('salaAluminio', x - 0.05, y - 0.08, s, x + 0.05, y + 0.25, s + h + 0.5, bisel=0.004)
        cajaEntre('salaAluminio', -5.0, y - 0.1, s + h, 5.0, y + 0.3, s + h + 0.5, bisel=0.01)
        cajaEntre('torreMetalOscuro', -0.15, y - 0.13, s + h + 0.1, 0.15, y - 0.1, s + h + 0.2, bisel=0.005)
        cajaEntre('torreLedRojo', -0.1, y - 0.134, s + h + 0.14, -0.08, y - 0.13, s + h + 0.16)
        # Fijos por dentro donde se recogen las hojas.
        for signo in (-1, 1):
            x0 = signo * hoja
            x1 = signo * (2 * hoja + 0.1)
            a, b = min(x0, x1), max(x0, x1)
            cajaEntre('torreVidrio', a, y + 0.12, s + 0.05, b, y + 0.145, s + h - 0.02)
            cajaEntre('salaAluminio', a, y + 0.1, s, b, y + 0.17, s + 0.08)
            colisionCaja(a, y + 0.1, s, b, y + 0.17, s + h)
        # Felpudo empotrado y carril.
        cajaEntre('torreRejilla', -4.8, y - 1.6, s - 0.03, 4.8, y - 0.1, s + 0.004)
        cajaEntre('torreRejilla', -4.8, y + 0.4, s - 0.03, 4.8, y + 2.4, s + 0.004)
    for nombre, signo, recorrido in (('puertaIzq', -1, -hoja), ('puertaDer', 1, hoja)):
        cx = signo * hoja / 2
        origen = (cx, y, s)
        with suelta(nombre, origen):
            cajaEntre('torreVidrio', cx - hoja / 2 + 0.04, y - 0.006, s + 0.06, cx + hoja / 2 - 0.04, y + 0.006, s + h - 0.12)
            # Perfil de la hoja: montantes, zócalo y cabezal.
            for x in (cx - hoja / 2 + 0.025, cx + hoja / 2 - 0.025):
                cajaEntre('salaAluminio', x - 0.025, y - 0.022, s + 0.01, x + 0.025, y + 0.022, s + h - 0.08, bisel=0.003)
            cajaEntre('salaAluminio', cx - hoja / 2, y - 0.025, s + 0.01, cx + hoja / 2, y + 0.025, s + 0.1, bisel=0.003)
            cajaEntre('salaAluminio', cx - hoja / 2, y - 0.025, s + h - 0.14, cx + hoja / 2, y + 0.025, s + h - 0.06, bisel=0.003)
            # Tirador vertical de emergencia.
            xt = cx - signo * (hoja / 2 - 0.15)
            barra('salaAluminio', (xt, y - 0.07, s + 0.9), (xt, y - 0.07, s + 1.5), 0.016, lados=12)
            for zt in (s + 0.95, s + 1.45):
                barra('salaAluminio', (xt, y - 0.022, zt), (xt, y - 0.07, zt), 0.01, lados=8)
        E.datos['puertas'].append({'nombre': nombre, 'eje': 'x', 'recorrido': recorrido})
        E.datos['colisionesPuertas'][nombre] = (round(cx, 3), round(y, 3), round(s + h / 2, 3), hoja / 2, 0.03, h / 2)
    E.datos['entrada'] = (0.0, round(CARA_SUR - 1.2, 3), s)
    E.datos['camaraEntrada'] = (7.0, -52.0, 5.5)


# Muro cortina -----------------------------------------------------------------------------

def posicionesModulo(d):
    """Ejes de los montantes de una cara a `d` m del eje (de esquina a esquina)."""
    lado = 2 * d
    n = M.modulosCara(lado)
    w = M.anchoModulo(lado)
    t0 = -(d - M.ESQUINA)
    return [t0 + k * w for k in range(n + 1)], w


def _menosHueco(a, b, hueco):
    if hueco is None:
        return [(a, b)]
    h0, h1 = hueco
    tramos = []
    if h0 > a:
        tramos.append((a, min(h0, b)))
    if h1 < b:
        tramos.append((max(h1, a), b))
    return tramos


def muroCortina(d, z0, z1, pisos, antepecho=True, banda=True, travesanos=(), hueco=None, fondo=M.CUERPO_FONDO,
                parapeto=0.0, visionDesde=None, pisosInterior=False, centro=(0, 0)):
    """Muro cortina de las 4 caras a `d` m del eje (plano de fuera del
    vidrio), de z0 a z1 (+ `parapeto` m de antepecho encima).

    pisos: niveles de forjado (banda de aluminio en cada uno si `banda`).
    antepecho: panel opaco y travesaño de antepecho en cada piso.
    travesanos: travesaños de más (z).
    hueco: (cara, t0, t1, zArriba) sin vidrio ni montantes (la puerta).
    """
    ts, w = posicionesModulo(d)
    tExt = d - M.ESQUINA + M.TAPA_SALE + 0.01
    tapa = seccionTapa(M.TAPA_VISTA, M.TAPA_SALE)
    tapaH = seccionTapa(M.TRAVESANO_VISTA, M.TRAVESANO_SALE)
    juntaV = seccionRect(-M.JUNTA / 2, M.JUNTA / 2, -0.003, 0.004)
    juntaH = seccionRect(-M.JUNTA / 2, M.JUNTA / 2, -0.003, 0.0025)
    cuerpo = seccionRect(-M.CUERPO_ANCHO / 2, M.CUERPO_ANCHO / 2, -0.025 - fondo, -0.025)
    medio = M.FORJADO_ALTO / 2 if banda else 0.0
    arriba = z1 + parapeto
    niveles = list(pisos) + [z1]
    # Postes de esquina con su bisel real.
    c = M.ESQUINA / 2
    for sx in (-1, 1):
        for sy in (-1, 1):
            p = (centro[0] + sx * (d + M.TAPA_SALE - c), centro[1] + sy * (d + M.TAPA_SALE - c), (z0 + arriba) / 2)
            caja('salaAluminio', p, (M.ESQUINA, M.ESQUINA, arriba - z0), bisel=M.ESQUINA_BISEL, segmentos=3)
    # Bandas de forjado: un marco que da la vuelta a las esquinas.
    if banda:
        for f in niveles:
            anilloCuadrado('salaAluminio', d + M.FORJADO_SALE, d - 0.03, f - medio, f + medio, chaflan=0.04, segmentos=3, centro=centro)
    for s in range(4):
        enHueco = hueco is not None and hueco[0] == s
        # Montantes: tapa, juntas y cuerpo por dentro.
        for k in range(1, len(ts) - 1):
            t = ts[k]
            za = z0
            if enHueco and hueco[1] - 0.05 <= t <= hueco[2] + 0.05:
                za = hueco[3]
            montanteCara('salaAluminio', s, d, t, za, arriba, tapa, centro)
            for lado in (-1, 1):
                montanteCara('salaGoma', s, d, t + lado * (M.TAPA_VISTA / 2 + M.JUNTA / 2), za, arriba, juntaV, centro)
            montanteCara('salaAluminio', s, d, t, za, arriba, cuerpo, centro)
        # Paneles de cada piso.
        for i, f in enumerate(niveles[:-1]):
            siguiente = niveles[i + 1]
            zv0 = f + medio
            if antepecho:
                za = f + medio + M.ANTEPECHO_ALTO
                cajaCara('torreAntepecho', s, d, 0, -0.0125, (zv0 + za) / 2, 2 * tExt, 0.025, za - zv0, centro=centro)
                travesanoCara('salaAluminio', s, d, -tExt, tExt, za, tapaH, centro)
                for lado in (-1, 1):
                    travesanoCara('salaGoma', s, d, -tExt, tExt, za + lado * (M.TRAVESANO_VISTA / 2 + M.JUNTA / 2), juntaH, centro)
                zv0 = za
            if visionDesde is not None:
                zv0 = f + visionDesde
            zv1 = siguiente - medio
            huecoT = (hueco[1], hueco[2]) if enHueco and zv0 < hueco[3] else None
            for a, b in _menosHueco(-tExt, tExt, huecoT):
                cajaCara('torreVidrio', s, d, (a + b) / 2, -0.0125, (zv0 + zv1) / 2, b - a, 0.025, zv1 - zv0, centro=centro)
            if huecoT is not None:
                cajaCara('torreVidrio', s, d, (hueco[1] + hueco[2]) / 2, -0.0125, (hueco[3] + zv1) / 2, hueco[2] - hueco[1], 0.025, zv1 - hueco[3], centro=centro)
        # Travesaños de más.
        for zt in travesanos:
            huecoT = (hueco[1], hueco[2]) if enHueco and zt < hueco[3] else None
            for a, b in _menosHueco(-tExt, tExt, huecoT):
                travesanoCara('salaAluminio', s, d, a, b, zt, tapaH, centro)
                for lado in (-1, 1):
                    travesanoCara('salaGoma', s, d, a, b, zt + lado * (M.TRAVESANO_VISTA / 2 + M.JUNTA / 2), juntaH, centro)
        # Parapeto: antepecho opaco por encima del último forjado.
        if parapeto > 0:
            cajaCara('torreAntepecho', s, d, 0, -0.0125, (z1 + medio + arriba) / 2, 2 * tExt, 0.025, arriba - z1 - medio, centro=centro)
    return ts, w


# Fuste ------------------------------------------------------------------------------------

def fuste():
    azar = random.Random(20261128)
    with zona('fachada'):
        for i, (lado, p0, p1) in enumerate(M.TRAMOS):
            d = lado / 2
            z0 = M.zPiso(p0)
            z1 = M.zPiso(p1)
            ultimo = i == len(M.TRAMOS) - 1
            parapeto = 0.0 if ultimo else 1.2
            pisos = [M.zPiso(p) for p in range(p0, p1)]
            ts, w = muroCortina(d, z0, z1, pisos, parapeto=parapeto)
            interiorFuste(d, pisos, ts, w, azar)
            # Núcleo y pilares.
            cajaEntre('baseHormigon', -d * 0.36, -d * 0.36, z0, d * 0.36, d * 0.36, z1)
            for s in range(4):
                for k in range(2, len(ts) - 2, 4):
                    p = puntoCara(s, d, ts[k], -1.1, z0)
                    cilindro('baseHormigon', p, 0.35, z1 - z0, lados=20)
            colision((0, 0, (z0 + z1 + parapeto) / 2), (d + M.FORJADO_SALE, d + M.FORJADO_SALE, (z1 + parapeto - z0) / 2))
            if not ultimo:
                # Albardilla del parapeto y cubierta de la terraza del retranqueo.
                zp = z1 + parapeto
                anilloCuadrado('salaAluminio', d + 0.1, d - 0.32, zp, zp + 0.12, chaflan=0.05)
                dSig = M.TRAMOS[i + 1][0] / 2
                anilloCuadrado('torreLosa', d - 0.03, dSig + M.FORJADO_SALE + 0.01, z1 - 0.1, z1 + 0.1)
                terrazaRetranqueo(d, dSig, z1 + 0.1)


def interiorFuste(d, pisos, ts, w, azar):
    """Detrás del vidrio de cada piso: forjado, techo con luminarias y
    estores a distintas alturas (como en una torre de oficinas ocupada)."""
    medio = M.FORJADO_ALTO / 2
    for f in pisos:
        cajaEntre('baseHormigon', -d + 0.05, -d + 0.05, f - 0.15, d - 0.05, d - 0.05, f + 0.15)
        zt = f + M.ALTO_PISO - medio - 0.1
        cajaEntre('torreYeso', -d + 0.3, -d + 0.3, zt, d - 0.3, d - 0.3, zt + 0.03)
        visArriba = zt
        visAbajo = f + medio + M.ANTEPECHO_ALTO
        for s in range(4):
            # Cajón de los estores.
            cajaCara('salaAluminio', s, d, 0, -0.16, visArriba - 0.04, 2 * (d - 0.3), 0.08, 0.08, centro=(0, 0))
            for k in range(len(ts) - 1):
                tc = (ts[k] + ts[k + 1]) / 2
                r = azar.random()
                if r < 0.35:
                    continue
                largo = (visArriba - 0.08 - visAbajo) * (0.15 + 0.85 * azar.random())
                if r > 0.85:
                    largo = visArriba - 0.08 - visAbajo - 0.02
                zc = visArriba - 0.08 - largo / 2
                cajaCara('torreEstor', s, d, tc, -0.16, zc, w - 0.06, 0.006, largo, centro=(0, 0))
                cajaCara('salaAluminio', s, d, tc, -0.16, visArriba - 0.08 - largo - 0.012, w - 0.05, 0.02, 0.025, centro=(0, 0))
            # Luminarias lineales a 2,4 m del vidrio.
            for k in range(1, len(ts) - 1, 2):
                cajaCara('torreLuminaria', s, d, ts[k], -2.4, zt - 0.01, 1.2, 0.18, 0.02, centro=(0, 0))


def terrazaRetranqueo(d, dSig, z):
    """En la terraza de cada retranqueo: rejillas de desagüe y unas
    unidades de ventilación con su caja eléctrica."""
    for s in range(4):
        for t in (-d * 0.5, d * 0.5):
            p = puntoCara(s, (d + dSig) / 2, t, 0, z)
            cajaEntre('torreRejilla', p.x - 0.3, p.y - 0.3, z - 0.02, p.x + 0.3, p.y + 0.3, z + 0.006)
        p = puntoCara(s, (d + dSig) / 2 + 0.1, 0, 0, z)
        unidadVentilacion(p, giro=math.atan2(p.y, p.x))


def unidadVentilacion(p, giro=0.0):
    """Extractor de cubierta tipo seta: base, cuello, sombrerete y rejilla."""
    p = Vector(p)
    cajaEntre('baseHormigon', p.x - 0.5, p.y - 0.5, p.z, p.x + 0.5, p.y + 0.5, p.z + 0.12, bisel=0.01)
    cajaEntre('baseAcero', p.x - 0.4, p.y - 0.4, p.z + 0.12, p.x + 0.4, p.y + 0.4, p.z + 0.5, bisel=0.01)
    cilindro('baseAcero', p + Vector((0, 0, 0.5)), 0.32, 0.25, lados=32)
    cilindro('torreRejilla', p + Vector((0, 0, 0.75)), 0.3, 0.2, lados=32)
    cilindro('baseAcero', p + Vector((0, 0, 0.95)), 0.48, 0.12, lados=32, radioArriba=0.12)
    for k in range(4):
        a = giro + math.pi / 4 + k * math.pi / 2
        perno('baseAcero', p + Vector((0.33 * math.cos(a), 0.33 * math.sin(a), 0.5)), diametro=0.016, largo=0.012)


# Corona -----------------------------------------------------------------------------------

CORONA_ALTO = 6.0


def corona():
    lado, _, p1 = M.TRAMOS[-1]
    d = lado / 2
    z0 = M.zPiso(p1)
    zc0 = z0 + M.FORJADO_ALTO / 2
    zc1 = z0 + CORONA_ALTO
    dc = d + 0.45
    with zona('azotea'):
        anilloCuadrado('torreMetalOscuro', dc, d - 0.1, zc0, zc1, chaflan=0.05)
        # Casetes de la corona (el color del país): 2 filas por cara, junta de 20 mm.
        ts, w = posicionesModulo(dc)
        alto = (zc1 - zc0 - 0.04) / 2
        for s in range(4):
            for k in range(len(ts) - 1):
                tc = (ts[k] + ts[k + 1]) / 2
                for fila in range(2):
                    zf = zc0 + 0.02 + alto * (fila + 0.5)
                    cajaCara('torreCorona', s, dc, tc, 0.022, zf, w - 0.02, 0.04, alto - 0.02, bisel=0.008, segmentos=2)
        for sx in (-1, 1):
            for sy in (-1, 1):
                caja('torreCorona', (sx * (dc - M.ESQUINA / 2 + 0.04), sy * (dc - M.ESQUINA / 2 + 0.04), (zc0 + zc1) / 2), (M.ESQUINA + 0.02, M.ESQUINA + 0.02, zc1 - zc0), bisel=0.03, segmentos=3)
        anilloCuadrado('salaAluminio', dc + 0.1, d - 0.2, zc1, zc1 + 0.22, chaflan=0.06)
        # Estructura de acero por dentro: postes y tornapuntas.
        for s in range(4):
            for t in ts[1:-1:2]:
                p = puntoCara(s, d - 0.25, t, 0, 0)
                cajaEntre('baseAcero', p.x - 0.08, p.y - 0.08, z0 + 0.3, p.x + 0.08, p.y + 0.08, zc1 - 0.05)
                q = puntoCara(s, d - 1.6, t, 0, z0 + 0.3)
                barra('baseAcero', q, Vector((p.x, p.y, z0 + 3.5)), 0.04, lados=8)
                cajaEntre('baseAcero', q.x - 0.12, q.y - 0.12, z0 + 0.3, q.x + 0.12, q.y + 0.12, z0 + 0.32)
        # Cubierta.
        cajaEntre('torreLosa', -d + 0.1, -d + 0.1, z0, d - 0.1, d - 0.1, z0 + 0.3)
        colision((0, 0, z0 + 0.15), (d, d, 0.15))
        for s in range(4):
            n, t = marco(s)
            c = n * (dc - 0.2)
            medio = t * dc + n * 0.25
            colision((c.x, c.y, (zc0 + zc1) / 2), (abs(medio.x), abs(medio.y), (zc1 - zc0) / 2))
        # Pararrayos en las 4 esquinas y cable de bajada por la albardilla.
        for sx in (-1, 1):
            for sy in (-1, 1):
                p = Vector((sx * (dc - 0.15), sy * (dc - 0.15), zc1 + 0.22))
                cajaEntre('baseAcero', p.x - 0.06, p.y - 0.06, p.z, p.x + 0.06, p.y + 0.06, p.z + 0.03, bisel=0.004)
                barra('baseAcero', p, p + Vector((0, 0, 1.6)), 0.009, lados=10)
                cilindro('baseAcero', p + Vector((0, 0, 1.6)), 0.009, 0.05, lados=10, radioArriba=0.001)
        esquinas = [(dc - 0.15, -(dc - 0.15)), (dc - 0.15, dc - 0.15), (-(dc - 0.15), dc - 0.15), (-(dc - 0.15), -(dc - 0.15))]
        for a, b in zip(esquinas, esquinas[1:] + esquinas[:1]):
            barra('baseAcero', (a[0], a[1], zc1 + 0.226), (b[0], b[1], zc1 + 0.226), 0.004, lados=6)
    return z0 + 0.3


# Detalles comunes -------------------------------------------------------------------------

SENAL = {'salida': 0, 'extintor': 1, 'sala': 2, 'ascensores': 3, 'electrico': 4, 'cubierta': 5, 'recepcion': 6, 'personal': 7}


def cartel(nombre, centro, mira, ancho=0.4):
    """Cartel del atlas torreSenales (2 x 4, cada uno 2:1) en una placa de
    aluminio de 3 mm; `mira` es hacia dónde da la cara (horizontal)."""
    k = SENAL[nombre]
    col = k % 2
    fila = k // 2
    u0, u1 = col / 2, (col + 1) / 2
    v0, v1 = 1 - (fila + 1) / 4, 1 - fila / 4
    m = Vector((mira[0], mira[1], 0)).normalized()
    derecha = Vector((0, 0, 1)).cross(m)
    arriba = Vector((0, 0, 1))
    c = Vector(centro)
    alto = ancho / 2
    caja('salaAluminio', c - m * 0.0015, (ancho + 0.01, 0.003, alto + 0.01) if abs(m.y) > 0.5 else (0.003, ancho + 0.01, alto + 0.01))
    f = c + m * 0.0012
    esquinas = (f - derecha * ancho / 2 - arriba * alto / 2, f + derecha * ancho / 2 - arriba * alto / 2,
                f + derecha * ancho / 2 + arriba * alto / 2, f - derecha * ancho / 2 + arriba * alto / 2)
    quad('torreSenales', esquinas, ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))


def extintor(p, mira):
    """Extintor de 6 kg: cuerpo rojo, válvula, manguera, soporte y cartel."""
    p = Vector(p)
    m = Vector((mira[0], mira[1], 0)).normalized()
    c = p + m * 0.1
    # Soporte de pared.
    caja('baseAcero', p + m * 0.01 + Vector((0, 0, 0.9)), (0.08, 0.08, 0.1))
    cilindro('torreRojo', c + Vector((0, 0, 0.42)), 0.08, 0.46, lados=24)
    revolucion('torreRojo', [(0.0, 0.0), (0.08, 0.0), (0.075, 0.03), (0.05, 0.05), (0.02, 0.06), (0.0, 0.06)], c + Vector((0, 0, 0.88)))
    cilindro('torreMetalOscuro', c + Vector((0, 0, 0.42)), 0.081, 0.02, lados=24)
    cilindro('salaAluminio', c + Vector((0, 0, 0.94)), 0.018, 0.05, lados=12)
    caja('salaAluminio', c + Vector((0, 0, 1.0)) + m * 0.03, (0.03, 0.03, 0.03))
    lado = Vector((0, 0, 1)).cross(m)
    tubo('salaGoma', [c + Vector((0, 0, 0.98)) + m * 0.04, c + m * 0.12 + lado * 0.07 + Vector((0, 0, 0.8)),
                      c + m * 0.1 + lado * 0.09 + Vector((0, 0, 0.55))], 0.009, lados=8)
    cartel('extintor', p + Vector((0, 0, 1.45)), mira, 0.3)


def cajaElectrica(p, mira, ancho=0.6, alto=0.8, fondo=0.25):
    """Armario eléctrico de pared: cuerpo, puerta con junta, bisagras,
    maneta, prensaestopas abajo y cartel de riesgo eléctrico."""
    p = Vector(p)
    m = Vector((mira[0], mira[1], 0)).normalized()
    lado = Vector((0, 0, 1)).cross(m)
    giro = math.atan2(m.y, m.x) - math.pi / 2
    c = p + m * (fondo / 2)
    caja('torrePintura', c, (ancho, fondo, alto), bisel=0.01, giro=giro)
    caja('torrePintura', c + m * (fondo / 2 + 0.012), (ancho - 0.03, 0.02, alto - 0.03), bisel=0.006, giro=giro)
    caja('salaGoma', c + m * (fondo / 2 + 0.001), (ancho - 0.012, 0.004, alto - 0.012), giro=giro)
    for dz in (-alto * 0.35, alto * 0.35):
        cilindro('salaAluminio', c + m * (fondo / 2 + 0.01) - lado * (ancho / 2 - 0.01) + Vector((0, 0, dz - 0.04)), 0.008, 0.08, lados=10)
    caja('torreMetalOscuro', c + m * (fondo / 2 + 0.03) + lado * (ancho / 2 - 0.06), (0.03, 0.03, 0.12), bisel=0.005, giro=giro)
    for k in range(3):
        cilindro('torreMetalOscuro', c + lado * ((k - 1) * 0.12) + Vector((0, 0, -alto / 2 - 0.04)), 0.018, 0.04, lados=12)
    cartel('electrico', c + m * (fondo / 2 + 0.023) + Vector((0, 0, alto * 0.25)), mira, 0.22)


def bandejaCables(p0, p1, ancho=0.4, alto=0.08, soporte=None, techo=None, colores=('salaGoma', 'torreCableAzul', 'torreCableNaranja')):
    """Bandeja de escalera con su mazo de cables. `soporte`: z del suelo
    (patas cada 1,5 m); `techo`: z del techo (varillas roscadas cada 1,5 m)."""
    p0 = Vector(p0)
    p1 = Vector(p1)
    d = p1 - p0
    largo = d.length
    if largo < 0.05:
        return
    u = d.normalized()
    n = Vector((-u.y, u.x, 0)).normalized()
    for lado in (-1, 1):
        prisma('baseAcero', [(-0.006, 0), (0.006, 0), (0.006, alto), (-0.006, alto)], p0 + n * (lado * ancho / 2), p1 + n * (lado * ancho / 2))
        prisma('baseAcero', [(-0.02, 0), (0.02, 0), (0.02, 0.006), (-0.02, 0.006)], p0 + n * (lado * (ancho / 2 - 0.02)), p1 + n * (lado * (ancho / 2 - 0.02)))
    k = 0.15
    while k < largo:
        c = p0 + u * k
        prisma('baseAcero', [(-0.012, 0.004), (0.012, 0.004), (0.012, 0.02), (-0.012, 0.02)], c - n * (ancho / 2), c + n * (ancho / 2))
        k += 0.3
    for i, material in enumerate(colores):
        off = (i - (len(colores) - 1) / 2) * (ancho / (len(colores) + 0.5))
        r = 0.035 if i == 0 else 0.028
        a = p0 + n * off + Vector((0, 0, 0.02 + r))
        b = p1 + n * off + Vector((0, 0, 0.02 + r))
        tubo(material, [a, a + u * (largo * 0.3) + Vector((0, 0, 0.004)), a + u * (largo * 0.7) - Vector((0, 0, 0.002)), b], r, lados=10, pasos=4)
    paso = 1.5
    k = 0.3
    while k < largo:
        c = p0 + u * k
        if soporte is not None:
            for lado in (-1, 1):
                q = c + n * (lado * (ancho / 2 + 0.03))
                cajaEntre('baseAcero', q.x - 0.02, q.y - 0.02, soporte, q.x + 0.02, q.y + 0.02, c.z)
            prisma('baseAcero', [(-0.02, -0.04), (0.02, -0.04), (0.02, 0.0), (-0.02, 0.0)], c - n * (ancho / 2 + 0.05), c + n * (ancho / 2 + 0.05))
            caja('salaGoma', (c.x, c.y, soporte + 0.01), (0.2, 0.2, 0.02) if abs(u.x) > 0.5 else (0.2, 0.2, 0.02))
        if techo is not None:
            prisma('baseAcero', [(-0.02, -0.04), (0.02, -0.04), (0.02, 0.0), (-0.02, 0.0)], c - n * (ancho / 2 + 0.08), c + n * (ancho / 2 + 0.08))
            for lado in (-1, 1):
                q = c + n * (lado * (ancho / 2 + 0.05))
                barra('baseAcero', (q.x, q.y, c.z - 0.04), (q.x, q.y, techo), 0.005, lados=6)
                cilindro('baseAcero', (q.x, q.y, c.z - 0.05), 0.009, 0.01, lados=6)
        k += paso


def barandilla(puntos, z, material='torreAmarillo', alto=1.1, cerrada=False, rodapie=True):
    """Barandilla tubular por la polilínea `puntos` (x, y) a la altura `z`:
    postes cada 1,5 m como mucho, pasamanos, barra intermedia y rodapié."""
    pts = [Vector((p[0], p[1], z)) for p in puntos]
    if cerrada:
        pts.append(pts[0])
    for a, b in zip(pts, pts[1:]):
        largo = (b - a).length
        n = max(1, math.ceil(largo / 1.5))
        for k in range(n + 1):
            q = a + (b - a) * (k / n)
            barra(material, q, q + Vector((0, 0, alto)), 0.022, lados=12)
            caja(material, q + Vector((0, 0, 0.004)), (0.1, 0.1, 0.008))
        barra(material, a + Vector((0, 0, alto)), b + Vector((0, 0, alto)), 0.024, lados=12)
        barra(material, a + Vector((0, 0, alto / 2)), b + Vector((0, 0, alto / 2)), 0.016, lados=10)
        if rodapie:
            u = (b - a).normalized()
            prisma(material, [(-0.003, 0.01), (0.003, 0.01), (0.003, 0.16), (-0.003, 0.16)], a + u * 0.03, b - u * 0.03)


def escaleraGato(x, y, z0, z1, mira, jaulaDesde=2.3, sobre=1.1, cortes=(), anclajes=True):
    """Escalera de gato: largueros, peldaños cada 30 cm, anclajes a la pared
    (`mira`: de la escalera hacia la pared) y jaula de aros desde
    `jaulaDesde` m, cortada en las plataformas de `cortes` (z)."""
    m = Vector((mira[0], mira[1], 0)).normalized()
    lado = Vector((0, 0, 1)).cross(m)
    base = Vector((x, y, z0))
    for s in (-1, 1):
        a = base + lado * (s * 0.22)
        barra('torreAmarillo', a, a + Vector((0, 0, z1 - z0 + sobre)), 0.025, lados=10)
        k = 0.4
        while anclajes and k < z1 - z0:
            q = a + Vector((0, 0, k))
            barra('torreAmarillo', q, q + m * 0.2, 0.018, lados=8)
            caja('torreAmarillo', q + m * 0.2, (0.08, 0.08, 0.1) if abs(m.x) > 0.5 else (0.08, 0.08, 0.1))
            k += 1.5
    k = 0.3
    while k < z1 - z0 + 0.1:
        q = base + Vector((0, 0, k))
        barra('torreAmarillo', q - lado * 0.22, q + lado * 0.22, 0.014, lados=8)
        k += 0.3
    # Jaula: aros de 0,74 m de diámetro cada 0,75 m y 5 varillas.
    centro = base - m * 0.37
    giro = math.atan2(-m.y, -m.x)
    libre = lambda z: all(not (zc - 0.15 < z < zc + 2.1) for zc in cortes)
    k = jaulaDesde
    while k < z1 - z0 + sobre:
        if libre(z0 + k):
            toro('torreAmarillo', centro + Vector((0, 0, k)), 0.37, 0.01, arco=math.pi * 1.25, inicio=giro - math.pi * 0.625, segmentos=20, lados=6)
        k += 0.75
    tramos = []
    za = z0 + jaulaDesde
    for zc in sorted(cortes):
        tramos.append((za, zc - 0.15))
        za = zc + 2.1
    tramos.append((za, z1 + sobre))
    for j in range(5):
        a = giro - math.pi / 2 + math.pi * j / 4
        for p, q in tramos:
            if q - p > 0.2:
                barra('torreAmarillo', centro + Vector((0.37 * math.cos(a), 0.37 * math.sin(a), p - z0)), centro + Vector((0.37 * math.cos(a), 0.37 * math.sin(a), q - z0)), 0.009, lados=6)


# Azotea -----------------------------------------------------------------------------------

CASETON = 3.5  # medio lado del cuarto de máquinas
CASETON_ALTO = 4.0


def azotea(zd):
    a = CASETON
    h = CASETON_ALTO
    with zona('azotea'):
        cajaEntre('baseHormigon', -a, -a, zd, a, a, zd + h, bisel=0.02)
        anilloCuadrado('salaAluminio', a + 0.06, a - 0.25, zd + h, zd + h + 0.35, chaflan=0.02)
        cajaEntre('salaGoma', -a + 0.25, -a + 0.25, zd + h - 0.1, a - 0.25, a - 0.25, zd + h + 0.05)
        colisionCaja(-a, -a, zd, a, a, zd + h + 0.35)
        # Puerta de acero al sur, con marco, bisagras, maneta y cartel.
        xp = 1.6
        cajaEntre('torrePintura', xp - 0.6, -a - 0.04, zd, xp + 0.6, -a + 0.01, zd + 2.25, bisel=0.01)
        cajaEntre('torrePintura', xp - 0.5, -a - 0.07, zd + 0.02, xp + 0.5, -a - 0.03, zd + 2.15, bisel=0.008)
        for zb in (zd + 0.3, zd + 1.1, zd + 1.9):
            cilindro('salaAluminio', (xp - 0.52, -a - 0.07, zb), 0.012, 0.12, lados=10)
        barra('salaAluminio', (xp + 0.38, -a - 0.07, zd + 1.05), (xp + 0.38, -a - 0.13, zd + 1.05), 0.01, lados=8)
        barra('salaAluminio', (xp + 0.38, -a - 0.13, zd + 1.05), (xp + 0.26, -a - 0.13, zd + 1.05), 0.012, lados=8)
        cartel('personal', (xp, -a - 0.071, zd + 1.6), (0, -1), 0.36)
        cartel('cubierta', (xp, -a - 0.002, zd + 2.55), (0, -1), 0.5)
        cajaElectrica((-1.4, -a, zd + 0.9), (0, -1))
        cajaElectrica((-0.5, -a, zd + 1.0), (0, -1), ancho=0.4, alto=0.5, fondo=0.18)
        extintor((xp + 1.1, -a, zd), (0, -1))
        # Rejilla de ventilación del cuarto al este: marco y lamas inclinadas.
        cajaEntre('torrePintura', a - 0.02, -1.0, zd + 0.8, a + 0.06, 1.0, zd + 2.2, bisel=0.006)
        cajaEntre('torreRanura', a + 0.0, -0.94, zd + 0.86, a + 0.065, 0.94, zd + 2.14)
        for k in range(14):
            z = zd + 0.9 + k * 0.095
            caja('torrePintura', (a + 0.07, 0, z), (0.07, 1.88, 0.01), giro=Matrix.Rotation(math.radians(35), 4, 'Y'))
        # Escalera de gato al oeste hasta el techo del cuarto.
        escaleraGato(-a - 0.2, 0.0, zd, zd + h + 0.05, (1, 0))
        # Barandilla del techo del cuarto (hueco en la escalera).
        r = a - 0.12
        barandilla([(-r, -0.45), (-r, -r), (r, -r), (r, r), (-r, r), (-r, 0.45)], zd + h + 0.35, alto=1.0)
        # Pasarela de rejilla de la puerta a la corona.
        cajaEntre('torreRejilla', xp - 0.5, -10.6, zd, xp + 0.5, -a - 0.1, zd + 0.04)
        cajaEntre('torreRejilla', -10.6, -0.5 - 5.0, zd, -a - 0.8, 0.5 - 5.0, zd + 0.04)
        # Enfriadoras a los lados.
        k = 1
        for sx in (-1, 1):
            k = enfriadora(sx * 7.45, 0.0, zd, k)
        tuberias(zd)
        conductos(zd)
        bandejaCables((-a - 0.4, -a - 0.4, zd + 0.35), (-6.0, -a - 0.4, zd + 0.35), soporte=zd)
        bandejaCables((a + 0.4, -a - 0.4, zd + 0.35), (6.0, -a - 0.4, zd + 0.35), soporte=zd)
        bandejaCables((-a - 0.4, -a - 0.4, zd + 0.35), (-a - 0.4, -9.5, zd + 0.35), soporte=zd)
        bandejaCables((1.2, a + 0.4, zd + 0.35), (1.2, 9.6, zd + 0.35), ancho=0.3, soporte=zd)
    return zd + h + 0.05


def enfriadora(cx, cy, z, indice):
    """Enfriadora de condensación por aire (2,3 x 7 x 2,45 m): bancada sobre
    gomas, cuerpo de compresores con paneles, baterías en V con rejilla a los
    lados, cuadro eléctrico y 8 ventiladores de 0,9 m arriba (las aspas,
    sueltas: `giroVentiladorN`)."""
    an, la, al = 2.3, 7.0, 2.45
    x0, x1 = cx - an / 2, cx + an / 2
    y0, y1 = cy - la / 2, cy + la / 2
    # Bancada.
    for x in (x0 + 0.25, x1 - 0.25):
        cajaEntre('baseHormigon', x - 0.2, y0 + 0.1, z, x + 0.2, y1 - 0.1, z + 0.15, bisel=0.01)
        for y in (y0 + 0.5, cy, y1 - 0.5):
            cajaEntre('salaGoma', x - 0.12, y - 0.12, z + 0.15, x + 0.12, y + 0.12, z + 0.2)
        cajaEntre('baseAcero', x - 0.1, y0, z + 0.2, x + 0.1, y1, z + 0.4, bisel=0.004)
    zb = z + 0.4
    # Cuerpo de compresores: paneles con junta de 1 cm.
    cajaEntre('torreMetalOscuro', x0 + 0.02, y0 + 0.02, zb, x1 - 0.02, y1 - 0.02, zb + 1.0)
    paneles = 4
    for k in range(paneles):
        ya = y0 + la * k / paneles + 0.005
        yb = y0 + la * (k + 1) / paneles - 0.005
        for x, sx in ((x0, -1), (x1, 1)):
            cajaEntre('torrePintura', x - 0.0 if sx < 0 else x - 0.03, ya, zb + 0.005, x + 0.03 if sx < 0 else x, yb, zb + 0.995, bisel=0.006)
            # Maneta de cada panel.
            caja('torreMetalOscuro', (x + sx * 0.012, (ya + yb) / 2, zb + 0.6), (0.03, 0.12, 0.03), bisel=0.005)
    for y, sy in ((y0, -1), (y1, 1)):
        cajaEntre('torrePintura', x0, y - 0.0 if sy < 0 else y - 0.03, zb + 0.005, x1, y + 0.03 if sy < 0 else y, zb + 0.995, bisel=0.006)
    # Cuadro eléctrico en el extremo sur.
    cajaElectrica((cx, y0 - 0.03, zb + 0.5), (0, -1), ancho=1.2, alto=0.8, fondo=0.3)
    # Baterías: bastidor, rejilla y montantes en los costados largos.
    zc0 = zb + 1.0
    zc1 = z + al - 0.1
    cajaEntre('torrePintura', x0 + 0.03, y0 + 0.03, zc0, x1 - 0.03, y1 - 0.03, zc0 + 0.05)
    for x, sx in ((x0, -1), (x1, 1)):
        cajaEntre('torreRejilla', x + sx * 0.0 - 0.01 if sx < 0 else x - 0.04, y0 + 0.08, zc0 + 0.05, x + 0.04 if sx < 0 else x + 0.01, y1 - 0.08, zc1)
        for k in range(5):
            y = y0 + 0.04 + (la - 0.08) * k / 4
            cajaEntre('torrePintura', x - 0.02 if sx < 0 else x - 0.05, y - 0.04, zc0, x + 0.05 if sx < 0 else x + 0.02, y + 0.04, zc1 + 0.1, bisel=0.005)
        for k in range(1, 12):
            zz = zc0 + 0.05 + (zc1 - zc0 - 0.05) * k / 12
            prisma('torrePintura', [(-0.004, -0.02), (0.004, -0.02), (0.004, 0.02), (-0.004, 0.02)], (x + sx * 0.025, y0 + 0.08, zz), (x + sx * 0.025, y1 - 0.08, zz), arriba=(sx, 0, 0))
    # Testeros de chapa.
    for y, sy in ((y0, -1), (y1, 1)):
        cajaEntre('torrePintura', x0, y - 0.0 if sy < 0 else y - 0.03, zc0, x1, y + 0.03 if sy < 0 else y, zc1 + 0.1, bisel=0.006)
    # Tapa de arriba con 2 filas de 4 ventiladores.
    zt = zc1 + 0.1
    cajaEntre('torrePintura', x0, y0, zt - 0.06, x1, y1, zt, bisel=0.01)
    for fila in (-1, 1):
        for k in range(4):
            fx = cx + fila * 0.575
            fy = y0 + 0.875 + k * 1.75
            ventilador(fx, fy, zt, indice)
            indice += 1
    colisionCaja(x0, y0, z, x1, y1, zt + 0.3)
    return indice


def ventilador(x, y, z, indice):
    """Ventilador axial de 0,9 m: virola, rejilla de aros y radios, motor
    y las 5 aspas con su buje (sueltas, giran en z)."""
    c = Vector((x, y, z))
    # Virola: aro de chapa con borde.
    anillos = []
    for r, zz in ((0.46, -0.02), (0.5, -0.02), (0.5, 0.26), (0.53, 0.29), (0.46, 0.29)):
        anillos.append([c + Vector((r * math.cos(2 * math.pi * k / 48), r * math.sin(2 * math.pi * k / 48), zz)) for k in range(48)])
    anillos.append(anillos[0])
    solido('torrePintura', anillos, cerrar=False)
    # Rejilla: 6 aros y 8 radios de varilla, el motor colgado en el centro.
    zr = z + 0.3
    for k in range(6):
        toro('baseAcero', (x, y, zr), 0.08 + k * 0.075, 0.0035, segmentos=40, lados=5)
    for k in range(8):
        a = 2 * math.pi * k / 8
        barra('baseAcero', (x + 0.06 * math.cos(a), y + 0.06 * math.sin(a), zr), (x + 0.5 * math.cos(a), y + 0.5 * math.sin(a), zr), 0.004, lados=5)
    cilindro('torreMetalOscuro', (x, y, z + 0.14), 0.09, 0.15, lados=24)
    cilindro('torreMetalOscuro', (x, y, z + 0.29), 0.06, 0.01, lados=24)
    nombre = 'giroVentilador%d' % indice
    with suelta(nombre, (x, y, z + 0.1)):
        cilindro('salaAluminio', (x, y, z + 0.05), 0.1, 0.09, lados=24)
        for k in range(5):
            a = 2 * math.pi * k / 5
            p = Vector((x + 0.27 * math.cos(a), y + 0.27 * math.sin(a), z + 0.1))
            giro = Matrix.Rotation(a, 4, 'Z') @ Matrix.Rotation(math.radians(28), 4, 'X')
            caja('torreMetalOscuro', p, (0.34, 0.16, 0.006), bisel=0.002, segmentos=1, giro=giro)
    E.datos['giros'].append({'nombre': nombre, 'eje': 'z', 'velocidad': 12.0})


def tuberias(zd):
    """Agua fría de las enfriadoras al cuarto: ida y vuelta aisladas (forro de
    aluminio), bridas con 8 pernos y soportes con abrazadera."""
    for sx in (-1, 1):
        for y in (1.3, 2.2):
            xa = sx * (7.45 - 1.15)
            xb = sx * (CASETON + 0.05)
            zt = zd + 0.9
            # Subida desde la enfriadora y tramo hasta el cuarto.
            tubo('salaAluminio', [(xa - sx * 0.05, y, zd + 0.7), (xa - sx * 0.3, y, zt), (xb, y, zt)], 0.13, lados=20, pasos=3, suave=False)
            for xf in (xa - sx * 0.5, xb + sx * 0.3):
                cilindro('baseAcero', (xf, y, zt), 0.19, 0.04, eje=(1, 0, 0), lados=24)
                for k in range(8):
                    a = 2 * math.pi * k / 8
                    perno('baseAcero', (xf + 0.04, y + 0.155 * math.cos(a), zt + 0.155 * math.sin(a)), eje=(1, 0, 0), diametro=0.018, largo=0.012)
            xs = (xa + xb) / 2
            cajaEntre('baseAcero', xs - 0.04, y - 0.04, zd, xs + 0.04, y + 0.04, zt - 0.14)
            caja('baseAcero', (xs, y, zt - 0.15), (0.12, 0.35, 0.02))
            toro('baseAcero', (xs, y, zt), 0.135, 0.008, eje=(1, 0, 0), arco=math.pi, inicio=0.0, segmentos=16, lados=6)
            caja('salaGoma', (xs, y, zd + 0.01), (0.2, 0.2, 0.02))


def conductos(zd):
    """Conducto rectangular de chapa del cuarto a un extractor, con marcos
    de unión cada 1,2 m y patas."""
    x = -1.2
    y0 = CASETON
    y1 = 8.4
    z0 = zd + 0.55
    z1 = z0 + 0.5
    cajaEntre('baseAcero', x - 0.4, y0, z0, x + 0.4, y1, z1)
    y = y0 + 0.6
    while y < y1:
        cajaEntre('baseAcero', x - 0.43, y - 0.025, z0 - 0.03, x + 0.43, y + 0.025, z1 + 0.03, bisel=0.004)
        y += 1.2
    for y in (y0 + 1.2, y0 + 3.6):
        for dx in (-0.35, 0.35):
            cajaEntre('baseAcero', x + dx - 0.025, y - 0.025, zd, x + dx + 0.025, y + 0.025, z0)
        caja('salaGoma', (x, y, zd + 0.01), (0.9, 0.2, 0.02))
    # Codo hacia arriba y extractor.
    cajaEntre('baseAcero', x - 0.4, y1, z0, x + 0.4, y1 + 0.8, z1 + 0.6)
    unidadVentilacion((x, y1 + 0.4, z1 + 0.6))
    colisionCaja(x - 0.45, y0, zd, x + 0.45, y1 + 0.9, z1 + 1.6)
    unidadVentilacion((4.5, 8.4, zd))
    unidadVentilacion((-6.0, -8.4, zd))


# Antena -----------------------------------------------------------------------------------

CELOSIA_ARRIBA = 151.5
MASTIL = ((151.5, 155.2, 0.25), (155.2, 158.9, 0.2), (158.9, 162.6, 0.15))


def medioCelosia(z, z0):
    f = (z - z0) / (CELOSIA_ARRIBA - z0)
    return 0.8 + (0.45 - 0.8) * f


def plataforma(z, medio, dentro, hueco=None, barandillaSi=True):
    """Plataforma de rejilla de `medio` m con hueco central de `dentro` m;
    `hueco` (x0, x1) deja paso a la escalera en el lado sur. Canto de
    pletina, barandilla amarilla con rodapié."""
    tiras = [(-medio, dentro, medio, medio), (-medio, -medio, medio, -dentro), (-medio, -dentro, -dentro, dentro), (dentro, -dentro, medio, dentro)]
    for x0, y0, x1, y1 in tiras:
        if hueco is not None and y1 <= -dentro + 1e-6:
            for a, b in ((x0, hueco[0]), (hueco[1], x1)):
                cajaEntre('torreRejilla', a, y0, z - 0.05, b, y1, z)
        else:
            cajaEntre('torreRejilla', x0, y0, z - 0.05, x1, y1, z)
    anilloCuadrado('baseAcero', medio + 0.01, medio - 0.04, z - 0.1, z + 0.01)
    if barandillaSi:
        r = medio - 0.03
        if hueco is None:
            barandilla([(r, -r), (r, r), (-r, r), (-r, -r)], z, cerrada=True)
        else:
            barandilla([(hueco[0] - 0.05, -r), (-r, -r), (-r, r), (r, r), (r, -r), (hueco[1] + 0.05, -r)], z)


def baliza3d(p, material, color, ritmo):
    """Baliza de obstáculo: caja, cúpula de color y su luz en `balizas`."""
    p = Vector(p)
    cilindro('torreMetalOscuro', p, 0.07, 0.08, lados=24)
    revolucion(material, [(0.0, 0.0), (0.06, 0.0), (0.06, 0.05), (0.045, 0.1), (0.02, 0.125), (0.0, 0.13)], p + Vector((0, 0, 0.08)), lados=24)
    toro('torreMetalOscuro', p + Vector((0, 0, 0.08)), 0.064, 0.006, segmentos=24, lados=5)
    baliza(p + Vector((0, 0, 0.15)), color, ritmo)


def parabola(base, mira, radio=0.6, foco=0.5):
    """Antena parabólica: casquete con borde, alimentador en el foco con
    3 tirantes y soporte al tubo."""
    m = Vector(mira).normalized()
    c = Vector(base)
    perfil = []
    for k in range(9):
        r = radio * k / 8
        perfil.append((r, r * r / (4 * foco)))
    zr = radio * radio / (4 * foco)
    perfil += [(radio + 0.02, zr + 0.005), (radio + 0.02, zr - 0.02)]
    for k in range(8, -1, -1):
        r = radio * k / 8
        perfil.append((r * 0.98, r * r / (4 * foco) - 0.02))
    revolucion('torrePintura', perfil, c, eje=m, lados=40)
    f = c + m * foco
    cilindro('torreMetalOscuro', f - m * 0.06, 0.05, 0.12, eje=m, lados=16)
    lado = m.orthogonal().normalized()
    otro = m.cross(lado)
    for k in range(3):
        a = 2 * math.pi * k / 3
        borde = c + (lado * math.cos(a) + otro * math.sin(a)) * radio + m * zr
        barra('baseAcero', borde, f - m * 0.03, 0.008, lados=6)
    cilindro('baseAcero', c - m * 0.18, 0.08, 0.18, eje=m, lados=16)
    return c - m * 0.18


def antena(zb):
    with zona('azotea'):
        cajaEntre('baseHormigon', -1.3, -1.3, zb, 1.3, 1.3, zb + 0.4, bisel=0.02)
        z0 = zb + 0.4
        z1 = CELOSIA_ARRIBA
        colision((0, 0, (zb + z1) / 2), (0.9, 0.9, (z1 - zb) / 2))
        # Patas con placa, cartelas y 4 pernos.
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = sx * 0.8, sy * 0.8
                cajaEntre('baseAcero', x - 0.2, y - 0.2, z0, x + 0.2, y + 0.2, z0 + 0.03, bisel=0.004)
                for dx in (-0.14, 0.14):
                    for dy in (-0.14, 0.14):
                        perno('baseAcero', (x + dx, y + dy, z0 + 0.03), diametro=0.03, largo=0.035)
                for ex, ey in ((1, 0), (0, 1)):
                    caja('baseAcero', (x, y, z0 + 0.15), (0.24 if ex else 0.012, 0.012 if ex else 0.24, 0.24))
                barra('baseAcero', (x, y, z0 + 0.03), (sx * 0.45, sy * 0.45, z1), 0.06, lados=12)
        # Celosía: horizontales cada nivel y cruces de San Andrés.
        niveles = 7
        esquinas = lambda z: [(medioCelosia(z, z0) * a, medioCelosia(z, z0) * b, z) for a, b in ((1, -1), (1, 1), (-1, 1), (-1, -1))]
        for i in range(niveles + 1):
            z = z0 + (z1 - z0) * i / niveles
            e = esquinas(z)
            for a, b in zip(e, e[1:] + e[:1]):
                barra('baseAcero', a, b, 0.03, lados=8)
            if i < niveles:
                zs = z0 + (z1 - z0) * (i + 1) / niveles
                es = esquinas(zs)
                for k in range(4):
                    j = (k + 1) % 4
                    barra('baseAcero', e[k], es[j], 0.018, lados=6)
                    barra('baseAcero', e[j], es[k], 0.018, lados=6)
                    # Perno en el cruce.
                    cruce = (Vector(e[k]) + Vector(es[j])) / 2
                    hacia = (Vector((cruce.x, cruce.y, 0))).normalized()
                    perno('baseAcero', cruce + hacia * 0.02, eje=hacia, diametro=0.024, largo=0.018)
        # Escalera por fuera de la cara sur, con jaula.
        zp1 = 145.0
        escaleraGato(0.0, -0.98, z0, z1 + 0.05, (0, 1), jaulaDesde=2.5, cortes=(zp1,), anclajes=False)
        z = z0 + 0.9
        while z < z1 - 0.3:
            m = medioCelosia(z, z0)
            for sx in (-1, 1):
                barra('baseAcero', (sx * 0.22, -0.98, z), (sx * 0.22, -m, z), 0.016, lados=6)
            z += 1.9
        # Plataformas.
        plataforma(zp1, 1.7, medioCelosia(zp1, z0) + 0.06, hueco=(-0.42, 0.42))
        for sx in (-1, 1):
            for sy in (-1, 1):
                barra('baseAcero', (sx * medioCelosia(zp1 - 1.2, z0), sy * medioCelosia(zp1 - 1.2, z0), zp1 - 1.2), (sx * 1.6, sy * 1.6, zp1 - 0.08), 0.03, lados=8)
        plataforma(z1, 1.5, 0.5, hueco=(-0.42, 0.42))
        cajaEntre('baseAcero', -0.5, -0.5, z1 - 0.06, 0.5, 0.5, z1 + 0.02, bisel=0.005)
        colision((0, 0, zp1 + 0.5), (1.7, 1.7, 0.55))
        colision((0, 0, z1 + 0.5), (1.5, 1.5, 0.55))
        # Mástil en 3 tramos con bridas de 8 pernos.
        for za, zz, r in MASTIL:
            cilindro('baseAcero', (0, 0, za), r, zz - za, lados=32)
            for zf, s in ((za + 0.02, 1), (zz - 0.06, 1)):
                cilindro('baseAcero', (0, 0, zf), r + 0.07, 0.04, lados=32)
                for k in range(8):
                    a = 2 * math.pi * (k + 0.5) / 8
                    perno('baseAcero', ((r + 0.045) * math.cos(a), (r + 0.045) * math.sin(a), zf + 0.04), diametro=0.022, largo=0.018)
        colision((0, 0, (z1 + MASTIL[-1][1]) / 2), (0.3, 0.3, (MASTIL[-1][1] - z1) / 2))
        # Anillos radiantes con 4 separadores.
        for z, R in ((156.5, 1.2), (158.4, 1.0), (160.4, 0.8)):
            toro('salaAluminio', (0, 0, z), R, 0.035, segmentos=64, lados=12)
            r = [m for m in MASTIL if m[0] <= z <= m[1]][0][2]
            for k in range(4):
                a = 2 * math.pi * k / 4 + math.pi / 4
                barra('baseAcero', (r * math.cos(a), r * math.sin(a), z), ((R - 0.03) * math.cos(a), (R - 0.03) * math.sin(a), z), 0.018, lados=8)
                cilindro('salaGoma', ((R - 0.06) * math.cos(a), (R - 0.06) * math.sin(a), z - 0.03), 0.028, 0.06, lados=12)
        # Látigo y punta del pararrayos.
        ztop = MASTIL[-1][1]
        cilindro('salaAluminio', (0, 0, ztop), 0.06, 3.8, lados=16, radioArriba=0.02)
        cilindro('baseAcero', (0, 0, ztop + 3.8), 0.012, M.ALTO_TOTAL - ztop - 3.8, lados=10, radioArriba=0.002)
        # Balizas: roja de destellos arriba, rojas fijas en la plataforma de
        # arriba, blanca de destellos en el mástil, verde y azul en la de abajo
        # y ámbar en el radar.
        baliza3d((0, 0.0, ztop + 3.0), 'torreLedRojo', (1.0, 0.05, 0.03), 1.0)
        for x, y in ((1.47, 1.47), (-1.47, -1.47)):
            baliza3d((x, y, z1 + 1.125), 'torreLedRojo', (1.0, 0.05, 0.03), 0.0)
        caja('baseAcero', (0.0, 0.3, 159.6), (0.1, 0.2, 0.04))
        baliza3d((0.0, 0.36, 159.62), 'torreLedBlanco', (1.0, 1.0, 1.0), 1.5)
        baliza3d((1.67, -1.67, zp1 + 1.125), 'torreLedVerde', (0.1, 1.0, 0.25), 0.0)
        baliza3d((-1.67, 1.67, zp1 + 1.125), 'torreLedAzul', (0.1, 0.35, 1.0), 0.0)
        # Parábolas y paneles de la plataforma de abajo.
        tubos = []
        for x, y, mira in ((1.35, -1.35, (1, -1, 0.05)), (-1.35, 1.35, (-1, 1, 0.08))):
            barra('baseAcero', (x, y, zp1), (x, y, zp1 + 2.5), 0.045, lados=16)
            atras = parabola(Vector((x, y, zp1 + 1.85)) + Vector(mira).normalized() * 0.35, mira)
            barra('baseAcero', atras, (x, y, zp1 + 1.85), 0.03, lados=8)
            tubos.append(Vector((x, y, zp1 + 1.2)))
        for x, y, a in ((1.64, 0.6, 0.0), (-1.64, -0.6, math.pi), (0.6, 1.64, math.pi / 2)):
            caja('torrePintura', (x + 0.12 * math.cos(a), y + 0.12 * math.sin(a), zp1 + 1.25), (0.1, 0.3, 1.3), bisel=0.02, giro=a)
            barra('baseAcero', (x, y, zp1), (x, y, zp1 + 2.0), 0.035, lados=12)
            for dz in (0.75, 1.75):
                barra('baseAcero', (x, y, zp1 + dz), (x + 0.08 * math.cos(a), y + 0.08 * math.sin(a), zp1 + dz), 0.02, lados=8)
            tubos.append(Vector((x + 0.12 * math.cos(a), y + 0.12 * math.sin(a), zp1 + 0.55)))
        # Cableado: de cada antena a una pata y por ella hasta el pie.
        for i, t in enumerate(tubos):
            sx = 1 if t.x >= 0 else -1
            sy = 1 if t.y >= 0 else -1
            pts = [t, Vector((sx * 0.9, sy * 0.9, zp1 - 0.3))]
            for z in (140.5, z0 + 0.3):
                m = medioCelosia(z, z0) + 0.08 + 0.025 * i
                pts.append(Vector((sx * m, sy * m, z)))
            pts.append(Vector((sx * 1.15, sy * 1.15, zb + 0.45)))
            pts.append(Vector((sx * 1.4, sy * 0.4 + 0.5 * i * 0.1, zb + 0.43)))
            tubo('salaGoma', pts, 0.013, lados=8, pasos=8)
            z = z0 + 1.0
            while z < zp1 - 0.5:
                m = medioCelosia(z, z0) + 0.08 + 0.025 * i
                caja('torreMetalOscuro', (sx * m, sy * m, z), (0.05, 0.05, 0.04))
                z += 1.6
        # Radar en un brazo al este de la plataforma de arriba (gira solo).
        radar(z1)


def radar(z1):
    xa = 2.3
    cajaEntre('torreRejilla', 1.5, -0.6, z1 - 0.05, 3.0, 0.6, z1)
    cajaEntre('baseAcero', 1.5, -0.62, z1 - 0.12, 3.02, -0.58, z1 + 0.01)
    cajaEntre('baseAcero', 1.5, 0.58, z1 - 0.12, 3.02, 0.62, z1 + 0.01)
    cajaEntre('baseAcero', 2.98, -0.6, z1 - 0.12, 3.02, 0.6, z1 + 0.01)
    for y in (-0.55, 0.55):
        barra('baseAcero', (1.0, y, z1 - 1.6), (2.9, y, z1 - 0.1), 0.035, lados=8)
    barandilla([(1.55, -0.57), (2.97, -0.57), (2.97, 0.57), (1.55, 0.57)], z1)
    # Pedestal con caja de mando.
    cilindro('torrePintura', (xa, 0, z1), 0.25, 0.9, lados=32)
    cilindro('torrePintura', (xa, 0, z1), 0.32, 0.04, lados=32)
    for k in range(8):
        a = 2 * math.pi * k / 8
        perno('baseAcero', (xa + 0.29 * math.cos(a), 0.29 * math.sin(a), z1 + 0.04), diametro=0.02, largo=0.015)
    caja('torrePintura', (xa + 0.3, 0.0, z1 + 0.45), (0.12, 0.3, 0.4), bisel=0.01)
    baliza3d((xa + 0.3, 0.0, z1 + 0.65), 'torreLedAmbar', (1.0, 0.45, 0.05), 0.5)
    tubo('salaGoma', [(xa + 0.3, 0.0, z1 + 0.25), (xa + 0.1, 0.0, z1 + 0.05), (1.6, 0.0, z1 + 0.04), (0.5, 0.2, z1 + 0.04)], 0.02, lados=8)
    colision((xa, 0, z1 + 0.6), (0.35, 0.35, 0.6))
    origen = (xa, 0.0, z1 + 0.9)
    with suelta('giroRadar', origen):
        zr = z1 + 0.9
        cilindro('torrePintura', (xa, 0, zr), 0.2, 0.1, lados=32)
        caja('torrePintura', (xa, 0, zr + 0.2), (0.4, 0.3, 0.2), bisel=0.02)
        cilindro('baseAcero', (xa, 0, zr + 0.3), 0.05, 0.15, lados=16)
        # Antena de guía ranurada: perfil de bocina, 3 m.
        za = zr + 0.6
        anillos = []
        for y in (-1.5, 1.5):
            anillos.append([(xa + x, y, za + z) for x, z in ((-0.06, -0.16), (0.06, -0.16), (0.11, 0.0), (0.06, 0.16), (-0.06, 0.16), (-0.08, 0.0))])
        solido('torrePintura', anillos)
        for k in range(40):
            y = -1.42 + k * 0.073
            caja('torreRanura', (xa + 0.111, y, za), (0.002, 0.012, 0.18))
        for y in (-1.5, 1.5):
            caja('torreMetalOscuro', (xa, y, za), (0.2, 0.03, 0.34), bisel=0.008)
    E.datos['giros'].append({'nombre': 'giroRadar', 'eje': 'z', 'velocidad': 2.51})


# Planta baja ------------------------------------------------------------------------------

S0 = M.SUELO_VESTIBULO
TECHO = S0 + M.FALSO_TECHO
FORJADO = S0 + M.ALTO_VESTIBULO
DENTRO = M.VESTIBULO_LADO / 2 - 0.05   # cara de dentro del vidrio (31,95)
NUCLEO = (-7.0, -5.0, 7.0, 5.0)
SALA = (-21.0, 12.0, 21.0, DENTRO)
PILARES = [-25.2, -16.8, -8.4, 0.0, 8.4, 16.8, 25.2]


def dentroDe(x, y, caja_, margen=0.0):
    return caja_[0] - margen < x < caja_[2] + margen and caja_[1] - margen < y < caja_[3] + margen


def fachadaVestibulo():
    with zona('zocalo'):
        d = M.VESTIBULO_LADO / 2
        hueco = (0, -5.0, 5.0, S0 + M.PUERTA_ALTO + 0.5)
        muroCortina(d, S0, FORJADO, [S0], antepecho=False, banda=False, travesanos=[S0 + M.PUERTA_ALTO + 0.5], hueco=hueco,
                    fondo=0.25, visionDesde=0.1)
        # Zócalo del muro: perfil de base de aluminio.
        anilloCuadrado('salaAluminio', d + 0.06, d - 0.08, S0, S0 + 0.1)
        # Colisión del vidrio, con el hueco de la puerta.
        e = 0.08
        for s in range(4):
            n, t = marco(s)
            tramos = [(-d, d)] if s else [(-d, -2.4), (2.4, d)]
            for a, b in tramos:
                c = n * (d - e) + t * ((a + b) / 2)
                medio = t * ((b - a) / 2) + n * e
                colision((c.x, c.y, (S0 + FORJADO) / 2), (abs(medio.x) + 0.01, abs(medio.y) + 0.01, (FORJADO - S0) / 2))
        colisionCaja(-2.4, -d, S0 + M.PUERTA_ALTO, 2.4, -d + 0.3, FORJADO)


def suelosYTecho():
    with zona('interior'):
        # Terrazo en el vestíbulo; suelo técnico de 3 cm en la sala.
        cajaEntre('torreTerrazo', -DENTRO, -DENTRO, S0 - 0.1, DENTRO, DENTRO, S0)
        x0, y0, x1, y1 = SALA
        cajaEntre('torreSueloTecnico', x0 + 0.1, y0 + 0.1, S0, x1 - 0.1, y1 - 0.4, S0 + 0.03)
        # Rejillas de los convectores junto al vidrio.
        for s in range(4):
            n, t = marco(s)
            c = n * (DENTRO - 0.35)
            largo = t * (DENTRO - 0.5) + n * 0.15
            cajaEntre('torreRejilla', c.x - abs(largo.x), c.y - abs(largo.y), S0 - 0.05, c.x + abs(largo.x), c.y + abs(largo.y), S0 + 0.004)
        # Falso techo: placas (4 rectángulos alrededor del núcleo), perfilería
        # en T cada 60 cm y luminarias de 60 x 60 cada 4,2 m.
        nx0, ny0, nx1, ny1 = NUCLEO
        placas = [(-DENTRO, -DENTRO, DENTRO, ny0), (-DENTRO, ny1, DENTRO, DENTRO), (-DENTRO, ny0, nx0, ny1), (nx1, ny0, DENTRO, ny1)]
        for a, b, c, e in placas:
            cajaEntre('torreYeso', a, b, TECHO, c, e, TECHO + 0.02)
        k = -DENTRO + 0.6
        while k < DENTRO:
            for a, b in _menosHueco(-DENTRO, DENTRO, (nx0, nx1) if ny0 < k < ny1 else None):
                cajaEntre('torrePintura', a, k - 0.012, TECHO - 0.012, b, k + 0.012, TECHO)
            for a, b in _menosHueco(-DENTRO, DENTRO, (ny0, ny1) if nx0 < k < nx1 else None):
                cajaEntre('torrePintura', k - 0.012, a, TECHO - 0.013, k + 0.012, b, TECHO - 0.001)
            k += 0.6
        y = -29.7
        while y < DENTRO - 1:
            x = -29.7
            while x < DENTRO - 1:
                if not dentroDe(x, y, NUCLEO, 0.6):
                    luminaria(x, y)
                    if abs(round(x / 4.2)) % 2 == 0 and abs(round(y / 4.2)) % 2 == 0:
                        luz((x, y, TECHO - 0.3), (1.0, 0.95, 0.88), 10.0, 'techo')
                # Rociador y detector en medio de cada cuadro de 4,2 m.
                if not dentroDe(x + 2.1, y + 2.1, NUCLEO, 0.6) and x + 2.1 < DENTRO - 1 and y + 2.1 < DENTRO - 1:
                    cilindro('salaAluminio', (x + 2.1, y + 2.1, TECHO - 0.03), 0.012, 0.03, lados=8)
                    cilindro('salaAluminio', (x + 2.1, y + 2.1, TECHO - 0.035), 0.03, 0.004, lados=16)
                    cilindro('torrePintura', (x + 2.1 + 0.6, y + 2.1, TECHO - 0.04), 0.06, 0.04, lados=24)
                x += 4.2
            y += 4.2
        # Difusores lineales junto a la fachada.
        for s in range(4):
            n, t = marco(s)
            for k in range(-5, 6):
                c = n * (DENTRO - 1.5) + t * (k * 5.4)
                if dentroDe(c.x, c.y, SALA, -0.5) and s != 2:
                    continue
                difusor(c, t)
        colisionCaja(nx0, ny0, S0, nx1, ny1, FORJADO)


def luminaria(x, y):
    """Luminaria LED de 60 x 60 empotrada: marco de aluminio y difusor."""
    cajaEntre('salaAluminio', x - 0.3, y - 0.3, TECHO - 0.018, x + 0.3, y + 0.3, TECHO - 0.004)
    cajaEntre('torreLuminaria', x - 0.28, y - 0.28, TECHO - 0.02, x + 0.28, y + 0.28, TECHO - 0.012)


def difusor(c, t):
    """Difusor lineal de 2 ranuras de 1,2 m en el falso techo."""
    giro = math.atan2(t.y, t.x)
    caja('salaAluminio', (c.x, c.y, TECHO - 0.008), (1.2, 0.14, 0.016), giro=giro)
    for o in (-0.03, 0.03):
        d = Vector((-t.y, t.x, 0)) * o
        caja('torreRanura', (c.x + d.x, c.y + d.y, TECHO - 0.0165), (1.16, 0.025, 0.002), giro=giro)


def nucleo():
    """Núcleo de ascensores chapado de granito, 4 puertas de acero al sur con
    su marco, botonera e indicador, y armarios en los lados."""
    with zona('interior'):
        x0, y0, x1, y1 = NUCLEO
        cajaEntre('torreChapado', x0, y0, S0, x1, y1, TECHO + 0.01)
        cajaEntre('baseHormigon', x0 + 0.1, y0 + 0.1, TECHO, x1 - 0.1, y1 - 0.1, FORJADO)
        for k, x in enumerate((-4.5, -1.5, 1.5, 4.5)):
            cajaEntre('torreGranito', x - 0.75, y0 - 0.06, S0, x + 0.75, y0 + 0.01, S0 + 2.65, bisel=0.01)
            for lado in (-1, 1):
                cajaEntre('salaAluminio', x + lado * 0.55 - 0.003 if lado < 0 else x, y0 - 0.075, S0 + 0.005, x if lado < 0 else x + lado * 0.55 + 0.003, y0 - 0.06, S0 + 2.4, bisel=0.002)
            cajaEntre('torreRanura', x - 0.003, y0 - 0.077, S0 + 0.005, x + 0.003, y0 - 0.074, S0 + 2.4)
            cajaEntre('torreMetalOscuro', x - 0.2, y0 - 0.075, S0 + 2.47, x + 0.2, y0 - 0.06, S0 + 2.6, bisel=0.004)
            cajaEntre('torreLedAmbar', x - 0.08, y0 - 0.078, S0 + 2.5, x + 0.08, y0 - 0.075, S0 + 2.57)
            xb = x + 0.95
            if k < 3:
                cajaEntre('salaAluminio', xb - 0.06, y0 - 0.075, S0 + 1.0, xb + 0.06, y0 - 0.06, S0 + 1.3, bisel=0.004)
                for zb in (S0 + 1.1, S0 + 1.2):
                    cilindro('torreLedBlanco', (xb, y0 - 0.075, zb), 0.018, 0.006, eje=(0, -1, 0), lados=16)
        cartel('ascensores', (0, y0 - 0.065, S0 + 3.4), (0, -1), 1.2)
        cartel('salida', (0, -DENTRO + 0.4, S0 + 3.9), (0, 1), 0.6)
        cartel('salida', (0, 11.9, S0 + 3.35), (0, -1), 0.5)
        cajaElectrica((x1, 2.5, S0 + 1.2), (1, 0), ancho=0.8, alto=1.0)
        cajaElectrica((x1, -2.2, S0 + 1.2), (1, 0), ancho=0.6, alto=0.8)
        extintor((x1, 0.4, S0), (1, 0))
        extintor((x0, 0.4, S0), (-1, 0))
        cajaElectrica((x0, 2.5, S0 + 1.2), (-1, 0), ancho=0.8, alto=1.0)
        # Rejillas de retorno en el núcleo (lamas).
        for x in (x0, x1):
            sx = -1 if x == x0 else 1
            cajaEntre('torrePintura', x - 0.0 if sx > 0 else x - 0.03, -4.2, S0 + 4.3, x + 0.03 if sx > 0 else x, -3.0, S0 + 4.9, bisel=0.004)
            cajaEntre('torreRanura', x + sx * 0.031 - 0.001, -4.15, S0 + 4.35, x + sx * 0.031 + 0.001, -3.05, S0 + 4.85)
            for k in range(7):
                caja('torrePintura', (x + sx * 0.035, -3.6, S0 + 4.38 + k * 0.07), (0.03, 1.1, 0.01))


def pilaresVestibulo():
    with zona('interior'):
        for x in PILARES:
            for y in PILARES:
                if dentroDe(x, y, NUCLEO, 1.0) or dentroDe(x, y, SALA, 0.6):
                    continue
                if abs(x) < 0.1 and y < 0:
                    continue
                cilindro('salaAluminio', (x, y, S0), 0.4, TECHO - S0, lados=40)
                cilindro('torreGranito', (x, y, S0), 0.44, 0.15, lados=40)
                cilindro('salaAluminio', (x, y, TECHO - 0.08), 0.43, 0.08, lados=40)
                colision((x, y, (S0 + FORJADO) / 2), (0.44, 0.44, (FORJADO - S0) / 2))
                if (x, y) in ((-8.4, -25.2), (8.4, -25.2), (16.8, 8.4), (-16.8, 8.4)):
                    mira = (0, -1) if y < 0 else (0, -1)
                    extintor((x, y - 0.44, S0), mira)


def recepcion():
    """Mostrador de 8 m: frente de granito, encimera alta, mesa de trabajo
    detrás con 2 monitores y sillas (de sala_puesto.py), cartel colgado."""
    with zona('interior'):
        y = -18.0
        cajaEntre('torreGranito', -4.0, y - 0.3, S0, 4.0, y + 0.0, S0 + 1.05, bisel=0.01)
        cajaEntre('torreGranito', -4.1, y - 0.42, S0 + 1.05, 4.1, y + 0.05, S0 + 1.1, bisel=0.008)
        cajaEntre('torreMetalOscuro', -3.95, y - 0.31, S0, 3.95, y - 0.28, S0 + 0.12)
        cajaEntre('torreLedBlanco', -3.9, y - 0.425, S0 + 1.03, 3.9, y - 0.42, S0 + 1.045)
        for x in (-4.0, 4.0):
            cajaEntre('torreGranito', x - 0.15, y - 0.3, S0, x + 0.15, y + 0.9, S0 + 1.05, bisel=0.01)
        cajaEntre('salaLaminado', -3.85, y + 0.0, S0 + 0.72, 3.85, y + 0.8, S0 + 0.75, bisel=0.005)
        colisionCaja(-4.15, y - 0.42, S0, 4.15, y + 0.9, S0 + 1.1)
        ctx = contextoPuesto()
        for x in (-1.8, 1.8):
            antes = len(E.puestos)
            sala_puesto.monitor(ctx, x, y + 0.45, S0 + 0.75 + 0.34, S0 + 0.77)
            sala_puesto.silla(ctx, x, y + 0.45 - 0.75, S0, math.radians(8 if x < 0 else -6))
            sala_puesto.terminar(ctx)
            girar(E.puestos[antes:], (x, y + 0.45, 0), math.pi)
        # Cartel colgado con dos cables.
        caja('salaAluminio', (0, -19.0, S0 + 3.6), (1.5, 0.04, 0.7))
        cartel('recepcion', (0, -19.0 - 0.021, S0 + 3.6), (0, -1), 1.4)
        cartel('recepcion', (0, -19.0 + 0.021, S0 + 3.6), (0, 1), 1.4)
        for x in (-0.6, 0.6):
            barra('baseAcero', (x, -19.0, S0 + 3.95), (x, -19.0, TECHO), 0.002, lados=4)


def girar(objetos, pivote, angulo):
    m = Matrix.Translation(Vector(pivote)) @ Matrix.Rotation(angulo, 4, 'Z') @ Matrix.Translation(-Vector(pivote))
    for o in objetos:
        o.matrix_world = m @ o.matrix_world


def vitrinas():
    """4 vitrinas: peana oscura, urna de vidrio con perfiles, tira de LED y
    una maqueta de la torre dentro."""
    with zona('interior'):
        for x in (-12.6, 12.6):
            for y in (-24.0, -12.0):
                cajaEntre('torreMetalOscuro', x - 0.8, y - 0.4, S0, x + 0.8, y + 0.4, S0 + 0.9, bisel=0.01)
                cajaEntre('torreGranito', x - 0.82, y - 0.42, S0 + 0.9, x + 0.82, y + 0.42, S0 + 0.93, bisel=0.004)
                z0 = S0 + 0.93
                z1 = z0 + 0.9
                for a, b, c, e in ((x - 0.79, y - 0.4, x + 0.79, y - 0.39), (x - 0.79, y + 0.39, x + 0.79, y + 0.4),
                                   (x - 0.8, y - 0.39, x - 0.79, y + 0.39), (x + 0.79, y - 0.39, x + 0.8, y + 0.39)):
                    cajaEntre('torreVidrioInterior', a, b, z0, c, e, z1)
                cajaEntre('torreVidrioInterior', x - 0.8, y - 0.4, z1, x + 0.8, y + 0.4, z1 + 0.01)
                for sx in (-1, 1):
                    for sy in (-1, 1):
                        cajaEntre('salaAluminio', x + sx * 0.8 - 0.012, y + sy * 0.4 - 0.012, z0, x + sx * 0.8 + 0.012, y + sy * 0.4 + 0.012, z1 + 0.012)
                cajaEntre('torreLedBlanco', x - 0.75, y - 0.02, z1 - 0.008, x + 0.75, y + 0.02, z1)
                # Maqueta 1:250 de la torre.
                cajaEntre('torrePintura', x - 0.2, y - 0.2, z0, x + 0.2, y + 0.2, z0 + 0.02)
                for lado, za, zz in ((0.136, z0 + 0.02, z0 + 0.09), (0.068, z0 + 0.09, z0 + 0.35), (0.056, z0 + 0.35, z0 + 0.47), (0.044, z0 + 0.47, z0 + 0.54)):
                    cajaEntre('torreAntepecho', x - lado, y - lado, za, x + lado, y + lado, zz, bisel=0.002, segmentos=1)
                cajaEntre('torreCorona', x - 0.046, y - 0.046, z0 + 0.54, x + 0.046, y + 0.046, z0 + 0.565)
                cilindro('salaAluminio', (x, y, z0 + 0.565), 0.003, 0.13, lados=6)
                colisionCaja(x - 0.82, y - 0.42, S0, x + 0.82, y + 0.42, z1 + 0.01)


def contextoPuesto():
    return {'m': MaterialesPuesto(_MATS[0]), 'col': bpy.context.scene.collection, 'piezas': E.puestos}


_MATS = [None]


def sala():
    """Sala de control: mampara de vidrio con puerta, tabiques, 8 puestos de
    sala_puesto.py, muro de 6 pantallas, 10 racks con servidores y LEDs,
    armarios eléctricos, rejillas y bandejas de cables colgadas del techo."""
    x0, y0, x1, y1 = SALA
    with zona('interior'):
        # Tabiques laterales de yeso.
        for x in (x0, x1):
            cajaEntre('torreYeso', x - 0.08, y0, S0, x + 0.08, y1 - 0.15, TECHO)
            colisionCaja(x - 0.08, y0, S0, x + 0.08, y1, TECHO)
        # Mampara al sur con puerta de 2 m en medio.
        for a, b in ((x0, -1.0), (1.0, x1)):
            n = max(1, round((b - a) / 1.4))
            paso = (b - a) / n
            for k in range(n):
                cajaEntre('torreVidrioInterior', a + paso * k + 0.03, y0 - 0.006, S0 + 0.1, a + paso * (k + 1) - 0.03, y0 + 0.006, TECHO - 0.06)
            for k in range(n + 1):
                xx = a + paso * k
                cajaEntre('salaAluminio', xx - 0.03, y0 - 0.04, S0, xx + 0.03, y0 + 0.04, TECHO, bisel=0.003)
            cajaEntre('salaAluminio', a, y0 - 0.04, S0, b, y0 + 0.04, S0 + 0.1, bisel=0.003)
            cajaEntre('salaAluminio', a, y0 - 0.04, TECHO - 0.06, b, y0 + 0.04, TECHO, bisel=0.003)
            colisionCaja(a, y0 - 0.05, S0, b, y0 + 0.05, TECHO)
        cajaEntre('salaAluminio', -1.0, y0 - 0.05, S0 + 2.4, 1.0, y0 + 0.05, TECHO, bisel=0.003)
        cartel('sala', (0, y0 - 0.052, S0 + 2.75), (0, -1), 1.0)
        cartel('personal', (1.35, y0 - 0.046, S0 + 1.5), (0, -1), 0.36)
        # Muro de pantallas: bastidor y 2 x 3 pantallas de 2,2 x 1,25 m.
        ym = y1 - 1.4
        an, al = 2.2, 1.25
        zc = S0 + 2.9
        cajaEntre('torreMetalOscuro', -3 * (an + 0.04) / 2 - 0.1, ym, zc - al - 0.15, 3 * (an + 0.04) / 2 + 0.1, ym + 0.12, zc + al + 0.15, bisel=0.01)
        for x in (-3.8, 3.8):
            cajaEntre('torreMetalOscuro', x - 0.08, ym + 0.12, S0, x + 0.08, ym + 0.3, zc + al + 0.15, bisel=0.008)
            cajaEntre('torreMetalOscuro', x - 0.3, ym - 0.2, S0, x + 0.3, ym + 0.6, S0 + 0.03, bisel=0.006)
        colisionCaja(-3.9, ym - 0.2, S0, 3.9, ym + 0.6, zc + al + 0.15)
        k = 1
        for fila in range(2):
            for col in range(3):
                cx = (col - 1) * (an + 0.04)
                cz = zc + (0.5 - fila) * (al + 0.04)
                cajaEntre('torreMetalOscuro', cx - an / 2 - 0.012, ym - 0.04, cz - al / 2 - 0.012, cx + an / 2 + 0.012, ym, cz + al / 2 + 0.012, bisel=0.004)
                nombre = 'pantallaMuro%d' % k
                with suelta(nombre, (cx, ym - 0.041, cz)):
                    e = esquinasPantalla((cx, ym - 0.041, cz), (0, -1), an, al)
                    quad('torrePantalla', e)
                k += 1
        luz((0, ym - 1.0, zc), (0.45, 0.65, 1.0), 9.0, 'pantalla')
        # Puestos: 2 filas de 4 mirando al muro (+y).
        ctx = contextoPuesto()
        indice = 0
        for yf in (y1 - 7.0, y1 - 10.6):
            for xp in (-3.3, -1.1, 1.1, 3.3):
                monitores = []
                antes = len(E.puestos)
                sala_puesto.puesto(ctx, xp, yf, indice, monitores, S0 + 0.03, esquinasPantalla)
                indice += 1
                del antes
                nombre = 'pantallaPC%d' % indice
                esquinas, _ = monitores[0]
                c = sum((Vector(e) for e in esquinas), Vector()) / 4
                with suelta(nombre, c):
                    quad('torrePantalla', esquinas)
                colisionCaja(xp - 0.9, yf - 0.4, S0, xp + 0.9, yf + 0.4, S0 + 0.77)
        sala_puesto.terminar(ctx)
        racks(x0 + 0.1)
        # Armarios eléctricos (SAI) en el tabique este.
        for k in range(3):
            y = y0 + 1.2 + k * 0.85
            armario(x1 - 0.08, y)
        cartel('electrico', (x1 - 0.09, y0 + 0.4, S0 + 1.6), (-1, 0), 0.3)
        extintor((x1 - 0.08, y0 + 3.9, S0), (-1, 0))
        extintor((x0 + 0.08, y0 + 8.5, S0), (1, 0))
        # Rejillas de retorno en los tabiques.
        for x, sx in ((x0, 1), (x1, -1)):
            for y in (y0 + 7.0, y0 + 13.0):
                rejillaPared((x + sx * 0.08, y, S0 + 4.6), (sx, 0))
        # Bandejas colgadas del techo: principal este-oeste, ramal a los
        # racks y ramal al muro de pantallas, con bajadas.
        zb = TECHO - 0.75
        bandejaCables((x0 + 0.7, y0 + 1.0, zb), (x1 - 0.7, y0 + 1.0, zb), ancho=0.5, techo=TECHO)
        bandejaCables((x0 + 1.6, y0 + 1.0, zb), (x0 + 1.6, y0 + 7.2, zb), ancho=0.4, techo=TECHO)
        bandejaCables((0.0, y0 + 1.0, zb), (0.0, ym - 0.3, zb), ancho=0.3, techo=TECHO, colores=('salaGoma', 'torreCableAmarillo'))
        for k in range(10):
            yr = y0 + 1.6 + k * 0.6
            for j, mat in enumerate(('torreCableAzul', 'salaGoma', 'torreCableAmarillo')):
                xx = x0 + 1.45 + j * 0.06
                tubo(mat, [(xx, yr, zb + 0.03), (xx + 0.02, yr, zb - 0.25), (x0 + 0.75 + j * 0.05, yr, S0 + 2.25), (x0 + 0.75 + j * 0.05, yr, S0 + 2.05)], 0.012, lados=8, pasos=5)
        for j, mat in enumerate(('salaGoma', 'torreCableAmarillo', 'salaGoma')):
            xx = -0.08 + j * 0.08
            tubo(mat, [(xx, ym - 0.3, zb + 0.03), (xx, ym - 0.1, zb - 0.2), (xx, ym + 0.06, zc + al + 0.2), (xx, ym + 0.08, zc + 0.5)], 0.014, lados=8, pasos=5)


def esquinasPantalla(centro, mira, ancho, alto, adelante=0.0):
    """Las 4 esquinas de una pantalla vertical (como almacen_interior.py)."""
    d = Vector((mira[0], mira[1], 0)).normalized()
    derecha = Vector((-d.y, d.x, 0))
    c = Vector(centro) + d * adelante
    a = derecha * (ancho / 2)
    h = Vector((0, 0, alto / 2))
    return (tuple(c - a - h), tuple(c + a - h), tuple(c + a + h), tuple(c - a + h))


def rejillaPared(c, mira, ancho=1.0, alto=0.4):
    m = Vector((mira[0], mira[1], 0)).normalized()
    giro = math.atan2(m.y, m.x) - math.pi / 2
    c = Vector(c)
    caja('torrePintura', c + m * 0.01, (ancho, 0.02, alto), bisel=0.004, giro=giro)
    caja('torreRanura', c + m * 0.0205, (ancho - 0.06, 0.001, alto - 0.06), giro=giro)
    for k in range(6):
        caja('torrePintura', c + m * 0.03 + Vector((0, 0, -alto / 2 + 0.05 + k * (alto - 0.1) / 5)), (ancho - 0.06, 0.02, 0.008), giro=giro)


def armario(x, y):
    """Armario de SAI de 0,8 x 0,6 x 2 m contra el tabique (mira a -x)."""
    cajaEntre('torrePintura', x - 0.6, y - 0.4, S0 + 0.03, x, y + 0.4, S0 + 2.03, bisel=0.008)
    cajaEntre('torrePintura', x - 0.615, y - 0.38, S0 + 0.1, x - 0.6, y + 0.38, S0 + 1.98, bisel=0.003)
    caja('torreMetalOscuro', (x - 0.63, y + 0.3, S0 + 1.1), (0.03, 0.03, 0.15), bisel=0.005)
    caja('torrePantalla', (x - 0.616, y - 0.1, S0 + 1.6), (0.003, 0.2, 0.12))
    for k, mat in enumerate(('torreLedVerde', 'torreLedVerde', 'torreLedAmbar')):
        cilindro(mat, (x - 0.616, y + 0.1 + k * 0.04, S0 + 1.6), 0.006, 0.004, eje=(-1, 0, 0), lados=12)
    for k in range(8):
        caja('torreRanura', (x - 0.616, y, S0 + 0.3 + k * 0.03), (0.002, 0.5, 0.012))
    colisionCaja(x - 0.63, y - 0.4, S0, x, y + 0.4, S0 + 2.03)


def racks(x):
    """10 racks de 42U (0,6 x 1,07 x 2 m) contra el tabique oeste, mirando
    al este: bastidor, puerta de vidrio con marco, servidores con bahías y
    LEDs, paneles de parcheo con latiguillos y la puerta trasera perforada."""
    y0 = SALA[1] + 1.3
    fondo = 1.07
    xa = x + 0.05
    xb = xa + fondo
    for k in range(10):
        ya = y0 + k * 0.6
        yb = ya + 0.6
        cajaEntre('torreMetalOscuro', xa, ya + 0.003, S0 + 0.03, xb, yb - 0.003, S0 + 2.03, bisel=0.006)
        cajaEntre('torrePerforada', xa - 0.004, ya + 0.02, S0 + 0.08, xa + 0.001, yb - 0.02, S0 + 1.98)
        # Interior visible tras el vidrio: hueco oscuro y 14 equipos.
        cajaEntre('torreRanura', xb - 0.06, ya + 0.05, S0 + 0.1, xb + 0.0005, yb - 0.05, S0 + 1.95)
        zu = S0 + 0.15
        azar = random.Random(k)
        for u in range(14):
            alto = 0.0445 * (2 if u % 3 else 1)
            zc = zu + alto / 2
            parche = u % 5 == 2
            cajaEntre('torreMetalOscuro' if not parche else 'salaAluminio', xb - 0.09, ya + 0.06, zu + 0.002, xb - 0.03, yb - 0.06, zu + alto - 0.002, bisel=0.002, segmentos=1)
            if parche:
                for j in range(12):
                    yy = ya + 0.09 + j * 0.035
                    caja('torreRanura', (xb - 0.0295, yy, zc), (0.002, 0.014, 0.012))
                    mat = ('torreCableAzul', 'torreCableAmarillo', 'torreCableAzul')[j % 3]
                    tubo(mat, [(xb - 0.028, yy, zc), (xb + 0.01, yy, zc - 0.01), (xb + 0.015, yy + 0.03, zc - 0.06), (xb - 0.02, ya + 0.06, zc - 0.1)], 0.003, lados=5, pasos=3)
            else:
                for j in range(8):
                    yy = ya + 0.1 + j * 0.042
                    caja('salaPlastico', (xb - 0.0295, yy, zc), (0.002, 0.034, alto - 0.012))
                for j, mat in enumerate(('torreLedVerde', 'torreLedAzul' if azar.random() > 0.3 else 'torreLedVerde', 'torreLedAmbar' if azar.random() > 0.8 else 'torreLedApagado')):
                    caja(mat, (xb - 0.029, yb - 0.08 - j * 0.012, zc), (0.003, 0.006, 0.006))
            zu += alto + 0.004
        # Puerta de vidrio con marco y maneta.
        cajaEntre('torreVidrioInterior', xb + 0.01, ya + 0.03, S0 + 0.1, xb + 0.016, yb - 0.03, S0 + 1.96)
        for a, b, c, e in ((ya + 0.01, ya + 0.04, S0 + 0.08, S0 + 1.98), (yb - 0.04, yb - 0.01, S0 + 0.08, S0 + 1.98), (ya + 0.04, yb - 0.04, S0 + 0.08, S0 + 0.11), (ya + 0.04, yb - 0.04, S0 + 1.95, S0 + 1.98)):
            cajaEntre('torreMetalOscuro', xb + 0.005, a, c, xb + 0.022, b, e)
        caja('salaAluminio', (xb + 0.03, yb - 0.07, S0 + 1.1), (0.02, 0.025, 0.2), bisel=0.005)
        # Ventilador de techo del rack y entrada de cables.
        cilindro('torreRanura', ((xa + xb) / 2, (ya + yb) / 2, S0 + 2.03), 0.1, 0.002, lados=24)
        cajaEntre('salaGoma', xa + 0.1, ya + 0.15, S0 + 2.03, xa + 0.4, yb - 0.15, S0 + 2.035)
        for j in range(4):
            caja('torreRanura', (xa + 0.2 + j * 0.15, (ya + yb) / 2, S0 + 2.0305), (0.06, 0.25, 0.001))
    colisionCaja(xa, y0, S0, xb + 0.03, y0 + 6.0, S0 + 2.03)


# Construcción -----------------------------------------------------------------------------

def construir(mats=None, interior=True):
    """La torre completa. Devuelve (datos del contrato, objetos)."""
    reiniciar()
    mats = mats if mats is not None else Materiales()
    _MATS[0] = mats
    plaza()
    zocalo()
    escalinata()
    marquesina()
    puertas()
    fachadaVestibulo()
    suelosYTecho()
    nucleo()
    pilaresVestibulo()
    if interior:
        recepcion()
        vitrinas()
        sala()
    fuste()
    zd = corona()
    zb = azotea(zd)
    antena(zb)
    objetos = terminar(mats)
    return E.datos, objetos


# Lejos (torre_lejos.glb, desde unos 150 m) -------------------------------------------------

def fachadaLejos(d, z0, z1, zRef, alto=M.ALTO_PISO, vDesde=0.0, vHasta=None):
    """Las 4 caras de un tramo con la textura torreFachadaLejos: u = 1 por
    módulo (montante en u entero), v = 1 por piso (forjado en v entero)."""
    ts, w = posicionesModulo(d)
    t0 = -(d - M.ESQUINA)
    for s in range(4):
        def uv(t, z):
            u = (t - t0) / w
            if vHasta is None:
                v = (z - zRef) / alto
            else:
                v = vDesde + (vHasta - vDesde) * (z - z0) / (z1 - z0)
            return (u, v)
        # De frente: la izquierda es +t.
        esquinas = (puntoCara(s, d, d, 0, z0), puntoCara(s, d, -d, 0, z0), puntoCara(s, d, -d, 0, z1), puntoCara(s, d, d, 0, z1))
        coords = (uv(d, z0), uv(-d, z0), uv(-d, z1), uv(d, z1))
        quad('torreFachadaLejos', esquinas, coords)


def construirLejos(mats=None):
    reiniciar()
    mats = mats if mats is not None else Materiales()
    _MATS[0] = mats
    s = M.SUELO_VESTIBULO
    with zona('lejos'):
        cajaEntre('torreLosa', -PLAZA, -PLAZA, -0.4, PLAZA, PLAZA, 0.0)
        for sx in (-1, 1):
            for sy in (-1, 1):
                c = (sx * CESPED_CENTRO, sy * CESPED_CENTRO)
                cajaEntre('torreGranito', c[0] - CESPED, c[1] - CESPED, -0.05, c[0] + CESPED, c[1] + CESPED, 0.4)
                cajaEntre('torreCesped', c[0] - CESPED + 0.2, c[1] - CESPED + 0.2, 0.0, c[0] + CESPED - 0.2, c[1] + CESPED - 0.2, 0.41)
        cajaEntre('torreChapado', -34, -34, 0, 34, 34, s)
        for k in range(PELDANOS):
            alto = ESCALON * (k + 1)
            y0 = -34 - HUELLA * (PELDANOS - k)
            cajaEntre('torreGranito', -9.6, y0, 0.0, 9.6, -34, alto)
        d = M.VESTIBULO_LADO / 2
        fachadaLejos(d, s, s + M.ALTO_VESTIBULO, s, vDesde=0.25, vHasta=0.96)
        cajaEntre('torreTerrazo', -d + 0.01, -d + 0.01, s, d - 0.01, d - 0.01, s + 0.01)
        zm = s + 4.4
        cajaEntre('salaAluminio', -10, CARA_SUR - 7.0, zm, 10, CARA_SUR - 0.07, zm + 0.5)
        for x in (-9.6, 9.6):
            cilindro('salaAluminio', (x, CARA_SUR - 6.5, 0), 0.18, zm, lados=8)
        z0 = s + M.ALTO_VESTIBULO
        cajaEntre('torreChapado', -33, -33, z0, 33, 33, z0 + 1.4)
        cajaEntre('torreChapado', -27, -27, z0 + 1.4, 27, 27, z0 + 7.4)
        fachadaLejos(27.02, z0 + 2.6, z0 + 6.2, z0 + 2.6, vDesde=0.25, vHasta=0.96)
        cajaEntre('salaAluminio', -28, -28, z0 + 7.4, 28, 28, z0 + 8.4)
        for lado, p0, p1 in M.TRAMOS:
            d = lado / 2
            za = M.zPiso(p0)
            zz = M.zPiso(p1)
            ultimo = p1 == M.TRAMOS[-1][2]
            arriba = zz + (0.0 if ultimo else 1.2)
            fachadaLejos(d, za, arriba, za)
            cajaEntre('torreLosa', -d, -d, arriba - 0.1, d, d, arriba)
            for p in range(p0, p1 + 1):
                f = M.zPiso(p)
                anilloCuadrado('salaAluminio', d + M.FORJADO_SALE, d - 0.02, f - M.FORJADO_ALTO / 2, f + M.FORJADO_ALTO / 2)
            if not ultimo:
                anilloCuadrado('salaAluminio', d + 0.1, d - 0.3, arriba, arriba + 0.12)
        lado, _, p1 = M.TRAMOS[-1]
        d = lado / 2
        z0 = M.zPiso(p1)
        dc = d + 0.45
        cajaEntre('torreLosa', -d, -d, z0, d, d, z0 + 0.3)
        zd = z0 + 0.3
        anilloCuadrado('salaAluminio', dc + 0.1, d - 0.2, z0 + CORONA_ALTO, z0 + CORONA_ALTO + 0.22)
        a = CASETON
        cajaEntre('baseHormigon', -a, -a, zd, a, a, zd + CASETON_ALTO + 0.35)
        for sx in (-1, 1):
            cajaEntre('torrePintura', sx * 7.45 - 1.15, -3.5, zd, sx * 7.45 + 1.15, 3.5, zd + 2.45)
            for k in range(8):
                fila = -1 if k < 4 else 1
                cilindro('torreMetalOscuro', (sx * 7.45 + fila * 0.575, -3.5 + 0.875 + (k % 4) * 1.75, zd + 2.45), 0.48, 0.3, lados=12)
        cajaEntre('baseAcero', -1.6, a, zd + 0.55, -0.8, 9.2, zd + 1.05)
        zb = zd + CASETON_ALTO + 0.05
        cajaEntre('baseHormigon', -1.3, -1.3, zb, 1.3, 1.3, zb + 0.4)
        z0a = zb + 0.4
        for sx in (-1, 1):
            for sy in (-1, 1):
                barra('baseAcero', (sx * 0.8, sy * 0.8, z0a), (sx * 0.45, sy * 0.45, CELOSIA_ARRIBA), 0.07, lados=6)
        for i in range(8):
            z = z0a + (CELOSIA_ARRIBA - z0a) * i / 7
            m = medioCelosia(z, z0a)
            e = [(m, -m, z), (m, m, z), (-m, m, z), (-m, -m, z)]
            for p, q in zip(e, e[1:] + e[:1]):
                barra('baseAcero', p, q, 0.04, lados=4)
            if i < 7:
                zs = z0a + (CELOSIA_ARRIBA - z0a) * (i + 1) / 7
                ms = medioCelosia(zs, z0a)
                es = [(ms, -ms, zs), (ms, ms, zs), (-ms, ms, zs), (-ms, -ms, zs)]
                for k in range(4):
                    barra('baseAcero', e[k], es[(k + 1) % 4], 0.025, lados=4)
        cajaEntre('baseAcero', -1.7, -1.7, 144.9, 1.7, 1.7, 145.0)
        cajaEntre('baseAcero', -1.5, -1.5, CELOSIA_ARRIBA - 0.1, 1.5, 1.5, CELOSIA_ARRIBA)
        cajaEntre('baseAcero', 1.5, -0.6, CELOSIA_ARRIBA - 0.1, 3.0, 0.6, CELOSIA_ARRIBA)
        cilindro('torrePintura', (2.3, 0, CELOSIA_ARRIBA), 0.25, 0.9, lados=8)
        caja('torrePintura', (2.3, 0, CELOSIA_ARRIBA + 1.5), (0.18, 3.0, 0.32))
        for za, zz, r in MASTIL:
            cilindro('baseAcero', (0, 0, za), r, zz - za, lados=10)
        for z, R in ((156.5, 1.2), (158.4, 1.0), (160.4, 0.8)):
            toro('salaAluminio', (0, 0, z), R, 0.04, segmentos=20, lados=4)
        ztop = MASTIL[-1][1]
        cilindro('salaAluminio', (0, 0, ztop), 0.06, 3.8, lados=6, radioArriba=0.02)
        cilindro('baseAcero', (0, 0, ztop + 3.8), 0.015, M.ALTO_TOTAL - ztop - 3.8, lados=4, radioArriba=0.003)
        for x, y, z, mat in ((0, 0, ztop + 3.0, 'torreLedRojo'), (1.47, 1.47, CELOSIA_ARRIBA + 1.12, 'torreLedRojo'), (-1.47, -1.47, CELOSIA_ARRIBA + 1.12, 'torreLedRojo'),
                             (0, 0.36, 159.62, 'torreLedBlanco'), (1.67, -1.67, 146.12, 'torreLedVerde'), (-1.67, 1.67, 146.12, 'torreLedAzul')):
            cilindro(mat, (x, y, z), 0.08, 0.16, lados=8)
    with zona('lejosCorona'):
        anilloCuadrado('torreCorona', dc, d - 0.1, z0 + M.FORJADO_ALTO / 2, z0 + CORONA_ALTO)
    objetos = terminar(mats)
    return objetos
