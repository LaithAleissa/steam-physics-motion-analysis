import sys
import os
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QPushButton, QSlider, QLabel, QDoubleSpinBox, QComboBox,
    QCheckBox, QFileDialog, QGroupBox, QSplitter, QFrame, QGridLayout, QMessageBox,
    QScrollArea, QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtGui import QPixmap, QImage
from PySide6.QtCore import Qt, Slot

from widgets import VideoLabel
from plot_canvas import PlotCanvas
from time_plot_canvas import TimePlotCanvas
from calibration import Calibration
from physics import PhysicsEngine
from exporter import export_to_csv
from video_thread import VideoThread

class MainWindow(QMainWindow):
    def __init__(self):
        super(MainWindow, self).__init__()
        self.setWindowTitle("Smart Tracker")
        self.setMinimumSize(1200, 750)

        # Instantiate logical components
        self.calibration = Calibration()
        self.physics = PhysicsEngine(smoothing_window=5)
        self.video_thread = VideoThread()

        # Data and state tracking
        self.tracking_history = []  # list of dicts: frame, time_s, x_pixel, y_pixel, x_m, y_m, r_m, theta_rad, omega_rad_s, ac_m_s2
        self.video_width = 0
        self.video_height = 0
        self.video_fps = 30.0
        self.video_total_frames = 0
        self.current_roi = None
        self.zoom_factor = 1.0
        self.current_pixmap = None  # Store latest unscaled QImage for re-rendering on zoom
        self.tracking_start_frame = 0
        self.tracking_end_frame = -1  # -1 = no limit

        # Build UI layout
        self.setup_ui()
        self.apply_stylesheet()

        # Connect signals
        self.connect_signals()

        # Set button initial states
        self.update_ui_state()

    def setup_ui(self):
        # Central widget
        self.central_widget = QWidget(self)
        self.setCentralWidget(self.central_widget)

        # Main horizontal layout
        self.main_layout = QHBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        self.main_layout.setSpacing(10)

        # 1. Sidebar Panel — scrollable, fills full window height
        self.sidebar_content = QWidget()
        self.sidebar_content.setFixedWidth(220)
        self.sidebar_layout = QVBoxLayout(self.sidebar_content)
        self.sidebar_layout.setContentsMargins(0, 0, 0, 0)
        self.sidebar_layout.setSpacing(4)

        # Create step group widgets
        self.create_step1_video_group()
        self.create_step2_calibration_group()
        self.create_step3_range_group()
        self.create_step4_tracking_group()
        self.create_step5_export_group()
        self.create_bottom_control_panel()

        self.sidebar_layout.addWidget(self.step1_group)
        self.sidebar_layout.addWidget(self.step2_group)
        self.sidebar_layout.addWidget(self.step3_group)
        self.sidebar_layout.addWidget(self.step4_group)
        self.sidebar_layout.addWidget(self.step5_group)

        # BZU logo at the bottom of the sidebar
        self.logo_label = QLabel()
        logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "BZU-logo-white.webp")
        logo_pix = QPixmap(logo_path)
        if not logo_pix.isNull():
            logo_pix = logo_pix.scaled(190, 75, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.logo_label.setPixmap(logo_pix)
            self.logo_label.setAlignment(Qt.AlignCenter)
            self.logo_label.setStyleSheet("margin-top: 1px; padding: 1px; background-color: #181822; border: 1px solid #2a2a35; border-radius: 6px;")
            self.sidebar_layout.addWidget(self.logo_label)

        # Wrap in scroll area so sidebar fills full page height
        self.sidebar_scroll = QScrollArea()
        self.sidebar_scroll.setWidget(self.sidebar_content)
        self.sidebar_scroll.setWidgetResizable(True)
        self.sidebar_scroll.setFixedWidth(240)
        self.sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sidebar_scroll.setStyleSheet(
            "QScrollArea { border: none; background-color: transparent; }"
            "QScrollBar:vertical { background: #1a1a22; width: 6px; border-radius: 3px; }"
            "QScrollBar::handle:vertical { background: #2e2e3a; border-radius: 3px; }"
        )

        # 2. Right Workspace Panel: Vertical layout containing Splitter (top) and Bottom control box (bottom)
        self.right_workspace = QWidget()
        self.right_workspace_layout = QVBoxLayout(self.right_workspace)
        self.right_workspace_layout.setContentsMargins(0, 0, 0, 0)
        self.right_workspace_layout.setSpacing(10)

        self.workspace_splitter = QSplitter(Qt.Horizontal)

        # Left pane of splitter: Vertical splitter for Video + Data Log below
        self.left_pane_splitter = QSplitter(Qt.Vertical)

        # Top of left pane: Video
        self.video_container = QWidget()
        self.video_container_layout = QVBoxLayout(self.video_container)
        self.video_container_layout.setContentsMargins(0, 0, 0, 0)
        self.video_container_layout.setSpacing(4)

        self.video_title = QLabel("VIDEO PLAYBACK FEED")
        self.video_title.setStyleSheet("font-weight: bold; color: #00d2ff; font-size: 12px; margin-bottom: 5px;")
        self.video_container_layout.addWidget(self.video_title)

        # Wrap VideoLabel in a scroll area so zoomed video is scrollable
        self.video_scroll = QScrollArea()
        self.video_scroll.setWidgetResizable(False)
        self.video_scroll.setAlignment(Qt.AlignCenter)
        self.video_scroll.setStyleSheet("QScrollArea { border: 2px solid #2e2e3a; background-color: #0f0f12; border-radius: 4px; }")

        self.video_label = VideoLabel()
        self.video_label.setText("Import a video to begin analysis")
        self.video_label.setStyleSheet("border: none; background-color: #0f0f12;")
        self.video_scroll.setWidget(self.video_label)
        self.video_container_layout.addWidget(self.video_scroll)

        self.left_pane_splitter.addWidget(self.video_container)

        # ── Data log sits below the video in the left pane ──
        self.create_data_log_table()
        self.left_pane_splitter.addWidget(self.data_table_group)
        self.left_pane_splitter.setSizes([600, 200]) # Give video more initial height

        # Right pane of splitter: 5-graph analytics dashboard
        self.analytics_container = QWidget()
        analytics_grid = QGridLayout(self.analytics_container)
        analytics_grid.setContentsMargins(4, 4, 4, 4)
        analytics_grid.setSpacing(4)

        self.plot_title = QLabel("REAL-TIME ANALYTICS")
        self.plot_title.setStyleSheet("font-weight: bold; color: #00d2ff; font-size: 12px; margin-bottom: 2px;")
        analytics_grid.addWidget(self.plot_title, 0, 0, 1, 2)  # spans both columns

        # Row 1: v(t)  |  y(x) trajectory
        self.plot_vt = TimePlotCanvas("v(t) — Speed", "Speed (m/s)", color='#ff9f0a')
        self.plot_canvas = PlotCanvas(width=3, height=3, dpi=80)   # y(x) — keep existing attr name
        analytics_grid.addWidget(self.plot_vt,     1, 0)
        analytics_grid.addWidget(self.plot_canvas, 1, 1)

        # Row 2: x(t)  |  y(t)
        self.plot_xt = TimePlotCanvas("x(t)", "X (m)", color='#30d158')
        self.plot_yt = TimePlotCanvas("y(t)", "Y (m)", color='#bf5af2')
        analytics_grid.addWidget(self.plot_xt, 2, 0)
        analytics_grid.addWidget(self.plot_yt, 2, 1)

        # Row 3: r(t) — full width, double height
        self.plot_rt = TimePlotCanvas("r(t) — Orbital Radius", "Radius (m)", color='#ff375f')
        analytics_grid.addWidget(self.plot_rt, 3, 0, 1, 2)   # rowspan=1, colspan=2

        # Row stretch: label=0, top pair=1, mid pair=1, r(t)=1 (all graphs equal height)
        analytics_grid.setRowStretch(0, 0)
        analytics_grid.setRowStretch(1, 1)
        analytics_grid.setRowStretch(2, 1)
        analytics_grid.setRowStretch(3, 1)
        analytics_grid.setColumnStretch(0, 1)
        analytics_grid.setColumnStretch(1, 1)

        # Add views to splitter
        self.workspace_splitter.addWidget(self.left_pane_splitter)
        self.workspace_splitter.addWidget(self.analytics_container)
        self.workspace_splitter.setSizes([520, 600])

        # Assemble Right Container
        self.right_workspace_layout.addWidget(self.workspace_splitter, 1)
        self.right_workspace_layout.addWidget(self.bottom_control_panel)

        # Add sidebar scroll area and workspace to main window
        self.main_layout.addWidget(self.sidebar_scroll)
        self.main_layout.addWidget(self.right_workspace)

    # UI Construction Helpers
    def create_step1_video_group(self):
        self.step1_group = QGroupBox("STEP 1: IMPORT SOURCE VIDEO")
        layout = QVBoxLayout(self.step1_group)
        layout.setSpacing(4)
        self.btn_import = QPushButton("Import Video")
        layout.addWidget(self.btn_import)

    def create_step2_calibration_group(self):
        self.step2_group = QGroupBox("STEP 2: PHYSICAL CALIBRATION")
        layout = QVBoxLayout(self.step2_group)
        layout.setSpacing(4)

        # Ruler drawing activation
        self.btn_set_ruler = QPushButton("Draw Ruler Line")
        self.btn_set_ruler.setCheckable(True)

        # Physical length setup input
        len_row = QHBoxLayout()
        lbl_len = QLabel("Ruler Length (m):")
        self.sb_ruler_length = QDoubleSpinBox()
        self.sb_ruler_length.setRange(0.001, 100.0)
        self.sb_ruler_length.setDecimals(3)
        self.sb_ruler_length.setValue(1.000)
        self.sb_ruler_length.setSingleStep(0.1)
        len_row.addWidget(lbl_len)
        len_row.addWidget(self.sb_ruler_length)

        self.lbl_scale_info = QLabel("Scale: 1.00000 m/px (Uncalibrated)")
        self.lbl_scale_info.setStyleSheet("color: #ff9500;") # Amber caution color

        # Divider line
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        line.setStyleSheet("background-color: #2e2e3a;")

        # Origin calibration
        self.btn_set_origin = QPushButton("Set Origin (Center Hole)")
        self.btn_set_origin.setCheckable(True)
        self.lbl_origin_info = QLabel("Origin: (0, 0) px (Default Center)")
        self.lbl_origin_info.setStyleSheet("color: #ff9500;")

        layout.addWidget(self.btn_set_ruler)
        layout.addLayout(len_row)
        layout.addWidget(self.lbl_scale_info)
        layout.addWidget(line)
        layout.addWidget(self.btn_set_origin)
        layout.addWidget(self.lbl_origin_info)

    def create_step3_range_group(self):
        self.step3_group = QGroupBox("STEP 3: DEFINE TRACKING RANGE")
        layout = QVBoxLayout(self.step3_group)
        layout.setSpacing(4)

        # Start / End frame buttons in one row
        range_row = QHBoxLayout()
        self.btn_set_start_frame = QPushButton("⏮ Set Start")
        self.btn_set_start_frame.setEnabled(False)
        self.btn_set_start_frame.setToolTip("Mark current frame as tracking start")
        self.btn_set_end_frame = QPushButton("⏭ Set End")
        self.btn_set_end_frame.setEnabled(False)
        self.btn_set_end_frame.setToolTip("Mark current frame as tracking end (auto-stop)")
        range_row.addWidget(self.btn_set_start_frame)
        range_row.addWidget(self.btn_set_end_frame)

        # Labels showing current start/end frames
        self.lbl_range_info = QLabel("Range: Start=0  End=END")
        self.lbl_range_info.setStyleSheet("color: #8e8e9a; font-family: monospace; font-size: 10px;")
        self.lbl_range_info.setAlignment(Qt.AlignCenter)

        self.btn_go_start = QPushButton("⏏ Go To Start Frame")
        self.btn_go_start.setEnabled(False)
        self.btn_go_start.setToolTip("Seek video back to the marked start frame")

        layout.addLayout(range_row)
        layout.addWidget(self.btn_go_start)
        layout.addWidget(self.lbl_range_info)

    # Maps QComboBox index → tracker preset key
    COLOR_KEY_MAP = [
        "blue",
        "white_grey",
        "red",
        "orange",
        "yellow",
        "green",
        "purple",
    ]

    def create_step4_tracking_group(self):
        self.step4_group = QGroupBox("STEP 4: BALL TRACKING SETUP")
        layout = QVBoxLayout(self.step4_group)
        layout.setSpacing(4)

        # ── Physical masses ──────────────────────────────────
        mass_label = QLabel("Physical Masses:")
        mass_label.setStyleSheet("color: #8e8e9a; font-size: 10px; font-weight: bold;")
        layout.addWidget(mass_label)

        m_row = QHBoxLayout()
        m_row.addWidget(QLabel("m ball (kg):"))
        self.spin_m_ball = QDoubleSpinBox()
        self.spin_m_ball.setRange(0.001, 10.0)
        self.spin_m_ball.setSingleStep(0.005)
        self.spin_m_ball.setDecimals(3)
        self.spin_m_ball.setValue(0.050)
        self.spin_m_ball.setToolTip("Mass of the orbiting ball (kg)")
        m_row.addWidget(self.spin_m_ball)
        layout.addLayout(m_row)

        M_row = QHBoxLayout()
        M_row.addWidget(QLabel("M hang (kg):"))
        self.spin_M_hang = QDoubleSpinBox()
        self.spin_M_hang.setRange(0.001, 50.0)
        self.spin_M_hang.setSingleStep(0.010)
        self.spin_M_hang.setDecimals(3)
        self.spin_M_hang.setValue(0.200)
        self.spin_M_hang.setToolTip("Hanging mass providing centripetal force (kg)")
        M_row.addWidget(self.spin_M_hang)
        layout.addLayout(M_row)

        # ── Ball colour selector ──────────────────────────────────
        color_label = QLabel("Ball Color:")
        color_label.setStyleSheet("color: #8e8e9a; font-size: 10px; font-weight: bold;")
        layout.addWidget(color_label)

        self.combo_ball_color = QComboBox()
        self.combo_ball_color.addItems([
            "🔵  Blue",
            "⚪  White / Grey",
            "🔴  Red",
            "🟠  Orange",
            "🟡  Yellow",
            "🟢  Green",
            "🟣  Purple",
        ])
        self.combo_ball_color.setCurrentIndex(0)
        self.combo_ball_color.setStyleSheet("""
            QComboBox {
                background-color: #242432;
                color: #e2e2e9;
                border: 1px solid #3a3a4a;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox::drop-down { border: none; width: 20px; }
            QComboBox QAbstractItemView {
                background-color: #1a1a22;
                color: #e2e2e9;
                selection-background-color: #006688;
                border: 1px solid #3a3a4a;
                font-size: 12px;
            }
        """)
        layout.addWidget(self.combo_ball_color)

        # ── ROI and tracker controls ───────────────────────────
        self.btn_select_roi = QPushButton("Select Ball ROI Box")
        self.btn_select_roi.setCheckable(True)

        self.btn_init_tracker = QPushButton("Initialize Tracker")
        self.btn_init_tracker.setEnabled(False)

        # Status label
        self.lbl_tracker_status = QLabel("⬤ No ROI selected")
        self.lbl_tracker_status.setStyleSheet("color: #8e8e9a; font-size: 10px; font-weight: bold;")
        self.lbl_tracker_status.setAlignment(Qt.AlignCenter)

        layout.addWidget(self.btn_select_roi)
        layout.addWidget(self.btn_init_tracker)
        layout.addWidget(self.lbl_tracker_status)

    def create_step5_export_group(self):
        self.step5_group = QGroupBox("STEP 5: EXPERIMENT DATA EXPORT")
        layout = QVBoxLayout(self.step5_group)
        layout.setSpacing(4)
        self.btn_export = QPushButton("Export Telemetry to CSV")
        self.btn_export.setEnabled(False)
        layout.addWidget(self.btn_export)

    def _make_separator(self):
        """Create a thin vertical line separator for the bottom control bar."""
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setFrameShadow(QFrame.Sunken)
        sep.setStyleSheet("background-color: #2e2e3a; max-width: 1px;")
        return sep

    def create_bottom_control_panel(self):
        self.bottom_control_panel = QWidget()
        self.bottom_control_panel.setStyleSheet(
            "background-color: #15151a; border-radius: 8px; border: 1px solid #2a2a35;"
        )
        layout = QVBoxLayout(self.bottom_control_panel)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)

        # ── Row 1: Progress slider ──────────────────────────────
        self.slider_progress = QSlider(Qt.Horizontal)
        self.slider_progress.setEnabled(False)
        layout.addWidget(self.slider_progress)

        # ── Row 2: All controls in one row ──────────────────────
        controls_row = QHBoxLayout()
        controls_row.setSpacing(6)

        # Playback transport buttons — compact icon style
        btn_style_sm = "min-width: 36px; max-width: 36px; min-height: 28px; font-size: 14px; padding: 0;"

        self.btn_prev_frame = QPushButton("⏮")
        self.btn_prev_frame.setStyleSheet(btn_style_sm)
        self.btn_prev_frame.setToolTip("Previous Frame")
        self.btn_prev_frame.setEnabled(False)

        self.btn_play = QPushButton("▶")
        self.btn_play.setStyleSheet(btn_style_sm + " background-color: #006688;")
        self.btn_play.setToolTip("Play")
        self.btn_play.setEnabled(False)

        self.btn_pause = QPushButton("⏸")
        self.btn_pause.setStyleSheet(btn_style_sm)
        self.btn_pause.setToolTip("Pause")
        self.btn_pause.setEnabled(False)

        self.btn_stop = QPushButton("⏹")
        self.btn_stop.setStyleSheet(btn_style_sm)
        self.btn_stop.setToolTip("Stop")
        self.btn_stop.setEnabled(False)

        self.btn_next_frame = QPushButton("⏭")
        self.btn_next_frame.setStyleSheet(btn_style_sm)
        self.btn_next_frame.setToolTip("Next Frame")
        self.btn_next_frame.setEnabled(False)

        controls_row.addWidget(self.btn_prev_frame)
        controls_row.addWidget(self.btn_play)
        controls_row.addWidget(self.btn_pause)
        controls_row.addWidget(self.btn_stop)
        controls_row.addWidget(self.btn_next_frame)

        controls_row.addWidget(self._make_separator())

        # Frame info readout — takes remaining space
        self.lbl_frame_info = QLabel("Frame: -- / -- (--s)")
        self.lbl_frame_info.setStyleSheet(
            "color: #8e8e9a; font-family: monospace; font-size: 11px; border: none;"
        )
        self.lbl_frame_info.setAlignment(Qt.AlignCenter)
        controls_row.addWidget(self.lbl_frame_info, 1)

        controls_row.addWidget(self._make_separator())

        # Zoom controls
        self.btn_zoom_out = QPushButton("−")
        self.btn_zoom_out.setStyleSheet(btn_style_sm)
        self.btn_zoom_out.setToolTip("Zoom Out")
        self.btn_zoom_out.setEnabled(False)

        self.lbl_zoom_level = QLabel("100%")
        self.lbl_zoom_level.setAlignment(Qt.AlignCenter)
        self.lbl_zoom_level.setStyleSheet(
            "color: #00d2ff; font-family: monospace; font-weight: bold;"
            " min-width: 40px; font-size: 11px; border: none;"
        )

        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setStyleSheet(btn_style_sm)
        self.btn_zoom_in.setToolTip("Zoom In")
        self.btn_zoom_in.setEnabled(False)

        self.btn_zoom_fit = QPushButton("⊡")
        self.btn_zoom_fit.setStyleSheet(btn_style_sm)
        self.btn_zoom_fit.setToolTip("Fit to Window")
        self.btn_zoom_fit.setEnabled(False)

        controls_row.addWidget(self.btn_zoom_out)
        controls_row.addWidget(self.lbl_zoom_level)
        controls_row.addWidget(self.btn_zoom_in)
        controls_row.addWidget(self.btn_zoom_fit)

        layout.addLayout(controls_row)

    def create_data_log_table(self):
        self.data_table_group = QGroupBox("REAL-TIME EXPERIMENT DATA LOG")
        layout = QVBoxLayout(self.data_table_group)
        layout.setContentsMargins(5, 5, 5, 5)

        self.log_table = QTableWidget()
        self.log_table.setColumnCount(6)
        self.log_table.setHorizontalHeaderLabels(
            ["Frame", "Time (s)", "X (m)", "Y (m)", "v (m/s)", "r (m)"]
        )

        # Align headers & configure stretchy column widths
        header = self.log_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        self.log_table.setStyleSheet("""
            QTableWidget {
                background-color: #15151a;
                gridline-color: #2a2a35;
                color: #e2e2e9;
                font-family: monospace;
                font-size: 11px;
                border: 1px solid #2a2a35;
                border-radius: 4px;
            }
            QHeaderView::section {
                background-color: #1e1e24;
                color: #8e8e9a;
                font-weight: bold;
                border: 1px solid #2a2a35;
                padding: 4px;
            }
        """)
        self.log_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.log_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.log_table.verticalHeader().setVisible(False)
        self.log_table.setMaximumHeight(150) # Compact height to preserve spacing

        layout.addWidget(self.log_table)

    # create_stats_panel removed — user requested no real-time metrics panel

    # QSS Styling
    def apply_stylesheet(self):
        stylesheet = """
        QMainWindow {
            background-color: #121216;
        }
        QGroupBox {
            border: 1px solid #2a2a35;
            border-radius: 6px;
            margin-top: 4px;
            padding-top: 8px;
            padding-bottom: 2px;
            font-weight: bold;
            font-size: 10px;
            color: #8e8e9a;
            background-color: #181822;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 12px;
            padding: 0 4px;
            color: #00d2ff;
        }
        QPushButton {
            background-color: #242432;
            border: 1px solid #323246;
            border-radius: 4px;
            color: #e2e2e9;
            padding: 3px 6px;
            font-size: 10px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #323246;
            border-color: #00d2ff;
        }
        QPushButton:pressed {
            background-color: #181822;
        }
        QPushButton:checked {
            background-color: #00d2ff;
            color: #121216;
            border-color: #00d2ff;
        }
        QPushButton:disabled {
            background-color: #15151a;
            color: #4e4e5a;
            border-color: #242432;
        }
        QLabel {
            color: #e2e2e9;
            font-size: 11px;
        }
        QComboBox {
            background-color: #242432;
            border: 1px solid #323246;
            border-radius: 4px;
            padding: 4px 10px;
            color: #e2e2e9;
            font-size: 11px;
        }
        QComboBox:hover {
            border-color: #00d2ff;
        }
        QComboBox QAbstractItemView {
            background-color: #181822;
            color: #e2e2e9;
            selection-background-color: #00d2ff;
            selection-foreground-color: #121216;
            border: 1px solid #323246;
        }
        QDoubleSpinBox {
            background-color: #242432;
            border: 1px solid #323246;
            border-radius: 4px;
            padding: 4px 6px;
            color: #e2e2e9;
            font-size: 11px;
        }
        QDoubleSpinBox:hover {
            border-color: #00d2ff;
        }
        QSlider::groove:horizontal {
            border: 1px solid #242432;
            height: 6px;
            background: #121216;
            border-radius: 3px;
        }
        QSlider::handle:horizontal {
            background: #00d2ff;
            width: 14px;
            margin: -4px 0;
            border-radius: 7px;
        }
        QSlider::sub-page:horizontal {
            background: #0088cc;
            border-radius: 3px;
        }
        QCheckBox {
            color: #e2e2e9;
            font-size: 11px;
            spacing: 8px;
            font-weight: bold;
        }
        QCheckBox::indicator {
            width: 15px;
            height: 15px;
            border: 1px solid #323246;
            border-radius: 3px;
            background-color: #242432;
        }
        QCheckBox::indicator:hover {
            border-color: #00d2ff;
        }
        QCheckBox::indicator:checked {
            background-color: #00d2ff;
            border-color: #00d2ff;
            image: url(no_image); /* Simple solid color indicator */
        }
        QSplitter::handle {
            background-color: #1c1c24;
        }
        QSplitter::handle:horizontal {
            width: 4px;
        }
        """
        self.setStyleSheet(stylesheet)

    # Connections
    def connect_signals(self):
        # Video Thread Signals
        self.video_thread.video_loaded.connect(self.on_video_loaded)
        self.video_thread.frame_ready.connect(self.on_frame_ready)
        self.video_thread.tracking_ready.connect(self.on_tracking_ready)
        self.video_thread.tracking_failed.connect(self.on_tracking_failed)
        self.video_thread.playback_finished.connect(self.on_playback_finished)

        # User Video Control Button Connections
        self.btn_import.clicked.connect(self.import_video)
        self.btn_play.clicked.connect(self.play_video)
        self.btn_pause.clicked.connect(self.pause_video)
        self.btn_stop.clicked.connect(self.stop_video)
        self.btn_prev_frame.clicked.connect(self.prev_frame)
        self.btn_next_frame.clicked.connect(self.next_frame)

        # Slider interaction
        self.slider_progress.sliderMoved.connect(self.on_slider_moved)
        self.slider_progress.sliderPressed.connect(self.pause_video) # pause when seeking

        # Calibration buttons
        self.btn_set_ruler.toggled.connect(self.toggle_ruler_mode)
        self.btn_set_origin.toggled.connect(self.toggle_origin_mode)
        self.sb_ruler_length.valueChanged.connect(self.on_ruler_length_spinbox_changed)

        # Interactive drawing signals from label
        self.video_label.ruler_drawn.connect(self.on_ruler_drawn)
        self.video_label.origin_selected.connect(self.on_origin_selected)
        self.video_label.roi_selected.connect(self.on_roi_selected)

        # Tracker buttons
        self.btn_select_roi.toggled.connect(self.toggle_roi_mode)
        self.btn_init_tracker.clicked.connect(self.init_tracker)

        # Exporter button
        self.btn_export.clicked.connect(self.export_data)

        # Zoom buttons
        self.btn_zoom_in.clicked.connect(self.zoom_in)
        self.btn_zoom_out.clicked.connect(self.zoom_out)
        self.btn_zoom_fit.clicked.connect(self.zoom_fit)

        # Tracking range buttons
        self.btn_set_start_frame.clicked.connect(self.set_start_frame)
        self.btn_set_end_frame.clicked.connect(self.set_end_frame)
        self.btn_go_start.clicked.connect(self.go_to_start_frame)

    # State update helper
    def update_ui_state(self):
        has_video = self.video_thread.cap is not None
        self.btn_play.setEnabled(has_video)
        self.btn_pause.setEnabled(has_video)
        self.btn_stop.setEnabled(has_video)
        self.btn_prev_frame.setEnabled(has_video)
        self.btn_next_frame.setEnabled(has_video)
        self.slider_progress.setEnabled(has_video)
        self.btn_zoom_in.setEnabled(has_video)
        self.btn_zoom_out.setEnabled(has_video)
        self.btn_zoom_fit.setEnabled(has_video)
        self.btn_set_start_frame.setEnabled(has_video)
        self.btn_set_end_frame.setEnabled(has_video)
        self.btn_go_start.setEnabled(has_video)

        self.btn_set_ruler.setEnabled(has_video)
        self.btn_set_origin.setEnabled(has_video)
        self.btn_select_roi.setEnabled(has_video)

        # Exporter enabled only when tracking database has records
        self.btn_export.setEnabled(len(self.tracking_history) > 0)

    # --- Zoom helpers ---
    def _fit_zoom_to_viewport(self):
        """Calculate a zoom factor that makes the video fit inside the scroll area."""
        if self.video_width <= 0 or self.video_height <= 0:
            return
        vp = self.video_scroll.viewport()
        vp_w = vp.width() - 4
        vp_h = vp.height() - 4
        scale_w = vp_w / self.video_width
        scale_h = vp_h / self.video_height
        self.zoom_factor = min(scale_w, scale_h)
        self.zoom_factor = max(0.1, min(self.zoom_factor, 4.0))
        self.video_label.zoom_factor = self.zoom_factor
        self._apply_zoom_to_label()

    def _apply_zoom_to_label(self):
        """Resize the VideoLabel and re-render the cached pixmap at the current zoom."""
        if self.video_width <= 0 or self.video_height <= 0:
            return
        new_w = max(1, int(self.video_width * self.zoom_factor))
        new_h = max(1, int(self.video_height * self.zoom_factor))
        self.video_label.setFixedSize(new_w, new_h)
        self.video_label.zoom_factor = self.zoom_factor
        self.lbl_zoom_level.setText(f"{int(self.zoom_factor * 100)}%")
        if self.current_pixmap is not None:
            scaled = self.current_pixmap.scaled(
                new_w, new_h,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
            self.video_label.setPixmap(scaled)
        self.video_label.update()

    @Slot()
    def zoom_in(self):
        self.zoom_factor = min(4.0, self.zoom_factor * 1.25)
        self.video_label.zoom_factor = self.zoom_factor
        self._apply_zoom_to_label()

    @Slot()
    def zoom_out(self):
        self.zoom_factor = max(0.1, self.zoom_factor / 1.25)
        self.video_label.zoom_factor = self.zoom_factor
        self._apply_zoom_to_label()

    @Slot()
    def zoom_fit(self):
        self._fit_zoom_to_viewport()

    # Slot Handlers
    @Slot()
    def import_video(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Import Lab Experiment Video", "",
            "Video Files (*.mp4 *.avi *.mov *.mkv);;All Files (*)"
        )
        if file_path:
            self.video_thread.stop()
            self.tracking_history.clear()
            self.physics.clear()
            self.plot_canvas.clear()
            self.plot_vt.clear_data()
            self.plot_xt.clear_data()
            self.plot_yt.clear_data()
            self.plot_rt.clear_data()
            self.video_label.clear_all()
            self.log_table.setRowCount(0) # Clear tabular data log

            # Start the thread if not already running
            if not self.video_thread.isRunning():
                self.video_thread.start()

            success = self.video_thread.load_video(file_path)
            if not success:
                QMessageBox.critical(self, "Error", f"Failed to load video file:\n{file_path}")
            self.update_ui_state()

    @Slot(int, int, float, int)
    def on_video_loaded(self, width, height, fps, total_frames):
        self.video_width = width
        self.video_height = height
        self.video_fps = fps
        self.video_total_frames = total_frames

        # Configure player controls
        self.slider_progress.setRange(0, total_frames - 1)
        self.slider_progress.setValue(0)
        self.lbl_frame_info.setText(f"Frame: 0 / {total_frames} (0.00s)")

        # Pass video dimensions to VideoLabel for coordinate mapping
        self.video_label.video_width = width
        self.video_label.video_height = height

        # Set initial zoom to fit inside the scroll area viewport
        self._fit_zoom_to_viewport()

        # Set a default origin to the center of the video feed
        self.calibration.set_origin(width / 2.0, height / 2.0)
        self.video_label.origin_point = (int(width / 2.0), int(height / 2.0))
        self.lbl_origin_info.setText(f"Origin: ({int(width/2)}, {int(height/2)}) px (Default Center)")
        self.lbl_origin_info.setStyleSheet("color: #34c759;") # Active green

        self.update_ui_state()

    @Slot()
    def play_video(self):
        self.video_thread.play()

    @Slot()
    def pause_video(self):
        self.video_thread.pause()

    @Slot()
    def stop_video(self):
        self.video_thread.stop()
        self.slider_progress.setValue(0)
        self.lbl_frame_info.setText(f"Frame: 0 / {self.video_total_frames} (0.00s)")

    @Slot()
    def prev_frame(self):
        # current_frame_idx always points to the *next* frame to be read.
        # To show the previous frame we need to go back 2 positions.
        idx = max(0, self.video_thread.current_frame_idx - 2)
        self.video_thread.pause()
        self.video_thread.seek(idx)

    @Slot()
    def next_frame(self):
        # current_frame_idx points to the next frame to read, which is exactly what we want.
        idx = min(self.video_total_frames - 1, self.video_thread.current_frame_idx)
        self.video_thread.pause()
        self.video_thread.seek(idx)

    @Slot(int)
    def on_slider_moved(self, position):
        self.video_thread.seek(position)

    @Slot(QImage, int)
    def on_frame_ready(self, q_img, frame_idx):
        # Update progress slider without triggering slot recursion loop
        self.slider_progress.blockSignals(True)
        self.slider_progress.setValue(frame_idx)
        self.slider_progress.blockSignals(False)

        # Frame info label
        time_s = frame_idx / self.video_fps
        self.lbl_frame_info.setText(f"Frame: {frame_idx} / {self.video_total_frames} ({time_s:.2f}s)")

        # Cache the raw pixmap and render at current zoom
        self.current_pixmap = QPixmap.fromImage(q_img)
        self._apply_zoom_to_label()

    # Calibration triggers
    @Slot(bool)
    def toggle_ruler_mode(self, enabled):
        if enabled:
            # Uncheck other modes
            self.btn_set_origin.setChecked(False)
            self.btn_select_roi.setChecked(False)
            self.video_label.set_mode("ruler")
        else:
            self.video_label.set_mode("normal")

    @Slot(bool)
    def toggle_origin_mode(self, enabled):
        if enabled:
            # Uncheck other modes
            self.btn_set_ruler.setChecked(False)
            self.btn_select_roi.setChecked(False)
            self.video_label.set_mode("origin")
        else:
            self.video_label.set_mode("normal")

    @Slot(float)
    def on_ruler_drawn(self, px_length):
        # Turn off button check
        self.btn_set_ruler.setChecked(False)
        self.video_label.set_mode("normal")

        physical_m = self.sb_ruler_length.value()
        self.calibration.set_ruler(px_length, physical_m)

        self.lbl_scale_info.setText(f"Scale: {self.calibration.scale:.5f} m/px")
        self.lbl_scale_info.setStyleSheet("color: #34c759;") # Calibrated active green

        # Recalculate whole tracking history with new scale factor
        self.recalculate_history()

    @Slot(int, int)
    def on_origin_selected(self, x, y):
        # Turn off button check
        self.btn_set_origin.setChecked(False)
        self.video_label.set_mode("normal")

        self.calibration.set_origin(x, y)
        self.video_label.origin_point = (x, y)

        self.lbl_origin_info.setText(f"Origin: ({x}, {y}) px")
        self.lbl_origin_info.setStyleSheet("color: #34c759;") # Calibrated active green

        # Recalculate whole tracking history with new origin coordinates
        self.recalculate_history()

    @Slot(float)
    def on_ruler_length_spinbox_changed(self, val):
        if self.calibration.is_ruler_calibrated and self.video_label.ruler_start and self.video_label.ruler_end:
            # Re-calibrate using previous ruler pixels
            dx = self.video_label.ruler_end[0] - self.video_label.ruler_start[0]
            dy = self.video_label.ruler_end[1] - self.video_label.ruler_start[1]
            px_len = (dx**2 + dy**2) ** 0.5
            self.on_ruler_drawn(px_len)

    # Tracking triggers
    @Slot(bool)
    def toggle_roi_mode(self, enabled):
        if enabled:
            # Uncheck other modes
            self.btn_set_ruler.setChecked(False)
            self.btn_set_origin.setChecked(False)
            self.video_label.set_mode("roi")
        else:
            self.video_label.set_mode("normal")

    @Slot(int, int, int, int)
    def on_roi_selected(self, x, y, w, h):
        self.btn_select_roi.setChecked(False)
        self.video_label.set_mode("normal")

        self.current_roi = (x, y, w, h)
        self.video_label.tracked_bbox = (x, y, w, h)
        self.btn_init_tracker.setEnabled(True)
        self.lbl_tracker_status.setText(f"⬤ ROI set ({w}×{h}px) — click Initialize")
        self.lbl_tracker_status.setStyleSheet("color: #ff9500; font-size: 10px; font-weight: bold;")

    @Slot()
    def init_tracker(self):
        if self.current_roi:
            t_model = "CSRT"  # Always CSRT
            # Read colour selection from dropdown
            idx = self.combo_ball_color.currentIndex()
            ball_color = self.COLOR_KEY_MAP[idx] if 0 <= idx < len(self.COLOR_KEY_MAP) else "blue"
            # Pass the origin pixel so the tracker never locks onto the centre hole
            origin_px = (self.calibration.origin_x, self.calibration.origin_y) \
                if self.calibration.is_origin_calibrated else None
            # Tell the thread to re-initialize the tracker with the chosen colour
            self.video_thread.request_tracker_init(
                self.current_roi, t_model, ball_color, exclude_center=origin_px
            )
            # 2. Apply tracking range
            self.video_thread.set_tracking_range(
                self.tracking_start_frame,
                self.tracking_end_frame
            )
            # 3. Immediately enable active tracking (before play starts)
            self.video_thread.set_tracking_active(True)

            # Clear old tracks
            self.tracking_history.clear()
            self.physics.clear()
            self.plot_canvas.clear()
            self.plot_vt.clear_data()
            self.plot_xt.clear_data()
            self.plot_yt.clear_data()
            self.plot_rt.clear_data()
            self.log_table.setRowCount(0) # Clear tabular data log

            self.btn_export.setEnabled(False)

            # Update status and auto-play
            self.lbl_tracker_status.setText("⬤ Initializing... press ▶ Play")
            self.lbl_tracker_status.setStyleSheet("color: #ff9500; font-size: 10px; font-weight: bold;")
            # Auto-start playback so tracker begins immediately
            self.video_thread.play()

    @Slot()
    def set_start_frame(self):
        """Mark the currently displayed frame as the tracking start."""
        # current_frame_idx is the NEXT frame to read, so displayed frame is idx-1
        frame = max(0, self.video_thread.current_frame_idx - 1)
        self.tracking_start_frame = frame
        self._update_range_label()
        self.video_thread.set_tracking_range(self.tracking_start_frame, self.tracking_end_frame)

    @Slot()
    def set_end_frame(self):
        """Mark the currently displayed frame as the tracking end."""
        frame = max(0, self.video_thread.current_frame_idx - 1)
        self.tracking_end_frame = frame
        self._update_range_label()
        self.video_thread.set_tracking_range(self.tracking_start_frame, self.tracking_end_frame)

    @Slot()
    def go_to_start_frame(self):
        """Seek video back to the marked start frame."""
        if self.tracking_start_frame >= 0:
            self.video_thread.pause()
            self.video_thread.seek(self.tracking_start_frame)

    def _update_range_label(self):
        end_str = "END" if self.tracking_end_frame < 0 else str(self.tracking_end_frame)
        t_start = self.tracking_start_frame / self.video_fps if self.video_fps > 0 else 0
        t_end_str = "END" if self.tracking_end_frame < 0 else f"{self.tracking_end_frame / self.video_fps:.2f}s"
        self.lbl_range_info.setText(
            f"Range: Start={self.tracking_start_frame} ({t_start:.2f}s)  End={end_str} ({t_end_str})"
        )
        self.lbl_range_info.setStyleSheet("color: #34c759; font-family: monospace; font-size: 10px;")

    @Slot(bool)
    def toggle_tracking(self, enabled):
        self.video_thread.set_tracking_active(enabled)

    # Tracking Results
    @Slot(int, int, int, int, int)
    def on_tracking_ready(self, x, y, w, h, frame_idx):
        self.video_label.tracked_bbox = (x, y, w, h)
        self.video_label.update()

        # Update status on first tracking point
        if not self.tracking_history:
            self.lbl_tracker_status.setText("⬤ Tracking active")
            self.lbl_tracker_status.setStyleSheet("color: #34c759; font-size: 10px; font-weight: bold;")

        # Center of bounding box in pixel units
        cx = x + w / 2.0
        cy = y + h / 2.0

        # Telemetry physical conversion
        time_s = frame_idx / self.video_fps
        x_m, y_m = self.calibration.to_physical(cx, cy)

        # ── Outlier rejection at DATA level ──────────────────────
        # If the physical position jumps > 0.5 m from the last recorded
        # point in a single frame, it is a false detection (e.g. a white
        # reflection). We silently skip recording it — the tracker itself
        # is untouched so it recovers automatically next frame.
        if self.tracking_history:
            prev = self.tracking_history[-1]
            dist_m = ((x_m - prev["x_m"])**2 + (y_m - prev["y_m"])**2) ** 0.5
            if dist_m > 0.5:
                return  # skip this outlier point entirely

        if self.tracking_history and frame_idx <= self.tracking_history[-1]["frame"]:
            return  # Do not update physics history with duplicate/backward timestamps.

        # Mass-based readings (read once, passed into the physics engine so
        # it can use them for the omega/velocity noise filtering as well as
        # for the force calculations below)
        m_ball = self.spin_m_ball.value()
        M_hang = self.spin_M_hang.value()

        # Pass to physics engine
        physics_data = self.physics.add_point(time_s, x_m, y_m, m_ball=m_ball, M_hang=M_hang)

        # Speed now comes from the physics engine's smoothed polar
        # decomposition (v = sqrt(v_r^2 + v_theta^2)) instead of a raw
        # frame-difference of noisy tracker positions -- the raw version is
        # what produced the spiky "spanks" in the v(t)/x(t)/y(t) plots.
        v_m_s = physics_data["v_m_s"]

        # Mass-based force calculations
        F_c_N = m_ball * (physics_data["omega_rad_s"] ** 2) * physics_data["r_m"]
        F_g_N = M_hang * 9.81   # tension from hanging mass

        # Build telemetry log record
        telemetry = {
            "frame":         frame_idx,
            "time_s":        time_s,
            "x_pixel":       cx,
            "y_pixel":       cy,
            "x_m":           x_m,
            "y_m":           y_m,
            "x_m_smoothed":  physics_data["x_m_smoothed"],
            "y_m_smoothed":  physics_data["y_m_smoothed"],
            "v_m_s":         v_m_s,
            "r_m":           physics_data["r_m"],
            "theta_rad":     physics_data["theta_rad"],
            "omega_rad_s":   physics_data["omega_rad_s"],
            "ac_m_s2":       physics_data["ac_m_s2"],
            "F_c_N":         F_c_N,
            "F_g_N":         F_g_N,
        }

        # Append data if frame has not been already tracked (avoid double logging on pause-seeks)
        if not self.tracking_history or self.tracking_history[-1]["frame"] < frame_idx:
            self.tracking_history.append(telemetry)
            self.btn_export.setEnabled(True)

            # Insert new row into the Data Log Table
            row_idx = self.log_table.rowCount()
            self.log_table.insertRow(row_idx)
            self.log_table.setItem(row_idx, 0, QTableWidgetItem(str(frame_idx)))
            self.log_table.setItem(row_idx, 1, QTableWidgetItem(f"{time_s:.3f}"))
            self.log_table.setItem(row_idx, 2, QTableWidgetItem(f"{x_m:.3f}"))
            self.log_table.setItem(row_idx, 3, QTableWidgetItem(f"{y_m:.3f}"))
            self.log_table.setItem(row_idx, 4, QTableWidgetItem(f"{v_m_s:.3f}"))
            self.log_table.setItem(row_idx, 5, QTableWidgetItem(f"{physics_data['r_m']:.3f}"))

            # Scroll to the newly added row so the user sees real-time updates
            self.log_table.scrollToBottom()

        # Update live plots with extreme performance (blitting handles 60 FPS easily)
        # x/y plotted here are the physics engine's smoothed positions
        # (x_m_smoothed/y_m_smoothed) rather than the raw tracker output --
        # this is what removes the noisy "spank" jitter from x(t)/y(t)/v(t)
        # while r(t) is left completely untouched, since it was already fine.
        ts = [d["time_s"]       for d in self.tracking_history]
        xs = [d["x_m_smoothed"] for d in self.tracking_history]
        ys = [d["y_m_smoothed"] for d in self.tracking_history]
        vs = [d["v_m_s"]        for d in self.tracking_history]
        rs = [d["r_m"]          for d in self.tracking_history]

        self.plot_canvas.update_plot(xs, ys)
        self.plot_vt.update_data(ts, vs)       # v(t)
        self.plot_xt.update_data(ts, xs)       # x(t)
        self.plot_yt.update_data(ts, ys)       # y(t)
        self.plot_rt.update_data(ts, rs)       # r(t)

    @Slot()
    def on_tracking_failed(self):
        current_frame = max(0, self.video_thread.current_frame_idx - 1)
        reached_end = (self.tracking_end_frame >= 0 and current_frame >= self.tracking_end_frame)
        if reached_end:
            self.lbl_tracker_status.setText(f"⬤ Tracking complete (end frame reached)")
            self.lbl_tracker_status.setStyleSheet("color: #00d2ff; font-size: 10px; font-weight: bold;")
        else:
            self.lbl_tracker_status.setText("⬤ Tracker LOST — re-initialize")
            self.lbl_tracker_status.setStyleSheet("color: #ff3b30; font-size: 10px; font-weight: bold;")
            QMessageBox.warning(
                self, "Tracking Warning",
                "The computer vision tracker lost target locking on the ball.\n"
                "Please select a new ROI box and initialize again."
            )

    @Slot()
    def on_playback_finished(self):
        self.btn_play.setChecked(False)
        QMessageBox.information(self, "Finished", "Experiment video playback reached the end.")

    # History management helper
    def recalculate_history(self):
        if not self.tracking_history:
            return

        temp_history = self.tracking_history.copy()
        self.physics.clear()
        self.tracking_history.clear()
        self.log_table.setRowCount(0) # Clear data log for rebuilding

        m_ball = self.spin_m_ball.value()
        M_hang = self.spin_M_hang.value()

        for item in temp_history:
            cx = item["x_pixel"]
            cy = item["y_pixel"]
            f_idx = item["frame"]
            t_s = item["time_s"]

            # Re-scale & re-center
            x_m, y_m = self.calibration.to_physical(cx, cy)
            physics_data = self.physics.add_point(t_s, x_m, y_m, m_ball=m_ball, M_hang=M_hang)

            re_telemetry = {
                "frame": f_idx,
                "time_s": t_s,
                "x_pixel": cx,
                "y_pixel": cy,
                "x_m": x_m,
                "y_m": y_m,
                "x_m_smoothed": physics_data["x_m_smoothed"],
                "y_m_smoothed": physics_data["y_m_smoothed"],
                "v_m_s": physics_data["v_m_s"],
                "r_m": physics_data["r_m"],
                "theta_rad": physics_data["theta_rad"],
                "omega_rad_s": physics_data["omega_rad_s"],
                "ac_m_s2": physics_data["ac_m_s2"],
                "F_c_N": m_ball * physics_data["ac_m_s2"],
                "F_g_N": M_hang * 9.81,
            }
            self.tracking_history.append(re_telemetry)

            # Populate Data Log Table row
            row_idx = self.log_table.rowCount()
            self.log_table.insertRow(row_idx)
            self.log_table.setItem(row_idx, 0, QTableWidgetItem(str(f_idx)))
            self.log_table.setItem(row_idx, 1, QTableWidgetItem(f"{t_s:.3f}"))
            self.log_table.setItem(row_idx, 2, QTableWidgetItem(f"{x_m:.3f}"))
            self.log_table.setItem(row_idx, 3, QTableWidgetItem(f"{y_m:.3f}"))
            self.log_table.setItem(row_idx, 4, QTableWidgetItem(f"{physics_data['v_m_s']:.3f}"))
            self.log_table.setItem(row_idx, 5, QTableWidgetItem(f"{physics_data['r_m']:.3f}"))

        # Refresh all plots -- x/y/v come from the physics engine's smoothed
        # kinematics (same fix as on_tracking_ready) instead of re-deriving
        # velocity from a second, independent frame-difference of raw,
        # noisy positions.
        ts = [d["time_s"]       for d in self.tracking_history]
        xs = [d["x_m_smoothed"] for d in self.tracking_history]
        ys = [d["y_m_smoothed"] for d in self.tracking_history]
        rs = [d["r_m"]          for d in self.tracking_history]
        vs = [d["v_m_s"]        for d in self.tracking_history]

        self.plot_canvas.update_plot(xs, ys)
        self.plot_vt.update_data(ts, vs)
        self.plot_xt.update_data(ts, xs)
        self.plot_yt.update_data(ts, ys)
        self.plot_rt.update_data(ts, rs)

    # Exporter trigger
    @Slot()
    def export_data(self):
        if not self.tracking_history:
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Telemetry to CSV", "Exported_Data.csv",
            "CSV Files (*.csv);;All Files (*)"
        )
        if file_path:
            success = export_to_csv(self.tracking_history, file_path)
            if success:
                QMessageBox.information(
                    self, "Export Complete", 
                    f"Tracking telemetry exported successfully to:\n{file_path}"
                )
            else:
                QMessageBox.critical(
                    self, "Export Error", 
                    "An error occurred while saving the telemetry log to CSV."
                )

    def take_screenshot(self):
        self.show()
        # Process pending events to ensure layout and widgets render fully
        QApplication.processEvents()

        # Automate simulation for a beautiful screenshot showing tracking and plot
        if os.path.exists("test_orbit.mp4"):
            print("Automating simulation for verification screenshot...")
            # Start the thread if not already running
            if not self.video_thread.isRunning():
                self.video_thread.start()

            self.video_thread.load_video("test_orbit.mp4")

            # Calibrate ruler (200px = 0.3m)
            self.sb_ruler_length.setValue(0.300)
            self.calibration.set_ruler(200.0, 0.300)
            self.lbl_scale_info.setText(f"Scale: {self.calibration.scale:.5f} m/px")
            self.lbl_scale_info.setStyleSheet("color: #34c759;")

            # Set origin at center
            self.calibration.set_origin(320, 240)
            self.video_label.origin_point = (320, 240)
            self.lbl_origin_info.setText("Origin: (320, 240) px")
            self.lbl_origin_info.setStyleSheet("color: #34c759;")

            # ROI for ball at start: Center is ~ (530, 240), box is (518, 228, 24, 24)
            self.combo_ball_color.setCurrentIndex(self.COLOR_KEY_MAP.index("red"))
            self.current_roi = (518, 228, 24, 24)
            self.video_label.tracked_bbox = self.current_roi

            # Initialize tracker
            self.init_tracker()

            # Play video to let the tracker process about 2.5 seconds (75 frames) of orbit
            self.video_thread.play()

            # Schedule capture after 2.5s of playback
            from PySide6.QtCore import QTimer
            QTimer.singleShot(2500, self.save_and_quit)
        else:
            print("Simulation video not found, taking static screenshot...")
            self.save_and_quit()

    def save_and_quit(self):
        self.video_thread.pause()
        QApplication.processEvents()
        pixmap = self.grab()
        screenshot_path = os.path.abspath("app_screenshot.png")
        pixmap.save(screenshot_path)
        print(f"Screenshot successfully saved to {screenshot_path}")
        self.close()
        QApplication.quit()

    def closeEvent(self, event):
        # Stop thread processing loop safely before exiting app
        self.video_thread.stop_thread()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    if "--screenshot" in sys.argv:
        from PySide6.QtCore import QTimer
        # Wait a small delay to make sure window is created and event loop is active
        QTimer.singleShot(1000, window.take_screenshot)
    window.show()
    sys.exit(app.exec())
