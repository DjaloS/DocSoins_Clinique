"""Vidéo test 1 (9:16) : voix OpenAI, sous-titres, musique douce générée. Usage : python video1.py"""
import asyncio, os, subprocess, wave
import numpy as np
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont
from dotenv import load_dotenv
from emergentintegrations.llm.openai import OpenAITextToSpeech

load_dotenv("/app/backend/.env")
R = "/app/docs-source"
OUT = f"{R}/video/v1"
os.makedirs(OUT, exist_ok=True)
FF = imageio_ffmpeg.get_ffmpeg_exe()
NAVY, BLUE, YEL, WHITE = (11, 58, 92), (31, 95, 209), (242, 165, 22), (255, 255, 255)
FB, FM = f"{R}/fonts/Poppins-Bold.ttf", f"{R}/fonts/Poppins-Medium.ttf"
W, H = 1080, 1920
# (texte de la voix, capture, recadrage x0,y0,x1,y1)
SCENES = [
    ("Votre ordonnance signée en une minute.", None, None),
    ("Tapez les premières lettres.", "v_rx_search", (0.20, 0.70, 0.53, 0.99)),
    ("Choisissez parmi plus de 13 000 médicaments.", "v_rx_chosen", (0.20, 0.70, 0.53, 0.99)),
    ("La posologie et la quantité en boîtes se remplissent.", "v_rx_line", (0.20, 0.27, 0.57, 0.98)),
    ("Vous signez. Le PDF est prêt.", "v_rx_lines", (0.20, 0.70, 0.71, 0.95)),
    ("DocSoins. docsoins.com.", None, None),
]


def font(p, s):
    return ImageFont.truetype(p, s)


def logo(d, y, size=110):
    f = font(FB, size); wa = d.textlength("Doc", font=f); wb = d.textlength("Soins", font=f); x = (W - wa - wb) / 2
    d.text((x, y), "Doc", font=f, fill=WHITE); d.text((x + wa - 3, y), "Soins", font=f, fill=(127, 166, 240))


def wrap(d, text, f, maxw):
    lines, cur = [], ""
    for w in text.split(" "):
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) > maxw and cur:
            lines.append(cur); cur = w
        else:
            cur = t
    return lines + [cur]


def frame(i, text, shot, crop):
    im = Image.new("RGB", (W, H), NAVY); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 10], fill=YEL)
    if shot is None:
        logo(d, 700 if i == 0 else 760, 150)
        if i == 0:
            for k, ln in enumerate(wrap(d, text, font(FB, 64), 900)):
                d.text(((W - d.textlength(ln, font=font(FB, 64))) / 2, 960 + k * 84), ln, font=font(FB, 64), fill=WHITE)
        else:
            d.text(((W - d.textlength("docsoins.com", font=font(FB, 80))) / 2, 960), "docsoins.com", font=font(FB, 80), fill=YEL)
        return im
    logo(d, 90, 80)
    s = Image.open(f"{R}/shots/{shot}.png").convert("RGB")
    w, h = s.size
    s = s.crop((int(crop[0] * w), int(crop[1] * h), int(crop[2] * w), int(crop[3] * h)))
    r = min(1000 / s.width, 1180 / s.height)
    s = s.resize((int(s.width * r), int(s.height * r)), Image.LANCZOS)
    card = Image.new("RGB", (s.width + 24, s.height + 24), WHITE); card.paste(s, (12, 12))
    im.paste(card, ((W - card.width) // 2, 260 + (1180 - card.height) // 2))
    f = font(FB, 60)
    lines = wrap(d, text, f, 940)
    y0 = 1500
    d.rounded_rectangle([50, y0 - 30, W - 50, y0 + len(lines) * 80 + 20], 36, fill=(255, 255, 255))
    for k, ln in enumerate(lines):
        d.text(((W - d.textlength(ln, font=f)) / 2, y0 + k * 80), ln, font=f, fill=NAVY)
    return im


def dur(path):
    out = subprocess.run([FF, "-i", path], capture_output=True, text=True).stderr
    t = out.split("Duration: ")[1].split(",")[0].split(":")
    return int(t[0]) * 3600 + int(t[1]) * 60 + float(t[2])


def music(seconds, voice_spans, path):
    sr = 44100; t = np.arange(int(sr * seconds)) / sr
    chord = sum(np.sin(2 * np.pi * f * t) * a for f, a in [(220, .5), (277.2, .35), (329.6, .35), (440, .15)])
    chord *= 0.5 + 0.5 * np.sin(2 * np.pi * 0.08 * t)
    env = np.full_like(t, 0.10)
    for a, b in voice_spans:
        env[int(a * sr):int(b * sr)] = 0.03
    env = np.convolve(env, np.ones(sr // 4) / (sr // 4), mode="same")
    fade = np.minimum(1, np.minimum(t / 1.5, (seconds - t) / 1.5))
    y = (chord / np.max(np.abs(chord)) * env * fade * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes())


async def main():
    tts = OpenAITextToSpeech(api_key=os.environ["EMERGENT_LLM_KEY"])
    chars, parts, spans, cur, lines = 0, [], [], 0.6, []
    for i, (text, shot, crop) in enumerate(SCENES):
        mp3 = f"{OUT}/voice_{i}.mp3"
        if not os.path.exists(mp3):
            open(mp3, "wb").write(await tts.generate_speech(text=text, model="tts-1-hd", voice="onyx", speed=0.95))
            chars += len(text)
        d = dur(mp3); seg = d + 0.7
        spans.append((cur, cur + d)); parts.append((i, cur, seg, mp3)); cur += seg
        frame(i, text, shot, crop).save(f"{OUT}/frame_{i}.png")
    total = cur + 0.8
    music(total, spans, f"{OUT}/music.wav")
    with open(f"{OUT}/frames.txt", "w") as f:
        for i, start, seg, _ in parts:
            f.write(f"file 'frame_{i}.png'\nduration {seg + (0.6 if i == 0 else 0) + (0.8 if i == len(parts) - 1 else 0):.3f}\n")
        f.write(f"file 'frame_{len(parts) - 1}.png'\n")
    inputs, filt = [], []
    for k, (i, start, seg, mp3) in enumerate(parts):
        inputs += ["-i", mp3]; filt.append(f"[{k + 2}:a]adelay={int(start * 1000)}|{int(start * 1000)}[a{k}]")
    mix = "".join(f"[a{k}]" for k in range(len(parts)))
    common = [FF, "-y", "-f", "concat", "-safe", "0", "-i", f"{OUT}/frames.txt", "-i", f"{OUT}/music.wav"]
    vopt = ["-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-shortest"]
    subprocess.run(common + inputs + ["-filter_complex", ";".join(filt) + f";{mix}amix=inputs={len(parts)}:normalize=0[v];[1:a][v]amix=inputs=2:normalize=0[out]",
                                      "-map", "0:v", "-map", "[out]"] + vopt + [f"{OUT}/DocSoins_Video1_9x16.mp4"], check=True, capture_output=True)
    subprocess.run(common + ["-map", "0:v", "-map", "1:a"] + vopt + [f"{OUT}/DocSoins_Video1_9x16_sans_voix.mp4"], check=True, capture_output=True)
    print("chars", chars, "duration", round(total, 1))

asyncio.run(main())
