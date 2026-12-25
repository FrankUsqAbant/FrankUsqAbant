"""Nombre, frase y color de tela de cada proyecto."""

from __future__ import annotations

import re

# Color de la tela y frase corta. Un repo nuevo no necesita estar aquí:
# el color sale de su captura y la frase, de su descripción.
FICHAS = {
    "artesano-barra-cevichera": ("Artesano", "Carta de una cevichería", "#1f5a6b"),
    "aurea-dental": ("Áurea Dental", "Citas de una clínica dental", "#7a6238"),
    "cascanuez": ("Cascanuez", "Carta de un salón de té", "#2c5a47"),
    "chavez-originals": ("Chavez Originals", "Vitrina de calzado", "#14532f"),
    "concepto-un-dia": ("Concepto Un día", "Arrastra el sol, cambia el día", "#9a5532"),
    "hostal-aguilar": ("Hostal Aguilar", "Reservas por WhatsApp", "#3a3163"),
    "jireh-pasteleria": ("JIRÉH Pastelería", "Arma tu torta en vivo", "#6a3a22"),
    "kasa-nord": ("Kasa Nord", "Inmobiliaria en Lima", "#6b5a45"),
    "konoha-ramen-sushi": ("Konoha", "Carta de ramen y sushi", "#755d4d"),
    "lomos-libres": ("Lomos Libres", "Carta de lomos saltados", "#0c2c74"),
    "PlatosYa": ("PlatosYa", "Pedidos para restaurantes", "#7d2f1c"),
    "shekinah-shawarma": ("Shekináh Shawarma", "Carta de un local de shawarmas", "#7a1f1f"),
    "simple-yoga-elite": ("Simple Yoga Elite", "Estudio de yoga boutique", "#574a2c"),
    "vertice-moda": ("Vértice Moda", "Sastrería con probador digital", "#6e3a26"),
    "astro-sitio-web": ("Hogwarts Legacy Fan Site", "Práctica con Astro", "#34495a"),
    "pagina-taller-maquetacion": ("Portafolio CV", "Práctica sin frameworks", "#2b4a5e"),
    "parallax": ("Marvel Parallax", "Práctica de animación al bajar", "#6b1a1a"),
    "PokeAPI": ("Pokédex", "Práctica con los 151 de Kanto", "#7c2a2a"),
    "Proyecto-Library": ("Read is to Think", "Práctica: biblioteca de clásicos", "#4b3a78"),
    "revista-de-proyectos": ("Revista de Proyectos", "Mis proyectos, para hojear", "#1d4f4a"),
    "starter-project-eleventy": ("Starter Eleventy", "Plantilla para sitios rápidos", "#3a4a86"),
}


def ficha_nueva(nombre: str, descripcion: str | None) -> tuple[str, str]:
    """Título y frase de un repo que no está arriba: salen de su descripción «Nombre — frase. Detalle»."""
    titulo, guion, frase = re.sub(r"\s+–\s+", " — ", descripcion or "").partition(" — ")
    if not guion:
        titulo, frase = "", titulo.rsplit(" · ", 1)[-1]
    titulo = titulo.strip()
    if not 0 < len(titulo) <= 32:
        palabras = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", re.sub(r"[-_]+", " ", nombre)).split()
        titulo = " ".join(p[0].upper() + p[1:] for p in palabras) or nombre
    frase = re.split(r"[:.](?=\s|$)|\s·\s", frase, maxsplit=1)[0].strip(" .,;:")
    return titulo, frase or "Proyecto web"
