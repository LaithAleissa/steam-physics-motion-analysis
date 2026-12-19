from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import numpy as np


class TimePlotCanvas(FigureCanvas):
    """
    Compact time-series plot: one line on a dark themed axes.
    Designed to be small — 3 or 4 of these tile side-by-side in the analytics grid.
    """

    def __init__(self, title: str, ylabel: str, color: str = '#00d2ff',
                 parent=None, width=3, height=2, dpi=80):
        self.fig = Figure(figsize=(width, height), dpi=dpi, facecolor='#1e1e24')
        self.axes = self.fig.add_subplot(111)
        self.axes.set_facecolor('#1e1e24')

        for spine in self.axes.spines.values():
            spine.set_color('#3e3e4a')

        self.axes.tick_params(colors='#8e8e9a', labelsize=7)
        self.axes.grid(True, color='#2e2e3a', linestyle=':', linewidth=0.6)

        self.axes.set_xlabel("Time (s)", color='#8e8e9a', fontsize=8)
        self.axes.set_ylabel(ylabel,     color='#8e8e9a', fontsize=8)
        self.axes.set_title(title,       color='#e2e2e9', fontsize=9,
                            fontweight='bold', pad=6)

        super(TimePlotCanvas, self).__init__(self.fig)
        self.setParent(parent)

        self.line, = self.axes.plot([], [], color=color, linewidth=1.1,
                                    solid_capstyle='round')
        self.fig.tight_layout(pad=0.6)

    # ------------------------------------------------------------------

    def update_data(self, t_list, v_list):
        """Replace the plot data using high-performance blitting."""
        self.line.set_data(t_list, v_list)
        if not t_list:
            return

        t_min = t_list[0]
        t_max = t_list[-1]
        v_current = v_list[-1]

        xlim = self.axes.get_xlim()
        ylim = self.axes.get_ylim()

        needs_resize = False

        # If this is the first data point, tightly bound it
        if not getattr(self, 'has_data', False):
            self.axes.set_xlim(t_min, t_min + 5.0)
            self.axes.set_ylim(v_current - 0.1, v_current + 0.1)
            self.has_data = True
            needs_resize = True
            xlim = self.axes.get_xlim()
            ylim = self.axes.get_ylim()

        # Extend X axis in chunks ahead of time
        if t_max >= xlim[1] - 0.2:
            self.axes.set_xlim(xlim[0], t_max + 5.0)
            needs_resize = True

        # Extend Y axis dynamically
        if v_current >= ylim[1] or v_current <= ylim[0]:
            v_max = max(v_list)
            v_min = min(v_list)
            y_range = max(abs(v_max - v_min), 0.1)
            self.axes.set_ylim(v_min - y_range*0.5, v_max + y_range*0.5)
            needs_resize = True

        if needs_resize or not hasattr(self, 'background'):
            # Hide the line so it doesn't get baked into the background
            self.line.set_visible(False)
            self.draw()
            self.background = self.fig.canvas.copy_from_bbox(self.axes.bbox)
            
            # Unhide and render dynamically
            self.line.set_visible(True)
            self.axes.draw_artist(self.line)
            self.fig.canvas.blit(self.axes.bbox)
        else:
            self.fig.canvas.restore_region(self.background)
            self.axes.draw_artist(self.line)
            self.fig.canvas.blit(self.axes.bbox)

    def clear_data(self):
        """Erase all data and reset axes."""
        self.line.set_data([], [])
        self.axes.set_xlim(0, 10)
        self.axes.set_ylim(-1, 1)
        if hasattr(self, 'background'):
            del self.background
        self.has_data = False
        self.draw_idle()
