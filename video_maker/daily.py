"""The Daily run, as two small commands n8n calls in order:

    python -m video_maker.daily make-next [--any-time]  # oldest Queue item -> its Video (inside the item, in _out/)
    python -m video_maker.daily archive ITEM            # move the item, with its Video, to the Done archive

n8n uploads the Video between the two, so an item only leaves the Queue once it is uploaded.
Each command prints one JSON line for n8n. A failure exits non-zero and leaves the item first in the Queue.

n8n asks for a run at 9:00, every hour after that until 23:00, and whenever n8n starts, so a 9:00 missed
because the laptop was off is caught up later the same day. make-next only goes ahead when a run is due:
a weekday, 9:00 or later, and no Video uploaded yet today. `--any-time` (the Run now button) skips that check.

A queued lesson whose characters are the same as a lesson already in the Done archive (the same picture
uploaded twice) is not made again: it goes to the Done archive marked skipped, and the next item is made instead.
"""
import fcntl
import json
import os
import shutil
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta

from .maker import make_video

OUT = "_out"
STATE = ".daily-run.json"  # in the Done archive: which day's run started or finished
MAKING_LOCK = ".making.lock"  # held while a Video is being made
UPLOADED = "uploaded.txt"  # in _out/ of a Done item: when its Video was uploaded
SKIPPED = "skipped.txt"  # in _out/ of a Done item that repeated an earlier lesson: which one
KEEP_VIDEOS = timedelta(days=7)  # then the video.mp4 is deleted to save disk space
START_HOUR = 9
STALE_AFTER = timedelta(hours=2)  # a run that started this long ago and never finished is treated as crashed


def _dirs():
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return (os.environ.get("QUEUE_DIR", os.path.join(repo, "queue")),
            os.environ.get("DONE_DIR", os.path.join(repo, "done")))


def oldest_item(queue_dir):
    if not os.path.isdir(queue_dir):
        return None
    items = sorted(d for d in os.listdir(queue_dir)
                   if not d.startswith(".") and os.path.isdir(os.path.join(queue_dir, d)))
    return os.path.join(queue_dir, items[0]) if items else None


@contextmanager
def _locked(done_dir):
    """Only one run at a time decides whether today's run is due (n8n start and the hourly check can coincide)."""
    os.makedirs(done_dir, exist_ok=True)
    with open(os.path.join(done_dir, STATE + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _read_state(done_dir):
    try:
        with open(os.path.join(done_dir, STATE), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}


def _write_state(done_dir, state):
    path = os.path.join(done_dir, STATE)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(path + ".tmp", path)


def not_due(done_dir, now):
    """Why no run should start now, or None when one should."""
    if now.weekday() >= 5:
        return "weekend"
    if now.hour < START_HOUR:
        return "before 9:00"
    state = _read_state(done_dir)
    if state.get("date") == now.date().isoformat():
        if state.get("uploaded"):
            return "today's video is already uploaded"
        if now - datetime.fromisoformat(state["started"]) < STALE_AFTER:
            return "today's run is still going"
    return None


def scheduled_next(queue_dir, done_dir, now=None, any_time=False, **maker_args):
    """make_next, but only when a run is due; the day is claimed first so overlapping runs can't make two.

    Whatever started it (the schedule, n8n starting, or Run now), only one run makes a Video at a time:
    a second run that starts meanwhile returns "busy" instead of clearing the first one's half-made files.
    """
    now = now or datetime.now()
    os.makedirs(done_dir, exist_ok=True)
    with open(os.path.join(done_dir, MAKING_LOCK), "w") as making:
        try:
            fcntl.flock(making, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "busy", "reason": "another run is still making a video"}
        with _locked(done_dir):
            reason = None if any_time else not_due(done_dir, now)
            if reason:
                return {"status": "not-due", "reason": reason}
            if oldest_item(queue_dir) is None:  # nothing claimed, so something queued later today still goes out
                return {"status": "empty"}
            uploaded_today = _uploaded_today(done_dir, now)
            if not uploaded_today:  # a Run now on a day that already has its Video must not erase that mark
                _write_state(done_dir, {"date": now.date().isoformat(), "started": now.isoformat(timespec="seconds")})
        try:
            return make_next(queue_dir, done_dir=done_dir, **maker_args)
        except BaseException:
            with _locked(done_dir):
                if not uploaded_today:
                    _write_state(done_dir, {})  # let the next hourly check try again
            raise


def _uploaded_today(done_dir, now):
    state = _read_state(done_dir)
    return state.get("date") == now.date().isoformat() and bool(state.get("uploaded"))


class RepeatedLesson(Exception):
    def __init__(self, earlier):
        super().__init__(f"same characters as {earlier}")
        self.earlier = earlier


def _chars(lesson):
    return frozenset(h["char"] for h in lesson["hanzi"])


def done_lessons(done_dir):
    """{set of characters: Done item name} for every lesson in the Done archive."""
    found = {}
    for name in sorted(os.listdir(done_dir)) if done_dir and os.path.isdir(done_dir) else []:
        try:
            with open(os.path.join(done_dir, name, OUT, "lesson.json"), encoding="utf-8") as f:
                lesson = json.load(f)
            found.setdefault(frozenset(h["char"] for h in lesson["hanzi"]), name)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return found


def make_next(queue_dir, voice=None, ask_gemini=None, done_dir=None):
    """Make the oldest queued item's Video. Items that repeat a Done lesson are skipped (moved to Done)."""
    skipped = []
    while True:
        result = _make_item(queue_dir, done_dir, voice, ask_gemini)
        if result["status"] != "repeat":
            if skipped:
                result["skipped"] = skipped
            return result
        skipped.append(result["item"])


def _make_item(queue_dir, done_dir, voice, ask_gemini):
    item = oldest_item(queue_dir)
    if item is None:
        return {"status": "empty"}
    out = os.path.join(item, OUT)
    video = os.path.join(out, "video.mp4")
    if not os.path.exists(video):  # a video made on an earlier day whose upload failed is reused
        partial = out + ".partial"
        shutil.rmtree(partial, ignore_errors=True)
        source = os.path.join(item, "_source_view")  # the maker reads only the creator's files
        shutil.rmtree(source, ignore_errors=True)
        os.makedirs(source)
        for name in os.listdir(item):
            if not name.startswith("_") and os.path.isfile(os.path.join(item, name)):
                os.link(os.path.join(item, name), os.path.join(source, name))
        done = done_lessons(done_dir)

        def not_done_before(lesson):
            if _chars(lesson) in done:
                raise RepeatedLesson(done[_chars(lesson)])
        try:
            make_video(source, partial, voice=voice, ask_gemini=ask_gemini, check=not_done_before)
        except RepeatedLesson as repeat:
            return _skip(item, partial, done_dir, repeat.earlier)
        finally:
            shutil.rmtree(source, ignore_errors=True)
        os.replace(partial, out)
    with open(os.path.join(out, "title.txt"), encoding="utf-8") as f:
        title = f.read()
    with open(os.path.join(out, "description.txt"), encoding="utf-8") as f:
        description = f.read()
    return {"status": "made", "item": item, "video": video, "title": title[:100], "description": description[:5000]}


def _skip(item, partial, done_dir, earlier):
    """Move a repeated lesson to the Done archive, with its lesson file and a note naming the earlier one."""
    out = os.path.join(item, OUT)
    shutil.rmtree(out, ignore_errors=True)
    os.replace(partial, out)
    with open(os.path.join(out, SKIPPED), "w", encoding="utf-8") as f:
        f.write(f"same characters as {earlier}, so no video was made\n")
    target = os.path.join(done_dir, os.path.basename(item.rstrip("/")))
    if os.path.exists(target):
        raise FileExistsError(f"{target} already exists")
    shutil.move(item, target)
    return {"status": "repeat", "item": os.path.basename(target), "same_as": earlier}


def archive(item, done_dir, now=None):
    """Called once the Video is uploaded. Marks the day's run as finished, so no second Video goes out that day."""
    now = now or datetime.now()
    os.makedirs(done_dir, exist_ok=True)
    with _locked(done_dir):
        _write_state(done_dir, {"date": now.date().isoformat(), "uploaded": True})
    target = os.path.join(done_dir, os.path.basename(item.rstrip("/")))
    if os.path.exists(target):
        raise FileExistsError(f"{target} already exists")
    shutil.move(item, target)
    if os.path.isdir(os.path.join(target, OUT)):
        with open(os.path.join(target, OUT, UPLOADED), "w", encoding="utf-8") as f:
            f.write(now.isoformat(timespec="seconds") + "\n")
    removed = prune_videos(done_dir, now)
    return {"status": "archived", "done": target, "videos_removed": removed}


def prune_videos(done_dir, now=None, keep=KEEP_VIDEOS):
    """Delete the video.mp4 of lessons uploaded more than `keep` ago; YouTube has them, and they are big.

    The screenshots, lesson file, title and description stay in the Done archive.
    """
    now = now or datetime.now()
    removed = []
    for name in sorted(os.listdir(done_dir)) if os.path.isdir(done_dir) else []:
        out = os.path.join(done_dir, name, OUT)
        video, stamp = os.path.join(out, "video.mp4"), os.path.join(out, UPLOADED)
        if not os.path.isfile(video):
            continue
        try:
            with open(stamp, encoding="utf-8") as f:
                uploaded = datetime.fromisoformat(f.read().strip())
        except (FileNotFoundError, ValueError):  # archived before this existed: go by when the video was made
            uploaded = datetime.fromtimestamp(os.path.getmtime(video))
        if now - uploaded > keep:
            os.remove(video)
            removed.append(name)
    return removed


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    queue_dir, done_dir = _dirs()
    if argv[:1] == ["make-next"] and argv[1:] in ([], ["--any-time"]):
        result = scheduled_next(queue_dir, done_dir, any_time=argv[1:] == ["--any-time"])
    elif argv[:1] == ["archive"] and len(argv) == 2:
        result = archive(argv[1], done_dir)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
