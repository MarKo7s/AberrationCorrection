"""Launch panel for ModMuxAberrationCorrection. The optimizer stays free of Qt."""

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class OptimizerWidget(QWidget):
    """Check polarizations and aberration keys, then start or stop a run."""

    def __init__(self, optimizer, aberration_keys, parent=None):
        super().__init__(parent)
        self._optimizer = optimizer
        self._aberration_keys = aberration_keys
        self._buildUI()

        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._refresh)
        self._timer.start()
        self._refresh()

    def _buildUI(self):
        self.setWindowTitle("Aberration optimization")
        self.resize(250, 400)

        pol_box = QGroupBox("Polarization")
        pol_layout = QVBoxLayout(pol_box)
        self._pol_h = QCheckBox("H")
        self._pol_v = QCheckBox("V")
        self._pol_h.setChecked(True)
        self._pol_v.setChecked(True)
        pol_layout.addWidget(self._pol_h)
        pol_layout.addWidget(self._pol_v)

        ab_box = QGroupBox("Aberrations")
        ab_layout = QVBoxLayout(ab_box)
        self._aberrations = []
        for key in self._aberration_keys:
            box = QCheckBox(str(key))
            self._aberrations.append((str(key), box))
            ab_layout.addWidget(box)
        self._center = QCheckBox("Centering")
        ab_layout.addWidget(self._center)

        self._button = QPushButton("Start optimization")
        self._button.clicked.connect(self._on_button)
        self._info = QLabel("State: idle")
        self._info.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addWidget(pol_box)
        layout.addWidget(ab_box)
        layout.addWidget(self._button)
        layout.addWidget(self._info)

    def _running(self):
        thread = self._optimizer._thread
        return thread is not None and thread.is_alive()

    def _selected_pol(self):
        h_on = self._pol_h.isChecked()
        v_on = self._pol_v.isChecked()
        if h_on and v_on:
            return "HV"
        if h_on:
            return "H"
        if v_on:
            return "V"
        return None

    def _on_button(self):
        if self._running():
            if not self._optimizer._stop_optimization:
                self._optimizer._stop_optimization = True
            return

        pol = self._selected_pol()
        if pol is None:
            return
        keys = [key for key, box in self._aberrations if box.isChecked()]
        if self._center.isChecked():
            keys.append("center")
        self._optimizer.optimize(pol, keys)

    def _refresh(self):
        running = self._running()
        if running:
            self._button.setText("Stop")
        else:
            self._button.setText("Start optimization")
        self._info.setText(self._info_text(running))

    def _info_text(self, running):
        if not running:
            state = "idle"
        elif self._optimizer._stop_optimization:
            state = "stopping"
        else:
            state = "optimizing"
        lines = [f"State: {state}"]
        lines.extend(self._znk_lines())
        lines.extend(self._center_lines())
        return "\n".join(lines)

    def _znk_lines(self):
        results = self._optimizer.znk_last_result
        if not results:
            return ["Zernike: no result"]
        lines = []
        for pol, record in results.items():
            improvement = record["power_improvement"]
            if improvement is None:
                delta = "n/a"
            else:
                delta = f"{improvement:+.4g}"
            lines.append(f"Zernike {pol}: power {record['power']:.4g} ({delta})")
        return lines

    def _center_lines(self):
        results = self._optimizer.center_last_result
        if not results:
            return ["Center: no result"]
        lines = []
        for pol, record in results.items():
            snr_delta = record["snr_improvement"]
            center_delta = record["center_improvement"]
            if snr_delta is None:
                snr_text = "n/a"
            else:
                snr_text = f"{snr_delta:+.4g} dB"
            if center_delta is None:
                center_text = "n/a"
            else:
                center_text = f"{center_delta[0]:+.3g}, {center_delta[1]:+.3g} px"
            lines.append(
                f"Center {pol}: SNR {record['snr']:.4g} dB ({snr_text}), move ({center_text})"
            )
        return lines
