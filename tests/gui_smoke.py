"""Offscreen construction and clean shutdown; not an interaction test."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from main import MainWindow

app = QApplication(sys.argv)
window = MainWindow()
window.show()
QTimer.singleShot(250, window.close)
assert app.exec() == 0
print("GUI construction and shutdown passed.")
