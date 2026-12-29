"""Load and validate a lesson file (the JSON shape described in the spec, issue #1)."""
import json


class LessonError(ValueError):
    """The lesson file is missing something or has the wrong shape."""


def _need(obj, key, where):
    if not isinstance(obj, dict) or key not in obj or obj[key] in ("", None):
        raise LessonError(f"{where}: missing '{key}'")
    return obj[key]


def _line(obj, where):
    return {"zh": _need(obj, "zh", where), "ko": _need(obj, "ko", where)}


def load_lesson(path, words=False):
    """words=True (the Batch run) lets an entry be a whole word, e.g. 脊髓, instead of one hanzi."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise LessonError(f"{path} is not valid JSON: {e}") from e
    lesson = {
        "title": _need(data, "title", "lesson"),
        "description": _need(data, "description", "lesson"),
        "intro": _line(_need(data, "intro", "lesson"), "intro"),
        "outro": _line(_need(data, "outro", "lesson"), "outro"),
        "hanzi": [],
        "connections": [_line(c, f"connections[{i}]") for i, c in enumerate(data.get("connections", []))],
    }
    entries = _need(data, "hanzi", "lesson")
    if not isinstance(entries, list) or not entries:
        raise LessonError("lesson: 'hanzi' must be a non-empty list")
    for i, h in enumerate(entries):
        where = f"hanzi[{i}]"
        char = _need(h, "char", where)
        if len(char) != 1 and not words:
            raise LessonError(f"{where}: 'char' must be a single hanzi, got {char!r}")
        trad = h.get("traditional") or None
        vocab = _need(h, "vocab", where)
        lesson["hanzi"].append({
            "char": char,
            "traditional": trad if trad and trad != char else None,
            "pinyin": _need(h, "pinyin", where),
            "ko": _need(h, "ko", where),
            "icon": h.get("icon") or None,
            "medical": h.get("medical"),            # these three choose the card's picture; see pictures.py
            "drawing": h.get("drawing") or None,
            "picture": h.get("picture") or None,
            "explanation": _line(h["explanation"], f"{where}.explanation") if h.get("explanation") else None,
            "vocab": {
                "word": _need(vocab, "word", f"{where}.vocab"),
                "pinyin": _need(vocab, "pinyin", f"{where}.vocab"),
                "ko": _need(vocab, "ko", f"{where}.vocab"),
                "example": _line(vocab["example"], f"{where}.vocab.example") if vocab.get("example") else None,
            },
        })
    return lesson
