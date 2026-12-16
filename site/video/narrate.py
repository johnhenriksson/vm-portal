"""Make the getting-started video's narration with ElevenLabs: one MP3 per scene of tour.md.

    ELEVENLABS_API_KEY=… ELEVENLABS_VOICE_ID=… narrate.py AUDIO_DIR

Writes AUDIO_DIR/SCENE.mp3 and SCENE.json (the text it was made from, its length, and when
each character is spoken, for the subtitles). A scene whose text, voice and model haven't
changed is not made again, so editing one paragraph costs one paragraph.

The key is read from the environment only: never put it in a file in the repository, and
don't pass it on the command line (it would be in the shell's history and the process list).
ELEVENLABS_MODEL_ID is optional (default eleven_v3, which acts on the audio tags in tour.md:
[warmly], [short pause] and so on). Other models would read the tags aloud.
"""
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path


API = "https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps?output_format=mp3_44100_128"
# v3's "Natural" stability: lower is more expressive but less predictable. A fixed seed makes a
# scene sound the same when it is made again (best effort on ElevenLabs' side).
SETTINGS = {"voice_settings": {"stability": 0.5, "similarity_boost": 0.75}, "seed": 4242}


def scenes() -> list[dict]:
    text = (Path(__file__).resolve().parent / "tour.md").read_text()
    out = []
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        out.append({"id": head.partition("|")[0].strip(), "text": " ".join(body.split())})
    return out


def main() -> None:
    key, voice = os.environ.get("ELEVENLABS_API_KEY"), os.environ.get("ELEVENLABS_VOICE_ID")
    model = os.environ.get("ELEVENLABS_MODEL_ID", "eleven_v3")
    if not key or not voice or len(sys.argv) != 2:
        sys.exit(__doc__)
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    plan = scenes()
    for n, s in enumerate(plan):
        meta = out / f"{s['id']}.json"
        if meta.exists():
            old = json.loads(meta.read_text())
            if (old["text"], old["voice"], old["model"], old.get("settings")) == \
                    (s["text"], voice, model, SETTINGS) and \
                    (out / f"{s['id']}.mp3").exists():
                print(f"{s['id']}: unchanged")
                continue
        body = {"text": s["text"], "model_id": model, **SETTINGS}
        if not model.startswith("eleven_v3"):   # v3 doesn't take them (yet)
            # The neighbours' text keeps the intonation flowing from one scene to the next.
            body["previous_text"] = plan[n - 1]["text"] if n else None
            body["next_text"] = plan[n + 1]["text"] if n + 1 < len(plan) else None
        req = urllib.request.Request(API.format(voice=voice), data=json.dumps(body).encode(), method="POST",
                                     headers={"xi-api-key": key, "Content-Type": "application/json",
                                              "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                res = json.load(r)
        except urllib.error.HTTPError as e:   # the error body, never the request (it has the key)
            sys.exit(f"{s['id']}: ElevenLabs answered {e.code}: {e.read()[:500].decode(errors='replace')}")
        al = res["alignment"]
        (out / f"{s['id']}.mp3").write_bytes(base64.b64decode(res["audio_base64"]))
        meta.write_text(json.dumps({"text": s["text"], "voice": voice, "model": model, "settings": SETTINGS,
                                    "duration": round(al["character_end_times_seconds"][-1] + 0.25, 3),
                                    "alignment": al}))
        print(f"{s['id']}: {al['character_end_times_seconds'][-1]:.1f} s")


if __name__ == "__main__":
    main()
