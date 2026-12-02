"""
30-second vertical (9:16) cinematic football reel with the Gemini API.

Google shut down the Veo 3.1 preview models on the Gemini API (Oct 2026); video
generation there now runs on Gemini Omni Flash through the Interactions API.

How it works
  1. Turn 1 generates the opening shot (9:16, with native audio).
  2. Follow-up turns (previous_interaction_id) continue the same scene, so the
     characters and stadium stay consistent.
  3. The result is stitched/trimmed to 30 s with ffmpeg:
       output/football_reel_final.mp4

Setup
  pip install -U google-genai      (ffmpeg must be installed)
  export GEMINI_API_KEY="your-key"
  python football_reel_veo.py

Env overrides
  VIDEO_MODEL   default gemini-omni-1.1-flash
  RESOLUTION    default 720p  (1080p / 4k are upscaled)
  TARGET_SECONDS default 30
"""

import base64
import json
import os
import subprocess
import sys
import time

from google import genai

MODEL = os.environ.get("VIDEO_MODEL", "gemini-omni-1.1-flash")
RESOLUTION = os.environ.get("RESOLUTION", "720p")
TARGET = float(os.environ.get("TARGET_SECONDS", "30"))
OUT = "output"

STYLE = (
    "Vertical 9:16, photoreal, cinematic sports broadcast look, golden afternoon "
    "sunlight, shallow depth of field, energetic fast camera movement. "
    "Same characters throughout: a young female footballer with a brown ponytail and "
    "blue headband, red jersey with white number 10, white shorts, white socks, red boots; "
    "a male goalkeeper in a yellow long-sleeve keeper jersey, black shorts, yellow socks, gloves. "
    "A huge stadium completely packed with cheering fans waving flags and scarves. "
    "No logos, no brand names, no on-screen text, no dialogue. "
    "Audio: upbeat driving energetic sports music, loud crowd cheering and chanting."
)

STAGES = [
    f"{STYLE}\n\nAerial drone shot sweeping down over the packed stadium, crowd roaring "
    "and flags waving, then diving toward the pitch where the girl in the red number 10 "
    "jersey receives the ball and starts dribbling fast down the wing.",

    "Continue the scene: low tracking shot running alongside the girl in red as she "
    "dribbles at full speed, grass spraying from her boots, quick close-ups of her focused "
    "face and feet; she cuts inside past a defender with a sharp skill move, handheld "
    "whip-pan, fans rising to their feet. Keep the upbeat music and crowd noise.",

    "Continue the scene: slow-motion close-up as she strikes a powerful shot toward the "
    "top corner, then the camera behind the goal: the goalkeeper in yellow launches a "
    "spectacular full-stretch dive and tips the ball away with his fingertips, net shaking, "
    "huge crowd roar.",

    "Continue the scene: the crowd erupts, fans jumping and shouting, sweeping crane shot "
    "of the roaring stadium; the girl in red puts her hands on her head, then smiles and "
    "applauds the keeper; final epic wide shot. Music builds to a big finish.",
]

RESPONSE_FORMAT = {
    "type": "video",
    "aspect_ratio": "9:16",
    "resolution": RESOLUTION,
    "delivery": "uri",
}


def duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", path], capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def find_video(res):
    video = getattr(res, "output_video", None)
    if video is not None:
        return video
    for step in reversed(getattr(res, "steps", None) or []):
        if getattr(step, "type", None) != "model_output":
            continue
        for item in reversed(getattr(step, "content", None) or []):
            if getattr(item, "type", None) == "video":
                return item
    return None


def run_interaction(client, kwargs, max_minutes=20):
    """Start the interaction in the background and poll until it finishes."""
    res = client.interactions.create(background=True, timeout=120, **kwargs)
    print(f"  interaction {res.id}: {res.status}", flush=True)
    start = time.time()
    while res.status in ("in_progress", "queued", "idle"):
        if time.time() - start > max_minutes * 60:
            try:
                client.interactions.cancel(res.id)
            except Exception:
                pass
            sys.exit(f"Interaction {res.id} still {res.status} after {max_minutes} min.")
        time.sleep(10)
        res = client.interactions.get(res.id, timeout=60)
        print(f"  {int(time.time() - start)}s: {res.status}", flush=True)
    if res.status != "completed":
        sys.exit(f"Interaction ended with status {res.status}:\n{res}")
    return res


def save_video(client, res, path):
    video = find_video(res)
    if video is None:
        sys.exit(f"No video in response (possibly filtered):\n{res}")
    data = getattr(video, "data", None)
    uri = getattr(video, "uri", None)
    if data:
        with open(path, "wb") as f:
            f.write(base64.b64decode(data) if isinstance(data, str) else data)
    elif uri:
        name = "files/" + uri.split("/")[-1].split("?")[0].split(":")[0]
        for _ in range(180):  # up to ~15 min
            state = client.files.get(name=name).state.name
            if state == "ACTIVE":
                break
            if state == "FAILED":
                sys.exit(f"Video file {name} failed to process.")
            time.sleep(5)
        content = client.files.download(file=uri)
        with open(path, "wb") as f:
            f.write(content)
    else:
        sys.exit(f"Video has neither data nor uri:\n{video}")
    print(f"  saved {path} ({duration(path):.1f}s)")


def main():
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("Set GEMINI_API_KEY first.")
    os.makedirs(OUT, exist_ok=True)
    client = genai.Client(http_options={"api_version": "v1beta"})

    # Show which video-capable models this key can use.
    names = []
    try:
        for m in client.models.list():
            n = m.name.split("/")[-1]
            if any(k in n for k in ("omni", "veo", "video")):
                names.append(n)
    except Exception as e:  # listing is only diagnostic
        print("Could not list models:", e)
    print("Video models for this key:", names or "none found")
    global MODEL
    if names and MODEL not in names and "VIDEO_MODEL_STRICT" not in os.environ:
        pick = next((n for n in names if "omni" in n), None) or next(
            (n for n in names if "veo" in n), names[0])
        print(f"'{MODEL}' not available, using '{pick}'")
        MODEL = pick

    paths, prev_id = [], None
    for i, prompt in enumerate(STAGES, start=1):
        print(f"[turn {i}/{len(STAGES)}] generating...", flush=True)
        kwargs = dict(model=MODEL, input=prompt, response_format=RESPONSE_FORMAT)
        if prev_id:
            kwargs["previous_interaction_id"] = prev_id
        res = run_interaction(client, kwargs)
        prev_id = res.id
        path = f"{OUT}/turn{i}.mp4"
        save_video(client, res, path)
        paths.append(path)
        # An extended video already contains the earlier footage; stop once long enough.
        if duration(path) >= TARGET:
            break

    durs = [duration(p) for p in paths]
    final = f"{OUT}/football_reel_final.mp4"
    vf = ("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
          "fps=30,format=yuv420p")
    if len(paths) > 1 and durs[-1] < durs[0] + 2:
        # Each turn returned only the new part: join them in order.
        with open(f"{OUT}/list.txt", "w") as f:
            f.writelines(f"file '{os.path.basename(p)}'\n" for p in paths)
        inputs = []
        for p in paths:
            inputs += ["-i", p]
        n = len(paths)
        chain = "".join(f"[{k}:v]{vf}[v{k}];" for k in range(n))
        chain += "".join(f"[v{k}][{k}:a]" for k in range(n))
        chain += f"concat=n={n}:v=1:a=1[v][a]"
        cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", chain,
               "-map", "[v]", "-map", "[a]"]
    else:
        # The last turn is the full continuous video.
        cmd = ["ffmpeg", "-y", "-i", paths[-1], "-vf", vf]
    cmd += ["-t", str(TARGET), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", final + ".tmp.mp4"]
    subprocess.run(cmd, check=True)
    os.replace(final + ".tmp.mp4", final)
    print(f"\nFinished: {final} ({duration(final):.1f}s, 1080x1920, with audio)")


if __name__ == "__main__":
    main()
