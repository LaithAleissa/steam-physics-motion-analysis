from PySide6.QtWidgets import QLabel
from PySide6.QtGui import QPainter, QPen, QColor, QBrush
from PySide6.QtCore import Qt, Signal, QPoint
import numpy as np

class VideoLabel(QLabel):
    # Signals for interactive operations
    ruler_drawn = Signal(float)       # Emits pixel length of ruler in original pixels
    origin_selected = Signal(int, int) # Emits (x_c, y_c) original pixel coordinates
    roi_selected = Signal(int, int, int, int) # Emits (x, y, w, h) original bounding box
    
    def __init__(self, parent=None):
        super(VideoLabel, self).__init__(parent)
        self.setMouseTracking(True)
        self.mode = "normal"  # modes: normal, ruler, origin, roi
        
        # Scaling properties
        self.zoom_factor = 1.0
        self.video_width = 640
        self.video_height = 480
        
        # Interaction state variables (stored in original video pixel coordinates)
        self.ruler_start = None
        self.ruler_end = None
        self.origin_point = None
        self.roi_start = None
        self.roi_current = None
        self.tracked_bbox = None  # (x, y, w, h) in original pixels
        
        # Styling properties
        self.setStyleSheet("border: 2px solid #2e2e3a; background-color: #0f0f12; border-radius: 4px;")
        self.setAlignment(Qt.AlignCenter)
        
    def get_orig_pos(self, x: int, y: int):
        """Translates label coordinates to original video pixel coordinates."""
        ox = int(x / self.zoom_factor)
        oy = int(y / self.zoom_factor)
        ox = max(0, min(ox, self.video_width - 1))
        oy = max(0, min(oy, self.video_height - 1))
        return ox, oy
        
    def to_label_pos(self, ox: int, oy: int):
        """Translates original video pixel coordinates to label coordinates."""
        lx = int(ox * self.zoom_factor)
        ly = int(oy * self.zoom_factor)
        return lx, ly
        
    def set_mode(self, mode: str):
        self.mode = mode
        if mode == "ruler":
            self.ruler_start = None
            self.ruler_end = None
            self.setCursor(Qt.CrossCursor)
        elif mode == "origin":
            self.setCursor(Qt.CrossCursor)
        elif mode == "roi":
            self.roi_start = None
            self.roi_current = None
            self.setCursor(Qt.CrossCursor)
        else:
            self.setCursor(Qt.ArrowCursor)
        self.update()
        
    def clear_all(self):
        self.ruler_start = None
        self.ruler_end = None
        self.origin_point = None
        self.roi_start = None
        self.roi_current = None
        self.tracked_bbox = None
        self.mode = "normal"
        self.setCursor(Qt.ArrowCursor)
        self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
            
        pos = event.position().toPoint()
        ox, oy = self.get_orig_pos(pos.x(), pos.y())
        
        if self.mode == "ruler":
            self.ruler_start = (ox, oy)
            self.ruler_end = (ox, oy)
        elif self.mode == "origin":
            self.origin_point = (ox, oy)
            self.origin_selected.emit(ox, oy)
            self.set_mode("normal")
        elif self.mode == "roi":
            self.roi_start = (ox, oy)
            self.roi_current = (ox, oy)
            
        self.update()
        
    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        ox, oy = self.get_orig_pos(pos.x(), pos.y())
        
        if self.mode == "ruler" and self.ruler_start:
            self.ruler_end = (ox, oy)
            self.update()
        elif self.mode == "roi" and self.roi_start:
            self.roi_current = (ox, oy)
            self.update()
            
    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
            
        pos = event.position().toPoint()
        ox, oy = self.get_orig_pos(pos.x(), pos.y())
        
        if self.mode == "ruler" and self.ruler_start:
            self.ruler_end = (ox, oy)
            dx = self.ruler_end[0] - self.ruler_start[0]
            dy = self.ruler_end[1] - self.ruler_start[1]
            px_length = np.sqrt(dx**2 + dy**2)
            if px_length > 5:
                self.ruler_drawn.emit(px_length)
            self.set_mode("normal")
        elif self.mode == "roi" and self.roi_start:
            self.roi_current = (ox, oy)
            x = min(self.roi_start[0], self.roi_current[0])
            y = min(self.roi_start[1], self.roi_current[1])
            w = abs(self.roi_start[0] - self.roi_current[0])
            h = abs(self.roi_start[1] - self.roi_current[1])
            if w > 5 and h > 5:
                self.roi_selected.emit(x, y, w, h)
            self.set_mode("normal")
            
        self.update()
        
    def paintEvent(self, event):
        # Let QLabel draw the background pixmap first
        super(VideoLabel, self).paintEvent(event)
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # 1. Draw Origin Crosshair
        if self.origin_point:
            painter.setPen(QPen(QColor(52, 199, 89), 2)) # Electric Green
            cx, cy = self.to_label_pos(self.origin_point[0], self.origin_point[1])
            painter.drawLine(cx - 15, cy, cx + 15, cy)
            painter.drawLine(cx, cy - 15, cx, cy + 15)
            # Faint circle around origin
            painter.setPen(QPen(QColor(52, 199, 89, 80), 1, Qt.DashLine))
            painter.drawEllipse(cx - 8, cy - 8, 16, 16)
            painter.setPen(QPen(QColor(52, 199, 89), 1))
            painter.drawText(cx + 18, cy + 5, "Origin (0,0)")
            
        # 2. Draw Ruler Line
        if self.ruler_start and self.ruler_end:
            painter.setPen(QPen(QColor(255, 59, 48), 2)) # Red
            x1, y1 = self.to_label_pos(self.ruler_start[0], self.ruler_start[1])
            x2, y2 = self.to_label_pos(self.ruler_end[0], self.ruler_end[1])
            painter.drawLine(x1, y1, x2, y2)
            
            # Draw tick endpoints
            dx = x2 - x1
            dy = y2 - y1
            length = np.sqrt(dx**2 + dy**2)
            if length > 0:
                nx = -dy / length * 6
                ny = dx / length * 6
                painter.drawLine(int(x1 - nx), int(y1 - ny), int(x1 + nx), int(y1 + ny))
                painter.drawLine(int(x2 - nx), int(y2 - ny), int(x2 + nx), int(y2 + ny))
            
            # Show original pixel size label
            orig_dx = self.ruler_end[0] - self.ruler_start[0]
            orig_dy = self.ruler_end[1] - self.ruler_start[1]
            orig_len = np.sqrt(orig_dx**2 + orig_dy**2)
            mid_x = (x1 + x2) // 2
            mid_y = (y1 + y2) // 2
            painter.setPen(QPen(QColor(255, 59, 48), 1))
            painter.drawText(mid_x + 10, mid_y - 10, f"{orig_len:.1f} px")
            
        # 3. Draw ROI selector
        if self.mode == "roi" and self.roi_start and self.roi_current:
            painter.setPen(QPen(QColor(0, 210, 255), 2, Qt.DashLine)) # Cyan dashed
            x1, y1 = self.to_label_pos(self.roi_start[0], self.roi_start[1])
            x2, y2 = self.to_label_pos(self.roi_current[0], self.roi_current[1])
            x = min(x1, x2)
            y = min(y1, y2)
            w = abs(x1 - x2)
            h = abs(y1 - y2)
            painter.drawRect(x, y, w, h)
            
        # 4. Draw Ball Tracker box
        if self.tracked_bbox:
            ox, oy, ow, oh = self.tracked_bbox
            x, y = self.to_label_pos(ox, oy)
            w = int(ow * self.zoom_factor)
            h = int(oh * self.zoom_factor)
            
            painter.setPen(QPen(QColor(255, 204, 0), 2)) # Golden yellow
            painter.drawRect(x, y, w, h)
            
            bx = x + w // 2
            by = y + h // 2
            painter.setPen(QPen(QColor(255, 204, 0), 1))
            painter.setBrush(QBrush(QColor(255, 204, 0)))
            painter.drawEllipse(bx - 3, by - 3, 6, 6)
            
            # Draw string line to origin if origin is defined
            if self.origin_point:
                cx, cy = self.to_label_pos(self.origin_point[0], self.origin_point[1])
                painter.setPen(QPen(QColor(255, 204, 0, 100), 1, Qt.DotLine))
                painter.drawLine(cx, cy, bx, by)
                
        painter.end()
