"""Record the narrated getting-started video's frames, and the blog post's screenshots.

    tour.py FRESH_URL DEMO_URL OUT_DIR [AUDIO_DIR]

FRESH_URL is a demo_server.py started with --fresh (a new install), DEMO_URL one with the
usual made-up data. The narration is in tour.md: one scene per section. Each scene's clicks
run while its narration plays; the scene lasts as long as the narration, or as the clicks if
they take longer.

AUDIO_DIR (made by narrate.py) has each scene's speech as SCENE.mp3, with SCENE.json giving
its length and when each character is spoken. Without it, a scene's length is estimated from
its words and the subtitles are drawn into the video instead, for checking the pacing before
any voice is made.

Writes what compose.py needs (frames, overlays, timeline.json), OUT_DIR/tour.srt (subtitles
for YouTube), OUT_DIR/chapters.txt (for the video's description) and OUT_DIR/shots/*.png.
Everything shown is invented: see demo_server.py. No address, key or name of a real system.
"""
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record  # noqa: E402
from record import Director  # noqa: E402

FRESH, DEMO = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")
OUT = Path(sys.argv[3])
AUDIO = Path(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] else None
record.configure(DEMO, "long", OUT)
VW, VH = record.VW, record.VH
L = record.L

WORDS_PER_SEC = 2.5          # a calm narrator, for the estimate without audio
GAP = 0.45                   # silence between scenes
TITLE_SECS = 3.0

SETUP_TOKEN = "q7Lm2VxR9cTk4NbW8sHa1Zfe"      # demo_server.py's DEMO_SETUP_TOKEN
DEMO_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDemoKeyOnlyForScreenshotsXXXXXXXXXXXXXXXX ops@example.com"
PASSWORD = "correct-horse-battery-staple"


# --- the narration --------------------------------------------------------------------------

def scenes() -> list[dict]:
    text = (Path(__file__).resolve().parent / "tour.md").read_text()
    out = []
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        sid, _, chapter = (s.strip() for s in head.partition("|"))
        out.append({"id": sid, "chapter": chapter, "text": " ".join(body.split())})
    return out


TAG = re.compile(r"\[[^\]]*\]\s*")


def spoken(text: str) -> str:
    """The narration without its audio tags ([warmly], [short pause]): what the subtitles show."""
    return TAG.sub("", text).strip()


# Words written as they are spoken, and how the subtitles show them.
WRITTEN = {"vm-portal dot com": "vm-portal.com", "port eighty-eighty": "port 8080"}


def written(cues: list[dict]) -> list[dict]:
    for c in cues:
        for say, show in WRITTEN.items():
            c["text"] = c["text"].replace(say, show)
    return cues


def speech(scene: dict) -> dict:
    """How long the scene's narration is, and its subtitle cues (relative to its start)."""
    meta = AUDIO / f"{scene['id']}.json" if AUDIO else None
    if meta and meta.exists():
        m = json.loads(meta.read_text())
        if m["text"] != scene["text"]:
            sys.exit(f"{meta}: made from other text than tour.md has now; run narrate.py again")
        return {"secs": m["duration"], "cues": written(cues_from_alignment(spoken(scene["text"]), m["alignment"])),
                "audio": f"{scene['id']}.mp3"}
    text = spoken(scene["text"])
    secs = len(text.split()) / WORDS_PER_SEC
    return {"secs": secs, "cues": written(cues_estimated(text, secs)), "audio": None}


def chunks(text: str, limit: int = 96) -> list[str]:
    """Subtitle-sized pieces: whole sentences, split at commas or spaces when too long."""
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        while len(sentence) > limit:
            cut = max(sentence.rfind(", ", 0, limit), sentence.rfind(": ", 0, limit))
            cut = cut + 1 if cut > limit // 2 else sentence.rfind(" ", 0, limit)
            out.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if sentence:
            out.append(sentence)
    return out


def cues_estimated(text: str, secs: float) -> list[dict]:
    pieces = chunks(text)
    total = sum(len(p) for p in pieces)
    t, out = 0.0, []
    for p in pieces:
        d = secs * len(p) / total
        out.append({"text": p, "start": t, "end": t + d})
        t += d
    return out


def cues_from_alignment(text: str, al: dict) -> list[dict]:
    """ElevenLabs gives the time of every character: find where each piece starts and ends.
    The alignment includes the audio tags; drop them (and the space after) as spoken() does."""
    raw = "".join(al["characters"])
    keep = [True] * len(raw)
    for m in TAG.finditer(raw):
        keep[m.start():m.end()] = [False] * (m.end() - m.start())
    idx = [i for i, k in enumerate(keep) if k]
    chars = "".join(raw[i] for i in idx)
    starts = [al["character_start_times_seconds"][i] for i in idx]
    ends = [al["character_end_times_seconds"][i] for i in idx]
    out, pos = [], 0
    for p in chunks(text):
        i = chars.find(p, pos)
        if i < 0:   # spoken text differs (normalised); fall back to the estimate for all
            return cues_estimated(text, ends[-1])
        j = i + len(p) - 1
        out.append({"text": p, "start": starts[i], "end": ends[j]})
        pos = j + 1
    return out


# --- pages that aren't the portal: slides and a terminal --------------------------------------

STYLE = f"""<style>
  html, body {{ margin: 0; height: 100%; font-family: {record.FONT}; -webkit-font-smoothing: antialiased; }}
  .slide {{ height: 100%; display: flex; flex-direction: column; justify-content: center; padding: 0 140px;
           background: #f5f7fb; color: #0b1f44; }}
  .slide h1 {{ font-size: 44px; margin: 0 0 36px; letter-spacing: -.01em; }}
  .slide ol, .slide ul {{ margin: 0; padding-left: 1.2em; font-size: 28px; line-height: 1.6; }}
  .slide li {{ margin: 6px 0; }} .slide small {{ color: #51607d; font-size: 22px; display: block; }}
  .term {{ height: 100%; box-sizing: border-box; background: #0f1830; color: #d7e0f5; padding: 34px 40px;
          font: 17px/1.55 "DejaVu Sans Mono", "Liberation Mono", monospace; white-space: pre-wrap;
          word-break: break-all; overflow: hidden; }}
  .term .p {{ color: #7fd1a0; }} .term .c {{ color: #8ea2cf; }} .term .hl {{ background: #234a8c; }}
  .bar {{ background: #1b2747; color: #8ea2cf; font: 14px {record.FONT}; padding: 10px 18px; }}
</style>"""


def slide(page, title: str, items: list[str], numbered: bool = False) -> None:
    tag = "ol" if numbered else "ul"
    lis = "".join(f"<li>{i}</li>" for i in items)
    page.set_content(f"<!doctype html><html><head>{STYLE}</head><body><div class='slide'>"
                     f"<h1>{html.escape(title)}</h1><{tag}>{lis}</{tag}></div></body></html>")


class Terminal:
    """A terminal drawn as a page: commands typed a few characters a frame, output at once."""

    def __init__(self, d: Director, title: str, prompt: str):
        self.d, self.prompt = d, prompt
        d.page.set_content(f"<!doctype html><html><head>{STYLE}</head><body style='background:#0f1830'>"
                           f"<div class='bar'>{html.escape(title)}</div><div class='term' id='t'></div></body></html>")

    def _add(self, markup: str) -> None:
        self.d.page.evaluate("m => document.getElementById('t').insertAdjacentHTML('beforeend', m)", markup)

    def run(self, cmd: str, output: str = "", comment: bool = False, pause: float = 0.5) -> None:
        self._add(f"<span class='p'>{html.escape(self.prompt)}</span> ")
        cls = " class='c'" if comment else ""
        self._add(f"<span{cls} id='cmd'></span>")
        for i in range(0, len(cmd), 3):
            self.d.page.evaluate("s => { const e = document.getElementById('cmd'); e.textContent += s; }",
                                 cmd[i:i + 3])
            self.d.frame(1 / 30)
        self.d.page.evaluate("document.getElementById('cmd').removeAttribute('id')")
        self.d.hold(0.25)
        self._add("\n" + output + ("\n" if output else ""))
        self.d.hold(pause)


# --- the tour ---------------------------------------------------------------------------------

class Tour:
    def __init__(self, d: Director, fresh, demo, slides):
        self.d, self.fresh, self.demo, self.slides = d, fresh, demo, slides
        (OUT / "shots").mkdir(parents=True, exist_ok=True)

    def use(self, page) -> None:
        self.d.page = page
        self.d.frame()

    def shot(self, name: str) -> None:
        """A screenshot for the blog post: the portal as it is now, without the cursor."""
        p = self.d.page
        p.evaluate("['__cur', '__ring'].forEach(i => { const e = document.getElementById(i);"
                   " if (e) e.style.visibility = 'hidden'; })")
        p.screenshot(path=str(OUT / "shots" / f"{name}.png"), animations="disabled")
        p.evaluate("['__cur', '__ring'].forEach(i => { const e = document.getElementById(i);"
                   " if (e) e.style.visibility = ''; })")

    def go(self, page, url: str) -> None:
        page.goto(url)
        page.wait_for_load_state("networkidle")

    # One method per scene id in tour.md (dashes become underscores).
    def intro(self):
        self.use(self.demo)
        d = self.d
        d.hold(1.0)
        d.move("table tbody tr:nth-child(3) td:first-child")
        d.hold(1.2)
        d.move("table tbody tr:nth-child(7) td:first-child")

    def intro_admin(self):
        d = self.d
        d.click("nav a[href='/images']", nav=True)
        d.hold(1.5)
        d.click("nav.tabs a[href='/images?tab=builds']", nav=True)
        d.hold(1.0)

    def intro_plan(self):
        slide(self.slides, "What we'll do", [
            "Install the portal with Docker", "Connect a Proxmox VE cluster", "Build a first template with Packer",
            "Create a VM, and what comes after day one", "Windows Server, users, HTTPS and backups"], numbered=True)
        self.use(self.slides)

    def needs(self):
        slide(self.slides, "What you need", [
            "A Linux host with Docker<small>close to the cluster: the portal talks to Proxmox and to new VMs</small>",
            "Proxmox VE 8 or 9<small>and an API token for the portal (next steps)</small>",
            "The installer ISO<small>uploaded to an ISO storage on the cluster</small>"])
        self.use(self.slides)
        self.shot("what-you-need")

    def install(self):
        self.use(self.slides)
        today = date.today().isoformat()
        t = Terminal(self.d, "demo@docker-host: ~", "demo@docker-host:~$")
        t.run("# get the code: the repository is linked from vm-portal.com", comment=True, pause=0.3)
        t.prompt = "demo@docker-host:~/vm-portal$"
        t.run("docker compose up -d",
              "[+] Running 4/4\n"
              " ✔ portal Pulled                                     14.2s\n"
              " ✔ Volume \"vm-portal_portal-data\"     Created          0.0s\n"
              " ✔ Volume \"vm-portal_portal-backups\"  Created          0.0s\n"
              " ✔ Container vm-portal-portal-1       Started          0.4s", pause=1.2)
        t.run('docker compose logs portal | grep "setup token"',
              f"portal-1  | {today} 09:14:03,546 WARNING app.users: No users yet. Open /setup and enter this "
              f"setup token: <span class='hl'>{SETUP_TOKEN}</span>", pause=0.8)
        self.shot("install")

    def install_why(self):
        self.d.hold(0.5)

    def setup(self):
        d = self.d
        self.go(self.fresh, FRESH + "/setup")
        self.use(self.fresh)
        d.hold(0.6)
        d.click("input[name=token]", settle=0.1)
        self.fresh.fill("input[name=token]", SETUP_TOKEN)
        d.hold(0.4)
        d.type("input[name=password]", PASSWORD)
        d.type("input[name=confirm]", PASSWORD)
        self.shot("setup")
        d.click("button[type=submit]", nav=True)

    def token(self):
        self.use(self.slides)
        t = Terminal(self.d, "root@pve-01: ~ (a shell on a Proxmox VE node)", "root@pve-01:~#")
        t.run("pveum user add vmportal@pve", pause=0.2)
        t.run('pveum role add VMPortal -privs "VM.Allocate VM.Clone VM.Audit VM.Config.CDROM VM.Config.CPU '
              'VM.Config.Disk VM.Config.HWType VM.Config.Memory VM.Config.Network VM.Config.Options VM.PowerMgmt '
              'VM.Console VM.GuestAgent.Audit VM.GuestAgent.FileRead Datastore.Audit Datastore.AllocateSpace '
              'Datastore.AllocateTemplate Datastore.Allocate SDN.Use Sys.Audit"', pause=0.2)
        t.run("pveum acl modify / -user vmportal@pve -role VMPortal", pause=0.2)
        t.run("pveum user token add vmportal@pve vmportal",
              "┌──────────────┬──────────────────────────────────────┐\n"
              "│ key          │ value                                │\n"
              "╞══════════════╪══════════════════════════════════════╡\n"
              "│ full-tokenid │ vmportal@pve!vmportal                │\n"
              "├──────────────┼──────────────────────────────────────┤\n"
              "│ info         │ {\"privsep\":\"1\"}                      │\n"
              "├──────────────┼──────────────────────────────────────┤\n"
              "│ value        │ <span class='hl'>0d6f1c2e-5b7a-4e3d-9c8b-1a2f3e4d5c6b</span> │\n"
              "└──────────────┴──────────────────────────────────────┘", pause=0.6)
        t.run("pveum acl modify / -token 'vmportal@pve!vmportal' -role VMPortal", pause=0.6)
        self.shot("proxmox-token")

    def backend(self):
        d = self.d
        self.use(self.fresh)
        d.hold(0.4)
        d.click("label:has(input[name=type][value=proxmox])", at=(0.3, 0.5))
        d.type("input[name=name]", "Proxmox cluster")
        self.shot("setup-backend")
        d.click("button[type=submit]", nav=True)
        d.type("input[name=proxmox_server]", "pve.example.com")
        d.type("input[name=proxmox_token_id]", "vmportal@pve!vmportal")
        d.click("input[name=proxmox_token_secret]", settle=0.1)
        self.fresh.fill("input[name=proxmox_token_secret]", "0d6f1c2e-5b7a-4e3d-9c8b-1a2f3e4d5c6b")
        d.hold(0.3)
        d.move("input[name=proxmox_fingerprint]", at=(0.15, 0.5))
        d.hold(1.2)
        d.click("button:has-text('Connect')")
        self.fresh.wait_for_selector("#placement select[name=proxmox_node]")
        d.hold(0.5)

    def _pick(self, name: str, value: str) -> None:
        d = self.d
        d.move(f"select[name={name}]", at=(0.3, 0.5))
        for i in range(5):
            d.ring = i / 5
            d.frame()
        self.fresh.select_option(f"select[name={name}]", value)
        self.fresh.wait_for_timeout(400)
        for i in range(5, 9):
            d.ring = i / 9
            d.frame()
        d.ring = None
        d.hold(0.3)

    def placement(self):
        d = self.d
        d.scroll_to("#placement")
        self._pick("proxmox_node", "pve-01")
        self.fresh.wait_for_selector("select[name=proxmox_storage]:not([disabled])")
        self._pick("proxmox_storage", "ceph-vm")
        self._pick("proxmox_iso_storage", "cephfs")
        self._pick("proxmox_bridge", "vmbr0")
        self._pick("proxmox_pool", "portal")
        self.shot("setup-placement")
        d.click("button:has-text('Save and continue')", nav=True)

    def network(self):
        d = self.d
        d.hold(0.4)
        for k, v in (("ip_pool_start", "198.51.100.20"), ("ip_pool_end", "198.51.100.99"),
                     ("ip_gateway", "198.51.100.1"), ("ip_dns", "198.51.100.1")):
            d.type(f"input[name={k}]", v)
        d.click("textarea[name=ssh_keys]", settle=0.1)
        self.fresh.fill("textarea[name=ssh_keys]", DEMO_KEY)
        d.hold(0.6)
        self.shot("setup-network")
        d.click("form button[type=submit]", nav=True)

    def empty(self):
        self.d.hold(0.5)
        self.shot("dashboard-empty")
        self.d.move("a:has-text('Build one')")

    def image(self):
        d = self.d
        d.click("nav a[href='/images']", nav=True)
        d.click("nav.tabs a[href='/images?tab=definitions']", nav=True)
        d.hold(0.8)
        self.fresh.evaluate("document.querySelectorAll('details.new-def').forEach(e => e.open = false)")
        self.shot("image-definitions")
        d.click("a[href='/images/defs/debian-13'].btn", nav=True)
        d.hold(0.6)
        iso = "select[name^=iso]"
        self.fresh.wait_for_selector(iso)
        d.move(iso, at=(0.3, 0.5))
        self.fresh.select_option(iso, "cephfs:iso/debian-13.2.0-amd64-netinst.iso")
        d.hold(0.8)
        self.shot("image-iso")
        d.click("form button:has-text('Save')", nav=True)

    def build(self):
        d = self.d
        d.hold(0.4)
        d.click("button:has-text('Build template')", nav=True)
        d.live("#job-status .badge.succeeded", max_secs=40)
        d.hold(0.5)
        self.shot("build-log")

    def create(self):
        d = self.d
        self.fresh.evaluate("window.scrollTo(0, 0)")
        d.click("nav a[href='/vms/new']", nav=True)
        d.hold(0.5)
        d.click("label.choice:has-text('Debian')", at=(0.3, 0.5))
        d.click("[data-slider=cpus] label.step:has-text('2 vCPU')")
        d.click("[data-slider=memory_mb] label.step:has-text('4GB')")
        d.click("label:has(input[name=ip_mode][value=static])")
        d.click("button:has-text('Find free IPs')")
        self.fresh.wait_for_selector("#ip-suggestions .chip")
        d.hold(0.4)
        d.click("#ip-suggestions .chip >> nth=0")

    def create_go(self):
        d = self.d
        d.type("#name", "app-01")
        self.shot("create-vm")
        d.click("button:has-text('Create VM')", nav=True)
        d.live("#job-status .badge.succeeded", max_secs=25)
        d.hold(0.4)
        self.shot("create-job")

    def vm(self):
        d = self.d
        d.click("a:has-text('Go to VM')", nav=True)
        d.hold(0.8)
        self.shot("vm-detail")
        d.click("details.menu > summary")
        d.hold(1.0)
        d.click("details.menu > summary")
        d.move("a:has-text('Console')")
        d.hold(0.8)
        d.scroll_to("#resize")
        d.move("#resize input[name=cpus]")
        d.hold(0.8)
        d.move("label.check-field:has(input[name=enabled])", at=(0.03, 0.2))
        d.hold(0.8)
        d.type("textarea[name=notes]", "Team wiki. Ask the platform team before resizing.")
        d.click("form[action$='/details'] button", nav=True)

    def windows(self):
        d = self.d
        self.go(self.demo, DEMO + "/images/defs/windows-server-2025")
        self.use(self.demo)
        d.hold(0.8)
        d.into_view("select[name^=param_virtio_iso], select[name*=virtio]")
        d.hold(1.0)
        self.shot("windows-image")
        d.click("nav a[href='/vms/new']", nav=True)
        d.choose(".backend-picker select", "2")
        d.click("label.choice:has-text('Windows Server 2025')", at=(0.3, 0.5))
        self.demo.wait_for_selector("input[name=admin_password]:not([disabled])")
        d.move("input[name=admin_password]", at=(0.2, 0.5))
        d.hold(0.6)
        self.shot("create-vm-windows")

    def users(self):
        d = self.d
        self.demo.evaluate("window.scrollTo(0, 0)")
        d.click("nav a[href='/settings']", nav=True)
        d.click("nav.tabs a[href='/settings/users']", nav=True)
        d.hold(0.8)
        self.shot("users")
        d.click("nav.tabs a[href='/settings/audit'], nav.tabs a:has-text('Audit')", nav=True)
        d.hold(0.8)

    def https(self):
        d = self.d
        d.click("nav.tabs a[href='/settings/security']", nav=True)
        d.move("label.check-field", at=(0.03, 0.2))
        d.hold(0.8)
        self.shot("security")

    def backup(self):
        d = self.d
        d.click("nav.tabs a[href='/settings/backup']", nav=True)
        d.hold(0.6)
        d.move("form.card:has-text('Download a backup') button[type=submit]")
        d.hold(0.8)
        self.shot("backup")

    def outro(self):
        self.d.hold(0.5)


# --- overlays --------------------------------------------------------------------------------

def sub_band() -> tuple[int, int, int, int]:
    """Where drawn-in subtitles go: a strip across the bottom of the portal."""
    x, y, fw, fh = L["frame"]
    return x, y + fh - 200, fw, 180


def strip_png(pg, name: str, band, inner: str, align: str = "flex-end") -> str:
    """An overlay saved as only its strip of the canvas: compose.py plays a track of these
    as one small layer (a full-size layer per subtitle took gigabytes of memory)."""
    bx, by, bw, bh = band
    pg.set_content(f"""<!doctype html><html><head><meta charset="utf-8"><style>
      html, body {{ margin: 0; background: transparent; font-family: {record.FONT}; -webkit-font-smoothing: antialiased; }}
      </style></head><body><div style="position:absolute;left:{bx}px;top:{by}px;width:{bw}px;height:{bh}px;
      display:flex;align-items:{align};justify-content:center">{inner}</div></body></html>""")
    pg.screenshot(path=str(OUT / name), clip={"x": bx, "y": by, "width": bw, "height": bh}, omit_background=True)
    return name


def subtitle_png(pg, i, text: str) -> str:
    """Drawn-in subtitles, for the draft without a voice (YouTube shows tour.srt instead)."""
    box = (f'<div style="max-width:{sub_band()[2] - 400}px;background:rgba(3,15,40,.82);color:#fff;font-size:40px;'
           f'line-height:1.3;padding:14px 28px;border-radius:10px;text-align:center">{html.escape(text)}</div>'
           if text else "")
    return strip_png(pg, f"sub-{i}.png", sub_band(), box)


def chapter_band() -> tuple[int, int, int, int]:
    return 0, 0, L["canvas"][0], L["frame"][1]


def chapter_png(pg, i, text: str) -> str:
    """The chapter title above the portal."""
    inner = (f'<div style="color:#fff;font-size:{L["caption"]}px;font-weight:700;letter-spacing:-.01em">'
             f'{html.escape(text)}</div>' if text else "")
    return strip_png(pg, f"chapter-{i}.png", chapter_band(), inner, align="center")


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    plan = [{**s, **speech(s)} for s in scenes()]
    with sync_playwright() as p:
        browser = p.chromium.launch()

        def context():
            ctx = browser.new_context(viewport={"width": VW, "height": VH}, device_scale_factor=record.SCALE,
                                      color_scheme="light", bypass_csp=True)
            ctx.add_init_script(record.CURSOR_JS)
            # "Build a new template? It takes a while." and the like: answer yes, as a person would.
            ctx.on("page", lambda pg: pg.on("dialog", lambda dlg: dlg.accept()))
            return ctx

        demo = context().new_page()
        demo.goto(DEMO + "/login")
        demo.fill("input[name=username]", "admin")
        demo.fill("input[name=password]", "demo-password-123")
        demo.click("button[type=submit], form button")
        demo.wait_for_url(DEMO + "/")
        fresh = context().new_page()
        slides = context().new_page()

        d = Director(demo)
        tour = Tour(d, fresh, demo, slides)
        d.title(TITLE_SECS)
        audio, cues, chapters = [], [], []
        for s in plan:
            start = d.t
            if not chapters or chapters[-1][1] != s["chapter"]:
                chapters.append((start, s["chapter"]))
                d.caption(s["chapter"])
            try:
                getattr(tour, s["id"].replace("-", "_"))()
            except Exception:
                d.page.screenshot(path=str(OUT / "failed.png"), full_page=True)
                print(f"Scene {s['id']} failed at {d.page.url}; the page is in failed.png", file=sys.stderr)
                raise
            d.hold(max(1 / 30, start + s["secs"] + GAP - d.t))
            if s["audio"]:
                audio.append({"file": s["audio"], "start": round(start, 3)})
            cues += [{**c, "start": start + c["start"], "end": start + c["end"]} for c in s["cues"]]
        d.captions[-1]["end"] = d.t
        d.end_start = d.t
        d.hold(4.0)

        pg = record.overlay_page(browser)
        tracks = [{"band": chapter_band(), "blank": chapter_png(pg, "blank", ""),
                   "items": [{"png": chapter_png(pg, i, c["text"]), "start": round(c["start"], 3),
                              "end": round(c["end"], 3)} for i, c in enumerate(d.captions)]}]
        if not audio:   # the draft: subtitles drawn in
            tracks.append({"band": sub_band(), "blank": subtitle_png(pg, "blank", ""),
                           "items": [{"png": subtitle_png(pg, i, c["text"]), "start": round(c["start"], 3),
                                      "end": round(c["end"], 3)} for i, c in enumerate(cues)]})
        title = record.card(pg, "title.png", "Getting started", "Self-service VMs on Proxmox VE and vSphere",
                            "Install, connect, build a template, create a VM.", "")
        end = record.card(pg, "end.png", "Open source · Apache-2.0", "Self-service VMs on Proxmox VE and vSphere",
                          "Documentation and install guide:", "vm-portal.com")
        meta = {"canvas": L["canvas"], "frame": L["frame"], "fps": record.FPS, "frames": d.timeline,
                "total": round(d.t, 3), "chrome": record.chrome(pg), "captions": [], "tracks": tracks,
                "title": {"png": title, "end": round(d.title_end, 3)},
                "end": {"png": end, "start": round(d.end_start, 3)}, "audio": audio}
        (OUT / "timeline.json").write_text(json.dumps(meta, indent=1))
        browser.close()

    (OUT / "tour.srt").write_text("".join(
        f"{n}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}\n\n" for n, c in enumerate(cues, 1)))
    (OUT / "chapters.txt").write_text("".join(
        f"{int(t // 60)}:{int(t % 60):02d} {name}\n" for t, name in [(0.0, chapters[0][1]), *chapters[1:]]))
    print(f"tour: {len(d.timeline)} frames, {d.t:.1f} s, {'with' if audio else 'no'} narration audio")


if __name__ == "__main__":
    main()
