"""Take the site's screenshots from a running demo_server.py.

    site/screenshots/run.sh      (starts the demo server and a static server, then this)

    capture.py PORTAL_URL [SITE_URL]

Writes WebP screenshots of the portal to site/img/. Chromium encodes them
(canvas.toDataURL), so no image library is needed. With SITE_URL, also renders the
page's hero as img/og.png (1200x630), the preview image for links shared on social media.
"""
import base64
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8099"
SITE = sys.argv[2].rstrip("/") if len(sys.argv) > 2 else None
OUT = Path(__file__).resolve().parents[1] / "img"
OUT.mkdir(exist_ok=True)
VIEW = {"width": 1360, "height": 850}


def save_webp(page, png: bytes, name: str, quality: float = 0.9, widths: tuple[int, ...] = ()) -> None:
    """Save as name.webp, plus name-<w>.webp scaled down to each of widths (for srcset)."""
    urls = page.evaluate("""async ([b64, q, widths]) => {
        const img = new Image();
        img.src = "data:image/png;base64," + b64;
        await img.decode();
        return [img.naturalWidth, ...widths].map(w => {
            const c = document.createElement("canvas");
            c.width = w; c.height = Math.round(img.naturalHeight * w / img.naturalWidth);
            const ctx = c.getContext("2d");
            ctx.imageSmoothingQuality = "high";
            ctx.drawImage(img, 0, 0, c.width, c.height);
            return c.toDataURL("image/webp", q);
        });
    }""", [base64.b64encode(png).decode(), quality, list(widths)])
    for suffix, url in zip(["", *(f"-{w}" for w in widths)], urls):
        data = base64.b64decode(url.split(",", 1)[1])
        (OUT / f"{name}{suffix}.webp").write_bytes(data)
        print(f"{name}{suffix}.webp  {len(data) // 1024} KB")


def shot(page, path: str, name: str, *, wait: str | None = None, prepare=None, full: bool = False,
         widths: tuple[int, ...] = ()) -> None:
    page.goto(BASE + path)
    page.wait_for_load_state("networkidle")
    if wait:
        page.wait_for_selector(wait)
    if prepare:
        prepare(page)
    page.mouse.move(VIEW["width"] - 2, VIEW["height"] - 2)    # no hover highlight from the last click
    page.wait_for_timeout(300)
    save_webp(page, page.screenshot(full_page=full, animations="disabled"), name, widths=widths)


def login(browser, scheme: str):
    """A signed-in admin page. The admin's theme is Automatic, so the portal follows scheme."""
    page = browser.new_page(viewport=VIEW, device_scale_factor=2, color_scheme=scheme)
    page.goto(BASE + "/login")
    page.fill("input[name=username]", "admin")
    page.fill("input[name=password]", "demo-password-123")
    page.click("button[type=submit], form button")
    page.wait_for_url(BASE + "/")
    return page


def pick_windows(page) -> None:
    """Choose the Windows image on the create form, and show the Administrator password."""
    page.click("label.choice:has-text('Windows Server 2025')")
    page.fill("input[name=name]", "jump-02")
    page.wait_for_selector("input[name=admin_password]:not([disabled])")
    page.evaluate("document.querySelector('input[name=admin_password]').closest('section')"
                  ".scrollIntoView({block: 'center'})")


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = login(browser, "light")

        shot(page, "/", "dashboard", widths=(800, 1360))   # the hero: smaller copies for phones
        shot(page, "/vms/new?backend=2", "create-vm", widths=(800, 1360))      # the Proxmox cluster: with a node to pick
        shot(page, "/settings/backends", "backends")
        shot(page, "/settings/backends/2", "backend-proxmox", wait="#placement select",
             prepare=lambda pg: pg.evaluate("document.querySelector('#placement').scrollIntoView({block: 'start'});"
                                            " window.scrollBy(0, -90)"))
        shot(page, "/vms/web-01", "vm-detail", widths=(800, 1360))
        shot(page, "/vms/new?backend=2", "create-vm-windows", prepare=pick_windows)
        shot(page, "/images?tab=definitions", "images",
             prepare=lambda pg: pg.evaluate("document.querySelector('details.new-def').open = false"))
        shot(page, "/jobs/8", "build-log", wait="#log:not(:empty)",
             prepare=lambda pg: pg.wait_for_function("document.querySelector('#log').textContent.includes('Pruning')"))

        # A custom definition, so the editor shows Save and Validate.
        page.goto(BASE + "/images?tab=definitions")
        page.select_option("select[name=source]", "ubuntu-26.04")
        page.fill("input[name=name]", "Ubuntu 26.04 + monitoring agent")
        page.fill("input[name=new_id]", "ubuntu-monitoring")
        page.fill("input[name=template_prefix]", "ubuntu-monitoring")
        page.click("text=Create and open editor")
        page.wait_for_url("**/images/defs/ubuntu-monitoring/files**")
        shot(page, "/images/defs/ubuntu-monitoring/files?path=ubuntu.pkr.hcl", "editor", wait=".code-editor.enhanced")

        # The hero shots again with the device in dark mode: the site shows these to visitors
        # whose device is dark too.
        dark = login(browser, "dark")
        shot(dark, "/", "dashboard-dark", widths=(800, 1360))
        shot(dark, "/vms/new?backend=2", "create-vm-dark", widths=(800, 1360))
        shot(dark, "/vms/web-01", "vm-detail-dark", widths=(800, 1360))

        if SITE:
            # bypass_csp: the page's CSP (rightly) refuses the injected style that crops it.
            og = browser.new_context(viewport={"width": 1200, "height": 630}, device_scale_factor=1,
                                     color_scheme="light", bypass_csp=True).new_page()
            og.goto(SITE + "/")
            og.add_style_tag(content=".top{display:none} .hero{padding:0;height:630px;display:flex;align-items:center}"
                                     " .hero .cta,.hero .fine{display:none} .wrap{max-width:1200px}")
            og.wait_for_timeout(300)
            og.screenshot(path=str(OUT / "og.png"))
            print("og.png", (OUT / "og.png").stat().st_size // 1024, "KB")
        browser.close()


if __name__ == "__main__":
    main()
