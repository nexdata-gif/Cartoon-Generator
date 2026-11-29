# Cartoon Generator

A chat page that draws political cartoons with Google Gemini. You type a scene and a cartoon shows up in the chat. If something's wrong with it, click **Edit** on the image and say what to fix, and Gemini edits that image. Everything runs on your own computer, and your API key stays on the server.

---

## 1. Get a Gemini API key (5 minutes)

1. Go to **https://aistudio.google.com/apikey** and sign in with your Google account.
2. Click **Create API key**. Pick (or create) a Google Cloud project.
3. **Turn on billing for that project.** Image models are paid-only, so a free-tier key will get "permission denied". In AI Studio, open the key's project → *Billing* → link a card.
4. Copy the key. New keys start with `AQ.`, older ones with `AIza`. Both work.

## 2. Paste the key into `.env`

In the project folder:

```bash
cp .env.example .env        # Windows: copy .env.example .env
```

Open `.env` in any text editor and paste your key after `GEMINI_API_KEY=` with no quotes or spaces:

```
GEMINI_API_KEY=AIzaSyYourKeyHere
```

You can also set `DJANGO_SECRET_KEY` to any long random string; the comment in the file shows how to generate one. `.env` is in `.gitignore`, so it never gets committed, and the key is never sent to the browser.

## 3. Install and run

You need **Python 3.11 or newer**. The Gemini SDK won't install on 3.10. Check with `python3 --version`. On a Mac, if it's older: `brew install python@3.12`, then use `python3.12` in place of `python` below.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py runserver
```

Open **http://127.0.0.1:8000**. The database gets created automatically the first time `runserver` starts.

**Check that your key works first (optional, costs about $0.04):**

```bash
python scripts/test_gemini.py
```

If it works, you'll see `✓ Success — image saved to media/test_gemini.png`. If not, it tells you why: bad key, billing not on, wrong model name, or out of quota.

**To edit style lanes in the admin**, create a login once:

```bash
python manage.py createsuperuser
```

Then go to **http://127.0.0.1:8000/admin/**.

---

## Using the app

| Control | What it does |
|---|---|
| **Style** | Picks a style lane. Its prompt prefix and reference images get attached to your prompt automatically. Choose "No style lane" to write the style yourself. |
| **Model** | **Fast** (2.5 Flash Image, about $0.039/image) for drafts. **Quality** (3 Pro Image, about $0.134) for dense scenes and lots of lettering. The model that made each image is logged. |
| **Size** | Portrait 4:5 (default), Square 1:1, Landscape 3:2. |
| **4 variants** | Makes 4 images in parallel. Costs 4×. |
| 📎 | Attach a reference image to this message, like a character or a style example. |

**Buttons on every image:**

- **⬇ PNG** downloads the image.
- **✎ Edit** means "reply to fix." Type the change, for example *fix the crate text to say TECHNOLOGY, change nothing else*. The app sends that image plus your instruction to Gemini, and the result shows up as a new image. You can edit an edit, and the whole chain is saved.
  - Tip: if Fast keeps misspelling words, switch the Model to Quality just for the fix.
- **↻ Regenerate** reruns the same prompt, style, model and references for a fresh take.
- **⧉ Use as reference** attaches the image to your next message, for example to keep the same character in a new scene.

**Sidebar:** lists every past chat. Click one to reopen it. All its images and prompts are kept.

### What actually gets sent to Gemini

- **New image:** the lane's reference images (up to 3), then your reference image if you attached one, then this text:
  `ART STYLE: <lane prefix>` + `SCENE: <your prompt>` + `Cartoonish, exaggerated expressions, no photorealism, all text spelled correctly.`
- **Edit:** the original image plus your instruction, with "apply ONLY that change, keep everything else identical." The style lane isn't used for edits because the original already has the style. The edit keeps the original's shape.

The exact final prompt is stored on every image. You can see it in Admin → Generations.

---

## Adding or changing a style lane

1. Go to **http://127.0.0.1:8000/admin/** → **Style lanes**.
2. Click **Add style lane**, or click an existing one to change it.
3. Fill in:
   - **Name:** what appears in the dropdown.
   - **Prompt prefix:** describe the *look*, not the subject. For example: *"Thick brush-ink lines, two-color risograph print, misregistered pink and teal, grainy paper."*
   - **Reference images:** upload 2–3 example images in that style. This matters more than the prefix. Gemini copies the look of real examples much more reliably than it follows a description.
   - **Sort order** controls the dropdown order. Untick **Is active** to hide a lane without deleting it.
4. Save. The lane shows up in the dropdown the next time you reload the chat page.

**The 10 lanes come with prompts but no reference images.** You have two ways to add them:
- **Best:** upload 2–3 real examples per lane in the admin.
- **Quick start:** have Gemini make starter samples for every lane that has none:
  ```bash
  python manage.py generate_style_refs          # dry run, shows the estimated cost (~$0.78 for 20 images)
  python manage.py generate_style_refs --yes    # actually does it
  ```
  Replace them with real examples later for stronger style matching.

---

## Reading the cost log

There are three places to look:

1. **Header (top right of every page):** `This month $X.XX / $20 · N/30 hr` shows estimated spend this calendar month and images made in the last hour. It turns amber at 80% of your budget and red at 100%.
2. **Cost log page:** click the header or go to **http://127.0.0.1:8000/costs/**. It shows a per-model total for the month plus the last 500 images with time, model, style, edit-of, cost and prompt. Click any prompt to jump to that image in its chat.
3. **`logs/costs.log`** is a plain-text line per image:
   `2026-11-28 22:53:06 INFO cartoons.costs: generation=12 model=gemini-3-pro-image cost=$0.134 session=4 style=Linocut edit_of=9 file=cartoons/2026-11-28/ab12….png`

**These are estimates.** They use the per-image prices in `config/settings.py → GEMINI_MODELS`, from Google's pricing page as of Nov 2026. Your real bill is in Google AI Studio / Cloud Billing. Failed or blocked requests are logged at $0.

**Guardrails** (both set in `.env`, restart the server after changing):

- `MONTHLY_BUDGET_USD=20`: before each request, the app checks *spent this month + this request's cost*. If that's over the limit, it refuses with a warning in the chat, and nothing is sent to Google. The budget resets on the 1st of the month (`TIME_ZONE`).
- `MAX_GENERATIONS_PER_HOUR=30`: counts every image, so 4 variants count as 4.

---

## Benchmark (build step 7)

```bash
python manage.py run_benchmark                               # 3 lanes on the default model (~$0.12)
python manage.py run_benchmark --model gemini-3-pro-image    # same on Quality (~$0.40)
python manage.py run_benchmark --lanes pop-art linocut charcoal
```

It runs the "AMERICA'S RETIREMENT SAVINGS" benchmark prompt in Political Cartoon Editorial, Flat Vector and Woodcut. The results land in a new **Benchmark** chat in the sidebar, where you can compare them, edit them, or regenerate them.

---

## Models (important: Google renames these often)

Models live in `config/settings.py → GEMINI_MODELS`. Add or remove one entry and the dropdown updates.

| ID | Use | ~$/image | Status (Nov 2026) |
|---|---|---|---|
| `gemini-2.5-flash-image` | Fast (default) | 0.039 | Legacy. Google lists shutdown as early as **Mar 15, 2027**. |
| `gemini-3.1-flash-lite-image` | Fast, newer | 0.034 | Google's official replacement for 2.5 Flash Image. |
| `gemini-3-pro-image` | Quality | 0.134 (1K/2K) | Current. Sent at 2K, which costs the same as 1K. |

`gemini-3-pro-image-preview` from the original spec was **shut down June 25, 2026**. `gemini-3-pro-image` replaces it. If a model gets retired, the chat says *"The model 'X' isn't available to your key"*. Pick another one in the dropdown, or update the list.

---

## Troubleshooting

| You see | Fix |
|---|---|
| Red banner "No Gemini API key found" | Add `GEMINI_API_KEY` to `.env` and restart `runserver`. |
| "Google rejected the API key" / "didn't accept the API key (401)" | Typo, extra quotes, or spaces in `.env`. Re-copy the key from AI Studio. |
| `No matching distribution found for google-genai` | Your Python is too old. Use 3.11+ (see step 3). |
| "doesn't have permission… enable billing" | Turn on billing for the key's project (step 1.3). |
| "safety filter blocked…" | Gemini refused. Describe the satire with symbols, labels and generic figures ("a senator", "a tech CEO") instead of real names or graphic violence. |
| "Monthly budget reached" | Working as intended. Raise `MONTHLY_BUDGET_USD` if you mean to. |
| Text in the image is misspelled | Switch to Quality, then Edit: *"Fix the sign so it reads exactly: PARDONS FOR SALE! WHO'S BIDDING? Change nothing else."* |

Run the offline test suite. Gemini is mocked, so it's free and doesn't need a key:

```bash
python manage.py test cartoons
```

---

## Project layout

```
config/settings.py            all settings; models, prices, sizes, guardrails
cartoons/models.py            StyleLane, StyleReference, ChatSession, Message, Generation
cartoons/services/gemini.py   the only file that talks to Google (google-genai SDK) + friendly errors
cartoons/services/prompts.py  how the final prompt text is built; tweak wording here
cartoons/services/pipeline.py one chat turn: guardrails → images → Gemini (parallel variants) → save
cartoons/services/guardrails.py  monthly budget + hourly limit
cartoons/views.py             POST /generate/, /regenerate/<id>/, /download/<id>/, /costs/
cartoons/templates/           chat page + HTMX partials
cartoons/management/commands/ run_benchmark, generate_style_refs, runserver (auto-migrate)
scripts/test_gemini.py        step-1 key check
media/cartoons/YYYY-MM-DD/    generated images
media/uploads/YYYY-MM-DD/     images you attached
media/style_refs/<lane>/      style lane reference images
```

`POST /generate/` also returns JSON if called without the `HX-Request` header. That's handy for scripts: fields `prompt, style, model, size, variants, reference_image, parent_id, reference_generation_id, session_id`.

## Limits worth knowing

- This is a **single-user local tool**. There's no login on the chat page, and `/media/` is served by Django. Don't expose it to the internet as-is.
- Generation runs inside the web request. A 4-variant Quality batch can take about 60 seconds, so the page shows "Drawing…" until it's done.
- Costs are estimates, not Google's bill.
