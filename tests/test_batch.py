import shutil
import subprocess
from datetime import datetime

import pytest
from pptx import Presentation

from video_maker import LessonError
from video_maker.batch import _patient, archive, make_video, next_deck
from video_maker.deck import pinyin_line, plan_deck
from video_maker.lesson import load_lesson
from video_maker.voice import ToneVoice

REPLY = open("tests/fixtures/gemini_family_reply.json", encoding="utf-8").read()
NOW = datetime(2026, 12, 14, 13, 0)
needs_libreoffice = pytest.mark.skipif(not (shutil.which("soffice") and shutil.which("pdftoppm")),
                                       reason="needs LibreOffice and pdftoppm")


def _queue(tmp_path, *names):
    q = tmp_path / "batch-queue"
    for n in names:
        shutil.copytree("tests/fixtures/family_source", q / n)
    return q


def _gemini(req, key):
    return REPLY


def test_pinyin_line_has_tone_marks_and_keeps_punctuation():
    assert pinyin_line("我爱我的家人。") == "wǒ ài wǒ de jiā rén."


def test_one_slide_per_hanzi_with_its_example_spoken_on_it():
    plan = plan_deck(load_lesson("lessons/family.json"))
    kinds = [s.kind for s in plan]
    assert kinds[0] == "title" and kinds[-2:] == ["review", "outro"]
    assert kinds.count("hanzi") == 12
    first = plan[1]
    assert [l.kind for l in first.lines] == ["hanzi", "vocab", "example"]
    assert first.lines[2].caption_zh == "我爱我的家人。"


def test_empty_batch_queue_does_nothing(tmp_path):
    assert next_deck(tmp_path / "batch-queue", NOW) == {"status": "empty"}


def test_deck_has_a_slide_per_card_with_pinyin(tmp_path):
    q = _queue(tmp_path, "2026-12-14_120000-01_family")
    made = next_deck(q, NOW, ask_gemini=_gemini)
    assert made["status"] == "deck" and made["deck"].endswith("2026-12-14_120000-01_family.pptx")
    prs = Presentation(made["deck"])
    plan = plan_deck(load_lesson(q / "2026-12-14_120000-01_family" / "_out" / "lesson.json"))
    assert len(prs.slides) == len(plan)
    text = " ".join(sh.text_frame.text for sh in prs.slides[1].shapes if sh.has_text_frame)
    assert "家" in text and "jiā" in text and "爱" in text and "ài" in text
    assert "繁" not in text  # no traditional characters on the slides
    assert "Learn Chinese with Isabell" in text


def test_each_pinyin_syllable_sits_right_above_its_character(tmp_path):
    from video_maker.deck import build_deck
    lesson = load_lesson("lessons/family.json")
    build_deck(lesson, tmp_path / "d.pptx")
    boxes = [(sh.text_frame.text, sh) for sh in Presentation(tmp_path / "d.pptx").slides[1].shapes
             if sh.has_text_frame]
    hanzi = next(sh for t, sh in boxes if t == "爱")  # from the example sentence 我爱我的家人。
    py = next(sh for t, sh in boxes if t == "ài")
    assert py.left + py.width // 2 == hanzi.left + hanzi.width // 2
    assert py.top < hanzi.top


def test_a_claimed_item_is_skipped_by_a_second_run(tmp_path):
    q = _queue(tmp_path, "2026-12-14_120000-01_a", "2026-12-14_120000-02_b")
    first = next_deck(q, NOW, ask_gemini=_gemini)
    second = next_deck(q, NOW, ask_gemini=_gemini)
    assert first["item"].endswith("01_a") and second["item"].endswith("02_b")
    assert next_deck(q, NOW, ask_gemini=_gemini) == {"status": "empty"}


def test_a_failed_lesson_leaves_the_item_ready_to_try_again(tmp_path):
    q = _queue(tmp_path, "2026-12-14_120000_a")
    with pytest.raises(LessonError):
        next_deck(q, NOW, ask_gemini=lambda req, key: "not json")
    assert next_deck(q, NOW, ask_gemini=_gemini)["status"] == "deck"


@needs_libreoffice
def test_video_is_made_from_the_deck_then_archived(tmp_path):
    q = _queue(tmp_path, "2026-12-14_120000_a")
    deck = next_deck(q, NOW, ask_gemini=_gemini)
    made = make_video(deck["item"], tmp_path / "done", NOW, voice=ToneVoice())
    assert made["status"] == "made" and "OpenMoji" in made["description"]
    size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height", "-of", "csv=p=0", made["video"]],
                          check=True, capture_output=True, text=True).stdout.strip()
    assert size == "1920,1080"
    done = archive(made["item"], tmp_path / "batch-done", NOW)
    assert done["status"] == "archived" and not (q / "2026-12-14_120000_a").exists()
    assert done["deck"].endswith("batch-done/2026-12-14_120000_a/_out/2026-12-14_120000_a.pptx")
    assert (tmp_path / "batch-done" / "2026-12-14_120000_a" / "_out" / "video.mp4").exists()
    assert not (tmp_path / "batch-done" / "2026-12-14_120000_a" / "_claimed.txt").exists()


def test_a_busy_gemini_is_asked_again_after_a_wait():
    calls, waits = [], []

    def busy_twice(req, key):
        calls.append(1)
        if len(calls) < 3:
            raise LessonError("Gemini did not answer: gemini-3.5-flash: 503 high demand | gemini-flash-latest: 503 x")
        return REPLY

    assert _patient(busy_twice, tries=5, wait=7, sleep=waits.append)({}, "k") == REPLY
    assert len(calls) == 3 and waits == [7, 7]


def test_other_gemini_errors_and_the_last_busy_try_are_not_retried():
    waits = []

    def bad_key(req, key):
        raise LessonError("Gemini did not answer: gemini-3.5-flash: 400 API key not valid")

    with pytest.raises(LessonError, match="400"):
        _patient(bad_key, tries=5, wait=7, sleep=waits.append)({}, "k")
    assert waits == []

    def always_busy(req, key):
        raise LessonError("Gemini did not answer: gemini-3.5-flash: 503 busy")

    with pytest.raises(LessonError, match="503"):
        _patient(always_busy, tries=3, wait=7, sleep=waits.append)({}, "k")
    assert waits == [7, 7]


def test_a_gemini_timeout_is_asked_again():
    calls, waits = [], []

    def slow_once(req, key):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError("The read operation timed out")
        return REPLY

    assert _patient(slow_once, tries=5, wait=7, sleep=waits.append)({}, "k") == REPLY
    assert waits == [7]


def test_a_word_list_gets_one_slide_per_word(tmp_path):
    lesson = load_lesson("tests/fixtures/medical_words_lesson.json", words=True)
    plan = plan_deck(lesson)
    assert [s.kind for s in plan].count("hanzi") == 24
    first = plan[1].lines[0]
    assert first.caption_zh == "脊髓" and first.caption_pinyin == ["jǐ", "suǐ"]
    assert [s.kind for s in plan].count("review") == 2  # 12 words per review slide
    from video_maker.deck import build_deck
    prs = Presentation(build_deck(lesson, tmp_path / "w.pptx") and tmp_path / "w.pptx")
    assert len(prs.slides) == len(plan)


def test_the_daily_run_still_wants_single_hanzi():
    with pytest.raises(LessonError, match="single hanzi"):
        load_lesson("tests/fixtures/medical_words_lesson.json")


def test_long_words_on_the_review_slide_stay_readable(tmp_path):
    from video_maker.deck import build_deck
    lesson = load_lesson("tests/fixtures/medical_words_lesson.json", words=True)
    build_deck(lesson, tmp_path / "w.pptx")
    review = [s for s in Presentation(tmp_path / "w.pptx").slides][-2]  # second review slide, before the outro
    sizes = {p.runs[0].text: p.runs[0].font.size.pt for sh in review.shapes if sh.has_text_frame
             for p in sh.text_frame.paragraphs[:1] if p.runs}
    assert sizes["腰蛛网膜下腔穿刺"] >= 24
