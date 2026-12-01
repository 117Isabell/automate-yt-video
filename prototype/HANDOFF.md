# Handoff: prototype the Chinese voice + slideshow video

## Next session's one question
Does a free, local Chinese AI voice (MeloTTS) over an ffmpeg picture slideshow look and sound good enough to post on YouTube? If not, the video recipe in ADR 0001 needs rethinking.

## Context (read, don't duplicate)
- Repo: https://github.com/117Isabell/automate-yt-video (CLAUDE.md, GLOSSARY.md)
- Decisions: docs/adr/0001-zero-cost-slideshow-videos.md, docs/adr/0002-private-uploads.md
- Hard rule: pay for nothing. Narration is Chinese. Video is widescreen, 1-3 minutes.

## What to build
- A throwaway script under `prototype/` that takes a few pictures plus a short Chinese script and renders ~20-30 s sample videos in 2-3 styles (e.g. plain crossfade, slow zoom "Ken Burns", text cards only with no pictures).
- Use MeloTTS (ZH) for the voice; ffmpeg for the video; burned-in Chinese subtitles optional.
- Commit to a throwaway branch (`prototype/voice-slideshow`), not main.

## Out of scope
n8n, Gemini, YouTube upload, the queue.

## Done when
The creator has watched the samples and said which style (if any) is good enough. Record the verdict back in the planning thread / an issue.

## Suggested skills
- prototype (UI branch: several variations to compare)
