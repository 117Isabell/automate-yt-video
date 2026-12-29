"""Draw one full 1920x1080 frame per slide: the card plus its caption (hanzi, pinyin above, Korean below)."""
import os
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pypinyin import pinyin as to_pinyin, lazy_pinyin, Style

from .icons import icon_path

W, H = 1920, 1080
BG = (245, 235, 221)
INK = (59, 47, 47)
ACCENT = (166, 110, 70)
FONT_CANDIDATES = [
    os.environ.get("VIDEO_MAKER_FONT", ""),
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def _font_file():
    for f in FONT_CANDIDATES:
        if f and os.path.exists(f):
            return f
    raise RuntimeError("No CJK font found. Install fonts-noto-cjk or set VIDEO_MAKER_FONT.")


def _font(size):
    return ImageFont.truetype(_font_file(), size)


def _center(d, text, font, y, fill, max_w=W - 240, min_size=60):
    """Centre text; if it is too wide, shrink it, then split it over two lines at a punctuation mark.
    Returns the y just below the last line."""
    size = font.size
    while d.textlength(text, font=font) > max_w and size > min_size:
        size -= 4
        font = _font(size)
    lines = [text]
    if d.textlength(text, font=font) > max_w:
        cut = max((i for i, c in enumerate(text[:-1]) if c in "，。！？、；：,!?" and i < len(text) * 0.7), default=len(text) // 2)
        if text[cut] not in "，。！？、；：,!?" and " " in text[1:cut + 1]:  # pinyin: never split a syllable
            cut = text.rfind(" ", 0, cut + 1)
        lines = [text[:cut + 1], text[cut + 1:]]
        while max(d.textlength(t, font=font) for t in lines) > max_w and size > 32:
            size -= 4
            font = _font(size)
    for i, t in enumerate(lines):
        t = t.strip()
        d.text(((W - d.textlength(t, font=font)) / 2, y + i * (size + 24)), t, font=font, fill=fill)
    return y + len(lines) * (size + 24)


_PUNCT = str.maketrans("，。！？、；：（）“”", ",.!?,;:()\"\"")


def pinyin_line(text):
    """Tone-marked pinyin for a line of Chinese, e.g. "我爱我的家人。" -> "wǒ ài wǒ de jiā rén."
    Anything that is not hanzi (punctuation, numbers, Korean) is kept as it is."""
    out = ""
    for part in lazy_pinyin(text, style=Style.TONE, errors=lambda x: [x]):
        part = part.strip().translate(_PUNCT)
        if not part:
            continue
        if out and part[0] not in ",.!?;:)\"" and not out.endswith(("(", " ")):
            out += " "
        out += part
    return out.strip()


def _with_pinyin(d, text, y, size, py_size, gap=16):
    """A centred Chinese line with its pinyin centred underneath."""
    y = _center(d, text, _font(size), y, INK)
    return _center(d, pinyin_line(text), _font(py_size), y - 24 + gap, ACCENT, min_size=32)


def _paste_picture(img, data, center, size, icon_size):
    """The card's picture (or its smaller backup icon) fitted into a square around `center`."""
    p = data.get("picture_path")
    if not p:
        p, size = icon_path(data.get("icon")), icon_size
    if not p:
        return
    pic = ImageOps.contain(Image.open(p).convert("RGBA"), (size, size), Image.LANCZOS)
    img.alpha_composite(pic, (center[0] - pic.width // 2, center[1] - pic.height // 2))


def _card(slide):
    img = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(img)
    k, data = slide.kind, slide.data
    if k == "intro":
        y = _center(d, data["title"], _font(64), 360, INK)
        zh = data["title"].split("|")[0].strip()  # the title's Chinese half; the rest is Korean
        _center(d, pinyin_line(zh), _font(44), y - 8, ACCENT, min_size=32)
    elif k in ("hanzi", "explain"):  # the explanation keeps the hanzi card on screen
        _paste_picture(img, data, (430, 380), 460, 260)
        d.text((700, 150), data["char"], font=_font(380), fill=INK)
        d.text((1180, 250), data["pinyin"], font=_font(90), fill=ACCENT)
        d.text((1180, 380), data["ko"], font=_font(80), fill=INK)
        if data.get("traditional"):
            d.text((1180, 500), f"繁 {data['traditional']}", font=_font(60), fill=ACCENT)
    elif k == "vocab":
        v = data["vocab"]
        _paste_picture(img, data, (340, 370), 380, 220)
        d.text((560, 220), v["word"], font=_font(220), fill=INK)
        d.text((560, 470), f"{v['pinyin']}   ·   {v['ko']}", font=_font(70), fill=ACCENT)
    elif k == "example":
        v = data["vocab"]
        _paste_picture(img, data, (W // 2, 165), 270, 160)
        y = _with_pinyin(d, v["example"]["zh"], 310, 96, 50)
        _center(d, f"{v['word']}  {v['pinyin']}", _font(54), y + 30, INK, min_size=32)
    elif k == "review":
        f = _font(150)
        chars = data["chars"]
        pys = data.get("pinyin") or [""] * len(chars)
        py_f = _font(44)
        cols = 6
        for i, (c, py) in enumerate(zip(chars, pys)):
            x = 260 + (i % cols) * 240
            y = 150 + (i // cols) * 230
            d.text((x, y), c, font=f, fill=INK)
            if py:  # pinyin centred under the hanzi
                d.text((x + (150 - d.textlength(py, font=py_f)) / 2, y + 168), py, font=py_f, fill=ACCENT)
    else:  # connection, outro: the line itself is the card
        _with_pinyin(d, slide.caption_zh, 300, 80, 46)
    return img


def _caption(img, zh, ko, given_pinyin=None):
    """Ruby caption at the bottom: pinyin above each hanzi, Korean underneath, on a dark box."""
    d = ImageDraw.Draw(img, "RGBA")
    hz_f, py_f, ko_f = _font(56), _font(30), _font(40)
    # errors=list keeps one entry per non-hanzi character, so pinyin stays lined up with the text.
    pys = given_pinyin if given_pinyin and len(given_pinyin) == len(zh) else \
        [p[0] for p in to_pinyin(zh, errors=lambda x: list(x))]
    cells = []
    for ch, py in zip(zh, pys):
        py = "" if py == ch else py  # punctuation has no pinyin
        w = max(d.textlength(ch, font=hz_f), d.textlength(py, font=py_f) if py else 0) + 6
        cells.append((ch, py, w))
    zh_w = sum(c[2] for c in cells)
    ko_w = d.textlength(ko, font=ko_f)
    box_w = max(zh_w, ko_w)
    block_h = 30 + 8 + 56 + 16 + 40
    top = H - block_h - 70
    pad = 24
    d.rectangle([(W - box_w) / 2 - pad, top - pad, (W + box_w) / 2 + pad, top + block_h + pad],
                fill=(0, 0, 0, 150))
    x = (W - zh_w) / 2
    for ch, py, w in cells:
        if py:
            d.text((x + (w - d.textlength(py, font=py_f)) / 2, top), py, font=py_f, fill=(255, 225, 150))
        d.text((x + (w - d.textlength(ch, font=hz_f)) / 2, top + 38), ch, font=hz_f, fill=(255, 255, 255))
        x += w
    d.text(((W - ko_w) / 2, top + 38 + 56 + 16), ko, font=ko_f, fill=(220, 230, 255))


def draw_frame(slide, path):
    img = _card(slide)
    _caption(img, slide.caption_zh, slide.caption_ko, slide.caption_pinyin)
    img.convert("RGB").save(path)
    return path
