"""python -m video_maker (LESSON.json | SOURCE_FOLDER) OUT_DIR [--fake-voice]"""
import argparse

from . import make_video


def main():
    p = argparse.ArgumentParser(prog="python -m video_maker", description="Make a lesson video from a lesson file.")
    p.add_argument("source", help="a lesson JSON file, or a Source material folder (screenshot, PDF, text) for Gemini")
    p.add_argument("out_dir", help="folder for video.mp4, title.txt and description.txt")
    p.add_argument("--fake-voice", action="store_true", help="use beeps instead of MeloTTS (quick preview)")
    a = p.parse_args()
    voice = None
    if a.fake_voice:
        from .voice import ToneVoice
        voice = ToneVoice()
    made = make_video(a.source, a.out_dir, voice=voice)
    print(f"Made {made.video} ({made.seconds:.0f} s)")


if __name__ == "__main__":
    main()
