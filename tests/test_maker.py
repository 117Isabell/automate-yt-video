import json
import subprocess

import pytest

from video_maker import LessonError, make_video
from video_maker.voice import ToneVoice

LESSON = "lessons/family.json"


def _probe(path, entries, stream=None):
    args = ["ffprobe", "-v", "error"]
    if stream:
        args += ["-select_streams", stream]
    args += ["-show_entries", entries, "-of", "csv=p=0", path]
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()


def test_family_lesson_makes_widescreen_video_matching_voice(tmp_path):
    made = make_video(LESSON, tmp_path, voice=ToneVoice())
    assert _probe(made.video, "stream=width,height", "v:0") == "1920,1080"
    length = float(_probe(made.video, "format=duration"))
    assert abs(length - made.seconds) < 1.0
    assert (tmp_path / "title.txt").read_text(encoding="utf-8") == made.title
    assert "OpenMoji" in (tmp_path / "description.txt").read_text(encoding="utf-8")


def test_missing_field_is_reported_clearly(tmp_path):
    data = json.load(open(LESSON, encoding="utf-8"))
    del data["hanzi"][2]["vocab"]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(LessonError, match=r"hanzi\[2\].*vocab"):
        make_video(bad, tmp_path / "out", voice=ToneVoice())
    assert not (tmp_path / "out" / "video.mp4").exists()


def test_captions_use_the_lesson_files_pinyin():
    from video_maker.lesson import load_lesson
    from video_maker.outline import build_outline
    slides = {s.caption_zh: s for s in build_outline(load_lesson(LESSON)) if s.kind in ("hanzi", "vocab")}
    assert slides["子"].caption_pinyin == ["zǐ"]          # pypinyin alone says "zi"
    assert slides["父亲"].caption_pinyin == ["fù", "qīn"]
    assert slides["女儿"].caption_pinyin == ["nǚ", "ér"]


def test_each_vocab_word_gets_its_example_sentence():
    from video_maker.lesson import load_lesson
    from video_maker.outline import build_outline
    kinds = [s.kind for s in build_outline(load_lesson(LESSON))]
    assert kinds.count("example") == 12
    assert kinds[kinds.index("vocab") + 1] == "example"
