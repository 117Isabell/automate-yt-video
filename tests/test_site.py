import base64
import json
import os
import shutil

import pytest

from video_maker.batch import archive, next_deck
from video_maker.site import names, publish
from test_batch import NOW, _gemini, _queue, needs_libreoffice


class FakeGitHub:
    """Remembers what a publish would commit; `pages` are lesson files already in the site repo."""

    def __init__(self, pages=None, fail_on=None, moves=0):
        self.pages, self.fail_on, self.commits, self.blobs = dict(pages or {}), fail_on, [], []
        self.moves = moves  # how many times something else is merged just before our commit lands
        self.head = 0

    def call(self, method, path, body=None):
        if self.fail_on and self.fail_on in path:
            raise RuntimeError(f"GitHub {method} {path}: 403 Resource not accessible by personal access token")
        if method == "GET" and path.startswith("contents/"):
            page = self.pages.get(path.split("contents/")[1].split("?")[0])
            return None if page is None else {"content": base64.b64encode(json.dumps(page).encode()).decode()}
        if path == "git/ref/heads/main":
            return {"object": {"sha": f"head{self.head}"}}
        if path == f"git/commits/head{self.head}":
            return {"tree": {"sha": f"tree{self.head}"}}
        if path == "git/blobs":
            self.blobs.append(body)
            return {"sha": f"blob{len(self.blobs)}"}
        if path == "git/trees":
            self.tree = body
            return {"sha": "new-tree"}
        if path == "git/commits":
            self.parents = body["parents"]
            return {"sha": "c1"}
        if path == "git/refs/heads/main":
            if self.moves:
                self.moves -= 1
                self.head += 1
            if self.parents != [f"head{self.head}"]:
                raise RuntimeError(f"GitHub PATCH {path}: 422 Update is not a fast forward")
            self.commits.append(self.tree)
            return {}
        raise AssertionError(path)

    def files(self):
        return [t["path"] for t in self.commits[-1]["tree"]]


def _slides(deck, work):
    paths = []
    for i in (1, 2):
        p = os.path.join(work, f"{i:02}.jpg")
        open(p, "wb").write(b"jpg")
        paths.append(p)
    return paths


def _done_item(tmp_path, name, course=None):
    q = _queue(tmp_path, name)
    if course is not None:
        (q / name / "_course.txt").write_text(course, encoding="utf-8")
    item = next_deck(q, NOW, ask_gemini=_gemini)["item"]
    return archive(item, tmp_path / "batch-done", NOW)["done"]


def _gh(**kw):
    return FakeGitHub(**kw)


def test_lesson_address_comes_from_course_and_short_name(tmp_path):
    item = tmp_path / "2026-12-15_111300-02_Nervous System"
    item.mkdir()
    (item / "_course.txt").write_text("Chinese for Doctors\n", encoding="utf-8")
    assert names(str(item)) == ("chinese-for-doctors", "nervous-system-02", "2026-12-15")
    bare = tmp_path / "2026-12-15_111300"
    bare.mkdir()
    assert names(str(bare)) == ("general", "2026-12-15-111300", "2026-12-15")


def test_publish_commits_page_slides_and_deck_in_one_commit(tmp_path):
    done = _done_item(tmp_path, "2026-12-15_111300_family", course="Chinese for Doctors")
    gh = _gh()
    result = publish(done, "abc123", gh=gh, branch="main", site_url="https://site.example/", slides=_slides)
    assert result == {"status": "published", "url": "https://site.example/lessons/chinese-for-doctors/family",
                      "commit": "c1"}
    assert gh.files() == ["content/lessons/chinese-for-doctors/family.json",
                          "public/lesson-files/chinese-for-doctors/family/01.jpg",
                          "public/lesson-files/chinese-for-doctors/family/02.jpg",
                          "public/lesson-files/chinese-for-doctors/family/deck.pptx"]
    page = json.loads(base64.b64decode(gh.blobs[0]["content"]))
    assert page["youtubeId"] == "abc123" and page["date"] == "2026-12-15" and page["title"]
    assert page["slides"] == ["/lesson-files/chinese-for-doctors/family/01.jpg",
                              "/lesson-files/chinese-for-doctors/family/02.jpg"]
    assert page["words"][0]["char"] == "家" and page["words"][0]["pinyin"]


def test_a_taken_lesson_name_gets_the_upload_time_added_and_a_retry_keeps_its_page(tmp_path):
    done = _done_item(tmp_path, "2026-12-15_111300_family")
    gh = _gh(pages={"content/lessons/general/family.json": {"id": "2026-12-01_090000_family"}})
    first = publish(done, "abc", gh=gh, branch="main", site_url="https://s", slides=_slides)
    assert first["url"] == "https://s/lessons/general/family-2026-12-15-111300-family"
    again = publish(done, "abc", gh=_gh(), branch="main", site_url="https://s", slides=_slides)
    assert again["url"] == first["url"]


def test_publishing_problems_are_reported_not_raised(tmp_path, monkeypatch):
    done = _done_item(tmp_path, "2026-12-15_111300_family")
    monkeypatch.delenv("SITE_GITHUB_TOKEN", raising=False)
    assert publish(done, "abc")["status"] == "skipped"
    failed = publish(done, "abc", gh=_gh(fail_on="git/refs"), branch="main", site_url="https://s", slides=_slides)
    assert failed["status"] == "failed" and "403" in failed["error"]
    assert not os.path.exists(os.path.join(done, "_out", "page.json"))


def test_a_page_is_added_on_top_when_the_site_changes_meanwhile(tmp_path, monkeypatch):
    monkeypatch.setattr("video_maker.site.time.sleep", lambda s: None)
    done = _done_item(tmp_path, "2026-12-15_111300_family")
    gh = _gh(moves=2)
    assert publish(done, "abc", gh=gh, branch="main", site_url="https://s", slides=_slides)["status"] == "published"
    assert len(gh.commits) == 1 and gh.commits[0]["base_tree"] == "tree2"  # the newest site, nothing undone
    assert len(gh.blobs) == 4  # the files themselves are only sent once
    busy = publish(done, "abc", gh=_gh(moves=99), branch="main", site_url="https://s", slides=_slides)
    assert busy["status"] == "failed" and "fast forward" in busy["error"]


@needs_libreoffice
def test_slides_are_the_deck_pages_as_pictures(tmp_path):
    from PIL import Image
    from video_maker.site import _slides as real_slides
    done = _done_item(tmp_path, "2026-12-15_111300_family")
    deck = os.path.join(done, "_out", "2026-12-15_111300_family.pptx")
    work = tmp_path / "work"
    work.mkdir()
    pics = real_slides(deck, str(work))
    assert len(pics) > 10 and Image.open(pics[0]).size == (1600, 900)
