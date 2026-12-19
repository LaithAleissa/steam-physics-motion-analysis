import pandas as pd
from typing import List, Dict, Any

def export_to_csv(data: List[Dict[str, Any]], filepath: str) -> bool:
    """
    Exports tracked telemetry data to a CSV file.
    Columns: frame, time_s, x_m, y_m, v_m_s, r_m, theta_rad,
             omega_rad_s, ac_m_s2, F_c_N, F_g_N
    """
    try:
        df = pd.DataFrame(data)

        # Ordered columns — new mass-based ones appended at the end
        required_cols = [
            "frame",
            "time_s",
            "x_m",
            "y_m",
            "v_m_s",
            "r_m",
            "theta_rad",
            "omega_rad_s",
            "ac_m_s2",
            "F_c_N",
            "F_g_N",
        ]

        # Pad any missing field with 0.0 (backward compat)
        for col in required_cols:
            if col not in df.columns:
                df[col] = 0.0

        df = df[required_cols]
        df.to_csv(filepath, index=False)
        print(f"Successfully exported data to: {filepath}")
        return True
    except Exception as e:
        print(f"Error exporting data: {e}")
        return False
