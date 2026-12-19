import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from calibration import Calibration
from physics import PhysicsEngine
from exporter import export_to_csv
from tracker import HybridColorTracker


class CoreTests(unittest.TestCase):
    def test_calibration_roundtrip(self):
        c = Calibration()
        c.set_ruler(200, 0.3)
        c.set_origin(320, 240)
        np.testing.assert_allclose(c.to_physical(420, 140), (0.15, 0.15))
        np.testing.assert_allclose(c.to_pixel(0.15, 0.15), (420, 140))
        self.assertTrue(c.is_ruler_calibrated and c.is_origin_calibrated)

    def test_circular_kinematics_across_angle_wrap(self):
        p = PhysicsEngine(5)
        for t in np.arange(0, 4, 0.01):
            data = p.add_point(t, 0.2 * np.cos(2*t), 0.2 * np.sin(2*t))
        self.assertAlmostEqual(data["omega_rad_s"], 2.0, places=8)
        self.assertAlmostEqual(data["v_m_s"], 0.4, places=8)
        self.assertAlmostEqual(data["ac_m_s2"], 0.8, places=8)

    def test_mass_correction_is_model_dependent(self):
        p = PhysicsEngine(5)
        raw = PhysicsEngine(5)
        for t in np.arange(0, 1, 0.05):
            x, y = 0.2 * np.cos(2*t), 0.2 * np.sin(2*t)
            a = p.add_point(t, x, y, m_ball=0.05, M_hang=0.2)
            b = raw.add_point(t, x, y)
        expected = 0.8 * 2 + 0.2 * np.sqrt(0.2 * 9.81 / (0.05 * 0.2))
        self.assertAlmostEqual(a["omega_rad_s"], expected, places=8)
        self.assertAlmostEqual(b["omega_rad_s"], 2, places=8)
        p.clear()
        self.assertEqual(p.get_latest_data(), {})

    def test_export_schema_and_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "telemetry.csv"
            self.assertTrue(export_to_csv([{"frame": 2, "time_s": 0.1,
                                           "F_c_N": 1.2, "F_g_N": 2.0}], str(path)))
            table = pd.read_csv(path)
            self.assertEqual(len(table.columns), 11)
            self.assertEqual(table.iloc[0]["F_c_N"], 1.2)
            self.assertEqual(table.iloc[0]["F_g_N"], 2.0)

    def test_red_hsv_and_exclusion_zone(self):
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        cv2.circle(frame, (100, 120), 12, (0, 0, 255), -1)
        cv2.circle(frame, (220, 120), 12, (0, 0, 255), -1)
        tracker = HybridColorTracker("CSRT", "red")
        tracker.expected_area = 450
        tracker.add_exclusion_zone(220, 120, 40)
        x, y, w, h = tracker._hsv_search(frame, 160, 120, 160)
        np.testing.assert_allclose([x+w/2, y+h/2], [100,120], atol=1)

    def test_csrt_factory_if_available(self):
        tracker = HybridColorTracker("CSRT", "red")
        try:
            tracker._create_base_tracker()
        except AttributeError:
            self.skipTest("OpenCV contrib CSRT is not installed")
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        cv2.circle(frame, (100, 120), 12, (0, 0, 255), -1)
        self.assertTrue(tracker.init(frame, (88,108,24,24)))
        new = np.zeros_like(frame)
        cv2.circle(new, (103, 120), 12, (0, 0, 255), -1)
        found, (x,y,w,h) = tracker.update(new)
        self.assertTrue(found)
        np.testing.assert_allclose([x+w/2,y+h/2], [103,120], atol=6)


if __name__ == "__main__":
    unittest.main()
