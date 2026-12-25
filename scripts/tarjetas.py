"""Tarjetas de proyecto como retazos de tela (corte zigzag, costura y captura).

Los textos se convierten a trazos: la tarjeta se ve igual en cualquier equipo.
Requiere: fonttools, brotli, pillow.
"""
from __future__ import annotations

import base64
import html
import io
import os

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from PIL import Image

from fichas import FICHAS, ficha_nueva

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUENTES = {
    "recta": TTFont(os.path.join(AQUI, "assets/fuentes/instrument-serif-400.woff2")),
    "cursiva": TTFont(os.path.join(AQUI, "assets/fuentes/instrument-serif-400-italic.woff2")),
}
ANCHO, MARGEN = 472, 3
MAX_TEXTO = 428

# La versión de celular lleva letras más grandes, corte más grueso y una foto más ligera.
NORMAL = {"alto": 396, "foto": (560, 336), "titulo": (39, 334), "frase": (30, 370), "corte": (9, 5), "costura": ("2.2", "9 6")}
MOVIL = {"alto": 412, "foto": (420, 252), "titulo": (49, 337), "frase": (37, 381), "corte": (14, 8), "costura": ("3.4", "14 9")}

# Franja de la captura que se ve (en una captura de 1200 x 750): el borde no corta botones ni textos.
CORTE = {
    "artesano-barra-cevichera": (0, 703),
    "astro-sitio-web": (25, 720),
    "aurea-dental": (0, 680),
    "cascanuez": (0, 698),
    "chavez-originals": (0, 698),
    "lomos-libres": (8, 728),
    "parallax": (28, 748),
    "Proyecto-Library": (22, 742),
    "starter-project-eleventy": (0, 673),
}


def _glifo(fuente, letra):
    mapa = fuente.getBestCmap()
    return mapa.get(ord(letra))


def ancho(cual: str, texto: str, tam: float) -> float:
    f = FUENTES[cual]
    return sum(f["hmtx"][_glifo(f, c)][0] for c in texto if _glifo(f, c)) * tam / f["head"].unitsPerEm


class Pluma(BasePen):
    """Trazos relativos y en enteros: las letras repetidas quedan iguales y al comprimir pesan la mitad."""

    def __init__(self, glifos):
        super().__init__(glifos)
        self.d, self.x, self.p, self.inicio = "", 0, (0, 0), (0, 0)

    def _pasos(self, orden, *puntos):
        fin = [(round(a), round(b)) for a, b in puntos]
        self.d += orden + " ".join(f"{a - self.p[0]} {b - self.p[1]}" for a, b in fin).replace(" -", "-")
        self.p = fin[-1]

    def _moveTo(self, p):
        self.p = self.inicio = (round(p[0]), round(p[1]))
        self.d += f"M{self.p[0] + self.x} {self.p[1]}"

    def _lineTo(self, p):
        self._pasos("l", p)

    def _qCurveToOne(self, a, b):
        self._pasos("q", a, b)

    def _curveToOne(self, a, b, c):
        self._pasos("c", a, b, c)

    def _closePath(self):
        self.d += "z"
        self.p = self.inicio


def trazo(cual: str, texto: str, x: float, y: float, tam: float, color: str) -> str:
    f = FUENTES[cual]
    glifos, k = f.getGlyphSet(), tam / f["head"].unitsPerEm
    pluma = Pluma(glifos)
    for c in texto:
        g = _glifo(f, c)
        if g:
            glifos[g].draw(pluma)
            pluma.x += f["hmtx"][g][0]
    return f'<path fill="{color}" transform="translate({x} {y}) scale({k:.5f} {-k:.5f})" d="{pluma.d}"/>'


def limpiar(cual: str, texto: str) -> str:
    """Quita lo que la fuente no sabe dibujar (emojis, otros alfabetos)."""
    return " ".join("".join(c for c in texto if c == " " or _glifo(FUENTES[cual], c)).split())


def recortar(cual: str, texto: str, tam: float) -> str:
    if ancho(cual, texto, tam) <= MAX_TEXTO:
        return texto
    trozos = texto.split(", ")  # mejor una frase entera hasta la coma que una cortada a medias
    while len(trozos) > 1:
        trozos.pop()
        if ancho(cual, ", ".join(trozos), tam) <= MAX_TEXTO:
            return ", ".join(trozos)
    palabras = texto.split()
    while len(palabras) > 1 and ancho(cual, " ".join(palabras) + "…", tam) > MAX_TEXTO:
        palabras.pop()
    while len(palabras) > 1 and palabras[-1].lower() in {"y", "o", "e", "de", "del", "la", "el", "los", "las", "con", "para", "por", "en", "a", "un", "una", "que", "su"}:
        palabras.pop()
    corto = " ".join(palabras).rstrip(",.;:")
    while ancho(cual, corto + "…", tam) > MAX_TEXTO:
        corto = corto[:-1]
    return corto + "…"


def zigzag(w: float, h: float, paso: float, d: float) -> str:
    nx, ny = round((w - 2 * d) / paso), round((h - 2 * d) / paso)
    sx, sy = (w - 2 * d) / nx / 2, (h - 2 * d) / ny / 2
    return (
        f"M{d} {d}"
        + f"l{sx:.2f} {-d}l{sx:.2f} {d}" * nx
        + f"l{d} {sy:.2f}l{-d} {sy:.2f}" * ny
        + f"l{-sx:.2f} {d}l{-sx:.2f} {-d}" * nx
        + f"l{-d} {-sy:.2f}l{d} {-sy:.2f}" * ny
        + "z"
    )


def color_de(im: Image.Image) -> str:
    """Color de tela para un repo nuevo: el más vivo de su captura, oscurecido."""
    chica = im.resize((48, 30)).quantize(8).convert("RGB")
    vivo = max(chica.getcolors(2000), key=lambda c: (max(c[1]) - min(c[1])) * c[0] ** 0.4)[1]
    k = 105 / max(max(vivo), 1)
    return "#%02x%02x%02x" % tuple(min(255, int(v * k) + 12) for v in vivo)


def ficha(nombre: str, titulo: str, descripcion: str, im: Image.Image) -> tuple[str, str, str]:
    if nombre in FICHAS:
        return FICHAS[nombre]
    frase = limpiar("cursiva", ficha_nueva(nombre, descripcion)[1]) or "Proyecto web"
    return limpiar("recta", titulo) or nombre, frase[0].upper() + frase[1:], color_de(im)


def tarjeta(nombre: str, titulo: str, descripcion: str, imagen: bytes, m: dict = NORMAL) -> str:
    im = Image.open(io.BytesIO(imagen)).convert("RGB")
    titulo, frase, color = ficha(nombre, titulo, descripcion, im)
    w, h = im.size
    arriba, abajo = (min(h, w * y / 1200) for y in CORTE.get(nombre, (0, 720)))
    lado = (w - (abajo - arriba) / 0.6) / 2
    im = im.crop((int(lado), int(arriba), int(w - lado), int(abajo))).resize(m["foto"], Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "WEBP", quality=56, method=6)
    foto = base64.b64encode(b.getvalue()).decode()
    (tt, yt), (tf, yf), (grueso, puntada), alto = m["titulo"], m["frase"], m["costura"], m["alto"]
    titulo, frase = recortar("recta", titulo, tt), recortar("cursiva", frase, tf)
    borde = zigzag(ANCHO, alto, *m["corte"])
    nombre_alt = html.escape(f"{titulo}: {frase}", quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-MARGEN} 0 {ANCHO + 2 * MARGEN} {alto}" width="{ANCHO + 2 * MARGEN}" height="{alto}" role="img" aria-label="{nombre_alt}">'
        '<defs><pattern id="t" width="4" height="4" patternUnits="userSpaceOnUse"><path d="M0 1h2M2 3h2" stroke="#fff" stroke-opacity=".05"/><path d="M1 2v2M3 0v2" stroke="#000" stroke-opacity=".2"/></pattern>'
        '<clipPath id="c"><rect x="22" y="22" width="428" height="257" rx="3"/></clipPath>'
        '<linearGradient id="l" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#fff" stop-opacity=".13"/><stop offset=".6" stop-color="#000" stop-opacity=".12"/><stop offset="1" stop-color="#000" stop-opacity=".34"/></linearGradient>'
        f'<path id="b" d="{borde}"/></defs>'
        "<style>.k{animation:k .8s ease-out both}@keyframes k{from{opacity:0}}@media(prefers-reduced-motion:reduce){.k{animation:none}}</style><g class=\"k\">"
        f'<use href="#b" fill="{color}"/><use href="#b" fill="url(#l)"/><use href="#b" fill="url(#t)"/>'
        f'<image href="data:image/webp;base64,{foto}" x="22" y="22" width="428" height="257" preserveAspectRatio="none" clip-path="url(#c)"/>'
        f'<rect x="15" y="15" width="442" height="271" rx="5" fill="none" stroke="#f4f2ee" stroke-width="{grueso}" stroke-dasharray="{puntada}" stroke-linecap="round"/>'
        + trazo("recta", titulo, 22, yt, tt, "#f4f2ee") + trazo("cursiva", frase, 22, yf, tf, "#e6ded1") + "</g></svg>\n"
    )
