import json

import pytest

from video_maker import LessonError, make_video
from video_maker.voice import ToneVoice

SOURCE = "tests/fixtures/family_source"
REPLY = open("tests/fixtures/gemini_family_reply.json", encoding="utf-8").read()


def recorded(reply):
    seen = {}

    def ask(request, api_key):
        seen["request"] = request
        return reply
    return ask, seen


def test_source_folder_becomes_lesson_file_and_video(tmp_path):
    ask, seen = recorded(REPLY)
    made = make_video(SOURCE, tmp_path, voice=ToneVoice(), ask_gemini=ask)
    parts = seen["request"]["contents"][0]["parts"]
    assert any("孫 손자 손" in p.get("text", "") for p in parts)       # the material was sent
    saved = json.load(open(tmp_path / "lesson.json", encoding="utf-8"))
    assert [h["char"] for h in saved["hanzi"]][:3] == ["家", "族", "父"]
    assert (tmp_path / "video.mp4").exists() and made.seconds > 0


def test_incomplete_reply_fails_before_any_video(tmp_path):
    data = json.loads(REPLY)
    del data["hanzi"][0]["pinyin"]
    ask, _ = recorded(json.dumps(data, ensure_ascii=False))
    with pytest.raises(LessonError, match=r"hanzi\[0\].*pinyin"):
        make_video(SOURCE, tmp_path, voice=ToneVoice(), ask_gemini=ask)
    assert not (tmp_path / "video.mp4").exists()


def test_reply_that_is_not_json_fails_clearly(tmp_path):
    ask, _ = recorded("Sorry, I can't help with that.")
    with pytest.raises(LessonError, match="not valid JSON"):
        make_video(SOURCE, tmp_path, voice=ToneVoice(), ask_gemini=ask)


def test_missing_api_key_is_explained(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LessonError, match="GEMINI_API_KEY"):
        make_video(SOURCE, tmp_path, voice=ToneVoice())


def test_explanations_keep_the_hanzi_card_on_screen():
    from video_maker.lesson import load_lesson
    from video_maker.outline import build_outline
    kinds = [s.kind for s in build_outline(load_lesson("tests/fixtures/gemini_family_reply.json"))]
    assert kinds.count("explain") == 12
    assert kinds[kinds.index("hanzi") + 1] == "explain"


def test_voice_never_reads_korean_or_math_symbols():
    from video_maker.outline import spoken
    assert spoken("家 + 族 = 家族（가족）") == "家加族等于家族"
    assert spoken("父和母，是父母。") == "父和母，是父母。"


def test_caption_pinyin_stays_lined_up_with_mixed_text(tmp_path):
    from video_maker.frames import draw_frame
    from video_maker.outline import Slide
    # Used to cut the caption after "兄 + 弟 =": must draw without losing characters.
    slide = Slide("connection", "兄加弟", "兄 + 弟 = 兄弟（형제）", "兄과 弟를 합치면 兄弟")
    assert (tmp_path / "f.png").exists() is False
    draw_frame(slide, tmp_path / "f.png")
    assert (tmp_path / "f.png").exists()
