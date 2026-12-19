import cv2
import numpy as np
import os

def create_synthetic_video(filename="test_orbit.mp4", width=640, height=480, fps=30, duration=15):
    """
    Generates a synthetic MP4 video of a red ball orbiting a central hole.
    The orbit spirals slowly inward, simulating central force dynamics.
    """
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(filename, fourcc, fps, (width, height))
    
    total_frames = fps * duration
    cx, cy = width // 2, height // 2
    
    for i in range(total_frames):
        t = i / fps
        
        # Spiral parameters
        # Radius decreases from ~200 pixels down to ~40 pixels
        r = 180 * np.exp(-0.08 * t) + 30
        
        # Theta increases (orbiting)
        theta = 1.5 * np.pi * t  # angular speed = 1.5*pi rad/sec
        
        # Add a tiny bit of high-frequency noise to simulate realistic tracking noise
        r_noisy = r + np.random.normal(0, 0.3)
        theta_noisy = theta + np.random.normal(0, 0.005)
        
        # Position in pixels
        x = int(cx + r_noisy * np.cos(theta_noisy))
        y = int(cy + r_noisy * np.sin(theta_noisy))
        
        # Draw frame
        # Background: Light grey table
        frame = np.ones((height, width, 3), dtype=np.uint8) * 235
        
        # Draw table grid lines (faint)
        grid_size = 40
        for gx in range(0, width, grid_size):
            cv2.line(frame, (gx, 0), (gx, height), (210, 210, 210), 1)
        for gy in range(0, height, grid_size):
            cv2.line(frame, (0, gy), (width, gy), (210, 210, 210), 1)
            
        # Draw the central hole (origin)
        cv2.circle(frame, (cx, cy), 8, (50, 50, 50), -1)
        # Subtle circle border
        cv2.circle(frame, (cx, cy), 12, (100, 100, 100), 1)
        
        # Draw string connecting ball center to central hole
        cv2.line(frame, (cx, cy), (x, y), (120, 120, 120), 1)
        
        # Draw red ball (circle)
        cv2.circle(frame, (x, y), 12, (50, 50, 200), -1) # Red color in BGR is (50, 50, 200)
        # Red ball highlight
        cv2.circle(frame, (x - 3, y - 3), 3, (150, 150, 255), -1)
        
        # Write frame to video
        out.write(frame)
        
    out.release()
    print(f"Created synthetic video: {os.path.abspath(filename)}")

if __name__ == "__main__":
    create_synthetic_video()
