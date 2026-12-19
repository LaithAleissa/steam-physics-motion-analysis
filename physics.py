import numpy as np
from typing import List, Dict, Any, Optional

GRAVITY = 9.81  # m/s^2

class PhysicsEngine:
    def __init__(self, smoothing_window: int = 5):
        self.smoothing_window = smoothing_window
        self.clear()

    def clear(self):
        self.times: List[float] = []
        self.xs: List[float] = []
        self.ys: List[float] = []
        self.rs: List[float] = []
        self.thetas: List[float] = []          # Wrap in [-pi, pi]
        self.thetas_unwrapped: List[float] = []# Unwrapped cumulative angle
        self.omegas: List[float] = []          # Raw angular velocity
        self.omegas_smoothed: List[float] = [] # Smoothed angular velocity
        self.acs: List[float] = []             # Centripetal acceleration

        # --- Added: smoothed kinematics used to fix the noisy x(t)/y(t)/v(t) plots ---
        # Frame-to-frame tracker jitter barely shows up in r(t) (it's a
        # magnitude, so tangential jitter mostly cancels out), but it shows
        # up directly in raw x_m/y_m, and gets amplified further whenever
        # anything differentiates those raw positions to get a speed.
        # We smooth x, y, and r with the same moving-average window already
        # used for omega, and derive speed from the smoothed polar
        # decomposition v = sqrt(v_r^2 + v_theta^2) instead of a naive
        # frame-difference of noisy raw positions.
        self.xs_smoothed: List[float] = []
        self.ys_smoothed: List[float] = []
        self.rs_smoothed: List[float] = []
        self.speeds: List[float] = []          # smoothed |v| in m/s

    def add_point(self, t: float, x_m: float, y_m: float,
                  m_ball: Optional[float] = None,
                  M_hang: Optional[float] = None) -> Dict[str, Any]:
        """
        Adds a physical data point and calculates physical quantities.

        m_ball / M_hang (kg) are optional. When both are supplied, the
        engine cross-checks the noisy tracker-derived angular velocity
        against the value predicted by the hanging mass's tension:
        T ~= M_hang * g  =  m_ball * omega^2 * r
        (a good approximation whenever the hanging mass itself isn't
        accelerating much vertically -- true regardless of how much
        friction is acting on the orbiting ball). Blending in a bit of
        this physically-predicted omega acts as a lightweight,
        physically-grounded noise filter on top of the moving average,
        which most helps exactly where the moving average alone is
        weakest: the first few samples after tracking starts/restarts.

        Returns a dict of all current calculated values.
        """
        self.times.append(t)
        self.xs.append(x_m)
        self.ys.append(y_m)

        # Radial distance
        r = np.sqrt(x_m**2 + y_m**2)
        self.rs.append(r)

        # Angular position (atan2 returns in [-pi, pi])
        theta = np.arctan2(y_m, x_m)
        self.thetas.append(theta)

        n_points = len(self.xs)
        dt = None

        # Unwrapped angle and omega calculations
        if n_points == 1:
            # First point
            self.thetas_unwrapped.append(theta)
            omega_raw = 0.0
        else:
            dt = t - self.times[-2]
            if dt <= 0:
                dt = 1e-5  # Avoid division by zero

            # Delta theta with phase wrap correction
            delta_theta = theta - self.thetas[-2]
            if delta_theta > np.pi:
                delta_theta -= 2 * np.pi
            elif delta_theta < -np.pi:
                delta_theta += 2 * np.pi

            new_unwrapped = self.thetas_unwrapped[-1] + delta_theta
            self.thetas_unwrapped.append(new_unwrapped)

            # Raw omega
            omega_raw = delta_theta / dt

        self.omegas.append(omega_raw)

        # Apply smoothing window on omegas
        window = min(n_points, self.smoothing_window)
        if window > 0:
            omega_measured = np.mean(self.omegas[-window:])
        else:
            omega_measured = omega_raw

        # --- Physics-informed correction using the masses (optional) ---
        omega_smooth = omega_measured
        if m_ball is not None and M_hang is not None and m_ball > 0 and r > 1e-6:
            omega_theory_mag = np.sqrt((M_hang * GRAVITY) / (m_ball * r))
            sign = np.sign(omega_measured) if omega_measured != 0 else 1.0
            omega_theory = sign * omega_theory_mag
            # Trust the measured/smoothed value more as the moving-average
            # window fills up, but always keep some physical grounding to
            # damp residual tracker noise (0.5 -> 0.8 measurement weight).
            confidence = 0.5 + 0.3 * (window / self.smoothing_window)
            omega_smooth = confidence * omega_measured + (1 - confidence) * omega_theory

        self.omegas_smoothed.append(omega_smooth)

        # Centripetal acceleration (ac = w^2 * r)
        ac = (omega_smooth ** 2) * r
        self.acs.append(ac)

        # --- Smoothed position & speed (fixes x(t)/y(t)/v(t) plots) ---
        window_pos = min(n_points, self.smoothing_window)
        x_smooth = float(np.mean(self.xs[-window_pos:]))
        y_smooth = float(np.mean(self.ys[-window_pos:]))
        r_smooth = float(np.mean(self.rs[-window_pos:]))
        self.xs_smoothed.append(x_smooth)
        self.ys_smoothed.append(y_smooth)
        self.rs_smoothed.append(r_smooth)

        if n_points == 1 or dt is None:
            speed = 0.0
        else:
            r_prev_smooth = self.rs_smoothed[-2]
            v_radial = (r_smooth - r_prev_smooth) / dt
            v_tangential = r_smooth * omega_smooth
            speed = float(np.sqrt(v_radial**2 + v_tangential**2))
        self.speeds.append(speed)

        return {
            "time_s": t,
            "x_m": x_m,
            "y_m": y_m,
            "x_m_smoothed": x_smooth,
            "y_m_smoothed": y_smooth,
            "r_m": r,
            "theta_rad": theta,
            "omega_rad_s": omega_smooth,
            "ac_m_s2": ac,
            "v_m_s": speed,
        }

    def get_latest_data(self) -> Dict[str, float]:
        if not self.times:
            return {}
        return {
            "time_s": self.times[-1],
            "x_m": self.xs[-1],
            "y_m": self.ys[-1],
            "x_m_smoothed": self.xs_smoothed[-1],
            "y_m_smoothed": self.ys_smoothed[-1],
            "r_m": self.rs[-1],
            "theta_rad": self.thetas[-1],
            "omega_rad_s": self.omegas_smoothed[-1],
            "ac_m_s2": self.acs[-1],
            "v_m_s": self.speeds[-1],
        }
