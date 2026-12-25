#!/usr/bin/env python3
"""Rota los proyectos del README (solo toca lo que hay entre los marcadores PROJECTS).

- Muestra 6 por turno: 4 de portafolio (topic `portfolio` o `featured`) y 2 del resto.
- Cada turno (6 h) pasa a los siguientes, no repite los del turno anterior mientras
  haya otros, y en un día pasan todos.
- Un repo creado en los últimos 14 días sale siempre primero (uno por turno).
- Un repo nuevo entra solo: basta con que sea público y tenga homepage (Website).
  Usa su captura si existe (`frank-abanto/proyectos/<repo>.webp`, `docs/preview.webp`…);
  si no, Chrome le toma la foto a su web.
- Si la web de un proyecto está caída, ese turno no sale.
- La tarjeta se dibuja una sola vez en `assets/cards/` (y `movil/`); rotar solo cambia el README.
  Si una web cambió: Actions > Update featured projects > Run workflow, y escribe el
  nombre del repo en "refrescar" para tomarle una foto nueva.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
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
HORAS_POR_TURNO = 6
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
                print(f"La foto de {url} salió en blanco: se intentará en el próximo turno.")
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


def turno_de(lista: list[dict], cuantos: int, turno: int) -> list[dict]:
    if not lista:
        return []
    return [lista[(turno * cuantos + i) % len(lista)] for i in range(min(cuantos, len(lista)))]


def elegir(repos: list[dict], ahora: datetime) -> list[dict]:
    turno = int(ahora.timestamp() // (HORAS_POR_TURNO * 3600))
    repos = sorted(repos, key=lambda r: r["name"].lower())
    portafolio = [r for r in repos if {"portfolio", "featured"} & set(r.get("topics") or [])]
    resto = [r for r in repos if r not in portafolio]
    sale = turno_de(portafolio, DE_PORTAFOLIO, turno) + turno_de(resto, DEL_RESTO, turno)
    nuevos = [
        r for r in repos
        if (ahora - datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))).days <= DIAS_NUEVO
    ]
    if nuevos:
        n = nuevos[turno % len(nuevos)]
        sale = [n] + [r for r in sale if r is not n]
    total = DE_PORTAFOLIO + DEL_RESTO
    sale += [r for r in repos if r not in sale]
    return sale[:total]


def enlace(destino: str, archivo: str, alto: int, alt: str) -> str:
    """Media fila. En pantalla ancha lleva su medida exacta: así la página no salta al cargar."""
    normal, movil = f"{RAW}/{archivo.format('')}", f"{RAW}/{archivo.format('movil/')}"
    return (
        f'<a href="{html.escape(destino)}"><picture><source media="(max-width: 767px)" srcset="{movil}">'
        f'<source media="(min-width: 1300px)" srcset="{normal}" width="415" height="{alto}">'
        f'<img src="{normal}" width="49.9%" align="top" alt="{html.escape(alt)}"></picture></a>'
    )


def cuadricula(repos: list[dict]) -> str:
    """Dos tarjetas por fila y, colgando de cada una, el hilo que lleva a su código."""
    filas = []
    for i in range(0, len(repos), 2):
        par = repos[i:i + 2]
        filas.append("".join(enlace(web(r), "cards/{}" + r["name"] + ".svg", 344, titulo(r)) for r in par))
        filas.append("".join(enlace(r["html_url"], "cards/{}codigo.svg", 66, "Ver el código de " + titulo(r)) for r in par))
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
        print("Fuera por este turno, su web no responde: " + ", ".join(mal))
    repos = [r for r in repos if r["name"] not in mal and preparar_tarjeta(r)]
    if not repos:
        raise SystemExit("No hay proyectos que mostrar: el README queda como está.")
    cuando = os.environ.get("ROTATION_DATE")
    ahora = datetime.fromisoformat(cuando).replace(tzinfo=timezone.utc) if cuando else datetime.now(timezone.utc)
    sale = elegir(repos, ahora)
    with open(README, encoding="utf-8") as f:
        texto = f.read()
    if INICIO not in texto or FIN not in texto:
        raise SystemExit("Faltan los marcadores PROJECTS en README.md")
    nuevo = re.sub(re.escape(INICIO) + ".*?" + re.escape(FIN), lambda _: f"{INICIO}\n{cuadricula(sale)}\n{FIN}", texto, count=1, flags=re.S)
    with open(README, "w", encoding="utf-8", newline="\n") as f:
        f.write(nuevo)
    print(f"{len(repos)} proyectos en rotación. Ahora: " + ", ".join(r["name"] for r in sale))


if __name__ == "__main__":
    main()
