"""The video maker: lesson file in, finished video + title + description out."""
import os
import shutil
import subprocess
import tempfile
import wave
from dataclasses import dataclass

from .frames import draw_frame
from .lesson import load_lesson
from .outline import build_outline
from .pictures import add_pictures

PAUSE = 0.5   # seconds of quiet after each line
FADE = 0.3    # fade in/out per slide (style A from the prototype)


@dataclass
class MadeVideo:
    video: str
    title: str
    description: str
    seconds: float


def _sh(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _wav_seconds(path):
    with wave.open(path) as w:
        return w.getnframes() / w.getframerate()


def make_video(source, out_dir, voice=None, ask_gemini=None, check=None):
    """Make the lesson video from a lesson file, or from a Source material folder (Gemini writes the
    lesson file first and it is saved as out_dir/lesson.json). `voice` defaults to MeloTTS and
    `ask_gemini` to the real Gemini call; tests pass stand-ins. `check(lesson)` runs before anything
    is rendered and may raise to stop (the Daily run uses it to skip a lesson that is already done)."""
    if os.path.isdir(source):
        from .gemini import ask_gemini as real_ask, patient, write_lesson
        source = write_lesson(source, os.path.join(out_dir, "lesson.json"), ask=ask_gemini or patient(real_ask))
    lesson = load_lesson(source)  # a bad lesson stops here, before anything is rendered
    if check:
        check(lesson)
    add_pictures(lesson)
    if voice is None:
        from .voice import MeloVoice
        voice = MeloVoice()
    os.makedirs(out_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="video_maker_")
    try:
        clips, audios, total = [], [], 0.0
        for i, slide in enumerate(build_outline(lesson)):
            wav = os.path.join(work, f"{i:03}.wav")
            voice.say(slide.speech, wav)
            dur = round(_wav_seconds(wav) + PAUSE, 2)
            total += dur
            padded = os.path.join(work, f"{i:03}_pad.wav")
            _sh("ffmpeg", "-y", "-i", wav, "-af", f"apad=whole_dur={dur}", "-ar", "44100", "-ac", "1", padded)
            frame = draw_frame(slide, os.path.join(work, f"{i:03}.png"))
            clip = os.path.join(work, f"{i:03}.mp4")
            _sh("ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-t", str(dur), "-i", frame,
                "-vf", f"fade=t=in:d={FADE},fade=t=out:st={max(dur - FADE, 0)}:d={FADE}",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", clip)
            clips.append(clip)
            audios.append(padded)
        vlist, alist = os.path.join(work, "v.txt"), os.path.join(work, "a.txt")
        with open(vlist, "w") as f:
            f.writelines(f"file '{c}'\n" for c in clips)
        with open(alist, "w") as f:
            f.writelines(f"file '{a}'\n" for a in audios)
        video = os.path.join(out_dir, "video.mp4")
        _sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", vlist, "-f", "concat", "-safe", "0", "-i", alist,
            "-c:v", "copy", "-c:a", "aac", "-shortest", video)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    description = "\n\n".join([lesson["description"], "\n".join(lesson["credits"])]).strip()
    with open(os.path.join(out_dir, "title.txt"), "w", encoding="utf-8") as f:
        f.write(lesson["title"])
    with open(os.path.join(out_dir, "description.txt"), "w", encoding="utf-8") as f:
        f.write(description)
    return MadeVideo(video=video, title=lesson["title"], description=description, seconds=round(total, 2))
