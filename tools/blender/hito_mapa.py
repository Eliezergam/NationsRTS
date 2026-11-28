# El hito de la ciudad para el mapa 2D de lejos (zoom semántico,
# mundo/ciudades.lua): la torre del asentamiento, la misma de
# tools/blender/torre_modelo.py que se ve de cerca en la batalla (plaza,
# zócalo con la entrada, fuste de cristal con montantes y forjados, corona con
# el color del país, azotea con máquinas y antena), vista con el ángulo de la
# vista isométrica del mapa (mundo/iso.lua: 2:1, elevación 30°, a 45°) y con su
# sombra en el suelo. Sin el interior de la planta baja (no se ve a esa escala).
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
import sys

import bpy
import mathutils
import numpy as np
from bpy_extras.object_utils import world_to_camera_view

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import torre_modelo  # noqa: E402

RAIZ = os.path.abspath(os.path.join(AQUI, '..', '..'))
DESTINO = os.path.join(RAIZ, 'assets', 'mapa', 'hito')
PX_POR_UNIDAD = 4.5  # px de la imagen por metro de la cámara
MUESTRAS = 96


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
    """Ajusta la cámara a los puntos (array de n x 3, con margen) a
    PX_POR_UNIDAD px por m."""
    escena = bpy.context.scene
    bpy.context.view_layer.update()
    inv = np.array(cam.matrix_world.inverted())
    loc = puntos @ inv[:3, :3].T + inv[:3, 3]
    x0, x1 = float(loc[:, 0].min()), float(loc[:, 0].max())
    y0, y1 = float(loc[:, 1].min()), float(loc[:, 1].max())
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


def verticesDelMundo():
    """Todos los vértices de la torre en coordenadas del mundo (no las cajas
    de los objetos, que por ser uno por material abarcan toda la torre)."""
    bpy.context.view_layer.update()
    trozos = []
    for o in bpy.context.scene.objects:
        if o.type == 'MESH' and o.name != 'suelo':
            n = len(o.data.vertices)
            a = np.empty(n * 3, dtype=np.float32)
            o.data.vertices.foreach_get('co', a)
            m = np.array(o.matrix_world)
            trozos.append(a.reshape(n, 3) @ m[:3, :3].T + m[:3, 3])
    return np.concatenate(trozos)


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
    escena.cycles.transmission_bounces = 8
    escena.cycles.max_bounces = 8
    escena.render.threads_mode = 'FIXED'
    escena.render.threads = 4
    escena.render.film_transparent = True
    escena.render.image_settings.file_format = 'PNG'
    escena.render.image_settings.color_mode = 'RGBA'
    escena.view_settings.view_transform = 'Standard'


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(DESTINO, exist_ok=True)
    datos, objetos = torre_modelo.construir(interior=False)
    # La corona: lo que lleva el material del color del país.
    corona = [o for o in objetos if o.data.materials and o.data.materials[0].name == 'torreCorona']
    # Suelo que recibe la sombra (solo la sombra sale en la imagen).
    bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, -0.01))
    suelo = bpy.context.object
    suelo.name = 'suelo'
    suelo.is_shadow_catcher = True
    cam = camara()
    luz()
    ajustesRender()
    # Encuadre: el edificio y lo que alcanza su sombra (el sol a 40°).
    puntos = verticesDelMundo()
    # Hacia donde va la luz (el -Z del sol): cada punto alto se proyecta en el suelo.
    bpy.context.view_layer.update()
    rayo = np.array(bpy.data.objects['sol'].matrix_world.to_3x3() @ mathutils.Vector((0, 0, -1)))
    altos = puntos[puntos[:, 2] > 1]
    t = altos[:, 2:3] / -rayo[2]
    sombras = altos + rayo * t
    sombras[:, 2] = 0
    puntos = np.concatenate([puntos, sombras])
    encuadrar(cam, puntos)
    escena = bpy.context.scene
    escena.render.filepath = os.path.join(DESTINO, 'hito.png')
    bpy.ops.render.render(write_still=True)
    # La corona sola: lo demás tapa pero no se ve (holdout), la sombra fuera.
    bpy.data.objects['suelo'].hide_render = True
    for o in escena.objects:
        if o.type == 'MESH' and o not in corona:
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
