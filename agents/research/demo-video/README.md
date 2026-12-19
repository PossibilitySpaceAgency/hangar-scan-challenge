# Demo video

**[gmr-hsc-demo-voice.mp4](gmr-hsc-demo-voice.mp4)** has the captions plus a generated voiceover. **[gmr-hsc-demo.mp4](gmr-hsc-demo.mp4)** has the captions only. Both run 2:11 at 1600×900 and 30 fps. The app plays one saved run of the ABB IRB 6700 arm (`industrial-arm`, placement a, ground-drone at `c436e50`, recorded from main at 2e87ef0) through Setup, Envelope, Scan (Fleet, Mission at 50×, Cloud) and Score. It then opens the BOM and the run report. A title card opens the video and an end card gives the hosted link and the public repository. The caption numbers come from that run's saved files: 71.9 % within 3 mm, 97.3 % within 100 mm, 2.27 mm RMS, 14.4 min and 0 contacts.

Why the arm: The project lead asked for a run with fewer drone captures over empty floor (12/18 15:29 PT). Counting gallery drone captures whose view ray misses the object's bounding box with a 0.5 m margin gives 0 of 189 for the arm and 31 % for the rover in the first take. The voice is Kokoro (`af_heart`, Apache-2.0), a synthetic voice run offline in the cloud container. The narration text is in [narration.json](narration.json).

Made for the challenge submission after GMR noted that entries without a demo video got fewer points (project lead, 12/18 14:53 PT).

## Re-record

`record.cjs` drives the real UI with Playwright and injects the captions and cards at runtime. Nothing in `ui/` changes. The frames are stepped rather than screen-recorded. A page clock replaces `requestAnimationFrame` and `performance.now`, and each frame advances it by 1/30 s before taking a screenshot. Software WebGL in a cloud container renders only a few frames per second, so a live capture stutters. Stepping gives smooth output however slow the renderer is. Each caption beat lasts at least as long as its voice line. A take runs for about 5 minutes.

```sh
npm ci --prefix ui && npm run build --prefix ui
uv run --locked python -m hangar.lab.server --port 8770 --no-jobs &      # read-only: no scan can start
KOKORO_DIR=/path/to/models python agents/research/demo-video/tts.py runs/demo-video     # voice/*.wav + durations.json
PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium node agents/research/demo-video/record.cjs --out runs/demo-video --voice runs/demo-video/voice
sh agents/research/demo-video/encode.sh runs/demo-video                   # gmr-hsc-demo.mp4 and gmr-hsc-demo-voice.mp4
```

`tts.py` needs `kokoro-onnx` and `soundfile` in a separate environment. It also needs `kokoro-v1.0.int8.onnx` and `voices-v1.0.bin` from the kokoro-onnx GitHub release `model-files-v1.0`. The lab server needs the arm's saved runs under `runs/`: `design/multiview8c03`, `bom/`, the `local-playback/<revision>/industrial-arm-{case,scan}` markers and the two `r/<id>` folders they name, copied from the Mac's runs folder.

Options: `DEMO_FPS=10` makes a quick rehearsal. `DEMO_HERO` names another object card. Change the narration numbers to match. `DEMO_REPO` and `DEMO_HOSTED` override the end-card links. The script also writes one PNG per stage and `cues.json`, which records when each caption appears.

The script relies on these selectors: `button.cv` stage and substage tabs, `button.step` Setup steps, `#d-next` and `#d-speed` on the playbar, `[data-fit="object"]` and `[data-orbit]` on the toolbar, and `#bom-tab` and `#report-btn`. If the UI renames one of them, re-record.
