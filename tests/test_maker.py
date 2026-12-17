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


def test_long_card_text_fits_inside_the_frame(tmp_path):
    from PIL import Image
    from video_maker.frames import draw_frame
    from video_maker.outline import Slide
    long = "今天学到的汉字大家都掌握了吗？记得经常复习，我们下次见！"
    path = draw_frame(Slide("outro", long, long, "다음에 만나요!"), tmp_path / "f.png")
    img = Image.open(path).convert("RGB")
    bg = img.getpixel((5, 5))
    # Nothing drawn in the outer 100 px on either side: the text was shrunk or wrapped.
    for x in list(range(0, 100)) + list(range(1820, 1920)):
        for y in range(200, 700, 10):
            assert img.getpixel((x, y)) == bg


def test_cards_get_tone_marked_pinyin():
    from video_maker.frames import pinyin_line
    assert pinyin_line("我爱我的家人。") == "wǒ ài wǒ de jiā rén."
    assert pinyin_line("父和母，是父母。") == "fù hé mǔ, shì fù mǔ."
    from video_maker.lesson import load_lesson
    from video_maker.outline import build_outline
    review = [s for s in build_outline(load_lesson(LESSON)) if s.kind == "review"][0]
    assert review.data["pinyin"][review.data["chars"].index("子")] == "zǐ"
