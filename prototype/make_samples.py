"""PROTOTYPE - throwaway. Answers one question:
Does a free, local Chinese voice (MeloTTS) over an ffmpeg slideshow look and sound good enough?

Run:  python prototype/make_samples.py [pictures_folder]
Out:  prototype/out/style_a_crossfade.mp4, style_b_zoom.mp4, style_c_text_cards.mp4
Needs: ffmpeg, pip install git+https://github.com/myshell-ai/MeloTTS.git, python -m unidic download
"""
import os, sys, glob, subprocess, wave, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
WORK = os.path.join(OUT, "work")
W, H = 1920, 1080
FONT = next((f for f in [
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
] if os.path.exists(f)), None)

# A short sample script, one sentence per slide.
SCRIPT = [
    "大家好，欢迎来到我的频道。",
    "今天我们来聊一聊一杯好咖啡的秘密。",
    "首先，新鲜的咖啡豆最重要。",
    "其次，水温最好在九十度左右。",
    "最后，慢慢品尝，享受这一刻。",
]

def sh(*a):
    subprocess.run(a, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def voice(sentences):
    """One wav per sentence, so each slide lasts exactly as long as its line."""
    from melo.api import TTS
    m = TTS(language="ZH", device="cpu")
    spk = m.hps.data.spk2id["ZH"]
    files = []
    for i, s in enumerate(sentences):
        f = os.path.join(WORK, f"line{i}.wav")
        m.tts_to_file(s, spk, f, speed=1.0)
        files.append(f)
    return files

def seconds(wav):
    with wave.open(wav) as w:
        return w.getnframes() / w.getframerate() + 0.4  # small pause after each line

def placeholder_pictures(n):
    """Coloured stand-in 'photos' when no pictures folder is given."""
    colours = ["0x6F4E37", "0xC8A27A", "0x3B2F2F", "0xA67B5B", "0x4B3621"]
    files = []
    for i in range(n):
        f = os.path.join(WORK, f"pic{i}.png")
        sh("ffmpeg", "-y", "-f", "lavfi", "-i",
           f"gradients=s={W}x{H}:c0={colours[i % 5]}:c1=0xF5F5DC:x0=0:y0=0:x1={W}:y1={H}:d=1",
           "-frames:v", "1", f)
        files.append(f)
    return files

def esc(t):
    return t.replace(":", r"\:").replace("'", r"\'")

def caption(text, size=56):
    return (f"drawtext=fontfile='{FONT}':text='{esc(text)}':fontcolor=white:fontsize={size}:"
            f"box=1:boxcolor=black@0.55:boxborderw=24:x=(w-text_w)/2:y=h-text_h-90")

def clip(i, src, dur, style, text):
    f = os.path.join(WORK, f"{style}_{i}.mp4")
    frames = int(dur * 30)
    if style == "c":  # text card: big centred line, no picture
        vf = (f"drawtext=fontfile='{FONT}':text='{esc(text)}':fontcolor=0x3B2F2F:fontsize=84:"
              f"x=(w-text_w)/2:y=(h-text_h)/2")
        sh("ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0xF5EBDD:s={W}x{H}:d={dur}:r=30",
           "-vf", vf, "-pix_fmt", "yuv420p", f)
        return f
    fit = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if style == "b":  # slow zoom (Ken Burns)
        vf = (f"{fit},scale={W*2}:{H*2},zoompan=z='min(zoom+0.0008,1.15)':d={frames}:"
              f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30,{caption(text)}")
    else:             # plain picture with fade in/out
        vf = f"{fit},fps=30,fade=t=in:d=0.4,fade=t=out:st={max(dur-0.4,0)}:d=0.4,{caption(text)}"
    sh("ffmpeg", "-y", "-loop", "1", "-t", str(dur), "-i", src, "-vf", vf,
       "-frames:v", str(frames), "-pix_fmt", "yuv420p", f)
    return f

def build(style, name, pics, wavs, durs):
    clips = [clip(i, pics[i % len(pics)], d, style, SCRIPT[i]) for i, d in enumerate(durs)]
    lst = os.path.join(WORK, f"{style}.txt")
    open(lst, "w").write("".join(f"file '{c}'\n" for c in clips))
    # pad each line with silence to match its slide, then join
    alst = os.path.join(WORK, "audio.txt")
    padded = []
    for i, (w, d) in enumerate(zip(wavs, durs)):
        p = os.path.join(WORK, f"pad{i}.wav")
        sh("ffmpeg", "-y", "-i", w, "-af", f"apad=whole_dur={d}", "-ar", "44100", "-ac", "1", p)
        padded.append(p)
    open(alst, "w").write("".join(f"file '{p}'\n" for p in padded))
    out = os.path.join(OUT, name)
    sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-f", "concat", "-safe", "0", "-i", alst,
       "-c:v", "libx264", "-c:a", "aac", "-shortest", out)
    print("made", out)

def main():
    os.makedirs(WORK, exist_ok=True)
    assert FONT, "No Chinese font found; install fonts-wqy-zenhei or fonts-noto-cjk"
    folder = sys.argv[1] if len(sys.argv) > 1 else None
    pics = sorted(sum((glob.glob(os.path.join(folder, e)) for e in ("*.jpg", "*.jpeg", "*.png")), [])) if folder else []
    pics = pics or placeholder_pictures(len(SCRIPT))
    wavs = voice(SCRIPT)
    durs = [seconds(w) for w in wavs]
    build("a", "style_a_crossfade.mp4", pics, wavs, durs)
    build("b", "style_b_zoom.mp4", pics, wavs, durs)
    build("c", "style_c_text_cards.mp4", pics, wavs, durs)
    shutil.rmtree(WORK, ignore_errors=True)

if __name__ == "__main__":
    main()
