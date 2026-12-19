# Smart Tracker — STEAM Physics Motion Analysis

A desktop application for analyzing the motion of a colored ball in a recorded physics experiment. Developed in the context of the STEAM IT initiative at Al-Quds University, the project aims to make video-based experimental physics accessible to students with limited laboratory access.

**Development disclosure:** The software implementation was extensively generated using AI, consistent with the competition's AI-enabled problem-solving objective. Its actual tracking methods are conventional computer vision, not a newly trained AI model. See [AI_DISCLOSURE.md](AI_DISCLOSURE.md) for the development context and attribution.

## Features

- Import recorded video, play/pause, seek, zoom and define a tracking frame range.
- Calibrate a known length and choose the origin to convert pixels into metres.
- Select a ball color and region of interest (ROI).
- Track using contrast-enhanced CSRT and local/global HSV color recovery, with geometric checks and origin exclusion.
- Compute trajectory, radius, angular velocity, speed and radial acceleration; estimate force terms using entered masses.
- View live x(t), y(t), v(t), r(t) and trajectory plots, and export telemetry to CSV.
- Generate synthetic orbital video for repeatable tracking tests.

## Installation

Use Python 3.12 (64-bit recommended). Create a fresh virtual environment so different OpenCV distributions do not conflict. The direct dependency versions are pinned; the complete environment is not a transitive lockfile.

Windows (PowerShell, from the repository directory):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

After setup, `launch_app.bat` also launches the application on Windows. If `py -3.12` is unavailable, install Python 3.12 or use an existing Python 3.12 interpreter.

Linux/macOS (from the repository directory):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Linux may require system Qt/OpenGL libraries (e.g. `libegl1`, `libgl1`, `libxkbcommon0` on Ubuntu). The intended dependency is `opencv-contrib-python-headless` because CSRT is not available in every standard OpenCV build; PySide6 supplies the GUI. Install only one OpenCV distribution into the environment.

## Quick start with the supplied synthetic video

1. Run `main.py` and import `test_orbit.mp4` in Step 1.
2. In Step 2, draw a ruler line across five grid intervals (200 pixels) and enter a demonstration length of 0.300 m. Set the origin at the central hole, approximately (320, 240) in the original image.
3. Return to the first frame; optionally specify start/end frames in Step 3.
4. In Step 4, select **Red** and draw a tight bounding box around the ball at the right of the frame (approximately centered at (530, 240)). Click **Initialize Tracker**. Playback starts automatically.
5. Inspect live plots and export CSV in Step 5.

The supplied video is a synthetic red ball on a light grey grid; it is not an experimental recording. The demonstration length is an arbitrary scale. Default masses are not measurements from this video.

**Scientific caution:** In the GUI the mass-based angular velocity correction is active. The resulting force estimate is partly informed by the theoretical force relation, so it is not an independent test of that relation. See [Physics and numerical methods](docs/PHYSICS.md).

## Reproduction and verification

```bash
python -m unittest discover -s tests -v
python reproduce.py --verify
```

Use the virtual environment's Python for these commands (on Windows, replace `python` with `.\.venv\Scripts\python.exe` if the environment is not activated).

A seeded generator produces 450 frames of synthetic motion. The benchmark independently runs the tracker's HSV fallback detector on each frame and compares estimated centers to the prescribed noise-free spiral. In the local packaging environment, it produced:

| Metric | Result |
|---|---:|
| Frames | 450 |
| Detected frames | 447 |
| Detection coverage | 99.33% |
| Center RMSE | 0.849 px |
| Mean absolute angular velocity error | 0.0373 rad/s |

These metrics assess only the synthetic HSV detector and the uncorrected numerical pipeline, not full CSRT tracking or real laboratory accuracy. Five unit tests passed; one CSRT test was skipped because the packaging environment lacked OpenCV contrib. PySide6 was also unavailable, so GUI execution was not verified locally. A CI workflow is included to attempt these additional checks after publication.

See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) and [reference results](results/reference/metrics.json) for details.

## Repository layout

```text
.
├── main.py                     # Qt application
├── video_thread.py             # video decoding and tracking worker
├── tracker.py                  # CSRT + HSV color tracking
├── calibration.py              # pixel-to-metre conversion
├── physics.py                  # kinematic and force estimates
├── exporter.py                 # CSV export
├── widgets.py                  # interactive video widget
├── plot_canvas.py              # trajectory plot
├── time_plot_canvas.py         # time-series plots
├── generate_test_video.py      # original synthetic video generator
├── test_orbit.mp4              # supplied synthetic demo
├── BZU-logo-white.webp          # supplied optional logo
├── launch_app.bat              # Windows launcher
├── reproduce.py                # seeded synthetic benchmark
├── requirements.txt
├── tests/
├── results/reference/
├── docs/PHYSICS.md
├── AI_DISCLOSURE.md
├── REPRODUCIBILITY.md
├── CHANGELOG.md
└── .github/workflows/verify.yml
```

## Attribution and scope

This is an educational, collaborative prototype. Repository contact: Layth Al-Issa (GitHub: LaithAleissa). The complete team roster has not been supplied. The software does not replace a calibrated measurement instrument. No competition report or full real laboratory recording was provided for this archive.

The supplied university logo is optional and does not imply endorsement. Confirm permission to publish shared code and institutional imagery; remove `BZU-logo-white.webp` if authorization is unavailable (the application works without it). No open-source license has been assigned pending contributor authorization.

See [CHANGELOG.md](CHANGELOG.md) for repository-preparation changes.
