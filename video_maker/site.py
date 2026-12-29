"""Lesson page: after the Batch run uploads a Video, the lesson gets its own page on the creator's website.

    python -m video_maker.batch publish DONE_ITEM YOUTUBE_ID

The website is a Next.js app on Vercel (the creator's `language_site` repo). This adds one commit to that repo
over GitHub's API, and Vercel publishes it about a minute later:

    content/lessons/<course>/<lesson>.json          title, date, YouTube id, words, slide and deck paths
    public/lesson-files/<course>/<lesson>/01.jpg    each slide of the deck, as a picture
    public/lesson-files/<course>/<lesson>/deck.pptx the deck, to download

The page is <SITE_URL>/lessons/<course>/<lesson>. <course> comes from the Course box on the batch form (saved as
_course.txt in the item; "general" when empty), <lesson> from the short name (the upload time when there is none).

Settings (in .env): SITE_GITHUB_TOKEN (a fine-grained token with Contents read/write on the site repo only),
SITE_REPO (default 117Isabell/language_site), SITE_BRANCH (default main), SITE_URL.

Publishing never fails the run: the Video is already on YouTube, so a problem is reported in the email instead.
"""
import base64
import json
import os
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.request

from PIL import Image

from .daily import OUT
from .deck import render_slides
from .lesson import load_lesson

COURSE_FILE = "_course.txt"  # starts with "_" so Gemini never sees it as Source material
PAGE_FILE = "page.json"  # in _out/: where the lesson was published, so publishing again updates the same page
DEFAULT_COURSE = "general"
DEFAULT_REPO = "117Isabell/language_site"
DEFAULT_SITE = "https://languagelearningwithisabell.vercel.app"
TRIES = 5  # when the site repo changes while a page is being added
SLIDE_WIDTH = 1600  # pictures on the page; 1600x900 JPEG keeps a lesson around 1-2 MB in the site repo


def slugify(text, limit=60):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:limit].strip("-")


def names(item):
    """(course, lesson, date) for a batch item named like 2026-12-15_111300-01_nervous-system."""
    base = os.path.basename(item.rstrip("/"))
    parts = base.split("_", 2)
    date = parts[0] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[0]) else ""
    number = re.search(r"-(\d{2})$", parts[1]).group(1) if len(parts) > 1 and re.search(r"-(\d{2})$", parts[1]) else ""
    short = slugify(parts[2]) if len(parts) > 2 else ""
    if short:
        lesson = f"{short}-{number}" if number else short
    else:
        lesson = slugify(base)
    try:
        with open(os.path.join(item, COURSE_FILE), encoding="utf-8") as f:
            course = slugify(f.read()) or DEFAULT_COURSE
    except FileNotFoundError:
        course = DEFAULT_COURSE
    return course, lesson or "lesson", date


class GitHub:
    """The few GitHub REST calls a one-commit publish needs."""

    def __init__(self, token, repo):
        self.token, self.repo = token, repo

    def call(self, method, path, body=None):
        req = urllib.request.Request(
            f"https://api.github.com/repos/{self.repo}/{path}", method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "automate-yt-video"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404 and method == "GET":
                return None
            raise RuntimeError(f"GitHub {method} {path}: {e.code} {e.read()[:300].decode(errors='replace')}") from None


def _existing_id(gh, branch, json_path):
    """The batch item a lesson page already in the site repo was made from (None when there is no such page)."""
    found = gh.call("GET", f"contents/{json_path}?ref={branch}")
    if not found:
        return None
    try:
        return json.loads(base64.b64decode(found["content"]))["id"]
    except (KeyError, ValueError):
        return ""


def commit_files(gh, branch, files, message):
    """One commit on `branch` adding or replacing `files` ({repo path: bytes}). Returns the commit sha."""
    tree = []
    for path, data in sorted(files.items()):
        blob = gh.call("POST", "git/blobs", {"content": base64.b64encode(data).decode(), "encoding": "base64"})
        tree.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    for attempt in range(1, TRIES + 1):
        head = gh.call("GET", f"git/ref/heads/{branch}")["object"]["sha"]
        base_tree = gh.call("GET", f"git/commits/{head}")["tree"]["sha"]
        new_tree = gh.call("POST", "git/trees", {"base_tree": base_tree, "tree": tree})["sha"]
        commit = gh.call("POST", "git/commits", {"message": message, "tree": new_tree, "parents": [head]})["sha"]
        try:
            gh.call("PATCH", f"git/refs/heads/{branch}", {"sha": commit})  # not forced, so it can't undo other work
            return commit
        except RuntimeError as e:
            if "not a fast forward" not in str(e) or attempt == TRIES:
                raise
            time.sleep(attempt)  # something else was merged meanwhile: add our files on top of that


def _slides(deck, work):
    pictures = []
    for i, png in enumerate(render_slides(deck, work), 1):
        img = Image.open(png).convert("RGB")
        img = img.resize((SLIDE_WIDTH, round(img.height * SLIDE_WIDTH / img.width)), Image.LANCZOS)
        jpg = os.path.join(work, f"{i:02}.jpg")
        img.save(jpg, quality=85)
        pictures.append(jpg)
    return pictures


def publish(item, youtube_id, gh=None, branch=None, site_url=None, slides=_slides):
    """Publish the done item's lesson page. Returns a JSON-able dict; status is published, skipped or failed."""
    token = os.environ.get("SITE_GITHUB_TOKEN")
    if gh is None and not token:
        return {"status": "skipped", "reason": "SITE_GITHUB_TOKEN is not set in .env"}
    gh = gh or GitHub(token, os.environ.get("SITE_REPO", DEFAULT_REPO))
    branch = branch or os.environ.get("SITE_BRANCH", "main")
    site_url = (site_url or os.environ.get("SITE_URL", DEFAULT_SITE)).rstrip("/")
    work = tempfile.mkdtemp(prefix="lesson_page_")
    try:
        out = os.path.join(item, OUT)
        item_id = os.path.basename(item.rstrip("/"))
        lesson = load_lesson(os.path.join(out, "lesson.json"), words=True)
        deck = os.path.join(out, f"{item_id}.pptx")
        try:  # published before (e.g. a retry): update the same page
            with open(os.path.join(out, PAGE_FILE), encoding="utf-8") as f:
                before = json.load(f)
            course, name, date = before["course"], before["lesson"], names(item)[2]
        except FileNotFoundError:
            course, name, date = names(item)
            json_path = f"content/lessons/{course}/{name}.json"
            if _existing_id(gh, branch, json_path) not in (None, item_id):  # that name is taken in this course
                name = slugify(f"{name}-{item_id}", limit=120)
        files_dir = f"lesson-files/{course}/{name}"
        files, slide_urls = {}, []
        for jpg in slides(deck, work):
            with open(jpg, "rb") as f:
                files[f"public/{files_dir}/{os.path.basename(jpg)}"] = f.read()
            slide_urls.append(f"/{files_dir}/{os.path.basename(jpg)}")
        with open(deck, "rb") as f:
            files[f"public/{files_dir}/deck.pptx"] = f.read()
        page = {
            "id": item_id, "course": course, "lesson": name, "title": lesson["title"], "date": date,
            "youtubeId": youtube_id, "slides": slide_urls, "deck": f"/{files_dir}/deck.pptx",
            "words": [{k: h.get(k, "") for k in ("char", "pinyin", "ko")} for h in lesson["hanzi"]],
        }
        files[f"content/lessons/{course}/{name}.json"] = (json.dumps(page, ensure_ascii=False, indent=2) + "\n").encode()
        commit = commit_files(gh, branch, files, f"Add lesson: {course}/{name}")
        url = f"{site_url}/lessons/{course}/{name}"
        with open(os.path.join(out, PAGE_FILE), "w", encoding="utf-8") as f:
            json.dump({"course": course, "lesson": name, "url": url, "youtubeId": youtube_id, "commit": commit}, f)
        return {"status": "published", "url": url, "commit": commit}
    except Exception as e:  # the Video is on YouTube already; say what went wrong in the email instead
        return {"status": "failed", "error": f"{type(e).__name__}: {e}"[:500]}
    finally:
        shutil.rmtree(work, ignore_errors=True)
