#!/usr/bin/env python3
"""Rota los proyectos del README (solo toca lo que hay entre los marcadores PROJECTS).

- Muestra 6 por turno: 4 de portafolio (topic `portfolio` o `featured`) y 2 del resto.
- Cada turno (6 h) pasa a los siguientes, no repite los del turno anterior mientras
  haya otros, y en un día pasan todos.
- Un repo creado en los últimos 14 días sale siempre primero (uno por turno).
- Un repo nuevo entra solo: basta con que sea público y tenga homepage (Website).
  Usa su captura si existe (`frank-abanto/proyectos/<repo>.webp`, `docs/preview.webp`…);
  si no, Chrome le toma la foto a su web.
- La tarjeta se dibuja una sola vez en `assets/cards/`; rotar solo cambia el README.
  Si una web cambió: Actions > Update featured projects > Run workflow, y escribe el
  nombre del repo en "refrescar" para tomarle una foto nueva.
"""
from __future__ import annotations

from datetime import datetime, timezone
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request

from fichas import FICHAS

USUARIO = "FrankUsqAbant"
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(RAIZ, "README.md")
TARJETAS = "assets/cards"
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
    destino = os.path.join(RAIZ, TARJETAS, repo["name"] + ".svg")
    refrescar = os.environ.get("REFRESCAR", "").strip() == repo["name"]
    if os.path.isfile(destino) and not refrescar:
        return True
    imagen = (refrescar and foto(web(repo))) or captura(repo["name"]) or foto(web(repo))
    if not imagen:
        return os.path.isfile(destino)
    try:
        from tarjetas import tarjeta

        svg = tarjeta(repo["name"], titulo(repo), repo.get("description") or "", imagen)
    except Exception as e:  # una tarjeta que falla no debe frenar la rotación
        print(f"Sin tarjeta para {repo['name']}: {e}")
        return False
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


def cuadricula(repos: list[dict]) -> str:
    filas = []
    for i in range(0, len(repos), 2):
        filas.append("\n".join(
            f'<a href="{html.escape(web(r))}"><img src="{TARJETAS}/{r["name"]}.svg" width="49.2%" alt="{html.escape(titulo(r))}"></a>'
            for r in repos[i:i + 2]
        ))
    codigo = " · ".join(f'<a href="{r["html_url"]}">{html.escape(titulo(r))}</a>' for r in repos)
    return '<p align="center">\n' + "\n".join(filas) + f"\n</p>\n<p align=\"center\"><sub>Código: {codigo}</sub></p>"


def main() -> None:
    datos = json.loads(pedir(f"https://api.github.com/users/{USUARIO}/repos?type=owner&per_page=100", api=True))
    repos = [
        r for r in datos
        if not (r["fork"] or r["archived"] or r["private"]) and r["name"].lower() not in EXCLUIDOS and web(r)
    ]
    repos = [r for r in repos if preparar_tarjeta(r)]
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
