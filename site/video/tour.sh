#!/bin/sh
# Make the narrated getting-started video and the blog post's screenshots: two demo portals
# (../screenshots/demo_server.py; one a fresh install, one with made-up data), clicked through
# by headless Chromium (tour.py, narration in tour.md), put together by ffmpeg (compose.py).
# Needs the project's .venv and Docker.
#
#   site/video/tour.sh OUT_DIR [AUDIO_DIR]
#
# AUDIO_DIR: the narration from narrate.py. Without it, a draft: no voice, subtitles drawn in,
# each scene as long as its text takes to read.
#
# Writes OUT_DIR/vm-portal-getting-started.mp4 (+ .jpg), tour.srt, chapters.txt and shots/*.png
# (1600 px wide, for the blog).
set -eu
cd "$(dirname "$0")/../.."
[ $# -ge 1 ] || { sed -n '2,13p' "$0"; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
audio=
if [ -n "${2:-}" ]; then audio=$(cd "$2" && pwd); fi
scratch=$(mktemp -d)
pids=
name=vm-portal-tour-$$
# Containers outlive this script when it's killed: stop them too.
trap 'docker kill "$name-rec" "$name-enc" > /dev/null 2>&1 || :; for p in $pids; do kill $p 2>/dev/null || :; done; rm -rf "$scratch"' EXIT

docker build -q -t vm-portal-video-ffmpeg -f site/video/ffmpeg.Dockerfile site/video > /dev/null

# Something else on these ports (an earlier run's portals) would be recorded instead: refuse.
for port in 8098 8099; do
  if curl -fs "http://127.0.0.1:$port/healthz" > /dev/null; then
    echo "Port $port is in use; stop what runs there first." >&2; exit 1
  fi
done
.venv/bin/python site/screenshots/demo_server.py "$scratch/fresh" 8098 --fresh > "$scratch/fresh.log" 2>&1 &
pids="$pids $!"
.venv/bin/python site/screenshots/demo_server.py "$scratch/demo" 8099 > "$scratch/demo.log" 2>&1 &
pids="$pids $!"
for port in 8098 8099; do
  for _ in $(seq 60); do curl -fs "http://127.0.0.1:$port/healthz" > /dev/null && break; sleep 0.5; done
done

mkdir -p "$scratch/work"
docker run --rm --name "$name-rec" --network host --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$PWD/site:/site:ro" -v "$scratch/work:/work" ${audio:+-v "$audio:/audio:ro"} \
  mcr.microsoft.com/playwright/python:v1.55.0-noble sh -c '
    pip install -q --target /tmp/pw playwright==1.55.0 2>/dev/null &&
    PYTHONPATH=/tmp/pw python /site/video/tour.py http://127.0.0.1:8098 http://127.0.0.1:8099 /work "$0"' \
  "${audio:+/audio}" || { cp "$scratch/work/failed.png" "$out/" 2>/dev/null; exit 1; }

# A memory cap: a mistake in the filter graph should fail the encode, not the machine.
docker run --rm --name "$name-enc" --memory 4g --network none --user "$(id -u):$(id -g)" \
  -v "$PWD/site/video:/video:ro" -v "$scratch/work:/work" -v "$out:/out" ${audio:+-v "$audio:/audio:ro"} \
  vm-portal-video-ffmpeg sh -c '
    python3 /video/compose.py /work /out/vm-portal-getting-started.mp4 $0 &&
    mkdir -p /out/shots && for f in /work/shots/*.png; do
      ffmpeg -loglevel error -y -i "$f" -vf scale=1600:-1:flags=lanczos "/out/shots/$(basename "$f")"; done' \
  "${audio:+/audio}"
cp "$scratch/work/tour.srt" "$scratch/work/chapters.txt" "$out/"
echo "Wrote $out"
