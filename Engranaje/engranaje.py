"""Engranaje 32 dientes: genera el solido 3D en AutoCAD (COM) y exporta DWG, STL y 3MF.
Requiere AutoCAD abierto. Medidas en mm. Cambiar los valores de abajo y volver a ejecutar."""
import math, os, struct, time, zipfile
import pythoncom, win32com.client
from win32com.client import VARIANT

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos")
os.makedirs(OUT, exist_ok=True)

# --- Engranaje
Z, DE, ANCHO, PHI = 32, 68.1, 4.7, math.radians(20)
M = DE / (Z + 2)                       # modulo (~2)
# --- Cupula
D_CUP, R_CUP, ALTO_TOTAL = 43.4, 8.0, 28.3     # R_CUP estimado de las fotos
D_CAV, P_CAV, R_CAV = 38.0, 22.6, 5.5          # R_CAV estimado
D_RES, D_RES_SUP, H_RES = 17.1, 14.5, 2.8      # resalte; D_RES_SUP estimado
D_ARO, ANCHO_ARO, H_ARO = 53.1, 2.0, 0.7       # ANCHO_ARO estimado
CORTE_ARO = 62.0                       # grados sin aro frente a la saliente (estimado de la foto)
# --- Saliente lateral
SAL, ALTO_SAL, ANCHO_SAL = 2.5, 4.5, 15.8
Z_SAL = ANCHO + 7.8 + ALTO_SAL / 2     # arranca a 7,8 de la base de la cupula (cara del engranaje)
# --- Agujeros y barra
D_LAT, Z_LAT, P_LAT = 10.8, 16.4, 31.5
D_TOR, D_FRES, P_FRES = 4.0, 8.5, 3.7          # P_FRES medido
ANCHO_BARRA = 14.5
MACIZA = os.environ.get("MACIZA", "1") == "1"                         # True: cupula rellena; False: con cavidad y barra
NOMBRE = "engranaje_macizo" if MACIZA else "engranaje"

Z_CUP = ALTO_TOTAL - H_RES             # techo de la cupula


def com(f, *a):
    """AutoCAD rechaza llamadas mientras esta ocupado: reintentar."""
    for i in range(50):
        try:
            return f(*a)
        except (pythoncom.com_error, AttributeError) as e:
            if getattr(e, "hresult", -2147418111) not in (-2147418111, -2147417846) or i == 49:
                raise
            time.sleep(0.3)


def R8(v):
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(x) for x in v])


def OBJ(v):
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, v)


acad = win32com.client.GetActiveObject("AutoCAD.Application")
doc = com(lambda: acad.Documents.Add())
ms = com(lambda: doc.ModelSpace)


def region(pts, bulges=()):
    pl = com(lambda: ms.AddLightWeightPolyline(R8([c for p in pts for c in p])))
    pl.Closed = True
    for i, b in bulges:
        com(lambda: pl.SetBulge(i, float(b)))
    reg = com(ms.AddRegion, OBJ([pl]))[0]
    com(lambda: pl.Delete())
    return reg


def extrude(pts, h, bulges=()):
    reg = region(pts, bulges)
    s = com(lambda: ms.AddExtrudedSolid(reg, float(h), 0.0))
    com(lambda: reg.Delete())
    return s


def revolve(pts, bulges=()):
    """Perfil (radio, z) girado alrededor del eje Z."""
    reg = region(pts, bulges)
    s = com(lambda: ms.AddRevolvedSolid(reg, R8((0, 0, 0)), R8((0, 1, 0)), 2 * math.pi))
    com(lambda: reg.Delete())
    com(lambda: s.Rotate3D(R8((0, 0, 0)), R8((1, 0, 0)), math.pi / 2))   # Y -> Z
    return s


def cyl(r, z0, z1):
    return com(ms.AddCylinder, R8((0, 0, (z0 + z1) / 2)), float(r), float(z1 - z0))


def union(a, b):
    com(lambda: a.Boolean(0, b))


def resta(a, b):
    com(lambda: a.Boolean(2, b))


def perfil_engranaje():
    rp = M * Z / 2
    rb, ra, rf = rp * math.cos(PHI), DE / 2, rp - 1.25 * M
    inv = lambda r: math.tan(math.acos(rb / r)) - math.acos(rb / r)
    medio = math.pi / (2 * Z) + (math.tan(PHI) - PHI)        # semiangulo en la base
    polar = lambda r, a: (r * math.cos(a), r * math.sin(a))
    r0 = max(rb, rf)
    radios = [r0 + (ra - r0) * i / 12 for i in range(13)]
    pts = []
    for k in range(Z):
        c = 2 * math.pi * k / Z
        a0 = medio - inv(r0)
        pts.append(polar(rf, c - a0))
        pts += [polar(r, c - (medio - inv(r))) for r in radios]
        am = medio - inv(ra)
        pts += [polar(ra, c - am + 2 * am * i / 4) for i in range(1, 4)]
        pts += [polar(r, c + (medio - inv(r))) for r in reversed(radios)]
        pts.append(polar(rf, c + a0))
        hueco = 2 * math.pi / Z - 2 * a0
        pts += [polar(rf, c + a0 + hueco * i / 4) for i in range(1, 4)]
    return pts


q = math.tan(math.pi / 8)              # bulge de un cuarto de circulo
rc, ri = D_CUP / 2, D_CAV / 2

pieza = extrude(perfil_engranaje(), ANCHO)

ro = D_ARO / 2
aro = revolve([(ro - ANCHO_ARO, ANCHO - 0.1), (ro, ANCHO - 0.1),
               (ro, ANCHO + H_ARO), (ro - ANCHO_ARO, ANCHO + H_ARO)])
semi = math.radians(CORTE_ARO / 2)
cuna = extrude([(0, 0), (-40 * math.cos(semi), -40 * math.sin(semi)),
                (-40 * math.cos(semi), 40 * math.sin(semi))], ANCHO + H_ARO + 1)
resta(aro, cuna)                       # el aro se interrumpe del lado de la saliente (-X)
union(pieza, aro)
union(pieza, revolve([(0, 0), (rc, 0), (rc, Z_CUP - R_CUP), (rc - R_CUP, Z_CUP), (0, Z_CUP)],
                     [(2, q)]))
union(pieza, revolve([(0, Z_CUP - 0.2), (D_RES / 2, Z_CUP - 0.2), (D_RES / 2, Z_CUP),
                      (D_RES_SUP / 2, ALTO_TOTAL), (0, ALTO_TOTAL)]))

# saliente (lado -X), con bordes redondeados
x1, z0, z1, f = rc + SAL, Z_SAL - ALTO_SAL / 2, Z_SAL + ALTO_SAL / 2, 0.7
# perfil segun la foto: plana por debajo, punta apenas redondeada y lomo curvo hacia arriba
sal = revolve([(rc - 3, z0), (x1 - f, z0), (x1, z0 + f), (rc, z1), (rc - 3, z1)],
              [(1, q), (2, 0.13)])      # anillo concentrico a la cupula...
com(lambda: sal.Boolean(1, com(ms.AddBox, R8((-rc, 0, Z_SAL)), rc, ANCHO_SAL, ALTO_SAL + 2)))   # ...recortado al ancho
union(pieza, sal)

x_fin = rc - P_LAT                     # fondo del agujero lateral
if not MACIZA:
    # cavidad trasera
    resta(pieza, revolve([(0, -1), (ri, -1), (ri, P_CAV - R_CAV), (ri - R_CAV, P_CAV), (0, P_CAV)],
                         [(2, q)]))

    # barra: desde la pared del agujero lateral (+X) hasta donde termina el agujero
    barra = com(lambda: ms.AddBox(R8(((x_fin + rc) / 2, 0, P_CAV / 2)), rc - x_fin, ANCHO_BARRA, P_CAV + 0.2))
    molde = revolve([(0, 0), (ri + 0.2, 0), (ri + 0.2, P_CAV - R_CAV), (ri - R_CAV + 0.2, P_CAV + 0.2),
                     (0, P_CAV + 0.2)], [(2, q)])
    com(lambda: barra.Boolean(1, molde))           # recortar para que no asome por la cupula
    union(pieza, barra)

# agujero lateral (eje X)
lat = cyl(D_LAT / 2, x_fin, rc + 5)    # primero sobre Z y despues acostado
com(lambda: lat.Rotate3D(R8((0, 0, 0)), R8((0, 1, 0)), math.pi / 2))
com(lambda: lat.Move(R8((0, 0, 0)), R8((0, 0, Z_LAT))))
resta(pieza, lat)

# tornillo y fresado
resta(pieza, cyl(D_TOR / 2, -1, ALTO_TOTAL + 1))
resta(pieza, cyl(D_FRES / 2, ALTO_TOTAL - P_FRES, ALTO_TOTAL + 1))


def exportar_stl(solido, nombre):
    ruta = os.path.join(OUT, nombre + ".stl")
    if os.path.exists(ruta):
        os.remove(ruta)
    fd = com(lambda: doc.GetVariable("FILEDIA"))
    com(lambda: doc.SetVariable("FILEDIA", 0))
    com(lambda: doc.SendCommand(f'_.STLOUT (handent "{com(lambda: solido.Handle)}")\n\n_Y\n{ruta.replace(chr(92), "/")}\n'))
    for _ in range(100):
        if os.path.exists(ruta) and com(doc.GetVariable, "CMDACTIVE") == 0:
            break
        time.sleep(0.3)
    com(lambda: doc.SetVariable("FILEDIA", fd))
    return ruta


def leer_stl(ruta):
    d = open(ruta, "rb").read()
    if d[:5] == b"solid" and b"facet" in d[:300]:
        v = [tuple(map(float, l.split()[1:4])) for l in d.decode().splitlines()
             if l.strip().startswith("vertex")]
    else:
        n = struct.unpack_from("<I", d, 80)[0]
        v = [struct.unpack_from("<3f", d, 96 + 50 * i + 12 * j) for i in range(n) for j in range(3)]
    return [v[i:i + 3] for i in range(0, len(v), 3)]


def escribir_3mf(tris, ruta):
    idx, verts, caras = {}, [], []
    zmin = min(p[2] for t in tris for p in t)
    for t in tris:
        c = []
        for p in t:
            k = tuple(round(x, 4) for x in p)
            if k not in idx:
                idx[k] = len(verts)
                verts.append(k)
            c.append(idx[k])
        if len(set(c)) == 3:
            caras.append(c)
    modelo = ('<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" '
              'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>'
              '<object id="1" type="model"><mesh><vertices>'
              + "".join(f'<vertex x="{x}" y="{y}" z="{round(z - zmin, 4)}"/>' for x, y, z in verts)
              + "</vertices><triangles>"
              + "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in caras)
              + '</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", modelo)


com(lambda: doc.SetVariable("FACETRES", 8.0))
lo, hi = com(pieza.GetBoundingBox)
print("caja:", [round(b - a, 2) for a, b in zip(lo, hi)], "volumen mm3:", round(com(lambda: pieza.Volume)))

# corte por el eje, solo para verificar
copia = com(pieza.Copy)
com(lambda: copia.Boolean(2, com(ms.AddBox, R8((0, -50, 15)), 100, 100, 60)))
corte = exportar_stl(copia, "_corte")
com(lambda: copia.Delete())
os.remove(corte)

stl = exportar_stl(pieza, NOMBRE)
escribir_3mf(leer_stl(stl), os.path.join(OUT, NOMBRE + ".3mf"))

vista = com(lambda: doc.ActiveViewport)
vista.Direction = R8((1, -1, 0.8))
doc.ActiveViewport = vista
com(acad.ZoomExtents)
com(lambda: doc.SaveAs(os.path.join(OUT, NOMBRE + ".dwg")))
print("solidos/entidades:", com(lambda: ms.Count))
print("listo")
