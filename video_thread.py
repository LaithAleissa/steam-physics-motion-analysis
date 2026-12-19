import cv2
import time
import numpy as np
from PySide6.QtCore import QThread, Signal, QMutex, QMutexLocker
from PySide6.QtGui import QImage
from tracker import create_tracker

class VideoThread(QThread):
    # Signals
    frame_ready = Signal(QImage, int)            # (image, frame_index)
    tracking_ready = Signal(int, int, int, int, int)  # (x, y, w, h, frame_index)
    tracking_failed = Signal()
    video_loaded = Signal(int, int, float, int)  # (width, height, fps, total_frames)
    playback_finished = Signal()
    
    def __init__(self, parent=None):
        super(VideoThread, self).__init__(parent)
        self.mutex = QMutex()
        
        # Video properties
        self.video_path = ""
        self.cap = None
        self.width = 0
        self.height = 0
        self.fps = 30.0
        self.total_frames = 0
        self.current_frame_idx = 0
        
        # State control
        self.running = True
        self.is_playing = False
        self.seek_position = -1
        
        # Tracking properties
        self.tracking_active = False
        self.tracker_type = "CSRT"
        self.ball_color = "blue"         # "blue", "white_grey", "red", ...
        self.tracker_exclude_center = None  # (cx, cy) origin pixel to block
        self.tracker = None
        self.tracker_roi = None  # (x, y, w, h)
        self.init_tracker_requested = False
        self.tracker_initialized = False
        self.tracking_consecutive_fails = 0  # retry counter before giving up
        
        # Tracking frame range
        self.tracking_start_frame = 0
        self.tracking_end_frame = -1  # -1 = no end limit
        
    def load_video(self, path: str) -> bool:
        with QMutexLocker(self.mutex):
            self.video_path = path
            if self.cap is not None:
                self.cap.release()
                
            self.cap = cv2.VideoCapture(path)
            if not self.cap.isOpened():
                return False
                
            self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            self.fps = self.cap.get(cv2.CAP_PROP_FPS)
            if self.fps <= 0:
                self.fps = 30.0
            self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
            self.current_frame_idx = 0
            self.seek_position = -1
            
            # Reset tracking
            self.tracker_initialized = False
            self.tracking_active = False
            
            self.video_loaded.emit(self.width, self.height, self.fps, self.total_frames)
            
            # Read first frame
            ret, frame = self.cap.read()
            if ret:
                q_img = self.to_qimage(frame)
                self.frame_ready.emit(q_img, 0)
                # Rewind back to frame 0
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            return True
            
    def play(self):
        with QMutexLocker(self.mutex):
            if self.cap is not None and self.cap.isOpened():
                self.is_playing = True
                
    def pause(self):
        with QMutexLocker(self.mutex):
            self.is_playing = False
            
    def stop(self):
        with QMutexLocker(self.mutex):
            self.is_playing = False
            self.seek_position = 0
            self.tracker_initialized = False
            self.tracking_active = False
            
    def seek(self, frame_idx: int):
        with QMutexLocker(self.mutex):
            if self.cap is not None and self.cap.isOpened():
                # Clip to valid frames range
                frame_idx = max(0, min(frame_idx, self.total_frames - 1))
                self.seek_position = frame_idx
                
    def request_tracker_init(self, roi: tuple, tracker_type: str,
                             ball_color: str = "blue",
                             exclude_center=None):
        """Request tracker re-initialization on the next available frame.
        exclude_center: optional (cx, cy) pixel that the tracker must never lock onto.
        """
        with QMutexLocker(self.mutex):
            self.tracker_roi = roi
            self.tracker_type = tracker_type
            self.ball_color = ball_color
            self.tracker_exclude_center = exclude_center  # e.g. origin pixel
            self.init_tracker_requested = True
            # Don't touch tracking_active here — the caller will set it
            self.tracker_initialized = False
            
    def set_tracking_active(self, active: bool):
        with QMutexLocker(self.mutex):
            self.tracking_active = active

    def set_tracking_range(self, start_frame: int, end_frame: int):
        """Set the frame range over which tracking is active. end_frame=-1 means no limit."""
        with QMutexLocker(self.mutex):
            self.tracking_start_frame = start_frame
            self.tracking_end_frame = end_frame
            
    def stop_thread(self):
        with QMutexLocker(self.mutex):
            self.running = False
            self.is_playing = False
        self.wait()
        
    def to_qimage(self, cv_img):
        """Converts an OpenCV BGR frame to QImage."""
        h, w, ch = cv_img.shape
        bytes_per_line = ch * w
        # PySide6 needs RGB, OpenCV reads BGR
        rgb_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
        return QImage(rgb_img.data, w, h, bytes_per_line, QImage.Format_RGB888)
        
    def run(self):
        while True:
            # Check thread lifetime
            with QMutexLocker(self.mutex):
                if not self.running:
                    break
                
                playing = self.is_playing
                seeking = self.seek_position != -1
                seek_idx = self.seek_position
                if seeking:
                    self.seek_position = -1
                    
            if self.cap is None or not self.cap.isOpened():
                time.sleep(0.01)
                continue
                
            # Handle seek request
            if seeking:
                with QMutexLocker(self.mutex):
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, seek_idx)
                    self.current_frame_idx = seek_idx + 1
                ret, frame = self.cap.read()
                if ret:
                    q_img = self.to_qimage(frame)
                    self.frame_ready.emit(q_img, seek_idx)
                    
                    # If tracker initialization is requested right after seek
                    # we will handle it on this frame
                    self._check_and_init_tracker(frame)
                continue
                
            # Handle standard playback
            if playing:
                t_start = time.perf_counter()
                
                # Fetch frame
                with QMutexLocker(self.mutex):
                    frame_idx = self.current_frame_idx
                    
                ret, frame = self.cap.read()
                
                if not ret:
                    # End of video
                    with QMutexLocker(self.mutex):
                        self.is_playing = False
                        self.current_frame_idx = 0
                        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    self.playback_finished.emit()
                    continue
                    
                # Increment frame index
                with QMutexLocker(self.mutex):
                    self.current_frame_idx += 1
                    
                # 1. Process Tracker Initialization (if requested)
                self._check_and_init_tracker(frame)
                
                # 2. Process active tracking
                self._process_tracking(frame, frame_idx)
                
                # 3. Emit frame
                q_img = self.to_qimage(frame)
                self.frame_ready.emit(q_img, frame_idx)
                
                # Sleep to maintain frame rate
                t_elapsed = time.perf_counter() - t_start
                t_sleep = max(0.001, (1.0 / self.fps) - t_elapsed)
                time.sleep(t_sleep)
            else:
                # If paused but tracker initialization is requested, handle it
                # on the current frame without advancing.
                if self.init_tracker_requested:
                    with QMutexLocker(self.mutex):
                        # current_frame_idx points to the NEXT frame to read,
                        # so the last *displayed* frame is current_frame_idx - 1
                        idx = max(0, self.current_frame_idx - 1)
                        self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                    ret, frame = self.cap.read()
                    if ret:
                        self._check_and_init_tracker(frame)
                    # Always restore position to the correct next frame
                    with QMutexLocker(self.mutex):
                        self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame_idx)
                
                time.sleep(0.01)
                
        # Clean up OpenCV capture on exit
        if self.cap is not None:
            self.cap.release()
            
    def _check_and_init_tracker(self, frame):
        """Checks if tracker init is requested, and initializes the tracker on the frame."""
        with QMutexLocker(self.mutex):
            if not self.init_tracker_requested:
                return
            
            roi = self.tracker_roi
            t_type = self.tracker_type
            b_color = self.ball_color
            excl = self.tracker_exclude_center   # (cx, cy) or None
            
        try:
            tracker = create_tracker(t_type, b_color)
            tracker.init(frame, roi)
            
            # Register origin pixel as a no-go zone for this tracker
            if excl is not None:
                tracker.add_exclusion_zone(excl[0], excl[1], radius=55.0)
            
            with QMutexLocker(self.mutex):
                self.tracker = tracker
                self.tracker_initialized = True
                self.init_tracker_requested = False
                
        except Exception as e:
            print(f"Tracker initialization failed: {e}")
            with QMutexLocker(self.mutex):
                self.tracker_initialized = False
                self.init_tracker_requested = False
            self.tracking_failed.emit()

    def _process_tracking(self, frame, frame_idx):
        """Runs the active tracker on the frame and emits results."""
        with QMutexLocker(self.mutex):
            active = self.tracking_active
            initialized = self.tracker_initialized
            tracker = self.tracker
            start_f = self.tracking_start_frame
            end_f = self.tracking_end_frame

        if not (active and initialized):
            return

        # Enforce frame range
        if frame_idx < start_f:
            return
        if end_f >= 0 and frame_idx > end_f:
            with QMutexLocker(self.mutex):
                self.tracking_active = False
            self.tracking_failed.emit()  # reuse signal to notify UI tracking stopped
            return

        success, bbox = tracker.update(frame)
        if success:
            x, y, w, h = [int(v) for v in bbox]
            self.tracking_ready.emit(x, y, w, h, frame_idx)
            with QMutexLocker(self.mutex):
                self.tracking_consecutive_fails = 0  # reset on success
        else:
            with QMutexLocker(self.mutex):
                self.tracking_consecutive_fails += 1
                fails = self.tracking_consecutive_fails
            
            # Give the hybrid tracker up to 45 frames (~0.75s at 60fps) to
            # recover the ball via its internal HSV fallback before giving up.
            if fails >= 45:
                with QMutexLocker(self.mutex):
                    self.tracking_active = False
                    self.tracker_initialized = False
                    self.tracking_consecutive_fails = 0
                self.tracking_failed.emit()
