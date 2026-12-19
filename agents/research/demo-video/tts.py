"""Voiceover lines for the demo video, generated offline with Kokoro (Apache-2.0, synthetic voice).

usage: python tts.py OUT_DIR   -> OUT_DIR/voice/<key>.wav and OUT_DIR/voice/durations.json
Needs kokoro-onnx + soundfile and the model files from the kokoro-onnx GitHub release
(kokoro-v1.0.int8.onnx, voices-v1.0.bin) in $KOKORO_DIR.
"""
import json
import os
import sys
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro

here = Path(__file__).parent
out = Path(sys.argv[1]) / "voice"
out.mkdir(parents=True, exist_ok=True)
model = Path(os.environ.get("KOKORO_DIR", "."))
tts = Kokoro(str(model / "kokoro-v1.0.int8.onnx"), str(model / "voices-v1.0.bin"))
voice = os.environ.get("DEMO_VOICE", "af_heart")
lines = {k: v["say"] for k, v in json.loads((here / "narration.json").read_text()).items() if k != "_"}
durations = {}
for key, text in lines.items():
    audio, rate = tts.create(text, voice=voice, speed=1.05, lang="en-us")
    sf.write(out / f"{key}.wav", audio, rate)
    durations[key] = round(len(audio) / rate, 2)
    print(f"{key:7s} {durations[key]:5.2f}s  {text[:60]}")
(out / "durations.json").write_text(json.dumps(durations, indent=1))
