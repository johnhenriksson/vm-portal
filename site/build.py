#!/usr/bin/env python3
"""Assemble the website into one directory, ready for GitHub Pages.

    python site/build.py _site

- Copies the hand-written home page, 404 page and assets.
- Wraps each content page in site/pages/ (only the <main> part) in the shared layout.
- Turns the repository's own Markdown (README, docs/backup.md, docs/windows.md, SECURITY.md) into /docs/,
  so the documentation on the website is always the one in the pushed commit.
- Writes sitemap.xml, each page dated by the last commit that changed its source.

Addresses are written as https://OWNER.github.io/vm-portal/ and github.com/OWNER/vm-portal;
the Pages workflow replaces them with the real ones afterwards. Needs Python-Markdown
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

import markdown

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
        f'      <a href="{BASE}{p}"{" aria-current=\"page\"" if page.path.startswith(p) else ""}>{name}</a>'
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


# Python-Markdown's fenced_code only sees fences at the start of a line. A fence indented in a
# list item (the README's pveum commands, a step of the backup guide) came out as one line of
# inline code. Render those blocks here and hand Markdown the finished <pre> in their place.
NESTED_FENCE = re.compile(r"^(?P<indent>[ \t]+)(?P<fence>`{3,})(?P<lang>[\w+-]*)[ \t]*\n"
                          r"(?P<code>.*?)^(?P=indent)(?P=fence)[ \t]*$", re.M | re.S)


class NestedFences(markdown.preprocessors.Preprocessor):
    def run(self, lines: list[str]) -> list[str]:
        def block(m: re.Match) -> str:
            indent = m["indent"]
            code = "\n".join(line[len(indent):] if line.startswith(indent) else line.lstrip()
                             for line in m["code"].rstrip("\n").split("\n"))
            lang = f' class="language-{m["lang"]}"' if m["lang"] else ""
            return indent + self.md.htmlStash.store(f"<pre><code{lang}>{esc(code)}\n</code></pre>")
        return NESTED_FENCE.sub(block, "\n".join(lines)).split("\n")


def unrendered_fences(body: str) -> list[str]:
    """Code blocks Markdown didn't recognise: inline code that still starts with a fence's
    language word and a line break, or a fence left in the text."""
    return re.findall(r"<code>(?:sh|bash|yaml|json|ini|text|console|hcl)\n[^<]{0,60}", body) + \
        re.findall(r"^.{0,60}```.*$", re.sub(r"<pre>.*?</pre>", "", body, flags=re.S), re.M)


def render_doc(page: Page) -> str:
    text = (ROOT / page.source).read_text(encoding="utf-8")
    if page.source == "README.md":
        text = strip_sections(text, README_SKIP)
        text = text.replace("git clone <this repository> vm-portal", f"git clone {REPO} vm-portal")
    if page.heading:
        text = re.sub(r"\A# .*\n", f"# {page.heading}\n", text)
    md = markdown.Markdown(extensions=["fenced_code", "tables", "toc", "sane_lists"],
                           extension_configs={"toc": {"permalink": "#", "permalink_title": "Link to this section"}},
                           output_format="html")
    # Markdown can contain raw HTML; these documents are the project's own, and the CSP blocks
    # scripts anyway, but escape it rather than pass it through.
    md.preprocessors.deregister("html_block")
    md.inlinePatterns.deregister("html")
    md.preprocessors.register(NestedFences(md), "nested_fences", 27)   # after whitespace (30), before fences (25)
    body = md.convert(text)
    if bad := unrendered_fences(body):
        sys.exit(f"{page.source}: a code block wasn't rendered as one: {bad[0]!r}")
    body = re.sub(r'(<h1[^>]*>.*?)<a class="headerlink"[^>]*>#</a>(</h1>)', r"\1\2", body, count=1)
    body = re.sub(r'href="([^"]*)"',
                  lambda m: f'href="{esc(rewrite_link(html.unescape(m.group(1)), page.source))}"', body)
    toc = "".join(f'<li><a href="#{esc(t["id"])}">{t["name"]}</a></li>'
                  for h1 in md.toc_tokens for t in h1.get("children", []))
    others = "".join(f'<li><a href="{BASE}{d.path}"{" aria-current=\"page\"" if d is page else ""}>{esc(d.label or d.crumb)}</a></li>'
                     for d in DOCS)
    edit = f"{REPO}/blob/main/{page.source}"
    main = f"""<main id="main" class="section">
  <div class="wrap doc-grid">
    <aside class="doc-side" aria-label="Documentation">
      <p class="doc-side-title">Documentation</p>
      <ul class="doc-pages">{others}</ul>
      {f'<div class="doc-toc"><p class="doc-side-title">On this page</p><ul>{toc}</ul></div>' if toc else ''}
    </aside>
    <article class="doc">
{body}
      <p class="doc-source fine">This page is made from <a href="{edit}">{esc(page.source)}</a> in the repository.</p>
    </article>
  </div>
</main>"""
    return layout(page, main)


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
    for page in DOCS:
        write(out, page.path, render_doc(page))
    (out / "sitemap.xml").write_text(sitemap([HOME, *PAGES, *DOCS]), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: build.py OUTPUT_DIR")
    build(Path(sys.argv[1]))
