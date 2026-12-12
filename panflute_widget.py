from PySide6.QtWidgets import QWidget, QMenu
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QLinearGradient
from config import CHROMATIC_NOTES, SIKU_REGISTERS

REGISTER_PROFILES = {
    "Chili (Chuli)": {"scale": 0.56, "tube_w": 24, "double_bar": False, "ratio_min": 0.44},
    "Siku (Malta)":  {"scale": 0.70, "tube_w": 26, "double_bar": False, "ratio_min": 0.34},
    "Zanka (Basto)": {"scale": 0.85, "tube_w": 28, "double_bar": False, "ratio_min": 0.28},
    "Toyo":          {"scale": 1.00, "tube_w": 30, "double_bar": True,  "ratio_min": 0.22},
}

class PanFluteWidget(QWidget):
    tube_retuned = Signal()

    def __init__(self, track, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(290)
        self.track = track
        self.active_row = None
        self.active_tube = None
        self.tube_rects = []

    def set_track(self, track):
        self.track = track
        self.update()

    def get_register_profile(self):
        reg = getattr(self.track, "register_name", "Siku (Malta)")
        return REGISTER_PROFILES.get(reg, REGISTER_PROFILES["Siku (Malta)"])

    def _draw_bamboo_tube(self, painter, rect, is_active, is_overridden, is_back_row=False):
        grad = QLinearGradient(rect.left(), 0, rect.right(), 0)
        if is_active:
            grad.setColorAt(0.0, QColor("#E65100"))
            grad.setColorAt(0.35, QColor("#FFB74D"))
            grad.setColorAt(0.7, QColor("#FF9800"))
            grad.setColorAt(1.0, QColor("#BF360C"))
        elif is_overridden:
            grad.setColorAt(0.0, QColor("#8D6E63"))
            grad.setColorAt(0.35, QColor("#D7CCC8"))
            grad.setColorAt(0.7, QColor("#BCAAA4"))
            grad.setColorAt(1.0, QColor("#5D4037"))
        elif is_back_row:
            grad.setColorAt(0.0, QColor("#9E7B2F"))
            grad.setColorAt(0.35, QColor("#D8B86A"))
            grad.setColorAt(0.7, QColor("#C49E48"))
            grad.setColorAt(1.0, QColor("#7D5E1E"))
        else:
            grad.setColorAt(0.0, QColor("#B38B39"))
            grad.setColorAt(0.35, QColor("#F3D88C"))
            grad.setColorAt(0.7, QColor("#DCBA62"))
            grad.setColorAt(1.0, QColor("#8E6B23"))

        painter.setBrush(grad)
        painter.setPen(QPen(QColor("#D32F2F") if is_overridden else QColor("#4E342E"), 1.6 if is_overridden else 1.1))
        painter.drawRoundedRect(rect, 3.5, 3.5)

        # Boca superior de la caña (borde oscuro)
        painter.setBrush(QColor("#3E2723"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRectF(rect.left() + 2, rect.top() + 1, rect.width() - 4, 4.5))
    def _draw_wooden_bar(self, painter, x1, x2, y, bar_h=12, num_tubes=7):
        bar_rect = QRectF(x1 - 7, y, (x2 - x1) + 14, bar_h)
        grad = QLinearGradient(0, y, 0, y + bar_h)
        grad.setColorAt(0.0, QColor("#E6C87E"))
        grad.setColorAt(0.5, QColor("#C8A252"))
        grad.setColorAt(1.0, QColor("#8C6924"))
        painter.setBrush(grad)
        painter.setPen(QPen(QColor("#3E2723"), 1.2))
        painter.drawRoundedRect(bar_rect, 3, 3)

        # Hilo negro en zig-zag (X) caracteristico de tus fotos
        painter.setPen(QPen(QColor("#1A1A1A"), 1.5))
        step_w = (x2 - x1) / max(1, num_tubes)
        for i in range(num_tubes):
            sx1 = x1 + i * step_w + 2
            sx2 = x1 + (i + 1) * step_w - 2
            painter.drawLine(QPointF(sx1, y + 1), QPointF(sx2, y + bar_h - 1))
            painter.drawLine(QPointF(sx1, y + bar_h - 1), QPointF(sx2, y + 1))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#F5F5F5"))
        self.tube_rects = []

        w = self.width()
        h = self.height()
        prof = self.get_register_profile()
        reg_name = getattr(self.track, "register_name", "Siku (Malta)")

        # Título superior del instrumento seleccionado
        painter.setPen(QColor("#263238"))
        painter.setFont(QFont("Sans", 10, QFont.Bold))
        painter.drawText(QRectF(0, 6, w, 20), Qt.AlignCenter, f"{reg_name}  ({self.track.tube_layout})")

        num_arka = 8 if self.track.tube_layout == "8+7" else 7
        num_ira = num_arka - 1

        max_avail_h = max(180, h - 55)
        total_h = max_avail_h * prof["scale"]
        tw = min(prof["tube_w"], (w - 40) / max(1, num_arka))
        gap = 1.5

        total_w = num_arka * (tw + gap)
        start_x = (w - total_w) / 2.0
        top_y_arka = 32 + (max_avail_h - total_h) * 0.35

        tuning = self.track.custom_map
        ratio_min = prof["ratio_min"]

        # 1. Dibujar fila trasera ARKA (mas alta en embocadura, tubos de izquierda a derecha: corto -> largo)
        arka_rects = []
        for idx in range(num_arka):
            # En tus fotos el tubo 1 (agudo/corto) esta a la izquierda y el tubo N (grave/largo) a la derecha
            tube_num = idx + 1
            frac = idx / max(1, num_arka - 1)
            t_len = total_h * (ratio_min + (1.0 - ratio_min) * (frac ** 1.15))
            tx = start_x + idx * (tw + gap)
            rect = QRectF(tx, top_y_arka, tw, t_len)
            is_act = (self.active_row == "arka" and self.active_tube == tube_num)
            is_ov = tube_num in self.track.overrides["arka"]
            self._draw_bamboo_tube(painter, rect, is_act, is_ov, is_back_row=True)
            arka_rects.append((tube_num, rect))
            self.tube_rects.append(("arka", tube_num, rect))

        # 2. Dibujar fila delantera IRA (embocadura ligeramente mas baja, desplazada medio tubo)
        top_y_ira = top_y_arka + 32
        ira_total_h = total_h * 0.90
        ira_start_x = start_x + (tw + gap) * 0.45
        ira_rects = []
        for idx in range(num_ira):
            tube_num = idx + 1
            frac = idx / max(1, num_ira - 1)
            t_len = ira_total_h * (ratio_min + (1.0 - ratio_min) * (frac ** 1.15))
            tx = ira_start_x + idx * (tw + gap)
            rect = QRectF(tx, top_y_ira, tw, t_len)
            is_act = (self.active_row == "ira" and self.active_tube == tube_num)
            is_ov = tube_num in self.track.overrides["ira"]
            self._draw_bamboo_tube(painter, rect, is_act, is_ov, is_back_row=False)
            ira_rects.append((tube_num, rect))
            self.tube_rects.append(("ira", tube_num, rect))

        # 3. Dibujar regleta(s) sujetadora(s) mas altas (15px) con trenzado en zig-zag
        bar_y1 = top_y_ira + 42
        self._draw_wooden_bar(painter, ira_start_x, ira_start_x + num_ira * (tw + gap) - gap, bar_y1, 15, num_ira)

        if prof["double_bar"] and num_ira >= 4:
            # Segunda regleta inferior para el Toyo: abarca solo los tubos largos que realmente llegan hasta bar_y2
            bar_y2 = top_y_ira + ira_total_h * 0.55
            valid_indices = [i for i, (_, r) in enumerate(ira_rects) if r.bottom() >= bar_y2 + 22]
            if len(valid_indices) >= 2:
                first_i = next(iter(valid_indices))
                last_i = next(reversed(valid_indices))
                sub_x1 = ira_rects[first_i][1].left()
                sub_x2 = ira_rects[last_i][1].right()
                self._draw_wooden_bar(painter, sub_x1, sub_x2, bar_y2, 15, len(valid_indices))

        # 4. Dibujar numeros y notas limpios y legibles en cada tubo (evitando la regleta)
        for tube_num, rect in arka_rects:
            note_name = tuning["arka"].get(tube_num, ("?", 0, 0))[0]
            painter.setPen(QColor("#111111"))
            painter.setFont(QFont("Sans", 8, QFont.Bold))
            painter.drawText(QRectF(rect.left(), rect.top() + 6, rect.width(), 13), Qt.AlignCenter, str(tube_num))
            painter.setFont(QFont("Sans", 6, QFont.Bold))
            painter.drawText(QRectF(rect.left(), rect.top() + 18, rect.width(), 12), Qt.AlignCenter, note_name)

        for tube_num, rect in ira_rects:
            note_name = tuning["ira"].get(tube_num, ("?", 0, 0))[0]
            painter.setPen(QColor("#111111"))
            painter.setFont(QFont("Sans", 8, QFont.Bold))
            painter.drawText(QRectF(rect.left(), rect.top() + 6, rect.width(), 12), Qt.AlignCenter, str(tube_num))
            painter.setFont(QFont("Sans", 7, QFont.Bold))
            painter.drawText(QRectF(rect.left(), rect.top() + 18, rect.width(), 12), Qt.AlignCenter, note_name)

    def mousePressEvent(self, event):
        pos = event.position()
        # Buscar primero en la fila delantera (Ira) y luego en la trasera (Arka)
        for row, tube, rect in reversed(self.tube_rects):
            if rect.contains(pos):
                self.open_retune_menu(row, tube, event.globalPosition().toPoint())
                return

    def open_retune_menu(self, row, tube, global_pos):
        menu = QMenu(self)
        title = menu.addAction(f"Afinar {row.upper()} tubo {tube}:")
        title.setEnabled(False)
        menu.addSeparator()

        for note_tuple in CHROMATIC_NOTES:
            act = menu.addAction(note_tuple[0])
            act.triggered.connect(lambda checked, nt=note_tuple: self.apply_retune(row, tube, nt))

        menu.exec(global_pos)

    def apply_retune(self, row, tube, note_tuple):
        self.track.set_tube_note(row, tube, note_tuple)
        self.tube_retuned.emit()
        self.update()
