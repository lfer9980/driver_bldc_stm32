#!/usr/bin/env python3
"""Genera 'Esquematico Driver BLDC STM32.pdf' (4 hojas carta horizontales:
1-2 esquemático, 3-4 armado en protoboard).

Uso:  python3 gen_schematic.py   (requiere rsvg-convert)
Coordenadas: 1100 x 850 unidades = 11 x 8.5 in.
"""
import subprocess, os

W, H = 1100, 850
FONT = "DejaVu Sans"
NET = "#1f4e9a"     # etiquetas de red
NOTE = "#b3261e"    # avisos de seguridad
NSHEETS = 4


class Sheet:
    def __init__(self):
        self.e = []

    # ---------- primitivas ----------
    def line(self, pts, w=1.6, color="#111"):
        d = " ".join(f"{x},{y}" for x, y in pts)
        self.e.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>')

    def dot(self, x, y):
        self.e.append(f'<circle cx="{x}" cy="{y}" r="3.2" fill="#111"/>')

    def text(self, x, y, s, size=10, anchor="start", weight="normal", color="#111", italic=False):
        st = ' font-style="italic"' if italic else ""
        s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.e.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" fill="{color}"{st}>{s}</text>')

    def rect(self, x, y, w, h, fill="none", stroke="#111", sw=1.6, rx=0):
        self.e.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def raw(self, s):
        self.e.append(s)

    # ---------- símbolos ----------
    def gnd(self, x, y):
        """Tierra: el cable llega a (x,y) desde arriba."""
        self.line([(x, y), (x, y + 6)])
        self.line([(x - 9, y + 6), (x + 9, y + 6)])
        self.line([(x - 6, y + 10), (x + 6, y + 10)])
        self.line([(x - 3, y + 14), (x + 3, y + 14)])

    def pwr(self, x, y, name):
        """Flecha de alimentación: el cable llega a (x,y) desde abajo."""
        self.line([(x, y), (x, y - 8)])
        self.line([(x - 8, y - 8), (x + 8, y - 8)], w=2)
        self.text(x, y - 13, name, 9, "middle", "bold")

    def netlabel(self, x, y, name, side="left"):
        """Etiqueta de red. side='left': el cable llega por la derecha en (x,y)."""
        w = 7 * len(name) + 14
        h = 14
        if side == "left":
            pts = [(x, y), (x - 6, y - h / 2), (x - w, y - h / 2), (x - w, y + h / 2), (x - 6, y + h / 2)]
            tx = x - w / 2 - 3
        else:
            pts = [(x, y), (x + 6, y - h / 2), (x + w, y - h / 2), (x + w, y + h / 2), (x + 6, y + h / 2)]
            tx = x + w / 2 + 3
        d = " ".join(f"{a},{b}" for a, b in pts)
        self.raw(f'<polygon points="{d}" fill="#eef3fb" stroke="{NET}" stroke-width="1.2"/>')
        self.text(tx, y + 3.5, name, 9, "middle", "bold", NET)

    def res_h(self, x1, x2, y, ref, val, lab="above"):
        L = x2 - x1
        b = min(28, L - 6)
        a = x1 + (L - b) / 2
        self.line([(x1, y), (a, y)])
        self.line([(a + b, y), (x2, y)])
        self.rect(a, y - 5, b, 10, fill="#fff", sw=1.4)
        ty = y - 9 if lab == "above" else y + 17
        self.text((x1 + x2) / 2, ty, f"{ref} {val}", 8.5, "middle")

    def res_v(self, x, y1, y2, ref, val, lab="right"):
        L = y2 - y1
        b = min(28, L - 6)
        a = y1 + (L - b) / 2
        self.line([(x, y1), (x, a)])
        self.line([(x, a + b), (x, y2)])
        self.rect(x - 5, a, 10, b, fill="#fff", sw=1.4)
        if lab == "right":
            self.text(x + 8, a + b / 2 - 1, ref, 8.5)
            self.text(x + 8, a + b / 2 + 9, val, 8.5)
        else:
            self.text(x - 8, a + b / 2 - 1, ref, 8.5, "end")
            self.text(x - 8, a + b / 2 + 9, val, 8.5, "end")

    def cap_v(self, x, y1, y2, ref, val, pol=False, lab="right"):
        m = (y1 + y2) / 2
        self.line([(x, y1), (x, m - 3)])
        self.line([(x, m + 3), (x, y2)])
        self.line([(x - 9, m - 3), (x + 9, m - 3)], w=2)
        if pol:
            self.raw(f'<path d="M{x-9},{m+6} Q{x},{m+1} {x+9},{m+6}" fill="none" stroke="#111" stroke-width="2"/>')
            self.text(x + 12 if lab == "left" else x - 12, m - 5, "+", 9, "middle", "bold")
        else:
            self.line([(x - 9, m + 3), (x + 9, m + 3)], w=2)
        if lab == "right":
            self.text(x + 12, m - 1, ref, 8.5)
            self.text(x + 12, m + 9, val, 8.5)
        else:
            self.text(x - 12, m - 1, ref, 8.5, "end")
            self.text(x - 12, m + 9, val, 8.5, "end")

    def diode_h(self, x1, x2, y, ref, val):
        """Ánodo en x1, cátodo en x2."""
        m = (x1 + x2) / 2
        self.line([(x1, y), (m - 7, y)])
        self.line([(m + 7, y), (x2, y)])
        self.raw(f'<polygon points="{m-7},{y-7} {m-7},{y+7} {m+6},{y}" fill="#111"/>')
        self.line([(m + 7, y - 7), (m + 7, y + 7)], w=2)
        self.text(m, y - 11, f"{ref} {val}", 8.5, "middle")

    def fuse_v(self, x, y1, y2, ref, val):
        m = (y1 + y2) / 2
        self.line([(x, y1), (x, m - 13)])
        self.line([(x, m + 13), (x, y2)])
        self.rect(x - 6, m - 13, 12, 26, fill="#fff", sw=1.4)
        self.line([(x, m - 13), (x, m + 13)], w=1)
        self.text(x - 10, m - 1, ref, 8.5, "end")
        self.text(x - 10, m + 9, val, 8.5, "end")

    def nmos(self, cx, cy, ref, val):
        """Gate=(cx-30,cy), Drain=(cx+10,cy-40), Source=(cx+10,cy+40)."""
        self.line([(cx - 30, cy), (cx - 13, cy)])
        self.line([(cx - 13, cy - 14), (cx - 13, cy + 14)], w=2)
        for yy in (-12, 0, 12):
            self.line([(cx - 7, cy + yy - 5), (cx - 7, cy + yy + 5)], w=2)
        self.line([(cx - 7, cy - 12), (cx + 10, cy - 12), (cx + 10, cy - 40)])
        self.line([(cx - 7, cy + 12), (cx + 10, cy + 12), (cx + 10, cy + 40)])
        self.line([(cx - 7, cy), (cx + 10, cy), (cx + 10, cy + 12)])
        self.raw(f'<polygon points="{cx-6},{cy} {cx+1},{cy-4} {cx+1},{cy+4}" fill="#111"/>')
        # diodo de cuerpo
        bx = cx + 22
        self.line([(cx + 10, cy - 24), (bx, cy - 24), (bx, cy - 7)], w=1)
        self.line([(cx + 10, cy + 24), (bx, cy + 24), (bx, cy + 5)], w=1)
        self.raw(f'<polygon points="{bx-5},{cy+5} {bx+5},{cy+5} {bx},{cy-5}" fill="#111"/>')
        self.line([(bx - 5, cy - 6), (bx + 5, cy - 6)], w=1.4)
        self.dot(cx + 10, cy - 24)
        self.dot(cx + 10, cy + 24)
        self.text(cx + 30, cy - 4, ref, 9, "start", "bold")
        self.text(cx + 30, cy + 7, val, 8)
        # letras de las patas, para no confundir la vertical con un cable continuo
        self.text(cx + 4, cy - 30, "D", 8, "end", "bold", "#b3261e")
        self.text(cx + 4, cy + 37, "S", 8, "end", "bold", "#b3261e")
        self.text(cx - 26, cy - 5, "G", 8, "middle", "bold", "#b3261e")

    def hop_v(self, x, y1, y2, yc):
        """Cable vertical de y1 a y2 que salta sobre un cable horizontal en yc."""
        self.line([(x, y1), (x, yc - 5)])
        self.raw(f'<path d="M{x},{yc-5} A5,5 0 0 1 {x},{yc+5}" fill="none" stroke="#111" stroke-width="1.6"/>')
        self.line([(x, yc + 5), (x, y2)])

    def frame(self, sheet_no, sheet_title):
        self.rect(20, 20, W - 40, H - 40, sw=2)
        self.text(36, 48, f"Hoja {sheet_no}/{NSHEETS} — {sheet_title}", 17, "start", "bold")
        x0, y0 = 700, 742
        self.rect(x0, y0, 360, 88, fill="#fafafa", sw=1.4)
        self.line([(x0, y0 + 30), (x0 + 360, y0 + 30)], w=1)
        self.text(x0 + 10, y0 + 21, "Driver BLDC — NUCLEO-F334R8 + 3× IR2101", 12, "start", "bold")
        self.text(x0 + 10, y0 + 48, "Motor: Anaheim BLWR231D-36V-4000 · Fuente S-400-12 (12 V)", 9)
        self.text(x0 + 10, y0 + 63, f"Hoja {sheet_no}/{NSHEETS}: {sheet_title}", 9)
        self.text(x0 + 10, y0 + 78, "Rev. C · 2026-12-10 · Angel · Referencias = BOM de docs/SPEC.md §9", 9)

    def svg(self):
        body = "\n".join(self.e)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="11in" height="8.5in" viewBox="0 0 {W} {H}">'
                f'<rect width="{W}" height="{H}" fill="#fff"/>{body}</svg>')


# ======================================================================
# HOJA 1 — POTENCIA
# ======================================================================
def half_bridge(s, x0, ph, n):
    """n = 0,1,2 -> referencias del BOM."""
    U = f"U{n+1}"
    QH, QL = f"Q{2*n+1}", f"Q{2*n+2}"
    D, CB = f"D{n+1}", f"C{n+1}"
    CV, CN = f"C{n+4}", f"C{n+7}"
    RGH, RGL = f"R{2*n+1}", f"R{2*n+2}"
    RPH, RPL = f"R{2*n+7}", f"R{2*n+8}"
    RAIL, ISNS = 130, 560

    # Encabezado del bloque
    s.text(x0 + 150, 100, f"Medio puente {ph}", 11, "middle", "bold")

    # IC
    s.rect(x0 + 70, 285, 90, 165, fill="#fff")
    left = [(310, "1", "VCC"), (350, "2", "HIN"), (390, "3", "LIN"), (430, "4", "COM")]
    right = [(310, "7", "HO"), (350, "8", "VB"), (390, "6", "VS"), (430, "5", "LO")]
    for y, num, name in left:
        s.line([(x0 + 50, y), (x0 + 70, y)])
        s.text(x0 + 60, y - 3, num, 7.5, "middle", color="#555")
        s.text(x0 + 74, y + 3.5, name, 8.5)
    for y, num, name in right:
        s.line([(x0 + 160, y), (x0 + 180, y)])
        s.text(x0 + 170, y - 3, num, 7.5, "middle", color="#555")
        s.text(x0 + 156, y + 3.5, name, 8.5, "end")
    s.text(x0 + 115, 367, U, 11, "middle", "bold")
    s.text(x0 + 115, 381, "IR2101", 8.5, "middle")

    # VCC desde el riel de 12 V
    s.line([(x0 + 40, RAIL), (x0 + 40, 310), (x0 + 50, 310)])
    s.dot(x0 + 40, RAIL)
    # Desacoplo VCC
    s.line([(x0 + 40, 200), (x0 + 5, 200)])
    s.dot(x0 + 40, 200)
    s.dot(x0 + 22, 200) if False else None
    s.cap_v(x0 + 5, 200, 245, CV, "10µ", pol=True, lab="right")
    s.line([(x0 + 5, 245), (x0 + 5, 250)]); s.gnd(x0 + 5, 250)
    s.line([(x0 + 40, 200), (x0 + 40, 200)])
    # segundo capacitor a la derecha de la vertical de VCC
    s.line([(x0 + 40, 215), (x0 + 75, 215)]); s.dot(x0 + 40, 215)
    s.cap_v(x0 + 75, 215, 250, CN, "100n", lab="right")
    s.gnd(x0 + 75, 250)
    # COM a GND
    s.line([(x0 + 50, 430), (x0 + 40, 430), (x0 + 40, 445)]); s.gnd(x0 + 40, 445)
    # IN y SD
    s.netlabel(x0 + 50, 350, f"PWM_{ph}")
    s.netlabel(x0 + 50, 390, f"SD_{ph}")

    # Diodo bootstrap: VCC -> VB (salta sobre HO)
    s.line([(x0 + 40, 270), (x0 + 95, 270)]); s.dot(x0 + 40, 270)
    s.diode_h(x0 + 95, x0 + 150, 270, D, "UF4007")
    s.line([(x0 + 150, 270), (x0 + 185, 270)])
    s.hop_v(x0 + 185, 270, 350, 310)
    s.line([(x0 + 180, 350), (x0 + 185, 350)]); s.dot(x0 + 185, 350)
    # C bootstrap VB-VS
    s.cap_v(x0 + 185, 350, 390, CB, "1µ", pol=True, lab="left")
    s.dot(x0 + 185, 390)

    # MOSFET alto
    s.line([(x0 + 180, 310), (x0 + 190, 310)])
    s.res_h(x0 + 190, x0 + 214, 310, RGH, "10Ω")
    s.line([(x0 + 214, 310), (x0 + 220, 310)])
    s.nmos(x0 + 250, 310, QH, "IRFZ44N")
    s.line([(x0 + 260, 270), (x0 + 260, RAIL)]); s.dot(x0 + 260, RAIL)
    s.dot(x0 + 216, 310)
    s.res_v(x0 + 216, 310, 350, RPH, "10k", lab="left")
    s.line([(x0 + 216, 350), (x0 + 260, 350)]); s.dot(x0 + 260, 350)

    # Nodo de fase (SW) y VS
    s.line([(x0 + 260, 350), (x0 + 260, 390)])
    s.line([(x0 + 180, 390), (x0 + 260, 390)])
    s.dot(x0 + 260, 390)
    s.line([(x0 + 260, 370), (x0 + 270, 370)]); s.dot(x0 + 260, 370)
    s.netlabel(x0 + 270, 370, f"PH_{ph}", side="right")

    # MOSFET bajo
    s.line([(x0 + 180, 430), (x0 + 190, 430)])
    s.res_h(x0 + 190, x0 + 214, 430, RGL, "10Ω")
    s.line([(x0 + 214, 430), (x0 + 220, 430)])
    s.nmos(x0 + 250, 430, QL, "IRFZ44N")
    s.dot(x0 + 216, 430)
    s.res_v(x0 + 216, 430, 470, RPL, "10k", lab="left")
    s.line([(x0 + 216, 470), (x0 + 260, 470)]); s.dot(x0 + 260, 470)
    s.line([(x0 + 260, 470), (x0 + 260, ISNS)]); s.dot(x0 + 260, ISNS)


def sheet1():
    s = Sheet()
    s.frame(1, "Etapa de potencia")
    RAIL, ISNS = 130, 560
    xs = [30, 350, 670]

    # Riel +12 V
    s.line([(70, RAIL), (1000, RAIL)], w=2.2)
    s.text(80, RAIL - 8, "+12V_BUS (después del fusible)", 9, "start", "bold")
    for i, ph in enumerate("ABC"):
        half_bridge(s, xs[i], ph, i)

    # Entrada de potencia (derecha)
    s.rect(1040, 160, 30, 60, fill="#fff")
    s.text(1055, 152, "J1", 9, "middle", "bold")
    s.text(1055, 236, "12 V", 8.5, "middle")
    s.text(1055, 247, "S-400-12", 8, "middle")
    s.line([(1040, 175), (1030, 175)]); s.text(1065, 179, "+", 10, "middle", "bold")
    s.line([(1040, 205), (1030, 205)]); s.text(1065, 209, "−", 10, "middle", "bold")
    s.line([(1030, 175), (1030, 168)])
    s.fuse_v(1030, RAIL, 168, "FU1", "3 A rápido")
    s.line([(1000, RAIL), (1030, RAIL)], w=2.2); s.dot(1000, RAIL)
    s.line([(1030, 205), (1030, 230)]); s.gnd(1030, 230)
    # Capacitores de bus (se dibujan aparte con etiqueta de red)
    for cx, ref, val, pol in [(770, "C11", "1000µ 35V", True), (880, "C12", "100n", False)]:
        s.pwr(cx, 640, "+12V_BUS")
        s.cap_v(cx, 640, 700, ref, val, pol=pol, lab="right")
        s.gnd(cx, 700)
    s.text(825, 738 - 6, "Capacitores de bus: físicamente junto a los MOSFET", 8, "middle", italic=True)

    # Bus de fuentes bajas y shunt
    s.line([(xs[0] + 260, ISNS), (990, ISNS)], w=2)
    s.text(xs[0] + 268, ISNS - 6, "ISNS (fuentes de Q2, Q4, Q6)", 8.5, "start", "bold")
    s.dot(990, ISNS)
    s.res_v(990, ISNS, 640, "RS1", "0.1Ω 2W", lab="left")
    s.gnd(990, 640)
    s.line([(990, ISNS), (1005, ISNS)])
    s.netlabel(1005, ISNS, "I_SNS", side="right")
    s.text(1000, 680, "punto estrella:", 8, "middle", "bold", NOTE)
    s.text(1000, 691, "GND Nucleo aquí", 8, "middle", "bold", NOTE)

    # Motor y J2
    mx, my = 300, 660
    for i, (ph, col) in enumerate([("A", "amarillo"), ("B", "rojo grueso"), ("C", "negro grueso")]):
        y = 620 + 30 * i
        s.netlabel(140, y, f"PH_{ph}", side="left") if False else None
        s.line([(110, y), (170, y)])
        s.netlabel(110, y, f"PH_{ph}", side="left")
        s.text(176, y - 4, col, 8, "start", italic=True)
        s.line([(170, y), (240, y)])
    s.rect(240, 605, 24, 90, fill="#fff")
    s.text(252, 600, "J2", 9, "middle", "bold")
    s.line([(264, 620), (300, 620), (336, 641)])
    s.line([(264, 650), (329, 655)])
    s.line([(264, 680), (300, 680), (336, 679)])
    s.raw(f'<circle cx="365" cy="660" r="36" fill="#fff" stroke="#111" stroke-width="1.8"/>')
    s.text(365, 655, "M", 16, "middle", "bold")
    s.text(365, 672, "BLDC 3~", 8.5, "middle")
    s.text(365, 712, "BLWR231D (delta)", 8.5, "middle")
    s.text(365, 723, "R línea-línea ≈ 4.2 Ω", 8, "middle", color="#555")

    # Notas
    nx, ny = 440, 600
    s.rect(nx, ny, 245, 230 - 0, fill="#fcfcfc", sw=1)
    notes = [
        ("Notas", True, "#111"),
        ("IR2101: 1 VCC · 2 HIN · 3 LIN · 4 COM", False, "#111"),
        ("         5 LO · 6 VS · 7 HO · 8 VB", False, "#111"),
        ("IRFZ44N (TO-220): G · D · S", False, "#111"),
        ("SD_x entra a LIN (pin 3) = MOSFET bajo.", False, "#111"),
        ("Sin dead time interno: lo pone el firmware.", True, NOTE),
        ("Pull-down de LIN (R13–R15): hoja 2.", False, "#111"),
        ("C4–C9 pegados al pin VCC de cada U.", False, "#111"),
        ("Fases y bus: cable calibre 18–20.", False, "#111"),
        ("FU1 SIEMPRE puesto: la fuente da 33 A.", True, NOTE),
        ("F0–F4 = pruebas (SPEC §6), no piezas.", True, NOTE),
        ("Hay 2 rojos y 2 negros: ver SPEC §5.", True, NOTE),
    ]
    for i, (t, b, c) in enumerate(notes):
        s.text(nx + 10, ny + 18 + 17 * i, t, 9.5 if i == 0 else 8.5, "start", "bold" if b else "normal", c)
    return s.svg()


# ======================================================================
# HOJA 2 — NUCLEO E INTERFAZ
# ======================================================================
def sheet2():
    s = Sheet()
    s.frame(2, "NUCLEO-F334R8, sensores e interfaz")
    bx1, bx2, by1, by2 = 420, 680, 120, 668
    s.rect(bx1, by1, bx2 - bx1, by2 - by1, fill="#f6f8fb")
    s.text(550, 143, "NUCLEO-F334R8", 14, "middle", "bold")
    s.text(550, 157, "STM32F334R8T6 · 72 MHz", 8.5, "middle")

    # --- lado izquierdo ---
    left = [
        (170, "PA8", "D7", "TIM1_CH1", "PWM_A"),
        (210, "PA9", "D8", "TIM1_CH2", "PWM_B"),
        (250, "PA10", "D2", "TIM1_CH3", "PWM_C"),
        (310, "PB10", "D6", "GPIO", "SD_A"),
        (390, "PC7", "D9", "GPIO", "SD_B"),
        (470, "PB6", "D10", "GPIO", "SD_C"),
    ]
    for y, pin, ard, fn, net in left:
        s.line([(380, y), (bx1, y)])
        s.text(bx1 + 6, y + 3.5, f"{pin} ({ard})", 9, "start", "bold")
        s.text(bx1 + 92, y + 3.5, fn, 8, "start", color="#555")
        s.line([(300, y), (380, y)])
        s.netlabel(300, y, net)
    for i, (y, *_r) in enumerate(left[3:]):
        s.dot(345, y)
        s.res_v(345, y, y + 45, f"R{13+i}", "10k", lab="right")
        s.gnd(345, y + 45)
    s.text(270, 545, "Pull-down de SD: el puente queda", 8.5, "middle", italic=True)
    s.text(270, 556, "apagado mientras la STM32 arranca", 8.5, "middle", italic=True)
    for y, pin, net in [(590, "3V3", "+3V3"), (620, "5V", "+5V")]:
        s.line([(360, y), (bx1, y)])
        s.text(bx1 + 6, y + 3.5, pin, 9, "start", "bold")
        s.pwr(360, y, net) if False else None
        s.line([(360, y), (330, y)])
        s.text(325, y + 3.5, net, 9, "end", "bold")
    s.line([(380, 650), (bx1, 650)]); s.text(bx1 + 6, 653.5, "GND", 9, "start", "bold")
    s.line([(380, 650), (380, 655)]); s.gnd(380, 655)

    # --- lado derecho ---
    right = [
        (170, "PB3", "D3", "EXTI3", "HALL_A"),
        (250, "PB5", "D4", "EXTI5", "HALL_B"),
        (330, "PB4", "D5", "EXTI4", "HALL_C"),
        (420, "PA0", "A0", "ADC1_IN1", "POT"),
        (500, "PA1", "A1", "ADC1_IN2", "I_BUS"),
        (570, "PA6", "D12", "GPIO ↑", "DIR"),
        (630, "PA7", "D11", "GPIO ↑", "FRENO"),
    ]
    for y, pin, ard, fn, net in right:
        s.line([(bx2, y), (720, y)])
        s.text(bx2 - 6, y + 3.5, f"{pin} ({ard})", 9, "end", "bold")
        s.text(bx2 - 98, y + 3.5, fn, 8, "end", color="#555")
        s.text(726, y - 5, net, 8.5, "start", "bold", NET)

    # Hall: pull-up a 3.3 V, filtro 1 nF, conector J3
    for i, (y, col) in enumerate([(170, "azul"), (250, "verde"), (330, "blanco")]):
        s.line([(720, y), (990, y)])
        s.dot(790, y)
        s.res_v(790, y - 50, y, f"R{17+i}", "4.7k", lab="left")
        s.pwr(790, y - 50, "+3V3")
        s.dot(860, y)
        s.cap_v(860, y, y + 30, f"C{13+i}", "1n", lab="right")
        s.gnd(860, y + 30)
        s.text(985, y - 4, col, 8, "end", italic=True)
    s.rect(990, 85, 32, 285, fill="#fff")
    s.text(1006, 80, "J3", 9, "middle", "bold")
    s.text(1006, 384, "Hall", 8.5, "middle")
    jp = [(100, "+5V", "rojo delg."), (170, "HA", ""), (250, "HB", ""), (330, "HC", ""), (355, "GND", "negro delg.")]
    for y, nm, col in jp:
        s.text(1026, y + 3, nm, 8, "start", "bold")
    s.line([(990, 100), (950, 100)]); s.pwr(950, 100, "+5V")
    s.text(985, 96, "rojo delgado", 8, "end", italic=True) if False else None
    s.line([(990, 355), (950, 355), (950, 362)]); s.gnd(950, 362)

    # Potenciómetro
    y = 420
    s.line([(720, y), (880, y)])
    s.dot(820, y)
    s.cap_v(820, y, y + 32, "C16", "100n", lab="right")
    s.gnd(820, y + 32)
    s.rect(895, y - 30, 10, 60, fill="#fff", sw=1.4)
    s.raw(f'<polygon points="895,{y} 884,{y-5} 884,{y+5}" fill="#111"/>')
    s.line([(900, y - 30), (900, y - 40)]); s.pwr(900, y - 40, "+3V3")
    s.line([(900, y + 30), (900, y + 40)]); s.gnd(900, y + 40)
    s.text(912, y - 2, "RV1 10k", 8.5)
    s.text(912, y + 9, "lineal", 8.5)

    # Corriente de bus (RC)
    y = 500
    s.line([(720, y), (840, y)])
    s.dot(790, y)
    s.cap_v(790, y, y + 32, "C10", "1µ", lab="left")
    s.gnd(790, y + 32)
    s.res_h(840, 900, y, "R16", "1k")
    s.line([(900, y), (920, y)])
    s.netlabel(920, y, "I_SNS", side="right")
    s.text(870, y + 22, "τ = 1 ms → promedio de corriente", 8, "middle", italic=True)

    # Switch de dirección
    y = 570
    s.line([(720, y), (880, y)])
    s.dot(880, y)
    s.raw(f'<circle cx="880" cy="{y}" r="2.5" fill="#fff" stroke="#111"/>')
    s.line([(882, y), (918, y - 12)])
    s.raw(f'<circle cx="920" cy="{y}" r="2.5" fill="#fff" stroke="#111"/>')
    s.line([(922, y), (940, y), (940, y + 8)]); s.gnd(940, y + 8)
    s.text(900, y - 16, "SW1 DIR", 8.5, "middle", "bold")
    s.text(960, y + 4, "cerrado = sentido −", 8, "start", italic=True)

    # Botón de freno
    y = 630
    s.line([(720, y), (878, y)])
    s.raw(f'<circle cx="880" cy="{y}" r="2.5" fill="#fff" stroke="#111"/>')
    s.raw(f'<circle cx="920" cy="{y}" r="2.5" fill="#fff" stroke="#111"/>')
    s.line([(876, y - 10), (924, y - 10)], w=1.8)
    s.line([(900, y - 10), (900, y - 20)], w=1.8)
    s.line([(922, y), (940, y), (940, y + 8)]); s.gnd(940, y + 8)
    s.text(900, y - 24, "SW2 FRENO", 8.5, "middle", "bold")
    s.text(965, y + 4, "pull-up interno", 8, "start", italic=True)

    # Notas
    nx, ny = 40, 676
    s.rect(nx, ny, 640, 154, fill="#fcfcfc", sw=1)
    notes = [
        ("Notas", True, "#111"),
        ("Las etiquetas PWM_x, SD_x, PH_x e I_SNS conectan con la hoja 1.", False, "#111"),
        ("La Nucleo se alimenta por USB. Su GND va al lado de tierra de RS1 (punto estrella, hoja 1).", False, "#111"),
        ("CubeMX: depuración en Serial Wire para liberar PB3 y PB4. DIR y FRENO con pull-up interno.", False, "#111"),
        ("En la tarjeta: B1 (PC13) = RUN/STOP · LD2 (PA5) = LED · USART2 (PA2/PA3) → USB, solo depuración.", False, "#111"),
        ("J3 (Hall): rojo delgado = +5V · azul = HA · verde = HB · blanco = HC · negro delgado = GND.", False, "#111"),
        ("Hall de colector abierto: se alimentan a 5 V, pero los pull-ups R17–R19 van a 3.3 V, NUNCA a 5 V.", True, NOTE),
        ("Arrancar con FRENO presionado = prueba de alineación (SPEC §6.2).", True, NET),
        ("Ninguna señal de 12 V llega a la Nucleo: todo pasa por los IR2101.", True, NOTE),
    ]
    for i, (t, b, c) in enumerate(notes):
        s.text(nx + 10, ny + 17 + 16.5 * i, t, 9.5 if i == 0 else 8.6, "start", "bold" if b else "normal", c)
    return s.svg()


# ======================================================================
# HOJAS 3 y 4 — ARMADO EN PROTOBOARD
# ======================================================================
C_12V, C_GND, C_ISNS, C_3V3 = "#d62728", "#222222", "#7b3fa0", "#e8590c"
C_PH, C_SIG, C_HALL = "#c99700", "#2a8a3e", "#1f77b4"


class Board(Sheet):
    """Protoboard: columnas 1..ncol, filas a-j, 4 rieles (TO, TI arriba; BI, BO abajo)."""

    def setup(self, ncol, x0, p, y_to, rails):
        self.ncol, self.x0, self.p = ncol, x0, p
        y = {}
        y["TO"], y["TI"] = y_to, y_to + p
        ya = y_to + 2.7 * p
        for i, r in enumerate("abcde"):
            y[r] = ya + i * p
        yf = y["e"] + 2 * p
        for i, r in enumerate("fghij"):
            y[r] = yf + i * p
        y["BI"] = y["j"] + 1.7 * p
        y["BO"] = y["BI"] + p
        self.Y = y
        self.used = set()
        bx1, bx2 = x0 - 1.2 * p, x0 + (ncol - 1) * p + 1.2 * p
        by1, by2 = y["TO"] - 1.1 * p, y["BO"] + 1.1 * p
        self.rect(bx1, by1, bx2 - bx1, by2 - by1, fill="#f4f1ea", stroke="#b9b3a4", sw=1.4, rx=8)
        self.rect(bx1, y["e"] + 0.55 * p, bx2 - bx1, 0.9 * p, fill="#e6e1d6", stroke="none", sw=0)
        # rieles
        for key, (name, col) in rails.items():
            yy = y[key]
            off = -0.55 * p if key in ("TO",) else (0.55 * p if key == "BO" else (0.5 * p if key == "TI" else -0.5 * p))
            self.line([(x0 - 0.5 * p, yy + off), (x0 + (ncol - 1) * p + 0.5 * p, yy + off)], w=1.6, color=col)
            self.text(bx1 - 6, yy + 3.5, name, 8.5, "end", "bold", col)
        # letras y números
        for r in "abcdefghij":
            self.text(bx1 + 6, y[r] + 3, r, 7, "middle", color="#8a8475")
            self.text(bx2 - 6, y[r] + 3, r, 7, "middle", color="#8a8475")
        for c in range(1, ncol + 1):
            if c == 1 or c % 5 == 0:
                self.text(self.X(c), y["a"] - 0.62 * p, str(c), 7, "middle", color="#8a8475")
                self.text(self.X(c), y["j"] + 0.95 * p, str(c), 7, "middle", color="#8a8475")
        # agujeros
        holes = []
        for c in range(1, ncol + 1):
            for r in list("abcdefghij") + ["TO", "TI", "BI", "BO"]:
                holes.append(f'<rect x="{self.X(c)-2.2}" y="{y[r]-2.2}" width="4.4" height="4.4" rx="1" fill="#cfc8b8"/>')
        self.raw("".join(holes))

    def X(self, c):
        return self.x0 + (c - 1) * self.p

    def H(self, c, r):
        return (self.X(c), self.Y[r])

    def pin(self, c, r):
        x, y = self.H(c, r)
        self.raw(f'<circle cx="{x}" cy="{y}" r="2.6" fill="#333"/>')

    # ---------- componentes ----------
    def chip(self, c, ref, val):
        """DIP-8 con muesca a la izquierda: pines 1-4 en fila f (c..c+3), 8-5 en fila e."""
        p = self.p
        x1, x2 = self.X(c) - 0.45 * p, self.X(c + 3) + 0.45 * p
        y1, y2 = self.Y["e"] - 0.35 * p, self.Y["f"] + 0.35 * p
        for k in range(4):
            self.pin(c + k, "e"); self.pin(c + k, "f")
        self.rect(x1, y1, x2 - x1, y2 - y1, fill="#2b2b2b", stroke="#111", sw=1, rx=2)
        ym = (y1 + y2) / 2
        self.raw(f'<path d="M{x1},{ym-4} A4,4 0 0 1 {x1},{ym+4}" fill="#f4f1ea"/>')
        self.raw(f'<circle cx="{self.X(c)}" cy="{y2-4}" r="1.6" fill="#ddd"/>')
        self.text((x1 + x2) / 2, ym - 1, ref, 8, "middle", "bold", "#fff")
        self.text((x1 + x2) / 2, ym + 8, val, 6.5, "middle", color="#ddd")
        names_top = ["VB", "HO", "VS", "LO"]
        names_bot = ["VCC", "HIN", "LIN", "COM"]
        for k in range(4):
            self.text(self.X(c + k), y1 - 3, names_top[k], 5.8, "middle", color="#555") if False else None
            self.text(self.X(c + k), y2 + 7.5, f"{k+1}", 5.5, "middle", color="#666") if False else None

    def to220(self, cg, r, ref, val, side="up"):
        p = self.p
        for k in range(3):
            self.pin(cg + k, r)
        x1, x2 = self.X(cg) - 0.45 * p, self.X(cg + 2) + 0.45 * p
        yy = self.Y[r]
        self.rect(x1, yy - 0.42 * p, x2 - x1, 0.84 * p, fill="#2b2b2b", stroke="#111", sw=1, rx=2)
        for k, nm in enumerate("GDS"):
            self.text(self.X(cg + k), yy + 2.6, nm, 6.5, "middle", "bold", "#fff")
        self.text(x2 + 3, yy - 1, ref, 8, "start", "bold")
        self.text(x2 + 3, yy + 7, val, 6.5, "start", color="#555")

    def _leg(self, a, b, color="#9a9a9a", w=1.4):
        self.line([a, b], w=w, color=color)

    def resistor(self, h1, h2, label, below=False, right=False):
        (x1, y1), (x2, y2) = self.H(*h1), self.H(*h2)
        self.pin(*h1); self.pin(*h2)
        d = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        if d < 2.5 * self.p:   # de pie
            self._leg((x1, y1), (x2, y2))
            self.raw(f'<ellipse cx="{x1}" cy="{y1-0.1}" rx="4.6" ry="4.6" fill="#d9c08a" stroke="#7a6a45" stroke-width="1"/>')
            if right:
                self.text(x2 + 6, y2 + 3, label, 6.8, "start", "bold")
            else:
                self.text(x1 - 6, y1 + 3, label, 6.8, "end", "bold")
            return
        self._leg((x1, y1), (x2, y2))
        ang = __import__("math").degrees(__import__("math").atan2(y2 - y1, x2 - x1))
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        L = min(0.55 * d, 32)
        self.raw(f'<g transform="translate({cx},{cy}) rotate({ang})"><rect x="{-L/2}" y="-3.6" width="{L}" height="7.2" rx="3" fill="#d9c08a" stroke="#7a6a45" stroke-width="1"/></g>')
        ty = cy + (11 if below else -6)
        self.text(cx, ty, label, 6.8, "middle", "bold")

    def cap(self, h1, h2, label, kind="cer", below=False):
        (x1, y1), (x2, y2) = self.H(*h1), self.H(*h2)
        self.pin(*h1); self.pin(*h2)
        self._leg((x1, y1), (x2, y2))
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        if kind == "cer":
            self.raw(f'<ellipse cx="{cx}" cy="{cy}" rx="5" ry="4" fill="#e0a74a" stroke="#8a5a14" stroke-width="1"/>')
        else:   # electrolítico: + en h1, franja (pata −) hacia h2, como la pieza real vista desde arriba
            import math
            ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
            self.raw(f'<g transform="translate({cx},{cy}) rotate({ang})">'
                     f'<circle r="5.5" fill="#2d4f8a" stroke="#132a52" stroke-width="1"/>'
                     f'<path d="M1.5,-5.3 A5.5,5.5 0 0 1 1.5,5.3 Z" fill="#c9d3e6"/></g>')
            d = math.hypot(x2 - x1, y2 - y1) or 1
            ux, uy = (x1 - x2) / d, (y1 - y2) / d
            self.text(x1 + 6.5 * ux, y1 + 6.5 * uy + 3, "+", 8.5, "middle", "bold", "#132a52")
            self.text(x2 - 6.5 * ux, y2 - 6.5 * uy + 3, "−", 8.5, "middle", "bold", "#132a52")
        ty = cy + (13 if below else -7)
        self.text(cx, ty, label, 6.8, "middle", "bold")

    def diode(self, h1, h2, label):
        """Ánodo h1 -> cátodo h2."""
        (x1, y1), (x2, y2) = self.H(*h1), self.H(*h2)
        self.pin(*h1); self.pin(*h2)
        self._leg((x1, y1), (x2, y2))
        import math
        ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        self.raw(f'<g transform="translate({cx},{cy}) rotate({ang})"><rect x="-8" y="-3.5" width="16" height="7" rx="1.5" fill="#222"/><rect x="4" y="-3.5" width="3" height="7" fill="#ccc"/></g>')
        self.text(cx + 8, cy + 3, label, 6.8, "start", "bold")

    def jumper(self, h1, h2, color, bend=0.5, w=2.6):
        (x1, y1), (x2, y2) = self.H(*h1), self.H(*h2)
        self.pin(*h1); self.pin(*h2)
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        dx, dy = x2 - x1, y2 - y1
        n = (dx * dx + dy * dy) ** 0.5 or 1
        ox, oy = -dy / n * bend * self.p, dx / n * bend * self.p
        self.raw(f'<path d="M{x1},{y1} Q{mx+ox},{my+oy} {x2},{y2}" fill="none" stroke="#fff" stroke-width="{w+1.6}" stroke-linecap="round"/>')
        self.raw(f'<path d="M{x1},{y1} Q{mx+ox},{my+oy} {x2},{y2}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round"/>')

    def wire_out(self, h, pts, color, label, anchor="middle", w=2.4, lab_dy=0):
        x, y = self.H(*h)
        self.pin(*h)
        path = [(x, y)] + pts
        d = " ".join(f"{a},{b}" for a, b in path)
        self.raw(f'<polyline points="{d}" fill="none" stroke="#fff" stroke-width="{w+1.6}" stroke-linejoin="round"/>')
        self.raw(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>')
        lx, ly = pts[-1]
        self.text(lx, ly + lab_dy, label, 7.5, anchor, "bold", color if color not in ("#c99700",) else "#8a6800")


def half_bridge_bb(b, s, ph, n, col_phase):
    """Medio puente en las columnas s..s+15."""
    U, QH, QL = f"U{n+1}", f"Q{2*n+1}", f"Q{2*n+2}"
    D, CB, CV, CN = f"D{n+1}", f"C{n+1}", f"C{n+4}", f"C{n+7}"
    RGH, RGL, RPH, RPL, RSD = f"R{2*n+1}", f"R{2*n+2}", f"R{2*n+7}", f"R{2*n+8}", f"R{13+n}"
    p = b.p
    c = s + 2   # pin 1 / pin 8
    # --- mitad inferior: alimentación y entradas del IR2101 ---
    b.jumper((s + 1, "j"), (s + 1, "BO"), C_GND, bend=0.0)
    b.jumper((c, "j"), (c, "BI"), C_12V, bend=0.0)
    b.cap((c, "i"), (s + 1, "i"), f"{CV} 10µ", kind="ele", below=False) if False else None
    b.cap((c, "h"), (s + 1, "h"), "", kind="ele")
    b.text(b.X(s) - 2, b.Y["h"] + 3, f"{CV} 10µ", 6.8, "end", "bold")
    b.cap((c, "g"), (s + 1, "g"), f"{CN}", kind="cer", below=True) if False else None
    b.cap((s + 1, "g"), (c, "g"), "", kind="cer")
    b.text(b.X(s) - 2, b.Y["g"] + 3, f"{CN} 100n", 6.8, "end", "bold")
    b.jumper((c + 3, "j"), (c + 3, "BO"), C_GND, bend=0.0)
    b.resistor((c + 2, "h"), (c + 3, "h"), f"{RSD} 10k", right=True)
    b.wire_out((c + 1, "i"), [(b.X(c + 1), b.Y["BO"] + 2.2 * p)], C_SIG, f"PWM_{ph}", lab_dy=10)
    b.wire_out((c + 2, "j"), [(b.X(c + 2) + 6, b.Y["BO"] + 1.6 * p), (b.X(c + 2) + 18, b.Y["BO"] + 3.2 * p)], C_SIG, f"SD_{ph}", "start", lab_dy=10)
    b.chip(c, U, "IR2101")
    # --- mitad superior: bootstrap, MOSFET ---
    b.diode((c, "TO"), (c, "a"), D) if False else None
    b.diode((c - 1, "TO"), (c, "a"), f"{D} UF4007")
    b.cap((c, "b"), (c + 2, "b"), f"{CB} 1µ", kind="ele")
    b.resistor((c + 1, "d"), (s + 8, "d"), f"{RGH} 10Ω", below=True)
    b.to220(s + 8, "c", QH, "IRFZ44N")
    b.resistor((s + 8, "a"), (s + 10, "a"), f"{RPH} 10k")
    b.jumper((s + 9, "b"), (s + 9, "TO"), C_12V, bend=0.25)
    b.jumper((c + 2, "a"), (s + 10, "e"), C_PH, bend=-0.9, w=2.2)
    b.jumper((s + 10, "d"), (s + 14, "d"), C_PH, bend=0.0, w=3)
    b.resistor((c + 3, "b"), (s + 13, "b"), f"{RGL} 10Ω")
    b.to220(s + 13, "c", QL, "IRFZ44N")
    b.resistor((s + 13, "a"), (s + 15, "a"), f"{RPL} 10k")
    b.jumper((s + 15, "b"), (s + 15, "TI"), C_ISNS, bend=0.25)
    b.wire_out((s + 14, "a"), [(b.X(s + 14) + 4, b.Y["TO"] - 2.0 * p), (b.X(s + 14) + 4, b.Y["TO"] - 2.6 * p)], C_PH, f"PH_{ph} → motor", lab_dy=-4)
    b.text(b.X(s + 7), b.Y["TO"] - 3.4 * p - 6, f"Medio puente {ph}", 10, "middle", "bold")
    b.text(b.X(s + 7), b.Y["TO"] - 3.4 * p + 6, f"{U}, {QH}, {QL}", 8, "middle", color="#555")


def sheet3():
    b = Board()
    b.frame(3, "Armado en protoboard: etapa de potencia")
    b.setup(63, 120, 14.2, 170, {"TO": ("+12V_BUS", C_12V), "TI": ("ISNS", C_ISNS),
                               "BI": ("+12V (VCC)", C_12V), "BO": ("GND", C_GND)})
    p = b.p
    for i, (s, ph) in enumerate([(3, "A"), (23, "B"), (43, "C")]):
        half_bridge_bb(b, s, ph, i, s + 14)
    # Puente de rieles +12V arriba -> abajo (lado izquierdo)
    x1, yt = b.H(1, "TO")
    _, yb = b.H(1, "BI")
    b.pin(1, "TO"); b.pin(1, "BI")
    b.raw(f'<path d="M{x1},{yt} C{x1-14},{yt} {x1-14},{yb} {x1},{yb}" fill="none" stroke="{C_12V}" stroke-width="2.6"/>')
    # Entrada de 12 V
    b.wire_out((2, "TO"), [(b.X(2), b.Y["TO"] - 2.2 * p), (b.X(2) - 12, b.Y["TO"] - 2.2 * p)], C_12V, "", w=3)
    b.text(b.X(2) - 16, b.Y["TO"] - 2.2 * p + 3, "+12 V de FU1", 7.5, "end", "bold", C_12V)
    b.wire_out((2, "BO"), [(b.X(2), b.Y["BO"] + 1.9 * p), (b.X(2) - 12, b.Y["BO"] + 1.9 * p)], C_GND, "", w=3)
    b.text(b.X(2) - 16, b.Y["BO"] + 1.9 * p + 3, "J1 − (GND)", 7.5, "end", "bold", C_GND)
    # Capacitores de bus a la derecha
    b.jumper((61, "f"), (61, "e"), C_GND, bend=0.0)
    b.jumper((61, "j"), (61, "BO"), C_GND, bend=0.0)
    b.cap((61, "TO"), (61, "a"), "C11", kind="ele")
    b.cap((62, "TO"), (61, "b"), "", kind="cer")
    b.text(b.X(62) + 6, b.Y["b"] + 3, "C12", 6.8, "start", "bold")
    # RS1 fuera de la protoboard
    xr = b.X(63) + 1.9 * p
    b.wire_out((63, "TI"), [(xr, b.Y["TI"])], C_ISNS, "", w=3)
    b.wire_out((63, "BO"), [(xr, b.Y["BO"])], C_GND, "", w=3)
    ym1, ym2 = b.Y["TI"] + 0.6 * p, b.Y["BO"] - 0.6 * p
    b.line([(xr, b.Y["TI"]), (xr, ym1 + 30)], color=C_ISNS, w=3)
    b.line([(xr, ym1 + 90), (xr, b.Y["BO"])], color=C_GND, w=3)
    b.rect(xr - 7, ym1 + 30, 14, 60, fill="#d9c08a", stroke="#7a6a45")
    b.text(xr + 11, ym1 + 56, "RS1", 8, "start", "bold")
    b.text(xr + 11, ym1 + 66, "0.1 Ω", 7, "start")
    b.text(xr + 11, ym1 + 75, "2 W", 7, "start")
    b.text(xr + 11, ym1 + 86, "fuera de", 6.5, "start", italic=True)
    b.text(xr + 11, ym1 + 94, "la proto", 6.5, "start", italic=True)
    b.line([(xr, b.Y["TI"]), (xr, b.Y["TO"] - 2.0 * p)], color=C_ISNS, w=2)
    b.text(xr + 14, b.Y["TO"] - 2.0 * p - 5, "I_SNS → hoja 4", 7.5, "end", "bold", C_ISNS)
    b.line([(xr, b.Y["BO"]), (xr, b.Y["BO"] + 2.0 * p)], color=NOTE, w=2)
    b.text(xr + 14, b.Y["BO"] + 2.0 * p + 11, "GND estrella → Nucleo", 7.5, "end", "bold", NOTE)

    # Leyenda y tabla
    y0 = 505
    b.rect(36, y0, 640, 258, fill="#fcfcfc", sw=1)
    rows = [
        ("Conexiones fuera de la protoboard", None),
        ("+12 V: J1 + → FU1 (3 A) → riel +12V_BUS, col 2.  J1 − → riel GND, col 2.", C_12V),
        ("Puente de rieles: +12V_BUS (col 1) → riel +12V (VCC) inferior.", C_12V),
        ("Fases: col 17 / 37 / 57, fila a → J2 → motor amarillo / rojo grueso / negro grueso.", "#8a6800"),
        ("RS1: riel ISNS (col 63) → RS1 → riel GND (col 63). De ahí sale el GND estrella a la Nucleo.", C_ISNS),
        ("I_SNS: riel ISNS (col 63) → hoja 4, columna 22 de la protoboard de interfaz.", C_ISNS),
        ("PWM_A/B/C: col 6 / 26 / 46 → D7 / D8 / D2.   SD_A/B/C: col 7 / 27 / 47 → D6 / D9 / D10.", C_SIG),
        ("Cómo leerla", None),
        ("U1–U3: muesca a la izquierda, pin 1 abajo-izquierda (fila f). Las resistencias de 2 columnas van de pie.", "#111"),
        ("R13–R15 (pull-down de LIN) quedaron aquí, junto a cada driver: mismo circuito que la hoja 2.", "#111"),
        ("Si tus rieles están partidos a la mitad (cols 30–31), une cada mitad con un puente.", "#111"),
        ("C4–C6 (10 µF electrolítico): + a VCC (col 5/25/45), franja − a GND (col 4/24/44).", NOTE),
        ("C1–C3 (1 µF electrolítico): + a VB (col 5/25/45), franja − a VS (col 7/27/47). NUNCA a GND.", NOTE),
    ]
    yy = y0 + 18
    for t, col in rows:
        if col is None:
            b.text(46, yy, t, 9.5, "start", "bold")
        else:
            b.raw(f'<rect x="46" y="{yy-7}" width="10" height="5" fill="{col}"/>')
            b.text(62, yy, t, 8.2)
        yy += 19 if col is None else 17.5

    wx = 700
    b.rect(wx - 6, 505, 360, 222, fill="#fff5f4", stroke=NOTE, sw=1.4) if False else None
    b.rect(wx, 505, 360, 228, fill="#fff5f4", stroke=NOTE, sw=1.4)
    warn = [
        ("Límite de la protoboard", True),
        ("Tu protoboard: 3 A por contacto (fabricante).", False),
        ("Sobra para las pruebas F1–F3 (< 0.5 A).", False),
        ("Rotor bloqueado (~2.9 A) = al límite: antes de F4,", False),
        ("pasa la potencia a la placa perforada con esta", False),
        ("misma distribución: cada tira de 5 agujeros =", False),
        ("una pista soldada; rieles = cable desnudo cal. 18.", False),
        ("Los IRFZ44N tienen patas gruesas: si no entran,", False),
        ("suelda un tramo de alambre a cada pata.", False),
    ]
    for i, (t, bold) in enumerate(warn):
        b.text(wx + 12, 527 + 18 * i, t, 10 if bold else 8.8, "start", "bold" if bold else "normal", NOTE if bold else "#3a1210")
    return b.svg()


def sheet4():
    b = Board()
    b.frame(4, "Armado en protoboard: interfaz y cables a la Nucleo")
    b.setup(30, 140, 19, 170, {"TO": ("+3V3", C_3V3), "TI": ("GND", C_GND),
                             "BI": ("+3V3", C_3V3), "BO": ("GND", C_GND)})
    p = b.p
    Y = b.Y
    # Rieles: alimentación desde la Nucleo y puentes
    b.wire_out((1, "TO"), [(b.X(1), Y["TO"] - 1.3 * p), (b.X(1) - 30, Y["TO"] - 1.3 * p)], C_3V3, "", w=2.4)
    b.text(b.X(1) - 34, Y["TO"] - 1.3 * p + 3, "3V3 Nucleo", 7.5, "end", "bold", C_3V3)
    b.wire_out((1, "BO"), [(b.X(1), Y["BO"] + 1.3 * p), (b.X(1) - 30, Y["BO"] + 1.3 * p)], C_GND, "", w=2.4)
    b.text(b.X(1) - 34, Y["BO"] + 1.3 * p + 3, "GND Nucleo", 7.5, "end", "bold", C_GND)
    for (r1, r2, col) in [("TO", "BI", C_3V3), ("TI", "BO", C_GND)]:
        x, y1 = b.H(2, r1); _, y2 = b.H(2, r2)
        b.pin(2, r1); b.pin(2, r2)
        k = 20 if r1 == "TO" else 12
        b.raw(f'<path d="M{x},{y1} C{x-k},{y1} {x-k},{y2} {x},{y2}" fill="none" stroke="{col}" stroke-width="2.6"/>')

    # Hall A/B/C
    for i, (c, ph, col, cref, rref, pin) in enumerate([(4, "A", "azul", "C13", "R17", "D3"),
                                                       (8, "B", "verde", "C14", "R18", "D4"),
                                                       (12, "C", "blanco", "C15", "R19", "D5")]):
        b.resistor((c, "TO"), (c, "a"), rref) if False else None
        b.resistor((c - 1, "TO"), (c, "a"), f"{rref} 4.7k")
        b.jumper((c + 1, "a"), (c + 1, "TI"), C_GND, bend=0.2)
        b.cap((c, "c"), (c + 1, "c"), f"{cref} 1n", kind="cer")
        hx = b.X(c) + 3
        hx = b.X(c) + 0.5 * p
        b.wire_out((c, "b"), [(hx, Y["b"] - 0.4 * p), (hx, Y["TO"] - 2.4 * p)], C_HALL if ph != "C" else "#777", f"Hall {ph} ({col})", lab_dy=-5)
        b.wire_out((c, "e"), [(b.X(c), Y["e"] + 0.9 * p)], C_SIG, "", w=0.1) if False else None
        b.wire_out((c, "d"), [(b.X(c) + 9, Y["d"]), (b.X(c) + 9, Y["e"] + 1.0 * p)], C_SIG, f"→ {pin}", lab_dy=10) if False else None
        b.wire_out((c, "d"), [(b.X(c) + 9, Y["d"] + 0.4 * p)], C_SIG, f"→ {pin}", "start", lab_dy=3)
    b.wire_out((14, "TI"), [(b.X(14) + 8, Y["TO"] - 1.6 * p), (b.X(14) + 8, Y["TO"] - 2.4 * p)], C_GND, "Hall GND (negro delg.)", "start", lab_dy=-5)
    b.text(b.X(14) + 8, Y["TO"] - 3.5 * p, "Hall +5V (rojo delgado) → 5V de la Nucleo, directo", 8, "start", "bold", C_12V)

    # Potenciómetro (abajo, cols 16/18/20)
    for c in (16, 18, 20):
        b.pin(c, "g")
    x1, x2 = b.X(16) - 8, b.X(20) + 8
    b.rect(x1, Y["g"] - 9, x2 - x1, 18, fill="#3d6fb6", stroke="#1e3e70", rx=3)
    b.raw(f'<circle cx="{b.X(18)}" cy="{Y["g"]}" r="6" fill="#ccd6e6" stroke="#1e3e70"/>')
    b.text(b.X(18), Y["g"] - 13, "RV1 10k", 7.5, "middle", "bold")
    b.jumper((16, "j"), (16, "BI"), C_3V3, bend=0.0)
    b.jumper((20, "j"), (20, "BO"), C_GND, bend=0.0)
    b.cap((18, "i"), (20, "i"), "C16 100n", kind="cer", below=True)
    b.wire_out((18, "h"), [(b.X(17), Y["h"] + 0.5 * p), (b.X(17), Y["BO"] + 2.0 * p)], C_SIG, "→ A0 (POT)", lab_dy=11)

    # Filtro RC de corriente
    b.wire_out((22, "a"), [(b.X(22), Y["TO"] - 2.4 * p)], C_ISNS, "I_SNS (hoja 3)", lab_dy=-5)
    b.resistor((22, "c"), (26, "c"), "R16 1k")
    b.cap((26, "b"), (27, "b"), "C10 1µ", kind="cer")
    b.jumper((27, "a"), (27, "TI"), C_GND, bend=0.2)
    b.wire_out((26, "d"), [(b.X(26) + 9, Y["d"] + 0.4 * p)], C_SIG, "→ A1 (I_BUS)", "start", lab_dy=3)

    # GND estrella
    b.wire_out((30, "BO"), [(b.X(30) + 30, Y["BO"]), (b.X(30) + 30, Y["BO"] + 2.0 * p)], NOTE, "GND estrella", "middle", lab_dy=11)
    b.text(b.X(30) + 30, Y["BO"] + 2.0 * p + 21, "(lado tierra de RS1, hoja 3)", 7, "middle", color=NOTE)

    # Interruptores fuera de la protoboard
    sy = 560
    for i, (nm, pin, txt, col) in enumerate([("SW1 DIR (palanca)", "D12", "cerrado = sentido −", 24), ("SW2 FRENO (botón)", "D11", "mantener = freno", 28)]):
        sx = 260 + 230 * i
        b.raw(f'<circle cx="{sx}" cy="{sy}" r="3" fill="#fff" stroke="#111" stroke-width="1.4"/><circle cx="{sx+40}" cy="{sy}" r="3" fill="#fff" stroke="#111" stroke-width="1.4"/>')
        if i == 0:
            b.line([(sx + 2, sy - 2), (sx + 38, sy - 14)], w=1.8)
        else:
            b.line([(sx - 4, sy - 10), (sx + 44, sy - 10)], w=1.8); b.line([(sx + 20, sy - 10), (sx + 20, sy - 20)], w=1.8)
        b.text(sx + 20, sy + 22, nm, 8.5, "middle", "bold")
        b.text(sx + 20, sy + 35, txt, 7.5, "middle", italic=True)
        b.line([(sx - 3, sy), (sx - 40, sy)], w=2.4, color=C_SIG)
        b.text(sx - 44, sy + 3, f"→ {pin}", 8, "end", "bold", C_SIG)
        xc, yc = b.H(col, "BO")
        b.pin(col, "BO")
        b.raw(f'<polyline points="{sx+43},{sy} {sx+60},{sy} {sx+60},{yc+18} {xc},{yc+18} {xc},{yc}" fill="none" stroke="{C_GND}" stroke-width="2.4"/>')

    # Tabla de cables a la Nucleo
    tx, ty = 735, 78
    b.text(tx, ty, "Cables a la Nucleo", 11, "start", "bold")
    hdr = ["Nucleo", "Pin", "Señal", "Viene de"]
    cols = [tx, tx + 50, tx + 95, tx + 160]
    rows = [
        ("D7", "PA8", "PWM_A", "Potencia col 6"),
        ("D8", "PA9", "PWM_B", "Potencia col 26"),
        ("D2", "PA10", "PWM_C", "Potencia col 46"),
        ("D6", "PB10", "SD_A", "Potencia col 7"),
        ("D9", "PC7", "SD_B", "Potencia col 27"),
        ("D10", "PB6", "SD_C", "Potencia col 47"),
        ("D3", "PB3", "HALL_A", "Interfaz col 4"),
        ("D4", "PB5", "HALL_B", "Interfaz col 8"),
        ("D5", "PB4", "HALL_C", "Interfaz col 12"),
        ("A0", "PA0", "POT", "Interfaz col 18"),
        ("A1", "PA1", "I_BUS", "Interfaz col 26"),
        ("D12", "PA6", "DIR", "SW1"),
        ("D11", "PA7", "FRENO", "SW2"),
        ("3V3", "—", "+3V3", "Riel + de interfaz"),
        ("5V", "—", "+5V", "Hall rojo delgado"),
        ("GND", "—", "GND", "Riel − de interfaz"),
    ]
    yy = ty + 20
    for k, h in enumerate(hdr):
        b.text(cols[k], yy, h, 8.5, "start", "bold", "#555")
    b.line([(tx, yy + 5), (tx + 325, yy + 5)], w=1, color="#999")
    for r in rows:
        yy += 16.5
        for k, v in enumerate(r):
            b.text(cols[k], yy, v, 8.5, "start", "bold" if k in (0, 2) else "normal",
                   C_SIG if k == 2 and r[2] not in ("+3V3", "+5V", "GND") else "#111")
    b.text(tx, yy + 20, "D-pines: headers Arduino (CN5/CN9). 3V3, 5V y GND: header", 7.8, "start", italic=True)
    b.text(tx, yy + 31, "de alimentación (CN6). B1 y LD2 ya están en la tarjeta.", 7.8, "start", italic=True)

    # Notas
    ny = 620
    b.rect(36, ny, 640, 108, fill="#fcfcfc", sw=1)
    notes = [
        ("Notas", True, "#111"),
        ("Pull-ups de los Hall (R17–R19) al riel de 3.3 V, NUNCA a 5 V.", True, NOTE),
        ("Un solo cable de GND entre esta protoboard y la de potencia: al lado de tierra de RS1.", False, "#111"),
        ("Cables de Hall lejos de los de fase (o trenzados con su GND) para evitar ruido.", False, "#111"),
        ("Los rieles de esta protoboard son de 3.3 V y GND en ambos lados: el 5V solo va a los Hall.", False, "#111"),
    ]
    for i, (t, bold, col) in enumerate(notes):
        b.text(46, ny + 18 + 18 * i, t, 9.5 if i == 0 else 8.6, "start", "bold" if bold else "normal", col)
    return b.svg()


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "Esquematico Driver BLDC STM32.pdf")
    tmp = []
    for i, svg in enumerate([sheet1(), sheet2(), sheet3(), sheet4()], 1):
        p = os.path.join("/tmp", f"bldc_sheet{i}.svg")
        open(p, "w").write(svg)
        tmp.append(p)
    subprocess.run(["rsvg-convert", "-f", "pdf", "-o", out] + tmp, check=True)
    print("OK ->", out)
