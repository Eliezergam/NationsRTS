# Renders de comprobación de la torre (Cycles, sin ventana, 4 hilos). Una escena
# construida con torre_modelo.construir() y varias cámaras:
#
#     blender -b --factory-startup --python tools/blender/torre_render.py -- carpeta nombre:x,y,z:ox,oy,oz:lente ...
#
# Cada cámara: nombre, posición, punto al que mira (m) y lente (mm). Salen PNG en carpeta.

import math
import os
import sys
import time

import bpy
from mathutils import Vector

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import torre_modelo  # noqa: E402


def main():
    args = sys.argv[sys.argv.index('--') + 1:]
    carpeta = args[0]
    muestras = int(os.environ.get('MUESTRAS', '48'))
    ancho = int(os.environ.get('ANCHO', '1280'))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    t0 = time.time()
    datos, objetos = torre_modelo.construir()
    print('RENDER construida en %.1f s' % (time.time() - t0))
    escena = bpy.context.scene
    escena.render.engine = 'CYCLES'
    escena.cycles.samples = muestras
    escena.cycles.use_denoising = True
    escena.cycles.max_bounces = 6
    escena.cycles.transmission_bounces = 8
    escena.render.threads_mode = 'FIXED'
    escena.render.threads = 4
    escena.render.resolution_x = ancho
    escena.render.resolution_y = int(ancho * 9 / 16)
    escena.view_settings.view_transform = 'Standard'
    # Las luces del contrato (torre.lua) como luces puntuales, como las pone el
    # juego, y las pantallas encendidas (en el juego llevan la imagen viva).
    for x, y, z, r, g, b, alcance, tipo in datos['luces']:
        if tipo in ('techo', 'pantalla'):
            ld = bpy.data.lights.new('luz', 'POINT')
            ld.color = (r, g, b)
            ld.energy = 30.0 if tipo == 'techo' else 40.0
            ld.shadow_soft_size = 0.3
            lo = bpy.data.objects.new('luz', ld)
            escena.collection.objects.link(lo)
            lo.location = (x, y, z)
    pantalla = bpy.data.materials.get('torrePantalla')
    if pantalla is not None:
        bsdf = next(n for n in pantalla.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        bsdf.inputs['Emission Color'].default_value = (0.1, 0.3, 0.7, 1)
        bsdf.inputs['Emission Strength'].default_value = 1.2
    if os.environ.get('SIN_VIDRIO'):
        for o in objetos:
            if o.name.startswith('torreVidrio'):
                o.hide_render = True
    sol = bpy.data.lights.new('sol', 'SUN')
    sol.energy = 3.0
    o = bpy.data.objects.new('sol', sol)
    escena.collection.objects.link(o)
    o.rotation_euler = (math.radians(50), 0, math.radians(-30))
    mundo = bpy.data.worlds.new('cielo')
    mundo.use_nodes = True
    fondo = next(n for n in mundo.node_tree.nodes if n.type == 'BACKGROUND')
    fondo.inputs['Color'].default_value = (0.55, 0.7, 0.95, 1)
    fondo.inputs['Strength'].default_value = 0.8
    escena.world = mundo
    cd = bpy.data.cameras.new('cam')
    cam = bpy.data.objects.new('cam', cd)
    escena.collection.objects.link(cam)
    escena.camera = cam
    for spec in args[1:]:
        nombre, pos, mira, lente = spec.split(':')
        p = Vector([float(v) for v in pos.split(',')])
        m = Vector([float(v) for v in mira.split(',')])
        cam.location = p
        cam.rotation_euler = (m - p).to_track_quat('-Z', 'Y').to_euler()
        cd.lens = float(lente)
        cd.clip_start = 0.05
        cd.clip_end = 600
        escena.render.filepath = os.path.join(carpeta, nombre + '.png')
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print('RENDER %s en %.1f s' % (nombre, time.time() - t0))


main()
