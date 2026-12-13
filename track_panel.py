from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel, QSlider, QMenu
from PySide6.QtGui import QAction
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QLinearGradient

class TrackMinimapWidget(QWidget):
    clicked = Signal()

    def __init__(self, track, max_project_ticks, parent=None):
        super().__init__(parent)
        self.track = track
        self.max_project_ticks = max(16, max_project_ticks)
        self.setMinimumHeight(28)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        h = self.height()

        # Fondo sutil del carril de tiempo
        painter.fillRect(QRectF(0, 2, w, h - 4), QColor(255, 255, 255, 165))
        painter.setPen(QPen(QColor("#BDBDBD"), 1))
        painter.drawRect(QRectF(0, 2, w - 1, h - 5))

        # Linea divisoria central (arriba = Arka, abajo = Ira)
        mid_y = h / 2.0
        painter.setPen(QPen(QColor(0, 0, 0, 35), 1, Qt.DashLine))
        painter.drawLine(0, int(mid_y), w, int(mid_y))

        # Marcas de compases cada 16 ticks (4 tiempos)
        painter.setPen(QPen(QColor(0, 0, 0, 45), 1))
        for t in range(16, self.max_project_ticks + 1, 16):
            bx = (t / self.max_project_ticks) * w
            painter.drawLine(int(bx), 2, int(bx), h - 3)

        # Dibujar sombritas de notas y trenzada Arka/Ira
        curr_tick = 0
        prev_pt = None
        prev_row = None
        is_muted = getattr(self.track, "muted", False)
        base_col = QColor("#9E9E9E") if is_muted else QColor(self.track.color).darker(135)

        for ev in self.track.events:
            if ev.row is None and not ev.is_rest:
                continue
            ticks = max(1, int(round(ev.effective_duration() * 4)))
            x1 = (curr_tick / self.max_project_ticks) * w
            x2 = ((curr_tick + ticks) / self.max_project_ticks) * w
            nw = max(2.5, x2 - x1 - 1.0)

            if ev.row in ("arka", "ira"):
                ny = 5.0 if ev.row == "arka" else (mid_y + 2.0)
                nh = (mid_y - 6.5)
                painter.setPen(Qt.NoPen)
                painter.setBrush(base_col)
                painter.drawRoundedRect(QRectF(x1, ny, nw, nh), 1.5, 1.5)

                curr_pt = QPointF(x1 + nw / 2.0, ny + nh / 2.0)
                if prev_pt is not None and prev_row != ev.row and not ev.phrase_break:
                    painter.setPen(QPen(base_col, 1.1))
                    painter.drawLine(prev_pt, curr_pt)
                prev_pt = curr_pt
                prev_row = ev.row
            else:
                prev_pt = None
                prev_row = None

            curr_tick += ticks

    def mousePressEvent(self, event):
        self.clicked.emit()


class TrackRowWidget(QWidget):
    selected = Signal(int)
    state_changed = Signal()
    delete_requested = Signal(int)
    rename_requested = Signal(int)

    def __init__(self, idx, track, is_active, max_project_ticks, can_delete=False, parent=None):
        super().__init__(parent)
        self.idx = idx
        self.track = track
        self.is_active = is_active
        self.setFixedHeight(36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(6)

        # Boton de seleccion de pista con degradado de color
        prefix = "▶ " if is_active else "   "
        reg = getattr(track, "register_name", "Siku (Malta)")
        self.btn_select = QPushButton(f"{prefix}{track.name} [{reg} | {track.tube_layout}]")
        self.btn_select.setFixedWidth(330)
        self.btn_select.setFixedHeight(30)
        self.btn_select.setFont(QFont("Sans", 10, QFont.Bold if is_active else QFont.Normal))
        border_style = "2px solid #1565C0" if is_active else "1px solid #999"
        self.btn_select.setStyleSheet(
            f"text-align: left; padding-left: 8px;"
            f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {track.color}, stop:1 #FFFFFF);"
            f"border: {border_style}; color: #111; border-radius: 4px;"
        )
        self.btn_select.clicked.connect(lambda: self.selected.emit(self.idx))
        self.btn_select.installEventFilter(self)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        layout.addWidget(self.btn_select)

        # Boton M (Mute)
        self.btn_mute = QPushButton("M")
        self.btn_mute.setToolTip("Silenciar pista (Mute)")
        self.btn_mute.setCheckable(True)
        self.btn_mute.setChecked(getattr(track, "muted", False))
        self.btn_mute.setFixedSize(28, 28)
        self.btn_mute.setFont(QFont("Sans", 9, QFont.Bold))
        self.btn_mute.setStyleSheet("QPushButton:checked { background-color: #EF5350; color: white; border: 1px solid #B71C1C; border-radius: 4px; }")
        self.btn_mute.clicked.connect(self._on_mute)
        layout.addWidget(self.btn_mute)

        # Boton S (Solo)
        self.btn_solo = QPushButton("S")
        self.btn_solo.setToolTip("Escuchar solo esta pista (Solo)")
        self.btn_solo.setCheckable(True)
        self.btn_solo.setChecked(getattr(track, "solo", False))
        self.btn_solo.setFixedSize(28, 28)
        self.btn_solo.setFont(QFont("Sans", 9, QFont.Bold))
        self.btn_solo.setStyleSheet("QPushButton:checked { background-color: #FFCA28; color: #111; border: 1px solid #F57F17; border-radius: 4px; }")
        self.btn_solo.clicked.connect(self._on_solo)
        layout.addWidget(self.btn_solo)

        # Control de Volumen (0-127)
        lbl_v = QLabel("🔊")
        lbl_v.setToolTip("Volumen de pista")
        layout.addWidget(lbl_v)
        self.sld_vol = QSlider(Qt.Horizontal)
        self.sld_vol.setRange(0, 127)
        self.sld_vol.setValue(getattr(track, "volume", 100))
        self.sld_vol.setFixedWidth(65)
        self.sld_vol.setToolTip(f"Volumen: {self.sld_vol.value()}")
        self.sld_vol.valueChanged.connect(self._on_vol)
        layout.addWidget(self.sld_vol)

        # Control de Paneo (0=Izq, 64=Centro, 127=Der)
        lbl_p = QLabel("⇄")
        lbl_p.setToolTip("Paneo (Izquierda / Centro / Derecha)")
        layout.addWidget(lbl_p)
        self.sld_pan = QSlider(Qt.Horizontal)
        self.sld_pan.setRange(0, 127)
        self.sld_pan.setValue(getattr(track, "pan", 64))
        self.sld_pan.setFixedWidth(55)
        self.sld_pan.setToolTip("Paneo (Centro = 64)")
        self.sld_pan.valueChanged.connect(self._on_pan)
        layout.addWidget(self.sld_pan)

        # Miniatura visual de la trenzada Arka / Ira y progreso de compases
        self.minimap = TrackMinimapWidget(track, max_project_ticks)
        self.minimap.clicked.connect(lambda: self.selected.emit(self.idx))
        layout.addWidget(self.minimap, stretch=1)

        if can_delete:
            btn_del = QPushButton("×")
            btn_del.setToolTip("Eliminar esta pista")
            btn_del.setFixedSize(24, 28)
            btn_del.setStyleSheet("color: #B71C1C; font-weight: bold;")
            btn_del.clicked.connect(lambda: self.delete_requested.emit(self.idx))
            layout.addWidget(btn_del)

    def _on_vol(self, val):
        self.track.volume = val
        self.sld_vol.setToolTip(f"Volumen: {val}")
        self.state_changed.emit()

    def _on_pan(self, val):
        self.track.pan = val
        self.state_changed.emit()

    def _on_mute(self, checked):
        self.track.muted = checked
        if checked:
            self.track.solo = False
            self.btn_solo.setChecked(False)
        self.state_changed.emit()

    def _on_solo(self, checked):
        self.track.solo = checked
        if checked:
            self.track.muted = False
            self.btn_mute.setChecked(False)
        self.state_changed.emit()

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        if obj is self.btn_select and event.type() == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
            if self.is_active:
                self.rename_requested.emit(self.idx)
                return True
        return super().eventFilter(obj, event)

    def _show_context_menu(self, pos):
        menu = QMenu(self)
        act_ren = QAction("✏️ Renombrar pista...", self)
        act_ren.triggered.connect(lambda: self.rename_requested.emit(self.idx))
        menu.addAction(act_ren)
        if self.findChildren(QPushButton, "btn_del_track") or len(self.findChildren(QPushButton)) > 3:
            act_del = QAction("🗑️ Quitar pista", self)
            act_del.triggered.connect(lambda: self.delete_requested.emit(self.idx))
            menu.addAction(act_del)
        menu.exec(self.mapToGlobal(pos))
