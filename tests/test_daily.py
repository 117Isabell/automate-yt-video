import json
import shutil
from datetime import datetime

import pytest

from video_maker import LessonError
from video_maker.daily import archive, make_next, scheduled_next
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


# Catching up a missed 9:00: n8n asks hourly and at start-up; only the first due ask makes a video that day.
TUE_0830 = datetime(2026, 12, 8, 8, 30)
TUE_1100 = datetime(2026, 12, 8, 11, 0)
SAT_1100 = datetime(2026, 12, 12, 11, 0)


def _fake_maker(monkeypatch, calls):
    def fake(queue_dir, **kw):
        calls.append(queue_dir)
        return {"status": "made", "item": "x"}
    monkeypatch.setattr("video_maker.daily.make_next", fake)


def test_not_due_before_nine_or_at_the_weekend(tmp_path, monkeypatch):
    calls = []
    _fake_maker(monkeypatch, calls)
    q = _queue(tmp_path, "2026-12-04_120000_a")
    assert scheduled_next(q, tmp_path / "done", now=TUE_0830)["reason"] == "before 9:00"
    assert scheduled_next(q, tmp_path / "done", now=SAT_1100)["reason"] == "weekend"
    assert calls == []


def test_a_late_start_makes_the_video_once_that_day(tmp_path, monkeypatch):
    calls = []
    _fake_maker(monkeypatch, calls)
    q, done = _queue(tmp_path, "2026-12-04_120000_a", "2026-12-05_120000_b"), tmp_path / "done"
    assert scheduled_next(q, done, now=TUE_1100)["status"] == "made"
    # the hourly check while the first run is still making or uploading
    assert scheduled_next(q, done, now=datetime(2026, 12, 8, 12, 0))["reason"] == "today's run is still going"
    archive(str(q / "2026-12-04_120000_a"), done, now=datetime(2026, 12, 8, 12, 10))
    assert scheduled_next(q, done, now=datetime(2026, 12, 8, 23, 0))["reason"] == "today's video is already uploaded"
    assert len(calls) == 1
    # the next weekday goes ahead as normal
    assert scheduled_next(q, done, now=datetime(2026, 12, 9, 9, 0))["status"] == "made"


def test_a_failed_run_is_tried_again_at_the_next_check(tmp_path, monkeypatch):
    def broken(queue_dir, **kw):
        raise LessonError("Gemini is down")
    monkeypatch.setattr("video_maker.daily.make_next", broken)
    q, done = _queue(tmp_path, "2026-12-04_120000_a"), tmp_path / "done"
    with pytest.raises(LessonError):
        scheduled_next(q, done, now=TUE_1100)
    calls = []
    _fake_maker(monkeypatch, calls)
    assert scheduled_next(q, done, now=datetime(2026, 12, 8, 12, 0))["status"] == "made"


def test_a_run_that_never_finished_is_retried_after_two_hours(tmp_path, monkeypatch):
    calls = []
    _fake_maker(monkeypatch, calls)
    q, done = _queue(tmp_path, "2026-12-04_120000_a"), tmp_path / "done"
    scheduled_next(q, done, now=TUE_1100)  # e.g. the upload failed, so nothing was archived
    assert scheduled_next(q, done, now=datetime(2026, 12, 8, 13, 0))["status"] == "made"
    assert len(calls) == 2


def test_an_empty_queue_does_not_use_up_the_day(tmp_path, monkeypatch):
    calls = []
    _fake_maker(monkeypatch, calls)
    q, done = tmp_path / "queue", tmp_path / "done"
    assert scheduled_next(q, done, now=TUE_1100) == {"status": "empty"}
    _queue(tmp_path, "2026-12-08_140000_a")  # queued in the afternoon
    assert scheduled_next(q, done, now=datetime(2026, 12, 8, 15, 0))["status"] == "made"


def test_run_now_ignores_the_schedule(tmp_path, monkeypatch):
    calls = []
    _fake_maker(monkeypatch, calls)
    q = _queue(tmp_path, "2026-12-04_120000_a")
    assert scheduled_next(q, tmp_path / "done", now=SAT_1100, any_time=True)["status"] == "made"


def test_a_failed_run_now_after_the_days_upload_does_not_allow_a_second_video(tmp_path, monkeypatch):
    calls = []
    _fake_maker(monkeypatch, calls)
    q, done = _queue(tmp_path, "2026-12-04_120000_a", "2026-12-05_120000_b"), tmp_path / "done"
    scheduled_next(q, done, now=TUE_1100)
    archive(str(q / "2026-12-04_120000_a"), done, now=datetime(2026, 12, 8, 11, 10))

    def broken(queue_dir, **kw):
        raise LessonError("Gemini is down")
    monkeypatch.setattr("video_maker.daily.make_next", broken)
    with pytest.raises(LessonError):
        scheduled_next(q, done, now=datetime(2026, 12, 8, 11, 48), any_time=True)
    assert scheduled_next(q, done, now=datetime(2026, 12, 8, 12, 0))["reason"] == "today's video is already uploaded"


def test_a_run_now_that_is_not_uploaded_does_not_allow_a_second_video(tmp_path, monkeypatch):
    calls = []
    _fake_maker(monkeypatch, calls)
    q, done = _queue(tmp_path, "2026-12-04_120000_a", "2026-12-05_120000_b"), tmp_path / "done"
    scheduled_next(q, done, now=TUE_1100)
    archive(str(q / "2026-12-04_120000_a"), done, now=datetime(2026, 12, 8, 11, 10))
    assert scheduled_next(q, done, now=datetime(2026, 12, 8, 11, 48), any_time=True)["status"] == "made"
    # e.g. the upload of the test video failed, so nothing was archived
    assert scheduled_next(q, done, now=datetime(2026, 12, 8, 14, 0))["reason"] == "today's video is already uploaded"


def test_a_second_run_while_one_is_making_a_video_is_turned_away(tmp_path, monkeypatch):
    # Two Run now clicks a few minutes apart used to clear each other's half-made files.
    q, done = _queue(tmp_path, "2026-12-08_172434"), tmp_path / "done"
    second = []

    def slow_maker(queue_dir, **kw):
        second.append(scheduled_next(q, done, now=TUE_1100, any_time=True))
        return {"status": "made", "item": "x"}
    monkeypatch.setattr("video_maker.daily.make_next", slow_maker)
    assert scheduled_next(q, done, now=TUE_1100, any_time=True)["status"] == "made"
    assert second == [{"status": "busy", "reason": "another run is still making a video"}]


def test_videos_are_deleted_a_week_after_upload_but_the_lesson_stays(tmp_path):
    import os
    done = tmp_path / "done"
    old, new = done / "2026-12-01_a" / "_out", done / "2026-12-08_b" / "_out"
    for out in (old, new):
        out.mkdir(parents=True)
        (out / "video.mp4").write_bytes(b"x")
        (out / "title.txt").write_text("t")
    (old / "uploaded.txt").write_text("2026-12-01T10:00:00\n")
    (new / "uploaded.txt").write_text("2026-12-08T10:00:00\n")
    q = _queue(tmp_path, "2026-12-09_c")
    (q / "2026-12-09_c" / "_out").mkdir()
    (q / "2026-12-09_c" / "_out" / "video.mp4").write_bytes(b"x")
    result = archive(str(q / "2026-12-09_c"), done, now=datetime(2026, 12, 9, 10, 0))
    assert result["videos_removed"] == ["2026-12-01_a"]
    assert not (old / "video.mp4").exists() and (old / "title.txt").exists()
    assert (new / "video.mp4").exists() and (done / "2026-12-09_c" / "_out" / "video.mp4").exists()
    assert (done / "2026-12-09_c" / "_out" / "uploaded.txt").read_text().startswith("2026-12-09T10:00")
    assert os.path.exists(done / "2026-12-09_c" / "hanzi.txt")



def _other_lesson():
    """The family lesson without its last character, so a different set of characters."""
    lesson = json.loads(REPLY)
    lesson["hanzi"].pop()
    return json.dumps(lesson, ensure_ascii=False)


def _done_with(tmp_path, name, reply):
    """A Done archive holding one lesson Gemini wrote from `reply`."""
    earlier = _queue(tmp_path / "earlier", name)
    made = make_next(earlier, voice=ToneVoice(), ask_gemini=lambda req, key: reply)
    archive(made["item"], tmp_path / "done")
    return tmp_path / "done"


def test_a_lesson_already_done_is_skipped_and_the_next_one_is_made(tmp_path):
    # The same textbook picture uploaded twice made the same video on two days (Dec 18 and Dec 21).
    done = _done_with(tmp_path, "2026-12-11_x", REPLY)
    q = _queue(tmp_path, "2026-12-18_a", "2026-12-19_b")
    replies = iter([REPLY, _other_lesson()])
    result = make_next(q, voice=ToneVoice(), ask_gemini=lambda req, key: next(replies), done_dir=done)
    assert result["status"] == "made" and result["item"].endswith("2026-12-19_b")
    assert result["skipped"] == ["2026-12-18_a"]
    skipped = done / "2026-12-18_a" / "_out"
    assert (skipped / "lesson.json").exists() and not (skipped / "video.mp4").exists()
    assert "2026-12-11_x" in (skipped / "skipped.txt").read_text()
    assert sorted(p.name for p in q.iterdir()) == ["2026-12-19_b"]


def test_a_queue_of_only_repeats_ends_empty(tmp_path):
    done = _done_with(tmp_path, "2026-12-11_x", REPLY)
    q = _queue(tmp_path, "2026-12-18_a")
    result = make_next(q, voice=ToneVoice(), ask_gemini=lambda req, key: REPLY, done_dir=done)
    assert result == {"status": "empty", "skipped": ["2026-12-18_a"]}


def test_a_different_lesson_is_made_as_usual(tmp_path):
    done = _done_with(tmp_path, "2026-12-11_x", _other_lesson())
    q = _queue(tmp_path, "2026-12-18_a")
    result = make_next(q, voice=ToneVoice(), ask_gemini=lambda req, key: REPLY, done_dir=done)
    assert result["status"] == "made" and "skipped" not in result
