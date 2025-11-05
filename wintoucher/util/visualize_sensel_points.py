#!/usr/bin/env python

import sys
import os
from typing import List, Dict
import sensel  # direct sensel API
import sensel_touch_points as stp  # reuse device helpers
from PyQt5 import QtCore, QtGui, QtWidgets

def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))

def linear_map(value: float, in_min: float, in_max: float, out_min: float, out_max: float) -> float:
    if in_max == in_min:
        return out_min
    t = (value - in_min) / float(in_max - in_min)
    return out_min + t * (out_max - out_min)

class SenselVisualizerWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super(SenselVisualizerWidget, self).__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)

        try:
            screen = QtWidgets.QApplication.primaryScreen()
            if screen is not None:
                size = screen.geometry()
                self.setMinimumSize(size.width(), size.height())
                self.setMaximumSize(size.width(), size.height())
        except Exception:
            pass

        self._points: List[Dict[str, float]] = []
        self._pen = QtGui.QPen(QtGui.QColor(255, 255, 255, 200))
        self._pen.setWidth(2)
        self._brush = QtGui.QBrush(QtGui.QColor(0, 180, 255, 90))
        self._pressed_brush = QtGui.QBrush(QtGui.QColor(255, 0, 0, 160))
        self._font = QtGui.QFont()
        self._font.setPointSize(9)
        self._text_pen = QtGui.QPen(QtGui.QColor(255, 255, 255, 230))
        self._text_shadow_pen = QtGui.QPen(QtGui.QColor(0, 0, 0, 200))

    def update_points(self, points: List[Dict[str, float]]):
        self._points = points
        self.update()

    def paintEvent(self, a0):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)

        painter.fillRect(self.rect(), QtCore.Qt.GlobalColor.transparent)
        painter.setPen(self._pen)
        painter.setBrush(self._brush)
        painter.setFont(self._font)

        width = float(self.width())
        height = float(self.height())

        for p in self._points:
            x_raw = float(p.get('x', 0.0))
            y_raw = float(p.get('y', 0.0))
            force = float(p.get('force', 0.0))
            pressed = bool(p.get('pressed', False))

            x = linear_map(x_raw, 1.0, 230.0, 1.0, width)
            y = linear_map(y_raw, 1.0, 127.0, 1.0, height)

            x = clamp(x, 1.0, max(1.0, width - 1.0))
            y = clamp(y, 1.0, max(1.0, height - 1.0))

            force_clamped = clamp(force, 0.0, 1500.0)
            radius = linear_map(force_clamped, 0.0, 1500.0, 6.0, 100.0)

            painter.setBrush(self._pressed_brush if pressed else self._brush)
            painter.drawEllipse(QtCore.QPointF(x, y), radius, radius)

            label = f"{x_raw:.1f},{y_raw:.1f}"
            tx = clamp(x + radius + 6.0, 1.0, max(1.0, width - 2.0))
            ty = clamp(y - radius - 6.0, 1.0, max(1.0, height - 2.0))

            painter.setPen(self._text_shadow_pen)
            painter.drawText(QtCore.QPointF(tx + 1.0, ty + 1.0), label)

            painter.setPen(self._text_pen)
            painter.drawText(QtCore.QPointF(tx, ty), label)

        border_pen = QtGui.QPen(QtGui.QColor(255, 0, 0))
        border_pen.setWidth(1)
        painter.setPen(border_pen)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawRect(QtCore.QRectF(0.5, 0.5, float(self.width()) - 1.0, float(self.height()) - 1.0))

class SenselReader(QtCore.QObject):
    points_updated = QtCore.pyqtSignal(list)
    closed = QtCore.pyqtSignal()

    def __init__(self, parent=None):
        super(SenselReader, self).__init__(parent)
        self._handle = None
        self._frame = None
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(QtCore.Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._poll)

    def start(self):
        self._handle = stp.open_sensel()
        if self._handle is None:
            return
        self._frame = stp.init_frame(self._handle)
        self._timer.start(16)

    @QtCore.pyqtSlot()
    def _poll(self):
        if not self._handle or not self._frame:
            return

        sensel.readSensor(self._handle)
        (_, num_frames) = sensel.getNumAvailableFrames(self._handle)

        if num_frames <= 0:
            return

        for _ in range(num_frames):
            sensel.getFrame(self._handle, self._frame)
            points = []

            if self._frame.n_contacts > 0:
                current_ids = []
                for idx in range(self._frame.n_contacts):
                    c = self._frame.contacts[idx]
                    current_ids.append(int(c.id))
                    pressed = stp.update_contact_pressed_state(c)

                    points.append({
                        'id': int(c.id),
                        'x': float(c.x_pos),
                        'y': float(c.y_pos),
                        'force': float(c.total_force),
                        'pressed': bool(pressed)
                    })

                try:
                    stp.reset_missing_contacts(set(current_ids))
                except Exception:
                    pass
            else:
                try:
                    stp.reset_missing_contacts(set())
                except Exception:
                    pass

            self.points_updated.emit(points)

    def stop(self):
        try:
            if self._handle is not None and self._frame is not None:
                stp.close_sensel(self._handle, self._frame)
        finally:
            self._handle = None
            self._frame = None
            self._timer.stop()
            self.closed.emit()

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super(MainWindow, self).__init__()
        self.setWindowTitle("Sensel Points Visualizer")
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground, True)
        # use the WindowType enum to satisfy type checkers
        self.setWindowFlag(QtCore.Qt.WindowType.FramelessWindowHint, True)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_NoSystemBackground, True)

        try:
            screen = QtWidgets.QApplication.primaryScreen()
            if screen is not None:
                size = screen.geometry()
                self.setFixedSize(size.width(), size.height())
        except Exception:
            pass

        self._widget = SenselVisualizerWidget(self)
        self.setCentralWidget(self._widget)

        self._reader = SenselReader(self)
        self._reader.points_updated.connect(self._widget.update_points)

        self._about_to_quit = False

    def showEvent(self, a0):
        super(MainWindow, self).showEvent(a0)
        QtCore.QTimer.singleShot(0, self._reader.start)

    def closeEvent(self, event): # type: ignore
        if self._about_to_quit:
            return super(MainWindow, self).closeEvent(event)
        event.ignore()
        self._about_to_quit = True
        self._reader.closed.connect(self._finish_close)
        QtCore.QTimer.singleShot(0, self._reader.stop)

    def _finish_close(self):
        super(MainWindow, self).close()

def main():
    app = QtWidgets.QApplication(sys.argv)
    app.setAttribute(QtCore.Qt.AA_UseOpenGLES, True) # type: ignore
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()