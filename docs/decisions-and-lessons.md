# Decisions and lessons

The short story of how this project got built, the trade-offs behind it, and the problems I hit along the way. The formal records are in [`docs/adr/`](adr/); this page is the version I'd tell someone.

## The constraint: pay for nothing

This is a learning project, so the rule from day one was zero cost. That rule shaped almost every decision.

| Wanted | Why not | What I did instead |
| --- | --- | --- |
| NotebookLM video overviews | No free API (Enterprise only). Browser-automation wrappers break and put the account at risk. | A slideshow with a voice reading a script. |
| AI-generated video (Veo) | Paid per second of video through the Gemini API. | Same slideshow approach. |
| A cloud voice like ElevenLabs | The free plan is a small monthly allowance, so a weekday channel would run out. | MeloTTS, a free Mandarin voice that runs on my laptop's CPU with no limits. |
| AI-generated pictures | Gemini's image API isn't reliably free, and local image models are too slow on my laptop. | First free OpenMoji icons; now Servier Medical Art drawings for medical words and Cloudflare's free AI pictures for the rest ([ADR 6](adr/0006-pictures-on-cards.md)). |
| Lessons in OneNote | Images count against the small free storage. | Lesson pages on my existing Vercel site (free Hobby plan). |
| Hosted n8n | n8n Cloud costs money. | n8n self-hosted on the laptop. |

**Lesson:** prototype the risky part before building around it. Before writing the real pipeline I made three throwaway sample videos (fades, slow zoom, text only) to check that a free local voice was good enough to post. It was, and the style choice came from watching them, not from guessing.

## Running n8n without Docker

Docker is the usual way to run n8n, but the video maker (Python, MeloTTS, ffmpeg) lives on the laptop. From inside a container n8n could only reach it through a big custom image or an extra local web service. Running n8n directly with Node lets a flow call the video maker as a plain command ([ADR 0003](adr/0003-n8n-without-docker.md)).

Things I learned on the way:

- n8n 2 needs **Node 24**, and hides the *Execute Command* node by default, so `start.sh` turns it on and limits file access to the repo.
- `npx n8n` can sit silently for minutes while downloading, so the start script prefers an installed n8n.
- A systemd user service starts n8n at login, so I never have to remember to.

## A laptop is not a server

A scheduled job on a laptop runs into things a server never sees: the lid is closed at 9:00, two runs start at once, the disk fills up.

- **Missed runs.** The flow checks at 9:00 and then every hour until 23:00, and also when n8n starts. A run only goes ahead if it's a weekday, after 9:00, and nothing was uploaded today, so a late start still gives exactly one video.
- **Two runs at once.** I started two test runs five minutes apart. Each cleared the other's half-made files and ffmpeg failed with exit status 254. A non-blocking file lock now means only one run makes a video at a time; the other says `busy` and stops quietly.
- **Hidden errors.** n8n's error box showed only the start of stderr, which was warnings and progress bars. The commands now write a log file and print its last 30 lines on failure, so the real traceback is visible.
- **Upload, then archive, then email.** If the email went first and failed, the next hourly check would upload the same video again. The order matters.
- **Disk space.** Videos are about 10 MB each, so each one is deleted a week after upload. YouTube has the copy.

**Lesson:** idempotency and locking aren't just for distributed systems. Any job that can be retried or started twice needs them.

## Google's free APIs have sharp edges

- **Uploads are Private until audited.** YouTube locks uploads from an unaudited API project to Private. Rather than wait for the audit, I made Private the design: every video lands as Private and I make it Public after a look, which doubles as a review step ([ADR 0002](adr/0002-private-uploads.md)).
- **Sign-ins that expire every 7 days.** While the OAuth consent screen is in *Testing* mode, Google's refresh tokens expire after 7 days, so YouTube and Gmail silently stop working a week later. Switching the app to *In production* fixes it for personal use without a review; the cost is an "unverified app" warning when signing in.
- **The upload quota.** The free YouTube quota allows about 6 uploads a day, so the batch run leaves room for the daily video and anything over the limit is retried the next day.
- **Gemini is busy sometimes.** The free tier answers `503 high demand` or `429` at peak times, and models get retired or renamed. The lesson writer tries a list of models and waits 90 seconds between retries, up to 5 times.
- **Read the source when the docs are thin.** The review link in my first email was `studio.youtube.com/video//edit`. n8n's YouTube node returns the new video's id as `uploadId`, not `id`, which I only found by reading the node's source code.

## Prompting for structured output

Gemini returns the lesson as JSON that the rest of the pipeline trusts, so the prompt has to be specific.

- A 24-word medical vocabulary sheet came back as 40 single characters. The batch prompt now says to keep a word list as words, one entry per word.
- Gemini picked look-alike icons, such as bamboo for 脑干 ("brain stem"). The prompt now asks for icons that picture the meaning, with plain fallbacks for medical terms.
- Every generated lesson is saved as a file, so I can fix it by hand and re-run from it without asking Gemini again.

## Two repos, one pipeline

The lesson pages live on my existing Next.js site ([language_site](https://github.com/117Isabell/language_site)). The video flow publishes a page by committing **data, not code**: a JSON file and the slide pictures, in one commit through GitHub's API. The site has one page template that reads them, and Vercel rebuilds on every push ([ADR 0005](adr/0005-lesson-pages-on-the-website.md)).

- No clone of the site is needed on the laptop, and nothing new runs on Vercel.
- The only new secret is a **fine-grained token** that can write to that one repo and nothing else.
- Slides are pictures of the deck (the same rendering the video uses) rather than an embedded PowerPoint viewer, which would need a public file link and a third-party service.
- Publishing happens after the YouTube upload and never fails the run, because the video is already out. A problem is reported in the email and can be retried by hand.

## Keeping the site deployable

- **Vercel dropped Node 20.** Deploys suddenly stopped because the project was set to a Node version Vercel no longer accepts. Setting `engines.node` to `24.x` in `package.json` fixed it from the repo, which takes precedence over the dashboard setting and is visible in code review.

## The exposed `.env`

While adding the lesson pages I found that the site's `.env`, holding the contact form's email login and password, had been committed to the public repo long before.

- I stopped tracking it and added it to `.gitignore`, but that alone isn't enough: the password is still in git history, and anyone could have copied it already.
- **The real fix is rotating the password** and putting the new one only in Vercel's environment variables.
- Since then every secret lives in a git-ignored `.env` on the laptop or in the host's settings, and the setup steps tell you never to paste a key into a chat or a commit.

**Lesson:** once a secret is pushed to a public repo, treat it as leaked. Removing the file is cleanup; rotating the secret is the fix.

## Small things that made a big difference

- **Pinyin that lines up.** Each character is drawn in its own box with its pinyin syllable centred above it, measured with the CJK font, so the pinyin can't drift along a long line.
- **Pinned dependencies.** MeloTTS crashes with newer torch and torchaudio, so both are pinned to 2.5.1, with a comment saying why.
- **Tests without the slow parts.** The voice is replaced by a beep and Gemini by a fixed lesson file, so the suite runs in seconds without models or the network.
- **One word, one meaning.** [`GLOSSARY.md`](../GLOSSARY.md) defines terms like *Queue*, *Batch run* and *Lesson page*, so issues, code and docs use the same words.

## How the work is organised

Every change starts as a GitHub issue, gets its own feature branch, and ends with a pull request that says `Closes #N`, so merging it closes the issue. The issues for both repos sit on one GitHub Project board. Older changes from before this workflow have backfilled issues that link to their pull requests, so the board shows the whole history.
