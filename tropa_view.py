from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QScrollArea, QFrame
)
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QPainterPath
from config import DURATIONS, SIKU_REGISTERS

class TropaLaneCanvas(QWidget):
    seek_requested = Signal(int)
    """Dibuja TAB (Arka/Ira) y Pentagrama completo en una tira horizontal continua por pista."""
    def __init__(self, track, max_ticks, parent=None):
        super().__init__(parent)
        self.track = track
        self.max_ticks = max(64, max_ticks)
        self.px_per_tick = 5.5
        self.play_tick = 0
        self.left_pad = 64
        self.setFixedHeight(200)
        self.update_width()

    def update_width(self):
        self.setFixedWidth(int(self.left_pad + self.max_ticks * self.px_per_tick + 120))

    def set_play_tick(self, tick):
        self.play_tick = tick
        self.update()

    def get_visual_step(self, raw_step):
        clef = SIKU_REGISTERS.get(getattr(self.track, "register_name", "Siku (Malta)"), {"clef": "G"})["clef"]
        return raw_step + 5 if clef == "F8vb" else raw_step

    def step_to_y(self, step):
        bottom_y = 114 + 4 * 10
        return bottom_y - (step - 2) * 5.0

    def draw_beam_group(self, p, group):
        staff_top = 114
        spacing = 10
        if len(group) == 1:
            for sx, ny, stem_end_y, stem_up, dur, _ in group:
                p.setPen(QPen(QColor("#111111"), 1.5))
                p.drawLine(int(sx), int(ny), int(sx), int(stem_end_y))
                dy_f = 6 if stem_up else -6
                p.drawLine(int(sx), int(stem_end_y), int(sx + 6), int(stem_end_y + dy_f))
                if dur <= 0.25:
                    p.drawLine(int(sx), int(stem_end_y + dy_f * 0.8), int(sx + 6), int(stem_end_y + dy_f * 1.8))
            return

        avg_ny = sum(g[1] for g in group) / len(group)
        stem_up = avg_ny > (staff_top + 2 * spacing)
        stems = [(x_c + 4.5 if stem_up else x_c - 4.5, ny, dur) for _, ny, _, _, dur, x_c in group]
        first_sx, first_ny, _ = next(iter(stems))
        last_sx, last_ny, _ = next(reversed(stems))
        dy = max(-10.0, min(10.0, (last_ny - first_ny) * 0.35))
        y1 = (min(s[1] for s in stems) - 24) if stem_up else (max(s[1] for s in stems) + 24)
        y2 = y1 + dy
        total_dx = (last_sx - first_sx) if last_sx != first_sx else 1.0

        p.setPen(QPen(QColor("#111111"), 1.4))
        for sx, ny, _ in stems:
            t = (sx - first_sx) / total_dx
            p.drawLine(int(sx), int(ny), int(sx), int(y1 + t * (y2 - y1)))

        p.setPen(QPen(QColor("#111111"), 3.0))
        p.drawLine(int(first_sx), int(y1), int(last_sx), int(y2))

        off2 = 5.5 if stem_up else -5.5
        for idx_s, (sx, _, dur) in enumerate(stems):
            if dur <= 0.25:
                tc = (sx - first_sx) / total_dx
                byc = y1 + tc * (y2 - y1) + off2
                if idx_s + 1 < len(stems) and stems[idx_s + 1][2] <= 0.25:
                    nsx = stems[idx_s + 1][0]
                    byn = y1 + ((nsx - first_sx) / total_dx) * (y2 - y1) + off2
                    p.drawLine(int(sx), int(byc), int(nsx), int(byn))
                elif idx_s == 0 or stems[idx_s - 1][2] > 0.25:
                    hx = sx + (10 if idx_s == 0 else -10)
                    byh = y1 + ((hx - first_sx) / total_dx) * (y2 - y1) + off2
                    p.drawLine(int(sx), int(byc), int(hx), int(byh))
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            x = event.position().x()
            tick = max(0, int(round((x - self.left_pad - 12) / self.px_per_tick)))
            # Ajustar a pulso de negra o corchea (multiplo de 2 ticks) para precision musical
            tick = (tick // 6) * 6
            self.seek_requested.emit(tick)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#FFFFFF"))

        tab_top, row_h, staff_top, spacing = 12, 34, 114, 10
        tuning = self.track.custom_map
        clef = SIKU_REGISTERS.get(getattr(self.track, "register_name", "Siku (Malta)"), {"clef": "G"})["clef"]

        p.fillRect(QRectF(0, tab_top, w, row_h), QColor("#FFFDE7"))
        p.fillRect(QRectF(0, tab_top + row_h, w, row_h), QColor("#F1F8E9"))
        p.setPen(QPen(QColor("#E0E0E0"), 1))
        p.drawLine(0, tab_top + row_h, w, tab_top + row_h)

        p.setPen(QPen(QColor("#666666"), 1.0))
        for i in range(5):
            p.drawLine(4, staff_top + i * spacing, w, staff_top + i * spacing)

        # Clave y armadura al inicio de la pista
        p.setPen(QColor("#111111"))
        if clef == "F8vb":
            p.setFont(QFont("Noto Music", 28))
            p.drawText(6, staff_top + 32, "𝄢")
            p.setFont(QFont("Sans", 7, QFont.Bold))
            p.drawText(16, staff_top + 48, "8")
        else:
            p.setFont(QFont("Noto Music", 34))
            p.drawText(6, staff_top + 38, "𝄞")
            p.setFont(QFont("Sans", 7, QFont.Bold))
            if clef == "G8va":
                p.drawText(18, staff_top - 2, "8")
            elif clef == "G8vb":
                p.drawText(17, staff_top + 48, "8")

        ks = tuning.get("key_sig")
        b_dy = spacing if clef == "F8vb" else 0
        p.setFont(QFont("DejaVu Sans", 13, QFont.Bold))
        if ks == "1b":
            p.drawText(38, int(staff_top + 25 + b_dy), "♭")
        elif ks == "3b":
            p.drawText(34, int(staff_top + 25 + b_dy), "♭")
            p.drawText(41, int(staff_top + 10 + b_dy), "♭")
            p.drawText(48, int(staff_top + 30 + b_dy), "♭")
        elif ks == "1#":
            p.drawText(38, int(staff_top + 6 + b_dy), "♯")

        # Barras de compas y metricas
        ts_map = getattr(self.track, "time_sigs", {1: (4, 4)})
        tick, bar = 0, 1
        bar_bounds = []
        while tick <= self.max_ticks:
            active_ts = (4, 4)
            for b_k in sorted(ts_map.keys()):
                if b_k <= bar:
                    active_ts = ts_map[b_k]
            num, den = active_ts
            bar_ticks = max(1, int(round(num * 12 * (4.0 / den))))
            bx = self.left_pad + tick * self.px_per_tick
            bar_bounds.append((tick, tick + bar_ticks))

            p.setPen(QPen(QColor("#888888"), 1.2))
            p.drawLine(int(bx), tab_top, int(bx), tab_top + 2 * row_h)
            p.drawLine(int(bx), staff_top, int(bx), staff_top + 4 * spacing)

            p.setPen(QColor("#D32F2F"))
            p.setFont(QFont("Sans", 8, QFont.Bold))
            p.drawText(int(bx + 3), staff_top - 4, str(bar))

            if bar in ts_map:
                p.setPen(QColor("#111111"))
                p.setFont(QFont("Serif", 13, QFont.Bold))
                p.drawText(int(bx + 4), staff_top + 18, str(num))
                p.drawText(int(bx + 4), staff_top + 36, str(den))

            tick += bar_ticks
            bar += 1

        # Notas, diagonales limpias entre filas y grupos de corcheas/semicorcheas
        curr_t = 0
        prev_ev, prev_xc = None, None
        beam_group = []

        for idx, ev in enumerate(self.track.events):
            if ev.row is None and not ev.is_rest:
                continue
            ticks = max(1, int(round(ev.effective_duration() * 12)))
            ts_shift = 16.0 if any(self.left_pad + curr_t * self.px_per_tick == self.left_pad + b0 * self.px_per_tick and (b0 // 48 + 1) in ts_map and b0 > 0 for b0, _ in bar_bounds) else 0.0
            x1 = self.left_pad + curr_t * self.px_per_tick + 12 + ts_shift
            xc = x1 + 12.0

            if ev.is_rest:
                if beam_group:
                    self.draw_beam_group(p, beam_group)
                    beam_group = []
                rest_sym = next((r for _, dv, _, r in DURATIONS if abs(dv - ev.duration) < 0.01), "𝄽")
                dot_s = "." if ev.dotted else ""
                p.setPen(QColor("#444444"))
                p.setFont(QFont("Noto Music", 14))
                p.drawText(QRectF(x1, tab_top, 26, row_h * 2), Qt.AlignCenter, f"{rest_sym}{dot_s}")
                p.setFont(QFont("Noto Music", 19))
                p.drawText(QRectF(x1, staff_top, 26, 4 * spacing), Qt.AlignCenter, f"{rest_sym}{dot_s}")
                prev_xc = None
            elif ev.row in tuning and ev.tube in tuning[ev.row]:
                _, _, raw_step = tuning[ev.row][ev.tube]
                step = self.get_visual_step(raw_step)
                ytab = tab_top if ev.row == "arka" else (tab_top + row_h)
                is_tie_cont = (prev_ev is not None and getattr(prev_ev, "tied", False) and prev_ev.row == ev.row and prev_ev.tube == ev.tube)

                # Diagonales limpias desde borde inferior de Arka hasta borde superior de Ira (sin pisar numeros)
                if prev_xc is not None and prev_ev and prev_ev.row in ("arka", "ira") and prev_ev.row != ev.row and not prev_ev.phrase_break and not getattr(prev_ev, "tied", False):
                    y_d1 = tab_top + (row_h * 0.74 if prev_ev.row == "arka" else row_h * 1.26)
                    y_d2 = tab_top + (row_h * 0.74 if ev.row == "arka" else row_h * 1.26)
                    p.setPen(QPen(QColor("#111111"), 1.4))
                    p.drawLine(QPointF(prev_xc, y_d1), QPointF(xc, y_d2))

                if not is_tie_cont:
                    p.setPen(QColor("#111111"))
                    p.setFont(QFont("Sans", 11, QFont.Bold))
                    gl = "↗" if getattr(ev, "glissando", False) else ""
                    dot = "." if ev.dotted else ""
                    ext = "..." if (ev.duration >= 2.0 or getattr(ev, "tied", False)) else ""
                    p.drawText(QRectF(x1, ytab, 26, row_h), Qt.AlignCenter, f"{gl}{ev.tube}{dot}{ext}")

                if ev.phrase_break:
                    p.setPen(QColor("#D32F2F"))
                    p.setFont(QFont("Sans", 12, QFont.Bold))
                    p.drawText(int(xc + 8), tab_top + 14, "’")

                ny = self.step_to_y(step)
                if getattr(ev, "glissando", False):
                    p.setPen(QPen(QColor("#D32F2F"), 1.4))
                    p.drawLine(int(xc - 13), int(ny + 11), int(xc - 5), int(ny + 2))
                p.setPen(QPen(QColor("#111111"), 1.4))
                p.setBrush(QColor("#FFFFFF") if ev.duration >= 2.0 else QColor("#111111"))
                p.drawEllipse(QPointF(xc, ny), 4.6, 3.6)

                if ev.dotted:
                    p.setBrush(QColor("#111111"))
                    p.drawEllipse(QPointF(xc + 8, ny - 1.5), 1.8, 1.8)
                if step <= 0:
                    p.drawLine(int(xc - 8), int(self.step_to_y(0)), int(xc + 8), int(self.step_to_y(0)))
                if step >= 12:
                    p.drawLine(int(xc - 8), int(self.step_to_y(12)), int(xc + 8), int(self.step_to_y(12)))

                if ev.duration <= 0.5:
                    stem_up = step < 6
                    sx = xc + 4.5 if stem_up else xc - 4.5
                    s_end = ny - 24 if stem_up else ny + 24
                    beam_group.append((sx, ny, s_end, stem_up, ev.duration, xc))
                    bar_end = any((curr_t + ticks) == b_end for _, b_end in bar_bounds)
                    max_bg = 3 if getattr(ev, "triplet", False) else 4
                    if ev.phrase_break or len(beam_group) >= max_bg or bar_end:
                        self.draw_beam_group(p, beam_group)
                        beam_group = []
                else:
                    if beam_group:
                        self.draw_beam_group(p, beam_group)
                        beam_group = []
                    if ev.duration < 4.0:
                        sx = int(xc - 4.5) if step >= 6 else int(xc + 4.5)
                        sy2 = int(ny + 24) if step >= 6 else int(ny - 24)
                        p.drawLine(sx, int(ny), sx, sy2)

                if getattr(ev, "tied", False):
                    nx_xc = self.left_pad + (curr_t + ticks) * self.px_per_tick + 24
                    is_high = ny <= (staff_top + 2 * spacing)
                    dy_t = -1.0 if is_high else 1.0
                    path = QPainterPath(QPointF(xc + 3, ny + dy_t * 5))
                    path.quadTo(QPointF((xc + nx_xc) / 2.0, ny + dy_t * 16), QPointF(nx_xc - 3, ny + dy_t * 5))
                    p.setBrush(Qt.NoBrush)
                    p.drawPath(path)

                prev_xc = xc

            prev_ev = ev
            curr_t += ticks

        if beam_group:
            self.draw_beam_group(p, beam_group)

        px_head = self.left_pad + self.play_tick * self.px_per_tick + 12
        p.setPen(QPen(QColor("#D32F2F"), 2.2))
        p.drawLine(int(px_head), 0, int(px_head), h)


class TropaViewWidget(QWidget):
    mix_changed = Signal()
    seek_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lanes = []
        root = QHBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(0)

        self.headers_scroll = QScrollArea()
        self.headers_scroll.setFixedWidth(215)
        self.headers_scroll.setFrameShape(QFrame.NoFrame)
        self.headers_scroll.setWidgetResizable(False)
        self.headers_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.headers_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.headers_container = QWidget()
        self.headers_col = QVBoxLayout(self.headers_container)
        self.headers_col.setSpacing(6)
        self.headers_col.setContentsMargins(0, 0, 0, 0)
        self.headers_col.setAlignment(Qt.AlignTop)
        self.headers_scroll.setWidget(self.headers_container)
        root.addWidget(self.headers_scroll)

        self.lanes_scroll = QScrollArea()
        self.lanes_scroll.setFrameShape(QFrame.NoFrame)
        self.lanes_scroll.setWidgetResizable(False)
        self.lanes_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.lanes_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.lanes_container = QWidget()
        self.lanes_col = QVBoxLayout(self.lanes_container)
        self.lanes_col.setSpacing(6)
        self.lanes_col.setContentsMargins(0, 0, 0, 0)
        self.lanes_col.setAlignment(Qt.AlignTop)
        self.lanes_scroll.setWidget(self.lanes_container)
        root.addWidget(self.lanes_scroll, stretch=1)

        self.lanes_scroll.verticalScrollBar().valueChanged.connect(self.headers_scroll.verticalScrollBar().setValue)
        self.headers_scroll.verticalScrollBar().valueChanged.connect(self.lanes_scroll.verticalScrollBar().setValue)

    def _make_header(self, idx, tr):
        hdr = QFrame()
        hdr.setFrameShape(QFrame.NoFrame)
        hdr.setFixedSize(215, 200)
        hdr.setStyleSheet(
            f"QFrame {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {tr.color}, stop:1 #ECEFF1); border-right: 2px solid #90A4AE; border-bottom: 1px solid #CFD8DC; color: #111111; }}"
            f"QLabel {{ background: transparent; color: #111111; border: none; }}"
            f"QPushButton {{ background-color: #FFFFFF; color: #111111; border: 1px solid #666; border-radius: 3px; }}"
        )
        hl = QVBoxLayout(hdr)
        hl.setContentsMargins(8, 8, 8, 8)
        hl.setSpacing(5)
        lbl_name = QLabel(f"{idx + 1}. {tr.name}")
        lbl_name.setFont(QFont("Sans", 11, QFont.Bold))
        lbl_reg = QLabel(f"{getattr(tr, 'register_name', 'Siku (Malta)')} [{tr.tube_layout}]")
        lbl_reg.setFont(QFont("Sans", 8, QFont.Bold))
        hl.addWidget(lbl_name)
        hl.addWidget(lbl_reg)
        ms_row = QHBoxLayout()
        btn_m = QPushButton("M"); btn_m.setCheckable(True); btn_m.setChecked(getattr(tr, "muted", False)); btn_m.setFixedSize(30, 26)
        btn_m.setStyleSheet("QPushButton:checked { background-color: #EF5350; color: white; font-weight: bold; }")
        btn_s = QPushButton("S"); btn_s.setCheckable(True); btn_s.setChecked(getattr(tr, "solo", False)); btn_s.setFixedSize(30, 26)
        btn_s.setStyleSheet("QPushButton:checked { background-color: #FFCA28; color: #111111; font-weight: bold; }")
        btn_m.clicked.connect(lambda chk, t=tr, bs=btn_s: (setattr(t, "muted", chk), setattr(t, "solo", False if chk else t.solo), bs.setChecked(t.solo), self.mix_changed.emit()))
        btn_s.clicked.connect(lambda chk, t=tr, bm=btn_m: (setattr(t, "solo", chk), setattr(t, "muted", False if chk else t.muted), bm.setChecked(t.muted), self.mix_changed.emit()))
        ms_row.addWidget(btn_m); ms_row.addWidget(btn_s); ms_row.addStretch(); hl.addLayout(ms_row)
        v_row = QHBoxLayout(); v_row.addWidget(QLabel("Vol:")); sv = QSlider(Qt.Horizontal); sv.setRange(0, 127); sv.setValue(getattr(tr, "volume", 100))
        sv.valueChanged.connect(lambda val, t=tr: (setattr(t, "volume", val), self.mix_changed.emit())); v_row.addWidget(sv); hl.addLayout(v_row)
        p_row = QHBoxLayout(); p_row.addWidget(QLabel("Pan:")); sp = QSlider(Qt.Horizontal); sp.setRange(0, 127); sp.setValue(getattr(tr, "pan", 64))
        sp.valueChanged.connect(lambda val, t=tr: (setattr(t, "pan", val), self.mix_changed.emit())); p_row.addWidget(sp); hl.addLayout(p_row)
        hl.addStretch()
        return hdr

    def rebuild(self, tracks):
        self.lanes = []
        for lay in (self.headers_col, self.lanes_col):
            while lay.count():
                it = lay.takeAt(0)
                if it.widget():
                    it.widget().deleteLater()

        max_ticks = 192
        for t in tracks:
            tt = sum(max(1, int(round(e.effective_duration() * 12))) for e in t.events if e.row is not None or e.is_rest)
            max_ticks = max(max_ticks, tt + 48)

        lane_w = 1000
        for idx, tr in enumerate(tracks):
            self.headers_col.addWidget(self._make_header(idx, tr))
            lane_canvas = TropaLaneCanvas(tr, max_ticks)
            lane_canvas.seek_requested.connect(self._on_lane_seek)
            lane_w = lane_canvas.width()
            self.lanes_col.addWidget(lane_canvas)
            self.lanes.append(lane_canvas)

        total_h = len(tracks) * 200 + max(0, len(tracks) - 1) * 6
        sb_h = self.lanes_scroll.horizontalScrollBar().sizeHint().height()
        self.headers_col.setContentsMargins(0, 0, 0, sb_h)
        self.headers_container.setFixedSize(215, total_h + sb_h)
        self.lanes_container.setFixedSize(lane_w, total_h)

    def _on_lane_seek(self, tick):
        for canvas in self.lanes:
            canvas.set_play_tick(tick)
        self.seek_requested.emit(tick)

    def update_playhead(self, tick):
        for canvas in self.lanes:
            canvas.set_play_tick(tick)
        if self.lanes:
            px = int(self.lanes[0].left_pad + tick * self.lanes[0].px_per_tick + 12)
            vp_w = self.lanes_scroll.viewport().width()
            hb = self.lanes_scroll.horizontalScrollBar()
            if px < hb.value() + 40 or px > hb.value() + vp_w - 160:
                hb.setValue(max(0, px - 160))
