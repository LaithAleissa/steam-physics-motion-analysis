from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import numpy as np

class PlotCanvas(FigureCanvas):
    def __init__(self, parent=None, width=4, height=4, dpi=100):
        # Premium dark theme styling for plotting
        self.fig = Figure(figsize=(width, height), dpi=dpi, facecolor='#1e1e24')
        self.axes = self.fig.add_subplot(111)
        self.axes.set_facecolor('#1e1e24')
        self.axes.set_aspect('equal', adjustable='box')  # Force square plot area

        # Configure borders/spines
        for spine in self.axes.spines.values():
            spine.set_color('#3e3e4a')

        # Tick markers & labels
        self.axes.tick_params(colors='#8e8e9a', labelsize=8)
        self.axes.grid(True, color='#2e2e3a', linestyle=':', linewidth=0.8)

        # Axis Titles
        self.axes.set_xlabel("X (meters)", color='#8e8e9a', fontsize=9)
        self.axes.set_ylabel("Y (meters)", color='#8e8e9a', fontsize=9)
        self.axes.set_title("Ball Trajectory (Physical Space)", color='#e2e2e9', fontsize=10, pad=10, fontweight='bold')

        super(PlotCanvas, self).__init__(self.fig)
        self.setParent(parent)

        # Trajectory elements — thin line so closely spaced orbits are distinguishable
        self.trajectory_line, = self.axes.plot([], [], color='#00d2ff', linewidth=1.0, label='Trajectory')
        self.ball_dot, = self.axes.plot([], [], 'o', color='#ff3b30', markersize=5, label='Current Pos')
        self.origin_dot, = self.axes.plot([0], [0], 'x', color='#34c759', markersize=6, markeredgewidth=1.5, label='Origin')

        # Legend styling
        self.legend = self.axes.legend(facecolor='#15151a', edgecolor='#2e2e3a', labelcolor='#e2e2e9', fontsize=8, loc='upper right')

        self.fig.tight_layout()

    def update_plot(self, x_list, y_list):
        self.trajectory_line.set_data(x_list, y_list)
        if not x_list:
            self.ball_dot.set_data([], [])
            self.axes.set_xlim(-0.1, 0.1)
            self.axes.set_ylim(-0.1, 0.1)
            if hasattr(self, 'background'):
                del self.background
            self.draw_idle()
            return

        self.ball_dot.set_data([x_list[-1]], [y_list[-1]])

        # Fit viewing window dynamically around elements
        all_x = x_list + [0]
        all_y = y_list + [0]
        min_x, max_x = min(all_x), max(all_x)
        min_y, max_y = min(all_y), max(all_y)

        # 40% margin so orbits look spread out with space around the circle
        range_x = max_x - min_x
        range_y = max_y - min_y
        margin_x = max(0.05, range_x * 0.40)
        margin_y = max(0.05, range_y * 0.40)

        # Equalize axes to preserve circular shape
        max_range = max(range_x + 2*margin_x, range_y + 2*margin_y)
        mid_x = (min_x + max_x) / 2
        mid_y = (min_y + max_y) / 2

        half_range = max_range / 2
        
        new_xlim = (mid_x - half_range, mid_x + half_range)
        new_ylim = (mid_y - half_range, mid_y + half_range)
        
        cur_xlim = self.axes.get_xlim()
        cur_ylim = self.axes.get_ylim()

        # Only resize if the limits changed by more than a tiny threshold
        needs_resize = (abs(new_xlim[0] - cur_xlim[0]) > 0.05 or abs(new_xlim[1] - cur_xlim[1]) > 0.05 or
                        abs(new_ylim[0] - cur_ylim[0]) > 0.05 or abs(new_ylim[1] - cur_ylim[1]) > 0.05)

        if needs_resize or not hasattr(self, 'background'):
            self.axes.set_xlim(new_xlim)
            self.axes.set_ylim(new_ylim)
            
            # Hide dynamic artists to prevent them from getting baked into the static background
            self.trajectory_line.set_visible(False)
            self.ball_dot.set_visible(False)
            self.origin_dot.set_visible(False)
            
            self.draw()
            self.background = self.fig.canvas.copy_from_bbox(self.axes.bbox)
            
            # Unhide and render
            self.trajectory_line.set_visible(True)
            self.ball_dot.set_visible(True)
            self.origin_dot.set_visible(True)
            
            self.axes.draw_artist(self.trajectory_line)
            self.axes.draw_artist(self.origin_dot)
            self.axes.draw_artist(self.ball_dot)
            self.fig.canvas.blit(self.axes.bbox)
        else:
            self.fig.canvas.restore_region(self.background)
            self.axes.draw_artist(self.trajectory_line)
            self.axes.draw_artist(self.origin_dot)
            self.axes.draw_artist(self.ball_dot)
            self.fig.canvas.blit(self.axes.bbox)

    def clear(self):
        self.trajectory_line.set_data([], [])
        self.ball_dot.set_data([], [])
        self.axes.set_xlim(-0.1, 0.1)
        self.axes.set_ylim(-0.1, 0.1)
        if hasattr(self, 'background'):
            del self.background
        self.draw_idle()
