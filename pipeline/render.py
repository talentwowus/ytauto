"""Draws a vertical Short with voiceover, captions and music."""
import math, os, random, subprocess, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1080, 1920, 30, 44100
FONT = os.path.join(os.path.dirname(__file__), "..", "assets", "Poppins-Bold.ttf")
PALETTES = [((20,10,60),(110,20,120)), ((8,8,35),(90,40,15)), ((3,22,55),(0,95,110)),
            ((40,14,30),(140,85,20)), ((5,35,25),(15,110,70))]
YELLOW, WHITE = (255,214,10), (255,255,255)

def font(s): return ImageFont.truetype(FONT, s)
def ease(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3

def wrap(text, size, width=920):
    f, rows = font(size), [""]
    for w in text.split():
        t = (rows[-1] + " " + w).strip()
        if f.getlength(t) <= width or not rows[-1]: rows[-1] = t
        else: rows.append(w)
    return rows

def fit(text, size, width=920):
    while font(size).getlength(text) > width and size > 40: size -= 4
    return size

def background(pal):
    g = np.linspace(0, 1, H)[:, None, None]
    a = (np.array(pal[0]) * (1 - g) + np.array(pal[1]) * g).astype(np.uint8)
    return Image.fromarray(np.repeat(a, W, 1), "RGB")

def frame(scene, t, bg, stars, done):
    im = bg.copy(); d = ImageDraw.Draw(im, "RGBA")
    for k in range(14):
        a = t * 18 + k * 360 / 14
        d.pieslice([-460, -200, 1540, 1800], a, a + 10, fill=(255, 255, 255, 12))
    for x, y, s in stars:
        yy = (y - t * (15 + 40 * s)) % H; r = 1 + 3 * s
        d.ellipse([x - r, yy - r, x + r, yy + r], fill=(255, 255, 255, int(60 + 120 * s)))
    p = ease(t / .4)
    if scene["n"]:
        r = 90 * p
        d.ellipse([540 - r, 300 - r, 540 + r, 300 + r], fill=YELLOW)
        d.text((540, 300), str(scene["n"]), font=font(90), anchor="mm", fill=(20, 20, 40))
    big = scene["big"]
    size = max(10, int(fit(big, 210) * (.6 + .4 * p)))
    d.text((540, 620), big, font=font(size), anchor="mm", fill=YELLOW, stroke_width=4, stroke_fill=(0, 0, 0))
    y = 900
    for i, row in enumerate(wrap(scene["text"], 74)):
        q = ease((t - .25 - i * .12) / .4)
        if q > 0:
            d.text((540, y + 40 * (1 - q)), row, font=font(74), anchor="mm", fill=WHITE + (int(255 * q),))
        y += 100
    # word-by-word caption
    words = scene["say"].split()
    weight = np.array([len(w) + (5 if w[-1] in ".,!?" else 1) for w in words], float)
    ends = np.cumsum(weight) / weight.sum() * scene["speech"]
    n = min(int(np.searchsorted(ends, t - .1)), len(words) - 1)
    g = n // 3 * 3; chunk = words[g:g + 3]; cs = fit(" ".join(chunk), 56, 900); f = font(cs)
    tw = f.getlength(" ".join(chunk)); x = 540 - tw / 2
    d.rounded_rectangle([x - 30, 1598, x + tw + 30, 1702], 30, fill=(0, 0, 0, 255))
    for j, w in enumerate(chunk):
        d.text((x, 1650), w, font=f, anchor="lm", fill=YELLOW if g + j == n else WHITE)
        x += f.getlength(w + " ")
    d.rectangle([0, 0, W * done, 12], fill=YELLOW)
    if t < .2:
        z = 1 + .08 * (1 - t / .2)
        im = im.resize((W, H), Image.BILINEAR, box=((W - W/z)/2, (H - H/z)/2, (W + W/z)/2, (H + H/z)/2))
    return im

def scenes_for(script):
    s = [{"n": 0, "big": "3 FACTS", "text": "that sound FAKE", "say": script["hook"]}]
    for i, (big, text) in enumerate(script["facts"], 1):
        s.append({"n": i, "big": big, "text": text, "say": text})
    s.append({"n": 0, "big": "1, 2 or 3?", "text": "Which one surprised you?",
              "say": "Which one surprised you? Comment one, two, or three!"})
    return s

def render(script, out, voice, model_dir):
    from kokoro_onnx import Kokoro
    tts = Kokoro(os.path.join(model_dir, "kokoro-v1.0.onnx"), os.path.join(model_dir, "voices-v1.0.bin"))
    scenes, clips = scenes_for(script), []
    for sc in scenes:
        a, rate = tts.create(sc["say"], voice=voice, speed=1.0, lang="en-gb")
        a = np.interp(np.arange(int(len(a) * SR / rate)) * rate / SR, np.arange(len(a)), a)
        clips.append(a); sc["speech"] = len(a) / SR
        sc["dur"] = round(max(sc["speech"] + 1.8, 5.2) * FPS) / FPS
    total = sum(s["dur"] for s in scenes)
    n = int(total * SR); audio = np.zeros(n)
    def add(at, sig):
        i = int(at * SR); m = min(len(sig), n - i)
        if m > 0: audio[i:i + m] += sig[:m]
    at = 0
    for sc, clip in zip(scenes, clips):
        add(at + .2, clip / max(1e-6, np.abs(clip).max()) * .8); at += sc["dur"]
    notes = [220, 261.6, 329.6, 392]
    for k in range(int(total / .42)):
        tt = np.arange(int(.4 * SR)) / SR
        add(k * .42, .04 * np.sin(2 * np.pi * notes[k % 4] * 2 * tt) * np.exp(-8 * tt))
    audio *= .92 / max(.92, np.abs(audio).max())
    rnd = random.Random(script["title"])
    bgs = [background(p) for p in rnd.sample(PALETTES, len(PALETTES))]
    stars = [(rnd.randrange(W), rnd.randrange(H), rnd.random()) for _ in range(90)]
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "a.wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((audio * 32767).astype(np.int16).tobytes())
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "22", "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "48000",
            "-c:a", "aac", "-shortest", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        start = 0
        for i, sc in enumerate(scenes):
            for j in range(round(sc["dur"] * FPS)):
                t = j / FPS
                ff.stdin.write(frame(sc, t, bgs[i % len(bgs)], stars, (start + t) / total).tobytes())
            start += sc["dur"]
        ff.stdin.close()
        if ff.wait(): raise RuntimeError("ffmpeg failed")
    return round(total, 1)
