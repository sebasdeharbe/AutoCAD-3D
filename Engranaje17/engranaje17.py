"""Engranaje 17 dientes con disco: genera el solido en AutoCAD (COM) y exporta DWG, STL y 3MF.
Requiere AutoCAD abierto. Medidas en mm."""
import math, os, struct, time, zipfile
import pythoncom, win32com.client
from win32com.client import VARIANT

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos")
os.makedirs(OUT, exist_ok=True)
NOMBRE = "engranaje17"

# --- Engranaje
Z, DE, ANCHO, PHI = 17, 37.8, 5.0, math.radians(20)
M = DE / (Z + 2)                       # modulo (~2)
# --- Disco
ALTO_TOTAL, D_DISCO, D_AGU = 7.9, 42.0, 8.3         # disco macizo hasta la altura del aro: cara plana
# --- Ranura de la cara de los dientes
D_RAN, D_CUBO, P_RAN = 23.5, 14.3, 4.4
# --- Muesca del borde
P_MUESCA, A_MUESCA = 1.4, 4.0                        # A_MUESCA estimado de las fotos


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
    pl = com(ms.AddLightWeightPolyline, R8([c for p in pts for c in p]))
    pl.Closed = True
    for i, b in bulges:
        com(pl.SetBulge, i, float(b))
    reg = com(ms.AddRegion, OBJ([pl]))[0]
    com(pl.Delete)
    return reg


def extrude(pts, h, bulges=()):
    reg = region(pts, bulges)
    s = com(ms.AddExtrudedSolid, reg, float(h), 0.0)
    com(reg.Delete)
    return s


def revolve(pts, bulges=()):
    """Perfil (radio, z) girado alrededor del eje Z."""
    reg = region(pts, bulges)
    s = com(ms.AddRevolvedSolid, reg, R8((0, 0, 0)), R8((0, 1, 0)), 2 * math.pi)
    com(reg.Delete)
    com(s.Rotate3D, R8((0, 0, 0)), R8((1, 0, 0)), math.pi / 2)   # Y -> Z
    return s


def cyl(r, z0, z1):
    return com(ms.AddCylinder, R8((0, 0, (z0 + z1) / 2)), float(r), float(z1 - z0))


def union(a, b):
    com(a.Boolean, 0, b)


def resta(a, b):
    com(a.Boolean, 2, b)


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


pieza = extrude(perfil_engranaje(), ANCHO)
union(pieza, cyl(D_DISCO / 2, ANCHO, ALTO_TOTAL))

# ranura entre el cubo y los dientes
resta(pieza, revolve([(D_CUBO / 2, -1), (D_RAN / 2, -1), (D_RAN / 2, P_RAN), (D_CUBO / 2, P_RAN)]))
resta(pieza, cyl(D_AGU / 2, -1, ALTO_TOTAL + 1))

# muesca del borde: arco de A_MUESCA de ancho y P_MUESCA de fondo, frente a un hueco entre dientes
r_m = ((A_MUESCA / 2) ** 2 + P_MUESCA ** 2) / (2 * P_MUESCA)
ang, d_m = 2 * math.pi * 10.5 / Z, D_DISCO / 2 - P_MUESCA + r_m
muesca = cyl(r_m, -1, ALTO_TOTAL + 1)
com(muesca.Move, R8((0, 0, 0)), R8((d_m * math.cos(ang), d_m * math.sin(ang), 0)))
resta(pieza, muesca)

# orientacion de impresion: cara plana abajo (z = 0), dientes hacia arriba
com(pieza.Rotate3D, R8((0, 0, 0)), R8((1, 0, 0)), math.pi)
com(pieza.Move, R8((0, 0, 0)), R8((0, 0, ALTO_TOTAL)))


def exportar_stl(solido, nombre):
    ruta = os.path.join(OUT, nombre + ".stl")
    if os.path.exists(ruta):
        os.remove(ruta)
    fd = com(doc.GetVariable, "FILEDIA")
    com(doc.SetVariable, "FILEDIA", 0)
    com(doc.SendCommand, f'_.STLOUT (handent "{com(lambda: solido.Handle)}")\n\n_Y\n{ruta.replace(chr(92), "/")}\n')
    for _ in range(100):
        if os.path.exists(ruta) and com(doc.GetVariable, "CMDACTIVE") == 0:
            break
        time.sleep(0.3)
    com(doc.SetVariable, "FILEDIA", fd)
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


com(doc.SetVariable, "FACETRES", 8.0)
lo, hi = com(pieza.GetBoundingBox)
print("caja:", [round(b - a, 2) for a, b in zip(lo, hi)], "volumen mm3:", round(com(lambda: pieza.Volume)))

stl = exportar_stl(pieza, NOMBRE)
escribir_3mf(leer_stl(stl), os.path.join(OUT, NOMBRE + ".3mf"))

vista = com(lambda: doc.ActiveViewport)
vista.Direction = R8((1, -1, 0.8))
doc.ActiveViewport = vista
com(acad.ZoomExtents)
com(doc.SaveAs, os.path.join(OUT, NOMBRE + ".dwg"))
print("solidos/entidades:", com(lambda: ms.Count))
print("listo")
