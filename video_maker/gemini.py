"""Gemini (free tier) writes a lesson file from Source material: a screenshot of a hanzi list, a doc, or photos."""
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request

from .lesson import LessonError
from .pictures import picture_rules

# Tried in order; Google retires and renames models, so set GEMINI_MODEL to pin one.
MODELS = [m for m in [os.environ.get("GEMINI_MODEL"), "gemini-3.5-flash", "gemini-flash-latest"] if m]
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
NO_KEY = "Set GEMINI_API_KEY (free key from https://aistudio.google.com/apikey)"
TRIES = 5  # Gemini's free tier is sometimes busy (503) or rate-limited (429) for a few minutes; runs wait it out
WAIT = 90  # seconds between tries
KINDS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
         ".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/plain"}

_LINE = {"type": "OBJECT", "properties": {"zh": {"type": "STRING"}, "ko": {"type": "STRING"}}, "required": ["zh", "ko"]}
SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "description": {"type": "STRING"},
        "intro": _LINE,
        "hanzi": {"type": "ARRAY", "items": {
            "type": "OBJECT",
            "properties": {
                "char": {"type": "STRING"},
                "traditional": {"type": "STRING"},
                "pinyin": {"type": "STRING"},
                "ko": {"type": "STRING"},
                "icon": {"type": "STRING"},
                "medical": {"type": "BOOLEAN"},
                "drawing": {"type": "STRING"},
                "picture": {"type": "STRING"},
                "explanation": _LINE,
                "vocab": {"type": "OBJECT", "properties": {
                    "word": {"type": "STRING"}, "pinyin": {"type": "STRING"}, "ko": {"type": "STRING"},
                    "example": _LINE}, "required": ["word", "pinyin", "ko", "example"]},
            },
            "required": ["char", "pinyin", "ko", "icon", "medical", "drawing", "picture", "explanation", "vocab"]}},
        "connections": {"type": "ARRAY", "items": _LINE},
        "outro": _LINE,
    },
    "required": ["title", "description", "intro", "hanzi", "connections", "outro"],
}

PROMPT = """You are helping a Chinese teacher make a YouTube lesson video for Korean-speaking students learning Mandarin.
From the attached material, write one lesson file following the schema.

Rules:
- Use every hanzi in the material, in the same order. Use the simplified form in "char"; put the traditional form in "traditional" only if it is different, otherwise leave it empty.
- "pinyin" uses tone marks (e.g. "fù"). "ko" is the Korean meaning and sound (훈음), e.g. "아버지 부"; copy it from the material when it is there.
- "icon" is ONE emoji that pictures the hanzi or its vocab word (e.g. 👨 for 父).
- "explanation": one short, simple Chinese sentence a beginner can follow about what the hanzi means or how it is used, with a natural Korean translation.
- "vocab": one common word with this hanzi that fits the lesson's theme (e.g. for a family lesson, 家 → 家人, not 大家) (pinyin with tone marks, joined like "fùqīn"), its Korean meaning, and a short beginner example sentence using the word, with Korean translation.
- "connections": 3 to 8 short lines showing how the hanzi relate (pairs, opposites, parts of other characters). "zh" is read aloud by a Chinese voice, so write it as a natural spoken Chinese sentence with no Korean and no symbols like + or =, e.g. "父和母，是父母。" or "女加子，就是好！". Put the Korean only in "ko".
- "intro" greets students and says what today's hanzi are about; "outro" invites them to review and says goodbye.
- "title": short, Chinese then Korean, e.g. "家人汉字 12个 | 가족 한자 12자". "description": 2-3 sentences in Chinese and Korean listing the hanzi.
- All Chinese is Mainland Mandarin, simplified characters. Keep sentences short and beginner-friendly.
"""


def _parts(source_dir):
    parts = []
    for name in sorted(os.listdir(source_dir)):
        path = os.path.join(source_dir, name)
        ext = os.path.splitext(name)[1].lower()
        if not os.path.isfile(path) or ext not in KINDS:
            continue
        if KINDS[ext] == "text/plain":
            with open(path, encoding="utf-8") as f:
                parts.append({"text": f"--- {name} ---\n{f.read()}"})
        else:
            with open(path, "rb") as f:
                data = base64.b64encode(f.read()).decode()
            parts.append({"inline_data": {"mime_type": KINDS[ext] or mimetypes.guess_type(name)[0], "data": data}})
    if not parts:
        raise LessonError(f"{source_dir}: no screenshot, picture, PDF or text file found")
    return parts


def ask_gemini(request, api_key, timeout=180):
    """Send one generateContent request; return the reply text. Kept separate so tests can replace it."""
    if not api_key:
        raise LessonError(NO_KEY)
    errors, reply = [], None
    for model in MODELS:
        req = urllib.request.Request(URL.format(model=model), data=json.dumps(request).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                reply = json.load(r)
            break
        except urllib.error.HTTPError as e:
            errors.append(f"{model}: {e.code} {e.read().decode(errors='replace')[:200]}")
            if e.code not in (404, 429, 503):  # only move on when the model is gone or busy
                break
        except (TimeoutError, urllib.error.URLError, ConnectionError) as e:  # too slow or offline: try the next model
            errors.append(f"{model}: {getattr(e, 'reason', None) or e or type(e).__name__}")
    if reply is None:
        raise LessonError("Gemini did not answer: " + " | ".join(errors))
    try:
        return reply["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as e:
        raise LessonError(f"Gemini sent no lesson back: {json.dumps(reply)[:300]}") from e


def patient(ask, tries=TRIES, wait=WAIT, sleep=time.sleep):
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


def write_lesson(source_dir, lesson_path, ask=ask_gemini, extra_rules=""):
    """Ask Gemini for a lesson file from the Source material folder and save it. Returns the saved path."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key and ask is ask_gemini:
        raise LessonError(NO_KEY)
    request = {
        "contents": [{"role": "user", "parts": [{"text": PROMPT + picture_rules() + extra_rules}] + _parts(source_dir)}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": SCHEMA, "temperature": 0.4},
    }
    text = ask(request, api_key)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LessonError(f"Gemini's lesson is not valid JSON: {e}") from e
    os.makedirs(os.path.dirname(os.path.abspath(lesson_path)), exist_ok=True)
    with open(lesson_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return lesson_path
