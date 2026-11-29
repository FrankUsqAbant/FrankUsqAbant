#!/usr/bin/env python3
"""Update only the README projects grid between PROJECTS markers.

Always renders 6 public, non-fork, non-archived repos with a valid homepage:
- Slot 1: pinned official portfolio (`frank-abanto`).
- Up to 2 fresh spotlight slots: newly created repos (last 14 days), newest first.
- Remaining slots: deterministic daily rotation combining `portfolio`/`featured`
  repos and the rest of the valid public demos so the grid varies every day.
Stdlib only (no pip).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

USERNAME = "FrankUsqAbant"
README = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")
if not os.path.isfile(README):
    README = "README.md"

START = "<!-- PROJECTS:START -->"
END = "<!-- PROJECTS:END -->"
MAX_PROJECTS = 6
NEW_PROJECT_DAYS = 14
MAX_NEW_SLOTS = 2
MIN_GENERAL_SLOTS = 2
TIMEOUT = 8

# Exclusions (case-insensitive): profile repo and deprecated old portfolio.
EXCLUDED = {"frankusqabant", "abanto.dev"}
PINNED = ("frank-abanto",)

# Friendly titles for known repos; new repos fall back to a prettified name.
TITLES = {
    "frank-abanto": "Portafolio",
    "chavez-originals": "Chavez Originals",
    "jireh-pasteleria": "JIRÉH Pastelería",
    "hostal-aguilar": "Hostal Aguilar",
    "concepto-un-dia": "Concepto Un Día",
    "extracto": "Extracto",
    "kasa-nord": "Kasa Nord",
    "FrankUsqAbant.github.io": "Tarjeta Digital",
    "PlatosYa": "PlatosYa",
    "PokeAPI": "PokéAPI",
    "Proyecto-Library": "Proyecto Library",
    "aurea-dental": "Áurea Dental",
    "vertice-moda": "Vértice Moda",
    "simple-yoga-elite": "Simple Yoga Elite",
    "revista-de-proyectos": "Revista de Proyectos",
    "astro-sitio-web": "Astro Sitio Web",
    "starter-project-eleventy": "Starter Eleventy",
    "parallax": "Parallax",
    "pagina-taller-maquetacion": "Taller Maquetación",
}

DEMO_HINTS = (
    "proyecto demo",
    "proyecto de práctica",
    "proyecto de practica",
    "web demo",
    "app de práctica",
    "app de practica",
    "landing de práctica",
    "landing de practica",
    "de práctica",
    "de practica",
    "ficticia",
    "ficticio",
)

BADGE_CODE = (
    "https://img.shields.io/badge/C%C3%B3digo-0B1220"
    "?style=flat&logo=github&logoColor=22D3EE"
)
BADGE_WEB = "https://img.shields.io/badge/Web-22D3EE?style=flat&logoColor=0B1220"


def token() -> str:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""


def rotation_date() -> date:
    override = os.environ.get("ROTATION_DATE", "").strip()
    if override:
        return date.fromisoformat(override)
    return datetime.now(timezone.utc).date()


def parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def api(path: str, params: dict | None = None) -> object:
    url = "https://api.github.com" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "FrankUsqAbant-profile-readme",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    t = token()
    if t:
        headers["Authorization"] = f"Bearer {t}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.load(resp)


def head_ok(url: str, max_bytes: int = 1_000_000) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "FrankUsqAbant-profile-readme"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            if getattr(resp, "status", 200) >= 400:
                return False
            length = resp.headers.get("Content-Length")
            if length and int(length) > max_bytes:
                return False
            return True
    except Exception:
        return False


def sanitize_homepage(url: str | None) -> str | None:
    if not url:
        return None
    url = url.strip()
    if not url:
        return None
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower().split(":")[0]
    if not host or "." not in host:
        return None
    if host in {"abanto.dev", "www.abanto.dev", "frank-abanto.pages.dev"}:
        return "https://frank-abanto.pages.dev/"
    return url


def rotate_pick(pool: list[dict], count: int, seed: int, step: int = 1) -> list[dict]:
    if count <= 0 or not pool:
        return []
    n = len(pool)
    start = (seed * step) % n
    take = min(count, n)
    return [pool[(start + i) % n] for i in range(take)]


def list_featured(today: date | None = None) -> list[dict]:
    today = today or rotation_date()
    day_seed = today.toordinal()

    eligible: dict[str, dict] = {}
    page = 1
    while page <= 3:
        repos = api(
            f"/users/{USERNAME}/repos",
            {
                "type": "owner",
                "sort": "pushed",
                "direction": "desc",
                "per_page": 100,
                "page": page,
            },
        )
        if not isinstance(repos, list) or not repos:
            break
        for repo in repos:
            if repo.get("fork") or repo.get("archived") or repo.get("private"):
                continue
            rname = repo["name"]
            if rname.lower() in EXCLUDED:
                continue
            if rname not in PINNED and not sanitize_homepage(repo.get("homepage")):
                continue
            if not thumbnail(repo):
                continue
            eligible[rname] = repo
        if len(repos) < 100:
            break
        page += 1

    selected: list[dict] = []
    chosen: set[str] = set()

    def add_repo(repo: dict) -> None:
        rname = repo["name"]
        if rname not in chosen and len(selected) < MAX_PROJECTS:
            chosen.add(rname)
            selected.append(repo)

    # 1. Pinned official portfolio always first.
    for pname in PINNED:
        if pname in eligible:
            add_repo(eligible[pname])

    # 2. Newly created repos (last NEW_PROJECT_DAYS days) get automatic spotlight.
    fresh = []
    for repo in eligible.values():
        if repo["name"] in chosen:
            continue
        created = parse_iso_date(repo.get("created_at"))
        if created and 0 <= (today - created).days <= NEW_PROJECT_DAYS:
            fresh.append(repo)
    fresh.sort(key=lambda r: (r.get("created_at") or "", r.get("pushed_at") or ""), reverse=True)
    for repo in fresh[:MAX_NEW_SLOTS]:
        add_repo(repo)

    # 3. Remaining slots rotate daily across featured (portfolio/featured) and general demos.
    featured_pool = []
    general_pool = []
    for repo in eligible.values():
        if repo["name"] in chosen:
            continue
        topics = {t.lower() for t in (repo.get("topics") or [])}
        if "portfolio" in topics or "featured" in topics:
            featured_pool.append(repo)
        else:
            general_pool.append(repo)

    featured_pool.sort(key=lambda r: r["name"].lower())
    general_pool.sort(key=lambda r: r["name"].lower())

    remaining = MAX_PROJECTS - len(selected)
    if remaining > 0:
        general_target = min(len(general_pool), max(MIN_GENERAL_SLOTS, remaining - len(featured_pool)))
        featured_target = min(len(featured_pool), remaining - general_target)

        for repo in rotate_pick(featured_pool, featured_target, day_seed, step=1):
            add_repo(repo)
        for repo in rotate_pick(general_pool, general_target, day_seed, step=max(1, general_target)):
            add_repo(repo)

    # 4. Backfill if either pool had fewer items than expected.
    if len(selected) < MAX_PROJECTS:
        leftover = [r for r in featured_pool + general_pool if r["name"] not in chosen]
        for repo in rotate_pick(leftover, MAX_PROJECTS - len(selected), day_seed, step=1):
            add_repo(repo)

    return selected[:MAX_PROJECTS]


def display_title(repo: dict) -> str:
    name = repo["name"]
    if name in TITLES:
        return TITLES[name]
    return name.replace("-", " ").replace("_", " ").title()


def truncate_text(text: str, limit: int = 82) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(".,;:·- ")
    return cut + "…"


def card_description(repo: dict) -> str:
    name = repo["name"]
    text = (repo.get("description") or "").strip()
    if name == "frank-abanto":
        return "Portafolio oficial con titular en canvas/WebGL y proyectos desde GitHub."
    if not text:
        text = display_title(repo)
    low = text.lower()
    has_demo = any(hint in low for hint in DEMO_HINTS)
    if has_demo:
        return truncate_text(text, 82)
    base = truncate_text(text.rstrip("."), 64)
    return f"{base} · Proyecto demo"


def thumbnail(repo: dict) -> str | None:
    if "_thumbnail" in repo:
        return repo["_thumbnail"]
    name = repo["name"]
    here = os.path.dirname(os.path.abspath(README))
    for ext in ("webp", "jpg", "png"):
        rel = f"assets/projects/{name}.{ext}"
        if os.path.isfile(os.path.join(here, rel)):
            repo["_thumbnail"] = rel
            return rel
    branch = repo.get("default_branch") or "main"
    for path in (
        "preview.webp",
        "og.webp",
        "docs/preview.webp",
        "docs/og.webp",
        "preview.png",
        "og.png",
        "docs/preview.png",
        "docs/og.png",
    ):
        url = f"https://raw.githubusercontent.com/{USERNAME}/{name}/{branch}/{path}"
        if head_ok(url):
            repo["_thumbnail"] = url
            return url
    repo["_thumbnail"] = None
    return None


def render_card(repo: dict) -> str:
    name = repo["name"]
    title = display_title(repo)
    desc = card_description(repo)
    repo_url = repo.get("html_url") or f"https://github.com/{USERNAME}/{name}"
    web = sanitize_homepage(repo.get("homepage"))
    thumb = thumbnail(repo) or ""
    link = web or repo_url
    alt = html.escape(title if name == "frank-abanto" else f"{title}, proyecto demo")
    web_badge = ""
    if web:
        web_badge = (
            f'\n  <a href="{html.escape(web)}">'
            f'<img src="{BADGE_WEB}" alt="Web"></a>'
        )
    return f"""<td width="33%" align="center" valign="top">
  <a href="{html.escape(link)}">
    <img src="{html.escape(thumb)}" width="600" alt="{alt}">
  </a>
  <br>
  <strong>{html.escape(title)}</strong>
  <br>
  <sub>{html.escape(desc)}</sub>
  <br><br>
  <a href="{html.escape(repo_url)}"><img src="{BADGE_CODE}" alt="Código"></a>{web_badge}
</td>"""


def render_grid(repos: list[dict]) -> str:
    if not repos:
        return "<sub>Aún no hay repositorios públicos con demo activa.</sub>\n"
    rows = []
    for i in range(0, len(repos), 3):
        chunk = repos[i : i + 3]
        cells = "\n".join(render_card(r) for r in chunk)
        # Pad so a short last row does not stretch a single card.
        missing = 3 - len(chunk)
        pads = '\n<td width="33%"></td>' * missing
        rows.append(f"<tr>\n{cells}{pads}\n</tr>")
    return "<table>\n" + "\n".join(rows) + "\n</table>"


def inject(readme: str, grid: str) -> str:
    if START not in readme or END not in readme:
        raise SystemExit("README.md no tiene los marcadores PROJECTS:START / PROJECTS:END")
    block = f"{START}\n{grid}\n{END}"
    return re.sub(
        re.escape(START) + r".*?" + re.escape(END),
        lambda _: block,
        readme,
        count=1,
        flags=re.DOTALL,
    )


def main() -> int:
    if len(sys.argv) > 1:
        global README
        README = sys.argv[1]
    repos = list_featured()
    grid = render_grid(repos)
    with open(README, "r", encoding="utf-8") as f:
        original = f.read()
    updated = inject(original, grid)
    if updated == original:
        print("Sin cambios en la sección de proyectos.")
        return 0
    with open(README, "w", encoding="utf-8") as f:
        f.write(updated)
    names = ", ".join(r["name"] for r in repos) or "(ninguno)"
    print(f"README actualizado: {names}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
