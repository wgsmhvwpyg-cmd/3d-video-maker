import os
import subprocess
import sys

SCENES = [
    ("scene1.mp3", "В двенадцать лет Илон Маск написал первую игру и продал её за пятьсот долларов."),
    ("scene2.mp3", "Потом он рискнул всем в интернете, продал долю в PayPal и стал миллионером."),
    ("scene3.mp3", "Но в две тысячи восьмом Tesla и SpaceX чуть не обанкротились. Все говорили: это конец!"),
    ("scene4.mp3", "Но вместо того чтобы сдаться, он запустил ракету, которая научилась возвращаться обратно!"),
    ("scene5.mp3", "И сегодня его главная мечта — построить город на Марсе. А о чём мечтаешь ты?"),
]

VOICE = "ru_RU-terra5871-medium"
MODEL_DIR = os.path.expanduser("~/.local/share/piper")
MODEL_PATH = os.path.join(MODEL_DIR, f"{VOICE}.onnx")
CONFIG_PATH = os.path.join(MODEL_DIR, f"{VOICE}.onnx.json")

def ensure_model():
    if os.path.exists(MODEL_PATH) and os.path.exists(CONFIG_PATH):
        return
    os.makedirs(MODEL_DIR, exist_ok=True)
    base = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/terra5871/medium"
    for fname in [f"{VOICE}.onnx", f"{VOICE}.onnx.json"]:
        url = f"{base}/{fname}?download=true"
        print(f"[INFO] Downloading {fname}...")
        subprocess.run(["wget", "-O", os.path.join(MODEL_DIR, fname), url], check=True)

def piper_save(text, out_path):
    ensure_model()
    proc = subprocess.run(
        [sys.executable, "-m", "piper", "--model", MODEL_PATH, "--config", CONFIG_PATH, "--output_file", out_path],
        input=text.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", errors="ignore"))
    return os.path.getsize(out_path)

if __name__ == "__main__":
    for fname, text in SCENES:
        size = piper_save(text, fname)
        print(f"[OK] {fname} ({size} bytes) via Piper TTS ({VOICE})")
