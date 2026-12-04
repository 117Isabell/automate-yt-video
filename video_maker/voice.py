"""Voices: MeloTTS (real, local, free) and a tone stand-in for tests."""
import subprocess


class MeloVoice:
    """Mandarin MeloTTS on CPU. Loads the model once."""

    def __init__(self, speed=0.9):
        from melo.api import TTS
        self._tts = TTS(language="ZH", device="cpu")
        self._speaker = self._tts.hps.data.spk2id["ZH"]
        self._speed = speed

    def say(self, text, wav_path):
        self._tts.tts_to_file(text, self._speaker, wav_path, speed=self._speed)


class ToneVoice:
    """Stand-in for tests: a short beep whose length grows with the text."""

    def say(self, text, wav_path):
        seconds = 0.5 + 0.15 * len(text)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=f=440:d={seconds:.2f}",
                        "-ar", "44100", "-ac", "1", wav_path], check=True)
