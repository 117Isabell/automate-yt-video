"""Free OpenMoji icons (CC BY-SA 4.0), downloaded once per emoji into a local cache."""
import os
import sys
import urllib.request

CREDIT = "Icons: OpenMoji (openmoji.org), CC BY-SA 4.0"
_URL = "https://raw.githubusercontent.com/hfg-gmuend/openmoji/master/color/618x618/{code}.png"
CACHE = os.environ.get("VIDEO_MAKER_ICON_CACHE",
                       os.path.join(os.path.expanduser("~"), ".cache", "automate-yt-video", "openmoji"))


def _code(emoji):
    # OpenMoji file names are the codepoints joined by '-', without the FE0F variation selector.
    return "-".join(f"{ord(c):X}" for c in emoji if ord(c) != 0xFE0F)


def icon_path(emoji):
    """Path to the icon PNG, or None if it can't be found (the card is then drawn without an icon)."""
    if not emoji:
        return None
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, _code(emoji) + ".png")
    if os.path.exists(path):
        return path
    try:
        with urllib.request.urlopen(_URL.format(code=_code(emoji)), timeout=20) as r:
            data = r.read()
    except Exception as e:
        print(f"warning: no icon for {emoji!r} ({e}); drawing the card without it", file=sys.stderr)
        return None
    with open(path, "wb") as f:
        f.write(data)
    return path
