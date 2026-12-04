"""Draw one full 1920x1080 frame per slide: the card plus its caption (hanzi, pinyin above, Korean below)."""
import os
from PIL import Image, ImageDraw, ImageFont
from pypinyin import pinyin as to_pinyin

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


def _center(d, text, font, y, fill, max_w=W - 240):
    """Centre text; if it is too wide, shrink it, then split it over two lines at a punctuation mark."""
    size = font.size
    while d.textlength(text, font=font) > max_w and size > 60:
        size -= 4
        font = _font(size)
    lines = [text]
    if d.textlength(text, font=font) > max_w:
        cut = max((i for i, c in enumerate(text[:-1]) if c in "，。！？、；：,!?" and i < len(text) * 0.7), default=len(text) // 2)
        lines = [text[:cut + 1], text[cut + 1:]]
        while max(d.textlength(t, font=font) for t in lines) > max_w and size > 32:
            size -= 4
            font = _font(size)
    for i, t in enumerate(lines):
        d.text(((W - d.textlength(t, font=font)) / 2, y + i * (size + 24)), t, font=font, fill=fill)


def _paste_icon(img, emoji, box_size, xy):
    p = icon_path(emoji)
    if not p:
        return
    icon = Image.open(p).convert("RGBA").resize((box_size, box_size))
    img.alpha_composite(icon, xy)


def _card(slide):
    img = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(img)
    k, data = slide.kind, slide.data
    if k == "intro":
        _center(d, data["title"], _font(64), 360, INK)
    elif k in ("hanzi", "explain"):  # the explanation keeps the hanzi card on screen
        _paste_icon(img, data.get("icon"), 260, (300, 250))
        d.text((700, 150), data["char"], font=_font(380), fill=INK)
        d.text((1180, 250), data["pinyin"], font=_font(90), fill=ACCENT)
        d.text((1180, 380), data["ko"], font=_font(80), fill=INK)
        if data.get("traditional"):
            d.text((1180, 500), f"繁 {data['traditional']}", font=_font(60), fill=ACCENT)
    elif k == "vocab":
        v = data["vocab"]
        _paste_icon(img, data.get("icon"), 220, (250, 260))
        d.text((560, 220), v["word"], font=_font(220), fill=INK)
        d.text((560, 470), f"{v['pinyin']}   ·   {v['ko']}", font=_font(70), fill=ACCENT)
    elif k == "example":
        v = data["vocab"]
        _paste_icon(img, data.get("icon"), 160, (W // 2 - 80, 120))
        _center(d, v["example"]["zh"], _font(96), 330, INK)
        _center(d, v["word"], _font(60), 480, ACCENT)
    elif k == "review":
        f = _font(150)
        chars = data["chars"]
        cols = 6
        for i, c in enumerate(chars):
            x = 260 + (i % cols) * 240
            y = 170 + (i // cols) * 230
            d.text((x, y), c, font=f, fill=INK)
    else:  # connection, outro: the line itself is the card
        _center(d, slide.caption_zh, _font(80), 330, INK)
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
