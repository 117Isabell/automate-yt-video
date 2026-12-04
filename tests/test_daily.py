import json
import shutil

import pytest

from video_maker import LessonError
from video_maker.daily import archive, make_next
from video_maker.voice import ToneVoice

REPLY = open("tests/fixtures/gemini_family_reply.json", encoding="utf-8").read()


def _queue(tmp_path, *names):
    q = tmp_path / "queue"
    for n in names:
        shutil.copytree("tests/fixtures/family_source", q / n)
    return q


def test_empty_queue_does_nothing(tmp_path):
    assert make_next(tmp_path / "queue") == {"status": "empty"}


def test_oldest_item_is_made_then_archived(tmp_path):
    q = _queue(tmp_path, "2026-12-05_090000_b", "2026-12-04_120000_a")
    made = make_next(q, voice=ToneVoice(), ask_gemini=lambda req, key: REPLY)
    assert made["status"] == "made" and made["item"].endswith("2026-12-04_120000_a")
    assert "OpenMoji" in made["description"]
    assert made["title"] and (q / "2026-12-04_120000_a" / "_out" / "video.mp4").exists()
    done = archive(made["item"], tmp_path / "done")
    assert not (q / "2026-12-04_120000_a").exists()
    assert (tmp_path / "done" / "2026-12-04_120000_a" / "_out" / "video.mp4").exists()
    assert sorted(p.name for p in q.iterdir()) == ["2026-12-05_090000_b"]
    assert done["status"] == "archived"


def test_failure_leaves_the_item_first_in_the_queue(tmp_path):
    q = _queue(tmp_path, "2026-12-04_120000_a")
    with pytest.raises(LessonError):
        make_next(q, voice=ToneVoice(), ask_gemini=lambda req, key: "not json")
    item = q / "2026-12-04_120000_a"
    assert item.exists() and not (item / "_out").exists()
    assert sorted(p.name for p in item.iterdir()) == ["hanzi.txt"]


def test_a_video_from_an_earlier_failed_day_is_reused(tmp_path):
    q = _queue(tmp_path, "2026-12-04_120000_a")
    make_next(q, voice=ToneVoice(), ask_gemini=lambda req, key: REPLY)
    again = make_next(q, voice=ToneVoice(), ask_gemini=lambda req, key: pytest.fail("Gemini called again"))
    assert again["status"] == "made"
