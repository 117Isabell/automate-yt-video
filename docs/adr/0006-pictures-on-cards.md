# Pictures on cards: Servier drawings for medical words, AI pictures for the rest

Every card used an OpenMoji icon, and in medical lessons most words ended up with the same pink brain. Cards now take their picture from the first of these that works:

1. **Medical words:** a drawing from [Servier Medical Art](https://smart.servier.com/) (CC BY 4.0). A chosen set is kept in `video_maker/drawings/`, and Gemini picks one by name from its `index.json`.
2. **Other words:** a picture from Cloudflare Workers AI's free plan (`flux-2-klein-4b`), drawn from a scene Gemini describes. By the published prices a picture uses about 104 of the 10,000 free neurons a day, so about 95 pictures. The first model tried, `flux-1-schnell`, uses less but wrote nonsense words into some pictures.
3. **Anything else:** the OpenMoji icon, as before.

This replaces the "Pictures for text-only lessons" part of [ADR 1](0001-zero-cost-slideshow-videos.md). It still costs nothing: on Cloudflare's free plan, going over the limit gives an error, not a bill.

## Why it works this way

- **AI never draws a medical word**, because it can get the anatomy wrong and students learn from the picture. An entry only gets an AI picture when Gemini marked it as not medical.
- **The drawings are in the repo** instead of being fetched for each lesson. Servier has no API and its terms don't allow scrapers, but it offers all its image sets as one download. It also means each drawing was looked at before it could be used, and a lesson never depends on their site.
- **A picture problem never stops a Video.** The card keeps its icon.

The video description credits only the sources that video used. The Servier credit is required by its licence.
