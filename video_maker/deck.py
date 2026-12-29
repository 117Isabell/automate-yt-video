"""PowerPoint deck for the batch flow, and a narrated video made from those same slides.

One slide per card: a title slide, one slide per hanzi (the hanzi, its explanation, its vocab word and
the example sentence, all with pinyin), the connections, a review grid and the outro. The video shows the
deck's own slides, rendered by LibreOffice, with the spoken line captioned at the bottom like the daily videos.
"""
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt
from PIL import ImageFont
from pypinyin import Style, lazy_pinyin, pinyin as char_pinyin

from .frames import ACCENT, BG, INK, W, H, _caption, _font_file
from .icons import icon_path
from .maker import FADE, PAUSE, _sh, _wav_seconds
from .outline import Slide, _split_pinyin, _twice, spoken

FONT = os.environ.get("DECK_FONT", "Noto Sans CJK SC")
BRAND = os.environ.get("DECK_BRAND", "Learn Chinese with Isabell")  # small, bottom right of every slide
PANEL = (255, 250, 243)
BAND = (233, 219, 199)  # bottom band: in the video the spoken line is captioned over it
SOFT = (120, 104, 96)
PER_CONNECTION_SLIDE = 4
PER_REVIEW_SLIDE = 12
_PUNCT = {"。": ".", "，": ",", "！": "!", "？": "?", "：": ":", "；": ";", "、": ",", "“": '"', "”": '"'}


@dataclass
class DeckSlide:
    kind: str                                   # title | hanzi | connections | review | outro
    data: dict = field(default_factory=dict)
    lines: list = field(default_factory=list)   # what is said while the slide is on screen (outline Slides)


def pinyin_line(text):
    """Tone-marked pinyin for a Chinese line, one syllable per hanzi, punctuation kept."""
    out = ""
    for part in lazy_pinyin(text, style=Style.TONE):
        part = "".join(_PUNCT.get(c, c) for c in part)
        if out and part[:1].isalnum() and not out.endswith(" "):
            out += " "
        out += part
    return re.sub(r"\s+", " ", out).strip()


def _entry_pinyin(h):
    """Per-character pinyin for an entry: one hanzi, or a whole word like 脊髓 ("jǐ suǐ" or "jǐsuǐ")."""
    if len(h["char"]) == 1:
        return [h["pinyin"]]
    return _split_pinyin({"word": h["char"], "pinyin": h["pinyin"]})


def plan_deck(lesson):
    """The deck's slides, each with the lines spoken over it."""
    intro = lesson["intro"]
    slides = [DeckSlide("title", {"title": lesson["title"], "intro": intro, "chars": [h["char"] for h in lesson["hanzi"]],
                                   "credit": lesson.get("short_credit", "")},
                        [Slide("intro", intro["zh"], intro["zh"], intro["ko"])])]
    total = len(lesson["hanzi"])
    for i, h in enumerate(lesson["hanzi"]):
        v = h["vocab"]
        lines = [Slide("hanzi", _twice(h["char"]), h["char"], h["ko"], caption_pinyin=_entry_pinyin(h))]
        if h["explanation"]:
            ex = h["explanation"]
            lines.append(Slide("explain", ex["zh"], ex["zh"], ex["ko"]))
        lines.append(Slide("vocab", _twice(v["word"]), v["word"], v["ko"], caption_pinyin=_split_pinyin(v)))
        if v["example"]:
            ex = v["example"]
            lines.append(Slide("example", _twice(ex["zh"]), ex["zh"], ex["ko"]))
        slides.append(DeckSlide("hanzi", {**h, "number": i + 1, "total": total}, lines))
    conns = lesson["connections"]
    for start in range(0, len(conns), PER_CONNECTION_SLIDE):
        chunk = conns[start:start + PER_CONNECTION_SLIDE]
        slides.append(DeckSlide("connections", {"lines": chunk},
                                [Slide("connection", spoken(c["zh"]), c["zh"], c["ko"]) for c in chunk]))
    entries = lesson["hanzi"]
    for start in range(0, len(entries), PER_REVIEW_SLIDE):
        chunk = entries[start:start + PER_REVIEW_SLIDE]
        say = ("我们复习一下。" if start == 0 else "") + "，".join(h["char"] for h in chunk) + "。"
        slides.append(DeckSlide("review", {"hanzi": chunk},
                                [Slide("review", say, "我们复习一下。", "복습해 봐요.")]))
    outro = lesson["outro"]
    slides.append(DeckSlide("outro", {"outro": outro}, [Slide("outro", outro["zh"], outro["zh"], outro["ko"])]))
    return slides


# ---- drawing the deck -------------------------------------------------------------------------------------

def _rgb(c):
    return RGBColor(*c)


def _fill(shape, color):
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(color)
    shape.line.fill.background()


def _run_font(run, size, color, bold=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = _rgb(color)
    run.font.name = FONT
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):  # hanzi and hangul use the East Asian font slot
        el = rpr.find(qn(tag))
        if el is None:
            el = rpr.makeelement(qn(tag), {})
            rpr.append(el)
        el.set("typeface", FONT)


def _text(slide, x, y, w, h, paragraphs, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, margin=0.05):
    """paragraphs: list of (text, size, color[, bold[, space_before]]) or lists of such runs for one line."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, para in enumerate(paragraphs):
        runs = para if isinstance(para, list) else [para]
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if len(runs[0]) > 4:
            p.space_before = Pt(runs[0][4])
        for text, size, color, *rest in runs:
            r = p.add_run()
            r.text = text
            _run_font(r, size, color, bool(rest and rest[0]))
    return box


def _fit(text, size, chars_at_size):
    """Shrink a font size so a line of `text` (hanzi count) stays about `chars_at_size` hanzi wide."""
    return size if len(text) <= chars_at_size else max(int(size * chars_at_size / len(text)), int(size * 0.6))


_MEASURE = {}


def _width(text, pt):
    """Width of text in inches at a font size, measured with the CJK font the video uses."""
    if pt not in _MEASURE:
        _MEASURE[pt] = ImageFont.truetype(_font_file(), pt * 4)
    return _MEASURE[pt].getlength(text) / 4 / 72


def _syllables(text):
    """One pinyin syllable per character ('' for punctuation and other non-hanzi)."""
    out = []
    for ch, py in zip(text, char_pinyin(text, style=Style.TONE, errors=lambda x: list(x))):
        out.append("" if py[0] == ch else py[0])
    return out


def _ruby(slide, x, y, max_w, text, zh_pt, color=INK, bold=False, center=False, given=None):
    """Hanzi with each pinyin syllable centred right above its own character, wrapped to max_w.

    Every character is its own small text box (pinyin box above it), so the pinyin can never drift.
    Returns the height used, in inches.
    """
    pys = given if given and len(given) == len(text) else _syllables(text)

    def measure(zh_pt):
        py_pt = max(round(zh_pt * 0.48), 10)
        return py_pt, [(ch, py, max(_width(ch, zh_pt), _width(py, py_pt) + 0.03 if py else 0))
                       for ch, py in zip(text, pys)]

    py_pt, cells = measure(zh_pt)
    full = sum(c[2] for c in cells)
    if max_w < full <= max_w / 0.75:  # a little too long: shrink to one line rather than leave a word alone
        zh_pt = int(zh_pt * max_w / full)
        py_pt, cells = measure(zh_pt)
    lines, line, used = [], [], 0.0
    for c in cells:
        # leave room for a closing punctuation mark, which never starts a line
        if line and used + c[2] > max_w - zh_pt / 72 and c[0] not in "，。！？、；：,.!?）)":  # no punctuation at a line start
            lines.append(line)
            line, used = [], 0.0
        line.append(c)
        used += c[2]
    if line:
        lines.append(line)
    py_h, zh_h = py_pt * 1.35 / 72, zh_pt * 1.3 / 72
    for n, line in enumerate(lines):
        width = sum(c[2] for c in line)
        cx = x + (max_w - width) / 2 if center else x
        top = y + n * (py_h + zh_h)
        for ch, py, w in line:
            if py:
                _text(slide, cx - 0.1, top, w + 0.2, py_h, [(py, py_pt, ACCENT)], align=PP_ALIGN.CENTER,
                      margin=0)
            _text(slide, cx - 0.1, top + py_h, w + 0.2, zh_h, [(ch, zh_pt, color, bold)], align=PP_ALIGN.CENTER,
                  margin=0)
            cx += w
    return len(lines) * (py_h + zh_h)


def _plain(slide, x, y, w, text, pt, color, center=False):
    """A plain line (Korean, labels) that may wrap; returns the height used, in inches."""
    lines = max(1, -(-_width(text, pt) // (w - 0.15)))
    h = lines * pt * 1.35 / 72
    _text(slide, x, y, w, h, [(text, pt, color)], align=PP_ALIGN.CENTER if center else PP_ALIGN.LEFT)
    return h


def _background(prs, slide, header=None, counter=None):
    bg =slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    _fill(bg, BG)
    band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(5.8), prs.slide_width, Inches(1.7))
    _fill(band, BAND)
    if BRAND:
        _text(slide, 7.25, 7.1, 5.5, 0.32, [(BRAND, 11, SOFT)], align=PP_ALIGN.RIGHT)
    if header:
        _text(slide, 0.6, 0.3, 6.6, 0.5, [(header, 16, ACCENT, True)])
    if counter:
        _text(slide, 7.25, 0.3, 5.5, 0.5, [(counter, 16, SOFT)], align=PP_ALIGN.RIGHT)


def _icon(slide, emoji, x, y, size):
    p = icon_path(emoji)
    if p:
        slide.shapes.add_picture(p, Inches(x), Inches(y), Inches(size), Inches(size))


def _picture(slide, path, x, y, size):
    """The card's picture, fitted into a size x size box and centred in it."""
    with Image.open(path) as img:
        scale = size / max(img.size)
        w, h = img.width * scale, img.height * scale
    slide.shapes.add_picture(path, Inches(x + (size - w) / 2), Inches(y + (size - h) / 2), Inches(w), Inches(h))


def _title_slide(prs, s, d):
    zh, _, ko = d["title"].partition("|")
    _background(prs, s)
    y = 1.2 + _ruby(s, 0.8, 1.2, 11.7, zh.strip(), _fit(zh.strip(), 48, 18), bold=True, center=True)
    if ko.strip():
        _plain(s, 0.8, y + 0.15, 11.7, ko.strip(), 28, SOFT, center=True)
    chars = "  ".join(d["chars"])
    if len(chars) <= 44:  # a long word list doesn't fit on one line; the review slides show it instead
        _text(s, 0.8, 4.1, 11.7, 1.2, [(chars, _fit(chars, 40, 22), ACCENT, True)], align=PP_ALIGN.CENTER)
    _text(s, 0.6, 7.1, 9.5, 0.32, [(d["credit"], 9, SOFT)])  # bottom left; the brand is bottom right


def _hanzi_slide(prs, s, d, header):
    _background(prs, s, header, f"{d['number']} / {d['total']}")
    panel = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), Inches(0.95), Inches(4.2), Inches(4.6))
    _fill(panel, PANEL)
    panel.adjustments[0] = 0.06
    word = len(d["char"]) > 1
    picture = d.get("picture_path")
    if picture:  # a real picture gets the lower half of the card
        _picture(s, picture, 1.775, 3.5, 1.85)
    elif word:  # a whole word needs the card's width, so the icon goes underneath
        _icon(s, d.get("icon"), 2.2, 4.35, 1.0)
    else:
        _icon(s, d.get("icon"), 3.65, 1.1, 1.0)
    big = 140 if len(d["char"]) == 1 else max(min(110, int(270 / len(d["char"]))), 30)  # a whole word fits the card
    card = [(d["char"], big, INK), (d["pinyin"], 34 if len(d["pinyin"]) <= 14 else max(int(34 * 14 / len(d["pinyin"])), 18), ACCENT, True), (d["ko"], 24, INK, False, 2)]
    if picture:
        card[0] = (d["char"], min(big, 78), INK)
        _text(s, 0.6, 0.95, 4.2, 2.4, card, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    elif word:
        _text(s, 0.6, 1.05, 4.2, 3.2, card, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    else:
        _text(s, 0.6, 1.15, 4.2, 4.3, card, align=PP_ALIGN.CENTER)

    v = d["vocab"]
    x, w, y = 5.2, 7.6, 0.95
    if d.get("explanation"):
        ex = d["explanation"]
        y += _ruby(s, x, y, w, ex["zh"], 22)
        y += _plain(s, x, y, w, ex["ko"], 14, SOFT) + 0.2
    _text(s, x, y + 0.05, 0.7, 0.3, [("词语", 13, SOFT)])
    y += _ruby(s, x + 0.7, y, w - 0.7, v["word"], 32, bold=True, given=_split_pinyin(v))  # the lesson's own pinyin
    y += _plain(s, x, y, w, v["ko"], 15, SOFT) + 0.2
    if v.get("example"):
        ex = v["example"]
        _text(s, x, y + 0.05, 0.7, 0.3, [("例句", 13, SOFT)])
        y += _ruby(s, x + 0.7, y, w - 0.7, ex["zh"], 22)
        _plain(s, x, y, w, ex["ko"], 14, SOFT)


def _connections_slide(prs, s, d, header):
    _background(prs, s, header, "汉字的关系 · 한자의 연결")
    y = 0.95
    for line in d["lines"]:
        y += _ruby(s, 0.8, y, 11.7, line["zh"], 20 if len(d["lines"]) > 3 else 22, bold=True)
        y += _plain(s, 0.8, y, 11.7, line["ko"], 13, SOFT) + 0.1


def _review_slide(prs, s, d, header):
    _background(prs, s, header, "复习 · 복습")
    hanzi = d["hanzi"]
    longest = max(len(h["char"]) for h in hanzi)
    cols = min(len(hanzi), 6 if longest <= 3 else 4 if longest <= 5 else 3)  # long words get wider cells
    rows = -(-len(hanzi) // cols)
    cell_w, cell_h = 11.7 / cols, min(4.6 / rows, 2.2)
    size = int(min(66, cell_h * 40))
    for i, h in enumerate(hanzi):
        x, y = 0.8 + (i % cols) * cell_w, 0.95 + (i // cols) * cell_h
        word = max(min(size, int(cell_w * 72 * 0.85 / len(h["char"]))), 24)  # shrink to fit, but stay readable
        _text(s, x, y, cell_w, cell_h, [(h["char"], word, INK), (h["pinyin"], max(int(size * 0.3), 12), ACCENT)],
              align=PP_ALIGN.CENTER)


def _outro_slide(prs, s, d, header):
    _background(prs, s, header)
    o = d["outro"]
    y = 1.6 + _ruby(s, 0.8, 1.6, 11.7, o["zh"], _fit(o["zh"], 34, 30), bold=True, center=True)
    _plain(s, 0.8, y + 0.15, 11.7, o["ko"], 20, SOFT, center=True)


def build_deck(lesson, pptx_path, plan=None):
    """Write the lesson's deck as a .pptx (16:9) and return its slide plan."""
    plan = plan or plan_deck(lesson)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    header = lesson["title"].partition("|")[0].strip()
    for ds in plan:
        s = prs.slides.add_slide(blank)
        if ds.kind == "title":
            _title_slide(prs, s, ds.data)
        elif ds.kind == "hanzi":
            _hanzi_slide(prs, s, ds.data, header)
        elif ds.kind == "connections":
            _connections_slide(prs, s, ds.data, header)
        elif ds.kind == "review":
            _review_slide(prs, s, ds.data, header)
        else:
            _outro_slide(prs, s, ds.data, header)
        s.notes_slide.notes_text_frame.text = "\n".join(f"{l.caption_zh}\n{l.caption_ko}" for l in ds.lines)
    os.makedirs(os.path.dirname(os.path.abspath(pptx_path)), exist_ok=True)
    prs.save(pptx_path)
    return plan


# ---- deck -> pictures -> video -----------------------------------------------------------------------------

def render_slides(pptx_path, work):
    """Each slide as a 1920x1080 PNG, drawn by LibreOffice (pptx -> pdf) and pdftoppm (pdf -> png)."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError("LibreOffice is needed to turn the deck into pictures: sudo apt install libreoffice-impress")
    if not shutil.which("pdftoppm"):
        raise RuntimeError("pdftoppm is needed to turn the deck into pictures: sudo apt install poppler-utils")
    profile = os.path.join(work, "lo-profile")  # its own profile, so an open LibreOffice window doesn't block it
    subprocess.run([soffice, f"-env:UserInstallation=file://{profile}", "--headless", "--convert-to", "pdf",
                    "--outdir", work, pptx_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                   timeout=600)
    pdf = os.path.join(work, os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf")
    if not os.path.exists(pdf):
        raise RuntimeError(f"LibreOffice did not make {pdf}")
    _sh("pdftoppm", "-png", "-scale-to-x", str(W), "-scale-to-y", str(H), pdf, os.path.join(work, "slide"))
    pages = sorted((f for f in os.listdir(work) if f.startswith("slide") and f.endswith(".png")),
                   key=lambda f: int(re.findall(r"\d+", f)[-1]))
    return [os.path.join(work, f) for f in pages]


def make_deck_video(lesson, pptx_path, video_path, voice=None, plan=None):
    """Narrate the deck: each slide stays on screen while its lines are read, captioned at the bottom."""
    plan = plan or plan_deck(lesson)
    if voice is None:
        from .voice import MeloVoice
        voice = MeloVoice()
    work = tempfile.mkdtemp(prefix="deck_video_")
    try:
        pictures = render_slides(pptx_path, work)
        if len(pictures) != len(plan):
            raise RuntimeError(f"the deck has {len(pictures)} slides as pictures, expected {len(plan)}")
        clips, audios, total, n = [], [], 0.0, 0
        for picture, ds in zip(pictures, plan):
            base = Image.open(picture).convert("RGBA")
            if base.size != (W, H):
                base = base.resize((W, H))
            for j, line in enumerate(ds.lines):
                wav = os.path.join(work, f"{n:03}.wav")
                voice.say(line.speech, wav)
                dur = round(_wav_seconds(wav) + PAUSE, 2)
                total += dur
                padded = os.path.join(work, f"{n:03}_pad.wav")
                _sh("ffmpeg", "-y", "-i", wav, "-af", f"apad=whole_dur={dur}", "-ar", "44100", "-ac", "1", padded)
                img = base.copy()
                _caption(img, line.caption_zh, line.caption_ko, line.caption_pinyin)
                frame = os.path.join(work, f"{n:03}.png")
                img.convert("RGB").save(frame)
                fades = []  # fade only when the slide changes, not between lines on the same slide
                if j == 0:
                    fades.append(f"fade=t=in:d={FADE}")
                if j == len(ds.lines) - 1:
                    fades.append(f"fade=t=out:st={max(dur - FADE, 0)}:d={FADE}")
                clip = os.path.join(work, f"{n:03}.mp4")
                _sh("ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-t", str(dur), "-i", frame,
                    *(["-vf", ",".join(fades)] if fades else []),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", clip)
                clips.append(clip)
                audios.append(padded)
                n += 1
        vlist, alist = os.path.join(work, "v.txt"), os.path.join(work, "a.txt")
        with open(vlist, "w") as f:
            f.writelines(f"file '{c}'\n" for c in clips)
        with open(alist, "w") as f:
            f.writelines(f"file '{a}'\n" for a in audios)
        os.makedirs(os.path.dirname(os.path.abspath(video_path)), exist_ok=True)
        _sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", vlist, "-f", "concat", "-safe", "0", "-i", alist,
            "-c:v", "copy", "-c:a", "aac", "-shortest", video_path)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return round(total, 2)
