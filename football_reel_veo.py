"""
30-second vertical (9:16) cinematic football reel with the Gemini API (Veo 3.1).

How it works
  1. Generates an 8 s opening clip (9:16, 720p, with native audio).
  2. Extends it 3 times (+7 s each) so the shot stays continuous -> ~29 s.
     Veo extension only accepts 720p Veo videos, so the whole chain is 720p.
  3. Saves every stage plus the final file: football_reel_final.mp4

Setup
  pip install -U google-genai
  export GEMINI_API_KEY="your-key"          # Windows: set GEMINI_API_KEY=your-key
  python football_reel_veo.py

Notes
  - Veo is a paid model on the Gemini API (needs billing on the key's project).
  - Override the model with VEO_MODEL if Google renames it, e.g.
    VEO_MODEL=veo-3.1-fast-generate-preview  (cheaper, a bit lower quality)
"""

import os
import sys
import time

from google import genai
from google.genai import types

MODEL = os.environ.get("VEO_MODEL", "veo-3.1-generate-preview")
POLL_SECONDS = 10  # seconds between status checks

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

# Stage 1 = 8 s base clip, stages 2-4 = 7 s extensions each.
STAGES = [
    "Aerial drone shot sweeping down over the packed stadium, crowd roaring and flags "
    "waving, then diving toward the pitch where the girl in the red number 10 jersey "
    "receives the ball and starts dribbling fast down the wing.",

    "Low tracking shot running alongside the girl in red as she dribbles at full speed, "
    "grass spraying from her boots, quick close-ups of her focused face and feet; she "
    "cuts inside past a defender with a sharp skill move, handheld whip-pan, fans rising "
    "to their feet.",

    "Slow-motion close-up as she plants her foot and strikes a powerful shot toward the "
    "top corner, the ball compressing on her boot, then the camera behind the goal: the "
    "goalkeeper in yellow launches a spectacular full-stretch dive and tips the ball away "
    "with his fingertips, net shaking, huge crowd roar.",

    "The crowd erupts, fans jumping and shouting, sweeping crane shot of the roaring "
    "stadium; the girl in red puts her hands on her head, then smiles and applauds the "
    "keeper as he gets up; final epic wide shot of the stadium.",
]


def wait(client, operation, label):
    print(f"[{label}] generating", end="", flush=True)
    while not operation.done:
        time.sleep(POLL_SECONDS)
        print(".", end="", flush=True)
        operation = client.operations.get(operation)
    print(" done")
    if operation.error:
        sys.exit(f"[{label}] failed: {operation.error}")
    resp = operation.response
    if not resp or not resp.generated_videos:
        sys.exit(f"[{label}] returned no video (it may have been filtered). "
                 f"Try rewording that stage's prompt.")
    return resp.generated_videos[0].video


def save(client, video, path):
    client.files.download(file=video)
    video.save(path)
    print(f"  saved {path}")


def main():
    os.makedirs("output", exist_ok=True)
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("Set GEMINI_API_KEY first.")
    client = genai.Client()

    # Stage 1: base clip
    op = client.models.generate_videos(
        model=MODEL,
        prompt=f"{STYLE}\n\n{STAGES[0]}",
        config=types.GenerateVideosConfig(
            aspect_ratio="9:16",
            resolution="720p",
            number_of_videos=1,
            person_generation="allow_all",
        ),
    )
    video = wait(client, op, "stage 1/4")
    save(client, video, "output/stage1.mp4")

    # Stages 2-4: extend the same video so it stays one continuous take
    for i, action in enumerate(STAGES[1:], start=2):
        op = client.models.generate_videos(
            model=MODEL,
            video=video,
            prompt=f"{STYLE}\n\nContinue the scene: {action}",
            config=types.GenerateVideosConfig(
                resolution="720p",
                number_of_videos=1,
            ),
        )
        video = wait(client, op, f"stage {i}/4")
        save(client, video, f"output/stage{i}.mp4")

    save(client, video, "output/football_reel_final.mp4")
    print("\nFinished: football_reel_final.mp4 (~29 s, 9:16, with audio)")


if __name__ == "__main__":
    main()
