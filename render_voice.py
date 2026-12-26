import asyncio
import json
import random
import math
import os
import shutil
import struct
import subprocess
import sys
import urllib.parse
import urllib.request
import wave

AUDIO_DIR = "audio"
os.makedirs(AUDIO_DIR, exist_ok=True)

VOICE = "ru_RU-dmitri-medium"
MODEL_DIR = os.path.expanduser("~/.local/share/piper")
MODEL_PATH = os.path.join(MODEL_DIR, f"{VOICE}.onnx")
CONFIG_PATH = os.path.join(MODEL_DIR, f"{VOICE}.onnx.json")


def ensure_model():
    if os.path.exists(MODEL_PATH) and os.path.exists(CONFIG_PATH):
        return
    os.makedirs(MODEL_DIR, exist_ok=True)
    base = "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/dmitri/medium"
    for fname in [f"{VOICE}.onnx", f"{VOICE}.onnx.json"]:
        url = f"{base}/{fname}?download=true"
        print(f"[INFO] Downloading {fname}...")
        subprocess.run(["wget", "-q", "-O", os.path.join(MODEL_DIR, fname), url], check=True)


def piper_generate(text: str, out_path: str):
    ensure_model()
    proc = subprocess.run(
        [sys.executable, "-m", "piper", "--model", MODEL_PATH, "--config", CONFIG_PATH, "--output_file", out_path],
        input=text.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", errors="ignore"))


def even_words(text: str, dur: float):
    ws = text.split()
    total = sum(len(w) for w in ws) or 1
    out, t = [], 0.0
    for w in ws:
        d = dur * len(w) / total
        out.append({"w": w, "s": t, "e": t + d})
        t += d
    return out


def gtts_fallback(text: str, out_path: str):
    q = urllib.parse.quote(text)
    url = f"https://translate.google.com/translate_tts?ie=UTF-8&tl=ru&client=tw-ob&q={q}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read()
    with open(out_path, "wb") as f:
        f.write(data)
    return len(data)


def generate_bg_music(out_wav: str, duration: float = 30.0, sr: int = 44100, hits=()):
    base = random.choice([196.0, 220.0, 246.94, 261.63, 293.66])
    ratios = [1, 1.25, 1.5, 2, 1.125, 1.667]
    seq = [base * random.choice(ratios) for _ in range(8)]
    step = random.uniform(0.24, 0.34)
    buf = []
    for i in range(int(duration * sr)):
        t = i / sr
        lt = t % step
        v = math.exp(-lt * 7) * 0.06 * math.sin(2 * math.pi * seq[int(t / step) % 8] * t)
        buf.append(v * min(1.0, t / 0.5) * min(1.0, max(0.0, duration - t)))
    for h in hits:
        for i in range(int(0.09 * sr)):
            j = int(h * sr) + i
            if j < len(buf):
                t = i / sr
                buf[j] += 0.3 * math.exp(-t * 45) * math.sin(2 * math.pi * (500 * t + 2500 * t * t))
    with wave.open(out_wav, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32767)) for v in buf))


def probe_duration(path: str) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                path,
            ],
            text=True,
        ).strip()
        return float(out)
    except Exception:
        return 5.5


async def main():
    with open("scenes.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    cursor, parts = 0.0, []

    for i, sc in enumerate(data["scenes"]):
        out_path = os.path.join(AUDIO_DIR, f"scene{i+1}.wav")
        words = []
        try:
            piper_generate(sc["text"], out_path)
            if os.path.getsize(out_path) < 1000:
                raise RuntimeError("Empty audio file")
        except Exception as e:
            print(f"[WARN] Piper failed, using Google TTS: {e}")
            out_path = os.path.join(AUDIO_DIR, f"scene{i+1}.mp3")
            gtts_fallback(sc["text"], out_path)
        dur = probe_duration(out_path)
        if not words:
            words = even_words(sc["text"], dur)
        length = min(dur, words[-1]["e"] + 0.2)
        wav = os.path.join(AUDIO_DIR, f"part{i+1}.wav")
        subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", out_path,
                               "-af", "apad", "-t", f"{length:.3f}", "-ar", "44100", "-ac", "1", wav])
        length = probe_duration(wav)
        sc["start"], sc["end"], sc["duration"] = cursor, cursor + length, length
        sc["words"] = [{"w": w["w"], "s": cursor + w["s"], "e": cursor + w["e"]} for w in words]
        cursor += length
        parts.append(f"file 'part{i+1}.wav'")
        print(f"[OK] Scene {i+1}: {length:.2f}s, {len(words)} words")

    data["totalDuration"] = cursor
    with open("scenes.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    lst = os.path.join(AUDIO_DIR, "list.txt")
    with open(lst, "w") as f:
        f.write("\n".join(parts))
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                           "-af", "highpass=f=80,equalizer=f=250:t=q:w=1:g=-3,equalizer=f=3500:t=q:w=1:g=3,treble=g=2:f=8000",
                           os.path.join(AUDIO_DIR, "voice.wav")])
    generate_bg_music(os.path.join(AUDIO_DIR, "bg_music.wav"), duration=cursor, hits=[s["start"] for s in data["scenes"][1:]])
    print(f"[OK] Total duration: {cursor:.2f}s")


if __name__ == "__main__":
    asyncio.run(main())
