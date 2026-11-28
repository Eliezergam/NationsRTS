# Medidas de la torre del asentamiento (docs/torre-asentamiento.md), en
# metros. Python puro: lo leen torre_modelo.py (Blender) y texturas_torre.py
# (python3), para que la fachada de lejos (una textura) y la de cerca (la
# rejilla en geometría) midan lo mismo.
#
# Muro cortina de montantes y travesaños con tapa exterior (sistema «stick»):
#   * módulo de 1,2 a 1,5 m de ancho y altura de piso a piso de 3,6 a 4,2 m
#     en torres de oficinas; vidrio aislante de 1" (25 mm: dos hojas de 6 mm
#     con 12 mm de cámara) en la zona de visión y vidrio o panel opaco en el
#     antepecho, que tapa el canto del forjado y el plénum (Wikipedia,
#     «Curtain wall (architecture)», apartados Infills y Firestopping,
#     consultado el 28-nov-2026);
#   * perfiles de aluminio extruido: vista de 50 a 65 mm (Schüco FW 50+ y
#     FW 60+: 50 y 60 mm; Kawneer 1600 Wall System 1: 2-1/2" = 63,5 mm) y
#     fondo de 150 a 190 mm (Kawneer 1600: 6" y 7-1/2"); la tapa exterior
#     sale de 40 a 60 mm del vidrio, con las juntas de goma (EPDM) vistas a
#     cada lado. Las fichas de Schüco y Kawneer no se pudieron descargar
#     (sus webs se cargan con JavaScript): esas cifras son las de sus
#     catálogos tal como se conocen, no comprobadas en línea hoy.

ALTO_PISO = 4.2          # m de piso a piso del fuste
PIE_FUSTE = 16.4         # z del primer piso del fuste (encima de la cornisa del zócalo)

# Tramos del fuste: (lado, piso inicial, piso final). z = PIE_FUSTE + piso * ALTO_PISO.
# 16,4 -> 83,6 -> 117,2 -> 134,0 m.
TRAMOS = (
    (34.0, 0, 16),
    (28.0, 16, 24),
    (22.0, 24, 28),
)
MODULO = 1.5             # m de ancho del módulo pedido; cada cara se reparte en módulos enteros

# Perfiles (m).
TAPA_VISTA = 0.065       # ancho de la tapa del montante (cara vista)
TAPA_SALE = 0.055        # lo que sale la tapa del montante por fuera del vidrio
TRAVESANO_VISTA = 0.065
TRAVESANO_SALE = 0.040   # los travesaños salen menos: no se tocan las caras con el montante
CUERPO_FONDO = 0.180     # fondo del montante por dentro del vidrio
CUERPO_ANCHO = 0.065
JUNTA = 0.010            # junta de goma vista a cada lado de la tapa
ESQUINA = 0.20           # poste de esquina (cuadrado) y su bisel
ESQUINA_BISEL = 0.025

# Bandas de cada piso, medidas desde el nivel del forjado.
FORJADO_ALTO = 0.36      # banda de aluminio que marca el forjado (tapa el canto)
FORJADO_SALE = 0.085
ANTEPECHO_ALTO = 0.85    # antepecho opaco encima de la banda del forjado
# Visión: de FORJADO_ALTO / 2 + ANTEPECHO_ALTO hasta ALTO_PISO - FORJADO_ALTO / 2.


def modulosCara(lado):
    """Número de módulos de una cara de `lado` m (sin los postes de esquina)."""
    return max(1, round((lado - 2 * ESQUINA) / MODULO))


def anchoModulo(lado):
    return (lado - 2 * ESQUINA) / modulosCara(lado)


def zPiso(piso):
    return PIE_FUSTE + piso * ALTO_PISO


# Zócalo y planta baja.
ZOCALO_LADO = 68.0
SUELO_VESTIBULO = 2.0    # 8 peldaños de 25 cm
ALTO_VESTIBULO = 6.0     # de suelo a forjado
VESTIBULO_LADO = 64.0
FALSO_TECHO = 5.6        # m sobre el suelo del vestíbulo (plénum de 0,4 m)

# Puertas automáticas (contrato): hojas de 2,4 m que corren 2,4 m en X.
PUERTA_HOJA = 2.4
PUERTA_ALTO = 3.0

# Altura total con la aguja.
ALTO_TOTAL = 167.0
