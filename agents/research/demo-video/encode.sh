#!/bin/sh
# Encode the frames record.cjs wrote into H.264 MP4s that play everywhere:
#   OUT_DIR/gmr-hsc-demo.mp4        captions only
#   OUT_DIR/gmr-hsc-demo-voice.mp4  captions + voiceover, when OUT_DIR/voice and cues.json exist
# usage: sh agents/research/demo-video/encode.sh OUT_DIR   (DEMO_FPS must match record.cjs)
set -eu
DIR=${1:-runs/demo-video}
ffmpeg -y -hide_banner -loglevel error -framerate "${DEMO_FPS:-30}" -i "$DIR/frames/f%06d.jpg" \
  -vf "format=yuv420p" -c:v libx264 -preset slow -crf 22 -movflags +faststart "$DIR/gmr-hsc-demo.mp4"
ls -la "$DIR/gmr-hsc-demo.mp4"
[ -f "$DIR/cues.json" ] && [ -d "$DIR/voice" ] || exit 0
# Place each voice line at the time its caption appeared, mix, and mux with the video.
python3 - "$DIR" <<'PY'
import json, subprocess, sys
from pathlib import Path
d = Path(sys.argv[1]); cues = [c for c in json.loads((d / "cues.json").read_text()) if (d / "voice" / f"{c[0]}.wav").is_file()]
cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(d / "gmr-hsc-demo.mp4")]
parts = []
for i, (k, t) in enumerate(cues):
    cmd += ["-i", str(d / "voice" / f"{k}.wav")]
    ms = int(round((t + 0.25) * 1000))
    parts.append(f"[{i + 1}:a]aresample=48000,adelay={ms}|{ms}[a{i}]")
mix = "".join(f"[a{i}]" for i in range(len(cues)))
graph = ";".join(parts) + f";{mix}amix=inputs={len(cues)}:normalize=0,loudnorm=I=-16:TP=-1.5,apad[out]"
cmd += ["-filter_complex", graph, "-map", "0:v", "-map", "[out]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
        "-shortest", "-movflags", "+faststart", str(d / "gmr-hsc-demo-voice.mp4")]
subprocess.run(cmd, check=True)
PY
ls -la "$DIR/gmr-hsc-demo-voice.mp4"
