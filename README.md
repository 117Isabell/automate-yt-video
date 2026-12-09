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

1. Install Node 24 and n8n once (no sudo): `nvm install 24 && nvm alias default 24 && npm install -g n8n@2`. Without the install, `start.sh` falls back to `npx`, which can sit silently for minutes.
   Start it: `./n8n/start.sh`, then open http://localhost:5678 and create your local n8n account the first time.
2. Import the flow: in n8n, **Workflows → Import from file →** `n8n/upload-form.json`. Then click **Publish**.
3. Open the form: http://localhost:5678/form/lesson-upload

Each uploaded file becomes its own lesson, so picking 3 screenshots queues 3 videos, made on 3 weekdays in the order you picked them. Each lesson is a folder in `queue/`, named by upload time (Budapest), a number, and your short name, e.g. `queue/2026-12-04_153108-01_family-hanzi/`. To make one video from several files (e.g. photos for one slideshow), choose **All files make one video** under *Several files*; then the folder has no number. A single file never gets a number. Alphabetical order is oldest first. A note you type is saved as `note.txt` in every lesson from that upload. `queue/` and `done/` are not committed.

`start.sh` lets the flows read `QUEUE_DIR`, touch files only inside this repo, and use the Execute Command node, which n8n 2 hides by default.

## Daily run (weekdays 9:00)

`n8n/daily-run.json` makes one video each weekday (Monday to Friday) from 9:00 Budapest time, and has a **Run now (test)** button. It calls two commands:

```bash
python -m video_maker.daily make-next    # oldest queue item -> its video, made inside the item in _out/
python -m video_maker.daily archive ITEM # move the item and its video to done/
```

If the laptop is off or asleep at 9:00, the day's video is still made later that day. The flow asks at 9:00, then every hour until 23:00, whenever n8n starts, and when the flow is published. `make-next` only goes ahead when a run is due: a weekday, 9:00 or later, and no video uploaded yet today. So you never get two videos in one day. Which day's run started or finished is kept in `done/.daily-run.json`. **Run now (test)** ignores the check (`make-next --any-time`). Only one run makes a video at a time: a run that starts while another is still making one stops with status `busy`. When making fails, n8n's error shows the last 30 lines of the log (the full log is `done/last-run.log`).

- Empty queue: nothing happens. If you queue something later the same day, the next hourly check picks it up.
- Any failure (Gemini down, a bad lesson): the item stays first in `queue/` and is tried again at the next hourly check. A run that started but never uploaded (for example the upload failed) is tried again after two hours. The error shows in n8n's **Executions** list.
- A video that was made but not uploaded is reused next time, so Gemini isn't asked again.
- A week after upload, a lesson's `video.mp4` is deleted from `done/` to save disk space (YouTube has it). The screenshots, lesson file, title and description stay.

Setup: put your settings in `.env` (git-ignored), then start n8n with `./n8n/start.sh` and import `n8n/daily-run.json`, then **Publish**:

```
GEMINI_API_KEY=...
VIDEO_MAKER_PYTHON=/home/you/automate-yt-video/.venv/bin/python   # the Python with MeloTTS installed
FFMPEG_DIR=/home/you/automate-yt-video/bin                         # only if ffmpeg isn't installed system-wide
NOTIFY_EMAIL=you@example.com                                       # where the "video waiting" email goes
```

### YouTube upload and email

After the video is made, the run uploads it to YouTube as **Private** (category Education) with Gemini's title and description, moves the item to `done/` (which marks the day as done), then emails you a link to review it in YouTube Studio. If the upload fails, the item stays in the queue and its finished video is reused next time.

One-time Google setup (free):

1. In [Google Cloud](https://console.cloud.google.com) create a project and enable **YouTube Data API v3** and **Gmail API**.
2. **OAuth consent screen**: External, add yourself as a test user.
3. **Clients → Create client → Web application**, redirect URI `http://localhost:5678/rest/oauth2-credential/callback`.
4. In n8n (**+ → Credential**), add **YouTube OAuth2 API** and **Gmail OAuth2 API** credentials with that client ID and secret, and pick them on the *Upload to YouTube* and *Email me* nodes. When signing in for YouTube, Google asks you to choose your account or a brand account: pick the channel the lessons go to (a channel that belongs to the Google account itself is listed under your own name). For Gmail, pick your own account.
5. In Testing mode Google asks you to sign in again every 7 days. Switching the consent screen to *In production* (no review needed for your own use) stops that; you'll see an "unverified app" warning when signing in.
6. **Uploading as Public** (optional): Google locks videos uploaded by an unaudited app to Private, whatever the app asks for. Apply for the free [YouTube API audit](https://support.google.com/youtube/contact/yt_api_form). Once it's approved, add `YOUTUBE_PRIVACY=public` to `.env` and restart n8n (`systemctl --user restart n8n`). Without it, videos upload as Private.

Test with the big **Execute workflow** button. The small ▶ on a single node runs only up to that node, so nothing gets uploaded.

A 5-minute lesson can take several minutes to make. A missed 9:00 is caught up within the hour once the laptop is on and n8n is running, so you don't need to click anything.

### Start n8n at login

`n8n/n8n.service` is a systemd user service that runs `start.sh` whenever you log in:

```bash
mkdir -p ~/.config/systemd/user && cp n8n/n8n.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now n8n.service
systemctl --user status n8n           # is it running?
journalctl --user -u n8n -n 50        # its log
systemctl --user disable --now n8n    # turn auto-start off
```
