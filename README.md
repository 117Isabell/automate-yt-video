# automate-yt-video

Turns a lesson (for example a list of hanzi for Korean-speaking students) into a narrated widescreen lesson video, for free. See the spec in issue #1, the words we use in `GLOSSARY.md`, and decisions in `docs/adr/`.

## Video maker

Give it a lesson file, get back `video.mp4`, `title.txt` and `description.txt`.

```bash
python -m video_maker lessons/family.json out/family
python -m video_maker lessons/family.json out/preview --fake-voice   # quick preview with beeps
```

Or give it a **Source material** folder (a screenshot of a hanzi list, a PDF, or a text file) and Gemini's free tier writes the lesson file first. It is saved as `out/<name>/lesson.json`, so you can fix it by hand and re-run from it:

```bash
export GEMINI_API_KEY=...   # free key from https://aistudio.google.com/apikey, never commit it
python -m video_maker queue/2026-12-04_family out/family
```

On the free tier Google may use what you send to improve its products, so don't upload private material.

The video follows the lesson outline: intro, each hanzi read twice with a short explanation, one vocab word per hanzi with an example sentence, how the hanzi connect, a review screen and an outro. Every line has a caption with pinyin above each character and Korean underneath. Cards use free OpenMoji icons (downloaded once into `~/.cache/automate-yt-video/openmoji`), and the description gets the OpenMoji credit line.

### Setup (Linux, CPU only)

Needs `ffmpeg`, Python 3.10 or 3.11, and a CJK font (Noto Sans CJK; set `VIDEO_MAKER_FONT` to use another).

```bash
python3.10 -m venv .venv && . .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1 torchaudio==2.5.1
pip install -r requirements.txt
python -m unidic download
```

torch and torchaudio are pinned to 2.5.1: newer pairs crash MeloTTS on start. The first real run downloads the MeloTTS voice from Hugging Face and is slow on CPU (roughly 6 seconds of work per second of video).

### Tests

```bash
python -m pytest
```

Tests use a beep in place of the voice, so they run without MeloTTS models or the network (icons aside).

### Lesson file

See `lessons/family.json`. Each hanzi has `char` (simplified), optional `traditional` (shown only when different), `pinyin`, `ko` (Korean meaning and sound), `icon` (an emoji, drawn with OpenMoji) and a `vocab` word with `word`, `pinyin` and `ko`. Optional: `explanation` per hanzi and `example` per vocab word (each `zh` + `ko`). Plus `title`, `description`, `intro`, `connections` and `outro`, each line with `zh` and `ko`.

## Upload form and queue (n8n)

n8n runs directly with Node on your laptop, no Docker (see `docs/adr/0003-n8n-without-docker.md`). It needs **Node 24**.

1. Start it: `./n8n/start.sh`, then open http://localhost:5678 and create your local n8n account the first time.
2. Import the flow: in n8n, **Workflows → Import from file →** `n8n/upload-form.json`. Then click **Publish**.
3. Open the form: http://localhost:5678/form/lesson-upload

Each upload becomes one folder in `queue/`, named by upload time (Budapest), plus your short name, e.g. `queue/2026-12-04_153108_family-hanzi/`. Alphabetical order is oldest first. A note you type is saved as `note.txt`. `queue/` and `done/` are not committed.

`start.sh` lets the flows read `QUEUE_DIR`, touch files only inside this repo, and use the Execute Command node, which n8n 2 hides by default.

## Daily run (weekdays 9:00)

`n8n/daily-run.json` runs Monday to Friday at 9:00 Budapest time (and has a **Run now (test)** button). It calls two commands:

```bash
python -m video_maker.daily make-next    # oldest queue item -> its video, made inside the item in _out/
python -m video_maker.daily archive ITEM # move the item and its video to done/
```

- Empty queue: nothing happens.
- Any failure (Gemini down, a bad lesson): the item stays first in `queue/` and is tried again the next weekday. The error shows in n8n's **Executions** list.
- A video that was made but not uploaded is reused next time, so Gemini isn't asked again.

Setup: put your settings in `.env` (git-ignored), then start n8n with `./n8n/start.sh` and import `n8n/daily-run.json`, then **Publish**:

```
GEMINI_API_KEY=...
VIDEO_MAKER_PYTHON=/home/you/automate-yt-video/.venv/bin/python   # the Python with MeloTTS installed
FFMPEG_DIR=/home/you/automate-yt-video/bin                         # only if ffmpeg isn't installed system-wide
```

Your laptop must be on and awake at 9:00. A 5-minute lesson can take several minutes to make.
