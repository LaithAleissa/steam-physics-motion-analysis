# Reproducibility and verification

## Setup

The target installation uses Python 3.12 and the pinned direct dependencies in `requirements.txt`. The local verification was performed with Python 3.13.5, NumPy 2.3.5, pandas 2.2.3, Matplotlib 3.10.8 and base OpenCV 4.13.0 (no contrib or PySide6). Consequently the proposed full pinned environment and GUI have not been tested here.

Run from the repository root using the virtual environment interpreter:

```bash
python -m unittest discover -s tests -v
python reproduce.py --verify
```

The standard library `unittest` is sufficient; no extra test framework is required.

## Synthetic benchmark

`reproduce.py` sets the NumPy random seed to 42 before calling the original generator. It writes `generated_orbit.mp4`, `synthetic_telemetry.csv` and `metrics.json` to `output/synthetic/`. A separate output directory may be selected with `--output`.

The input uses 640 × 480 pixels, 30 FPS, 15 seconds and an origin at (320,240). The prescribed radius in pixels is `180*exp(-0.08*t)+30` and the image-coordinate angle is `1.5*pi*t`. Independent Gaussian noise is added to radius (0.3 px standard deviation) and angle (0.005 rad standard deviation), followed by integer-coordinate drawing and lossy MP4 encoding. The physical scale used for demonstration is 0.3 m / 200 px. Because the physical y coordinate points upward, the reference angular velocity is negative: `-1.5*pi` rad/s.

Default HSV mode calls the existing global color search on each frame with the red preset, nominal initial ball area and center exclusion. It does not exercise CSRT, temporal recovery or the GUI's outlier filter. The benchmark measures error against the noise-free trajectory, counting detections separately from localization errors. It excludes the first five frame indices from the angular velocity error estimate to reduce warm-up effects. It uses the original physics engine without masses, avoiding theory-dependent corrections.

Verification requires all 450 frames, at least 95% detected, center RMSE at most 3 px and mean absolute angular velocity error at most 0.15 rad/s. These are synthetic regression checks chosen for this repository, not experimentally established tolerances. Video codec, platform and library differences can affect exact metrics; byte-identical video is not required. Reference metrics and telemetry from the local run are committed in `results/reference/`.

The supplied `test_orbit.mp4` is a separate original demonstration video (its original random seed is unknown). It was successfully opened and identified as 640 × 480 at 30 FPS with 450 frames. The seeded benchmark regenerates its own video rather than claiming to reproduce the original bytes.

## Additional tests

With the full requirements installed, the following optional commands exercise the hybrid tracker on synthetic video and GUI construction:

```bash
python reproduce.py --mode csrt --output output/csrt
python tests/gui_smoke.py
```

The CSRT mode uses HSV to initialize on the first frame then calls the hybrid tracker's normal update method. Its proposed `--verify` thresholds (95% coverage, 12 px RMSE, 0.6 rad/s angular velocity MAE) have not been locally validated. Start with the command above without `--verify`. The GUI smoke test constructs and closes a window using Qt's offscreen platform, not an interactive end-to-end tracking test.

## Verification status at repository preparation

| Check | Status |
|---|---|
| Python syntax compilation | Passed |
| Calibration and coordinate conversion | Passed |
| Circular kinematics and angle unwrapping | Passed |
| Mass-dependent correction | Passed |
| CSV export | Passed |
| HSV segmentation and exclusion | Passed |
| Seeded synthetic HSV benchmark | Passed |
| Supplied demo video metadata / first frame | Passed |
| CSRT unit test | Skipped (contrib unavailable) |
| Full hybrid CSRT benchmark | Not run |
| GUI construction and interaction | Not run (PySide6 unavailable) |
| Real laboratory validation | Not run; no full lab footage supplied |
| GitHub Actions | Configured, not yet run |

The CI workflow attempts dependency installation, requires CSRT availability, runs the unit suite, validates the seeded HSV benchmark and attempts GUI construction. It must be evaluated on GitHub after publishing; inclusion of a workflow does not mean it has passed.

See [docs/PHYSICS.md](docs/PHYSICS.md) for assumptions and scientific limitations. See [CHANGELOG.md](CHANGELOG.md) for portability and data-history changes. Do not claim laboratory measurement accuracy based on these synthetic checks.
