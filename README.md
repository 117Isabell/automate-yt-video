# automate-yt-video

**Drop a screenshot of a Chinese word list into a form. A few minutes later there is a narrated lesson video on YouTube, a slide deck, a lesson page on my website, and an email with the links. It all runs on my laptop and costs nothing.**

I teach Chinese to Korean-speaking students. Making each lesson video by hand took too long, so I stopped publishing regularly. This project automates the whole path from lesson material to a published lesson, under one hard rule: no paid services.

[![Slides from a generated lesson: title, a hanzi card with pinyin above every character, and the connections slide](docs/images/deck-slides.png)](https://languagelearningwithisabell.vercel.app/lessons/chinese-for-doctors/nervous-system)

**See it live:** [a generated lesson page](https://languagelearningwithisabell.vercel.app/lessons/chinese-for-doctors/nervous-system) (slides, video, word list, deck download) on [my website](https://languagelearningwithisabell.vercel.app) ([site repo](https://github.com/117Isabell/language_site)).

## How it works

```mermaid
flowchart LR
    A["📷 Screenshot, PDF<br/>or photos"] -->|upload form| B["n8n on my laptop<br/>(Node, no Docker)"]
    B --> C["Gemini free tier<br/>writes the lesson JSON"]
    C --> D["PowerPoint deck<br/>python-pptx"]
    D --> E["Narrated video<br/>LibreOffice slides + MeloTTS voice<br/>+ ffmpeg"]
    E --> F["YouTube<br/>(Private upload)"]
    F --> G["Lesson page<br/>commit via GitHub API<br/>→ Vercel rebuild"]
    G --> H["📧 Gmail:<br/>video, review and page links"]
```

1. **Upload.** An n8n form saves each file into a queue folder on disk.
2. **Write the lesson.** Gemini's free tier reads the image and returns a structured lesson: each hanzi with pinyin, its Korean meaning and sound, an icon, a vocab word and an example sentence, plus how the characters connect.
3. **Make the deck.** python-pptx draws a slide per character, with pinyin placed right above every character (ruby style) and a picture for each word: a [Servier Medical Art](https://smart.servier.com/) drawing for medical words, an AI picture for the rest, and a free OpenMoji icon as backup.
4. **Make the video.** LibreOffice turns the deck into pictures, MeloTTS reads each line in a local Mandarin voice, and ffmpeg stitches slides, voice and captions together.
5. **Publish.** n8n uploads the video to YouTube as Private, the flow commits the slides and lesson data to the website repo through GitHub's API, and Vercel rebuilds the page about a minute later.
6. **Tell me.** One email with the video, the YouTube Studio review link and the lesson page.

There are two flows. The **daily run** makes one video every weekday from 9:00 Budapest time, catches up later in the day if the laptop was asleep, and never makes two in a day. The **batch run** does the whole list right away.

## Tech stack

| Part | Tool | Why |
| --- | --- | --- |
| Orchestration | [n8n](https://n8n.io), self-hosted with Node | Free, visual, schedules and forms built in |
| Lesson writing | Gemini API (free tier), with model fallback and retry | Reads screenshots; no cost |
| Voice | [MeloTTS](https://github.com/myshell-ai/MeloTTS), CPU only | Natural Mandarin, runs locally, no limits |
| Pinyin | pypinyin | Tone-marked pinyin for every line, generated locally |
| Slides and video | python-pptx, LibreOffice, Pillow, ffmpeg | The deck and the video look the same |
| Website | Next.js on Vercel (Hobby plan) | Lesson pages are data files, not code |
| Upload and email | YouTube Data API, Gmail API (OAuth) | Free quotas |
| Tests | pytest (about 40 tests; voice replaced by a beep) | Fast, no network or models needed |

## What I'd talk about

- **Designing around "zero cost".** NotebookLM has no free API and Veo is paid, so I prototyped a slideshow-with-a-local-voice approach first and checked it was good enough to post before building anything.
- **Making a laptop reliable as a server.** Catch-up runs, a file lock so only one video is made at a time, a claim file so a day is never published twice, retry on Gemini's 503 and 429 errors, and logs that surface the real error in n8n.
- **Two repos, one pipeline.** The video flow publishes to the website by committing data through GitHub's API with a fine-grained token limited to one repo.
- **Working like a team of one.** Every change starts as a GitHub issue, gets its own branch and a pull request that closes the issue, and is tracked on a project board. Decisions are written down as [ADRs](docs/adr/), and words have one meaning in the [glossary](GLOSSARY.md).

Read the problems I hit and what I learned in **[Decisions and lessons](docs/decisions-and-lessons.md)**.

## Run it

You need Linux, Python 3.10 or 3.11, Node 24, ffmpeg, LibreOffice Impress and a CJK font.

```bash
python3.10 -m venv .venv && . .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1 torchaudio==2.5.1
pip install -r requirements.txt && python -m unidic download

python -m pytest                                                  # tests, no network needed
python -m video_maker lessons/family.json out/preview --fake-voice   # a quick video from the sample lesson
```

The full setup (Gemini key, n8n flows, Google OAuth, the website token, auto-start at login) is in **[docs/setup.md](docs/setup.md)**.

## Repo map

| Path | What's there |
| --- | --- |
| `video_maker/` | The Python package: Gemini lesson writer, deck, frames, voice, video, daily and batch commands, website publisher |
| `n8n/` | The n8n flows (upload form, daily run, batch run, failure alert), the start script and a systemd service |
| `tests/` | pytest suite |
| `lessons/` | A sample hand-written lesson file |
| `docs/adr/` | Architecture decision records |
| `docs/decisions-and-lessons.md` | The story behind the decisions, and what went wrong |
| `GLOSSARY.md` | The project's vocabulary |

## How the work is organised

Every change follows the same loop: a GitHub issue describes it, the work happens on a feature branch, the pull request says `Closes #N`, and merging it closes the issue. The issues for both repos sit on one GitHub Project board (To do, In progress, In review, Done). Issue [#1](https://github.com/117Isabell/automate-yt-video/issues/1) holds the original spec with its user stories.
