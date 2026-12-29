# Zero-cost: slideshow videos with a Gemini free-tier script

This is a learning project with a hard rule of paying for nothing. NotebookLM has no free API (Enterprise only), and Veo video generation is paid through the Gemini API, so a **Video** is a slideshow of the creator's pictures with a local, free AI voice (MeloTTS, which speaks Chinese and Korean) reading a **Script** written by Gemini's free tier, assembled locally with ffmpeg.

## Considered Options

- NotebookLM Video Overviews: no free API; unofficial browser-automation wrappers break and risk the account.
- Veo via the Gemini API: produces real footage but costs money per second of video.

## Prototype verdict (2026-12-04)

Sample videos from the `prototype/voice-slideshow` branch confirmed the MeloTTS Chinese voice is good enough to post. The creator picked the plain crossfade style (style A) over slow zoom and text-cards-only, and asked for pinyin above the hanzi captions.

## Pictures for text-only lessons (2026-12-04)

_Replaced by [ADR 6](0006-pictures-on-cards.md) on 2026-12-29._

When the source material has no photos, cards get a free OpenMoji icon (credit line in the video description) instead of AI-generated images: Gemini's image API is not reliably free and local image models are too slow on the creator's laptop.
