"""The picture on each card: a Servier drawing for medical words, an AI picture for the rest, an icon as backup.

- Medical words use a drawing from Servier Medical Art (CC BY 4.0), kept in `drawings/` next to this file. Gemini
  picks one by name from `drawings/index.json`. AI never draws them: it can get the anatomy wrong.
- Other words get a picture from Cloudflare Workers AI's free plan, drawn once and kept in a local cache. Needs
  CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env.
- Anything without a picture keeps its OpenMoji icon. A picture problem never stops a Video.
"""
import base64
import hashlib
import io
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

from PIL import Image, ImageDraw

from .icons import CREDIT as ICON_CREDIT

DRAWINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "drawings")
CACHE = os.environ.get("VIDEO_MAKER_PICTURE_CACHE",
                       os.path.join(os.path.expanduser("~"), ".cache", "automate-yt-video", "ai-pictures"))
MODEL = "@cf/black-forest-labs/flux-2-klein-4b"  # about 104 of the 10,000 free neurons a day per picture
URL = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
SIZE = 640  # pixels kept per picture; cards show them at 400 or less
STYLE = "{scene} Clean flat vector illustration, close-up, the subject is large and fills the picture, simple shapes, soft " \
        "warm colours, plain empty cream background."  # naming books or text here made the model write nonsense words
CREDITS = {
    "drawing": "Medical images adapted from Servier Medical Art (https://smart.servier.com/), "
               "licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)",
    "ai": "Some pictures: AI-generated with FLUX.2 klein",
    "icon": ICON_CREDIT,
}


SHORT_CREDITS = {  # one line on the deck's title slide, under the caption
    "drawing": "Medical images: Servier Medical Art (smart.servier.com), CC BY 4.0, adapted",
    "ai": "AI pictures: FLUX.2 klein",
    "icon": "Icons: OpenMoji, CC BY-SA 4.0",
}


class PicturesOff(Exception):
    """Cloudflare can't draw any more pictures in this run: free limit used up, wrong key, or offline."""


def drawings():
    """{name: what it shows} for every Servier drawing the lesson can use."""
    try:
        with open(os.path.join(DRAWINGS, "index.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def drawing_path(name):
    if not name or name not in drawings():
        return None
    path = os.path.join(DRAWINGS, name + ".png")
    return path if os.path.exists(path) else None


def ask_cloudflare(prompt, account, token, timeout=60):
    """One picture from Cloudflare, as image bytes. Kept separate so tests can replace it."""
    form = uuid.uuid4().hex  # this model takes a form, not JSON
    fields = {"prompt": prompt, "width": 1024, "height": 1024}
    body = "".join(f'--{form}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
    req = urllib.request.Request(URL.format(account=account, model=MODEL), data=(body + f"--{form}--\r\n").encode(),
                                 headers={"Authorization": f"Bearer {token}",
                                          "Content-Type": f"multipart/form-data; boundary={form}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return base64.b64decode(json.load(r)["result"]["image"])
    except urllib.error.HTTPError as e:
        why = f"Cloudflare: {e.code} {e.read().decode(errors='replace')[:200]}"
        if e.code in (401, 403, 404, 429):  # wrong key or account, or today's free limit is used up
            raise PicturesOff(why) from None
        raise RuntimeError(why) from None  # only this picture, e.g. a prompt it refused
    except OSError as e:
        raise PicturesOff(f"Cloudflare did not answer: {e}") from None


def _rounded(data):
    img = Image.open(io.BytesIO(data)).convert("RGBA").resize((SIZE, SIZE), Image.LANCZOS)
    mask = Image.new("L", (SIZE * 2, SIZE * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, SIZE * 2 - 1, SIZE * 2 - 1), radius=SIZE // 6, fill=255)
    img.putalpha(mask.resize((SIZE, SIZE), Image.LANCZOS))
    return img


def ai_picture(scene, account, token, ask=ask_cloudflare):
    """Path to the AI picture of `scene`. The same scene is only drawn once."""
    prompt = STYLE.format(scene=scene[:1000].rstrip(". ") + ".")
    path = os.path.join(CACHE, hashlib.sha256(f"{MODEL}|{prompt}".encode()).hexdigest()[:24] + ".png")
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        img = _rounded(ask(prompt, account, token))
        img.save(path + ".partial", format="PNG")
        os.replace(path + ".partial", path)
    return path


def add_pictures(lesson, ask=ask_cloudflare):
    """Give each entry its `picture_path` (None = use the icon), and the lesson the credits it needs."""
    account, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    ai_on = bool(account and token)
    used = set()
    for h in lesson["hanzi"]:
        path, source = drawing_path(h.get("drawing")), "drawing"
        if not path and ai_on and h.get("picture") and h.get("medical") is False:
            source = "ai"
            try:
                path = ai_picture(h["picture"], account, token, ask)
            except PicturesOff as e:
                ai_on = False
                print(f"warning: no more AI pictures in this run, using icons ({e})", file=sys.stderr)
            except Exception as e:
                print(f"warning: no AI picture for {h['char']}, using its icon ({e})", file=sys.stderr)
        h["picture_path"] = path
        if path or h.get("icon"):
            used.add(source if path else "icon")
    sources = [s for s in ("drawing", "ai", "icon") if s in used]
    lesson["credits"] = [CREDITS[s] for s in sources]
    lesson["short_credit"] = "  ·  ".join(SHORT_CREDITS[s] for s in sources)
    return lesson


def picture_rules():
    """The part of Gemini's instructions about pictures, with the drawings it can choose from."""
    rules = """
Pictures:
- "medical" is true when the entry is a medical or anatomy term (a body part, organ, illness, symptom, examination or treatment), otherwise false.
- "picture": for a non-medical entry, describe in one short English sentence a simple scene that shows the MEANING of the hanzi or its vocab word, using concrete things to see (e.g. 学习: "a girl studying at a desk with a lamp"). Show one or two people or things, seen from close by; only a word for a group needs more. For an abstract word, show someone doing or feeling it (e.g. 好: "a smiling girl giving a thumbs up"), never the parts the character is built from. Use ages and actions to tell similar words apart (e.g. 兄: "a tall teenage boy with his arm around his little brother"). Nothing with writing in the scene: no books with visible pages, signs, posters or screens. Leave it empty for a medical entry.
- "drawing": for a medical entry, the name of the ONE drawing from the list below that correctly shows the term, the part it belongs to, or the illness or procedure itself. Prefer the most specific one, and avoid giving every entry the same drawing when a better one exists. Copy the name exactly. Leave it empty when none is correct (a wrong picture is worse than none) and for a non-medical entry.
"""
    names = "\n".join(f"  {name}: {shows}" for name, shows in drawings().items())
    return rules + ("Drawings:\n" + names + "\n" if names else 'There are no drawings, so leave "drawing" empty.\n')


def main(argv=None):
    """python -m video_maker.pictures "a girl reading a book": draw one picture, to check the Cloudflare settings."""
    argv = sys.argv[1:] if argv is None else argv
    account, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if len(argv) != 1 or not (account and token):
        print('Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN, then: python -m video_maker.pictures "a scene"',
              file=sys.stderr)
        return 2
    try:
        print(ai_picture(argv[0], account, token))
    except (PicturesOff, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
