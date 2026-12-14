# vm-portal brand guidelines

How vm-portal looks and sounds anywhere outside the portal itself: social posts, slides,
the website, README images, talks and videos. The values come from what already ships
(`site/site.css`, `app/static/app.css`, `site/favicon.svg`, `site/img/og.png`); when
those change, update this file in the same commit.

Short version: **blue mark, navy headings, Inter, a lot of white space, real screenshots,
plain words.**

## 1. Name

- Write **vm-portal**: lower case, with a hyphen, even at the start of a sentence and in
  titles ("vm-portal 1.4 is out"). In code and paths it's `vm-portal` as well.
- Not: VM Portal, VM-Portal, VMPortal, vmportal, Vm-portal.
- The website is **vm-portal.com**.
- Describe it as *a self-service portal for VMware vSphere and Proxmox VE*. The one-line
  pitch is: **Self-service VMs on vSphere and Proxmox VE.**

## 2. Logo

The mark is two stacked servers in white line art on a blue rounded square.

```
site/favicon.svg     32 × 32 viewBox; the master file. Scale it, never redraw it.
```

| Part | Value |
|---|---|
| Tile | `#0069ff`, corner radius 7/32 of its width (about 22 %) |
| Servers | two rounded rectangles, white stroke 1.8/32 of the tile, round caps and joins |
| Detail | one dot (power light) and one short line (drive bay) per server |

**Lock-up (mark + name).** The mark, then **vm-portal** in Inter SemiBold (600), navy
`#031b4e` (white on dark backgrounds). Mark about 1.5× the text size (28 px next to
18 px text), a gap of about a third of the mark (10 px), centred vertically. This is
exactly the website's header; scale all three together.

**Clear space.** Keep at least half the tile's width free on every side.

**Smallest size.** Mark 16 px (it's the favicon); lock-up 20 px tall.

**Backgrounds.**

- On white or `#f5f7fa`: the mark as is, name in navy.
- On navy `#031b4e` or the dark background `#0c1426`: the mark as is, name in white.
- On a photo or a busy image: don't; put it on a white or navy panel.
- One-colour use (engraving, stickers in one ink): the whole mark in navy or in white,
  with the servers cut out.

**Don't**: recolour the tile (no gradients, no other blues), add shadows or 3D, rotate,
stretch, outline the tile, put the servers on their own without the tile, or set the
name in another font or in capitals.

## 3. Colour

The palette is small on purpose: one blue for action and identity, navy for headings,
greys for everything else. Most of any design is white.

### Core

| Name | Hex | Use |
|---|---|---|
| Blue | `#0069ff` | The mark, buttons, links, highlights, one accent per slide |
| Blue dark | `#0053cc` | Hover/pressed blue; blue text on a tinted background |
| Link blue | `#005ee6` | Blue *text* on `#f5f7fa` (plain blue is too light there) |
| Blue tint | `#f0f6ff` | Soft panels, the hero's glow, callouts |
| Navy | `#031b4e` | Headings, the name, dark backgrounds |
| Text | `#24314f` | Body text |
| Muted | `#5b6987` | Secondary text, captions, lead paragraphs |
| Border | `#dfe3ea` | Lines, card and screenshot borders |
| Background alt | `#f5f7fa` | Alternate sections, code, table headers |
| White | `#ffffff` | The main background |

### Status (only to mean a status, as in the portal)

| Name | Hex | Tint | Means |
|---|---|---|---|
| Green | `#15803d` | `#e8f6ee` | Ready, running, success |
| Amber | `#b45309` | `#fdf3e3` | Warning, waiting |
| Red | `#e5383b` | `#fdeeee` | Error, destructive actions |

### Dark mode

| Role | Hex |
|---|---|
| Background | `#0c1426` |
| Background alt | `#111c33` |
| Blue (and links) | `#4d94ff` |
| Headings | `#e8eefb` |
| Text | `#c9d3e6` |
| Muted | `#93a1bd` |
| Border | `#26334d` |
| Code background | `#060d1c` (text `#dbe4f5`) |

### Contrast (WCAG 2.1; 4.5:1 for text, 3:1 for large text and graphics)

| Pair | Ratio | OK for |
|---|---|---|
| Navy on white | 16.5 | everything |
| Text on white | 12.9 | everything |
| Muted on white | 5.5 | text |
| Blue on white | 4.7 | text, buttons (white on blue) |
| Link blue on `#f5f7fa` | 5.2 | text |
| Blue on `#f5f7fa` | 4.4 | large text only: use link blue for small text |
| Blue `#4d94ff` on dark `#0c1426` | 6.1 | text |
| Red on white | 4.2 | large text and icons only |
| Blue on navy | 3.5 | large text and graphics only |
| Faint `#8792a8` on white | 3.1 | never for text people need to read |

Never put colour alone in charge of meaning: a status also gets a word or an icon.

## 4. Type

- **Inter** for everything (SIL Open Font License, free to use and embed). Fallback
  order, as on the site: Segoe UI, system-ui, Roboto, Helvetica Neue, Arial.
- **Monospace** for commands, file names, IPs and code: JetBrains Mono (OFL) where you
  can install a font, otherwise the system's (SF Mono, Menlo, Consolas).
- The website loads no web fonts (nothing from other sites); Inter shows where it's
  installed. For images, slides and video, always render with Inter.

| Style | Weight | Size (web) | Notes |
|---|---|---|---|
| Display / H1 | 600 | 32–52 px | letter-spacing −2 %, line height 1.2, navy |
| H2 | 600 | 26–34 px | letter-spacing −1 % |
| H3 | 600 | 18 px | |
| Body | 400 | 16 px | line height 1.6, text colour |
| Lead | 400 | 19 px | muted |
| Eyebrow | 600 | 13–14 px | UPPER CASE, letter-spacing 4 %, blue |
| Button | 500 | 16 px | |
| Code | 400 | 0.88 em | mono, on `#f5f7fa` with a border |

Rules: sentence case for headings and buttons ("Create VM", not "Create Vm" or
"CREATE VM"); upper case only for eyebrows; no italics for emphasis (use weight); at
most two sizes of heading on one slide or image.

## 5. Shape, space and imagery

- **Corners**: 4–6 px on buttons, inputs and cards; 10 px on screenshots; 7/32 of the
  width on the logo tile.
- **Lines**: 1 px `#dfe3ea`. A card's accent is a 3 px blue top border, not a coloured fill.
- **Shadows**: only under screenshots and big media: `0 24px 60px -24px rgba(3,27,78,.35)`.
  Nothing else floats.
- **Background accent**: a soft blue-tint radial glow from the top right
  (`radial-gradient(1200px 500px at 85% -10%, #f0f6ff, transparent 70%)`). No other
  gradients, no patterns, no stock textures.
- **Space**: generous. Sections of 80 px on the web; on slides keep 6–8 % of the width as
  a margin on every side.
- **Icons**: simple line icons with round caps, like the mark (the portal uses a
  Lucide-style set). One stroke width per design. No filled or 3D icons, no emoji as icons.
- **Arrows and steps**: the site's "How it works" style: numbered blue circles with white
  numbers, a blue → between steps.

### Screenshots (the main imagery)

The product is the picture: prefer a real screenshot to an illustration.

- Take them with the tools in `site/screenshots/` (a demo server with made-up data), at
  2× scale, light theme unless the piece is about dark mode.
- Only made-up data: example names (`web-01`, `alice`), documentation IP ranges
  (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), `example.com`/`.example` host
  names. **Never** a real hostname, IP, user, key, token or anything from a real lab.
- Frame: 1 px border, 10 px corners, the shadow above, on white or the blue-tint glow.
- Crop to what the post is about; don't shrink a whole page until it's unreadable.
  Text in a screenshot should stay at least about 12 px tall at the size it's shown.
- No fake browser chrome, device mock-ups or hand-drawn arrows. To point something out,
  use a 2 px blue rounded rectangle around it.
- Video: the same rules; `site/video/` records the demo. Keep the pace calm, no music
  required, captions for any spoken words.

## 6. Voice

How vm-portal talks: like a calm, competent colleague explaining a tool.

- **Plain and specific.** "Users create VMs in a few clicks" beats "Supercharge your
  infrastructure". Say what it does, for whom, on what.
- **Short sentences, active voice, everyday words.** "The portal deletes the seed" not
  "The seed is subsequently removed by the system".
- **Only true claims.** Claim what the README says it does, and "tested" only for what
  has been tested on real infrastructure. No numbers without a source. When something is
  a preview or untested, say so.
- **No hype**: no "revolutionary", "seamless", "blazing fast", "game-changer", "unlock",
  "leverage", no exclamation marks, no emoji in headlines (one at most in a casual post).
- **Respectful of alternatives**: describe what vm-portal does; don't knock other tools
  or the platforms it runs on.
- **Security and openness are facts, not slogans**: "Apache-2.0", "one container",
  "nothing loaded from other sites", "secrets encrypted at rest".

Standard phrases (use them as they are):

| Where | Text |
|---|---|
| One-liner | Self-service VMs on vSphere and Proxmox VE. |
| Eyebrow | Open source · Self-hosted · For VMware vSphere and Proxmox VE |
| Short description | Users create VMs in a few clicks. Admins build and maintain the templates with Packer, from the same web interface. |
| Licence line | Open source (Apache-2.0). One container. |
| Call to action | Get started · View on GitHub · Read the docs |

## 7. Other people's names and logos

- VMware and vSphere are trademarks of Broadcom; Proxmox is a trademark of Proxmox Server
  Solutions GmbH; Windows and Windows Server are trademarks of Microsoft; Docker,
  Packer, OpenTofu and the Linux distributions belong to their owners.
- Use their **names** in plain text, only to say what vm-portal works with ("for
  VMware vSphere and Proxmox VE"). Write them the way their owners do: vSphere, Proxmox
  VE, Windows Server, OpenTofu.
- Don't use their **logos** in our materials, don't imply endorsement or partnership, and
  don't put their names in our logo, our name or a product name. Distro icons inside a
  screenshot of the portal are fine; that's the product as it is.
- On anything printed or longer (a talk, a brochure), add the line: "All trademarks are
  the property of their respective owners."

## 8. Formats

| Format | Size (px) | Layout |
|---|---|---|
| Link preview (Open Graph) | 1200 × 630 | As `site/img/og.png`: eyebrow, headline and lead on the left (about 40 %), screenshot right, glow top right |
| X / Mastodon / Bluesky post | 1600 × 900 (16:9) | One message, one screenshot or one diagram |
| LinkedIn post | 1200 × 1200 or 1080 × 1350 | Headline top, screenshot below, mark bottom right |
| GitHub social preview | 1280 × 640 | Like the link preview; keep text inside the middle 1200 × 560 |
| Slides | 1920 × 1080 (16:9) | See below |
| Avatar / profile | 400 × 400 | The mark alone, tile filling the square |

Every image: white (or navy) background, at most one blue accent element besides the
logo, the lock-up or the mark small in a corner (not both lock-up and a big mark), and a
margin of at least 6 % of the width. Export PNG for text and UI, WebP or JPEG only for
photos; check it at half size on a phone before posting.

Alt text for every image: say what it shows ("The create-VM page with a Debian template
chosen"), not "screenshot".

### Slides

- 16:9, white background; navy background only for the title, section and closing slides.
- Title slide: lock-up top left, title in Display 600 at 72–88 pt, one-line subtitle in
  muted, nothing else.
- Content slides: headline (40–48 pt) top left, saying the point as a sentence ("Admins
  build templates from the browser"), then one screenshot, diagram or at most three short
  bullets (28 pt+). Mark at 32 px bottom right; slide number bottom left in muted.
- Code: mono 24 pt+, on `#0b1a3b` with text `#dbe4f5`, at most 12 lines.
- Diagrams: boxes in white with a 1 px border and 6 px corners, arrows and the one thing
  that matters in blue, labels in text colour. No 3D, no clip art.
- Closing slide: navy, "vm-portal.com" and the GitHub address, nothing else.
- Transitions: none or a plain fade.

## 9. Checklist before something goes out

- [ ] Name written as **vm-portal**.
- [ ] Logo from `site/favicon.svg`, untouched, with its clear space.
- [ ] Only palette colours; status colours only for statuses; contrast as in §3.
- [ ] Inter (and a mono font for code); sentence-case headings.
- [ ] Screenshots from the demo data, no real names, IPs, keys or tokens.
- [ ] Every claim is in the README or tested; nothing promised that isn't there yet.
- [ ] Other companies' names only to describe compatibility; no logos of theirs.
- [ ] Alt text and, for video, captions.
