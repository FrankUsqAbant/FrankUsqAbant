#!/usr/bin/env python3
"""Update only the README projects grid between PROJECTS markers.

Always renders 6 public, non-fork, non-archived repos with a valid homepage
and a real hero preview image:
- Slot 1: pinned official portfolio (`frank-abanto`).
- Up to 2 fresh spotlight slots: newly created repos (last 14 days), newest first.
- Remaining slots: deterministic daily rotation combining `portfolio`/`featured`
  repos and the rest of the valid public demos so the grid varies every day.

Generates responsive self-contained SVG cards in `assets/cards/<repo>.svg`
rendered as inline-wrapping links (`width="272"`): 3x2 grid on desktop/laptop
and 1 comfortable full-proportion card per row on mobile (375px).
Stdlib only (no pip).
"""
from __future__ import annotations

import base64
from datetime import date, datetime, timezone
import html
import json
import os
import re
import sys
import textwrap
import urllib.error
import urllib.parse
import urllib.request

USERNAME = "FrankUsqAbant"
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT_DIR, "README.md")
if not os.path.isfile(README):
    README = "README.md"
    ROOT_DIR = os.path.dirname(os.path.abspath(README))

CARDS_DIR_REL = "assets/cards"
START = "<!-- PROJECTS:START -->"
END = "<!-- PROJECTS:END -->"
MAX_PROJECTS = 6
NEW_PROJECT_DAYS = 14
MAX_NEW_SLOTS = 2
MIN_GENERAL_SLOTS = 2
CARD_RENDER_WIDTH = 272
TIMEOUT = 10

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

MIME_BY_EXT = {
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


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
        with urllib.request.urlopen(req, timeout=5) as resp:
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


def short_host(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.rstrip("/")
    label = f"{host}{path}" if path and len(host) + len(path) <= 36 else host
    return label[:36]


def rotate_pick(pool: list[dict], count: int, seed: int, step: int = 1) -> list[dict]:
    if count <= 0 or not pool:
        return []
    n = len(pool)
    start = (seed * step) % n
    take = min(count, n)
    return [pool[(start + i) % n] for i in range(take)]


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


def load_image_data_uri(thumb: str) -> str:
    ext = os.path.splitext(urllib.parse.urlparse(thumb).path)[1].lower()
    mime = MIME_BY_EXT.get(ext, "image/webp")
    if thumb.startswith(("http://", "https://")):
        req = urllib.request.Request(thumb, headers={"User-Agent": "FrankUsqAbant-profile-readme"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = resp.read()
    else:
        here = os.path.dirname(os.path.abspath(README))
        with open(os.path.join(here, thumb), "rb") as f:
            data = f.read()
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime};base64,{b64}"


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


def clean_description(repo: dict) -> str:
    name = repo["name"]
    if name == "frank-abanto":
        return "Portafolio oficial con titular en canvas/WebGL y proyectos desde GitHub."
    text = " ".join((repo.get("description") or "").split()).strip()
    if not text:
        return f"{display_title(repo)} · Proyecto demo"
    # Strip trailing boilerplate demo tag since the SVG card shows a clean badge.
    text = re.sub(r"\s*[·\-—]\s*proyecto\s+(demo|de\s+pr[aá]ctica)\.?\s*$", "", text, flags=re.I)
    return text.rstrip(".") + "."


def wrap_two_lines(text: str, width: int = 44) -> tuple[str, str]:
    lines = textwrap.wrap(text, width=width)
    if not lines:
        return ("", "")
    if len(lines) == 1:
        return (lines[0], "")
    line1 = lines[0]
    rest = " ".join(lines[1:])
    if len(rest) > width:
        rest = rest[: width - 1].rsplit(" ", 1)[0].rstrip(".,;:·- ") + "…"
    return (line1, rest)


def build_card_svg(repo: dict) -> str:
    name = repo["name"]
    title = display_title(repo)
    desc = clean_description(repo)
    line1, line2 = wrap_two_lines(desc, width=44)
    web = sanitize_homepage(repo.get("homepage")) or repo.get("html_url") or f"https://github.com/{USERNAME}/{name}"
    domain = short_host(web)
    thumb = thumbnail(repo) or ""
    data_uri = load_image_data_uri(thumb)

    is_official = name == "frank-abanto"
    badge_label = "OFICIAL" if is_official else "DEMO"
    badge_w = 56 if is_official else 44
    badge_x = 344 - badge_w
    badge_tx = badge_x + badge_w / 2
    badge_fill = "#0E293B" if is_official else "#111C2E"
    badge_stroke = "#22D3EE" if is_official else "#2A4A62"
    badge_color = "#22D3EE" if is_official else "#5EEAD4"

    clip_id = re.sub(r"[^a-zA-Z0-9_-]", "_", name)

    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<svg xmlns="http://www.w3.org/2000/svg" width="360" height="316" viewBox="0 0 360 316" role="img">'
        f"<title>{html.escape(title)} — {html.escape(domain)}</title>"
        "<defs>"
        f'<clipPath id="img_{clip_id}"><rect x="12" y="12" width="336" height="210" rx="10"/></clipPath>'
        "</defs>"
        '<rect x="1" y="1" width="358" height="314" rx="14" fill="#0B1220" stroke="#1E3A4C" stroke-width="1.5"/>'
        '<rect x="12" y="12" width="336" height="210" rx="10" fill="#111C2E"/>'
        f'<image href="{data_uri}" x="12" y="12" width="336" height="210" '
        f'preserveAspectRatio="xMidYMid slice" clip-path="url(#img_{clip_id})"/>'
        '<rect x="12" y="12" width="336" height="210" rx="10" fill="none" stroke="#1E3A4C" stroke-width="1"/>'
        f'<text x="16" y="246" fill="#E6F1FF" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif" '
        f'font-size="16" font-weight="700">{html.escape(title)}</text>'
        f'<rect x="{badge_x}" y="231" width="{badge_w}" height="20" rx="10" fill="{badge_fill}" stroke="{badge_stroke}" stroke-width="1"/>'
        f'<text x="{badge_tx:.1f}" y="244.5" text-anchor="middle" fill="{badge_color}" '
        f'font-family="JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" '
        f'font-size="9.5" font-weight="700">{badge_label}</text>'
        f'<text x="16" y="267" fill="#94A3B8" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif" '
        f'font-size="12">{html.escape(line1)}</text>'
        f'<text x="16" y="284" fill="#94A3B8" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif" '
        f'font-size="12">{html.escape(line2)}</text>'
        f'<text x="16" y="303" fill="#22D3EE" font-family="JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" '
        f'font-size="11">↗ {html.escape(domain)}</text>'
        "</svg>\n"
    )


def write_cards(repos: list[dict]) -> list[str]:
    here = os.path.dirname(os.path.abspath(README))
    cards_dir = os.path.join(here, CARDS_DIR_REL)
    os.makedirs(cards_dir, exist_ok=True)
    expected: set[str] = set()
    written_paths: list[str] = []
    for repo in repos:
        fname = f"{repo['name']}.svg"
        expected.add(fname)
        svg = build_card_svg(repo)
        out = os.path.join(cards_dir, fname)
        old = open(out, "r", encoding="utf-8").read() if os.path.isfile(out) else None
        if old != svg:
            with open(out, "w", encoding="utf-8") as f:
                f.write(svg)
        written_paths.append(f"{CARDS_DIR_REL}/{fname}")
    # Remove stale cards so the repo stays lightweight.
    for existing in os.listdir(cards_dir):
        if existing.endswith(".svg") and existing not in expected:
            os.remove(os.path.join(cards_dir, existing))
    return written_paths


def render_grid(repos: list[dict]) -> str:
    if not repos:
        return "<sub>Aún no hay repositorios públicos con demo activa.</sub>\n"
    card_links = []
    code_links = []
    for repo in repos:
        name = repo["name"]
        title = display_title(repo)
        repo_url = repo.get("html_url") or f"https://github.com/{USERNAME}/{name}"
        web = sanitize_homepage(repo.get("homepage")) or repo_url
        card_src = f"{CARDS_DIR_REL}/{name}.svg"
        alt = html.escape(title if name == "frank-abanto" else f"{title}, proyecto demo")
        card_links.append(
            f'  <a href="{html.escape(web)}">'
            f'<img src="{html.escape(card_src)}" width="{CARD_RENDER_WIDTH}" alt="{alt}"></a>'
        )
        code_links.append(f'<a href="{html.escape(repo_url)}">{html.escape(title)}</a>')

    cards_block = "<p align=\"center\">\n" + "\n".join(card_links) + "\n</p>"
    code_block = (
        '<p align="center">\n'
        f'  <sub>Código en GitHub: {" · ".join(code_links)}</sub>\n'
        "</p>"
    )
    return cards_block + "\n" + code_block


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
    write_cards(repos)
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
