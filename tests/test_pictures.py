import io
import json

import pytest
from PIL import Image

from video_maker import pictures
from video_maker.gemini import write_lesson
from video_maker.lesson import load_lesson
from video_maker.pictures import PicturesOff, add_pictures


def _png(color="red"):
    out = io.BytesIO()
    Image.new("RGB", (1024, 1024), color).save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """One drawing, an empty picture cache, and a Cloudflare account."""
    d = tmp_path / "drawings"
    d.mkdir()
    (d / "index.json").write_text(json.dumps({"brain": "the whole brain, side view"}))
    Image.new("RGBA", (300, 200), "pink").save(d / "brain.png")
    monkeypatch.setattr(pictures, "DRAWINGS", str(d))
    monkeypatch.setattr(pictures, "CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")


def _lesson(*entries):
    return {"hanzi": [{"char": "字", "icon": "🧠", **e} for e in entries]}


MEDICAL = {"medical": True, "drawing": "brain", "picture": "a brain"}
STUDY = {"medical": False, "picture": "a girl reading a book"}


def test_medical_words_get_a_drawing_and_others_an_ai_picture(setup):
    asked = []
    lesson = add_pictures(_lesson(MEDICAL, STUDY), ask=lambda p, a, t: asked.append(p) or _png())
    brain, study = lesson["hanzi"]
    assert brain["picture_path"].endswith("brain.png")
    assert Image.open(study["picture_path"]).size == (640, 640)
    assert len(asked) == 1 and "a girl reading a book" in asked[0]
    credits = "\n".join(lesson["credits"])
    assert "Servier Medical Art" in credits and "CC BY 4.0" in credits and "AI-generated" in credits
    assert "OpenMoji" not in credits  # no icon was used


@pytest.mark.parametrize("entry", [
    {"medical": True, "drawing": "no-such-drawing", "picture": "a kidney"},
    {"medical": True, "picture": "a kidney"},
    {"picture": "a kidney"},  # not known to be non-medical
])
def test_ai_never_draws_a_medical_word(setup, entry):
    def never(*_):
        raise AssertionError("AI was asked")
    lesson = add_pictures(_lesson(entry), ask=never)
    assert lesson["hanzi"][0]["picture_path"] is None
    assert len(lesson["credits"]) == 1 and "OpenMoji" in lesson["credits"][0]


def test_the_same_picture_is_only_drawn_once(setup):
    asked = []
    for _ in range(2):
        add_pictures(_lesson(STUDY), ask=lambda p, a, t: asked.append(p) or _png())
    assert len(asked) == 1


def test_when_the_free_limit_is_used_up_the_rest_keep_their_icons(setup):
    asked = []

    def limit(prompt, account, token):
        asked.append(prompt)
        raise PicturesOff("429")
    lesson = add_pictures(_lesson(STUDY, {**STUDY, "picture": "a cat"}), ask=limit)
    assert [h["picture_path"] for h in lesson["hanzi"]] == [None, None]
    assert len(asked) == 1  # no point in asking again


def test_one_bad_picture_does_not_stop_the_others(setup):
    replies = [b"not a picture", _png()]
    lesson = add_pictures(_lesson(STUDY, {**STUDY, "picture": "a cat"}), ask=lambda *_: replies.pop(0))
    assert lesson["hanzi"][0]["picture_path"] is None and lesson["hanzi"][1]["picture_path"]


def test_without_a_cloudflare_account_cards_keep_their_icons(setup, monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN")
    lesson = add_pictures(_lesson(MEDICAL, STUDY))
    assert lesson["hanzi"][0]["picture_path"] and lesson["hanzi"][1]["picture_path"] is None


def test_pictures_are_drawn_on_the_cards(setup, tmp_path):
    from pptx import Presentation
    from video_maker.deck import build_deck
    from video_maker.frames import _card
    from video_maker.outline import build_outline
    lesson = load_lesson("lessons/family.json")
    lesson["hanzi"] = lesson["hanzi"][:1]
    lesson["hanzi"][0].update(MEDICAL)
    add_pictures(lesson)
    build_deck(lesson, tmp_path / "d.pptx")
    title, card = list(Presentation(tmp_path / "d.pptx").slides)[:2]
    assert "Servier Medical Art" in " ".join(s.text_frame.text for s in title.shapes if s.has_text_frame)
    assert len([s for s in card.shapes if s.shape_type == 13]) == 1  # 13 = picture
    for slide in build_outline(lesson)[1:4]:
        pink = [c for c in _card(slide).convert("RGB").getcolors(1 << 24) if c[1] == (255, 192, 203)]
        assert pink, slide.kind


def test_gemini_is_told_which_drawings_exist(setup, tmp_path):
    sent = []

    def ask(request, key):
        sent.append(request)
        return "{}"
    write_lesson("tests/fixtures/family_source", tmp_path / "lesson.json", ask=ask)
    assert "brain: the whole brain, side view" in sent[0]["contents"][0]["parts"][0]["text"]


def test_every_drawing_has_a_file_and_a_description():
    names = pictures.drawings()
    assert names
    for name, shows in names.items():
        assert pictures.drawing_path(name) and shows
