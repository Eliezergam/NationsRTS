# La torre del asentamiento para la escena 3D (docs/torre-asentamiento.md):
# la de tools/blender/torre_modelo.py, la misma que dibuja el mapa de lejos
# (hito_mapa.py), exportada a glb con su contrato.
#
#     python3 tools/blender/texturas_torre.py        # una vez: las texturas
#     blender -b --factory-startup --python tools/blender/torre_3d.py
#
# Deja en assets/batalla/torre/:
#   torre.glb        cerca (hasta unos 150 m): un objeto por material
#                    (`<material>`, o `<material>_<zona>[_n]` si pasa de unos
#                    60 000 vértices), las piezas sueltas del contrato
#                    (puertaIzq/Der, pantalla*, giro*) con su origen.
#   torre_lejos.glb  la silueta sin interior ni lo pequeño, la fachada en
#                    textura (torreFachadaLejos).
#   torre.lua        colisiones, puertas, luces, balizas, giros, entrada y
#                    camaraEntrada, en metros (x este, y norte, z arriba).
# Los materiales van sin imágenes: el juego los toma por nombre de
# assets/base/materiales (base*, sala*) y de assets/batalla/torre/materiales
# (torre*).

import os
import sys

import bpy

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import torre_modelo  # noqa: E402

RAIZ = os.path.abspath(os.path.join(AQUI, '..', '..'))
CARPETA = os.path.join(RAIZ, 'assets', 'batalla', 'torre')


def exportar(ruta):
    opciones = dict(filepath=ruta, export_format='GLB', use_selection=False, export_apply=True, export_cameras=False,
                    export_lights=False, export_yup=True)
    try:
        bpy.ops.export_scene.gltf(export_image_format='NONE', **opciones)
    except TypeError:
        bpy.ops.export_scene.gltf(**opciones)


def triangulos():
    total = 0
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            total += len(o.data.loop_triangles)
    return total


def lua(v):
    if isinstance(v, str):
        return "'%s'" % v
    if isinstance(v, float):
        texto = ('%.3f' % v).rstrip('0').rstrip('.')
        return texto if texto not in ('-0', '') else '0'
    return str(v)


def tabla(valores):
    return '{ ' + ', '.join(lua(v) for v in valores) + ' }'


def escribirLua(datos, ruta):
    lineas = [
        '-- Hecho por tools/blender/torre_3d.py (modelo de tools/blender/torre_modelo.py): no editar.',
        '-- Metros, con el pie del rascacielos en el origen: x al este, y al norte, z arriba.',
        '-- colisiones: { cx, cy, cz, hx, hy, hz } (centro y medio lado). luces: { x, y, z, r, g, b,',
        "-- alcance, tipo }. balizas: { x, y, z, r, g, b, ritmo } (destellos por segundo, 0 fija).",
        '-- puestos: { x, y, z, nx, ny, alto } centro de la pantalla de cada PC, hacia donde mira y su alto.',
        '-- giros: velocidad en rad/s alrededor del eje (el origen del objeto).',
        'return {',
        '    entrada = %s,' % tabla(datos['entrada']),
        '    camaraEntrada = %s,' % tabla(datos['camaraEntrada']),
        '    puertas = {',
    ]
    for p in datos['puertas']:
        lineas.append("        { nombre = '%s', eje = '%s', recorrido = %s }," % (p['nombre'], p['eje'], lua(float(p['recorrido']))))
    lineas.append('    },')
    lineas.append('    colisionesPuertas = {')
    for nombre, c in datos['colisionesPuertas'].items():
        lineas.append('        %s = %s,' % (nombre, tabla([float(v) for v in c])))
    lineas.append('    },')
    lineas.append('    giros = {')
    for g in datos['giros']:
        lineas.append("        { nombre = '%s', eje = '%s', velocidad = %s }," % (g['nombre'], g['eje'], lua(float(g['velocidad']))))
    lineas.append('    },')
    lineas.append('    luces = {')
    for l in datos['luces']:
        lineas.append('        %s,' % tabla([float(v) for v in l[:7]] + [l[7]]))
    lineas.append('    },')
    lineas.append('    balizas = {')
    for b in datos['balizas']:
        lineas.append('        %s,' % tabla([float(v) for v in b]))
    lineas.append('    },')
    lineas.append('    puestos = {')
    for q in datos.get('puestos', []):
        lineas.append('        %s,' % tabla([float(v) for v in q]))
    lineas.append('    },')
    lineas.append('    colisiones = {')
    for c in datos['colisiones']:
        lineas.append('        %s,' % tabla([float(v) for v in c]))
    lineas.append('    },')
    lineas.append('}')
    with open(ruta, 'w') as f:
        f.write('\n'.join(lineas) + '\n')


def main():
    os.makedirs(CARPETA, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    datos, objetos = torre_modelo.construir()
    exportar(os.path.join(CARPETA, 'torre.glb'))
    cerca = triangulos()
    nombres = sorted(o.name for o in objetos)
    mayor = max(len(o.data.vertices) for o in objetos if o.type == 'MESH')
    escribirLua(datos, os.path.join(CARPETA, 'torre.lua'))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    torre_modelo.construirLejos()
    exportar(os.path.join(CARPETA, 'torre_lejos.glb'))
    lejos = triangulos()
    print('TORRE cerca %d objetos, %d triángulos (el mayor %d vértices); lejos %d triángulos' % (len(nombres), cerca, mayor, lejos))
    print('TORRE objetos:', ' '.join(nombres))
    print('TORRE %d colisiones, %d luces, %d balizas, %d giros' % (len(datos['colisiones']), len(datos['luces']), len(datos['balizas']), len(datos['giros'])))


main()
