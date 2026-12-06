#!/usr/bin/env python3
"""Rebuild the project cards (assets/cards/*.svg) and the project section of README.md from the GitHub API.
Standard library only. Needs the gh CLI (preinstalled on GitHub Actions runners) with GH_TOKEN set there.
Local test: REPOS=name1,name2 python3 scripts/build_profile.py"""
import base64, html, io, json, os, re, subprocess, textwrap
from datetime import datetime

OWNER = os.environ.get("OWNER", "SKABDULAHMED8")
OLDEST_FIRST = True  # shortcut: chronological by creation date; set False for newest first
LOGO_MAX_BYTES = 2_000_000  # source file limit; bitmaps are shrunk to 96 px (needs Pillow, else only files under 60 KB are used)
W, H = 440, 168
CONTACTS = [  # label, link, neon colour
    ("Email", "mailto:skabdulahmed1438@gmail.com", "#22D3EE"),
    ("LinkedIn", "https://www.linkedin.com/in/abdul-ahmed-shaik-61447a257/", "#818CF8"),
    ("Portfolio", "https://skabdulahmed8.github.io/aask-portfolio/", "#E879F9"),
]
LIVE_COLORS = ["#4ADE80", "#22D3EE", "#FACC15", "#FB923C"]
MIME = {"png": "image/png", "svg": "image/svg+xml", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}
CURATED = json.load(open("data/repos.json")) if os.path.exists("data/repos.json") else {}


def gh(path):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None


def gh_raw(path):
    r = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw", path], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def list_repos():
    names = os.environ.get("REPOS")
    if names:
        return [x for x in (gh(f"repos/{OWNER}/{n.strip()}") for n in names.split(",")) if x]
    out, page = [], 1
    while True:
        chunk = gh(f"users/{OWNER}/repos?per_page=100&type=owner&page={page}") or []
        out += chunk
        if len(chunk) < 100:
            return out
        page += 1


def is_complete(repo):
    """Public, original, not the profile repo, has a README and real content beyond a licence."""
    if repo.get("private") or repo.get("fork") or repo["name"] == OWNER:
        return False
    files = gh(f"repos/{OWNER}/{repo['name']}/contents") or []
    names = [f["name"].lower() for f in files]
    has_readme = any(n.startswith("readme") for n in names)
    real = [n for n in names if not n.startswith(("license", "readme", ".gitignore", ".gitattributes"))]
    return has_readme and len(real) >= 1


def readme_summary(name):
    r = gh(f"repos/{OWNER}/{name}/readme")
    if not r:
        return ""
    text = base64.b64decode(r["content"]).decode("utf-8", "replace")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[([^\]]*)\]\([^)]*\)", r"\1", text)
    for line in text.splitlines():
        line = re.sub(r"[*_`>#]", "", line).strip()
        if len(line) >= 40 and not line.startswith(("|", "-", "=")):
            return line
    return ""


def logo_data_uri(repo, path, ext):
    raw = gh_raw(f"repos/{OWNER}/{repo['name']}/contents/{path}?ref={repo.get('default_branch', 'main')}")
    if not raw:
        return None
    if ext != "svg":
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(raw)).convert("RGBA")
            img.thumbnail((96, 96))
            buf = io.BytesIO()
            img.save(buf, "PNG", optimize=True)
            raw, ext = buf.getvalue(), "png"
        except ImportError:
            if len(raw) > 60_000:
                return None
        except Exception:
            return None
    if len(raw) > 120_000:
        return None
    return f"data:{MIME[ext]};base64," + base64.b64encode(raw).decode()


def find_logo(repo, hint=None):
    if hint:
        ext = hint.rsplit(".", 1)[-1].lower()
        return logo_data_uri(repo, hint, ext) if ext in MIME else None
    branch = repo.get("default_branch", "main")
    tree = gh(f"repos/{OWNER}/{repo['name']}/git/trees/{branch}?recursive=1")
    if not tree:
        return None
    best = None
    for item in tree.get("tree", []):
        if item["type"] != "blob" or item["path"].count("/") > 2:
            continue
        base = item["path"].rsplit("/", 1)[-1].lower()
        m = re.fullmatch(r"(?:.*[-_ ])?(logo|icon|mark)(?:[-_ ].*)?\.(png|svg|jpe?g|webp)", base)
        if not m or "favicon" in base or item.get("size", 0) > LOGO_MAX_BYTES:
            continue
        rank = ({"logo": 0, "icon": 1, "mark": 2}[m.group(1)], item["path"].count("/"), item.get("size", 0))
        if best is None or rank < best[0]:
            best = (rank, item["path"], m.group(2))
    return logo_data_uri(repo, best[1], best[2].lower()) if best else None


def neon_button(label, color, width=None):
    """Glowing neon pill as an SVG image. The pulse stops when the viewer prefers reduced motion."""
    w = width or max(150, 44 + int(len(label) * 8.6))
    h, m = 44, 10
    tw, th = w + 2 * m, h + 2 * m
    e = html.escape(label)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}" height="{th}" viewBox="0 0 {tw} {th}" role="img" aria-label="{e}">'
        f'<title>{e}</title><defs><filter id="g" x="-30%" y="-90%" width="160%" height="280%"><feGaussianBlur stdDeviation="3.4" result="b"/>'
        '<feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
        '<filter id="gt" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur stdDeviation="1.3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>'
        '<style>.glow{animation:pulse 2.8s ease-in-out infinite}@keyframes pulse{0%,100%{opacity:.72}50%{opacity:1}}'
        '@media (prefers-reduced-motion:reduce){.glow{animation:none}}'
        f'.t{{fill:{color};font:600 15px \'Segoe UI\',Inter,Helvetica,Arial,sans-serif;letter-spacing:.4px}}</style>'
        f'<rect x="{m}" y="{m}" width="{w}" height="{h}" rx="{h // 2}" fill="#0B1020"/>'
        f'<g class="glow" filter="url(#g)"><rect x="{m}" y="{m}" width="{w}" height="{h}" rx="{h // 2}" fill="none" stroke="{color}" stroke-width="2"/></g>'
        f'<g class="glow" filter="url(#gt)"><text class="t" x="{tw / 2}" y="{m + h / 2 + 5}" text-anchor="middle">{e}</text></g></svg>'
    )


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def wrap(text, width=56, lines=3):
    out = textwrap.wrap(text, width=width)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][: width - 1].rstrip(" ,.;") + "..."
    return out


def card_svg(repo, summary, tags, logo, created):
    e = html.escape
    title_x = 76 if logo else 22
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">',
        f'<title id="t">{e(repo["name"])}</title><desc id="d">{e(summary)}</desc>',
        "<style>:root{--bg:#F6F7FB;--ink:#0B1020;--mute:#4B5368;--accent:#4F46E5;--line:#D9DCE8;--chip:#E7E9F5}"
        "@media (prefers-color-scheme:dark){:root{--bg:#0B1020;--ink:#F6F7FB;--mute:#A3AABF;--accent:#8B85FF;--line:#232A45;--chip:#1A2140}}"
        ".card{fill:var(--bg);stroke:var(--line)}.n{fill:var(--ink);font:700 18px 'Segoe UI',Inter,Helvetica,Arial,sans-serif}"
        ".m{fill:var(--mute);font:400 12px 'Segoe UI',Inter,Helvetica,Arial,sans-serif}.d{fill:var(--ink);font:400 13px 'Segoe UI',Inter,Helvetica,Arial,sans-serif}"
        ".p{fill:var(--chip)}.pt{fill:var(--accent);font:600 11px 'Segoe UI',Inter,Helvetica,Arial,sans-serif}.bar{fill:var(--accent)}</style>",
        f'<rect class="card" x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12"/>',
        '<rect class="bar" x="22" y="0" width="40" height="3"/>',
    ]
    if logo:
        parts.append(f'<rect class="p" x="22" y="16" width="44" height="44" rx="8"/>'
                     f'<image href="{logo}" x="26" y="20" width="36" height="36" preserveAspectRatio="xMidYMid meet"/>')
    parts.append(f'<text class="n" x="{title_x}" y="36">{e(repo["name"])}</text>')
    parts.append(f'<text class="m" x="{title_x}" y="54">{e(created)}</text>')
    for i, line in enumerate(wrap(summary)):
        parts.append(f'<text class="d" x="22" y="{86 + i * 18}">{e(line)}</text>')
    x = 22
    for tag in tags[:4]:
        w = 16 + int(len(tag) * 6.6)
        if x + w > W - 22:
            break
        parts.append(f'<rect class="p" x="{x}" y="132" width="{w}" height="22" rx="11"/>'
                     f'<text class="pt" x="{x + 8}" y="147">{e(tag)}</text>')
        x += w + 8
    parts.append("</svg>")
    return "".join(parts)


def main():
    repos = [r for r in list_repos() if is_complete(r)]
    repos.sort(key=lambda r: r["created_at"], reverse=not OLDEST_FIRST)
    os.makedirs("assets/cards", exist_ok=True)
    keep, cards, live, keep_btn = set(), [], [], set()
    for r in repos:
        name, meta = r["name"], CURATED.get(r["name"], {})
        summary = meta.get("summary") or (r.get("description") or "").strip() or readme_summary(name)
        if len(summary) < 25 and not meta.get("summary"):  # a bare repo name is not a description
            summary = readme_summary(name) or summary
        tags = meta.get("tags") or ([r["language"]] if r.get("language") else [])
        created = datetime.strptime(r["created_at"], "%Y-%m-%dT%H:%M:%SZ").strftime("%b %Y")
        svg = card_svg(r, summary, tags, find_logo(r, meta.get("logo")), created)
        open(f"assets/cards/{name}.svg", "w", encoding="utf-8").write(svg)
        keep.add(f"{name}.svg")
        alt = html.escape(f"{name}: {summary}", quote=True)
        cards.append(f'<a href="https://github.com/{OWNER}/{name}"><img src="assets/cards/{name}.svg" alt="{alt}" width="49%"></a>')
        if meta.get("live"):
            label = meta.get("live_label", name)
            fn = f"live-{slug(label)}.svg"
            open(f"assets/buttons/{fn}", "w", encoding="utf-8").write(neon_button(label, LIVE_COLORS[len(live) % len(LIVE_COLORS)]))
            live.append(f'<a href="{meta["live"]}"><img src="assets/buttons/{fn}" alt="Open {html.escape(label, quote=True)}" height="64"></a>')
            keep_btn.add(fn)
    for f in os.listdir("assets/cards"):  # drop cards of repos that are gone or no longer complete
        if f.endswith(".svg") and f not in keep:
            os.remove(os.path.join("assets/cards", f))
    block = '<p align="center">\n' + "\n".join(cards) + "\n</p>"
    if live:
        block += '\n\n<h3 align="center">Live</h3>\n\n<p align="center">\n' + "\n".join(live) + "\n</p>"
    os.makedirs("assets/buttons", exist_ok=True)
    contact = []
    for label, link, color in CONTACTS:
        fn = f"contact-{slug(label)}.svg"
        open(f"assets/buttons/{fn}", "w", encoding="utf-8").write(neon_button(label, color, width=170))
        contact.append(f'<a href="{link}"><img src="assets/buttons/{fn}" alt="{label}" height="64"></a>')
        keep_btn.add(fn)
    for f in os.listdir("assets/buttons"):  # live buttons of repos that no longer have a live link
        if f.startswith("live-") and f not in keep_btn:
            os.remove(os.path.join("assets/buttons", f))
    s = open("README.md", encoding="utf-8").read()
    s = re.sub(r"(<!-- CONTACT:START -->).*?(<!-- CONTACT:END -->)", lambda m: m.group(1) + '\n<p align="center">\n' + "\n".join(contact) + "\n</p>\n" + m.group(2), s, flags=re.S)
    s = re.sub(r"(<!-- PROJECTS:START -->).*?(<!-- PROJECTS:END -->)", lambda m: m.group(1) + "\n" + block + "\n" + m.group(2), s, flags=re.S)
    open("README.md", "w", encoding="utf-8").write(s)
    print(f"{len(repos)} cards: " + ", ".join(r["name"] for r in repos))


main()
