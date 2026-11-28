# El hito de la ciudad para el mapa 2D de lejos (zoom semántico,
# mundo/ciudades.lua): un rascacielos modelado con detalle (zócalo
# escalonado, fuste de cristal con esquinas redondeadas, forjados y montantes,
# retranqueos, corona con el color del país, maquinaria y aguja), visto con el
# ángulo de la vista isométrica del mapa (mundo/iso.lua: 2:1, elevación 30°,
# a 45°) y con su sombra en el suelo.
#
#     blender -b --factory-startup --python tools/blender/hito_mapa.py
#
# Deja en assets/mapa/hito/:
#   hito.png    el edificio con su sombra (fondo transparente)
#   corona.png  solo la corona, en blanco con su luz, tapada por lo que tenga
#               delante: el juego la tiñe con el color del país encima
#   indice.lua  { ancho, alto, anclaX, anclaY (px del pie, el punto 0,0,0),
#                 pxPorUnidad (px por unidad de la cámara), alto (m) }
#
# Medidas en metros reales (un rascacielos de unos 165 m con la aguja); el
# juego lo agranda para que se lea de lejos (Ciudades.hito.agrandar).

import math
import os

import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
DESTINO = os.path.join(RAIZ, 'assets', 'mapa', 'hito')
MATERIALES = os.path.join(RAIZ, 'assets', 'base', 'materiales')
PX_POR_UNIDAD = 4.5  # px de la imagen por metro de la cámara
MUESTRAS = 96
ALTO_PISO = 4.2


# Materiales --------------------------------------------------------------------------------

def textura(nodos, nombre, archivo, color=True):
    ruta = os.path.join(MATERIALES, nombre, archivo)
    imagen = bpy.data.images.load(ruta, check_existing=True)
    if not color:
        imagen.colorspace_settings.name = 'Non-Color'
    n = nodos.new('ShaderNodeTexImage')
    n.image = imagen
    return n


def material(nombre, base, rugosidad, metal=0.0, carpeta=None, escala=1.0, normal=0.4):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    nodos = m.node_tree.nodes
    enlaces = m.node_tree.links
    bsdf = next(n for n in nodos if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = (*base, 1)
    bsdf.inputs['Roughness'].default_value = rugosidad
    bsdf.inputs['Metallic'].default_value = metal
    if carpeta:
        # Textura real de la casa (Poly Haven, CC0) en coordenadas de caja,
        # multiplicada por el color: conserva su grano sin cambiar el tono.
        coord = nodos.new('ShaderNodeTexCoord')
        mapeo = nodos.new('ShaderNodeMapping')
        mapeo.inputs['Scale'].default_value = (escala, escala, escala)
        enlaces.new(coord.outputs['Object'], mapeo.inputs['Vector'])
        albedo = textura(nodos, carpeta, 'albedo.jpg')
        albedo.projection = 'BOX'
        albedo.projection_blend = 0.3
        enlaces.new(mapeo.outputs['Vector'], albedo.inputs['Vector'])
        mezcla = nodos.new('ShaderNodeMix')
        mezcla.data_type = 'RGBA'
        mezcla.blend_type = 'MULTIPLY'
        mezcla.inputs['Factor'].default_value = 0.65
        mezcla.inputs['A'].default_value = (*base, 1)
        enlaces.new(albedo.outputs['Color'], mezcla.inputs['B'])
        enlaces.new(mezcla.outputs['Result'], bsdf.inputs['Base Color'])
        mapaNormal = textura(nodos, carpeta, 'normal.jpg', color=False)
        mapaNormal.projection = 'BOX'
        mapaNormal.projection_blend = 0.3
        enlaces.new(mapeo.outputs['Vector'], mapaNormal.inputs['Vector'])
        nodoNormal = nodos.new('ShaderNodeNormalMap')
        nodoNormal.inputs['Strength'].default_value = normal
        enlaces.new(mapaNormal.outputs['Color'], nodoNormal.inputs['Color'])
        enlaces.new(nodoNormal.outputs['Normal'], bsdf.inputs['Normal'])
    return m


def materiales():
    return {
        # Muro cortina: cristal azulado que refleja el cielo.
        'vidrio': material('vidrio', (0.10, 0.16, 0.22), 0.07, metal=0.75),
        # Forjados, montantes y remates: aluminio claro.
        'aluminio': material('aluminio', (0.72, 0.74, 0.76), 0.32, metal=0.85, carpeta='baseAcero', escala=0.25, normal=0.2),
        # Zócalo y plaza: hormigón claro y piedra.
        'piedra': material('piedra', (0.78, 0.75, 0.70), 0.7, carpeta='baseHormigon', escala=0.12),
        'plaza': material('plaza', (0.62, 0.61, 0.58), 0.8, carpeta='baseLosa', escala=0.05),
        # La corona: blanca, el juego la tiñe con el color del país.
        'corona': material('corona', (0.92, 0.92, 0.92), 0.35, metal=0.2),
        'maquinas': material('maquinas', (0.42, 0.44, 0.46), 0.5, metal=0.6, carpeta='baseAcero', escala=0.4),
        'cesped': material('cesped', (0.30, 0.52, 0.18), 0.9, carpeta='baseCesped', escala=0.1),
        'puerta': material('puerta', (0.03, 0.04, 0.05), 0.05, metal=0.8),
    }


# Geometría ---------------------------------------------------------------------------------

def bisel(o, ancho, segmentos=3):
    m = o.modifiers.new('bisel', 'BEVEL')
    m.width = ancho
    m.segments = segmentos
    m.limit_method = 'ANGLE'
    o.modifiers.new('normales', 'WEIGHTED_NORMAL').keep_sharp = True


def caja(nombre, ancho, fondo, alto, x, y, z, mat, chaflan=0.15, segmentos=3):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + alto / 2))
    o = bpy.context.object
    o.name = nombre
    o.scale = (ancho, fondo, alto)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    if chaflan > 0:
        bisel(o, chaflan, segmentos)
    bpy.ops.object.shade_smooth()
    return o


def cilindro(nombre, radio, alto, x, y, z, mat, radioArriba=None, lados=64):
    bpy.ops.mesh.primitive_cone_add(vertices=lados, radius1=radio, radius2=radioArriba if radioArriba is not None else radio,
                                    depth=alto, location=(x, y, z + alto / 2))
    o = bpy.context.object
    o.name = nombre
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    return o


def tramoTorre(nombre, lado, z0, z1, mats, radioEsquina):
    """Un tramo del fuste: cristal con esquinas redondeadas, un forjado de
    aluminio en cada piso que sobresale y montantes verticales en cada cara."""
    alto = z1 - z0
    nucleo = caja(nombre, lado, lado, alto, 0, 0, z0, mats['vidrio'], chaflan=radioEsquina, segmentos=8)
    # Forjados: una banda por piso (array hacia arriba).
    banda = caja(nombre + '_forjado', lado + 0.6, lado + 0.6, 0.55, 0, 0, z0 + ALTO_PISO - 0.3, mats['aluminio'],
                 chaflan=radioEsquina + 0.3, segmentos=8)
    pisos = max(1, int(alto / ALTO_PISO) - 1)
    arr = banda.modifiers.new('pisos', 'ARRAY')
    arr.use_relative_offset = False
    arr.use_constant_offset = True
    arr.constant_offset_displace = (0, 0, ALTO_PISO)
    arr.count = pisos
    banda.modifiers.move(len(banda.modifiers) - 1, 0)
    # Montantes: aletas finas cada 3 m en el tramo recto de cada cara.
    paso = 3.0
    recto = lado - 2 * radioEsquina
    n = max(2, int(recto / paso) + 1)
    for cara in range(4):
        ang = cara * math.pi / 2
        # Sin los de los extremos: asomarían por la curva de la esquina.
        for k in range(1, n - 1):
            t = -recto / 2 + recto * k / (n - 1)
            px, py = lado / 2 + 0.2, t
            x = px * math.cos(ang) - py * math.sin(ang)
            y = px * math.sin(ang) + py * math.cos(ang)
            aleta = caja('%s_montante_%d_%d' % (nombre, cara, k), 0.45, 0.25, alto - 0.2, x, y, z0 + 0.1, mats['aluminio'],
                         chaflan=0.06, segmentos=2)
            aleta.rotation_euler.z = ang
    # Remate de aluminio arriba del tramo.
    caja(nombre + '_remate', lado + 1.2, lado + 1.2, 1.2, 0, 0, z1 - 0.6, mats['aluminio'], chaflan=radioEsquina + 0.6, segmentos=8)
    return nucleo


def entrada(mats):
    """Entrada en la cara sur del zócalo (-Y de Blender, +y del mapa: la
    que mira a la cámara del mapa y al portón sur): escalinata hasta el
    suelo del vestíbulo (2 m), marquesina de aluminio sobre pilares y dos
    puertas de vidrio oscuro con su marco."""
    cara = -34.0
    # Escalinata: 8 peldaños de 25 cm de alto y 40 cm de huella.
    for k in range(8):
        alto = 0.25 * (k + 1)
        fondo = 0.4 * (8 - k)
        caja('peldano_%d' % k, 18, fondo, alto, 0, cara - fondo / 2, 0, mats['piedra'], chaflan=0.03, segmentos=2)
    # Marquesina sobre la puerta.
    caja('marquesina', 20, 7, 0.5, 0, -33.5, 7.2, mats['aluminio'], chaflan=0.15)
    for x in (-9, 9):
        cilindro('pilar_entrada_%d' % x, 0.35, 5.2, x, -36.4, 2.0, mats['aluminio'])
    # Puertas: marco de aluminio y hojas de vidrio oscuro, a ras de la fachada.
    caja('marco_puerta', 10.6, 0.5, 4.6, 0, -32.2, 2.0, mats['aluminio'], chaflan=0.08)
    for x in (-2.6, 2.6):
        caja('hoja_puerta_%d' % int(x), 4.8, 0.3, 4.2, x, -32.45, 2.0, mats['puerta'], chaflan=0.04, segmentos=2)


def construir(mats):
    # Plaza con césped en las esquinas.
    caja('plaza', 96, 96, 0.6, 0, 0, -0.3, mats['plaza'], chaflan=0.3)
    for sx in (-1, 1):
        for sy in (-1, 1):
            caja('cesped_%d_%d' % (sx, sy), 20, 20, 0.5, sx * 36, sy * 36, 0, mats['cesped'], chaflan=0.2)
    # Zócalo escalonado: piedra con una banda de cristal en planta baja.
    caja('zocalo1', 68, 68, 2.0, 0, 0, 0, mats['piedra'], chaflan=0.4)
    caja('zocalo_vidrio', 64, 64, 6.0, 0, 0, 2.0, mats['vidrio'], chaflan=1.5, segmentos=6)
    entrada(mats)
    caja('zocalo2', 66, 66, 1.4, 0, 0, 8.0, mats['piedra'], chaflan=0.5)
    caja('zocalo3', 54, 54, 6.0, 0, 0, 9.4, mats['piedra'], chaflan=1.2, segmentos=4)
    caja('zocalo3_vidrio', 54.4, 54.4, 3.0, 0, 0, 10.8, mats['vidrio'], chaflan=1.3, segmentos=4)
    caja('zocalo_cornisa', 56, 56, 1.0, 0, 0, 15.4, mats['aluminio'], chaflan=0.4)
    # Fuste en tres tramos que se retranquean.
    tramoTorre('fuste1', 34, 16.4, 82, mats, 4.0)
    tramoTorre('fuste2', 28, 82, 114, mats, 3.6)
    tramoTorre('fuste3', 22, 114, 134, mats, 3.0)
    # Corona con el color del país.
    corona = caja('corona', 23.5, 23.5, 7.0, 0, 0, 134, mats['corona'], chaflan=3.2, segmentos=8)
    caja('corona_remate', 24.5, 24.5, 0.8, 0, 0, 141, mats['aluminio'], chaflan=3.4, segmentos=8)
    # Azotea: maquinaria y helipuerto.
    caja('azotea', 20, 20, 1.0, 0, 0, 141.8, mats['piedra'], chaflan=2.5, segmentos=6)
    caja('maquina1', 6, 4, 2.6, -5, -4, 142.8, mats['maquinas'], chaflan=0.25)
    caja('maquina2', 4, 6, 2.0, 5, 4, 142.8, mats['maquinas'], chaflan=0.25)
    for k in range(3):
        cilindro('ventilador_%d' % k, 0.9, 1.2, -6 + k * 2.2, 4, 142.8, mats['aluminio'])
    # Aguja con anillos.
    cilindro('aguja_base', 2.2, 4.0, 0, 0, 142.8, mats['aluminio'], radioArriba=1.6)
    cilindro('aguja', 0.9, 24.0, 0, 0, 146.8, mats['aluminio'], radioArriba=0.18)
    for k, (z, r) in enumerate(((150.0, 1.4), (155.0, 1.1), (160.0, 0.8))):
        bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.16, major_segments=48, minor_segments=12, location=(0, 0, z))
        o = bpy.context.object
        o.name = 'anillo_%d' % k
        o.data.materials.append(mats['aluminio'])
        bpy.ops.object.shade_smooth()
    # Suelo que recibe la sombra (solo la sombra sale en la imagen).
    bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, -0.32))
    suelo = bpy.context.object
    suelo.name = 'suelo'
    suelo.is_shadow_catcher = True
    return corona


# Escena ------------------------------------------------------------------------------------

def camara():
    escena = bpy.context.scene
    datos = bpy.data.cameras.new('cam')
    datos.type = 'ORTHO'
    cam = bpy.data.objects.new('cam', datos)
    escena.collection.objects.link(cam)
    # Mira desde el lado (+x, +y del mapa) = (+X, -Y de Blender), 30° arriba.
    elev = math.radians(30)
    d = 800
    h = d * math.cos(elev)
    centro = mathutils.Vector((0, 0, 70))
    cam.location = centro + mathutils.Vector((h / math.sqrt(2), -h / math.sqrt(2), d * math.sin(elev)))
    cam.rotation_euler = (centro - cam.location).to_track_quat('-Z', 'Y').to_euler()
    escena.camera = cam
    return cam


def encuadrar(cam, puntos):
    """Ajusta la cámara a los puntos (con margen) a PX_POR_UNIDAD px por m."""
    escena = bpy.context.scene
    bpy.context.view_layer.update()
    inv = cam.matrix_world.inverted()
    loc = [inv @ p for p in puntos]
    x0, x1 = min(p.x for p in loc), max(p.x for p in loc)
    y0, y1 = min(p.y for p in loc), max(p.y for p in loc)
    margen = 4
    x0, x1, y0, y1 = x0 - margen, x1 + margen, y0 - margen, y1 + margen
    ancho, alto = x1 - x0, y1 - y0
    escena.render.resolution_x = int(math.ceil(ancho * PX_POR_UNIDAD))
    escena.render.resolution_y = int(math.ceil(alto * PX_POR_UNIDAD))
    cam.data.ortho_scale = max(ancho, alto)
    # Centrar con el desplazamiento de la cámara (en fracciones del lado mayor).
    lado = max(ancho, alto)
    cam.data.shift_x = (x0 + x1) / 2 / lado
    cam.data.shift_y = (y0 + y1) / 2 / lado


def luz():
    sol = bpy.data.lights.new('sol', 'SUN')
    sol.energy = 4.5
    sol.angle = math.radians(3)
    o = bpy.data.objects.new('sol', sol)
    bpy.context.scene.collection.objects.link(o)
    # La luz del mapa viene de arriba a la izquierda de la pantalla (como el avión).
    o.rotation_euler = (math.radians(40), 0, math.radians(-120))
    mundo = bpy.data.worlds.new('cielo')
    mundo.use_nodes = True
    nodos = mundo.node_tree.nodes
    enlaces = mundo.node_tree.links
    fondo = next(n for n in nodos if n.type == 'BACKGROUND')
    # Cielo en degradado (más claro abajo) para que el cristal tenga reflejo.
    coord = nodos.new('ShaderNodeTexCoord')
    sep = nodos.new('ShaderNodeSeparateXYZ')
    rampa = nodos.new('ShaderNodeValToRGB')
    rampa.color_ramp.elements[0].color = (0.85, 0.88, 0.9, 1)
    rampa.color_ramp.elements[1].position = 0.6
    rampa.color_ramp.elements[1].color = (0.32, 0.5, 0.78, 1)
    enlaces.new(coord.outputs['Generated'], sep.inputs[0])
    enlaces.new(sep.outputs['Z'], rampa.inputs['Fac'])
    enlaces.new(rampa.outputs['Color'], fondo.inputs['Color'])
    fondo.inputs['Strength'].default_value = 0.9
    bpy.context.scene.world = mundo


def ajustesRender():
    escena = bpy.context.scene
    escena.render.engine = 'CYCLES'
    escena.cycles.samples = MUESTRAS
    escena.cycles.use_denoising = True
    escena.render.threads_mode = 'FIXED'
    escena.render.threads = 4
    escena.render.film_transparent = True
    escena.render.image_settings.file_format = 'PNG'
    escena.render.image_settings.color_mode = 'RGBA'
    escena.view_settings.view_transform = 'Standard'


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(DESTINO, exist_ok=True)
    mats = materiales()
    corona = construir(mats)
    cam = camara()
    luz()
    ajustesRender()
    # Encuadre: el edificio y lo que alcanza su sombra (el sol a 40°).
    puntos = []
    for o in bpy.context.scene.objects:
        if o.type == 'MESH' and o.name != 'suelo':
            for v in o.bound_box:
                puntos.append(o.matrix_world @ mathutils.Vector(v))
    # Hacia donde va la luz (el -Z del sol): cada punto alto se proyecta en el suelo.
    bpy.context.view_layer.update()
    rayo = bpy.data.objects['sol'].matrix_world.to_3x3() @ mathutils.Vector((0, 0, -1))
    for p in list(puntos):
        if p.z > 1:
            t = p.z / -rayo.z
            puntos.append(mathutils.Vector((p.x + rayo.x * t, p.y + rayo.y * t, 0)))
    encuadrar(cam, puntos)
    escena = bpy.context.scene
    escena.render.filepath = os.path.join(DESTINO, 'hito.png')
    bpy.ops.render.render(write_still=True)
    # La corona sola: lo demás tapa pero no se ve (holdout), la sombra fuera.
    bpy.data.objects['suelo'].hide_render = True
    for o in escena.objects:
        if o.type == 'MESH' and o != corona:
            o.is_holdout = True
    escena.render.filepath = os.path.join(DESTINO, 'corona.png')
    bpy.ops.render.render(write_still=True)
    # Índice: el pie (0, 0, 0) en px de la imagen.
    u = world_to_camera_view(escena, cam, mathutils.Vector((0, 0, 0)))
    ancho, alto = escena.render.resolution_x, escena.render.resolution_y
    with open(os.path.join(DESTINO, 'indice.lua'), 'w') as f:
        f.write('-- Hecho por tools/blender/hito_mapa.py: no editar.\n')
        f.write('return {\n')
        f.write('    ancho = %d,\n' % ancho)
        f.write('    alto = %d,\n' % alto)
        f.write('    anclaX = %.2f,\n' % (u.x * ancho))
        f.write('    anclaY = %.2f,\n' % ((1 - u.y) * alto))
        f.write('    pxPorUnidad = %.4f,\n' % PX_POR_UNIDAD)
        f.write('    altoMetros = 167,\n')
        f.write('}\n')
    print('HITO %d x %d px, pie en %.1f, %.1f' % (ancho, alto, u.x * ancho, (1 - u.y) * alto))


# Solo al correr este script (torre_3d.py lo carga para construir la misma torre).
if __name__ == '__main__':
    main()
