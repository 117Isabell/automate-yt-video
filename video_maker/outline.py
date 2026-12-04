"""Lesson outline: turn a lesson into the ordered list of slides (intro, hanzi, vocab, connections, review, outro)."""
from dataclasses import dataclass, field


@dataclass
class Slide:
    kind: str            # intro | hanzi | vocab | connection | review | outro
    speech: str          # what the voice says (Chinese)
    caption_zh: str      # Chinese caption line (pinyin is added when drawn)
    caption_ko: str      # Korean caption line
    data: dict = field(default_factory=dict)


def build_outline(lesson):
    slides = [Slide("intro", lesson["intro"]["zh"], lesson["intro"]["zh"], lesson["intro"]["ko"],
                    {"title": lesson["title"]})]
    for h in lesson["hanzi"]:
        c = h["char"]
        # Read twice so students can repeat after it.
        slides.append(Slide("hanzi", f"{c}。{c}。", c, h["ko"], h))
    for h in lesson["hanzi"]:
        v = h["vocab"]
        slides.append(Slide("vocab", f"{v['word']}。{v['word']}。", v["word"], v["ko"], h))
    for line in lesson["connections"]:
        slides.append(Slide("connection", line["zh"], line["zh"], line["ko"]))
    chars = [h["char"] for h in lesson["hanzi"]]
    slides.append(Slide("review", "我们复习一下。" + "，".join(chars) + "。",
                        "我们复习一下。", "복습해 봐요.", {"chars": chars}))
    slides.append(Slide("outro", lesson["outro"]["zh"], lesson["outro"]["zh"], lesson["outro"]["ko"]))
    return slides
