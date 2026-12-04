"""The Daily run, as two small commands n8n calls in order:

    python -m video_maker.daily make-next   # oldest Queue item -> its Video (inside the item, in _out/)
    python -m video_maker.daily archive ITEM # move the item, with its Video, to the Done archive

Ticket #7 puts the YouTube upload between the two, so an item only leaves the Queue once it is uploaded.
Each command prints one JSON line for n8n. A failure exits non-zero and leaves the item first in the Queue.
"""
import json
import os
import shutil
import sys

from .maker import make_video

OUT = "_out"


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


def make_next(queue_dir, voice=None, ask_gemini=None):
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
        try:
            make_video(source, partial, voice=voice, ask_gemini=ask_gemini)
        finally:
            shutil.rmtree(source, ignore_errors=True)
        os.replace(partial, out)
    with open(os.path.join(out, "title.txt"), encoding="utf-8") as f:
        title = f.read()
    with open(os.path.join(out, "description.txt"), encoding="utf-8") as f:
        description = f.read()
    return {"status": "made", "item": item, "video": video, "title": title[:100], "description": description[:5000]}


def archive(item, done_dir):
    os.makedirs(done_dir, exist_ok=True)
    target = os.path.join(done_dir, os.path.basename(item.rstrip("/")))
    if os.path.exists(target):
        raise FileExistsError(f"{target} already exists")
    shutil.move(item, target)
    return {"status": "archived", "done": target}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    queue_dir, done_dir = _dirs()
    if argv[:1] == ["make-next"]:
        result = make_next(queue_dir)
    elif argv[:1] == ["archive"] and len(argv) == 2:
        result = archive(argv[1], done_dir)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
