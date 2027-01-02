#!/usr/bin/env python3
"""Assemble the website into one directory, ready for GitHub Pages.

    python site/build.py _site

- Copies the hand-written home page, 404 page and assets.
- Wraps each content page in site/pages/ (only the <main> part) in the shared layout.
- Turns the repository's own Markdown (README, docs/backup.md, docs/windows.md, SECURITY.md) into /docs/,
  so the documentation on the website is always the one in the pushed commit.
- Writes sitemap.xml, each page dated by the last commit that changed its source.

Addresses are written as https://OWNER.github.io/vm-portal/ and github.com/OWNER/vm-portal;
the Pages workflow replaces them with the real ones afterwards. Needs markdown-it-py
(site/requirements.txt) and git. Nothing here runs in the browser: the output is plain HTML.
"""
from __future__ import annotations

import html
import json
import posixpath
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.token import Token

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
BASE = "https://OWNER.github.io/vm-portal/"
REPO = "https://github.com/OWNER/vm-portal"

STATIC = ["index.html", "404.html", "robots.txt", "site.css", "favicon.svg", "img"]


@dataclass(frozen=True)
class Page:
    path: str          # URL path below BASE, "" for the home page; directories end in "/"
    source: str        # file in the repository the page is made from
    title: str         # <title> and og:title
    description: str   # meta description: what a search result shows under the title
    crumb: str = ""    # name in the breadcrumb trail (structured data)
    heading: str = ""  # Markdown pages: replaces the document's own first heading
    label: str = ""    # Markdown pages: name in the docs sidebar, if not the crumb


HOME = Page("", "site/index.html", "", "")
PAGES = [
    Page("proxmox/", "site/pages/proxmox.html",
         "Self-service VM portal for Proxmox VE · vm-portal",
         "Let users create their own VMs on Proxmox VE: an open-source, self-hosted web portal with "
         "Packer-built templates, cloud-init, IP pools, a browser console and encrypted backups. "
         "API token only, no SSH to the nodes.",
         crumb="Proxmox VE"),
    Page("vsphere/", "site/pages/vsphere.html",
         "Self-service VMs for VMware vSphere · vm-portal",
         "An open-source, self-hosted self-service portal for vCenter: users create and manage their "
         "own VMs without vCenter access, admins build templates with Packer in the browser. "
         "Made for small teams.",
         crumb="vSphere"),
]
DOCS = [
    Page("docs/", "README.md",
         "Documentation: install and configure vm-portal",
         "Install vm-portal with Docker Compose, connect vCenter and Proxmox VE backends, set up the "
         "service account or API token, IP pools, images, users and security.",
         crumb="Docs", heading="Documentation", label="Install and configure"),
    Page("docs/backup/", "docs/backup.md",
         "Backup and restore · vm-portal documentation",
         "Encrypted backups of vm-portal: what they contain, passphrase or age keys, scheduled "
         "backups, recovering a VM or the whole portal, and moving to another host.",
         crumb="Backup and restore"),
    Page("docs/windows/", "docs/windows.md",
         "Windows Server · vm-portal documentation",
         "Windows Server 2025 VMs on Proxmox VE with vm-portal: the ISOs and licences you bring, "
         "activation, links to Microsoft's licensing terms, and what each VM gets.",
         crumb="Windows Server"),
    Page("docs/security/", "SECURITY.md",
         "Security · vm-portal documentation",
         "vm-portal's threat model, what is in place to protect your hypervisors' credentials, "
         "and how to report a vulnerability.",
         crumb="Security"),
]
# Markdown file in the repository -> its page, for links between the documents.
DOC_LINKS = {p.source: p.path for p in DOCS}
# Sections of the README that are about the repository itself, not using vm-portal.
README_SKIP = {"Website"}

NAV = [("proxmox/", "Proxmox VE"), ("vsphere/", "vSphere"), ("docs/", "Docs")]


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def layout(page: Page, main: str, *, extra_head: str = "") -> str:
    url = BASE + page.path
    crumbs = [{"@type": "ListItem", "position": 1, "name": "vm-portal", "item": BASE}]
    parts = page.path.rstrip("/").split("/")
    for i in range(len(parts)):
        p = "/".join(parts[: i + 1]) + "/"
        owner = next((x for x in PAGES + DOCS if x.path == p), None)
        if owner:
            crumbs.append({"@type": "ListItem", "position": len(crumbs) + 1,
                           "name": owner.crumb or owner.title, "item": BASE + p})
    ld = json.dumps({"@context": "https://schema.org", "@type": "BreadcrumbList",
                     "itemListElement": crumbs}, indent=2).replace("</", "<\\/")
    nav = "\n".join(
        f'      <a href="{BASE}{p}"{" class=\"keep\"" if p == "docs/" else ""}'
        f'{" aria-current=\"page\"" if page.path.startswith(p) else ""}>{name}</a>'
        for p, name in NAV)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <!-- No scripts, fonts, analytics or anything else from other sites. -->
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'">
  <meta name="referrer" content="no-referrer">
  <title>{esc(page.title)}</title>
  <meta name="description" content="{esc(page.description)}">
  <meta name="color-scheme" content="light dark">
  <meta name="theme-color" content="#0069ff">
  <link rel="canonical" href="{url}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="vm-portal">
  <meta property="og:title" content="{esc(page.title)}">
  <meta property="og:description" content="{esc(page.description)}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{BASE}img/og.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="vm-portal: the list of virtual machines">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="icon" href="{BASE}favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="{BASE}site.css">
  <!-- Structured data for search engines: JSON, never run as a script. -->
  <script type="application/ld+json">
{ld}
  </script>{extra_head}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>

<header class="top">
  <div class="wrap top-row">
    <a class="brand" href="{BASE}"><img src="{BASE}favicon.svg" alt="" width="28" height="28"> vm-portal</a>
    <nav aria-label="Site">
{nav}
      <a class="btn btn-sm" href="{REPO}">GitHub</a>
    </nav>
  </div>
</header>

{main}

{footer()}
</body>
</html>
"""


def footer() -> str:
    links = " · ".join(f'<a href="{BASE}{p}">{name}</a>' for p, name in
                       [("", "Home"), *NAV, ("docs/windows/", "Windows"), ("docs/backup/", "Backup"),
                        ("docs/security/", "Security")])
    return f"""<footer class="foot">
  <div class="wrap foot-row">
    <nav class="foot-nav" aria-label="Footer">{links} · <a href="{REPO}">GitHub</a></nav>
    <p>vm-portal is open source under the <a href="{REPO}/blob/main/LICENSE">Apache
      License 2.0</a>. <a href="{REPO}">Source on GitHub</a>.</p>
    <p class="fine">Not affiliated with or endorsed by VMware, Broadcom, Proxmox Server Solutions or Microsoft.
      VMware, vSphere, Proxmox and Windows are trademarks of their owners. This site uses no cookies, scripts or trackers.</p>
  </div>
</footer>"""


# --- Markdown documents ------------------------------------------------------------------

def strip_sections(text: str, names: set[str]) -> str:
    """Drop level-2 sections by heading, and the README's own link to the website."""
    out, skip = [], False
    fence = False
    for line in text.splitlines():
        if line.startswith("```"):
            fence = not fence
        if not fence and line.startswith("## "):
            skip = line[3:].strip() in names
        if not skip and not line.startswith("**Website:"):
            out.append(line)
    return "\n".join(out) + "\n"


def rewrite_link(href: str, source: str) -> str:
    """Point a Markdown link at the right place: another doc page, or the file on GitHub."""
    if href.startswith("#") or re.match(r"^(https?|mailto):", href, re.I):
        return href
    if re.match(r"^[a-z][a-z0-9+.-]*:", href, re.I):
        return "#"     # any other scheme (javascript:, data:, …): never a link on the site
    path, _, frag = href.partition("#")
    target = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
    if target in DOC_LINKS:
        return BASE + DOC_LINKS[target] + (f"#{frag}" if frag else "")
    kind = "tree" if (ROOT / target).is_dir() else "blob"
    return f"{REPO}/{kind}/main/{target}" + (f"#{frag}" if frag else "")


def plain(inline) -> str:
    """A heading's text without its Markdown: what its anchor and contents entry are made from."""
    return "".join(c.content for c in (inline.children or []) if c.type in ("text", "code_inline"))


def github_slug(text: str, seen: dict[str, int]) -> str:
    """The id GitHub gives a heading, so #links work the same on the site and on GitHub:
    lower case, punctuation other than - and _ dropped, spaces to -, repeats numbered -1, -2."""
    slug = re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")
    n = seen.get(slug, 0)
    seen[slug] = n + 1
    return slug if n == 0 else f"{slug}-{n}"


def unrendered_fences(body: str) -> list[str]:
    """A code fence left in the text: Markdown didn't see it as a code block."""
    return re.findall(r"^.{0,60}```.*$", re.sub(r"<pre>.*?</pre>", "", body, flags=re.S), re.M)


@dataclass
class Doc:
    page: Page
    html: str
    ids: set[str]
    links: list[str]   # every href in the body, after rewriting


# CommonMark, as GitHub renders it (lists need no blank line before them, nested lists two
# spaces in), plus tables. Raw HTML in the Markdown is shown as text, never passed through:
# these documents are the project's own and the CSP blocks scripts anyway.
MD = MarkdownIt("commonmark", {"html": False}).enable("table")


def render_doc(page: Page) -> Doc:
    text = (ROOT / page.source).read_text(encoding="utf-8")
    if page.source == "README.md":
        text = strip_sections(text, README_SKIP)
        text = text.replace("git clone <this repository> vm-portal", f"git clone {REPO} vm-portal")
    if page.heading:
        text = re.sub(r"\A# .*\n", f"# {page.heading}\n", text)
    env: dict = {}
    tokens = MD.parse(text, env)
    seen: dict[str, int] = {}
    toc: list[tuple[int, str, str]] = []
    for i, t in enumerate(tokens):
        if t.type != "heading_open":
            continue
        inline, level = tokens[i + 1], int(t.tag[1])
        name = plain(inline)
        slug = github_slug(name, seen)
        t.attrSet("id", slug)
        if level >= 2:
            link = Token("html_inline", "", 0)
            link.content = f' <a class="headerlink" href="#{slug}" title="Link to this section">#</a>'
            inline.children = [*(inline.children or []), link]
        if level in (2, 3):
            toc.append((level, slug, name))
    body = MD.renderer.render(tokens, MD.options, env)
    if bad := unrendered_fences(body):
        sys.exit(f"{page.source}: a code block wasn't rendered as one: {bad[0]!r}")
    links: list[str] = []

    def fix(m: re.Match) -> str:
        href = rewrite_link(html.unescape(m.group(1)), page.source)
        links.append(href)
        return f'href="{esc(href)}"'
    body = re.sub(r'href="([^"]*)"', fix, body)
    contents = toc_html(toc)
    others = "".join(f'<li><a href="{BASE}{d.path}"{" aria-current=\"page\"" if d is page else ""}>{esc(d.label or d.crumb)}</a></li>'
                     for d in DOCS)
    edit = f"{REPO}/blob/main/{page.source}"
    main = f"""<main id="main" class="section">
  <div class="wrap doc-grid">
    <aside class="doc-side">
      <nav aria-label="Documentation">
        <p class="doc-side-title">Documentation</p>
        <ul class="doc-pages">{others}</ul>
      </nav>
      {f'<nav class="doc-toc" aria-label="On this page"><p class="doc-side-title">On this page</p>{contents}</nav>' if contents else ''}
    </aside>
    <article class="doc">
<!--email_off-->
{f'<details class="doc-toc-small"><summary>On this page</summary>{contents}</details>' if contents else ''}
{body}
<!--/email_off-->
      <p class="doc-source fine">This page is made from <a href="{edit}">{esc(page.source)}</a> in the repository.</p>
    </article>
  </div>
</main>"""
    return Doc(page, layout(page, main), set(seen_ids(tokens)), links)


def seen_ids(tokens) -> list[str]:
    return [t.attrGet("id") for t in tokens if t.type == "heading_open" and t.attrGet("id")]


def toc_html(toc: list[tuple[int, str, str]]) -> str:
    """Level-2 headings, each with its level-3 ones nested under it."""
    out, open_sub = [], False
    for level, slug, name in toc:
        item = f'<a href="#{esc(slug)}">{esc(name)}</a>'
        if level == 3 and out:
            if not open_sub:
                out[-1] = out[-1].removesuffix("</li>") + "<ul>"
                open_sub = True
            out.append(f"<li>{item}</li>")
            continue
        if open_sub:
            out.append("</ul></li>")
            open_sub = False
        out.append(f"<li>{item}</li>")
    if open_sub:
        out.append("</ul></li>")
    return f"<ul>{''.join(out)}</ul>" if out else ""


def check_links(docs: list[Doc]) -> list[str]:
    """Links to a section that doesn't exist, on the same page or another docs page."""
    ids = {d.page.path: d.ids for d in docs}
    bad = []
    for d in docs:
        for href in d.links:
            if href.startswith("#"):
                path, frag = d.page.path, href[1:]
            elif href.startswith(BASE) and "#" in href:
                path, _, frag = href[len(BASE):].partition("#")
            else:
                continue
            if path in ids and frag not in ids[path]:
                bad.append(f"{d.page.source}: {href}")
            elif path.startswith("docs/") and path not in ids:
                bad.append(f"{d.page.source}: {href} (no such page)")
    return bad


# --- assembling ----------------------------------------------------------------------------

def lastmod(source: str) -> str:
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", source], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        out = ""
    return out or subprocess.run(["date", "-u", "+%F"], capture_output=True, text=True).stdout.strip()


def write(out: Path, path: str, content: str) -> None:
    f = out / path / "index.html" if path else out / "index.html"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content, encoding="utf-8")


def sitemap(pages: list[Page]) -> str:
    urls = "".join(f"""  <url>
    <loc>{BASE}{p.path}</loc>
    <lastmod>{lastmod(p.source)}</lastmod>
  </url>
""" for p in pages)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{urls}</urlset>
"""


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name in STATIC:
        src = SITE / name
        if src.is_dir():
            shutil.copytree(src, out / name, dirs_exist_ok=True)
        elif src.exists():
            shutil.copy2(src, out / name)
    for page in PAGES:
        main = (ROOT / page.source).read_text(encoding="utf-8").replace("{BASE}", BASE).replace("{REPO}", REPO)
        write(out, page.path, layout(page, main))
    docs = [render_doc(page) for page in DOCS]
    if bad := check_links(docs):
        sys.exit("Links to a section that doesn't exist:\n  " + "\n  ".join(bad))
    for d in docs:
        write(out, d.page.path, d.html)
    (out / "sitemap.xml").write_text(sitemap([HOME, *PAGES, *DOCS]), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: build.py OUTPUT_DIR")
    build(Path(sys.argv[1]))
