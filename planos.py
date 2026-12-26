"""Planos A3 (vista frontal, corte A-A, datos y rotulo) de los engranajes.
La geometria del corte sale de los STL de cada carpeta. Genera DXF con ezdxf y,
con AutoCAD abierto, lo convierte a DWG y PDF. Uso: python planos.py [--sin-autocad]"""
import math, os, struct, sys, time
import ezdxf
from ezdxf.enums import TextEntityAlignment as AL

AQUI = os.path.dirname(os.path.abspath(__file__))
FECHA, AUTOR = "26/12/2026", "sebasdeharbe"


def n(v, d=1):
    return f"{round(v, d):g}".replace(".", ",")


def rot(p, a=math.pi / 2):
    c, s = math.cos(a), math.sin(a)
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c)


def pol(r, a):
    return (r * math.cos(a), r * math.sin(a))


def perfil(z, de, phi=math.radians(20)):
    """Mismo perfil evolvente que usan los scripts 3D."""
    m = de / (z + 2)
    rp = m * z / 2
    rb, ra, rf = rp * math.cos(phi), de / 2, rp - 1.25 * m
    inv = lambda r: math.tan(math.acos(rb / r)) - math.acos(rb / r)
    medio = math.pi / (2 * z) + (math.tan(phi) - phi)
    r0 = max(rb, rf)
    radios = [r0 + (ra - r0) * i / 12 for i in range(13)]
    pts = []
    for k in range(z):
        c = 2 * math.pi * k / z
        a0 = medio - inv(r0)
        pts.append(pol(rf, c - a0))
        pts += [pol(r, c - (medio - inv(r))) for r in radios]
        am = medio - inv(ra)
        pts += [pol(ra, c - am + 2 * am * i / 4) for i in range(1, 4)]
        pts += [pol(r, c + (medio - inv(r))) for r in reversed(radios)]
        pts.append(pol(rf, c + a0))
        hueco = 2 * math.pi / z - 2 * a0
        pts += [pol(rf, c + a0 + hueco * i / 4) for i in range(1, 4)]
    return pts, m


def corte_stl(ruta):
    """Contornos (x, z) de la seccion por el plano y = 0 (el eje)."""
    d = open(ruta, "rb").read()
    tris = [[struct.unpack_from("<3f", d, 96 + 50 * i + 12 * j) for j in range(3)]
            for i in range(struct.unpack_from("<I", d, 80)[0])]
    mins = [min(p[k] for t in tris for p in t) for k in range(3)]
    maxs = [max(p[k] for t in tris for p in t) for k in range(3)]
    cx, cy = (mins[0] + maxs[0]) / 2, (mins[1] + maxs[1]) / 2
    plano = 0.0013
    segs = []
    for t in tris:
        q = [(p[0] - cx, p[1] - cy - plano, p[2] - mins[2]) for p in t]
        corte = []
        for a, b in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])):
            if (a[1] > 0) != (b[1] > 0):
                f = a[1] / (a[1] - b[1])
                corte.append((round(a[0] + f * (b[0] - a[0]), 2), round(a[2] + f * (b[2] - a[2]), 2)))
        if len(corte) == 2 and corte[0] != corte[1]:
            segs.append(corte)
    vec = {}
    for a, b in segs:
        vec.setdefault(a, []).append(b)
        vec.setdefault(b, []).append(a)
    lazos = []
    while vec:
        ini = next(iter(vec))
        lazo, p = [ini], ini
        while vec.get(p):
            s = vec[p].pop()
            vec[s].remove(p)
            if not vec[p]:
                del vec[p]
            if not vec[s]:
                del vec[s]
            p = s
            if p == ini:
                break
            lazo.append(p)
        if len(lazo) > 2:
            # quitar puntos alineados
            i = 0
            while i < len(lazo) and len(lazo) > 3:
                a, b, c = lazo[i - 1], lazo[i], lazo[(i + 1) % len(lazo)]
                largo = math.dist(a, c)
                if largo and abs((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / largo < 0.012:
                    del lazo[i]
                else:
                    i += 1
            lazos.append(lazo)
    return lazos


class Plano:
    def __init__(self, escala):
        self.s = escala
        self.doc = ezdxf.new("R2018", setup=True)
        self.doc.units = 4
        self.doc.header["$LTSCALE"] = 0.5
        self.doc.styles.new("PLANO", dxfattribs={"font": "arial.ttf"})
        for nombre, color, lt, lw in (("CONTORNO", 7, "CONTINUOUS", 50), ("FINA", 7, "CONTINUOUS", 18),
                                      ("OCULTA", 8, "DASHED", 25), ("EJE", 1, "CENTER", 18),
                                      ("COTA", 7, "CONTINUOUS", 18), ("SOMBREADO", 8, "CONTINUOUS", 13),
                                      ("TEXTO", 7, "CONTINUOUS", 25)):
            self.doc.layers.add(nombre, color=color, linetype=lt, lineweight=lw)
        self.doc.dimstyles.new("ISO", dxfattribs=dict(
            dimtxt=3.0, dimasz=2.5, dimexe=1.5, dimexo=0.8, dimgap=0.8, dimdec=1, dimtad=1, dimtih=0,
            dimtoh=0, dimdsep=ord(","), dimzin=8, dimlfac=1 / escala, dimtxsty="PLANO",
            dimclrd=7, dimclre=7, dimclrt=7))
        self.m = self.doc.modelspace()
        self.marco()

    # --- primitivas
    def linea(self, a, b, capa="CONTORNO"):
        self.m.add_line(a, b, dxfattribs={"layer": capa})

    def poli(self, pts, capa="CONTORNO", cerrar=True):
        self.m.add_lwpolyline(pts, close=cerrar, dxfattribs={"layer": capa})

    def circ(self, c, r, capa="CONTORNO"):
        self.m.add_circle(c, r, dxfattribs={"layer": capa})

    def arco(self, c, r, a0, a1, capa="CONTORNO"):
        self.m.add_arc(c, r, math.degrees(a0), math.degrees(a1), dxfattribs={"layer": capa})

    def texto(self, t, p, h=3.0, al=AL.LEFT):
        self.m.add_text(t, height=h, dxfattribs={"layer": "TEXTO", "style": "PLANO"}).set_placement(p, align=al)

    def cota(self, p1, p2, base, ang=0, pre="", suf="", donde=None, k=None):
        d = self.m.add_linear_dim(base=base, p1=p1, p2=p2, angle=ang, dimstyle="ISO", location=donde,
                                  text=f"{pre}<>{suf}", override={"dimlfac": k} if k else None,
                                  dxfattribs={"layer": "COTA"})
        d.render()

    def llamada(self, punta, codo, t, izq=False):
        fin = (codo[0] + (-4 if izq else 4), codo[1])
        self.poli([punta, codo, fin], "COTA", False)
        a = math.atan2(codo[1] - punta[1], codo[0] - punta[0])
        self.m.add_solid([punta, (punta[0] + 2.5 * math.cos(a + 0.17), punta[1] + 2.5 * math.sin(a + 0.17)),
                          (punta[0] + 2.5 * math.cos(a - 0.17), punta[1] + 2.5 * math.sin(a - 0.17))],
                         dxfattribs={"layer": "COTA"})
        self.texto(t, (fin[0] + (-1 if izq else 1), fin[1]), 3.0, AL.MIDDLE_RIGHT if izq else AL.MIDDLE_LEFT)

    # --- hoja
    def marco(self):
        self.poli([(0, 0), (420, 0), (420, 297), (0, 297)], "FINA")
        self.poli([(10, 10), (410, 10), (410, 287), (10, 287)])
        for i in range(1, 8):
            for y0, y1 in ((0, 10), (287, 297)):
                self.linea((10 + 50 * i, y0), (10 + 50 * i, y1), "FINA")
        for i in range(8):
            for y in (5, 292):
                self.texto(str(i + 1), (35 + 50 * i, y), 3.5, AL.MIDDLE_CENTER)
        alto = 277 / 6
        for i in range(6):
            if i:
                self.linea((0, 10 + alto * i), (10, 10 + alto * i), "FINA")
                self.linea((410, 10 + alto * i), (420, 10 + alto * i), "FINA")
            for x in (5, 415):
                self.texto("FEDCBA"[i], (x, 10 + alto * (i + 0.5)), 3.5, AL.MIDDLE_CENTER)

    def rotulo(self, titulo, numero, escala, material):
        x, y = 230, 10
        self.poli([(x, y), (410, y), (410, y + 54), (x, y + 54)])
        for yy in (14, 26, 40):
            self.linea((x, y + yy), (410, y + yy), "FINA")
        # simbolo de proyeccion (primer diedro)
        self.poli([(238, 56.5), (250, 54), (250, 64), (238, 61.5)], "FINA")
        for r in (5, 2.5):
            self.circ((260, 59), r, "FINA")
        self.linea((235, 59), (267, 59), "EJE")
        self.texto(titulo, (340, 57), 5, AL.MIDDLE_CENTER)

        def celda(rot_, val, xx, yy, alto):
            self.texto(rot_, (xx + 2, yy + alto - 3.5), 2)
            self.texto(val, (xx + 3, yy + 2.5), 3.5)

        for xs, yy, alto, campos in (
                ((230, 330, 370), 36, 14, (("PLANO N.º", numero), ("REV.", "A"), ("HOJA", "1/1"))),
                ((230, 350), 24, 12, (("MATERIAL", material), ("ESCALA", escala))),
                ((230, 300, 360), 10, 14, (("DIBUJÓ", AUTOR), ("FECHA", FECHA), ("UNIDADES", "mm")))):
            for i, (xx, (a, b)) in enumerate(zip(xs, campos)):
                if i:
                    self.linea((xx, yy), (xx, yy + alto), "FINA")
                celda(a, b, xx, yy, alto)

    def datos(self, z, m, de, ancho, x=318, y=270):
        self.texto("DATOS DEL ENGRANAJE", (x, y), 5)
        filas = (f"Módulo  m = {n(m, 2)}", f"Dientes  z = {z}", "Ángulo de presión = 20°",
                 f"Diámetro primitivo = {n(m * z)}", f"Diámetro exterior = {n(de)}",
                 f"Diámetro de fondo = {n(m * (z - 2.5))}", f"Ancho de diente = {n(ancho)}")
        for i, f in enumerate(filas):
            self.texto(f, (x, y - 9 - 6.5 * i), 3.2)

    def notas(self, filas):
        for i, f in enumerate(filas):
            self.texto(f, (16, 16 + 5.5 * (len(filas) - 1 - i)), 3)

    def seccion(self, lazos, ox, oy):
        """x del modelo hacia arriba, z hacia la derecha."""
        f = lambda p: (ox + p[1] * self.s, oy + p[0] * self.s)
        h = self.m.add_hatch(dxfattribs={"layer": "SOMBREADO"})
        h.set_pattern_fill("ANSI31", scale=0.8)
        for lazo in lazos:
            pts = [f(p) for p in lazo]
            h.paths.add_polyline_path(pts, is_closed=True)
            self.poli(pts)
        return f

    def marca_corte(self, c, r, extra=14):
        for sg in (1, -1):
            y = c[1] + sg * (r + 5 + (extra if sg < 0 else 0))
            self.linea((c[0], y), (c[0], y + sg * 6))
            self.llamada((c[0] + 9, y + sg * 6), (c[0], y + sg * 6), "")
            self.texto("A", (c[0] - 5, y + sg * 5), 5, AL.MIDDLE_CENTER)


def engranaje32(maciza):
    s, Z, DE = 2, 32, 68.1
    p = Plano(s)
    cx, cy = 100, 166
    V = lambda x, y: (cx + rot((x, y))[0] * s, cy + rot((x, y))[1] * s)
    contorno, m = perfil(Z, DE)
    # --- vista frontal (desde la cupula)
    p.poli([V(*q) for q in contorno])
    g = math.radians(31)
    for r in (26.55, 24.55):
        p.arco((cx, cy), r * s, math.pi + g + math.pi / 2, math.pi - g + math.pi / 2)
    for sg in (1, -1):
        p.linea(V(*pol(24.55, math.pi + sg * g)), V(*pol(26.55, math.pi + sg * g)))
    # saliente: concentrica a la cupula, sobresale 2,5
    xl, xe = -math.sqrt(21.7 ** 2 - 7.9 ** 2), -math.sqrt(24.2 ** 2 - 7.9 ** 2)
    semi = math.asin(7.9 / 24.2)
    p.arco((cx, cy), 24.2 * s, math.pi - semi + math.pi / 2, math.pi + semi + math.pi / 2)
    for sg in (1, -1):
        p.linea(V(xl, sg * 7.9), V(xe, sg * 7.9))
    for d in (43.4, 17.1, 14.5, 8.5, 4):
        p.circ((cx, cy), d / 2 * s, "FINA" if d == 14.5 else "CONTORNO")
    p.circ((cx, cy), m * Z / 2 * s, "EJE")
    p.linea((cx - 74, cy), (cx + 74, cy), "EJE")
    p.linea((cx, cy - 74), (cx, cy + 74), "EJE")
    p.marca_corte((cx, cy), 34.05 * s)
    R = DE / 2 * s
    p.cota((cx - R, cy), (cx + R, cy), (cx, cy + R + 22), pre="Ø", donde=(cx - 30, cy + R + 23.5))
    p.cota(V(xe, 7.9), V(xe, -7.9), (cx, cy - R - 8))
    for d, ang, largo in ((43.4, 140, 80), (17.1, 40, 80), (8.5, 15, 80), (4, -15, 80)):
        a = math.radians(ang)
        izq = math.cos(a) < 0
        p.llamada((cx + pol(d / 2 * s, a)[0], cy + pol(d / 2 * s, a)[1]),
                  (cx + pol(largo, a)[0], cy + pol(largo, a)[1]), f"Ø{n(d)}", izq)
    p.llamada((cx + pol(26.55 * s, math.radians(230))[0], cy + pol(26.55 * s, math.radians(230))[1]),
              (cx - 72, cy - 93), "Ø53,1 (interrumpido 62°*)")
    # --- corte A-A
    ox, oy = 232, cy
    nombre = "engranaje_macizo" if maciza else "engranaje"
    f = p.seccion(corte_stl(os.path.join(AQUI, "Engranaje", "modelos", nombre + ".stl")), ox, oy)
    for z, r in ((28.3, 4.25), (24.6, 2), (0, 2)):     # aristas que se ven detras del corte
        p.linea(f((-r, z)), f((r, z)))
    p.linea(f((0, -3)), f((0, 31.3)), "EJE")
    p.linea(f((-12 if maciza else -13, 16.4)), f((25, 16.4)), "EJE")
    p.texto("CORTE A-A", (ox + 28, 270), 5, AL.MIDDLE_CENTER)
    arriba, abajo = oy + 34.05 * s, oy - 34.05 * s
    p.cota(f((34.05, 0)), f((34.05, 4.7)), (ox, arriba + 6))
    p.cota(f((34.05, 0)), f((21.7, 16.4)), (ox, arriba + 13))
    p.cota(f((-34.05, 0)), f((-8.55, 28.3)), (ox, abajo - 8))
    p.cota(f((-21.7, 25.5)), f((-8.55, 28.3)), (ox + 64, abajo - 1), donde=(ox + 66, abajo - 2.5))
    # diametros a la izquierda del corte
    for d, x in (() if maciza else ((38, ox - 9),)):
        p.cota(f((-d / 2, 0)), f((d / 2, 0)), (x, oy), 90, "Ø", donde=(x - 1.5, oy + 18))
    for d, x, z, dy in ((43.4, ox - 18, 6, -16), (53.1, ox - 27, 5.4, 20), (68.1, ox - 36, 0, -26)):
        p.cota(f((-d / 2, z)), f((d / 2, z)), (x, oy), 90, "Ø", donde=(x - 1.5, oy + dy))
    # a la derecha
    xr = ox + 28.3 * s
    p.cota(f((-2.0, 28.3)), f((2.0, 28.3)), (xr + 7, oy), 90, "Ø", donde=(xr + 5.5, oy - 11))
    p.cota(f((-4.25, 28.3)), f((4.25, 28.3)), (xr + 15, oy), 90, "Ø", donde=(xr + 13.5, oy + 15))
    p.cota(f((-9.8, 16.4)), f((21.7, 16.4)), (xr + 26, oy), 90, donde=(xr + 24.5, oy + 24))
    # fresado, agujero lateral y saliente
    p.cota(f((4.25, 24.6)), f((4.25, 28.3)), f((11.5, 24.6)), donde=f((13.5, 30.8)))
    p.llamada(f((16, 11.0)), (xr + 12, oy + 50), f"Ø{n(10.8)} (agujero lateral)")
    p.llamada(f((-23.6, 15.2)), (xr + 5, oy - 46), "Saliente:")
    for i, t in enumerate(("sobresale 2,5", "ancho 15,8", "alto 4,5", "arranca a 7,8")):
        p.texto(t, (xr + 10, oy - 52 - 4.5 * i), 3)
    p.llamada(f((21.7 - 2.4, 24.5)), (xr + 12, oy + 57), "R8*")
    if not maciza:
        p.cota(f((-19, 0)), f((-10, 22.6)), (ox, abajo - 1))
        p.llamada(f((-17.6, 21.0)), (xr + 12, oy - 33), "R5,5*")
        # vista posterior 1:1
        bx, by = 368, 118
        B = lambda x, y: (bx + rot((x, -y))[0], by + rot((x, -y))[1])
        p.poli([B(*q) for q in contorno])
        p.circ((bx, by), 19)
        p.circ((bx, by), 2)
        xw = math.sqrt(19 ** 2 - 7.25 ** 2)
        for sg in (1, -1):
            p.linea(B(-9.8, sg * 7.25), B(xw, sg * 7.25))
        p.linea(B(-9.8, -7.25), B(-9.8, 7.25))
        p.linea((bx, by - 37), (bx, by + 37), "EJE")
        p.linea((bx - 37, by), (bx + 37, by), "EJE")
        p.cota(B(-9.8, 7.25), B(-9.8, -7.25), (bx, by - 40), k=1)
        p.texto("VISTA POSTERIOR (1:1)", (bx, by + 42), 4, AL.MIDDLE_CENTER)
    p.datos(Z, m, DE, 4.7)
    p.rotulo(f"ENGRANAJE Z32 {'MACIZO' if maciza else 'CON CÚPULA HUECA'}",
             "ENG-32-02" if maciza else "ENG-32-01", "2:1", "ABS (original: PA6 + 15 % GF)")
    p.notas(["Tolerancias generales ISO 2768-m.",
             "* Cota estimada a partir de fotos: verificar sobre la pieza.",
             "Agujero lateral opuesto (180°) a la saliente.",
             "Saliente: los 7,8 se miden desde la base de la cúpula."])
    return p, os.path.join(AQUI, "Engranaje", "planos", "plano_" + nombre)


def engranaje17():
    s, Z, DE = 4, 17, 37.8
    p = Plano(s)
    cx, cy = 125, 166
    V = lambda x, y: (cx + rot((x, y))[0] * s, cy + rot((x, y))[1] * s)
    contorno, m = perfil(Z, DE)
    p.poli([V(x, -y) for x, y in contorno])           # pieza girada con la base abajo
    # disco con muesca
    R, pm, am = 21.0, 1.4, 4.0
    r = ((am / 2) ** 2 + pm ** 2) / (2 * pm)
    ang, d = -2 * math.pi * 10.5 / Z, R - pm + r
    giro = ang + math.pi / 2
    delta = math.acos((R * R + d * d - r * r) / (2 * R * d))
    C = pol(d, giro)
    p.arco((cx, cy), R * s, giro + delta, giro - delta)
    P = [pol(R, giro + sg * delta) for sg in (1, -1)]
    a0, a1 = (math.atan2(q[1] - C[1], q[0] - C[0]) for q in P)
    p.arco((cx + C[0] * s, cy + C[1] * s), r * s, a0, a1)
    for dia in (23.5, 14.3, 8.3):
        p.circ((cx, cy), dia / 2 * s)
    p.circ((cx, cy), m * Z / 2 * s, "EJE")
    p.linea((cx - 89, cy), (cx + 89, cy), "EJE")
    p.linea((cx, cy - 89), (cx, cy + 89), "EJE")
    p.marca_corte((cx, cy), R * s, 0)
    for dia, a, izq in ((37.8, 140, True), (23.5, 40, False), (14.3, 18, False), (8.3, -16, False)):
        a = math.radians(a)
        p.llamada((cx + pol(dia / 2 * s, a)[0], cy + pol(dia / 2 * s, a)[1]),
                  (cx + pol(94, a)[0], cy + pol(94, a)[1]), f"Ø{n(dia)}", izq)
    boca = (cx + pol((R - pm) * s, giro)[0], cy + pol((R - pm) * s, giro)[1])
    p.llamada(boca, (cx - 100, cy - 92), "Muesca: ancho 4*, fondo 1,4")
    # corte A-A
    ox, oy = 282, cy
    f = p.seccion(corte_stl(os.path.join(AQUI, "Engranaje17", "modelos", "engranaje17.stl")), ox, oy)
    for z, rr in ((0, 4.15), (7.9, 4.15), (3.5, 7.15)):
        p.linea(f((-rr, z)), f((rr, z)))
    p.linea(f((0, -2)), f((0, 9.9)), "EJE")
    p.texto("CORTE A-A", (ox + 4, 277), 5, AL.MIDDLE_CENTER)
    arriba, abajo = oy + 84, oy - 84
    p.cota(f((21, 0)), f((21, 2.9)), (ox, arriba + 6), donde=(ox - 4, arriba + 7.5))
    p.cota(f((21, 2.9)), f((18.9, 7.9)), (ox, arriba + 6))
    p.cota(f((21, 0)), f((18.9, 7.9)), (ox, arriba + 14))
    p.cota(f((-11.75, 3.5)), f((-11.75, 7.9)), (ox + 20, abajo - 8), donde=(ox + 40, abajo - 6.5))
    for dia, x, z, dy in ((37.8, ox - 8, 7.9, 30), (42, ox - 18, 0, -30)):
        p.cota(f((-dia / 2, z)), f((dia / 2, z)), (x, oy), 90, "Ø", donde=(x - 1.5, oy + dy))
    xr = ox + 7.9 * s
    for dia, x, dy in ((8.3, xr + 9, 0), (14.3, xr + 19, 12), (23.5, xr + 29, -20)):
        p.cota(f((-dia / 2, 7.9)), f((dia / 2, 7.9)), (x, oy), 90, "Ø", donde=(x - 1.5, oy + dy))
    p.datos(Z, m, DE, 5, x=318)
    p.rotulo("ENGRANAJE Z17 CON DISCO", "ENG-17-01", "4:1", "ABS (original: PA6 + 15 % GF)")
    p.notas(["Tolerancias generales ISO 2768-m.",
             "* Cota estimada a partir de fotos: verificar sobre la pieza.",
             "Cara posterior plana (sin el aro del original): base de impresión."])
    return p, os.path.join(AQUI, "Engranaje17", "planos", "plano_engranaje17")


def vista_previa(p, ruta):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import Frontend, RenderContext, config
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    fig = plt.figure(figsize=(16.5, 11.7))
    ax = fig.add_axes([0, 0, 1, 1])
    cfg = config.Configuration(background_policy=config.BackgroundPolicy.WHITE,
                               color_policy=config.ColorPolicy.BLACK)
    Frontend(RenderContext(p.doc), MatplotlibBackend(ax), config=cfg).draw_layout(p.m, finalize=True)
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


def a_autocad(dxf, base):
    import win32com.client

    def espera(f):
        for i in range(60):
            try:
                return f()
            except Exception:
                if i == 59:
                    raise
                time.sleep(0.5)

    acad = win32com.client.GetActiveObject("AutoCAD.Application")
    doc = espera(lambda: acad.Documents.Open(dxf))
    espera(lambda: doc.SetVariable("BACKGROUNDPLOT", 0))
    espera(lambda: acad.ZoomExtents())
    lay = espera(lambda: doc.ModelSpace.Layout)
    espera(lambda: lay.RefreshPlotDeviceInfo())
    espera(lambda: setattr(lay, "ConfigName", "DWG To PDF.pc3"))
    for attr, val in (("CanonicalMediaName", "ISO_full_bleed_A3_(420.00_x_297.00_MM)"), ("PaperUnits", 1),
                      ("PlotRotation", 0), ("PlotType", 1), ("UseStandardScale", True), ("StandardScale", 16),
                      ("CenterPlot", True), ("StyleSheet", "monochrome.ctb"), ("PlotWithPlotStyles", True)):
        espera(lambda: setattr(lay, attr, val))
    espera(lambda: doc.SaveAs(base + ".dwg"))
    espera(lambda: doc.Plot.PlotToFile(base + ".pdf"))
    espera(lambda: doc.Close(True))


if __name__ == "__main__":
    for p, base in (engranaje32(False), engranaje32(True), engranaje17()):
        os.makedirs(os.path.dirname(base), exist_ok=True)
        p.doc.saveas(base + ".dxf")
        if "--sin-autocad" in sys.argv:
            vista_previa(p, os.path.join(os.environ["PREVIA"], os.path.basename(base) + ".png"))
        else:
            a_autocad(base + ".dxf", base)
            os.remove(base + ".dxf")
        print("ok", base)
