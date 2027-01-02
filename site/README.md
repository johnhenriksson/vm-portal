# Website

The project's website, published to GitHub Pages by `.github/workflows/pages.yml` on every
push to `main`. Plain HTML and CSS: no scripts, nothing loaded from other sites.

- `index.html`, `site.css`, `favicon.svg`: the home page.
- `pages/`: the other pages (`proxmox.html` → `/proxmox/`, `vsphere.html` → `/vsphere/`),
  only their `<main>`; `build.py` adds the shared head, header and footer. Write `{BASE}` for
  the site's address and `{REPO}` for the repository. New pages go in `PAGES` in `build.py`.
- Documentation (`/docs/`, `/docs/backup/`, `/docs/windows/`, `/docs/security/`) is made by
  `build.py` from the repository's `README.md`, `docs/backup.md`, `docs/windows.md` and `SECURITY.md`, so it never drifts from
  them. Links between those files become links between the pages; links to other files go
  to GitHub. Edit the Markdown, not the generated HTML.
- `404.html`: shown for any missing address; its links are absolute for that reason.
- `robots.txt`; `sitemap.xml` is written by `build.py`, each page dated by the last commit
  that changed its source.
- `img/`: screenshots and `og.png` (the 1200×630 preview shown when the link is shared).
  The hero screenshots (`dashboard`, `create-vm`, `vm-detail`) also come in 800 and 1360
  pixel versions, so phones don't download the full 2720-pixel image.
  Not in git: the Pages workflow takes them fresh from each pushed commit.
- `screenshots/`, `video/`: the tools that make `img/`. They're not published.
- `requirements.txt`: markdown-it-py (CommonMark, as GitHub renders it) for `build.py`, pinned by hash.

Each page has its own title and description (what search results show), a canonical
address, and structured data (JSON-LD, never run as a script). Keep the claims on the pages
to what the README says the portal does, and what's tested to what has been tested.

## Preview

```sh
pip install --require-hashes -r site/requirements.txt    # once
python3 site/build.py /tmp/site
sed -i 's#https://OWNER.github.io/vm-portal/#http://127.0.0.1:8098/#g' $(grep -rl OWNER /tmp/site)
python3 -m http.server 8098 --bind 127.0.0.1 --directory /tmp/site
```

Repository links point at `github.com/OWNER/vm-portal` and the site's own address
(canonical link, `og:url`, sitemap, structured data) at `https://OWNER.github.io/vm-portal/`;
the Pages workflow fills in the real ones when it deploys (the `sed` above does the same for
a local preview).

## Custom domain

By default the site's address is the repository's github.io one. For your own domain:

1. Point its DNS at GitHub Pages and verify it (GitHub's "Managing a custom domain" docs).
2. Repository Settings → Pages → Custom domain, then **Enforce HTTPS**.
3. Settings → Secrets and variables → Actions → **Variables**: add `SITE_URL`, e.g.
   `https://example.com/`, and run the Pages workflow again.

Step 3 is what makes search engines treat the domain as the page's real address.

## Screenshots

```sh
site/screenshots/run.sh
```

This runs the real portal (`demo_server.py`) with invented data: fictional users,
`192.0.2.0/24` and `198.51.100.0/24` addresses (reserved for documentation),
`example.com` names, and a fake vCenter and a fake Proxmox VE cluster that exist
only in that script; the portal has no demo mode.
Headless Chromium from the Playwright image takes the screenshots, as WebP.
Needs Docker and the project's `.venv`. The Pages workflow runs the same script
before every deploy, so the published page always matches the pushed code; run
it locally only to preview the page with images.

Never take screenshots of a real installation for this folder: they'd publish
your IP addresses, hostnames and usernames.

## Demo videos

```sh
site/video/run.sh                 # all three, into site/video/out/
site/video/run.sh /tmp/out wide   # one of them
```

Clicks through the same demo portal with headless Chromium (`record.py`):
dashboard, picking the Proxmox VE backend and creating a VM with its job log
streaming, the VM page (power, resize,
autostart), images and backups. Frames are screenshots, so text stays sharp; the
cursor is drawn into the page. `compose.py` adds the captions and title cards and
encodes H.264 MP4 with ffmpeg from Ubuntu's archive (`ffmpeg.Dockerfile`, built
locally, run without network). Each video comes with a JPEG poster (the title card).
The Pages workflow records the wide one on every deploy (into `img/`), for the
page's "See it in action" section; the square and tall ones are only made locally.

| File | Shape | Length | For |
|---|---|---|---|
| `vm-portal-wide.mp4` | 1920×1080, 16:9 | about 80 s | the website, YouTube |
| `vm-portal-square.mp4` | 1080×1080, 1:1 | about 35 s | LinkedIn, X, Mastodon, Instagram feed |
| `vm-portal-tall.mp4` | 1080×1920, 9:16 | about 35 s | Reels, Shorts, TikTok |

The square and tall cuts show the portal's phone layout, zoomed in, so it's
readable on a phone. The end card points to vm-portal.com. Captions
are in `record.py` (`tour()`). Needs Docker and the project's `.venv`; takes a few
minutes per video. The videos aren't in git.

### Getting-started video

A longer, narrated tour for YouTube, from a fresh install to Windows Server and
backups: `site/video/tour.sh OUT_DIR [AUDIO_DIR]`. The narration is in
`tour.md`, one scene per section, and each scene lasts as long as its narration.
It writes `vm-portal-getting-started.mp4` (and a `.jpg`), `tour.srt` subtitles,
`chapters.txt` for YouTube and `shots/*.png` for a blog post.

Without `AUDIO_DIR` it makes a draft with the subtitles drawn in. The voice comes
from `site/video/narrate.py AUDIO_DIR`, with ElevenLabs: it reads
`ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` from the environment only (never
put the key in a file or on the command line), and only remakes scenes whose
text changed.

## First deploy

Repository Settings → Pages → Source: **GitHub Actions**, then push to `main`
(or run the workflow by hand).
