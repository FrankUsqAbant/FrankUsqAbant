#!/usr/bin/env python3
"""Rota los proyectos del README (solo toca lo que hay entre los marcadores PROJECTS).

- Muestra 6 a la vez: 4 de portafolio (topic `portfolio` o `featured`) y 2 del resto.
- En cada cambio entran los que siguen, en orden alfabético, a los que están en pantalla:
  no se repite ni se salta ninguno. No se cuenta por reloj porque GitHub atrasa u omite
  la mayoría de los horarios: pidiendo uno cada media hora concede unos 3 al día.
- Entre un cambio y otro pasan al menos 3 h; con Run workflow cambian al momento.
- Un repo creado en los últimos 14 días sale siempre primero (uno por cambio).
- Un repo nuevo entra solo: basta con que sea público y tenga homepage (Website).
  Usa su captura si existe (`frank-abanto/proyectos/<repo>.webp`, `docs/preview.webp`…);
  si no, Chrome le toma la foto a su web.
- Si la web de un proyecto está caída, no sale.
- La tarjeta se dibuja una sola vez en `assets/cards/` (y `movil/`); rotar solo cambia el README.
  Si una web cambió: Actions > Update featured projects > Run workflow, y escribe el
  nombre del repo en "refrescar" para tomarle una foto nueva.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import html
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from fichas import FICHAS

USUARIO = "FrankUsqAbant"
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(RAIZ, "README.md")
TARJETAS = "assets/cards"
# Directo al archivo: pasar por github.com añade una redirección y tarda el triple.
RAW = f"https://raw.githubusercontent.com/{USUARIO}/{USUARIO}/main/assets"
INICIO, FIN = "<!-- PROJECTS:START -->", "<!-- PROJECTS:END -->"
DE_PORTAFOLIO, DEL_RESTO = 4, 2
HORAS_MINIMAS = 3
DIAS_NUEVO = 14
# El perfil, el sitio viejo, el sitio principal y la tarjeta ya tienen su propio enlace.
EXCLUIDOS = {"frankusqabant", "abanto.dev", "frank-abanto", "frankusqabant.github.io"}


def pedir(url: str, api: bool = False) -> bytes:
    cab = {"User-Agent": "FrankUsqAbant-profile-readme"}
    ficha = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if api and ficha:
        cab["Authorization"] = f"Bearer {ficha}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=15) as r:
        return r.read()


def web(repo: dict) -> str | None:
    url = (repo.get("homepage") or "").strip()
    if url and not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url if "." in urllib.parse.urlparse(url).netloc else None


def caida(url: str) -> bool:
    """Solo si responde claramente mal dos veces: no existe o da error del servidor."""
    for _ in range(2):
        try:
            pedir(url)
            return False
        except urllib.error.HTTPError as e:
            if e.code not in (404, 410) and e.code < 500:
                return False
        except urllib.error.URLError as e:
            if not isinstance(e.reason, socket.gaierror):
                return False
        except Exception:
            return False
    return True


def captura(nombre: str) -> bytes | None:
    base = f"https://raw.githubusercontent.com/{USUARIO}"
    for ruta in (
        f"frank-abanto/HEAD/proyectos/{nombre}.webp",
        f"{nombre}/HEAD/docs/preview.webp",
        f"{USUARIO}/HEAD/assets/projects/{nombre}.webp",
        f"{nombre}/HEAD/docs/preview.png",
        f"{nombre}/HEAD/preview.webp",
    ):
        try:
            return pedir(f"{base}/{ruta}")
        except Exception:
            continue
    return None


def foto(url: str) -> bytes | None:
    """Foto de la web con el Chrome que ya trae GitHub Actions."""
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        return None
    with tempfile.TemporaryDirectory() as carpeta:
        salida = os.path.join(carpeta, "foto.png")
        try:
            subprocess.run(
                [chrome, "--headless=new", "--no-sandbox", "--hide-scrollbars", "--window-size=1200,750",
                 "--virtual-time-budget=9000", f"--user-data-dir={carpeta}/perfil", f"--screenshot={salida}", url],
                timeout=60, check=True, capture_output=True,
            )
            from PIL import Image, ImageStat

            if max(ImageStat.Stat(Image.open(salida).convert("RGB")).stddev) < 6:
                print(f"La foto de {url} salió en blanco: se intentará en el próximo cambio.")
                return None
            with open(salida, "rb") as f:
                return f.read()
        except Exception as e:
            print(f"Sin foto de {url}: {e}")
            return None


def titulo(repo: dict) -> str:
    if repo["name"] in FICHAS:
        return FICHAS[repo["name"]][0]
    return repo["name"].replace("-", " ").replace("_", " ").title()


def preparar_tarjeta(repo: dict) -> bool:
    destinos = [os.path.join(RAIZ, TARJETAS, sub, repo["name"] + ".svg") for sub in ("", "movil")]
    refrescar = os.environ.get("REFRESCAR", "").strip() == repo["name"]
    lista = all(map(os.path.isfile, destinos))
    if lista and not refrescar:
        return True
    imagen = (refrescar and foto(web(repo))) or captura(repo["name"]) or foto(web(repo))
    if not imagen:
        return lista
    try:
        from tarjetas import MOVIL, NORMAL, tarjeta

        dibujos = [tarjeta(repo["name"], titulo(repo), repo.get("description") or "", imagen, m) for m in (NORMAL, MOVIL)]
    except Exception as e:  # una tarjeta que falla no debe frenar la rotación
        print(f"Sin tarjeta para {repo['name']}: {e}")
        return lista
    for destino, svg in zip(destinos, dibujos):
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
    return True


def en_pantalla(texto: str) -> tuple[list[str], datetime | None]:
    """Los proyectos que muestra el README, en orden, y cuándo entraron."""
    bloque = texto[texto.index(INICIO):texto.index(FIN)]
    nombres = [n for n in re.findall(r"/cards/movil/([\w.-]+)\.svg", bloque) if n != "codigo"]
    cambio = re.search(r"<!-- Cambio: (\S+) -->", bloque)
    return nombres, datetime.fromisoformat(cambio[1]) if cambio else None


def siguientes(lista: list[dict], cuantos: int, antes: list[str]) -> list[dict]:
    """Los que siguen, en orden alfabético, al último de la lista que estuvo en pantalla."""
    lista = sorted(lista, key=lambda r: r["name"].lower())
    vistos = [n.lower() for n in antes if any(r["name"] == n for r in lista)]
    desde = next((i for i, r in enumerate(lista) if vistos and r["name"].lower() > vistos[-1]), 0)
    return (lista[desde:] + lista[:desde])[:cuantos]


def elegir(repos: list[dict], ahora: datetime, antes: list[str]) -> list[dict]:
    nuevos = [
        r for r in repos
        if (ahora - datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))).days < DIAS_NUEVO
    ]
    primero = siguientes(nuevos, 1, antes[:1])
    otros = [r for r in repos if r not in primero]
    portafolio = [r for r in otros if {"portfolio", "featured"} & set(r.get("topics") or [])]
    resto = [r for r in otros if r not in portafolio]
    sale = primero + siguientes(portafolio, DE_PORTAFOLIO - len(primero), antes) + siguientes(resto, DEL_RESTO, antes)
    sale += [r for r in repos if r not in sale]
    return sale[:DE_PORTAFOLIO + DEL_RESTO]


def enlace(destino: str, archivo: str, alto: int, alt: str) -> str:
    """Media fila. En pantalla ancha reserva su alto: así la página no salta al cargar."""
    normal, movil = f"{RAW}/{archivo.format('')}", f"{RAW}/{archivo.format('movil/')}"
    return (
        f'<a href="{html.escape(destino)}"><picture><source media="(max-width: 767px)" srcset="{movil}">'
        f'<source media="(min-width: 1300px)" srcset="{normal}" width="49.9%" height="{alto}">'
        f'<img src="{normal}" width="49.9%" align="top" alt="{html.escape(alt)}"></picture></a>'
    )


def cuadricula(repos: list[dict]) -> str:
    """Dos tarjetas por fila y, colgando de cada una, el hilo que lleva a su código."""
    filas = []
    for i in range(0, len(repos), 2):
        par = repos[i:i + 2]
        filas.append("".join(enlace(web(r), "cards/{}" + r["name"] + ".svg", 349, titulo(r)) for r in par))
        filas.append("".join(enlace(r["html_url"], "cards/{}codigo.svg", 67, "Ver el código de " + titulo(r)) for r in par))
    return '<p align="center">\n' + "<br>\n".join(filas) + "\n</p>"


def main() -> None:
    datos = json.loads(pedir(f"https://api.github.com/users/{USUARIO}/repos?type=owner&per_page=100", api=True))
    repos = [
        r for r in datos
        if not (r["fork"] or r["archived"] or r["private"]) and r["name"].lower() not in EXCLUIDOS and web(r)
    ]
    with ThreadPoolExecutor(8) as varios:
        mal = [r["name"] for r, m in zip(repos, varios.map(lambda r: caida(web(r)), repos)) if m]
    if mal:
        print("No salen, su web no responde: " + ", ".join(mal))
    repos = [r for r in repos if r["name"] not in mal and preparar_tarjeta(r)]
    if not repos:
        raise SystemExit("No hay proyectos que mostrar: el README queda como está.")
    cuando = os.environ.get("ROTATION_DATE")
    ahora = datetime.fromisoformat(cuando).replace(tzinfo=timezone.utc) if cuando else datetime.now(timezone.utc)
    with open(README, encoding="utf-8") as f:
        texto = f.read()
    if INICIO not in texto or FIN not in texto:
        raise SystemExit("Faltan los marcadores PROJECTS en README.md")
    antes, cambio = en_pantalla(texto)
    a_mano = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and not os.environ.get("REFRESCAR", "").strip()
    reciente = cambio and ahora - cambio < timedelta(hours=HORAS_MINIMAS)
    if reciente and not a_mano and set(antes) <= {r["name"] for r in repos}:
        print(f"Siguen las mismas: cambiaron hace menos de {HORAS_MINIMAS} h.")
        return
    sale = elegir(repos, ahora, antes)
    bloque = f"{INICIO}\n<!-- Cambio: {ahora.isoformat(timespec='minutes')} -->\n{cuadricula(sale)}\n{FIN}"
    nuevo = re.sub(re.escape(INICIO) + ".*?" + re.escape(FIN), lambda _: bloque, texto, count=1, flags=re.S)
    with open(README, "w", encoding="utf-8", newline="\n") as f:
        f.write(nuevo)
    print(f"{len(repos)} proyectos en rotación. Ahora: " + ", ".join(r["name"] for r in sale))


if __name__ == "__main__":
    main()
