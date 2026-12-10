import logging
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
from PySide6.QtCore import Qt

logger = logging.getLogger(__name__)

# Try importing pyqtgraph for high-performance real-time plotting
try:
    import pyqtgraph as pg
    # Set default background & antialiasing
    pg.setConfigOption('background', '#0f172a')
    pg.setConfigOption('foreground', '#94a3b8')
    pg.setConfigOptions(antialias=True)
    HAS_PYQTGRAPH = True
except ImportError:
    HAS_PYQTGRAPH = False

class StockChartWidget(QWidget):
    """
    Real-time Stock Price Line Chart Component.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.x_data = []
        self.y_data = []

        if HAS_PYQTGRAPH:
            self.plot_widget = pg.PlotWidget(self)
            self.plot_widget.showGrid(x=True, y=True, alpha=0.2)
            self.plot_widget.setLabel('left', 'Price ($)')
            self.plot_widget.setLabel('bottom', 'Ticks')

            # Create plot curve with green glow line
            self.curve = self.plot_widget.plot(
                pen=pg.mkPen(color='#10b981', width=2),
                symbol=None
            )
            layout.addWidget(self.plot_widget)
        else:
            self.lbl = QLabel("Chart View (Install pyqtgraph for live interactive charts)", self)
            self.lbl.setAlignment(Qt.AlignCenter)
            layout.addWidget(self.lbl)

    def set_data(self, prices: list):
        """Set full historical price dataset."""
        self.y_data = [float(p) for p in prices]
        self.x_data = list(range(len(self.y_data)))

        if HAS_PYQTGRAPH and hasattr(self, 'curve'):
            self.curve.setData(self.x_data, self.y_data)

    def add_point(self, new_price: float):
        """Add a single tick price point to real-time chart."""
        self.y_data.append(float(new_price))
        if len(self.y_data) > 500:
            self.y_data.pop(0)

        self.x_data = list(range(len(self.y_data)))

        if HAS_PYQTGRAPH and hasattr(self, 'curve'):
            self.curve.setData(self.x_data, self.y_data)

    def set_theme(self, is_dark: bool):
        """Update chart background color based on theme."""
        if HAS_PYQTGRAPH and hasattr(self, 'plot_widget'):
            bg = '#0f172a' if is_dark else '#ffffff'
            fg = '#94a3b8' if is_dark else '#334155'
            self.plot_widget.setBackground(bg)
            self.plot_widget.getAxis('left').setTextPen(fg)
            self.plot_widget.getAxis('bottom').setTextPen(fg)
