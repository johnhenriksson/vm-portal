"""Turn record.py's frames and overlays into an MP4 (H.264, 30 fps), with ffmpeg.

    compose.py WORK_DIR OUT.mp4 [AUDIO_DIR]

Layers, bottom to top: the portal frames (scaled into their place on the canvas), the
chrome (background, shadow, rounded corners), the captions, the title and end cards.
Also writes OUT.jpg, a poster frame (the title card) for <video poster>. The audio track
is silence (some social sites handle a video without one badly), unless the timeline lists
narration clips (tour.py does, when narrate.py has made them): those are read from AUDIO_DIR
and placed at their start times.
"""
import json
import subprocess
import sys
from pathlib import Path

work = Path(sys.argv[1])
out = Path(sys.argv[2])
audio_dir = Path(sys.argv[3]) if len(sys.argv) > 3 else None
meta = json.loads((work / "timeline.json").read_text())
W, H = meta["canvas"]
X, Y, FW, FH = meta["frame"]
FPS = meta["fps"]
total = meta["total"]
FADE = 0.3

# The concat demuxer shows each frame for its duration; the last one is listed twice.
lines = []
for name, dur in meta["frames"]:
    lines += [f"file 'frames/{name}'", f"duration {dur}"]
lines.append(f"file 'frames/{meta['frames'][-1][0]}'")
(work / "frames.txt").write_text("\n".join(lines) + "\n")

inputs = ["-f", "concat", "-safe", "0", "-i", str(work / "frames.txt")]


def still(png: str, secs: float) -> int:
    """An image shown for secs; returns its input number."""
    inputs.extend(["-loop", "1", "-framerate", str(FPS), "-t", f"{secs:.3f}", "-i", str(work / png)])
    return inputs.count("-i") - 1


def timed(png: str, start: float, end: float, fade_in: float, fade_out: float, label: str) -> str:
    """An overlay that exists only from start to end (with fades), so ffmpeg doesn't push
    a full-size image through every frame of the video."""
    dur = max(1 / FPS, end - start)
    i = still(png, dur)
    f = "format=rgba"
    if fade_in:
        f += f",fade=in:st=0:d={fade_in}:alpha=1"
    if fade_out:
        f += f",fade=out:st={max(0, dur - fade_out)}:d={fade_out}:alpha=1"
    graph.append(f"[{i}:v]{f},setpts=PTS-STARTPTS+{start}/TB[{label}]")
    return label


graph = [f"[0:v]fps={FPS},scale={FW}:{FH}:flags=lanczos,setsar=1,"
         f"pad={W}:{H}:{X}:{Y}:color=0x031b4e,format=rgba[v0]"]
i = still(meta["chrome"], total)
graph.append(f"[v0][{i}:v]overlay=0:0:format=auto[v1]")
last = "v1"
layers = [timed(c["png"], c["start"], c["end"], FADE, FADE, f"c{n}") for n, c in enumerate(meta["captions"])]
layers.append(timed(meta["title"]["png"], 0, meta["title"]["end"], 0, 0.6, "title"))
layers.append(timed(meta["end"]["png"], meta["end"]["start"], total, 0.7, 0, "end"))
tracks = meta.get("tracks") or []
for n, tr in enumerate(tracks):
    # A track: strip-sized images in sequence (a blank one between them), laid over the
    # strip they belong in. One small layer instead of a full-size layer per image: the
    # narrated video has a hundred subtitles, and that many layers took gigabytes.
    seq, t = [], 0.0
    for item in tr["items"]:
        if item["start"] > t + 0.001:
            seq.append((tr["blank"], item["start"] - t))
        seq.append((item["png"], item["end"] - max(t, item["start"])))
        t = item["end"]
    seq.append((tr["blank"], max(1 / FPS, total - t)))
    listing = []
    for png, dur in seq:
        listing += [f"file '{png}'", f"duration {max(1 / FPS, dur):.3f}"]
    listing.append(f"file '{seq[-1][0]}'")
    (work / f"track-{n}.txt").write_text("\n".join(listing) + "\n")
    k = inputs.count("-i")
    inputs.extend(["-f", "concat", "-safe", "0", "-i", str(work / f"track-{n}.txt")])
    graph.append(f"[{k}:v]fps={FPS},format=rgba[t{n}]")
for n, label in enumerate(layers):
    graph.append(f"[{last}][{label}]overlay=0:0:eof_action=pass:format=auto[l{n}]")
    last = f"l{n}"
for n, tr in enumerate(tracks):
    bx, by = tr["band"][:2]
    graph.append(f"[{last}][t{n}]overlay={bx}:{by}:eof_action=pass:format=auto[lt{n}]")
    last = f"lt{n}"
graph.append(f"[{last}]fade=in:st=0:d=0.4,format=yuv420p[out]")

silence = inputs.count("-i")
inputs += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
clips = meta.get("audio") or []
if clips and audio_dir is None:
    sys.exit("The timeline has narration: give the directory with its audio files")
labels = [f"[{silence}:a]"]
for n, clip in enumerate(clips):
    k = inputs.count("-i")
    inputs += ["-i", str(audio_dir / clip["file"])]
    ms = int(clip["start"] * 1000)
    graph.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[a{n}]")
    labels.append(f"[a{n}]")
graph.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=first[aout]")
bitrate = "160k" if clips else "64k"
cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(graph),
       "-map", "[out]", "-map", "[aout]", "-t", f"{total:.3f}", "-r", str(FPS), "-c:v", "libx264",
       "-preset", "slow", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", bitrate,
       "-movflags", "+faststart", str(out)]
subprocess.run(cmd, check=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(work / meta["title"]["png"]), "-q:v", "3",
                str(out.with_suffix(".jpg"))], check=True)
print(f"{out.name}: {total:.1f} s, {out.stat().st_size // 1024} KB")
