"""The Batch run: Source material uploaded to the batch form becomes a deck and a Video straight away.

It has its own Batch queue and Batch done archive, so the Daily run's Queue is never touched.
n8n calls these in order for each item, and loops until the Batch queue is empty:

    python -m video_maker.batch next-deck   # oldest waiting item -> lesson file + PowerPoint deck (in _out/)
    python -m video_maker.batch video ITEM  # the deck's slides, narrated -> _out/video.mp4
    python -m video_maker.batch archive ITEM  # after the YouTube upload: move the item to the Batch done archive
    python -m video_maker.batch publish DONE_ITEM YOUTUBE_ID  # the lesson's page on the website (see site.py)

n8n uploads the Video between `video` and `archive`, then publishes the lesson page and sends one email with the
YouTube link and the lesson page link.
Each command prints one JSON line for n8n. A failure exits non-zero and leaves the item in the Batch queue.

Only one Video is made at a time, Daily or Batch: `video` waits for the Daily run's making lock, and while
it holds it a Daily run that starts says "busy" and tries again at the next hourly check.
"""
import fcntl
import json
import os
import shutil
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

from .daily import MAKING_LOCK, OUT, UPLOADED, prune_videos
from .deck import build_deck, make_deck_video
from .icons import CREDIT
from .lesson import LessonError, load_lesson

CLAIM = "_claimed.txt"  # in an item: when a batch run started on it, so a second run skips it
STALE_CLAIM = timedelta(hours=3)  # a claim this old belongs to a run that crashed or whose upload failed
GEMINI_TRIES = 5  # Gemini's free tier is sometimes busy (503) for a few minutes; the batch waits it out
GEMINI_WAIT = 90  # seconds between tries
GEMINI_TIMEOUT = 480  # seconds to wait for one answer; a long word list can take Gemini over 3 minutes
WORD_LIST_RULES = """
Extra rules for this material:
- If the material is a vocabulary list of WORDS (for example medical terms like 脊髓 or 蛛网膜下腔), make exactly one "hanzi" entry per word in the list, in the same order, and do NOT split words into single characters. Put the whole word in "char", its pinyin with tone marks in "pinyin" with syllables separated by spaces (e.g. "jǐ suǐ"), its Korean meaning in "ko", an "icon", and a short beginner "explanation" of the word. For "vocab", give a common short phrase that uses the whole word (e.g. 脊髓损伤), with its pinyin, Korean, and an example sentence. Use the pinyin and meanings printed in the material when they are there. In "connections", show how the words relate (shared characters, parts of the same system).
- "icon" must picture what the word means, never something that only shares a character or sound with it (no 🎋 bamboo for 脑干 "brain stem"). For technical or medical terms with no exact emoji, use a plain related one: 🧠 for parts of the brain, 🦴 for the spine, 💧 for fluids, 🕸️ for membranes, 💉 for procedures, 🩺 or 🏥 for illnesses.
- If the material is a list of single hanzi, follow the usual rules.
"""


def _dirs():
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return (os.environ.get("BATCH_QUEUE_DIR", os.path.join(repo, "batch-queue")),
            os.environ.get("BATCH_DONE_DIR", os.path.join(repo, "batch-done")),
            os.environ.get("DONE_DIR", os.path.join(repo, "done")))  # where the Daily run's making lock lives


@contextmanager
def _flock(path, blocking=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _claimed(item, now):
    try:
        with open(os.path.join(item, CLAIM), encoding="utf-8") as f:
            return now - datetime.fromisoformat(f.read().strip()) < STALE_CLAIM
    except (FileNotFoundError, ValueError):
        return False


def _claim(item, now):
    with open(os.path.join(item, CLAIM), "w", encoding="utf-8") as f:
        f.write(now.isoformat(timespec="seconds") + "\n")


def _unclaim(item):
    try:
        os.remove(os.path.join(item, CLAIM))
    except FileNotFoundError:
        pass


def _items(queue_dir):
    if not os.path.isdir(queue_dir):
        return []
    return [os.path.join(queue_dir, d) for d in sorted(os.listdir(queue_dir))
            if not d.startswith(".") and os.path.isdir(os.path.join(queue_dir, d))]


def _paths(item):
    out = os.path.join(item, OUT)
    name = os.path.basename(item.rstrip("/"))
    return out, os.path.join(out, "lesson.json"), os.path.join(out, f"{name}.pptx"), os.path.join(out, "video.mp4")


def _patient(ask, tries=GEMINI_TRIES, wait=GEMINI_WAIT, sleep=time.sleep):
    """ask_gemini, but when Gemini is busy, rate-limited or too slow to answer, wait and ask again a few times."""
    def ask_again(request, api_key):
        for attempt in range(1, tries + 1):
            try:
                return ask(request, api_key)
            except (LessonError, OSError) as e:  # OSError: a timeout or lost connection while Gemini is slow
                busy = isinstance(e, OSError) or (
                    "Gemini did not answer" in str(e) and any(f": {c} " in str(e) for c in (429, 503)))
                if not busy or attempt == tries:
                    raise
                print(f"Gemini is busy or slow ({e!r:.200}; try {attempt} of {tries}); waiting {wait} s",
                      file=sys.stderr)
                sleep(wait)
    return ask_again


def _write_lesson(item, lesson_path, ask_gemini):
    """Gemini writes the lesson file from the creator's files (not from our _out/ or claim)."""
    from functools import partial
    from .gemini import ask_gemini as real_ask, write_lesson
    if ask_gemini is None and not os.environ.get("GEMINI_API_KEY"):
        raise LessonError("Set GEMINI_API_KEY (free key from https://aistudio.google.com/apikey)")
    source = os.path.join(item, "_source_view")
    shutil.rmtree(source, ignore_errors=True)
    os.makedirs(source)
    try:
        for name in os.listdir(item):
            if not name.startswith("_") and os.path.isfile(os.path.join(item, name)):
                os.link(os.path.join(item, name), os.path.join(source, name))
        write_lesson(source, lesson_path + ".partial", ask=ask_gemini or _patient(partial(real_ask, timeout=GEMINI_TIMEOUT)),
                     extra_rules=WORD_LIST_RULES)
        os.replace(lesson_path + ".partial", lesson_path)
    finally:
        shutil.rmtree(source, ignore_errors=True)


def next_deck(queue_dir, now=None, ask_gemini=None):
    """Claim the oldest waiting item and make its deck. A lesson file already in _out/ is reused (or fixed by hand)."""
    now = now or datetime.now()
    with _flock(os.path.join(queue_dir, ".batch.lock")):
        item = next((i for i in _items(queue_dir) if not _claimed(i, now)), None)
        if item is None:
            return {"status": "empty"}
        _claim(item, now)
    try:
        out, lesson_path, deck, _ = _paths(item)
        os.makedirs(out, exist_ok=True)
        if not os.path.exists(lesson_path):
            _write_lesson(item, lesson_path, ask_gemini)
        lesson = load_lesson(lesson_path, words=True)
        build_deck(lesson, deck)
        description = f"{lesson['description']}\n\n{CREDIT}"
        for name, text in (("title.txt", lesson["title"]), ("description.txt", description)):
            with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                f.write(text)
    except BaseException:
        _unclaim(item)  # Run now can try it again straight away
        raise
    return {"status": "deck", "item": item, "deck": deck, "title": lesson["title"][:100]}


def make_video(item, making_lock_dir, now=None, voice=None):
    """Narrate the item's deck into _out/video.mp4. A video already made (upload failed last time) is reused."""
    now = now or datetime.now()
    out, lesson_path, deck, video = _paths(item)
    _claim(item, now)  # making can take a while; keep the claim fresh
    try:
        if not os.path.exists(video):
            with _flock(os.path.join(making_lock_dir, MAKING_LOCK)):  # waits while the Daily run makes one
                lesson = load_lesson(lesson_path, words=True)
                partial = os.path.join(out, "video.partial.mp4")
                make_deck_video(lesson, deck, partial, voice=voice)
                os.replace(partial, video)
        with open(os.path.join(out, "title.txt"), encoding="utf-8") as f:
            title = f.read()
        with open(os.path.join(out, "description.txt"), encoding="utf-8") as f:
            description = f.read()
    except BaseException:
        _unclaim(item)
        raise
    return {"status": "made", "item": item, "video": video, "title": title[:100], "description": description[:5000]}


def archive(item, done_dir, now=None):
    """Called once the Video is uploaded: move the item to the Batch done archive."""
    now = now or datetime.now()
    os.makedirs(done_dir, exist_ok=True)
    target = os.path.join(done_dir, os.path.basename(item.rstrip("/")))
    if os.path.exists(target):
        raise FileExistsError(f"{target} already exists")
    _unclaim(item)
    shutil.move(item, target)
    if os.path.isdir(os.path.join(target, OUT)):
        with open(os.path.join(target, OUT, UPLOADED), "w", encoding="utf-8") as f:
            f.write(now.isoformat(timespec="seconds") + "\n")
    removed = prune_videos(done_dir, now)
    deck = _paths(target)[2]
    return {"status": "archived", "done": target, "deck": deck if os.path.exists(deck) else None,
            "videos_removed": removed}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    queue_dir, done_dir, making_lock_dir = _dirs()
    if argv == ["next-deck"]:
        result = next_deck(queue_dir)
    elif argv[:1] == ["video"] and len(argv) == 2:
        result = make_video(argv[1], making_lock_dir)
    elif argv[:1] == ["archive"] and len(argv) == 2:
        result = archive(argv[1], done_dir)
    elif argv[:1] == ["publish"] and len(argv) == 3:
        from .site import publish
        result = publish(argv[1], argv[2])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
