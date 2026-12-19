import cv2
import numpy as np


class HybridColorTracker:
    """
    Robust tracker for a colored ball on a dark background.
    Works with any of 8 color presets: blue, white/grey, red, orange,
    yellow, green, purple, pink.

    Strategy:
      1. Primary:    OpenCV CSRT on CLAHE-enhanced frame
      2. Fallback-1: HSV color search in velocity-predicted window
      3. Fallback-2: Global HSV search across the full frame

    Guards applied at every stage:
      - Color content check  (bbox must contain enough target-color pixels)
      - Circularity filter   (reject strings, borders, ruler etc.)
      - Size consistency     (reject objects much bigger/smaller than the ROI)
      - Border exclusion     (ignore near-edge timestamp overlays / phone frames)
    """

    # ------------------------------------------------------------------ #
    # Per-color HSV tuning presets.                                        #
    # For colors that wrap in HSV (red) supply lower_hsv2 / upper_hsv2.  #
    # ------------------------------------------------------------------ #
    COLOR_PRESETS = {
        # ── Primary colour used in the lab (bright blue ball on dark table) ──
        "blue": {
            "lower_hsv":      np.array([90,  70,  40]),
            "upper_hsv":      np.array([135, 255, 255]),
            "color_ratio_min": 0.06,
            "min_area":        100,
            "size_ratio_min":  0.30,
            "size_ratio_max":  3.5,
            "circularity_min": 0.50,
            "max_local_fails": 5,
        },

        # ── White / silver-grey small fast ball ──────────────────────────
        # Any hue, very low saturation, mid-to-high brightness.
        # Covers pure white → mid-grey; stops short of near-black.
        "white_grey": {
            "lower_hsv":       np.array([0,   0,   90]),
            "upper_hsv":       np.array([179, 55, 255]),
            "color_ratio_min": 0.04,   # lenient — small ball = few pixels
            "min_area":        15,     # ball is described as "way smaller"
            "size_ratio_min":  0.10,
            "size_ratio_max":  6.0,
            "circularity_min": 0.35,   # fast → motion-blurred → less circular
            "max_local_fails": 3,      # trigger global search sooner for fast ball
        },

        # ── Red ball (HSV wraps: low-hue AND high-hue) ───────────────────
        "red": {
            "lower_hsv":       np.array([0,   100, 60]),
            "upper_hsv":       np.array([10,  255, 255]),
            "lower_hsv2":      np.array([165, 100, 60]),   # second red lobe
            "upper_hsv2":      np.array([179, 255, 255]),
            "color_ratio_min": 0.06,
            "min_area":        60,
            "size_ratio_min":  0.20,
            "size_ratio_max":  4.0,
            "circularity_min": 0.45,
            "max_local_fails": 5,
        },

        # ── Orange ball ──────────────────────────────────────────────────
        "orange": {
            "lower_hsv":       np.array([8,   120, 60]),
            "upper_hsv":       np.array([22,  255, 255]),
            "color_ratio_min": 0.06,
            "min_area":        60,
            "size_ratio_min":  0.20,
            "size_ratio_max":  4.0,
            "circularity_min": 0.45,
            "max_local_fails": 5,
        },

        # ── Yellow ball ──────────────────────────────────────────────────
        "yellow": {
            "lower_hsv":       np.array([22, 120, 80]),
            "upper_hsv":       np.array([38, 255, 255]),
            "color_ratio_min": 0.06,
            "min_area":        60,
            "size_ratio_min":  0.20,
            "size_ratio_max":  4.0,
            "circularity_min": 0.45,
            "max_local_fails": 5,
        },

        # ── Green ball ───────────────────────────────────────────────────
        "green": {
            "lower_hsv":       np.array([40, 60, 40]),
            "upper_hsv":       np.array([85, 255, 255]),
            "color_ratio_min": 0.06,
            "min_area":        60,
            "size_ratio_min":  0.20,
            "size_ratio_max":  4.0,
            "circularity_min": 0.45,
            "max_local_fails": 5,
        },

        # ── Purple / violet ball ─────────────────────────────────────────
        "purple": {
            "lower_hsv":       np.array([130, 60, 40]),
            "upper_hsv":       np.array([155, 255, 255]),
            "color_ratio_min": 0.06,
            "min_area":        60,
            "size_ratio_min":  0.20,
            "size_ratio_max":  4.0,
            "circularity_min": 0.45,
            "max_local_fails": 5,
        },

        # ── Pink ball ────────────────────────────────────────────────────
        "pink": {
            "lower_hsv":       np.array([155, 50, 80]),
            "upper_hsv":       np.array([175, 255, 255]),
            "color_ratio_min": 0.06,
            "min_area":        60,
            "size_ratio_min":  0.20,
            "size_ratio_max":  4.0,
            "circularity_min": 0.45,
            "max_local_fails": 5,
        },
    }

    def __init__(self, tracker_type: str = "CSRT", ball_color: str = "blue"):
        self.tracker_type = tracker_type.upper()
        self.ball_color = ball_color.lower() if ball_color.lower() in self.COLOR_PRESETS else "blue"
        self.preset = self.COLOR_PRESETS[self.ball_color]
        self.base_tracker = None

        # State
        self.bbox = None
        self.last_known_bbox = None
        self.position_history = []
        self.expected_area    = None
        self.consecutive_failures = 0
        self.HISTORY_SIZE      = 6
        self.MAX_LOCAL_FAILURES = self.preset["max_local_fails"]

        # HSV targets from preset
        self.lower_target  = self.preset["lower_hsv"]
        self.upper_target  = self.preset["upper_hsv"]
        self.lower_target2 = self.preset.get("lower_hsv2")   # only for red
        self.upper_target2 = self.preset.get("upper_hsv2")

        # Exclusion zones: list of (cx, cy, radius) — tracker will never lock here
        self._exclusion_zones = []

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def add_exclusion_zone(self, cx: float, cy: float, radius: float = 50.0):
        """Register a circular region the tracker must never lock onto.
        Typical use: pass the origin marker pixel position so the tracker
        ignores the centre hole even when it is the same colour as the ball."""
        self._exclusion_zones.append((cx, cy, radius))

    def _is_excluded(self, fcx: float, fcy: float) -> bool:
        """Return True if (fcx, fcy) falls inside any registered exclusion zone."""
        for ex_cx, ex_cy, r in self._exclusion_zones:
            if (fcx - ex_cx) ** 2 + (fcy - ex_cy) ** 2 <= r * r:
                return True
        return False

    def _create_base_tracker(self):
        for fn in [
            lambda: cv2.TrackerCSRT.create() if self.tracker_type == "CSRT" else
                    cv2.TrackerKCF.create()  if self.tracker_type == "KCF"  else
                    cv2.TrackerMIL.create(),
            lambda: cv2.TrackerCSRT_create() if self.tracker_type == "CSRT" else
                    cv2.TrackerKCF_create()  if self.tracker_type == "KCF"  else
                    cv2.TrackerMIL_create(),
            lambda: cv2.legacy.TrackerCSRT_create() if self.tracker_type == "CSRT" else
                    cv2.legacy.TrackerKCF_create()   if self.tracker_type == "KCF"  else
                    cv2.legacy.TrackerMIL_create(),
        ]:
            try:
                t = fn()
                if t is not None:
                    return t
            except (AttributeError, cv2.error):
                pass
        raise AttributeError(f"Cannot create base tracker '{self.tracker_type}'")

    def _predict_center(self):
        """Constant-velocity prediction from last two positions."""
        if len(self.position_history) >= 2:
            p1, p2 = self.position_history[-2], self.position_history[-1]
            return p2[0] + (p2[0] - p1[0]), p2[1] + (p2[1] - p1[1])
        if self.last_known_bbox:
            x, y, w, h = self.last_known_bbox
            return x + w / 2, y + h / 2
        return None, None

    def _record(self, cx, cy):
        self.position_history.append((cx, cy))
        if len(self.position_history) > self.HISTORY_SIZE:
            self.position_history.pop(0)

    def _max_step(self):
        """Generous 2.5× recent velocity; higher floor for fast/small balls."""
        if len(self.position_history) >= 2:
            vx = self.position_history[-1][0] - self.position_history[-2][0]
            vy = self.position_history[-1][1] - self.position_history[-2][1]
            speed = (vx**2 + vy**2) ** 0.5
            floor = 200 if self.ball_color == "white_grey" else 120
            return max(floor, speed * 2.5)
        return 350 if self.ball_color == "white_grey" else 250

    def _color_mask(self, hsv_img):
        """Return a binary mask for the target color, handling HSV wrap for red."""
        mask = cv2.inRange(hsv_img, self.lower_target, self.upper_target)
        if self.lower_target2 is not None:
            mask2 = cv2.inRange(hsv_img, self.lower_target2, self.upper_target2)
            mask = cv2.bitwise_or(mask, mask2)
        return mask

    def _score_contour(self, c, frame_shape=None):
        """Return (area, circularity, bbox) or None if the contour is rejected."""
        area = cv2.contourArea(c)
        if area < self.preset["min_area"]:
            return None

        bbox = cv2.boundingRect(c)
        x, y, w, h = bbox

        # Border exclusion — drop anything too close to the frame edge
        if frame_shape is not None:
            fh, fw = frame_shape[:2]
            BORDER = 30
            if x < BORDER or y < BORDER or (x + w) > (fw - BORDER) or (y + h) > (fh - BORDER):
                return None

        # Aspect ratio: a ball should be roughly square
        aspect = w / max(h, 1)
        if aspect < 0.3 or aspect > 3.0:
            return None

        # Size consistency relative to ROI at init
        if self.expected_area is not None:
            ratio = area / self.expected_area
            if ratio < self.preset["size_ratio_min"] or ratio > self.preset["size_ratio_max"]:
                return None

        # Circularity: 4π·A / P² — perfect circle = 1.0
        perimeter = cv2.arcLength(c, True)
        if perimeter < 1:
            return None
        circularity = 4 * np.pi * area / (perimeter ** 2)
        if circularity < self.preset["circularity_min"]:
            return None

        return area, circularity, bbox

    def _hsv_search(self, frame, cx, cy, pad):
        """
        Search for the ball by color inside a window centred at (cx,cy) ± pad.
        Returns best (x,y,w,h) in full-frame coords, or None.
        """
        h_img, w_img = frame.shape[:2]
        x1 = max(0, int(cx - pad))
        y1 = max(0, int(cy - pad))
        x2 = min(w_img, int(cx + pad))
        y2 = min(h_img, int(cy + pad))

        if x2 <= x1 or y2 <= y1:
            return None

        roi_img = frame[y1:y2, x1:x2]
        hsv = cv2.cvtColor(roi_img, cv2.COLOR_BGR2HSV)
        mask = self._color_mask(hsv)

        # Morphological clean-up
        k = np.ones((3, 3), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
        mask = cv2.dilate(mask, k, iterations=1)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        best, best_score = None, -1
        for c in contours:
            c_full = c + np.array([[[x1, y1]]])
            scored = self._score_contour(c_full, frame.shape)
            if scored is None:
                continue
            area, circ, (tx, ty, tw, th) = scored

            fcx, fcy = tx + tw / 2, ty + th / 2
            dist = ((fcx - cx) ** 2 + (fcy - cy) ** 2) ** 0.5
            if dist > pad * 1.2:
                continue

            # Skip if this candidate is inside a registered exclusion zone
            if self._is_excluded(fcx, fcy):
                continue

            size_score = 1.0 - abs(1.0 - (area / max(self.expected_area or area, 1)))
            score = circ * 0.6 + max(0, size_score) * 0.4
            if score > best_score:
                best_score = score
                best = (tx, ty, tw, th)

        return best

    def _enhance_frame(self, frame):
        """CLAHE contrast enhancement on the Value channel — helps CSRT in dark scenes."""
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
        hsv[:, :, 2] = clahe.apply(hsv[:, :, 2])
        return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)

    def _verify_bbox_color(self, frame, bbox):
        """True if the bbox region contains enough target-color pixels (handles motion blur)."""
        x, y, w, h = [int(v) for v in bbox]
        h_img, w_img = frame.shape[:2]
        x = max(0, x); y = max(0, y)
        x2 = min(w_img, x + w); y2 = min(h_img, y + h)
        if x2 <= x or y2 <= y:
            return False
        roi = frame[y:y2, x:x2]
        hsv_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = self._color_mask(hsv_roi)
        ratio = np.sum(mask > 0) / max(1, mask.size)
        return ratio > self.preset["color_ratio_min"]

    def _reinit_base(self, frame, bbox):
        self.base_tracker = self._create_base_tracker()
        enhanced = self._enhance_frame(frame)
        self.base_tracker.init(enhanced, bbox)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def init(self, frame, roi):
        roi = tuple(int(v) for v in roi)
        x, y, w, h = roi
        self.bbox = roi
        self.last_known_bbox = roi
        self.expected_area = w * h * 0.75      # π/4 ≈ 0.75 for circle in bbox
        self.position_history = [(x + w / 2, y + h / 2)]
        self.consecutive_failures = 0

        self.base_tracker = self._create_base_tracker()
        enhanced = self._enhance_frame(frame)
        self.base_tracker.init(enhanced, roi)
        return True

    def update(self, frame):
        enhanced = self._enhance_frame(frame)

        # ── Stage 1: CSRT on contrast-enhanced frame ──────────────────
        if self.base_tracker is not None:
            ok, raw = self.base_tracker.update(enhanced)
            if ok:
                x, y, w, h = [int(v) for v in raw]
                cx_c, cy_c = x + w / 2, y + h / 2
                area_ok  = not self.expected_area or (0.15 < (w * h) / self.expected_area < 8.0)
                color_ok = self._verify_bbox_color(frame, (x, y, w, h))
                excl_ok  = not self._is_excluded(cx_c, cy_c)  # reject if on origin marker
                if area_ok and color_ok and excl_ok:
                    self.bbox = (x, y, w, h)
                    self.last_known_bbox = self.bbox
                    self._record(cx_c, cy_c)
                    self.consecutive_failures = 0
                    return True, self.bbox
                ok = False  # CSRT drifted or locked on excluded zone — fall through

        # ── Stage 2: local HSV search around predicted position ───────
        pred_cx, pred_cy = self._predict_center()
        max_step  = self._max_step()
        local_pad = max_step + 80

        if pred_cx is not None:
            result = self._hsv_search(frame, pred_cx, pred_cy, pad=local_pad)
            if result is not None:
                self.bbox = result
                self.last_known_bbox = result
                x, y, w, h = result
                self._record(x + w / 2, y + h / 2)
                self._reinit_base(frame, result)
                self.consecutive_failures = 0
                return True, result

        self.consecutive_failures += 1

        # ── Stage 3: global HSV search (whole frame) ──────────────────
        if self.consecutive_failures >= self.MAX_LOCAL_FAILURES:
            h_img, w_img = frame.shape[:2]
            result = self._hsv_search(frame, w_img // 2, h_img // 2,
                                      pad=max(w_img, h_img) + 100)
            if result is not None:
                self.bbox = result
                self.last_known_bbox = result
                x, y, w, h = result
                self.position_history = [(x + w / 2, y + h / 2)]
                self._reinit_base(frame, result)
                self.consecutive_failures = 0
                return True, result

        return False, (0, 0, 0, 0)


# Keep old name as alias so existing imports still work
HybridBlueTracker = HybridColorTracker


def create_tracker(tracker_type: str, ball_color: str = "blue") -> HybridColorTracker:
    """Factory — returns a HybridColorTracker with the chosen color preset."""
    return HybridColorTracker(tracker_type, ball_color)
