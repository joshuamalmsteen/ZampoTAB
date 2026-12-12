from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QLinearGradient
from config import TUNINGS, DURATIONS, NoteEvent


class ScoreCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(950, 420)
        self.setFocusPolicy(Qt.StrongFocus)

        self.tuning_name = "Zampoña (Fa Mayor / Re Menor)"
        self.current_duration_idx = 2
        self.cursor_col = 0
        self.cursor_row = "arka"

        self.events = [NoteEvent() for _ in range(16)]
        self.events[0] = NoteEvent("arka", 1, 1.0)
        self.events[1] = NoteEvent("ira", 1, 0.5)
        self.events[2] = NoteEvent("arka", 2, 0.5)
        self.events[3] = NoteEvent("ira", 2, 0.5)
        self.events[4] = NoteEvent("arka", 3, 0.5, phrase_break=True)
        self.events[5] = NoteEvent("arka", 3, 0.5)
        self.events[6] = NoteEvent("arka", 2, 0.5)
        self.events[7] = NoteEvent("ira", 2, 0.5)
        self.events[8] = NoteEvent("arka", 3, 0.5)

        self.left_margin = 130
        self.col_width = 48
        self.tab_top = 20
        self.row_height = 42
        self.staff_top = 185
        self.line_spacing = 12

    def get_tuning(self):
        return TUNINGS.get(self.tuning_name)

    def get_current_duration_val(self):
        item = DURATIONS[self.current_duration_idx]
        return item[1]

    def set_tuning(self, name):
        if name in TUNINGS:
            self.tuning_name = name
            self.update()

    def set_duration_idx(self, idx):
        self.current_duration_idx = max(0, min(len(DURATIONS) - 1, idx))
        ev = self.events[self.cursor_col]
        if ev.row is not None:
            ev.duration = self.get_current_duration_val()
        self.update()

    def change_duration(self, delta):
        self.set_duration_idx(self.current_duration_idx + delta)

    def step_to_y(self, step):
        bottom_line_y = self.staff_top + 4 * self.line_spacing
        return bottom_line_y - (step - 2) * (self.line_spacing / 2.0)

    def y_to_step(self, y):
        bottom_line_y = self.staff_top + 4 * self.line_spacing
        return round(2 + (bottom_line_y - y) / (self.line_spacing / 2.0))
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#FFFFFF"))
        width = max(self.width(), self.left_margin + len(self.events) * self.col_width + 60)

        arka_grad = QLinearGradient(0, self.tab_top, width, self.tab_top)
        arka_grad.setColorAt(0.0, QColor("#FFF59D"))
        arka_grad.setColorAt(0.7, QColor("#FFFDE7"))
        arka_grad.setColorAt(1.0, QColor("#C8E6C9"))
        painter.fillRect(QRectF(10, self.tab_top, width - 20, self.row_height), arka_grad)

        ira_grad = QLinearGradient(0, self.tab_top + self.row_height, width, self.tab_top + self.row_height)
        ira_grad.setColorAt(0.0, QColor("#C5E1A5"))
        ira_grad.setColorAt(0.7, QColor("#F1F8E9"))
        ira_grad.setColorAt(1.0, QColor("#FFF9C4"))
        painter.fillRect(QRectF(10, self.tab_top + self.row_height, width - 20, self.row_height), ira_grad)

        painter.setPen(QColor("#212121"))
        painter.setFont(QFont("Sans", 13, QFont.Bold))
        painter.drawText(QRectF(20, self.tab_top, 70, self.row_height), Qt.AlignVCenter, "Arka")
        painter.drawText(QRectF(20, self.tab_top + self.row_height, 70, self.row_height), Qt.AlignVCenter, "Ira")

        painter.setPen(QPen(QColor("#757575"), 1.2))
        for i in range(5):
            y = self.staff_top + i * self.line_spacing
            painter.drawLine(20, y, width - 20, y)

        painter.setPen(QColor("#111111"))
        painter.setFont(QFont("DejaVu Sans", 42))
        painter.drawText(22, self.staff_top + 46, "𝄞")

        tuning = self.get_tuning()
        painter.setFont(QFont("DejaVu Sans", 16, QFont.Bold))
        if tuning.get("key_sig") == "1b":
            painter.drawText(64, self.staff_top + 2 * self.line_spacing + 6, "♭")
        elif tuning.get("key_sig") == "1#":
            painter.drawText(64, self.staff_top + 6, "♯")

        painter.setFont(QFont("Serif", 16, QFont.Bold))
        painter.drawText(86, self.staff_top + 22, "4")
        painter.drawText(86, self.staff_top + 44, "4")

        cx = self.left_margin + self.cursor_col * self.col_width
        cy = self.tab_top if self.cursor_row == "arka" else self.tab_top + self.row_height
        painter.setPen(QPen(QColor("#1976D2"), 2))
        painter.setBrush(QColor(25, 118, 210, 35))
        painter.drawRoundedRect(QRectF(cx + 4, cy + 4, self.col_width - 8, self.row_height - 8), 4, 4)

        painter.setPen(QPen(QColor("#2E3B32"), 1.6))
        for i in range(len(self.events) - 1):
            ev1 = self.events[i]
            ev2 = self.events[i + 1]
            if ev1.row and ev2.row and not ev1.phrase_break and ev1.row != ev2.row:
                x1 = self.left_margin + i * self.col_width + self.col_width / 2
                x2 = self.left_margin + (i + 1) * self.col_width + self.col_width / 2
                y1 = self.tab_top + (self.row_height * 0.72 if ev1.row == "arka" else self.row_height * 1.28)
                y2 = self.tab_top + (self.row_height * 0.72 if ev2.row == "arka" else self.row_height * 1.28)
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        beat_acc = 0.0
        bar_num = 1
        for i, ev in enumerate(self.events):
            x_center = self.left_margin + i * self.col_width + self.col_width / 2
            if beat_acc >= 4.0:
                bar_x = self.left_margin + i * self.col_width
                painter.setPen(QPen(QColor("#424242"), 1.5))
                painter.drawLine(bar_x, self.staff_top, bar_x, self.staff_top + 4 * self.line_spacing)
                bar_num += 1
                painter.setPen(QColor("#D32F2F"))
                painter.setFont(QFont("Sans", 9, QFont.Bold))
                painter.drawText(bar_x + 3, self.staff_top - 6, str(bar_num))
                beat_acc = 0.0

            row_map = tuning.get(ev.row, {}) if ev.row else {}
            if ev.row and ev.tube in row_map:
                note_tuple = row_map.get(ev.tube)
                step = note_tuple[2]
                y_tab = self.tab_top if ev.row == "arka" else self.tab_top + self.row_height
                painter.setPen(QColor("#1B1B1B"))
                painter.setFont(QFont("Sans", 13, QFont.Bold))
                label = f"{ev.tube}..." if ev.duration >= 2.0 else str(ev.tube)
                painter.drawText(
                    QRectF(self.left_margin + i * self.col_width, y_tab, self.col_width, self.row_height),
                    Qt.AlignCenter, label
                )
                if ev.phrase_break:
                    painter.setPen(QColor("#D32F2F"))
                    painter.setFont(QFont("Sans", 14, QFont.Bold))
                    painter.drawText(int(x_center + 10), self.tab_top + 16, "’")

                ny = self.step_to_y(step)
                painter.setPen(QPen(QColor("#111111"), 1.6))
                painter.setBrush(QColor("#FFFFFF") if ev.duration >= 2.0 else QColor("#111111"))
                painter.drawEllipse(QPointF(x_center, ny), 5.5, 4.2)

                if step <= 0:
                    y_do4 = self.step_to_y(0)
                    painter.drawLine(int(x_center - 9), int(y_do4), int(x_center + 9), int(y_do4))
                if step >= 12:
                    y_la5 = self.step_to_y(12)
                    painter.drawLine(int(x_center - 9), int(y_la5), int(x_center + 9), int(y_la5))

                if ev.duration < 4.0:
                    if step >= 6:
                        painter.drawLine(int(x_center - 5), int(ny), int(x_center - 5), int(ny + 28))
                        if ev.duration <= 0.5:
                            painter.drawLine(int(x_center - 5), int(ny + 28), int(x_center + 2), int(ny + 22))
                    else:
                        painter.drawLine(int(x_center + 5), int(ny), int(x_center + 5), int(ny - 28))
                        if ev.duration <= 0.5:
                            painter.drawLine(int(x_center + 5), int(ny - 28), int(x_center + 12), int(ny - 22))
                beat_acc += ev.duration
            else:
                beat_acc += 1.0
    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Right:
            self.cursor_col += 1
            if self.cursor_col >= len(self.events):
                self.events.append(NoteEvent())
            self.update()
        elif key == Qt.Key_Left:
            self.cursor_col = max(0, self.cursor_col - 1)
            self.update()
        elif key in (Qt.Key_Up, Qt.Key_Down):
            self.cursor_row = "arka" if self.cursor_row == "ira" else "ira"
            self.update()
        elif Qt.Key_1 <= key <= Qt.Key_8:
            tube_num = key - Qt.Key_0
            tuning = self.get_tuning()
            row_map = tuning.get(self.cursor_row, {})
            if tube_num in row_map:
                dur = self.get_current_duration_val()
                self.events[self.cursor_col] = NoteEvent(self.cursor_row, tube_num, dur)
                self.cursor_col += 1
                if self.cursor_col >= len(self.events):
                    self.events.append(NoteEvent())
                self.update()
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.events[self.cursor_col] = NoteEvent()
            self.update()
        elif key in (Qt.Key_Space, Qt.Key_Comma):
            target = self.cursor_col if self.events[self.cursor_col].row else max(0, self.cursor_col - 1)
            if self.events[target].row:
                self.events[target].phrase_break = not self.events[target].phrase_break
            self.update()
        elif event.text() == "+":
            self.change_duration(1)
        elif event.text() == "-":
            self.change_duration(-1)

    def mousePressEvent(self, event):
        self.setFocus()
        x = event.position().x()
        y = event.position().y()

        col = int((x - self.left_margin) // self.col_width)
        if col < 0:
            return
        while col >= len(self.events):
            self.events.append(NoteEvent())
        self.cursor_col = col

        if self.tab_top <= y < self.tab_top + self.row_height:
            self.cursor_row = "arka"
            self.update()
        elif self.tab_top + self.row_height <= y < self.tab_top + 2 * self.row_height:
            self.cursor_row = "ira"
            self.update()
        elif self.staff_top - 25 <= y <= self.staff_top + 4 * self.line_spacing + 25:
            clicked_step = self.y_to_step(y)
            tuning = self.get_tuning()
            dur = self.get_current_duration_val()
            for row_name in ("arka", "ira"):
                row_map = tuning.get(row_name, {})
                for tube_num, note_tuple in row_map.items():
                    if note_tuple[2] == clicked_step:
                        self.cursor_row = row_name
                        self.events[col] = NoteEvent(row_name, tube_num, dur)
                        self.update()
                        return

