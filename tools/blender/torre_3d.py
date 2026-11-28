# La torre del asentamiento para la escena 3D del sitio (batalla/dream/
# torre_sitio.lua): la misma que el mapa dibuja de lejos (hito_mapa.py, que
# este script carga para construirla igual), con los materiales de la
# biblioteca de la casa por nombre y exportada a glb.
#
#     blender -b --factory-startup --python tools/blender/torre_3d.py
#
# Deja assets/batalla/torre/torre.glb: un objeto por material (`base*` de
# assets/base/materiales, y `torreCorona`, que el juego pinta del color del
# país), en metros, con el pie del rascacielos en el origen. Ejes de Blender:
# X al este, Y al norte, Z arriba (el glTF sale con Y arriba y Z al sur, como
# la escena de 3Dream).
#
# Por dentro, de momento, solo el suelo del vestíbulo y el núcleo: la sala de
# control irá en el paso siguiente.

import importlib.util
import math
import os

import bmesh
import bpy

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, '..', '..'))
DESTINO = os.path.join(RAIZ, 'assets', 'batalla', 'torre', 'torre.glb')
REPETICION = 4.0  # m por repetición de las texturas de la biblioteca


def cargarHito():
    spec = importlib.util.spec_from_file_location('hito_mapa', os.path.join(AQUI, 'hito_mapa.py'))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def liso(nombre, color, rugosidad=0.6, metal=0.0):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = rugosidad
    bsdf.inputs['Metallic'].default_value = metal
    return m


def materiales():
    """Los de hito_mapa.py con el nombre de la biblioteca de la casa."""
    # Cristal propio (el de la biblioteca sale casi negro en la torre): azul
    # grisáceo y liso, que refleja el cielo como en el render del mapa.
    vidrio = liso('torreVidrio', (0.36, 0.46, 0.56), 0.12, 0.65)
    acero = liso('baseAcero', (0.72, 0.74, 0.76), 0.32, 0.85)
    hormigon = liso('baseHormigon', (0.78, 0.75, 0.7), 0.7)
    return {
        'vidrio': vidrio,
        'aluminio': acero,
        'piedra': hormigon,
        'plaza': liso('baseLosa', (0.62, 0.61, 0.58), 0.8),
        'corona': liso('torreCorona', (0.92, 0.92, 0.92), 0.35, 0.2),
        'maquinas': acero,
        'cesped': liso('baseCesped', (0.3, 0.52, 0.18), 0.9),
        'puerta': vidrio,
    }


def interior(mats):
    """Suelo del vestíbulo y núcleo (para que tras el vidrio no se vea vacío)."""
    hito = cargarHito.modulo
    hito.caja('vestibulo_suelo', 63, 63, 0.2, 0, 0, 2.0, mats['piedra'], chaflan=0)
    hito.caja('vestibulo_techo', 63, 63, 0.3, 0, 0, 7.7, mats['piedra'], chaflan=0)
    hito.caja('nucleo', 30, 30, 5.7, 0, 0, 2.2, mats['piedra'], chaflan=0.3)


def cajaUv(o):
    """UV de caja: cada cara toma los dos ejes de su plano, en repeticiones
    de REPETICION m."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    capa = bm.loops.layers.uv.verify()
    for cara in bm.faces:
        n = cara.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for bucle in cara.loops:
            p = o.matrix_world @ bucle.vert.co
            if ax == 0:
                u, v = p.y, p.z
            elif ax == 1:
                u, v = p.x, p.z
            else:
                u, v = p.x, p.y
            bucle[capa].uv = (u / REPETICION, v / REPETICION)
    bm.to_mesh(o.data)
    bm.free()


def unirPorMaterial():
    """Aplica modificadores y deja un objeto por material."""
    bpy.ops.object.select_all(action='DESELECT')
    for o in list(bpy.data.objects):
        if o.type != 'MESH':
            continue
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        bpy.ops.object.convert(target='MESH')
        o.select_set(False)
    grupos = {}
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.data.materials:
            grupos.setdefault(o.data.materials[0].name, []).append(o)
    for nombre, lista in grupos.items():
        bpy.ops.object.select_all(action='DESELECT')
        for o in lista:
            o.select_set(True)
        bpy.context.view_layer.objects.active = lista[0]
        bpy.ops.object.join()
        unido = bpy.context.object
        unido.name = nombre
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        cajaUv(unido)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    hito = cargarHito()
    cargarHito.modulo = hito
    mats = materiales()
    hito.construir(mats)
    # Fuera el suelo que recogía la sombra del render del mapa.
    bpy.data.objects.remove(bpy.data.objects['suelo'], do_unlink=True)
    interior(mats)
    unirPorMaterial()
    os.makedirs(os.path.dirname(DESTINO), exist_ok=True)
    opciones = dict(filepath=DESTINO, export_format='GLB', use_selection=False, export_apply=True, export_cameras=False, export_lights=False)
    try:
        bpy.ops.export_scene.gltf(export_image_format='NONE', **opciones)
    except TypeError:
        bpy.ops.export_scene.gltf(**opciones)
    caras = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == 'MESH')
    print('TORRE exportada', DESTINO, len(bpy.data.objects), 'objetos', caras, 'caras')


main()
