"""
Step 1 smoke test: proves your Gemini key can return an image.

    python scripts/test_gemini.py            # uses gemini-2.5-flash-image (~$0.04)
    python scripts/test_gemini.py gemini-3-pro-image

Saves media/test_gemini.png. Does not touch the database.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

key = os.environ.get("GEMINI_API_KEY", "").strip()
model = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("DEFAULT_MODEL", "gemini-2.5-flash-image")

if not key:
    sys.exit("✗ No GEMINI_API_KEY in .env. Copy .env.example to .env and paste your key (see README).")

from google import genai  # noqa: E402
from google.genai import errors, types  # noqa: E402

print(f"Calling {model} …")
client = genai.Client(api_key=key)
try:
    resp = client.models.generate_content(
        model=model,
        contents="Editorial cartoon of a smiling pencil holding a sign that says 'HELLO GEMINI'. "
                 "Bold ink lines, flat colors, cartoonish, no photorealism, text spelled correctly.",
        config=types.GenerateContentConfig(
            response_modalities=["TEXT", "IMAGE"],
            image_config=types.ImageConfig(aspect_ratio="4:5"),
        ),
    )
except errors.APIError as e:
    sys.exit(f"✗ Gemini API error {e.code}: {e.message}\n  (400/401 = key not accepted, re-copy it from AI Studio; 403 = billing not enabled; 404 = wrong model name; 429 = quota)")

for cand in resp.candidates or []:
    for part in (cand.content.parts if cand.content else []) or []:
        if getattr(part, "thought", False):
            continue
        if part.inline_data and part.inline_data.data:
            out = ROOT / "media" / "test_gemini.png"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(part.inline_data.data)
            print(f"✓ Success — image saved to {out} ({len(part.inline_data.data)//1024} KB, {part.inline_data.mime_type})")
            sys.exit(0)
        if part.text:
            print("Gemini said:", part.text)

print("✗ No image came back.", getattr(resp, "prompt_feedback", "") or "")
sys.exit(1)
