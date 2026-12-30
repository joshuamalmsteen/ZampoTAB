
def split_selected_event(self):
    col = self.cursor_col
    events = self.track.events
    if not (0 <= col < len(events)):
        return
    ev = events[col]
    if ev.row is None and not ev.is_rest:
        return
    if ev.duration <= 0.125:
        return
    import copy
    half_dur = ev.duration / 2.0
    ev.duration = half_dur
    ev2 = copy.deepcopy(ev)
    ev2.duration = half_dur
    ev2.tied = False
    ev2.glissando = False
    events.insert(col + 1, ev2)
    self.cursor_col = col + 1
    self.sync_cursor_state()
    self.score_modified.emit()
    self.update()


import copy
from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QLinearGradient, QPainterPath
from config import DURATIONS, SIKU_REGISTERS, NoteEvent, Track

class ScoreCanvas(QWidget):
    cursor_changed = Signal(int, bool, bool)
    note_triggered = Signal(int, str, int)
    score_modified = Signal()

    def __init__(self, track=None, parent=None):
        super().__init__(parent)
        self.setMinimumSize(600, 420)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.dragging_col = None

        self.track = track if track else Track("Pista 1")
        self.normalize_magnetic()
        self.current_duration_idx = 2
        self.current_dotted = False
        self.rest_mode = False
        self.cursor_col = 0
        self.cursor_row = "arka"

        self.left_margin = 125
        self.min_col_width = 62
        self.tab_top = 20
        self.row_height = 42
        self.staff_top = 155
        self.line_spacing = 12
        self.event_rects = {}
        self.ghost_rects = []
        self.measure_boxes = []
        self.measure_boxes = []  # Áreas clicables al final para seguir escribiendo

    def normalize_magnetic(self):
        """Garantiza que no haya huecos vacíos entre notas y deja 1 sola celda libre al final."""
        valid = [ev for ev in self.track.events if (ev.row is not None or ev.is_rest)]
        valid.append(NoteEvent())
        self.track.events = valid

    def get_system_height(self, include_staff=True):
        return 255 if include_staff else 135

    def build_measures(self):
        measures = []
        curr_m = []
        acc = 0.0
        for idx, ev in enumerate(self.track.events):
            is_filled = (ev.row is not None or ev.is_rest)
            dur = ev.effective_duration() if is_filled else 0.0
            if is_filled and (acc + dur > 4.001) and curr_m:
                measures.append((curr_m, acc))
                curr_m = []
                acc = 0.0
            curr_m.append((idx, ev, dur))
            acc += dur
            if acc >= 3.999:
                measures.append((curr_m, acc))
                curr_m = []
                acc = 0.0
        # Si el último compás se cerró exacto en 4.0, curr_m está vacío y aún falta colocar la celda final
        if curr_m:
            measures.append((curr_m, acc))
        return measures
    def get_missing_rest_symbol(self, rem_beats):
        if rem_beats >= 3.99:
            return "𝄻"
        if rem_beats >= 2.99:
            return "𝄼."
        if rem_beats >= 1.99:
            return "𝄼"
        if rem_beats >= 1.49:
            return "𝄽."
        if rem_beats >= 0.99:
            return "𝄽"
        if rem_beats >= 0.74:
            return "𝄾."
        if rem_beats >= 0.49:
            return "𝄾"
        if rem_beats >= 0.24:
            return "𝄿"
        if rem_beats >= 0.18:
            return "𝅀."
        return "𝅀"

    def pack_systems(self, measures, usable_w):
        systems = []
        curr_sys = []
        curr_w = 0.0
        for m_idx, (m_events, total_beats) in enumerate(measures):
            has_real_notes = any(ev.row is not None or ev.is_rest for _, ev, _ in m_events)
            target_b, _ = _get_measure_beats(self, m_idx + 1)
            has_ghost = has_real_notes and (total_beats < target_b - 0.001)
            has_trailing = any(ev.row is None and not ev.is_rest for _, ev, _ in m_events)
            raw_slots = len(m_events) + (1 if has_ghost else 0)
            if has_trailing:
                written = max(0, len(m_events) - 1)
                m_w = 118.0 if written == 0 else (written * 34.0 + 64.0)
            else:
                m_w = 118.0 if raw_slots <= 1 else (118.0 + (raw_slots - 1) * 32.0)
            if curr_sys and (curr_w + m_w > usable_w):
                systems.append(curr_sys)
                curr_sys = []
                curr_w = 0.0
            curr_sys.append((m_idx + 1, m_events, total_beats, m_w, has_ghost))
            curr_w += m_w
        if curr_sys:
            systems.append(curr_sys)
        return systems

    def sync_cursor_state(self):
        if hasattr(self, "on_tool_modes_changed"):
            self.on_tool_modes_changed()
        ev = self.track.events[self.cursor_col]
        if ev.row is not None or ev.is_rest:
            for idx, item in enumerate(DURATIONS):
                _, val, _, _ = item
                if abs(val - ev.duration) < 0.01:
                    self.current_duration_idx = idx
                    break
            self.current_dotted = ev.dotted
            self.current_triplet = getattr(ev, "triplet", False)
            self.rest_mode = ev.is_rest
        self.cursor_changed.emit(self.current_duration_idx, self.current_dotted, self.rest_mode)

    def set_tool_mode(self, idx, is_rest):
        self.current_duration_idx = max(0, min(len(DURATIONS) - 1, idx))
        self.rest_mode = is_rest
        ev = self.track.events[self.cursor_col]
        val = self.get_current_duration_val()
        if ev.row is not None or ev.is_rest:
            ev.duration = val
            if is_rest and not ev.is_rest:
                ev._saved_row = ev.row
                ev._saved_tube = ev.tube
                ev.row = None
                ev.tube = None
                ev.is_rest = True
                ev.tied = False
                ev.glissando = False
            elif not is_rest and ev.is_rest:
                ev.is_rest = False
                ev.row = getattr(ev, "_saved_row", None) or self.cursor_row
                ev.tube = getattr(ev, "_saved_tube", None) or 1
        self.update()

    def load_track(self, track):
        self.track = track
        self.normalize_magnetic()
        self.cursor_col = len(self.track.events) - 1
        self.cursor_row = "arka"
        self.sync_cursor_state()
        self.update()
    def get_tuning(self):
        return self.track.custom_map

    def get_current_duration_val(self):
        _, val, _, _ = DURATIONS[self.current_duration_idx]
        return val

    def set_tuning(self, name):
        self.track.reset_tuning(name)
        self.update()

    def set_duration_idx(self, idx):
        self.current_duration_idx = max(0, min(len(DURATIONS) - 1, idx))
        ev = self.track.events[self.cursor_col]
        if ev.row is not None or ev.is_rest:
            ev.duration = self.get_current_duration_val()
        self.update()

    def advance_cursor(self):
        self.normalize_magnetic()
        self.cursor_col = min(len(self.track.events) - 1, self.cursor_col + 1)

    def insert_rest(self):
        dur = self.get_current_duration_val()
        self.track.events[self.cursor_col] = NoteEvent(None, None, dur, self.current_dotted, False, is_rest=True)
        self.advance_cursor()
        self.sync_cursor_state()
        self.update()

    def toggle_dotted(self):
        ev = self.track.events[self.cursor_col]
        if ev.row is not None or ev.is_rest:
            ev.dotted = not ev.dotted
            self.current_dotted = ev.dotted
            self.current_triplet = getattr(ev, "triplet", False)
        else:
            self.current_dotted = not self.current_dotted
        self.update()
        return self.current_dotted

    def change_duration(self, delta):
        self.set_duration_idx(self.current_duration_idx + delta)
        self.cursor_changed.emit(self.current_duration_idx, self.current_dotted, getattr(self, "rest_mode", False))

    def get_clef_type(self):
        reg = getattr(self.track, "register_name", "Siku (Malta)")
        return SIKU_REGISTERS.get(reg, {"clef": "G"})["clef"]

    def get_visual_step(self, raw_step):
        # En Clave de Fa (Toyo), Do3 ocupa el espacio equivalente a La4 (+12 pasos visuales respecto a Clave de Sol)
        return raw_step + 5 if self.get_clef_type() == "F8vb" else raw_step

    def step_to_y(self, step, y_offset=0):
        bottom_line_y = y_offset + self.staff_top + 4 * self.line_spacing
        return bottom_line_y - (step - 2) * (self.line_spacing / 2.0)

    def y_to_step(self, local_y):
        bottom_line_y = self.staff_top + 4 * self.line_spacing
        return round(2 + (bottom_line_y - local_y) / (self.line_spacing / 2.0))
    def draw_beam_group(self, painter, group, y_off=0):
        if not group:
            return
        if len(group) == 1:
            g = group[0]
            sx, ny, stem_end_y, stem_up, dur = g[0], g[1], g[2], g[3], g[4]
            painter.setPen(QPen(QColor("#111111"), 1.6))
            painter.drawLine(int(sx), int(ny), int(sx), int(stem_end_y))
            dy_f = 7 if stem_up else -7
            painter.drawLine(int(sx), int(stem_end_y), int(sx + 8), int(stem_end_y + dy_f))
            if dur <= 0.25:
                painter.drawLine(int(sx), int(stem_end_y + dy_f * 0.8), int(sx + 8), int(stem_end_y + dy_f * 1.8))
            if dur <= 0.125:
                painter.drawLine(int(sx), int(stem_end_y + dy_f * 1.6), int(sx + 8), int(stem_end_y + dy_f * 2.6))
            return

        avg_ny = sum(g[1] for g in group) / len(group)
        stem_up = avg_ny > (y_off + self.staff_top + 2 * self.line_spacing)
        stems = [(g[5] + 5.0 if stem_up else g[5] - 5.0, g[1], g[4]) for g in group]

        first_sx, first_ny, _ = stems[0]
        last_sx, last_ny, _ = stems[-1]
        dy = max(-14.0, min(14.0, (last_ny - first_ny) * 0.4))
        y1 = (min(s[1] for s in stems) - 32) if stem_up else (max(s[1] for s in stems) + 32)
        y2 = y1 + dy
        total_dx = (last_sx - first_sx) if last_sx != first_sx else 1.0

        painter.setPen(QPen(QColor("#111111"), 1.6))
        for sx, ny, _ in stems:
            t = (sx - first_sx) / total_dx
            by = y1 + t * (y2 - y1)
            painter.drawLine(int(sx), int(ny), int(sx), int(by))

        painter.setPen(QPen(QColor("#111111"), 3.4))
        painter.drawLine(int(first_sx), int(y1), int(last_sx), int(y2))

        offset_2 = 6.5 if stem_up else -6.5
        n_stems = len(stems)
        for idx_s, (sx, _, dur) in enumerate(stems):
            if dur <= 0.25:
                t_curr = (sx - first_sx) / total_dx
                by_curr = y1 + t_curr * (y2 - y1) + offset_2
                if idx_s + 1 < n_stems and stems[idx_s + 1][2] <= 0.25:
                    nx_sx = stems[idx_s + 1][0]
                    t_next = (nx_sx - first_sx) / total_dx
                    by_next = y1 + t_next * (y2 - y1) + offset_2
                    painter.drawLine(int(sx), int(by_curr), int(nx_sx), int(by_next))
                elif idx_s == 0 or stems[idx_s - 1][2] > 0.25:
                    dir_hook = 1 if idx_s == 0 else -1
                    hook_x = sx + dir_hook * 12
                    t_hook = (hook_x - first_sx) / total_dx
                    by_hook = y1 + t_hook * (y2 - y1) + offset_2
                    painter.drawLine(int(sx), int(by_curr), int(hook_x), int(by_hook))
            if dur <= 0.125:
                offset_3 = 13.0 if stem_up else -13.0
                t_curr = (sx - first_sx) / total_dx
                by_curr3 = y1 + t_curr * (y2 - y1) + offset_3
                if idx_s + 1 < n_stems and stems[idx_s + 1][2] <= 0.125:
                    nx_sx = stems[idx_s + 1][0]
                    t_next = (nx_sx - first_sx) / total_dx
                    by_next3 = y1 + t_next * (y2 - y1) + offset_3
                    painter.drawLine(int(sx), int(by_curr3), int(nx_sx), int(by_next3))
                elif idx_s == 0 or stems[idx_s - 1][2] > 0.125:
                    dir_hook = 1 if idx_s == 0 else -1
                    hook_x = sx + dir_hook * 12
                    t_hook = (hook_x - first_sx) / total_dx
                    by_hook3 = y1 + t_hook * (y2 - y1) + offset_3
                    painter.drawLine(int(sx), int(by_curr3), int(hook_x), int(by_hook3))

    def draw_score(self, painter, width, print_mode=False, include_staff=True):
        usable_w = max(200, width - self.left_margin - 20)
        measures = self.build_measures()
        systems = self.pack_systems(measures, usable_w)
        sys_height = self.get_system_height(include_staff)
        tuning = self.get_tuning()
        if not print_mode:
            self.event_rects = {}
            self.ghost_rects = []
        self.measure_boxes = []

        for sys_idx, sys_measures in enumerate(systems):
            y_off = sys_idx * sys_height
            row_end_x = self.left_margin + usable_w

            if not print_mode:
                arka_grad = QLinearGradient(0, y_off + self.tab_top, row_end_x, y_off + self.tab_top)
                arka_grad.setColorAt(0.0, QColor("#FFF59D"))
                arka_grad.setColorAt(0.7, QColor("#FFFDE7"))
                arka_grad.setColorAt(1.0, QColor("#C8E6C9"))
                painter.fillRect(QRectF(10, y_off + self.tab_top, row_end_x - 10, self.row_height), arka_grad)

                ira_grad = QLinearGradient(0, y_off + self.tab_top + self.row_height, row_end_x, y_off + self.tab_top + self.row_height)
                ira_grad.setColorAt(0.0, QColor("#C5E1A5"))
                ira_grad.setColorAt(0.7, QColor("#F1F8E9"))
                ira_grad.setColorAt(1.0, QColor("#FFF9C4"))
                painter.fillRect(QRectF(10, y_off + self.tab_top + self.row_height, row_end_x - 10, self.row_height), ira_grad)


            painter.setPen(QColor("#111111"))
            painter.setFont(QFont("Sans", 13, QFont.Bold))
            painter.drawText(QRectF(20, y_off + self.tab_top, 70, self.row_height), Qt.AlignVCenter, "Arka")
            painter.drawText(QRectF(20, y_off + self.tab_top + self.row_height, 70, self.row_height), Qt.AlignVCenter, "Ira")

            if include_staff:
                painter.setPen(QPen(QColor("#555555"), 1.2))
                for i in range(5):
                    y = y_off + self.staff_top + i * self.line_spacing
                    painter.drawLine(20, y, row_end_x, y)
                painter.setPen(QColor("#111111"))
                clef = self.get_clef_type()
                if clef == "F8vb":
                    painter.setFont(QFont("DejaVu Sans", 34))
                    painter.drawText(22, y_off + self.staff_top + 38, "𝄢")
                    painter.setFont(QFont("Sans", 8, QFont.Bold))
                    painter.drawText(34, y_off + self.staff_top + 56, "8")
                else:
                    painter.setFont(QFont("DejaVu Sans", 42))
                    painter.drawText(22, y_off + self.staff_top + 46, "𝄞")
                    painter.setFont(QFont("Sans", 8, QFont.Bold))
                    if clef == "G8va":
                        painter.drawText(36, y_off + self.staff_top - 4, "8")
                    elif clef == "G8vb":
                        painter.drawText(35, y_off + self.staff_top + 58, "8")

                painter.setFont(QFont("DejaVu Sans", 16, QFont.Bold))
                ks = tuning.get("key_sig")
                bass_dy = self.line_spacing if clef == "F8vb" else 0
                if ks == "1b":
                    painter.drawText(64, int(y_off + self.staff_top + 2 * self.line_spacing + 6 + bass_dy), "♭")
                elif ks == "3b":
                    painter.drawText(58, int(y_off + self.staff_top + 2 * self.line_spacing + 6 + bass_dy), "♭")
                    painter.drawText(67, int(y_off + self.staff_top + 0.5 * self.line_spacing + 6 + bass_dy), "♭")
                    painter.drawText(76, int(y_off + self.staff_top + 2.5 * self.line_spacing + 6 + bass_dy), "♭")
                elif ks == "1#":
                    painter.drawText(64, int(y_off + self.staff_top + 6 + bass_dy), "♯")
                if sys_idx == 0:
                    painter.setFont(QFont("Serif", 16, QFont.Bold))
                    ts_x = 94 if tuning.get("key_sig") == "3b" else 86
                    painter.drawText(ts_x, y_off + self.staff_top + 22, "4")
                    painter.drawText(ts_x, y_off + self.staff_top + 44, "4")
            total_base_w = sum(m[3] for m in sys_measures)
            scale_x = (usable_w / total_base_w) if (sys_idx < len(systems) - 1) else 1.0
            curr_x = float(self.left_margin)

            for m_pos, (bar_num, m_events, total_beats, base_w, has_ghost) in enumerate(sys_measures):
                actual_m_w = base_w * scale_x
                if not print_mode:
                    is_active_end = (sys_idx == len(systems) - 1 and m_pos == len(sys_measures) - 1)
                    self.measure_boxes.append((curr_x, curr_x + actual_m_w, y_off, is_active_end))
                if m_pos > 0 and include_staff:
                    painter.setPen(QPen(QColor("#424242"), 1.5))
                    top_b = y_off + self.staff_top
                    bot_b = y_off + self.staff_top + 4 * self.line_spacing
                    painter.drawLine(int(curr_x), top_b, int(curr_x), bot_b)
                    painter.setPen(QColor("#111111") if print_mode else QColor("#D32F2F"))
                    painter.setFont(QFont("Sans", 9, QFont.Bold))
                    painter.drawText(int(curr_x + 3), top_b - 5, str(bar_num))
                    ts_map = getattr(self.track, "time_sigs", {1: (4, 4)})
                    if bar_num in ts_map and include_staff:
                        t_num, t_den = ts_map[bar_num]
                        painter.setPen(QColor("#111111"))
                        painter.setFont(QFont("Serif", 13, QFont.Bold))
                        painter.drawText(int(curr_x + 4), int(y_off + self.staff_top + 20), str(t_num))
                        painter.drawText(int(curr_x + 4), int(y_off + self.staff_top + 42), str(t_den))

                has_trailing_cursor = (not print_mode) and any(
                    ev.row is None and not ev.is_rest for _, ev, _ in m_events
                )
                raw_d_slots = len(m_events) + (1 if (has_ghost and not has_trailing_cursor) else 0)
                slots = max(2.2, float(raw_d_slots))
                slot_w = actual_m_w / slots
                ev_positions = []
                if has_trailing_cursor and len(m_events) >= 1 and scale_x == 1.0:
                    fixed_note_w = 34.0
                    written_count = len(m_events) - 1
                    used_left = written_count * fixed_note_w
                    rem_right_w = max(56.0, actual_m_w - used_left)
                    for idx_in_m, (ev_idx, ev, _) in enumerate(m_events):
                        if idx_in_m < written_count:
                            ex_left = curr_x + idx_in_m * fixed_note_w
                            w_cell = fixed_note_w
                        else:
                            ex_left = curr_x + used_left
                            w_cell = rem_right_w
                        ev_positions.append((ev_idx, ev, ex_left, w_cell, ex_left + w_cell / 2.0))
                        if not print_mode:
                            if ev.row is not None or ev.is_rest:
                                xc = ex_left + w_cell / 2.0
                                self.event_rects[ev_idx] = (xc - 18.0, xc + 18.0, y_off)
                            else:
                                self.event_rects[ev_idx] = (ex_left, ex_left + w_cell, y_off)
                                self.append_box = (ex_left, row_end_x, y_off)
                else:
                    for idx_in_m, (ev_idx, ev, _) in enumerate(m_events):
                        ex_left = curr_x + idx_in_m * slot_w
                        ev_positions.append((ev_idx, ev, ex_left, slot_w, ex_left + slot_w / 2.0))
                        if not print_mode:
                            if ev.row is not None or ev.is_rest:
                                xc = ex_left + slot_w / 2.0
                                self.event_rects[ev_idx] = (xc - 22.0, xc + 22.0, y_off)
                            else:
                                self.event_rects[ev_idx] = (ex_left, ex_left + slot_w, y_off)
                                self.append_box = (ex_left, row_end_x, y_off)

                # Silencio fantasma puramente visual indicando el tiempo que falta para completar 4/4
                if has_ghost and not print_mode:
                    target_b_d, _ = _get_measure_beats(self, bar_num)
                    rem_beats = target_b_d - total_beats
                    ghost_sym = self.get_missing_rest_symbol(rem_beats)
                    gx_left = curr_x + len(m_events) * slot_w
                    last_ev_idx = m_events[-1][0] if m_events else 0
                    self.ghost_rects.append((gx_left, gx_left + slot_w, y_off, last_ev_idx + 1))
                    last_ev_idx = m_events[-1][0] if m_events else 0
                    self.ghost_rects.append((gx_left, gx_left + slot_w, y_off, last_ev_idx + 1))
                    painter.setPen(QColor(115, 115, 115, 125))
                    painter.setFont(QFont("Noto Music", 15))
                    painter.drawText(QRectF(gx_left, y_off + self.tab_top, slot_w, self.row_height * 2), Qt.AlignCenter, ghost_sym)
                    if include_staff:
                        painter.setFont(QFont("Noto Music", 22))
                        painter.drawText(QRectF(gx_left, y_off + self.staff_top, slot_w, 4 * self.line_spacing), Qt.AlignCenter, ghost_sym)

                painter.setPen(QPen(QColor("#111111"), 1.6))
                last_v_ev, last_v_xc = None, None
                for ev_i, ev_d, _, _, xc_d in ev_positions:
                    if ev_d.is_rest or ev_d.row not in ("arka", "ira") or ev_d.tube is None:
                        last_v_ev, last_v_xc = None, None
                        continue
                    is_tc = (ev_i > 0 and getattr(self.track.events[ev_i - 1], "tied", False) and self.track.events[ev_i - 1].row == ev_d.row and self.track.events[ev_i - 1].tube == ev_d.tube)
                    if is_tc:
                        continue
                    if last_v_ev is not None and not last_v_ev.phrase_break and not getattr(last_v_ev, "tied", False) and last_v_ev.row != ev_d.row:
                        ins = min(7.0, max(2.0, (xc_d - last_v_xc) * 0.22))
                        y1 = y_off + self.tab_top + (self.row_height * 0.63 if last_v_ev.row == "arka" else self.row_height * 1.37)
                        y2 = y_off + self.tab_top + (self.row_height * 0.63 if ev_d.row == "arka" else self.row_height * 1.37)
                        painter.drawLine(QPointF(last_v_xc + ins, y1), QPointF(xc_d - ins, y2))
                    last_v_ev, last_v_xc = ev_d, xc_d

                beam_group = []
                for ev_idx, ev, ex_left, sw, x_center in ev_positions:
                    if not print_mode and self.sel_start is not None and self.sel_end is not None:
                        s_min, s_max = min(self.sel_start, self.sel_end), max(self.sel_start, self.sel_end)
                        if s_min <= ev_idx <= s_max:
                            painter.fillRect(QRectF(ex_left, y_off + self.tab_top, sw, self.row_height * 2), QColor(33, 150, 243, 55))
                            if include_staff:
                                painter.fillRect(QRectF(ex_left, y_off + self.staff_top - 10, sw, 4 * self.line_spacing + 20), QColor(33, 150, 243, 45))
                    s_st = getattr(self, "sel_start", None)
                    s_en = getattr(self, "sel_end", None)
                    if not print_mode and s_st is not None and s_en is not None:
                        if min(s_st, s_en) <= ev_idx <= max(s_st, s_en):
                            painter.fillRect(QRectF(ex_left, y_off + self.tab_top, sw, self.row_height * 2), QColor(33, 150, 243, 75))
                            if include_staff:
                                painter.fillRect(QRectF(ex_left, y_off + self.staff_top - 10, sw, 4 * self.line_spacing + 20), QColor(33, 150, 243, 60))
                    s_st = getattr(self, "sel_start", None)
                    s_en = getattr(self, "sel_end", None)
                    if not print_mode and s_st is not None and s_en is not None:
                        if min(s_st, s_en) <= ev_idx <= max(s_st, s_en):
                            painter.fillRect(QRectF(ex_left, y_off + self.tab_top, sw, self.row_height * 2), QColor(25, 118, 210, 95))
                            if include_staff:
                                painter.fillRect(QRectF(ex_left, y_off + self.staff_top - 10, sw, 4 * self.line_spacing + 20), QColor(25, 118, 210, 75))
                    if not print_mode and ev_idx == self.cursor_col:
                        cy = y_off + (self.tab_top if self.cursor_row == "arka" else self.tab_top + self.row_height)
                        painter.setPen(QPen(QColor("#1976D2"), 2))
                        painter.setBrush(QColor(25, 118, 210, 35))
                        painter.drawRoundedRect(QRectF(ex_left + 3, cy + 4, sw - 6, self.row_height - 8), 4, 4)

                    row_map = tuning.get(ev.row, {}) if ev.row else {}
                    if ev.is_rest:
                        if beam_group and include_staff:
                            self.draw_beam_group(painter, beam_group, y_off)
                        beam_group = []
                        rest_sym = "𝄽"
                        for _, d_val, _, r_sym in DURATIONS:
                            if abs(d_val - ev.duration) < 0.01:
                                rest_sym = r_sym
                                break
                        dot_str = "." if ev.dotted else ""
                        painter.setPen(QColor("#444444"))
                        painter.setFont(QFont("Noto Music", 16))
                        painter.drawText(QRectF(ex_left, y_off + self.tab_top, sw, self.row_height * 2), Qt.AlignCenter, f"{rest_sym}{dot_str}")
                        if include_staff:
                            painter.setFont(QFont("Noto Music", 24))
                            painter.drawText(QRectF(ex_left, y_off + self.staff_top, sw, 4 * self.line_spacing), Qt.AlignCenter, f"{rest_sym}{dot_str}")
                    elif ev.row and ev.tube in row_map:
                        _, _, raw_step = row_map.get(ev.tube)
                        step = self.get_visual_step(raw_step)
                        y_tab = y_off + (self.tab_top if ev.row == "arka" else self.tab_top + self.row_height)
                        painter.setPen(QColor("#111111"))
                        painter.setFont(QFont("Sans", 13, QFont.Bold))
                        dot_str = "" if print_mode else ("." if ev.dotted else "")
                        gliss_pfx = "↗" if getattr(ev, "glissando", False) else ""
                        label = f"{gliss_pfx}{ev.tube}{dot_str}..." if ev.duration >= 2.0 else f"{gliss_pfx}{ev.tube}{dot_str}"
                        prev_tied = (ev_idx > 0 and getattr(self.track.events[ev_idx - 1], "tied", False) and self.track.events[ev_idx - 1].row == ev.row and self.track.events[ev_idx - 1].tube == ev.tube)
                        if not prev_tied:
                            if getattr(ev, "tied", False) and not label.endswith("..."):
                                label = label + "..."
                            painter.drawText(QRectF(ex_left, y_tab, sw, self.row_height), Qt.AlignCenter, label)
                        if ev.phrase_break and not print_mode:
                            painter.setPen(QColor("#D32F2F"))
                            painter.setFont(QFont("Sans", 14, QFont.Bold))
                            painter.drawText(int(x_center + 8), y_off + self.tab_top + 16, "’")
                        if include_staff:
                            ny = self.step_to_y(step, y_off)
                            painter.setPen(QPen(QColor("#111111"), 1.6))
                            painter.setBrush(QColor("#FFFFFF") if ev.duration >= 2.0 else QColor("#111111"))
                            if getattr(ev, "glissando", False):
                                painter.setPen(QPen(QColor("#D32F2F") if not print_mode else QColor("#111111"), 1.6))
                                painter.drawLine(int(x_center - 16), int(ny + 14), int(x_center - 6), int(ny + 2))
                                painter.drawLine(int(x_center - 9), int(ny + 2), int(x_center - 6), int(ny + 2))
                                painter.drawLine(int(x_center - 6), int(ny + 6), int(x_center - 6), int(ny + 2))
                                painter.setPen(QPen(QColor("#111111"), 1.6))
                            painter.drawEllipse(QPointF(x_center, ny), 5.5, 4.2)
                            acc_glyph = _get_accidental_glyph(row_map[ev.tube][0], tuning.get("key_sig"))
                            if acc_glyph:
                                painter.setPen(QColor("#111111"))
                                painter.setFont(QFont("DejaVu Sans", 14, QFont.Bold))
                                painter.drawText(int(x_center - 20), int(ny + 5), acc_glyph)
                            if ev.dotted:
                                painter.setBrush(QColor("#111111"))
                                painter.drawEllipse(QPointF(x_center + 10, ny - 2), 2.2, 2.2)
                            if step <= 0:
                                painter.drawLine(int(x_center - 9), int(self.step_to_y(0, y_off)), int(x_center + 9), int(self.step_to_y(0, y_off)))
                            if step >= 12:
                                painter.drawLine(int(x_center - 9), int(self.step_to_y(12, y_off)), int(x_center + 9), int(self.step_to_y(12, y_off)))
                            if ev.duration <= 0.5:
                                stem_up = step < 6
                                sx = x_center + 5 if stem_up else x_center - 5
                                stem_end = ny - 28 if stem_up else ny + 28
                                if beam_group and getattr(self.track.events[beam_group[-1][6]], "triplet", False) != getattr(ev, "triplet", False):
                                    self.draw_beam_group(painter, beam_group, y_off)
                                    beam_group = []
                                beam_group.append((sx, ny, stem_end, stem_up, ev.duration, x_center, ev_idx))
                                max_b = 3 if getattr(ev, "triplet", False) else 4
                                if ev.phrase_break or len(beam_group) >= max_b:
                                    self.draw_beam_group(painter, beam_group, y_off)
                                    beam_group = []
                            else:
                                if beam_group:
                                    self.draw_beam_group(painter, beam_group, y_off)
                                    beam_group = []
                                if ev.duration < 4.0:
                                    stem_x = int(x_center - 5) if step >= 6 else int(x_center + 5)
                                    stem_y2 = int(ny + 28) if step >= 6 else int(ny - 28)
                                    painter.drawLine(stem_x, int(ny), stem_x, stem_y2)
                    else:
                        if beam_group and include_staff:
                            self.draw_beam_group(painter, beam_group, y_off)
                        beam_group = []

                if beam_group and include_staff:
                    self.draw_beam_group(painter, beam_group, y_off)
                curr_x += actual_m_w

            if include_staff:
                painter.setPen(QPen(QColor("#424242"), 1.5))
                top_e = y_off + self.staff_top
                bot_e = y_off + self.staff_top + 4 * self.line_spacing
                painter.drawLine(int(curr_x), top_e, int(curr_x), bot_e)
        if not print_mode and hasattr(self, "render_overlays"):
            self.render_overlays(painter)

    def save_undo_state(self):
        self.undo_stack.append((copy.deepcopy(self.track.events), self.cursor_col, self.cursor_row))
        if len(self.undo_stack) > 50:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.score_modified.emit()

    def undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append((copy.deepcopy(self.track.events), self.cursor_col, self.cursor_row))
        evs, col, row = self.undo_stack.pop()
        self.track.events = evs
        self.cursor_col = min(col, len(self.track.events) - 1)
        self.cursor_row = row
        self.sync_cursor_state()
        self.score_modified.emit()
        self.update()

    def redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append((copy.deepcopy(self.track.events), self.cursor_col, self.cursor_row))
        evs, col, row = self.redo_stack.pop()
        self.track.events = evs
        self.cursor_col = min(col, len(self.track.events) - 1)
        self.cursor_row = row
        self.sync_cursor_state()
        self.score_modified.emit()
        self.update()

    def copy_selection(self):
        events = self.track.events
        if self.sel_start is not None and self.sel_end is not None:
            s_min, s_max = min(self.sel_start, self.sel_end), max(self.sel_start, self.sel_end)
            self.clipboard = [copy.deepcopy(events[i]) for i in range(s_min, s_max + 1) if events[i].row is not None or events[i].is_rest]
        elif self.cursor_col < len(events):
            ev = events[self.cursor_col]
            if ev.row is not None or ev.is_rest:
                self.clipboard = [copy.deepcopy(ev)]

    def paste_selection(self):
        if not self.clipboard:
            return
        self.save_undo_state()
        events = self.track.events
        insert_pos = self.cursor_col
        for item in self.clipboard:
            events.insert(insert_pos, copy.deepcopy(item))
            insert_pos += 1
        self.normalize_magnetic()
        self.cursor_col = min(insert_pos, len(self.track.events) - 1)
        self.sel_start = self.sel_end = None
        self.sync_cursor_state()
        self.update()

    def shift_selected_note(self, step_dir):
        events = self.track.events
        ev = events[self.cursor_col]
        if ev.row is not None:
            tuning = self.get_tuning()
            all_notes = []
            for r_name in ("arka", "ira"):
                for t_num, nt in tuning.get(r_name, {}).items():
                    all_notes.append((nt[1], r_name, t_num, nt))
            all_notes.sort(key=lambda x: x[0])
            curr_idx = next((i for i, x in enumerate(all_notes) if x[1] == ev.row and x[2] == ev.tube), -1)
            if curr_idx != -1:
                new_idx = max(0, min(len(all_notes) - 1, curr_idx + step_dir))
                _, n_row, n_tube, n_tuple = all_notes[new_idx]
                self.cursor_row = n_row
                events[self.cursor_col] = NoteEvent(n_row, n_tube, ev.duration, ev.dotted, ev.phrase_break)
                self.note_triggered.emit(n_tuple[1], n_row, n_tube)
                self.update()

    def keyPressEvent(self, event):
        key = event.key()
        mods = event.modifiers()
        events = self.track.events

        if (mods & Qt.ControlModifier) and key == Qt.Key_Z:
            self.undo()
            return
        if (mods & Qt.ControlModifier) and key == Qt.Key_Y:
            self.redo()
            return
        if (mods & Qt.ControlModifier) and key == Qt.Key_C:
            self.copy_selection()
            return
        if (mods & Qt.ControlModifier) and key == Qt.Key_V:
            self.paste_selection()
            return

        if key == Qt.Key_Right:
            if mods & Qt.ShiftModifier:
                if self.sel_start is None:
                    self.sel_start = self.cursor_col
                self.cursor_col = min(len(events) - 1, self.cursor_col + 1)
                self.sel_end = self.cursor_col
            else:
                self.sel_start = self.sel_end = None
                self.cursor_col = min(len(events) - 1, self.cursor_col + 1)
            self.sync_cursor_state()
            self.update()
        elif key == Qt.Key_Left:
            if mods & Qt.ShiftModifier:
                if self.sel_start is None:
                    self.sel_start = self.cursor_col
                self.cursor_col = max(0, self.cursor_col - 1)
                self.sel_end = self.cursor_col
            else:
                self.sel_start = self.sel_end = None
                self.cursor_col = max(0, self.cursor_col - 1)
            self.sync_cursor_state()
            self.update()
        elif key in (Qt.Key_Up, Qt.Key_Down):
            self.cursor_row = "arka" if self.cursor_row == "ira" else "ira"
            self.update()
        elif key in (Qt.Key_W, Qt.Key_S):
            self.shift_selected_note(1 if key == Qt.Key_W else -1)
        elif key == Qt.Key_0:
            self.sel_start = self.sel_end = None
            self.insert_rest()
        elif Qt.Key_1 <= key <= Qt.Key_8:
            tube_num = key - Qt.Key_0
            row_map = self.get_tuning().get(self.cursor_row, {})
            if tube_num in row_map:
                self.sel_start = self.sel_end = None
                existing = events[self.cursor_col]
                dur = existing.duration if (existing.row is not None or existing.is_rest) else self.get_current_duration_val()
                dot = existing.dotted if (existing.row is not None or existing.is_rest) else self.current_dotted
                events[self.cursor_col] = NoteEvent(self.cursor_row, tube_num, dur, dot, existing.phrase_break)
                self.note_triggered.emit(row_map[tube_num][1], self.cursor_row, tube_num)
                self.advance_cursor()
                self.sync_cursor_state()
                self.update()
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            m_st = getattr(self, "sel_m_start", None)
            m_en = getattr(self, "sel_m_end", None)
            if m_st is not None and m_en is not None:
                # Si hay compases seleccionados en azul, eliminar esos compases completos
                measures = self.build_measures()
                s_min, s_max = min(m_st, m_en), max(m_st, m_en)
                to_del = []
                for m_idx in range(s_min, min(s_max + 1, len(measures))):
                    for ev_i, ev_obj, _ in measures[m_idx][0]:
                        if ev_obj.row is not None or ev_obj.is_rest:
                            to_del.append(ev_i)
                for ev_i in sorted(to_del, reverse=True):
                    if ev_i < len(events) - 1:
                        events.pop(ev_i)
                self.sel_m_start = self.sel_m_end = None
                self.select_mode = False
                self.normalize_magnetic()
                self.cursor_col = min(self.cursor_col, len(self.track.events) - 1)
            elif (mods & Qt.ShiftModifier) and len(events) > 1 and self.cursor_col < len(events) - 1:
                # Shift + Supr: borrado magnetico compacto
                events.pop(self.cursor_col)
                self.normalize_magnetic()
                self.cursor_col = min(self.cursor_col, len(self.track.events) - 1)
            elif self.cursor_col < len(events) - 1:
                ev_curr = events[self.cursor_col]
                if self.cursor_col == len(events) - 2:
                    # Si es la ultima nota escrita de la partitura, borrarla directo
                    events.pop(self.cursor_col)
                    self.normalize_magnetic()
                    self.cursor_col = len(self.track.events) - 1
                elif ev_curr.row is not None:
                    # Si esta en medio de la cancion: convertir en silencio de igual duracion para no romper compases
                    ev_curr._saved_row = ev_curr.row
                    ev_curr._saved_tube = ev_curr.tube
                    ev_curr.row = None
                    ev_curr.tube = None
                    ev_curr.is_rest = True
                    ev_curr.tied = False
                    ev_curr.glissando = False
                    if self.cursor_col > 0:
                        events[self.cursor_col - 1].tied = False
            self.sync_cursor_state()
            self.update()
        elif key == Qt.Key_G:
            self.toggle_glissando()
            return
        elif key in (Qt.Key_R, Qt.Key_Comma):
            target = self.cursor_col if events[self.cursor_col].row else max(0, self.cursor_col - 1)
            if events[target].row:
                events[target].phrase_break = not events[target].phrase_break
            self.update()
        elif event.text() == ".":
            is_dot = self.toggle_dotted()
            self.cursor_changed.emit(self.current_duration_idx, is_dot, getattr(self, "rest_mode", False))
        elif event.text() == "+":
            self.change_duration(1)
        elif event.text() == "-":
            self.change_duration(-1)
    def mousePressEvent(self, event):
        self.setFocus()
        x = event.position().x()
        y = event.position().y()
        mods = event.modifiers()
        events = self.track.events
        sys_height = self.get_system_height(True)
        self.dragging_col = None

        # 1. Silencios fantasma de compases incompletos: rellenar justo ahi sin saltar al final
        for gx_l, gx_r, y_off, ins_idx in self.ghost_rects:
            if (gx_l - 8) <= x <= (gx_r + 16) and y_off <= y < y_off + sys_height:
                dur = self.get_current_duration_val()
                local_y = y - y_off
                if getattr(self, "rest_mode", False):
                    events.insert(ins_idx, NoteEvent(None, None, dur, self.current_dotted, False, is_rest=True))
                else:
                    events.insert(ins_idx, NoteEvent())
                    if self.tab_top <= local_y < self.tab_top + self.row_height:
                        self.cursor_row = "arka"
                    elif self.tab_top + self.row_height <= local_y < self.tab_top + 2 * self.row_height:
                        self.cursor_row = "ira"
                    elif self.staff_top - 35 <= local_y <= self.staff_top + 4 * self.line_spacing + 35:
                        self._insert_note_at_step(ins_idx, self.y_to_step(local_y), advance=False)
                self.cursor_col = ins_idx
                self.sel_start = self.sel_end = None
                self.sync_cursor_state()
                self.update()
                return

        # 2. Verificar si hizo clic dentro de la hitbox de una nota o celda existente
        clicked_col = None
        local_y = 0
        y_off_found = 0
        for ev_idx, (x_l, x_r, y_off) in self.event_rects.items():
            margin_extra = 14.0 if (mods & Qt.ShiftModifier) else 0.0
            if (x_l - margin_extra) <= x <= (x_r + margin_extra) and y_off <= y < y_off + sys_height:
                clicked_col = ev_idx
                local_y = y - y_off
                y_off_found = y_off
                break

        # 3. Si hizo clic fuera de una nota, SOLO permitir escribir si cayo dentro del ultimo compas activo
        if clicked_col is None:
            for mx_l, mx_r, my_off, is_active_end in self.measure_boxes:
                if mx_l <= x <= mx_r and my_off <= y < my_off + sys_height:
                    if is_active_end:
                        clicked_col = len(events) - 1
                        y_off_found = my_off
                        local_y = y - my_off
                    break

        if clicked_col is None:
            return

        if mods & Qt.ShiftModifier:
            if self.sel_start is None:
                self.sel_start = self.cursor_col
            self.cursor_col = clicked_col
            self.sel_end = clicked_col
            self.sync_cursor_state()
            self.update()
            return
        else:
            self.sel_start = self.sel_end = None

        self.cursor_col = clicked_col
        existing = events[clicked_col]

        if self.tab_top <= local_y < self.tab_top + self.row_height:
            self.cursor_row = "arka"
            self.sync_cursor_state()
            self.update()
        elif self.tab_top + self.row_height <= local_y < self.tab_top + 2 * self.row_height:
            self.cursor_row = "ira"
            self.sync_cursor_state()
            self.update()
        elif self.staff_top - 35 <= local_y <= self.staff_top + 4 * self.line_spacing + 35:
            # Si ya hay una nota o un silencio: SOLO seleccionarlo (nunca transformarlo al hacer clic)
            if existing.is_rest:
                self.sync_cursor_state()
                self.update()
            elif existing.row is not None:
                self.cursor_row = existing.row
                self.sync_cursor_state()
                self.dragging_col = clicked_col
                self.drag_y_offset = y_off_found
                row_map = self.get_tuning().get(existing.row, {})
                if existing.tube in row_map:
                    self.note_triggered.emit(row_map[existing.tube][1], existing.row, existing.tube)
                self.update()
            else:
                # Casilla vacia al final: inserta silencio o nota segun la paleta izquierda
                if getattr(self, "rest_mode", False):
                    self.insert_rest()
                else:
                    self._insert_note_at_step(clicked_col, self.y_to_step(local_y), advance=True)
                    self.sync_cursor_state()
                    self.update()

    def _insert_note_at_step(self, col, target_step, advance=True):
        tuning = self.get_tuning()
        for row_name in ("arka", "ira"):
            row_map = tuning.get(row_name, {})
            for tube_num, note_tuple in row_map.items():
                if self.get_visual_step(note_tuple[2]) == target_step:
                    self.cursor_row = row_name
                    dur = self.get_current_duration_val()
                    self.track.events[col] = NoteEvent(row_name, tube_num, dur, self.current_dotted, triplet=getattr(self, "current_triplet", False))
                    self.note_triggered.emit(note_tuple[1], row_name, tube_num)
                    if advance:
                        self.advance_cursor()
                    return

    def mouseMoveEvent(self, event):
        if self.dragging_col is None:
            return
        local_y = event.position().y() - self.drag_y_offset
        target_step = self.y_to_step(local_y)
        ev = self.track.events[self.dragging_col]
        tuning = self.get_tuning()

        best_match = None
        best_dist = 99
        for row_name in ("arka", "ira"):
            row_map = tuning.get(row_name, {})
            for tube_num, note_tuple in row_map.items():
                dist = abs(self.get_visual_step(note_tuple[2]) - target_step)
                if dist < best_dist:
                    best_dist = dist
                    best_match = (row_name, tube_num, note_tuple)

        if best_match and best_dist <= 2:
            row_name, tube_num, note_tuple = best_match
            if ev.row != row_name or ev.tube != tube_num:
                self.cursor_row = row_name
                self.track.events[self.dragging_col] = NoteEvent(
                    row_name, tube_num, ev.duration, ev.dotted, ev.phrase_break
                )
                self.note_triggered.emit(note_tuple[1], row_name, tube_num)
                self.update()

    def mouseReleaseEvent(self, event):
        self.dragging_col = None

from PySide6.QtWidgets import QMenu
from PySide6.QtGui import QAction

def _track_sig(events):
    return tuple((e.row, e.tube, e.duration, e.dotted, e.phrase_break, e.is_rest, getattr(e, "glissando", False)) for e in events)

def _render_measure_overlays(self, painter):
    m_st = getattr(self, "sel_m_start", None)
    m_en = getattr(self, "sel_m_end", None)
    m_boxes = getattr(self, "measure_boxes", [])
    if m_st is not None and m_en is not None and m_boxes:
        s_min, s_max = min(m_st, m_en), max(m_st, m_en)
        for m_idx in range(s_min, min(s_max + 1, len(m_boxes))):
            mx_l, mx_r, my_off, _ = m_boxes[m_idx]
            painter.setBrush(QColor(25, 118, 210, 65))
            painter.setPen(QPen(QColor("#1565C0"), 2.2))
            painter.drawRoundedRect(QRectF(mx_l + 1, my_off + self.tab_top - 2, (mx_r - mx_l) - 2, self.row_height * 2 + 4), 5, 5)
            painter.fillRect(QRectF(mx_l + 1, my_off + self.staff_top - 12, (mx_r - mx_l) - 2, 4 * self.line_spacing + 24), QColor(25, 118, 210, 45))

    if getattr(self, "select_mode", False):
        bw = 470
        bx = max(130, (self.width() - bw) / 2.0)
        painter.setBrush(QColor("#1565C0"))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(bx, 2, bw, 22), 5, 5)
        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(QFont("Sans", 9, QFont.Bold))
        painter.drawText(QRectF(bx, 2, bw, 22), Qt.AlignCenter, "⬚ SELECCIÓN DE COMPASES: Clic inicio y fin | Ctrl+C copiar | ESC salir")
    elif getattr(self, "paste_mode", False):
        bw = 430
        bx = max(130, (self.width() - bw) / 2.0)
        painter.setBrush(QColor("#2E7D32"))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(bx, 2, bw, 22), 5, 5)
        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(QFont("Sans", 9, QFont.Bold))
        painter.drawText(QRectF(bx, 2, bw, 22), Qt.AlignCenter, "📋 MODO PEGAR: Haz clic en el compás destino | ESC cancelar")
    elif getattr(self, "erase_block_mode", False):
        bw = 460
        bx = max(130, (self.width() - bw) / 2.0)
        painter.setBrush(QColor("#C62828"))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(bx, 2, bw, 22), 5, 5)
        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(QFont("Sans", 9, QFont.Bold))
        painter.drawText(QRectF(bx, 2, bw, 22), Qt.AlignCenter, "🗑️ BORRAR BLOQUE: Haz clic en el compás que deseas eliminar | ESC salir")

_orig_paint_m = ScoreCanvas.paintEvent
def _paint_m_wrap(self, event):
    if not hasattr(self.track, "_cache_undo"):
        self.track._cache_undo = []
        self.track._cache_redo = []
        self.track._last_snap = (copy.deepcopy(self.track.events), self.cursor_col, self.cursor_row)
        self.track._last_sig = _track_sig(self.track.events)
    curr_sig = _track_sig(self.track.events)
    if curr_sig != self.track._last_sig:
        self.track._cache_undo.append(self.track._last_snap)
        if len(self.track._cache_undo) > 50:
            self.track._cache_undo.pop(0)
        self.track._cache_redo.clear()
        self.track._last_snap = (copy.deepcopy(self.track.events), self.cursor_col, self.cursor_row)
        self.track._last_sig = curr_sig
        self.score_modified.emit()
    _orig_paint_m(self, event)

ScoreCanvas.render_overlays = _render_measure_overlays
ScoreCanvas.paintEvent = _paint_m_wrap

def _find_measure_at(self, x, y):
    sys_h = self.get_system_height(True)
    for m_idx, (mx_l, mx_r, my_off, _) in enumerate(getattr(self, "measure_boxes", [])):
        if mx_l <= x <= mx_r and my_off <= y < my_off + sys_h:
            return m_idx
    return None

def _toggle_m_select(self):
    self.select_mode = not getattr(self, "select_mode", False)
    self.paste_mode = False
    if self.select_mode:
        self.set_eraser_mode(False)
        self.set_erase_block_mode(False)
    self.sel_m_start = None
    self.sel_m_end = None
    self.update()

def _copy_measures(self):
    m_st = getattr(self, "sel_m_start", None)
    m_en = getattr(self, "sel_m_end", None)
    measures = self.build_measures()
    copied = []
    if m_st is not None and m_en is not None:
        s_min, s_max = min(m_st, m_en), max(m_st, m_en)
        for m_idx in range(s_min, min(s_max + 1, len(measures))):
            m_events, _ = measures[m_idx]
            for _, ev, _ in m_events:
                if ev.row is not None or ev.is_rest:
                    copied.append(copy.deepcopy(ev))
    elif self.cursor_col < len(self.track.events):
        ev = self.track.events[self.cursor_col]
        if ev.row is not None or ev.is_rest:
            copied.append(copy.deepcopy(ev))
    if copied:
        self.clipboard = copied
        self.select_mode = False
        self.paste_mode = True
        self.update()

def _paste_measures(self):
    if not getattr(self, "clipboard", []):
        return
    events = self.track.events
    ins = self.cursor_col
    for item in self.clipboard:
        events.insert(ins, copy.deepcopy(item))
        ins += 1
    self.normalize_magnetic()
    self.cursor_col = min(ins, len(self.track.events) - 1)
    self.sel_m_start = None
    self.sel_m_end = None
    self.paste_mode = False
    self.sync_cursor_state()
    self.update()

_orig_press_m = ScoreCanvas.mousePressEvent
def _press_m_wrap(self, event):
    self.setFocus()
    x, y = event.position().x(), event.position().y()

    if getattr(self, "paste_mode", False):
        m_idx = _find_measure_at(self, x, y)
        if m_idx is not None:
            measures = self.build_measures()
            if m_idx < len(measures) and measures[m_idx][0]:
                self.cursor_col = measures[m_idx][0][0][0]
                self.update()
        menu = QMenu(self)
        ap = QAction("📋 Pegar compases aquí (Ctrl+V)", self)
        ap.triggered.connect(lambda: _paste_measures(self))
        ac = QAction("✖ Cancelar modo pegar (ESC)", self)
        ac.triggered.connect(lambda: (setattr(self, "paste_mode", False), setattr(self, "sel_m_start", None), setattr(self, "sel_m_end", None), self.update()))
        menu.addActions([ap, ac])
        menu.exec(event.globalPosition().toPoint())
        return

    if getattr(self, "select_mode", False) and event.button() == Qt.LeftButton:
        m_idx = _find_measure_at(self, x, y)
        if m_idx is not None:
            if getattr(self, "sel_m_start", None) is None:
                self.sel_m_start = m_idx
                self.sel_m_end = m_idx
            else:
                self.sel_m_end = m_idx
            self.update()
        return

    if event.button() == Qt.RightButton:
        m_idx = _find_measure_at(self, x, y)
        if m_idx is not None and getattr(self, "sel_m_start", None) is None:
            self.sel_m_start = m_idx
            self.sel_m_end = m_idx
            self.update()
        menu = QMenu(self)
        ac = QAction("Copiar compás(es) (Ctrl+C)", self)
        ac.triggered.connect(self.copy_selection)
        ap = QAction("Pegar aquí (Ctrl+V)", self)
        ap.setEnabled(bool(getattr(self, "clipboard", [])))
        ap.triggered.connect(lambda: _paste_measures(self))
        menu.addActions([ac, ap])
        menu.exec(event.globalPosition().toPoint())
        return

    _orig_press_m(self, event)

_orig_key_m = ScoreCanvas.keyPressEvent
def _key_m_wrap(self, event):
    k, m = event.key(), event.modifiers()
    if k == Qt.Key_Escape:
        self.select_mode = False
        self.paste_mode = False
        self.sel_m_start = None
        self.sel_m_end = None
        self.update()
        return
    if (m & Qt.ControlModifier) and k == Qt.Key_C:
        self.copy_selection()
        return
    if (m & Qt.ControlModifier) and k == Qt.Key_V:
        self.paste_selection()
        return
    _orig_key_m(self, event)

ScoreCanvas.toggle_select_mode = _toggle_m_select
ScoreCanvas.copy_selection = _copy_measures
ScoreCanvas.paste_selection = _paste_measures
ScoreCanvas.mousePressEvent = _press_m_wrap
ScoreCanvas.keyPressEvent = _key_m_wrap


_GLOBAL_CLIPBOARD = []

def _copy_safe_global(self):
    global _GLOBAL_CLIPBOARD
    m_st = getattr(self, "sel_m_start", None)
    m_en = getattr(self, "sel_m_end", None)
    measures = self.build_measures()
    copied = []
    if m_st is not None and m_en is not None:
        s_min, s_max = min(m_st, m_en), max(m_st, m_en)
        for m_idx in range(s_min, min(s_max + 1, len(measures))):
            m_events, _ = measures[m_idx]
            for _, ev, _ in m_events:
                if ev.row is not None or ev.is_rest:
                    copied.append(copy.deepcopy(ev))
    elif self.cursor_col < len(self.track.events):
        ev = self.track.events[self.cursor_col]
        if ev.row is not None or ev.is_rest:
            copied.append(copy.deepcopy(ev))
    if copied:
        _GLOBAL_CLIPBOARD = copied
        self.clipboard = copied
        self.select_mode = False
        self.paste_mode = True
        self.update()

def _paste_safe_global(self):
    global _GLOBAL_CLIPBOARD
    if not _GLOBAL_CLIPBOARD:
        return
    events = self.track.events
    ins = self.cursor_col
    for item in _GLOBAL_CLIPBOARD:
        events.insert(ins, copy.deepcopy(item))
        ins += 1
    self.normalize_magnetic()
    self.cursor_col = min(ins, len(self.track.events) - 1)
    self.sel_m_start = None
    self.sel_m_end = None
    self.paste_mode = False
    self.sync_cursor_state()
    self.update()

_copy_measures = _copy_safe_global
_paste_measures = _paste_safe_global
ScoreCanvas.copy_selection = _copy_safe_global
ScoreCanvas.paste_selection = _paste_safe_global


def _guaranteed_undo(self):
    if not getattr(self.track, "_cache_undo", None):
        return
    self.track._cache_redo.append((copy.deepcopy(self.track.events), self.cursor_col, self.cursor_row))
    evs, col, row = self.track._cache_undo.pop()
    self.track.events = evs
    self.track._last_snap = (copy.deepcopy(evs), col, row)
    self.track._last_sig = _track_sig(evs)
    self.cursor_col = max(0, min(col, len(self.track.events) - 1))
    self.cursor_row = row
    self.sync_cursor_state()
    self.update()

def _guaranteed_redo(self):
    if not getattr(self.track, "_cache_redo", None):
        return
    self.track._cache_undo.append((copy.deepcopy(self.track.events), self.cursor_col, self.cursor_row))
    evs, col, row = self.track._cache_redo.pop()
    self.track.events = evs
    self.track._last_snap = (copy.deepcopy(evs), col, row)
    self.track._last_sig = _track_sig(evs)
    self.cursor_col = max(0, min(col, len(self.track.events) - 1))
    self.cursor_row = row
    self.sync_cursor_state()
    self.update()

_prev_key_for_z = ScoreCanvas.keyPressEvent
def _key_with_guaranteed_undo(self, event):
    k, m = event.key(), event.modifiers()
    if (m & Qt.ControlModifier) and k == Qt.Key_Z:
        win = self.window()
        if hasattr(win, "global_undo"):
            win.global_undo()
        else:
            _guaranteed_undo(self)
        return
    if (m & Qt.ControlModifier) and k == Qt.Key_Y:
        _guaranteed_redo(self)
        return
    _prev_key_for_z(self, event)

ScoreCanvas.keyPressEvent = _key_with_guaranteed_undo
ScoreCanvas.undo = _guaranteed_undo
ScoreCanvas.redo = _guaranteed_redo

def _get_measure_beats(self, bar_num):
    ts_map = getattr(self.track, "time_sigs", {1: (4, 4)})
    active_ts = (4, 4)
    for b_idx in sorted(ts_map.keys()):
        if b_idx <= bar_num:
            active_ts = ts_map[b_idx]
        else:
            break
    num, den = active_ts
    return num * (4.0 / den), active_ts

def _build_variable_measures(self):
    measures = []
    curr_m = []
    acc = 0.0
    bar_num = 1
    target_beats, _ = _get_measure_beats(self, bar_num)

    for idx, ev in enumerate(self.track.events):
        is_filled = (ev.row is not None or ev.is_rest)
        dur = ev.effective_duration() if is_filled else 0.0
        if is_filled and (acc + dur > target_beats + 0.001) and curr_m:
            measures.append((curr_m, acc))
            curr_m = []
            acc = 0.0
            bar_num += 1
            target_beats, _ = _get_measure_beats(self, bar_num)
        curr_m.append((idx, ev, dur))
        acc += dur
        if acc >= target_beats - 0.001:
            measures.append((curr_m, acc))
            curr_m = []
            acc = 0.0
            bar_num += 1
            target_beats, _ = _get_measure_beats(self, bar_num)
    if curr_m:
        measures.append((curr_m, acc))
    return measures

def _set_time_signature_at_cursor(self, num, den):
    if not hasattr(self.track, "time_sigs"):
        self.track.time_sigs = {1: (4, 4)}
    measures = _build_variable_measures(self)
    target_bar = 1
    for m_idx, (m_evs, _) in enumerate(measures):
        for ev_idx, _, _ in m_evs:
            if ev_idx == self.cursor_col:
                target_bar = m_idx + 1
                break
    self.track.time_sigs[target_bar] = (num, den)
    self.score_modified.emit()
    self.update()

def _toggle_glissando(self):
    ev = self.track.events[self.cursor_col]
    if ev.row is None and self.cursor_col > 0:
        ev = self.track.events[self.cursor_col - 1]
    if ev.row is not None:
        ev.glissando = not getattr(ev, "glissando", False)
        self.score_modified.emit()
        self.update()

ScoreCanvas.build_measures = _build_variable_measures
ScoreCanvas.set_time_signature_at_cursor = _set_time_signature_at_cursor
ScoreCanvas.toggle_glissando = _toggle_glissando

def _guaranteed_toggle_tie(self):
    events = self.track.events
    target_idx = self.cursor_col
    if (events[target_idx].row is None or events[target_idx].is_rest) and target_idx > 0:
        target_idx -= 1
    ev = events[target_idx]
    nxt = events[target_idx + 1] if (target_idx + 1) < len(events) else None
    if ev.row is not None and not ev.is_rest:
        if getattr(ev, "tied", False):
            ev.tied = False
            self.score_modified.emit()
            self.update()
        elif nxt is not None and nxt.row == ev.row and nxt.tube == ev.tube and not nxt.is_rest:
            ev.tied = True
            self.score_modified.emit()
            self.update()

_key_before_tie = ScoreCanvas.keyPressEvent
def _key_with_tie_fix(self, event):
    if event.key() == Qt.Key_L:
        _guaranteed_toggle_tie(self)
        return
    _key_before_tie(self, event)

ScoreCanvas.toggle_tie = _guaranteed_toggle_tie
ScoreCanvas.keyPressEvent = _key_with_tie_fix

_prev_overlay_fn = ScoreCanvas.render_overlays
def _overlay_with_ties(self, painter):
    _prev_overlay_fn(self, painter)
    events = self.track.events
    rects = getattr(self, "event_rects", {})
    tuning = self.get_tuning()
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor("#111111"), 1.8))
    for idx_e, ev in enumerate(events):
        if getattr(ev, "tied", False) and idx_e in rects and (idx_e + 1) in rects:
            row_map = tuning.get(ev.row, {}) if ev.row else {}
            if ev.tube not in row_map:
                continue
            _, _, raw_step = row_map[ev.tube]
            step = self.get_visual_step(raw_step)
            x1_l, x1_r, yoff1 = rects[idx_e]
            x2_l, x2_r, yoff2 = rects[idx_e + 1]
            xc1 = (x1_l + x1_r) / 2.0
            xc2 = (x2_l + x2_r) / 2.0
            # Plica abajo cuando step >= 6 -> ligadura arriba (-1); plica arriba -> ligadura abajo (+1)
            dy = -1.0 if step >= 6 else 1.0
            if yoff1 == yoff2:
                ny = self.step_to_y(step, yoff1)
                ctrl_x = (xc1 + xc2) / 2.0
                span = max(12.0, min(20.0, (xc2 - xc1) * 0.28))
                path_s = QPainterPath(QPointF(xc1 + 4, ny + dy * 5.5))
                path_s.quadTo(QPointF(ctrl_x, ny + dy * (5.5 + span)), QPointF(xc2 - 4, ny + dy * 5.5))
                painter.drawPath(path_s)
            else:
                ny1 = self.step_to_y(step, yoff1)
                path1 = QPainterPath(QPointF(xc1 + 4, ny1 + dy * 5.5))
                path1.quadTo(QPointF(xc1 + 16, ny1 + dy * 15), QPointF(xc1 + 26, ny1 + dy * 8))
                painter.drawPath(path1)
                ny2 = self.step_to_y(step, yoff2)
                path2 = QPainterPath(QPointF(xc2 - 26, ny2 + dy * 8))
                path2.quadTo(QPointF(xc2 - 16, ny2 + dy * 15), QPointF(xc2 - 4, ny2 + dy * 5.5))
                painter.drawPath(path2)


ScoreCanvas.render_overlays = _overlay_with_ties

def _fill_remaining_rests(events, insert_pos, rem_beats):
    # Descompone el tiempo sobrante en silencios estandar (ej. 1.5 -> negra + corchea)
    std_durs = [4.0, 2.0, 1.0, 0.5, 0.25, 0.125]
    pos = insert_pos
    rem = round(rem_beats, 4)
    for d in std_durs:
        while rem >= d - 0.001:
            events.insert(pos, NoteEvent(None, None, d, False, False, is_rest=True))
            pos += 1
            rem = round(rem - d, 4)

_orig_set_dur_idx = ScoreCanvas.set_duration_idx
def _smart_set_duration_idx(self, idx):
    self.current_duration_idx = max(0, min(len(DURATIONS) - 1, idx))
    events = self.track.events
    ev = events[self.cursor_col]
    # Si estamos editando una nota/silencio en medio de la obra (no al final)
    if (ev.row is not None or ev.is_rest) and self.cursor_col < len(events) - 2:
        old_eff = ev.effective_duration()
        ev.duration = self.get_current_duration_val()
        new_eff = ev.effective_duration()
        diff = round(old_eff - new_eff, 4)
        if diff > 0.01:
            _fill_remaining_rests(events, self.cursor_col + 1, diff)
    elif ev.row is not None or ev.is_rest:
        ev.duration = self.get_current_duration_val()
    self.update()

_orig_set_tool = ScoreCanvas.set_tool_mode
def _smart_set_tool_mode(self, idx, is_rest):
    events = self.track.events
    ev = events[self.cursor_col]
    old_eff = ev.effective_duration() if ((ev.row is not None or ev.is_rest) and self.cursor_col < len(events) - 2) else 0.0
    _orig_set_tool(self, idx, is_rest)
    if old_eff > 0.0:
        new_eff = ev.effective_duration()
        diff = round(old_eff - new_eff, 4)
        if diff > 0.01:
            _fill_remaining_rests(events, self.cursor_col + 1, diff)
            self.update()

ScoreCanvas.set_duration_idx = _smart_set_duration_idx
ScoreCanvas.set_tool_mode = _smart_set_tool_mode

def _get_measure_span_at(self, target_idx):
    measures = self.build_measures()
    for m_idx, (m_evs, total_b) in enumerate(measures):
        indices = [ev_i for ev_i, ev_o, _ in m_evs if (ev_o.row is not None or ev_o.is_rest)]
        if target_idx in indices:
            cap, _ = _get_measure_beats(self, m_idx + 1)
            return indices, cap
    return [], 4.0

def _isolated_measure_duration_change(self, new_dur=None, toggle_dot=False):
    events = self.track.events
    idx = self.cursor_col
    ev = events[idx]
    if ev.row is None and not ev.is_rest:
        return False

    # Si es la ultima nota escrita de la cancion, dejar comportamiento libre al final
    if idx >= len(events) - 2:
        if new_dur is not None:
            ev.duration = new_dur
        if toggle_dot:
            ev.dotted = not ev.dotted
            self.current_dotted = ev.dotted
            self.current_triplet = getattr(ev, "triplet", False)
        return True

    indices, cap = _get_measure_span_at(self, idx)
    if not indices:
        return False

    old_dur, old_dot = ev.duration, ev.dotted
    if new_dur is not None:
        ev.duration = new_dur
    if toggle_dot:
        ev.dotted = not ev.dotted

    # Flujo continuo: permitir que al aumentar la duracion las notas siguientes se desplacen al siguiente compas

    if toggle_dot:
        self.current_dotted = ev.dotted
        self.current_triplet = getattr(ev, "triplet", False)
    return True

def _iso_set_dur_idx(self, idx):
    self.current_duration_idx = max(0, min(len(DURATIONS) - 1, idx))
    _isolated_measure_duration_change(self, new_dur=self.get_current_duration_val())
    self.update()

def _iso_toggle_dotted(self):
    ev = self.track.events[self.cursor_col]
    if ev.row is not None or ev.is_rest:
        _isolated_measure_duration_change(self, toggle_dot=True)
    else:
        self.current_dotted = not self.current_dotted
    self.update()
    return self.current_dotted

_prev_set_tool_iso = ScoreCanvas.set_tool_mode
def _iso_set_tool(self, idx, is_rest):
    self.current_duration_idx = max(0, min(len(DURATIONS) - 1, idx))
    self.rest_mode = is_rest
    ev = self.track.events[self.cursor_col]
    if ev.row is not None or ev.is_rest:
        if _isolated_measure_duration_change(self, new_dur=self.get_current_duration_val()):
            if is_rest and not ev.is_rest:
                ev._saved_row, ev._saved_tube = ev.row, ev.tube
                ev.row = ev.tube = None
                ev.is_rest = True
                ev.tied = ev.glissando = False
            elif not is_rest and ev.is_rest:
                ev.is_rest = False
                ev.row = getattr(ev, "_saved_row", None) or self.cursor_row
                ev.tube = getattr(ev, "_saved_tube", None) or 1
    self.update()

ScoreCanvas.set_duration_idx = _iso_set_dur_idx
ScoreCanvas.toggle_dotted = _iso_toggle_dotted
ScoreCanvas.set_tool_mode = _iso_set_tool

_prev_key_before_s = ScoreCanvas.keyPressEvent
def _key_with_s_rest(self, event):
    k, m = event.key(), event.modifiers()
    if not (m & Qt.ControlModifier) and k == Qt.Key_S:
        self.insert_rest()
        return
    if not (m & Qt.ControlModifier) and k == Qt.Key_A:
        self.shift_selected_note(-1)
        return
    _prev_key_before_s(self, event)

ScoreCanvas.keyPressEvent = _key_with_s_rest

def _copy_measure_range_fn(self, start_bar, end_bar):
    global _GLOBAL_CLIPBOARD
    measures = self.build_measures()
    s_min = max(0, min(start_bar, end_bar) - 1)
    s_max = min(len(measures) - 1, max(start_bar, end_bar) - 1)
    copied = []
    for m_idx in range(s_min, s_max + 1):
        for _, ev, _ in measures[m_idx][0]:
            if ev.row is not None or ev.is_rest:
                copied.append(copy.deepcopy(ev))
    if copied:
        _GLOBAL_CLIPBOARD = copied
        self.clipboard = copied
        self.sel_m_start = s_min
        self.sel_m_end = s_max
        self.update()
        return len(copied)
    return 0

def _paste_at_measure_fn(self, target_bar):
    global _GLOBAL_CLIPBOARD
    if not _GLOBAL_CLIPBOARD:
        return False
    measures = self.build_measures()
    t_idx = max(0, target_bar - 1)
    events = self.track.events
    if t_idx < len(measures) and measures[t_idx][0]:
        ins = measures[t_idx][0][0][0]
    else:
        ins = max(0, len(events) - 1)
    for item in _GLOBAL_CLIPBOARD:
        events.insert(ins, copy.deepcopy(item))
        ins += 1
    self.normalize_magnetic()
    self.cursor_col = min(ins, len(self.track.events) - 1)
    self.sel_m_start = None
    self.sel_m_end = None
    self.paste_mode = False
    self.sync_cursor_state()
    self.update()
    return True

ScoreCanvas.copy_measure_range = _copy_measure_range_fn
ScoreCanvas.paste_at_measure = _paste_at_measure_fn

def _draw_compact_tab_only(self, painter, width):
    # Filtrar notas reales pero recordar si hubo un silencio antes para NO dibujar diagonal falsa
    notes = []
    events = self.track.events
    had_rest_before = False
    for i, ev in enumerate(events):
        if ev.is_rest:
            had_rest_before = True
            continue
        if ev.row not in ("arka", "ira") or ev.tube is None:
            continue
        prev_ev = events[i - 1] if i > 0 else None
        is_tie_cont = (
            prev_ev is not None
            and getattr(prev_ev, "tied", False)
            and prev_ev.row == ev.row
            and prev_ev.tube == ev.tube
        )
        if not is_tie_cont:
            notes.append((ev, had_rest_before))
            had_rest_before = False

    left_x = 95.0
    max_x = max(250.0, width - 25.0)
    sys_h = 105.0
    row_h = 36.0
    top_pad = 16.0

    # Dividir las notas en renglones compactos sin barras de compas
    lines = []
    curr_line = []
    curr_x = left_x
    for ev, broken_by_rest in notes:
        is_long = (ev.duration >= 2.0 or getattr(ev, "tied", False))
        step_w = 42.0 if is_long else 32.0
        if curr_line and (curr_x + step_w > max_x):
            lines.append(curr_line)
            curr_line = []
            curr_x = left_x
        curr_line.append((ev, curr_x, step_w, broken_by_rest))
        curr_x += step_w
    if curr_line:
        lines.append(curr_line)
    if not lines:
        lines.append([])

    for line_idx, line_items in enumerate(lines):
        y_off = line_idx * sys_h + top_pad
        painter.setPen(QColor("#111111"))
        painter.setFont(QFont("Sans", 13, QFont.Bold))
        painter.drawText(QRectF(15, y_off, 65, row_h), Qt.AlignVCenter, "Arka")
        painter.drawText(QRectF(15, y_off + row_h, 65, row_h), Qt.AlignVCenter, "Ira")

        # Dibujar diagonales de trenzado entre Arka e Ira
        painter.setPen(QPen(QColor("#111111"), 1.6))
        for k in range(len(line_items) - 1):
            ev1, x1, w1, _ = line_items[k]
            ev2, x2, w2, broken2 = line_items[k + 1]
            if not ev1.phrase_break and not broken2 and not getattr(ev1, "tied", False) and ev1.row != ev2.row:
                xc1, xc2 = x1 + w1 / 2.0, x2 + w2 / 2.0
                y1 = y_off + (row_h * 0.72 if ev1.row == "arka" else row_h * 1.28)
                y2 = y_off + (row_h * 0.72 if ev2.row == "arka" else row_h * 1.28)
                painter.drawLine(QPointF(xc1, y1), QPointF(xc2, y2))

        # Dibujar numeros y articulaciones
        for ev, x_pos, sw, _ in line_items:
            y_tab = y_off if ev.row == "arka" else (y_off + row_h)
            gl = "↗" if getattr(ev, "glissando", False) else ""
            dot = "." if ev.dotted else ""
            ext = "..." if (ev.duration >= 2.0 or getattr(ev, "tied", False)) else ""
            painter.setPen(QColor("#111111"))
            painter.setFont(QFont("Sans", 13, QFont.Bold))
            painter.drawText(QRectF(x_pos, y_tab, sw, row_h), Qt.AlignCenter, f"{gl}{ev.tube}{dot}{ext}")
            if ev.phrase_break:
                painter.setFont(QFont("Sans", 14, QFont.Bold))
                painter.drawText(int(x_pos + sw - 4), int(y_off + 14), "’")

_orig_draw_score_tab = ScoreCanvas.draw_score
def _draw_score_with_compact_tab(self, painter, width, print_mode=False, include_staff=True):
    if print_mode and not include_staff:
        _draw_compact_tab_only(self, painter, width)
        return
    _orig_draw_score_tab(self, painter, width, print_mode, include_staff)

ScoreCanvas.draw_score = _orig_draw_score_tab

# Soporte de Tresillos (Triplets) en ScoreCanvas
ScoreCanvas.current_triplet = False
ScoreCanvas.sel_start = None
ScoreCanvas.sel_end = None

def _toggle_triplet_fn(self):
    ev = self.track.events[self.cursor_col]
    if ev.row is not None or ev.is_rest:
        ev.triplet = not getattr(ev, "triplet", False)
        if ev.triplet:
            ev.dotted = False
        self.current_triplet = ev.triplet
        self.current_dotted = ev.dotted
        self.current_triplet = getattr(ev, "triplet", False)
        self.score_modified.emit()
    else:
        self.current_triplet = not getattr(self, "current_triplet", False)
        if self.current_triplet:
            self.current_dotted = False
    self.sync_cursor_state()
    self.update()
    return self.current_triplet

ScoreCanvas.toggle_triplet = _toggle_triplet_fn

_prev_overlay_before_trip = ScoreCanvas.render_overlays
def _overlay_with_triplets(self, painter):
    _prev_overlay_before_trip(self, painter)
    events = self.track.events
    rects = getattr(self, "event_rects", {})
    tuning = self.get_tuning()
    coords = {}
    for idx_e, ev in enumerate(events):
        if idx_e in rects and (ev.row is not None or ev.is_rest):
            xl, xr, yoff = rects[idx_e]
            xc = (xl + xr) / 2.0
            if ev.row and ev.tube in tuning.get(ev.row, {}):
                _, _, raw_step = tuning[ev.row][ev.tube]
                step = self.get_visual_step(raw_step)
            else:
                step = 6
            ny = self.step_to_y(step, yoff)
            coords[idx_e] = (xc, ny, step, yoff)

    i = 0
    while i < len(events):
        ev = events[i]
        if getattr(ev, "triplet", False) and i in coords:
            grp = [i]
            _, _, _, yoff0 = coords[i]
            while len(grp) < 3 and (grp[-1] + 1) < len(events):
                nxt_i = grp[-1] + 1
                if getattr(events[nxt_i], "triplet", False) and nxt_i in coords and coords[nxt_i][3] == yoff0:
                    grp.append(nxt_i)
                else:
                    break
            avg_step = sum(coords[k][2] for k in grp) / len(grp)
            stem_up = avg_step < 6
            all_beamed = (len(grp) >= 2) and all(events[k].duration <= 0.5 and not events[k].is_rest for k in grp)
            painter.setPen(QPen(QColor("#111111"), 1.2))
            painter.setFont(QFont("Serif", 8, QFont.Bold, True))
            if len(grp) == 1:
                xc, ny, step, _ = coords[grp[0]]
                ty = (ny - 18) if step >= 6 else (ny + 5)
                painter.drawText(QRectF(xc - 8, ty, 16, 12), Qt.AlignCenter, "3")
            else:
                x1, _, _, _ = coords[grp[0]]
                x2, _, _, _ = coords[grp[-1]]
                ny_first = coords[grp[0]][1]
                ny_last = coords[grp[-1]][1]
                dy_slope = max(-14.0, min(14.0, (ny_last - ny_first) * 0.4))
                if stem_up:
                    sx1, sx2 = x1 + 5.0, x2 + 5.0
                    mid_x = (sx1 + sx2) / 2.0
                    beam_mid_y = ((ny_first - 28.0) + (ny_last - 28.0 + dy_slope)) / 2.0
                    by = min(beam_mid_y, min(coords[k][1] for k in grp) - 28.0) - 18.0
                    painter.drawText(QRectF(mid_x - 8, by, 16, 12), Qt.AlignCenter, "3")
                    if not all_beamed:
                        painter.drawLine(int(sx1 - 3), int(by + 6), int(mid_x - 6), int(by + 6))
                        painter.drawLine(int(mid_x + 6), int(by + 6), int(sx2 + 3), int(by + 6))
                        painter.drawLine(int(sx1 - 3), int(by + 6), int(sx1 - 3), int(by + 10))
                        painter.drawLine(int(sx2 + 3), int(by + 6), int(sx2 + 3), int(by + 10))
                else:
                    sx1, sx2 = x1 - 5.0, x2 - 5.0
                    mid_x = (sx1 + sx2) / 2.0
                    beam_mid_y = ((ny_first + 28.0) + (ny_last + 28.0 + dy_slope)) / 2.0
                    by = max(beam_mid_y, max(coords[k][1] for k in grp) + 28.0) + 6.0
                    painter.drawText(QRectF(mid_x - 8, by, 16, 12), Qt.AlignCenter, "3")
                    if not all_beamed:
                        painter.drawLine(int(sx1 - 3), int(by + 6), int(mid_x - 6), int(by + 6))
                        painter.drawLine(int(mid_x + 6), int(by + 6), int(sx2 + 3), int(by + 6))
                        painter.drawLine(int(sx1 - 3), int(by + 6), int(sx1 - 3), int(by + 2))
                        painter.drawLine(int(sx2 + 3), int(by + 6), int(sx2 + 3), int(by + 2))
            i = grp[-1] + 1
        else:
            i += 1

ScoreCanvas.render_overlays = _overlay_with_triplets

_prev_key_before_trip = ScoreCanvas.keyPressEvent
def _key_with_triplet(self, event):
    if not (event.modifiers() & Qt.ControlModifier) and event.key() == Qt.Key_T:
        self.toggle_triplet()
        return
    _prev_key_before_trip(self, event)

ScoreCanvas.keyPressEvent = _key_with_triplet

def _clean_master_paint(self, event):
    if not hasattr(self.track, "_cache_undo"):
        self.track._cache_undo = []
        self.track._cache_redo = []
        self.track._last_snap = (copy.deepcopy(self.track.events), self.cursor_col, self.cursor_row)
        self.track._last_sig = _track_sig(self.track.events)
    curr_sig = _track_sig(self.track.events)
    if curr_sig != self.track._last_sig:
        self.track._cache_undo.append(self.track._last_snap)
        if len(self.track._cache_undo) > 50:
            self.track._cache_undo.pop(0)
        self.track._cache_redo.clear()
        self.track._last_snap = (copy.deepcopy(self.track.events), self.cursor_col, self.cursor_row)
        self.track._last_sig = curr_sig
        self.score_modified.emit()
    w = max(400, self.width())
    usable_w = max(200, w - self.left_margin - 20)
    measures = self.build_measures()
    systems = self.pack_systems(measures, usable_w)
    sys_h = self.get_system_height(True)
    req_h = max(340, len(systems) * sys_h + 60)
    if self.minimumHeight() != req_h:
        self.setMinimumHeight(req_h)

    painter = QPainter(self)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.fillRect(self.rect(), QColor("#FFFFFF"))
    self.draw_score(painter, w, print_mode=False, include_staff=True)
    painter.end()

ScoreCanvas.paintEvent = _clean_master_paint

def _master_key_press(self, event):
    key = event.key()
    mods = event.modifiers()
    events = self.track.events

    if key == Qt.Key_Escape:
        self.select_mode = False
        self.paste_mode = False
        self.sel_m_start = None
        self.sel_m_end = None
        self.update()
        return

    if (mods & Qt.ControlModifier):
        if key == Qt.Key_Z:
            win = self.window()
            if hasattr(win, "global_undo"):
                win.global_undo()
            else:
                _guaranteed_undo(self)
            return
        elif key == Qt.Key_Y:
            _guaranteed_redo(self)
            return
        elif key == Qt.Key_C:
            self.copy_selection()
            return
        elif key == Qt.Key_V:
            self.paste_selection()
            return

    if key == Qt.Key_Left:
        if self.cursor_col > 0:
            self.cursor_col -= 1
            self.sync_cursor_state()
            self.update()
    elif key == Qt.Key_Right:
        if self.cursor_col < len(events) - 1:
            self.cursor_col += 1
            self.sync_cursor_state()
            self.update()
    elif key in (Qt.Key_Up, Qt.Key_Down):
        self.cursor_row = "ira" if self.cursor_row == "arka" else "arka"
        self.update()
    elif key == Qt.Key_W:
        self.shift_selected_note(1)
    elif key == Qt.Key_A:
        self.shift_selected_note(-1)
    elif key in (Qt.Key_S, Qt.Key_0):
        self.insert_rest()
    elif key == Qt.Key_T:
        self.toggle_triplet()
    elif key == Qt.Key_G:
        self.toggle_glissando()
    elif key == Qt.Key_L:
        self.toggle_tie()
    elif key == Qt.Key_D:
        self.split_selected_event()
        return
    elif key in (Qt.Key_R, Qt.Key_Comma):
        target = self.cursor_col
        while target > 0 and (events[target].row is None or events[target].is_rest):
            target -= 1
        if 0 <= target < len(events) and events[target].row is not None and not events[target].is_rest:
            events[target].phrase_break = not getattr(events[target], "phrase_break", False)
            self.score_modified.emit()
            self.update()
        return
    elif key == Qt.Key_Period:
        self.toggle_dotted()
        self.sync_cursor_state()
    elif key in (Qt.Key_Plus, Qt.Key_Equal):
        self.change_duration(1)
        self.sync_cursor_state()
    elif key == Qt.Key_Minus:
        self.change_duration(-1)
        self.sync_cursor_state()
    elif Qt.Key_1 <= key <= Qt.Key_8:
        tube_num = key - Qt.Key_0
        row_map = self.get_tuning().get(self.cursor_row, {})
        if tube_num in row_map:
            existing = events[self.cursor_col]
            dur = existing.duration if (existing.row is not None or existing.is_rest) else self.get_current_duration_val()
            events[self.cursor_col] = NoteEvent(
                self.cursor_row, tube_num, dur, self.current_dotted,
                existing.phrase_break, is_rest=False,
                triplet=getattr(self, "current_triplet", False)
            )
            self.normalize_magnetic()
            self.note_triggered.emit(row_map[tube_num][1], self.cursor_row, tube_num)
            if self.cursor_col < len(self.track.events) - 1:
                self.cursor_col += 1
            self.sync_cursor_state()
            self.update()
    elif key in (Qt.Key_Delete, Qt.Key_Backspace):
        m_st = getattr(self, "sel_m_start", None)
        m_en = getattr(self, "sel_m_end", None)
        if m_st is not None and m_en is not None:
            measures = self.build_measures()
            s_min, s_max = min(m_st, m_en), max(m_st, m_en)
            to_del = []
            for m_idx in range(s_min, min(s_max + 1, len(measures))):
                for ev_i, ev_obj, _ in measures[m_idx][0]:
                    if ev_obj.row is not None or ev_obj.is_rest:
                        to_del.append(ev_i)
            for ev_i in sorted(to_del, reverse=True):
                if ev_i < len(events) - 1:
                    events.pop(ev_i)
            self.sel_m_start = self.sel_m_end = None
            self.select_mode = False
            self.normalize_magnetic()
            self.cursor_col = min(self.cursor_col, len(self.track.events) - 1)
        elif (mods & Qt.ShiftModifier) and len(events) > 1 and self.cursor_col < len(events) - 1:
            events.pop(self.cursor_col)
            self.normalize_magnetic()
            self.cursor_col = min(self.cursor_col, len(self.track.events) - 1)
        elif self.cursor_col < len(events) - 1:
            ev_curr = events[self.cursor_col]
            if self.cursor_col == len(events) - 2:
                events.pop(self.cursor_col)
                self.normalize_magnetic()
                self.cursor_col = len(self.track.events) - 1
            elif ev_curr.row is not None:
                ev_curr._saved_row = ev_curr.row
                ev_curr._saved_tube = ev_curr.tube
                ev_curr.row = None
                ev_curr.tube = None
                ev_curr.is_rest = True
                ev_curr.tied = False
                ev_curr.glissando = False
                if self.cursor_col > 0:
                    events[self.cursor_col - 1].tied = False
            elif ev_curr.is_rest:
                events.pop(self.cursor_col)
                self.normalize_magnetic()
                self.cursor_col = min(self.cursor_col, len(self.track.events) - 1)
        self.sync_cursor_state()
        self.update()

ScoreCanvas.keyPressEvent = _master_key_press

def _clean_shift_selected_note(self, delta):
    events = self.track.events
    target_idx = self.cursor_col
    if (events[target_idx].row is None or events[target_idx].is_rest) and target_idx > 0:
        target_idx -= 1
    ev = events[target_idx]
    if ev.row is None or ev.is_rest:
        return

    tuning = self.get_tuning()
    # Ordenar todos los tubos disponibles de grave a agudo por su paso diatonico (step)
    all_tubes = []
    for r_name in ("arka", "ira"):
        for t_num, (_, midi_v, step_v) in tuning.get(r_name, {}).items():
            all_tubes.append((step_v, midi_v, r_name, t_num))
    all_tubes.sort(key=lambda x: (x[0], x[1]))

    curr_pos = None
    for i, (_, _, r_n, t_n) in enumerate(all_tubes):
        if r_n == ev.row and t_n == ev.tube:
            curr_pos = i
            break

    if curr_pos is not None:
        new_pos = max(0, min(len(all_tubes) - 1, curr_pos + delta))
        if new_pos != curr_pos:
            _, new_midi, new_row, new_tube = all_tubes[new_pos]
            ev.row = new_row
            ev.tube = new_tube
            self.cursor_col = target_idx
            self.cursor_row = new_row
            self.note_triggered.emit(new_midi, new_row, new_tube)
            self.score_modified.emit()
            self.update()

ScoreCanvas.shift_selected_note = _clean_shift_selected_note

def _get_accidental_glyph(note_name, key_sig):
    # Extrae la nota base (Do, Re, Mi, Fa, Sol, La, Si) y si trae # o b
    base = "".join(ch for ch in note_name if ch.isalpha() and ch not in ("b",))
    if note_name.startswith("Sib"):
        base = "Si"
    elif note_name.startswith("Mib"):
        base = "Mi"
    elif note_name.startswith("Lab"):
        base = "La"

    has_sharp = "#" in note_name
    has_flat = (len(note_name) > 2 and note_name[len(base)] == "b")

    sig_sharps = {"1#": {"Fa"}}.get(key_sig, set())
    sig_flats = {"1b": {"Si"}, "3b": {"Si", "Mi", "La"}}.get(key_sig, set())

    if has_sharp and base not in sig_sharps:
        return "♯"
    if has_flat and base not in sig_flats:
        return "♭"
    if not has_sharp and not has_flat and (base in sig_sharps or base in sig_flats):
        return "♮"
    return ""

_prev_overlay_acc = ScoreCanvas.render_overlays
def _overlay_with_accidentals(self, painter):
    _prev_overlay_acc(self, painter)
    tuning = self.get_tuning()
    ks = tuning.get("key_sig")
    coords = getattr(self, "note_coords", {})
    events = self.track.events
    painter.setPen(QColor("#111111"))
    painter.setFont(QFont("DejaVu Sans", 13, QFont.Bold))
    for idx, (xc, ny, _, _) in coords.items():
        if idx < len(events):
            ev = events[idx]
            if ev.row in tuning and ev.tube in tuning[ev.row]:
                n_name = tuning[ev.row][ev.tube][0]
                acc = _get_accidental_glyph(n_name, ks)
                if acc:
                    painter.drawText(int(xc - 18), int(ny + 5), acc)

ScoreCanvas.render_overlays = _overlay_with_accidentals

ScoreCanvas.split_selected_event = split_selected_event


def _nearest_tube_for_y(canvas, local_y):
    tuning = canvas.get_tuning()
    best = None
    best_dist = 9999.0
    for r_name in ("arka", "ira"):
        for t_num, info in tuning.get(r_name, {}).items():
            n_name, midi_val, raw_step = info
            v_step = canvas.get_visual_step(raw_step)
            ny = canvas.step_to_y(v_step, 0)
            dist = abs(local_y - ny)
            if dist < best_dist:
                best_dist = dist
                best = (r_name, t_num, n_name, v_step, ny)
    return best if best_dist <= 16.0 else None

_prev_mouse_move_hg = ScoreCanvas.mouseMoveEvent
def _mouse_move_with_hover_guide(self, event):
    x = event.position().x()
    y = event.position().y()
    sys_h = self.get_system_height(True)
    sys_idx = int(y // sys_h)
    y_off = sys_idx * sys_h
    local_y = y - y_off
    valid_y_offs = {yo for _, _, yo, _ in getattr(self, "measure_boxes", [])}
    if y_off not in valid_y_offs:
        self._hover_guide = None
        self.update()
        _prev_mouse_move_hg(self, event)
        return

    if getattr(self, "select_mode", False) or getattr(self, "rest_mode", False) or getattr(self, "eraser_mode", False) or getattr(self, "erase_block_mode", False):
        self._hover_guide = None
        self.update()
        _prev_mouse_move_hg(self, event)
        return

    over_existing = False
    for idx_e, (xl, xr, ey_off) in getattr(self, "event_rects", {}).items():
        if ey_off == y_off and (xl - 2) <= x <= (xr + 2):
            ev_obj = self.track.events[idx_e]
            if ev_obj.row is not None or ev_obj.is_rest:
                over_existing = True
                break

    staff_min_y = self.staff_top - 36
    staff_max_y = self.staff_top + 4 * self.line_spacing + 36
    if not over_existing and x >= self.left_margin and staff_min_y <= local_y <= staff_max_y:
        hit = _nearest_tube_for_y(self, local_y)
        if hit:
            r_name, t_num, n_name, v_step, rel_ny = hit
            self._hover_guide = (x, y_off + rel_ny, y_off, v_step, r_name, t_num, n_name)
        else:
            self._hover_guide = None
    else:
        self._hover_guide = None
    self.update()
    _prev_mouse_move_hg(self, event)

ScoreCanvas.mouseMoveEvent = _mouse_move_with_hover_guide

_prev_overlay_hg = ScoreCanvas.render_overlays
def _overlay_with_hover_guide(self, painter):
    _prev_overlay_hg(self, painter)
    if getattr(self, "select_mode", False) or getattr(self, "rest_mode", False) or getattr(self, "eraser_mode", False) or getattr(self, "erase_block_mode", False):
        return
    hg = getattr(self, "_hover_guide", None)
    if not hg:
        return
    hx, hy, y_off, step, r_name, t_num, n_name = hg
    painter.save()
    painter.setPen(QPen(QColor(25, 118, 210, 190), 1.5))
    if step <= 0:
        for s_line in range(0, step - 1, -2):
            ly = int(self.step_to_y(s_line, y_off))
            painter.drawLine(int(hx - 11), ly, int(hx + 11), ly)
    elif step >= 12:
        for s_line in range(12, step + 1, 2):
            ly = int(self.step_to_y(s_line, y_off))
            painter.drawLine(int(hx - 11), ly, int(hx + 11), ly)
    painter.setPen(QPen(QColor("#1565C0"), 1.6))
    painter.setBrush(QColor(33, 150, 243, 110))
    painter.drawEllipse(QPointF(hx, hy), 5.5, 4.2)
    row_lbl = "Arka" if r_name == "arka" else "Ira"
    tag = f"{n_name} ({row_lbl} {t_num})"
    painter.setFont(QFont("Sans", 8, QFont.Bold))
    tx = int(hx + 10)
    ty = int(hy - 14)
    painter.fillRect(QRectF(tx - 2, ty - 2, len(tag) * 6 + 6, 14), QColor(38, 50, 56, 215))
    painter.setPen(QColor("#FFFFFF"))
    painter.drawText(QRectF(tx + 1, ty - 2, len(tag) * 6 + 4, 14), Qt.AlignVCenter, tag)
    painter.restore()

ScoreCanvas.render_overlays = _overlay_with_hover_guide

def _set_eraser_mode(self, active):
    self.eraser_mode = bool(active)
    if self.eraser_mode:
        self.erase_block_mode = False
        self.select_mode = False
        self._hover_guide = None
        self.setCursor(Qt.PointingHandCursor)
    else:
        self.unsetCursor()
    if hasattr(self, "on_tool_modes_changed"):
        self.on_tool_modes_changed()
    self.update()

def _set_erase_block_mode(self, active):
    self.erase_block_mode = bool(active)
    if self.erase_block_mode:
        self.eraser_mode = False
        self.select_mode = False
        self._hover_guide = None
        self.setCursor(Qt.PointingHandCursor)
    else:
        self.unsetCursor()
    if hasattr(self, "on_tool_modes_changed"):
        self.on_tool_modes_changed()
    self.update()

ScoreCanvas.set_eraser_mode = _set_eraser_mode
ScoreCanvas.set_erase_block_mode = _set_erase_block_mode

_prev_press_eraser = ScoreCanvas.mousePressEvent
def _mouse_press_with_erasers(self, event):
    x, y = event.position().x(), event.position().y()
    sys_h = self.get_system_height(True)
    events = self.track.events
    if getattr(self, "erase_block_mode", False):
        hit_m = next((i for i, (l, r, yo, _) in enumerate(getattr(self, "measure_boxes", [])) if l <= x <= r and yo <= y < yo + sys_h), None)
        if hit_m is not None:
            measures = self.build_measures()
            if hit_m < len(measures):
                to_del = [ei for ei, eo, _ in measures[hit_m][0] if eo.row is not None or eo.is_rest]
                if to_del:
                    for ei in sorted(to_del, reverse=True):
                        if ei < len(events) - 1: events.pop(ei)
                    self.normalize_magnetic()
                    self.cursor_col = min(self.cursor_col, len(self.track.events) - 1)
                    self.sync_cursor_state(); self.score_modified.emit(); self.update()
        else:
            self.set_erase_block_mode(False)
        return
    if getattr(self, "eraser_mode", False):
        hit_idx = next((ie for ie, (xl, xr, yo) in getattr(self, "event_rects", {}).items() if (xl - 2) <= x <= (xr + 2) and yo <= y < yo + sys_h and ie < len(events) - 1), None)
        if hit_idx is not None:
            ev_c = events[hit_idx]
            if ev_c.row is not None:
                ev_c._saved_row, ev_c._saved_tube = ev_c.row, ev_c.tube
                ev_c.row = ev_c.tube = None; ev_c.is_rest = True; ev_c.tied = ev_c.glissando = False
                if hit_idx > 0: events[hit_idx - 1].tied = False
                self.cursor_col = hit_idx
            elif ev_c.is_rest:
                events.pop(hit_idx); self.normalize_magnetic()
                self.cursor_col = min(hit_idx, len(self.track.events) - 1)
            self.sync_cursor_state(); self.score_modified.emit(); self.update()
        else:
            self.set_eraser_mode(False)
        return
    _prev_press_eraser(self, event)

ScoreCanvas.mousePressEvent = _mouse_press_with_erasers

_prev_key_eraser = ScoreCanvas.keyPressEvent
def _key_with_eraser(self, event):
    if event.key() == Qt.Key_Escape:
        if getattr(self, "eraser_mode", False) or getattr(self, "erase_block_mode", False):
            self.set_eraser_mode(False); self.set_erase_block_mode(False); return
        if getattr(self, "select_mode", False) or getattr(self, "paste_mode", False):
            self.select_mode = False; self.paste_mode = False; self.sel_m_start = self.sel_m_end = None
            if hasattr(self, "on_tool_modes_changed"): self.on_tool_modes_changed()
            self.update(); return
    if event.key() == Qt.Key_E and not (event.modifiers() & Qt.ControlModifier):
        self.set_eraser_mode(not getattr(self, "eraser_mode", False)); return
    _prev_key_eraser(self, event)

ScoreCanvas.keyPressEvent = _key_with_eraser
