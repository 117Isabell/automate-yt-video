# Setup and running

The full guide to installing and running every part on your own laptop. For what the project is and how it fits together, see the [README](../README.md).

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

The video follows the lesson outline: intro, each hanzi read twice with a short explanation, one vocab word per hanzi with an example sentence, how the hanzi connect, a review screen and an outro. Every line has a caption with pinyin above each character and Korean underneath. Each card has a picture (see below), and the description credits where the pictures came from.

### Pictures on the cards

- **Medical words** get a drawing from [Servier Medical Art](https://smart.servier.com/). The drawings are in `video_maker/drawings/`; nothing to set up.
- **Other words** get an AI picture from Cloudflare's free plan. In the [Cloudflare dashboard](https://dash.cloudflare.com/) open **Workers AI → Use REST API → Create a Workers AI API Token**, put both values in `.env`, and restart n8n:

  ```
  CLOUDFLARE_ACCOUNT_ID=...
  CLOUDFLARE_API_TOKEN=...
  ```

- **Everything else** gets a free OpenMoji icon: a word with no fitting drawing, a day when Cloudflare's free limit is used up, or no Cloudflare account.

To check the Cloudflare settings, run `set -a; . ./.env; set +a; python -m video_maker.pictures "a girl reading a book"` in the repo folder. It draws one picture and prints where it is.
To change a picture, edit the word's `drawing` (a name from `video_maker/drawings/index.json`), `picture` (the scene in English) or `icon` in `lesson.json` and make the video again.
If an AI picture came out wrong, reword its `picture` to get a new one.
AI pictures and icons are kept in `~/.cache/automate-yt-video/`, so the same one is only fetched once.

### Setup (Linux, CPU only)

Needs `ffmpeg`, Python 3.10 or 3.11, and a CJK font (Noto Sans CJK; set `VIDEO_MAKER_FONT` to use another). The batch run also needs LibreOffice Impress and `pdftoppm` (see below).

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

See `lessons/family.json`. Each hanzi has `char` (simplified), optional `traditional` (shown only when different), `pinyin`, `ko` (Korean meaning and sound), `icon` (an emoji, drawn with OpenMoji), optional `medical`, `drawing` and `picture` (see *Pictures on the cards*), and a `vocab` word with `word`, `pinyin` and `ko`. Optional: `explanation` per hanzi and `example` per vocab word (each `zh` + `ko`). Plus `title`, `description`, `intro`, `connections` and `outro`, each line with `zh` and `ko`.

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

If the laptop is off or asleep at 9:00, the day's video is still made later that day. The flow asks at 9:00, then every hour until 23:00, whenever n8n starts, and when the flow is published. `make-next` only goes ahead when a run is due: a weekday, 9:00 or later, and no video uploaded yet today. So you never get two videos in one day. Which day's run started or finished is kept in `done/.daily-run.json`. **Run now (test)** ignores the check (`make-next --any-time`). On a day whose video is already uploaded, a Run now, failed or not, leaves that mark in place, so the hourly checks still don't make a second video. Only one run makes a video at a time: a run that starts while another is still making one stops with status `busy`. When making fails, n8n's error shows the last 30 lines of the log (the full log is `done/last-run.log`).

- Empty queue: nothing happens. If you queue something later the same day, the next hourly check picks it up.
- Any failure (Gemini down, a bad lesson): the item stays first in `queue/` and is tried again at the next hourly check. A run that started but never uploaded (for example the upload failed) is tried again after two hours. The error shows in n8n's **Executions** list, and the failure alert emails you (see *Failure alert email* below).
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

Test with the big **Execute workflow** button. The small ▶ on a single node runs only up to that node, so nothing gets uploaded.

### Failure alert email

If a run fails (Gemini down, an expired Google sign-in), the flow stops before *Email me*, so that email never comes. `n8n/daily-run-failed.json` fixes that. It is an **Error Workflow**: a separate flow that n8n starts by itself whenever a flow that names it fails. Its **Error Trigger** node receives which flow failed, the last node that ran, the error message and a link to the failed execution, and a Gmail node emails them to `NOTIFY_EMAIL` with the subject *Daily run failed: ...*.

Setup (once):

1. **Workflows → Import from file →** `n8n/daily-run-failed.json`, pick your Gmail credential on *Email me the error*, and save. It doesn't need publishing: n8n calls it directly.
2. Open the Daily run, then **⋯ → Settings → Error workflow**, choose *Daily run failed (alert email)*, and save. (This is set in n8n and not in the JSON file, because importing gives each flow a new ID.) You can pick the same alert in the batch run's settings too.

The Daily run's other settings come with the file: Budapest time zone, a 20-minute timeout (a normal run takes about 5, and a timeout counts as a failure, so the alert fires), failed and successful runs saved in **Executions** without step-by-step progress, and 30 minutes saved per run for n8n's time-saved figures. An already imported Daily run keeps its old settings until you set them in **⋯ → Settings** or import the file again.

To see it: n8n only calls an Error Workflow for runs that start by themselves (the schedule, n8n starting, publishing), not for runs you start with **Execute workflow**. So:

- **Just the email:** in the alert flow, click **Execute workflow**. The Error Trigger fills in example data and you get a test email.
- **The real thing:** set `GEMINI_API_KEY=wrong` in `.env`, restart n8n, queue a lesson, and **Publish** the Daily run (publishing starts a check, like the 9:00 one). Do this on a weekday after 9:00, before that day's video is uploaded, or the check finds nothing due and nothing fails. Within a minute or two you get *Daily run failed: ...*. Put the right key back and restart n8n. The lesson stays in the queue and is made at the next check.

A 5-minute lesson can take several minutes to make. A missed 9:00 is caught up within the hour once the laptop is on and n8n is running, so you don't need to click anything.

## Batch run (deck + video now)

For videos you want straight away, without touching the weekday queue. `n8n/batch-run.json` is a separate flow with its own form and its own folders (`batch-queue/` and `batch-done/`), so the daily run doesn't change. Use it whenever you like.

For each uploaded file (or one video for all files, as in the daily form) it:

1. writes the lesson with Gemini, like the daily run,
2. makes a **PowerPoint deck**: a title slide, one slide per hanzi (the hanzi with its pinyin, Korean, picture and explanation, the vocab word with pinyin, and the example sentence with pinyin and Korean), the connections, a review grid and a goodbye slide,
3. makes the **video from those same slides**: each slide stays on screen while its lines are read, with the usual caption at the bottom,
4. uploads it to YouTube as **Private**,
5. publishes a **lesson page** on your website with the slides, the video and the word list (see *Lesson pages* below),
6. sends you **one email** with the video link, the YouTube Studio review link and the lesson page link,
7. moves on to the next file until `batch-queue/` is empty.

There is no approval step. Open the form at http://localhost:5678/form/batch-upload

```bash
python -m video_maker.batch next-deck     # oldest waiting batch item -> lesson.json + <name>.pptx in its _out/
python -m video_maker.batch video ITEM    # the deck's slides, narrated -> _out/video.mp4
python -m video_maker.batch archive ITEM  # after the upload: move the item to batch-done/
python -m video_maker.batch publish DONE_ITEM YOUTUBE_ID  # the lesson page on your website
```

Setup, once:

```bash
sudo apt install libreoffice-impress poppler-utils   # turns the deck into pictures (free)
.venv/bin/pip install -r requirements.txt            # adds python-pptx
```

Then in n8n: **Workflows → Import from file →** `n8n/batch-run.json`, pick your existing YouTube and Gmail credentials on the *Upload to YouTube* and *Email me the links* nodes, and click **Publish**. It uses the same `.env` settings as the daily run.

Good to know:

- Only one video is made at a time. If the daily run is making one, the batch waits; if a batch video is being made at 9:00, the daily run tries again at the next hourly check.
- A vocabulary list of words (e.g. medical terms) stays as words: one slide per word, with its pinyin, meaning, a phrase and an example sentence. A list of single hanzi works as in the daily run.
- When Gemini is busy ("high demand") or too slow to answer, the batch waits 90 seconds and asks again, up to 5 times.
- If something fails (Gemini, the upload), the item stays in `batch-queue/` and the run stops. Click **Run now (leftovers)** in the flow to carry on. An item whose upload failed is skipped for 3 hours, then picked up again with its finished video. The error shows in n8n's **Executions** list; the log is `batch-done/last-run.log`.
- YouTube's free API quota allows about 6 uploads a day in total, so with the daily video that leaves room for about 5 batch videos a day. Any more fail at the upload and can be sent the next day with **Run now (leftovers)**.
- The deck uses the Noto Sans CJK SC font (set `DECK_FONT` to use another). Every Chinese line on a slide has its pinyin syllable right above each character, traditional characters are left out, and each slide has a small "Learn Chinese with Isabell" at the bottom right (set `DECK_BRAND` to change it, or to empty to leave it out).
- As in the daily run, `video.mp4` is deleted from `batch-done/` a week after upload; the deck stays.

### Lesson pages on your website

Each batch lesson gets a page on your Vercel site (the `language_site` repo), for example
`https://languagelearningwithisabell.vercel.app/lessons/chinese-for-doctors/nervous-system`:
the slides to click through, the YouTube video, the word list and the deck to download.
The middle part is the **Course** you type in the batch form (`general` when empty) and the last part is the **Short name**
(the upload time when there is none). If that name is already used in the course, the upload time is added.
`/lessons` lists the courses and each course page lists its lessons.

The flow adds one commit to the site repo through GitHub's API (slides as JPEG pictures, about 2 to 3 MB a lesson with the deck)
and Vercel publishes it about a minute later. Nothing else runs on Vercel, so its free Hobby plan is enough.
The video is uploaded as Private, so on the page it only plays once you make it **Public** or **Unlisted** in YouTube Studio.

Setup, once (free):

1. On GitHub: **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
   Repository access: **Only select repositories → language_site**. Permissions: **Contents: Read and write**. Copy the token.
2. Add it to `.env` and restart n8n:

   ```
   SITE_GITHUB_TOKEN=github_pat_...
   SITE_URL=https://languagelearningwithisabell.vercel.app   # optional, this is the default
   SITE_REPO=117Isabell/language_site                         # optional, this is the default
   ```

Without the token the run still works; the email says the page was not published and where the deck is on your laptop.
If the site changes while a page is being added, the flow tries again on top of the new version, up to 5 times.
A page that failed (or a lesson from before this existed) can be published by hand from its `batch-done/` folder:
`python -m video_maker.batch publish batch-done/<item> <YouTube video id>`. Publishing again updates the same page.
To take a lesson down, delete its `content/lessons/<course>/<lesson>.json` and `public/lesson-files/<course>/<lesson>/` in the site repo.

## Start n8n at login

`n8n/n8n.service` is a systemd user service that runs `start.sh` whenever you log in:

```bash
mkdir -p ~/.config/systemd/user && cp n8n/n8n.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now n8n.service
systemctl --user status n8n           # is it running?
journalctl --user -u n8n -n 50        # its log
systemctl --user disable --now n8n    # turn auto-start off
```

If the laptop runs out of memory while making a video, Linux stops the video maker; `OOMPolicy=continue` in the service keeps n8n running, so only that run fails. Making a video needs about 2.5 GB of free memory, so close big apps (Chrome, Cursor) before a batch run, or add swap space once:

```bash
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab   # keep it after a restart
```
