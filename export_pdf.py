import os
from PySide6.QtWidgets import (
    QFileDialog, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QRadioButton, QButtonGroup, QDialogButtonBox, QMessageBox
)
from PySide6.QtGui import QPainter, QPageSize, QPageLayout, QFont, QColor, QPen
from PySide6.QtCore import Qt, QMarginsF
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from config import NoteEvent

def _ask_export_options(parent, tracks, active_idx):
    dlg = QDialog(parent)
    dlg.setWindowTitle("Opciones de Exportación PDF (A4)")
    lay = QVBoxLayout(dlg)

    lay.addWidget(QLabel("<b>1. ¿Qué deseas exportar?</b>"))
    grp_scope = QButtonGroup(dlg)
    rb_single = QRadioButton("Una pista individual:")
    rb_single.setChecked(True)
    combo_track = QComboBox()
    for i, t in enumerate(tracks):
        combo_track.addItem(f"{i + 1}. {t.name} [{getattr(t, 'register_name', 'Siku (Malta)')}]")
    combo_track.setCurrentIndex(active_idx)
    rb_single.toggled.connect(combo_track.setEnabled)

    rb_all_sep = QRadioButton("Todas las pistas (archivos PDF separados en una carpeta)")
    rb_tropa = QRadioButton("Partitura General de Tropa (todos los instrumentos juntos)")

    grp_scope.addButton(rb_single)
    grp_scope.addButton(rb_all_sep)
    grp_scope.addButton(rb_tropa)

    lay.addWidget(rb_single)
    lay.addWidget(combo_track)
    lay.addWidget(rb_all_sep)
    lay.addWidget(rb_tropa)

    lay.addWidget(QLabel("<br><b>2. Formato de notación:</b>"))
    grp_fmt = QButtonGroup(dlg)
    rb_both = QRadioButton("Tablatura (Arka / Ira) + Pentagrama")
    rb_both.setChecked(True)
    rb_tab = QRadioButton("Solo Tablatura compacta (números y diagonales)")
    grp_fmt.addButton(rb_both)
    grp_fmt.addButton(rb_tab)
    lay.addWidget(rb_both)
    lay.addWidget(rb_tab)

    lay.addWidget(QLabel("<br><b>3. Orientación de hoja A4:</b>"))
    grp_ori = QButtonGroup(dlg)
    ori_row = QHBoxLayout()
    rb_land = QRadioButton("Horizontal (Apaisado)")
    rb_port = QRadioButton("Vertical (Retrato)")
    rb_land.setChecked(True)
    grp_ori.addButton(rb_land)
    grp_ori.addButton(rb_port)
    ori_row.addWidget(rb_land)
    ori_row.addWidget(rb_port)
    lay.addLayout(ori_row)

    # Si es Tropa y hay mas de 5 pistas, forzar orientacion Vertical
    def _enforce_orientation():
        if rb_tropa.isChecked() and len(tracks) > 5:
            rb_port.setChecked(True)
            rb_land.setEnabled(False)
            rb_land.setToolTip("Con más de 5 pistas, Tropa solo permite orientación Vertical.")
        else:
            rb_land.setEnabled(True)
            rb_land.setToolTip("")

    rb_tropa.toggled.connect(_enforce_orientation)
    rb_single.toggled.connect(_enforce_orientation)
    rb_all_sep.toggled.connect(_enforce_orientation)

    btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    btns.accepted.connect(dlg.accept)
    btns.rejected.connect(dlg.reject)
    lay.addWidget(btns)

    if dlg.exec() != QDialog.Accepted:
        return None

    scope = "tropa" if rb_tropa.isChecked() else ("all_sep" if rb_all_sep.isChecked() else "single")
    return scope, combo_track.currentIndex(), rb_both.isChecked(), rb_land.isChecked()

def _render_single_track_pdf(canvas, track, file_path, include_staff, is_landscape=False):
    orig_track = canvas.track
    canvas.track = track

    printer = QPrinter(QPrinter.ScreenResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(file_path)
    printer.setPageSize(QPageSize(QPageSize.A4))
    printer.setPageOrientation(QPageLayout.Landscape if is_landscape else QPageLayout.Portrait)
    printer.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter)

    painter = QPainter(printer)
    page_rect = printer.pageRect(QPrinter.DevicePixel)
    logical_w = 1350.0 if is_landscape else 1000.0
    scale = page_rect.width() / logical_w
    painter.scale(scale, scale)

    painter.setPen(QColor("#111111"))
    painter.setFont(QFont("Sans", 15, QFont.Bold))
    reg = getattr(track, "register_name", "Siku (Malta)")
    painter.drawText(20, 28, f"ZampoTab - {track.name} ({reg} | {track.tuning_name})")

    painter.translate(0, 48)
    canvas.draw_score(painter, logical_w, print_mode=True, include_staff=include_staff)
    painter.end()
    canvas.track = orig_track

def _slice_track_measures(canvas, track, start_m, end_m):
    orig_t = canvas.track
    canvas.track = track
    measures = canvas.build_measures()
    canvas.track = orig_t

    sub = type(track)(track.name, track.color, track.tuning_name, track.tube_layout, getattr(track, "register_name", "Siku (Malta)"))
    sub.custom_map = track.custom_map
    sub.overrides = track.overrides
    sub.time_sigs = {1: (4, 4)}
    sub.events = []

    for m_idx in range(start_m, end_m):
        if m_idx < len(measures):
            added = False
            for _, ev, _ in measures[m_idx][0]:
                if ev.row is not None or ev.is_rest:
                    sub.events.append(ev)
                    added = True
            if not added:
                sub.events.append(NoteEvent(None, None, 4.0, False, False, is_rest=True))
        else:
            sub.events.append(NoteEvent(None, None, 4.0, False, False, is_rest=True))
    return sub

def _render_tropa_orchestra_pdf(canvas, tracks, file_path, include_staff=True, is_landscape=True):
    orig_track = canvas.track
    orig_pack = canvas.pack_systems
    if len(tracks) > 5:
        is_landscape = False

    printer = QPrinter(QPrinter.ScreenResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(file_path)
    printer.setPageSize(QPageSize(QPageSize.A4))
    printer.setPageOrientation(QPageLayout.Landscape if is_landscape else QPageLayout.Portrait)
    printer.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter)

    painter = QPainter(printer)
    try:
        page_rect = printer.pageRect(QPrinter.DevicePixel)
        max_measures = 1
        for tr in tracks:
            canvas.track = tr
            max_measures = max(max_measures, len(canvas.build_measures()))

        bars_per_sys = (4 if is_landscape else 3) if include_staff else (6 if is_landscape else 4)
        lane_h = (canvas.get_system_height(True) + 22) if include_staff else 112.0
        group_h = len(tracks) * lane_h + 18.0

        uniform_bar_w = 240.0 if include_staff else 140.0
        for m_start in range(0, max_measures, bars_per_sys):
            m_end = min(max_measures, m_start + bars_per_sys)
            for tr in tracks:
                sub_tr = _slice_track_measures(canvas, tr, m_start, m_end)
                canvas.track = sub_tr
                for me, _ in canvas.build_measures():
                    uniform_bar_w = max(uniform_bar_w, len(me) * 36.0 + 24.0)

        base_logical_w = canvas.left_margin + 30.0 + bars_per_sys * uniform_bar_w
        scale_x = page_rect.width() / base_logical_w
        scale_y = (page_rect.height() - 45) / max(group_h + 30, 1.0)
        scale = min(scale_x, scale_y) if (group_h * scale_x > page_rect.height() - 45) else scale_x
        painter.scale(scale, scale)

        logical_w = page_rect.width() / scale
        max_logical_h = page_rect.height() / scale

        def _aligned_pack_systems(measures, usable_w):
            sys_items = [(idx_m + 1, m_ev, tot_b, uniform_bar_w, False) for idx_m, (m_ev, tot_b) in enumerate(measures)]
            return [sys_items] if sys_items else []

        canvas.pack_systems = _aligned_pack_systems

        painter.setPen(QColor("#111111"))
        painter.setFont(QFont("Sans", 15, QFont.Bold))
        sub_title = "Partitura General de Tropa" if include_staff else "Tablatura General de Tropa"
        painter.drawText(20, 26, f"ZampoTab - {sub_title}")

        curr_y = 48.0
        for m_start in range(0, max_measures, bars_per_sys):
            m_end = min(max_measures, m_start + bars_per_sys)
            if curr_y + group_h > max_logical_h and curr_y > 60:
                printer.newPage()
                curr_y = 20.0

            painter.setPen(QPen(QColor("#111111"), 2.5))
            painter.drawLine(10, int(curr_y + 8), 10, int(curr_y + group_h - 14))
            painter.drawLine(10, int(curr_y + 8), 20, int(curr_y + 8))
            painter.drawLine(10, int(curr_y + group_h - 14), 20, int(curr_y + group_h - 14))

            for idx, tr in enumerate(tracks):
                sub_tr = _slice_track_measures(canvas, tr, m_start, m_end)
                canvas.track = sub_tr
                y_lane = curr_y + idx * lane_h

                painter.setPen(QColor("#111111"))
                painter.setFont(QFont("Sans", 10, QFont.Bold))
                reg = getattr(tr, "register_name", "Siku (Malta)")
                painter.drawText(24, int(y_lane + 14), f"{idx + 1}. {tr.name} — {reg} [{tr.tube_layout}]  (Compases {m_start + 1}–{m_end})")

                painter.save()
                painter.translate(0, y_lane + 18)
                canvas.draw_score(painter, logical_w, print_mode=True, include_staff=include_staff)
                painter.restore()

            curr_y += group_h + 14.0
    finally:
        painter.end()
        canvas.pack_systems = orig_pack
        canvas.track = orig_track
        canvas.update()

def export_to_pdf(parent, canvas):
    tracks = getattr(parent, "tracks", [canvas.track])
    active_idx = getattr(parent, "active_track_idx", 0)
    opts = _ask_export_options(parent, tracks, active_idx)
    if opts is None:
        return

    scope, chosen_idx, include_staff, is_landscape = opts
    if scope == "single":
        tr = tracks[chosen_idx]
        default_name = f"{tr.name.replace(' ', '_')}.pdf"
        path, _ = QFileDialog.getSaveFileName(parent, "Exportar Pista a PDF", default_name, "PDF (*.pdf)")
        if path:
            if not path.endswith(".pdf"):
                path += ".pdf"
            _render_single_track_pdf(canvas, tr, path, include_staff, is_landscape)
            QMessageBox.information(parent, "Exportación completada", f"PDF guardado en:\n{path}")
    elif scope == "all_sep":
        folder = QFileDialog.getExistingDirectory(parent, "Seleccionar carpeta para guardar los PDFs")
        if folder:
            for i, tr in enumerate(tracks):
                safe_name = f"{i + 1:02d}_{tr.name.replace(' ', '_')}.pdf"
                _render_single_track_pdf(canvas, tr, os.path.join(folder, safe_name), include_staff, is_landscape)
            QMessageBox.information(parent, "Exportación completada", f"Se exportaron {len(tracks)} archivos PDF en:\n{folder}")
    elif scope == "tropa":
        def_name = "Partitura_Tropa.pdf" if include_staff else "Tablatura_Tropa.pdf"
        path, _ = QFileDialog.getSaveFileName(parent, "Exportar Tropa a PDF", def_name, "PDF (*.pdf)")
        if path:
            if not path.endswith(".pdf"):
                path += ".pdf"
            _render_tropa_orchestra_pdf(canvas, tracks, path, include_staff, is_landscape)
            QMessageBox.information(parent, "Exportación completada", f"PDF de Tropa guardado en:\n{path}")

def print_score(parent, canvas):
    printer = QPrinter(QPrinter.ScreenResolution)
    dialog = QPrintDialog(printer, parent)
    if dialog.exec() != QPrintDialog.Accepted:
        return
    painter = QPainter(printer)
    page_rect = printer.pageRect(QPrinter.DevicePixel)
    logical_w = 1000.0
    scale = page_rect.width() / logical_w
    painter.scale(scale, scale)
    canvas.draw_score(painter, logical_w, print_mode=True, include_staff=True)
    painter.end()
