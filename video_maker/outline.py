"""Lesson outline: turn a lesson into the ordered list of slides (intro, hanzi, vocab + example sentence, connections, review, outro)."""
import re
from dataclasses import dataclass, field

_KOREAN_IN_BRACKETS = re.compile(r"[（(][^）)]*[\uac00-\ud7a3][^）)]*[）)]")
_HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]+")


def spoken(text):
    """What the Chinese voice should say: no Korean, and + / = said as words."""
    text = _KOREAN_IN_BRACKETS.sub("", text)
    text = _HANGUL.sub("", text)
    text = text.replace("+", "加").replace("＋", "加").replace("=", "等于").replace("＝", "等于")
    return re.sub(r"\s+", "", text)


@dataclass
class Slide:
    kind: str            # intro | hanzi | explain | vocab | example | connection | review | outro
    speech: str          # what the voice says (Chinese)
    caption_zh: str      # Chinese caption line (pinyin is added when drawn)
    caption_ko: str      # Korean caption line
    data: dict = field(default_factory=dict)
    caption_pinyin: list = None  # pinyin per character from the lesson file; None = work it out


def _twice(text):
    # Read twice so students can repeat after it.
    return f"{text}。{text}。"


def _split_pinyin(vocab):
    """Per-character pinyin for a vocab word, using the lesson file's pinyin when it splits cleanly."""
    from pypinyin import lazy_pinyin, Style
    word = vocab["word"]
    guess = lazy_pinyin(word, style=Style.TONE)
    given = vocab["pinyin"].replace("'", " ").split()
    if len(given) == len(word):
        return given
    # Joined pinyin like "fùqīn": split it at the syllable lengths of pypinyin's guess.
    out, rest = [], vocab["pinyin"].replace(" ", "").replace("'", "")
    for g in guess:
        out.append(rest[:len(g)])
        rest = rest[len(g):]
    return out if not rest and len(out) == len(word) else None


def build_outline(lesson):
    slides = [Slide("intro", lesson["intro"]["zh"], lesson["intro"]["zh"], lesson["intro"]["ko"],
                    {"title": lesson["title"]})]
    for h in lesson["hanzi"]:
        c = h["char"]
        slides.append(Slide("hanzi", _twice(c), c, h["ko"], data=h, caption_pinyin=[h["pinyin"]]))
        if h["explanation"]:
            ex = h["explanation"]
            slides.append(Slide("explain", ex["zh"], ex["zh"], ex["ko"], data=h))
    for h in lesson["hanzi"]:
        v = h["vocab"]
        slides.append(Slide("vocab", _twice(v["word"]), v["word"], v["ko"], data=h, caption_pinyin=_split_pinyin(v)))
        if v["example"]:
            # The vocab word used in a sentence, read twice so students can repeat it.
            ex = v["example"]
            slides.append(Slide("example", _twice(ex["zh"]), ex["zh"], ex["ko"], data=h))
    for line in lesson["connections"]:
        slides.append(Slide("connection", spoken(line["zh"]), line["zh"], line["ko"]))
    chars = [h["char"] for h in lesson["hanzi"]]
    slides.append(Slide("review", "我们复习一下。" + "，".join(chars) + "。",
                        "我们复习一下。", "복습해 봐요.",
                        {"chars": chars, "pinyin": [h["pinyin"] for h in lesson["hanzi"]]}))
    slides.append(Slide("outro", lesson["outro"]["zh"], lesson["outro"]["zh"], lesson["outro"]["ko"]))
    return slides
