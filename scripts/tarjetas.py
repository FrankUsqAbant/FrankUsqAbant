"""Tarjetas de proyecto como retazos de tela (corte zigzag, costura y captura).

Los textos se convierten a trazos: la tarjeta se ve igual en cualquier equipo.
Requiere: fonttools, brotli, pillow.
"""
from __future__ import annotations

import base64
import html
import io
import os
import re

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image

from fichas import FICHAS

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUENTES = {
    "recta": TTFont(os.path.join(AQUI, "assets/fuentes/instrument-serif-400.woff2")),
    "cursiva": TTFont(os.path.join(AQUI, "assets/fuentes/instrument-serif-400-italic.woff2")),
}
ANCHO, ALTO = 472, 396
MAX_TEXTO = 428

# Altura visible de la captura (de 750) cuando el corte normal deja algo a medias.
CORTE = {"chavez-originals": 698, "cascanuez": 698, "artesano-barra-cevichera": 703}


def _glifo(fuente, letra):
    mapa = fuente.getBestCmap()
    return mapa.get(ord(letra))


def ancho(cual: str, texto: str, tam: float) -> float:
    f = FUENTES[cual]
    return sum(f["hmtx"][_glifo(f, c)][0] for c in texto if _glifo(f, c)) * tam / f["head"].unitsPerEm


def trazo(cual: str, texto: str, x: float, y: float, tam: float) -> str:
    f = FUENTES[cual]
    glifos, k = f.getGlyphSet(), tam / f["head"].unitsPerEm
    pluma = SVGPathPen(glifos, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    for c in texto:
        g = _glifo(f, c)
        if g:
            glifos[g].draw(TransformPen(pluma, (k, 0, 0, -k, x, y)))
            x += f["hmtx"][g][0] * k
    return pluma.getCommands()


def recortar(cual: str, texto: str, tam: float) -> str:
    if ancho(cual, texto, tam) <= MAX_TEXTO:
        return texto
    palabras = texto.split()
    while len(palabras) > 1 and ancho(cual, " ".join(palabras) + "…", tam) > MAX_TEXTO:
        palabras.pop()
    while len(palabras) > 1 and palabras[-1].lower() in {"y", "o", "e", "de", "del", "la", "el", "los", "las", "con", "para", "por", "en", "a", "un", "una", "que", "su"}:
        palabras.pop()
    return " ".join(palabras).rstrip(",.;:") + "…"


def zigzag(w: float, h: float, paso: float = 9, d: float = 5) -> str:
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
    frase = re.split(r"\s+[—–·]\s+", descripcion or "", maxsplit=1)[-1]
    frase = re.split(r"[:.]", frase, maxsplit=1)[0].strip() or "Proyecto web"
    return titulo, frase[0].upper() + frase[1:], color_de(im)


def tarjeta(nombre: str, titulo: str, descripcion: str, imagen: bytes) -> str:
    im = Image.open(io.BytesIO(imagen)).convert("RGB")
    titulo, frase, color = ficha(nombre, titulo, descripcion, im)
    w, h = im.size
    alto = min(h, w * CORTE.get(nombre, 720) / 1200)
    lado = (w - alto / 0.6) / 2
    im = im.crop((int(lado), 0, int(w - lado), int(alto))).resize((640, 384), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "WEBP", quality=56, method=6)
    foto = base64.b64encode(b.getvalue()).decode()
    titulo, frase = recortar("recta", titulo, 39), recortar("cursiva", frase, 30)
    borde = zigzag(ANCHO, ALTO)
    nombre_alt = html.escape(f"{titulo}: {frase}", quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ANCHO} {ALTO}" width="{ANCHO}" height="{ALTO}" role="img" aria-label="{nombre_alt}">'
        '<defs><pattern id="t" width="4" height="4" patternUnits="userSpaceOnUse"><path d="M0 1h2M2 3h2" stroke="#fff" stroke-opacity=".05"/><path d="M1 2v2M3 0v2" stroke="#000" stroke-opacity=".2"/></pattern>'
        '<clipPath id="c"><rect x="22" y="22" width="428" height="257" rx="3"/></clipPath>'
        '<linearGradient id="l" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#fff" stop-opacity=".13"/><stop offset=".6" stop-color="#000" stop-opacity=".12"/><stop offset="1" stop-color="#000" stop-opacity=".34"/></linearGradient>'
        f'<path id="b" d="{borde}"/></defs>'
        "<style>.k{animation:k .8s ease-out both}@keyframes k{from{opacity:0}}@media(prefers-reduced-motion:reduce){.k{animation:none}}</style><g class=\"k\">"
        f'<use href="#b" fill="{color}"/><use href="#b" fill="url(#l)"/><use href="#b" fill="url(#t)"/>'
        f'<image href="data:image/webp;base64,{foto}" x="22" y="22" width="428" height="257" preserveAspectRatio="none" clip-path="url(#c)"/>'
        '<rect x="15" y="15" width="442" height="271" rx="5" fill="none" stroke="#f4f2ee" stroke-width="2.2" stroke-dasharray="9 6" stroke-linecap="round"/>'
        f'<path fill="#f4f2ee" d="{trazo("recta", titulo, 22, 334, 39)}"/>'
        f'<path fill="#e6ded1" d="{trazo("cursiva", frase, 22, 370, 30)}"/></g></svg>\n'
    )
