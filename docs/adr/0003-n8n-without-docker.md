# n8n runs directly with Node, not in Docker

The video maker (MeloTTS, ffmpeg, Python) lives on the creator's laptop. Inside Docker, n8n could only reach it through a custom heavy image or an extra local web service, so n8n runs directly with Node on the laptop and calls the video maker as a local command.
