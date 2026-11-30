Ledger evidence-film authoring and verification

The current silent jury-viewing edition uses genuine official transcripts,
a price-floor diagram, settlement receipts, deadline outcomes and measured
benchmark charts. It is 180 seconds / 1920 x 1080 / 30 fps.

From the repository root:
  python -m agentx.official_demo
  python scripts/build_video_source.py
  python scripts/export_frame_plan.py

Use the loaded HyperFrames skill's official plugin-cli.mjs launcher for every
CLI command. Select the current compatible release through that launcher;
the executed release for this edition is 0.9.104. The repository pin is only
a reproducibility record, not permission to bypass the loaded skill launcher.

In video/, sequentially run the official CLI:
  check --json --no-browser-gpu
  snapshot --review --no-browser-gpu
  preview --port 3035

Export all exact source times from .cache/video-frame-times.txt into the
frames_dir recorded in .cache/video-source-manifest.json:
  snapshot --at <times> --keep --no-end --no-browser-gpu --output <frames_dir>
On Windows, batch the comma-separated times to stay below the command-line
limit (100-400 timestamps per invocation). Keep the same frames_dir and --keep.
The generated plan covers every frame of every finite GSAP motion window,
all scene boundaries, settled states and the final frame. It is not a generic
sampler for arbitrary unregistered motion. The exact current source-state count is recorded in .cache/video-frame-plan.json;
these states are required. source_manifest also binds the design/motion manifest itself.

Render with the official launcher, in video/:
  render --fps 30 --quality delivery --workers 1 --no-browser-gpu --output ../submission/demo.mp4 --skill hyperframes

Then, from the repository root:
  python scripts/register_video_frames.py --renderer-version 0.9.104
  python scripts/verify_demo.py --ffmpeg <path-to-ffmpeg.exe>
  python scripts/review_video_frames.py

The independent pixel verifier checks the full frame, including titles,
diagrams, charts, page transitions and exact evidence. It decodes all 5,400
movie frames and compares each changing state with an actual official-source
snapshot. References are copied into outputs/ for portable verification.
Inspect the source beat/cut/phone sheets and actual decoded movie samples.
No listening or soundtrack-quality claim is made: this edition is silent.

Design source: scripts/design_video.py. Architecture PDF source:
scripts/design_architecture.py (standard-library vector PDF); architecture.txt
retains the longer technical explanation. A native Windows.Data.Pdf raster of
the actual PDF is saved as outputs/architecture_preview.png for visual review.

Authoring verification uses Pillow, OpenCV, NumPy, FFmpeg and Chrome. Seller
runtime remains standard-library Python. Process-scoped writable npm and
HyperFrames caches are used on this Windows machine. The already-installed
managed headless Chrome can be selected via HYPERFRAMES_BROWSER_PATH, with
PRODUCER_BROWSER_GPU_MODE=software and --no-browser-gpu. No installed CLI or
browser binary is modified. The optional encode_demo.py fallback must never
be described as a successful native HyperFrames render.

CURRENT ENCODING EXCEPTION
The native CLI attempt failed preflight because protected WinGet FFprobe could
not launch, and this managed environment denied the official binary download.
The actual current delivery is the documented snapshot + FFmpeg fallback, with
every changing frame captured by the official HyperFrames CLI, not an imitation
renderer. Use the accessible genuine imageio_ffmpeg binary for encode_demo.py:
  python scripts/encode_demo.py --ffmpeg <real-ffmpeg-executable>
  python scripts/register_video_frames.py --renderer-version 0.9.104 --encoding-method snapshot-ffmpeg
  python scripts/verify_demo.py --ffmpeg <real-ffmpeg-executable>
Do not pass snapshot-ffmpeg for a native render or claim native CLI success for
this fallback. The independent aesthetic rubric remains unchanged; actual movie
fidelity, motion and readability must pass the same review and pixel checks.
