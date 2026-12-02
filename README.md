# Football reel generator (Gemini API / Gemini Omni Flash)

Generates a ~29-second vertical (9:16) cinematic football reel with native audio:
a girl in a red #10 jersey dribbles, shoots, and a goalkeeper in yellow dives to save
while a packed stadium erupts.

## How it runs
GitHub Actions workflow `.github/workflows/football-reel.yml`:
- runs on every push that changes `football_reel_veo.py` or the workflow, or manually
  from the **Actions** tab (Run workflow),
- generates the opening shot with Gemini Omni Flash and continues it in follow-up turns, then trims to 30 s,
- uploads the MP4s as a workflow artifact and commits them to `output/`.

## Setup
Add your key as a repository secret named `GEMINI_API_KEY`
(Settings → Secrets and variables → Actions → New repository secret).
Video generation is a paid feature, so the key's project needs billing enabled.

## Run locally
```bash
pip install -U google-genai
export GEMINI_API_KEY="your-key"
python football_reel_veo.py
```
