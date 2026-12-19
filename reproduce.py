"""Reproduce a deterministic synthetic tracking/kinematics benchmark."""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np
from calibration import Calibration
from generate_test_video import create_synthetic_video
from physics import PhysicsEngine
from tracker import HybridColorTracker


def benchmark(video, output, mode="hsv"):
    """HSV tests the fallback detector; CSRT tests the full hybrid tracker."""
    cv2.setNumThreads(1)
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise RuntimeError(f"Cannot open {video}")
    tracker = HybridColorTracker("CSRT", "red")
    tracker.expected_area = 24 * 24 * 0.75
    tracker.add_exclusion_zone(320, 240, 50)
    calibration = Calibration()
    calibration.set_ruler(200, 0.3)
    calibration.set_origin(320, 240)
    physics = PhysicsEngine()
    errors, omega_errors, rows = [], [], []
    frame_index = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            t = frame_index / 30.0
            r = 180 * np.exp(-0.08 * t) + 30
            theta = 1.5 * np.pi * t
            truth = np.array([320 + r * np.cos(theta), 240 + r * np.sin(theta)])
            if mode == "hsv" or frame_index == 0:
                # The clean first frame provides a known target for initialization.
                bbox = tracker._hsv_search(frame, 320, 240, pad=740)
                if mode == "csrt":
                    if bbox is None:
                        raise RuntimeError("Initial target missing")
                    tracker.init(frame, bbox)
            else:
                found, bbox = tracker.update(frame)
                if not found:
                    bbox = None
            if bbox is not None:
                x, y, w, h = bbox
                center = np.array([x + w / 2, y + h / 2])
                errors.append(float(np.linalg.norm(center - truth)))
                xm, ym = calibration.to_physical(*center)
                data = physics.add_point(t, xm, ym)  # No theoretical force correction.
                if frame_index >= 5:
                    omega_errors.append(abs(data["omega_rad_s"] + 1.5 * np.pi))
                rows.append(dict(frame=frame_index, **data))
            frame_index += 1
    finally:
        capture.release()
    if not errors or not omega_errors:
        raise RuntimeError("Not enough detections")
    report = {
        "mode": mode,
        "frames": frame_index,
        "detected": len(errors),
        "coverage": len(errors) / frame_index,
        "mean_center_error_px": float(np.mean(errors)),
        "rmse_center_px": float(np.sqrt(np.mean(np.square(errors)))),
        "mean_abs_omega_error_rad_s": float(np.mean(omega_errors)),
        "opencv_version": cv2.__version__,
        "numpy_version": np.__version__,
        "note": "Against the noise-free prescribed trajectory, not real laboratory measurements."
    }
    output.mkdir(parents=True, exist_ok=True)
    # Write only measured/derived columns, not invented zero force values.
    import csv
    with (output / "synthetic_telemetry.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (output / "metrics.json").write_text(json.dumps(report, indent=2) + "\\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["hsv", "csrt"], default="hsv")
    parser.add_argument("--output", type=Path, default=Path("output") / "synthetic")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    video = args.output / "generated_orbit.mp4"
    np.random.seed(42)
    create_synthetic_video(str(video))
    report = benchmark(video, args.output, args.mode)
    print(json.dumps(report, indent=2))
    if args.verify:
        # Tolerances rather than exact byte equality across codecs/platforms.
        assert report["frames"] == 450, report
        assert report["coverage"] >= 0.95, report
        assert report["rmse_center_px"] <= (3.0 if args.mode == "hsv" else 12.0), report
        assert report["mean_abs_omega_error_rad_s"] <= (0.15 if args.mode == "hsv" else 0.6), report
        print("Synthetic validation passed.")


if __name__ == "__main__":
    main()
