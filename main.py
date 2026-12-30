import sys
import os
import json
import copy
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget,
    QToolBar, QComboBox, QLabel, QPushButton, QScrollArea, QInputDialog, QFileDialog, QSpinBox, QMessageBox, QDialog, QFormLayout, QDialogButtonBox, QTextBrowser
)
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QFont, QAction, QShortcut, QKeySequence, QPixmap, QPainter, QIcon, QColor, QPen, QPolygonF
from PySide6.QtCore import QPointF
from config import TUNINGS, DURATIONS, TRACK_COLORS, SIKU_REGISTERS, Track, NoteEvent
from score_canvas import ScoreCanvas
from panflute_widget import PanFluteWidget
from export_pdf import export_to_pdf, print_score
from audio_engine import SoundEngine
from track_panel import TrackRowWidget
from tropa_view import TropaViewWidget
from splash_screen import ZampoSplashScreen

def make_metronome_icon():
    pix = QPixmap(24, 24)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#5D4037"))
    p.setPen(QPen(QColor("#3E2723"), 1.5))
    body = QPolygonF([QPointF(6, 21), QPointF(18, 21), QPointF(14, 3), QPointF(10, 3)])
    p.drawPolygon(body)
    p.setPen(QPen(QColor("#FFD54F"), 2.0))
    p.drawLine(12, 19, 18, 6)
    p.setBrush(QColor("#FF7043"))
    p.setPen(QColor("#BF360C"))
    p.drawRect(14, 8, 4, 3)
    p.end()
    return QIcon(pix)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ZampoTab - Editor de Tablaturas para Siku")
        self.resize(1240, 700)

        self.audio = SoundEngine()
        self.is_playing = False
        self.play_tick = 0
        self.active_notes = {}

        self.play_timer = QTimer(self)
        self.play_timer.timeout.connect(self.on_playback_step)

        first_color = next(iter(TRACK_COLORS))
        first_track = Track("Malta", first_color)
        self.tracks = [first_track]
        self.deleted_tracks_stack = []
        self.active_track_idx = 0
        self.current_file_path = None
        self.is_dirty = False
        self.recent_cfg = os.path.expanduser("~/.zampotab_recent.json")

        menubar = self.menuBar()
        file_menu = menubar.addMenu("Archivo")
        act_new = QAction("Nuevo proyecto", self)
        act_new.setShortcut("Ctrl+N")
        act_new.triggered.connect(self.new_project)
        act_open = QAction("Abrir proyecto (.ztab)...", self)
        act_open.setShortcut("Ctrl+O")
        act_open.triggered.connect(self.load_project)
        self.recent_menu = file_menu.addMenu("Abrir recientes")
        act_save = QAction("Guardar", self)
        act_save.setShortcut("Ctrl+S")
        act_save.triggered.connect(self.save_project)
        act_save_as = QAction("Guardar como...", self)
        act_save_as.setShortcut("Ctrl+Shift+S")
        act_save_as.triggered.connect(self.save_project_as)
        act_pdf = QAction("Exportar a PDF...", self)
        act_pdf.triggered.connect(lambda: export_to_pdf(self, self.canvas))
        act_print = QAction("Imprimir...", self)
        act_print.triggered.connect(lambda: print_score(self, self.canvas))
        file_menu.addAction(act_new)
        file_menu.addAction(act_open)
        file_menu.addMenu(self.recent_menu)
        file_menu.addSeparator()
        file_menu.addActions([act_save, act_save_as])
        file_menu.addSeparator()
        file_menu.addActions([act_pdf, act_print])
        file_menu.addSeparator()
        act_exit = QAction("Salir", self)
        act_exit.setShortcut("Ctrl+Q")
        act_exit.triggered.connect(self.close)
        file_menu.addAction(act_exit)
        self.refresh_recent_menu()

        edit_menu = menubar.addMenu("Edición")
        act_undo = QAction("↶ Deshacer (Ctrl+Z)", self)
        act_undo.triggered.connect(lambda: (self.clear_erasers(), self.global_undo()))
        act_redo = QAction("↷ Rehacer (Ctrl+Y)", self)
        act_redo.triggered.connect(lambda: (self.clear_erasers(), self.canvas.redo()))
        act_copy_rng = QAction("Copiar rango de compases...", self)
        act_copy_rng.triggered.connect(self.dialog_copy_range)
        act_paste_bar = QAction("Pegar a partir de compás...", self)
        act_paste_bar.triggered.connect(self.dialog_paste_at_measure)
        edit_menu.addActions([act_undo, act_redo])
        edit_menu.addSeparator()
        edit_menu.addActions([act_copy_rng, act_paste_bar])

        view_menu = menubar.addMenu("Ver")
        act_v_edit = QAction("Vista de edición", self)
        act_v_edit.triggered.connect(lambda: (self.btn_tropa_view.setChecked(False), self.toggle_tropa_view(False)))
        act_v_tropa = QAction("Vista de tropa", self)
        act_v_tropa.triggered.connect(lambda: (self.btn_tropa_view.setChecked(True), self.toggle_tropa_view(True)))
        act_reset_tb = QAction("Restablecer herramientas", self)
        act_reset_tb.triggered.connect(self.reset_toolbars)
        view_menu.addActions([act_v_edit, act_v_tropa])
        view_menu.addSeparator()
        view_menu.addAction(act_reset_tb)

        track_menu = menubar.addMenu("Pista")
        act_t_add = QAction("Agregar pista...", self)
        act_t_add.triggered.connect(self.add_new_track)
        act_t_dup = QAction("Duplicar pista actual", self)
        act_t_dup.triggered.connect(self.duplicate_current_track)
        act_t_split = QAction("🔀 Trenzado de dos músicos (Arka / Ira)...", self)
        act_t_split.triggered.connect(self.split_trenzada_two_musicians)
        act_t_rem = QAction("Quitar pista(s)...", self)
        act_t_rem.triggered.connect(self.remove_tracks_dialog)
        track_menu.addActions([act_t_add, act_t_dup, act_t_split])
        track_menu.addSeparator()
        track_menu.addAction(act_t_rem)

        play_menu = menubar.addMenu("Reproducción")
        act_p_toggle = QAction("Reproducir / Pausar (Espacio)", self)
        act_p_toggle.triggered.connect(self.toggle_playback)
        act_p_stop = QAction("Detener", self)
        act_p_stop.triggered.connect(self.stop_playback)
        act_sf2 = QAction("Cargar SoundFont (.sf2)...", self)
        act_sf2.triggered.connect(self.choose_soundfont)
        act_sf2_def = QAction("Restaurar SoundFont por defecto", self)
        act_sf2_def.triggered.connect(self.restore_default_soundfont)
        play_menu.addActions([act_p_toggle, act_p_stop])
        play_menu.addSeparator()
        play_menu.addActions([act_sf2, act_sf2_def])

        help_menu = menubar.addMenu("Ayuda")
        act_guide = QAction("📖 Guía de uso y atajos...", self)
        act_guide.triggered.connect(self.show_user_guide)
        act_about = QAction("ℹ️ Acerca de ZampoTab...", self)
        act_about.triggered.connect(self.show_about_dialog)
        help_menu.addActions([act_guide, act_about])

        # --- FILA 1: Reproductor, Visor Digital, Metronomo, Tempo y Edicion ---
        self.tb_play = QToolBar("Reproductor", self)
        self.tb_play.setMovable(True)

        act_tb_new = QAction("📄", self)
        act_tb_new.setToolTip("Nuevo proyecto (Ctrl+N)")
        act_tb_new.triggered.connect(self.new_project)
        act_tb_open = QAction("📂", self)
        act_tb_open.setToolTip("Abrir proyecto (.ztab) (Ctrl+O)")
        act_tb_open.triggered.connect(self.load_project)
        act_tb_save = QAction("💾", self)
        act_tb_save.setToolTip("Guardar proyecto (Ctrl+S)")
        act_tb_save.triggered.connect(self.save_project)
        self.tb_play.addActions([act_tb_new, act_tb_open, act_tb_save])
        self.tb_play.addSeparator()

        act_start = QAction("⏮", self)
        act_start.setToolTip("Ir al inicio")
        act_start.triggered.connect(self.rewind_playback)

        self.act_play = QAction("▶", self)
        self.act_play.setToolTip("Reproducir / Pausar (Espacio)")
        self.act_play.triggered.connect(self.toggle_playback)
        self.space_shortcut = QShortcut(QKeySequence("Space"), self)
        self.space_shortcut.activated.connect(self.toggle_playback)

        act_stop = QAction("⏹", self)
        act_stop.setToolTip("Detener")
        act_stop.triggered.connect(self.stop_playback)

        self.tb_play.addActions([act_start, self.act_play, act_stop])
        self.tb_play.addSeparator()

        # Visor digital LED de Compas : Tiempo
        self.lcd_label = QLabel(" 001 : 1 ")
        self.lcd_label.setToolTip("Compás actual : Tiempo")
        self.lcd_label.setFont(QFont("Monospace", 13, QFont.Bold))
        self.lcd_label.setStyleSheet(
            "background-color: #1B2631; color: #00E676; border: 1px solid #455A64;"
            "border-radius: 4px; padding: 2px 6px;"
        )
        self.tb_play.addWidget(self.lcd_label)
        self.tb_play.addSeparator()

        # Boton de Metronomo
        self.btn_metro = QPushButton()
        self.btn_metro.setIcon(make_metronome_icon())
        self.btn_metro.setCheckable(True)
        self.btn_metro.setToolTip("Activar / Desactivar Metrónomo")
        self.btn_metro.setFixedSize(32, 28)
        self.btn_metro.setStyleSheet("QPushButton:checked { background-color: #FFE082; border: 1px solid #F57F17; border-radius: 4px; }")
        self.tb_play.addWidget(self.btn_metro)

        self.btn_countin = QPushButton("1·2·3")
        self.btn_countin.setCheckable(True)
        self.btn_countin.setToolTip("Cuenta atrás de 1 compás antes de reproducir")
        self.btn_countin.setFixedSize(44, 28)
        self.btn_countin.setFont(QFont("Sans", 9, QFont.Bold))
        self.btn_countin.setStyleSheet("QPushButton:checked { background-color: #B3E5FC; border: 1px solid #0288D1; border-radius: 4px; color: #111111; }")
        self.tb_play.addWidget(self.btn_countin)

        self.addToolBar(self.tb_play)

        self.tb_tempo = QToolBar("Tempo", self)
        self.tb_tempo.setMovable(True)
        self.tb_tempo.addWidget(QLabel(" Tempo (BPM): "))
        self.bpm_spin = QSpinBox()
        self.bpm_spin.setRange(40, 240)
        self.bpm_spin.setValue(110)
        self.bpm_spin.valueChanged.connect(lambda _: self.mark_dirty())
        self.tb_tempo.addWidget(self.bpm_spin)
        self.addToolBar(self.tb_tempo)

        self.tb_edit = QToolBar("Edición y Selección", self)
        self.tb_edit.setMovable(True)
        act_undo = QAction("↶ Deshacer (Ctrl+Z)", self)
        act_undo.triggered.connect(self.global_undo)
        act_redo = QAction("↷ Rehacer (Ctrl+Y)", self)
        act_redo.triggered.connect(lambda: self.canvas.redo())
        act_up = QAction("▲ Subir nota (W)", self)
        act_up.triggered.connect(lambda: (self.clear_erasers(), self.canvas.shift_selected_note(1)))
        act_down = QAction("▼ Bajar nota (A)", self)
        act_down.triggered.connect(lambda: (self.clear_erasers(), self.canvas.shift_selected_note(-1)))
        self.act_sel = QAction("⬚ Seleccionar bloque", self)
        self.act_sel.setCheckable(True)
        self.act_sel.triggered.connect(lambda: (self.clear_erasers(), self.canvas.toggle_select_mode(), self.sync_tool_modes_ui()))
        self.act_erase_blk = QAction("🗑️ Borrar bloque", self)
        self.act_erase_blk.setCheckable(True)
        self.act_erase_blk.triggered.connect(lambda chk: (self.canvas.set_erase_block_mode(chk), self.canvas.setFocus()))
        self.tb_edit.addActions([act_undo, act_redo])
        self.tb_edit.addSeparator()
        self.tb_edit.addActions([act_up, act_down, self.act_sel, self.act_erase_blk])
        self.addToolBar(self.tb_edit)

        # --- SALTO A FILA 2: Dinamicas, Articulacion y Metrica ---
        self.addToolBarBreak()

        self.tb_music = QToolBar("Articulación y Métrica", self)
        self.tb_music.setMovable(True)
        act_breath = QAction("Corte Respiración (R)", self)
        act_breath.triggered.connect(lambda: (self.clear_erasers(), self.toggle_phrase_break()))
        act_tie = QAction("⌒ Ligar (L)", self)
        act_tie.triggered.connect(lambda: (self.clear_erasers(), self.canvas.toggle_tie()))
        act_gliss = QAction("↗ Barrido (G)", self)
        act_gliss.triggered.connect(lambda: (self.clear_erasers(), self.canvas.toggle_glissando()))
        act_ts = QAction("⏱ Compás (4/4, 2/4...)", self)
        act_ts.triggered.connect(lambda: (self.clear_erasers(), self.ask_time_signature()))
        self.tb_music.addActions([act_breath, act_tie, act_gliss, act_ts])
        self.tb_music.addSeparator()
        act_split_tb = QAction("🔀 Trenzado de dos músicos", self)
        act_split_tb.setToolTip("Separar Arka (Izquierda) e Ira (Derecha) en dos pistas")
        act_split_tb.triggered.connect(self.split_trenzada_two_musicians)
        self.tb_music.addAction(act_split_tb)
        self.tb_music.addSeparator()
        self.btn_tropa_view = QPushButton("🎼 Modo Tropa")
        self.btn_tropa_view.setCheckable(True)
        self.btn_tropa_view.setChecked(False)
        self.btn_tropa_view.setToolTip("Alternar entre Vista de Edición y Vista de Tropa apilada")
        self.btn_tropa_view.setStyleSheet("""
            QPushButton { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #444950, stop:1 #35393F); color: #ECEFF1; border: 1px solid #545B63; border-bottom: 1px solid #22252A; border-radius: 5px; padding: 0px 12px; }
            QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #50565E, stop:1 #3E434A); border-color: #78909C; }
            QPushButton:checked { background-color: #1565C0; color: white; font-weight: bold; border: 1px solid #64B5F6; border-radius: 5px; padding: 0px 12px; }
        """)
        self.btn_tropa_view.clicked.connect(self.toggle_tropa_view)
        self.tb_music.addWidget(self.btn_tropa_view)
        self.tb_music.addSeparator()
        self.lbl_audio_status = QLabel(f"  Audio: {self.audio.backend_name}  ")
        self.tb_music.addWidget(self.lbl_audio_status)
        self.addToolBar(self.tb_music)

        self.view_stack = QStackedWidget()
        self.setCentralWidget(self.view_stack)
        central = QWidget()
        self.view_stack.addWidget(central)
        self.tropa_start_tick = 0
        self.tropa_view = TropaViewWidget()
        self.tropa_view.seek_requested.connect(self.on_tropa_seek)
        self.tropa_view.mix_changed.connect(self.on_track_mute_solo_changed)
        self.view_stack.addWidget(self.tropa_view)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(4, 4, 4, 4)
        mid_layout = QHBoxLayout()

        left_panel = QVBoxLayout()
        grid_pal = QGridLayout()
        grid_pal.setSpacing(3)
        self.note_buttons = list()
        self.rest_buttons = list()

        for idx, (name, _, note_sym, rest_sym) in enumerate(DURATIONS):
            b_note = QPushButton(note_sym)
            b_note.setToolTip(f"Nota {name}")
            b_note.setFixedSize(34, 34)
            b_note.setFont(QFont("Noto Music", 14))
            b_note.clicked.connect(lambda checked, i=idx: self.select_tool(i, False))
            grid_pal.addWidget(b_note, idx, 0)
            self.note_buttons.append(b_note)

            b_rest = QPushButton(rest_sym)
            b_rest.setToolTip(f"Silencio de {name}")
            b_rest.setFixedSize(34, 34)
            b_rest.setFont(QFont("Noto Music", 14))
            b_rest.clicked.connect(lambda checked, i=idx: self.select_tool(i, True))
            grid_pal.addWidget(b_rest, idx, 1)
            self.rest_buttons.append(b_rest)

        left_panel.addLayout(grid_pal)

        dot_trip_row = QHBoxLayout()
        dot_trip_row.setSpacing(3)
        self.btn_dot = QPushButton(".")
        self.btn_dot.setToolTip("Puntillo (tecla .)")
        self.btn_dot.setFixedSize(34, 30)
        self.btn_dot.setFont(QFont("Sans", 15, QFont.Bold))
        self.btn_dot.clicked.connect(self.on_dot_clicked)

        self.btn_triplet = QPushButton("3")
        self.btn_triplet.setToolTip("Tresillo / Triplet (tecla T)")
        self.btn_triplet.setFixedSize(34, 30)
        self.btn_triplet.setFont(QFont("Sans", 11, QFont.Bold, True))
        self.btn_triplet.clicked.connect(self.on_triplet_clicked)

        dot_trip_row.addWidget(self.btn_dot)
        dot_trip_row.addWidget(self.btn_triplet)
        left_panel.addLayout(dot_trip_row)

        self.btn_split = QPushButton("½ Dividir")
        self.btn_split.setToolTip("Divide la nota o silencio seleccionado en dos mitades iguales (tecla D)")
        self.btn_split.setFixedSize(71, 30)
        self.btn_split.setFont(QFont("Sans", 9, QFont.Bold))
        self.btn_split.setStyleSheet("border-radius: 4px;")
        self.btn_split.clicked.connect(lambda: (self.clear_erasers(), self.canvas.split_selected_event(), self.canvas.setFocus()))
        left_panel.addWidget(self.btn_split)
        self.btn_eraser = QPushButton("🧹 Borrador")
        self.btn_eraser.setCheckable(True)
        self.btn_eraser.setToolTip("Borrador (E): 1er clic vuelve silencio; 2do clic borra silencio y corre notas")
        self.btn_eraser.setFixedSize(71, 30)
        self.btn_eraser.setFont(QFont("Sans", 9, QFont.Bold))
        self.btn_eraser.setStyleSheet("QPushButton { border-radius: 4px; } QPushButton:checked { background-color: #D32F2F; color: #FFFFFF; border: 1px solid #FFCDD2; }")
        self.btn_eraser.clicked.connect(lambda chk: (self.canvas.set_eraser_mode(chk), self.canvas.setFocus()))
        left_panel.addWidget(self.btn_eraser)

        pm_row = QHBoxLayout()
        pm_row.setSpacing(3)
        btn_plus = QPushButton("+")
        btn_plus.setFixedSize(34, 28)
        btn_plus.clicked.connect(lambda: self.canvas.change_duration(1))
        btn_minus = QPushButton("-")
        btn_minus.setFixedSize(34, 28)
        btn_minus.clicked.connect(lambda: self.canvas.change_duration(-1))
        pm_row.addWidget(btn_plus)
        pm_row.addWidget(btn_minus)
        left_panel.addLayout(pm_row)
        left_panel.addStretch()
        mid_layout.addLayout(left_panel)
        self.canvas = ScoreCanvas(first_track)
        self.canvas.cursor_changed.connect(self.sync_palette_ui)
        self.canvas.on_tool_modes_changed = self.sync_tool_modes_ui
        self.canvas.note_triggered.connect(self.preview_single_note)
        self.canvas.score_modified.connect(self.mark_dirty)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.canvas)
        self.scroll.setWidgetResizable(True)
        mid_layout.addWidget(self.scroll, stretch=1)

        right_panel = QVBoxLayout()
        self.panflute = PanFluteWidget(first_track)
        self.panflute.tube_retuned.connect(self.canvas.update)
        right_panel.addWidget(self.panflute, stretch=1)

        self.layout_combo = QComboBox()
        self.layout_combo.addItems(["7 tubos Arka / 6 Ira", "8 tubos Arka / 7 Ira"])
        self.layout_combo.currentTextChanged.connect(self.on_layout_changed)
        right_panel.addWidget(self.layout_combo)

        self.tuning_combo = QComboBox()
        self.tuning_combo.addItems(list(TUNINGS.keys()))
        self.tuning_combo.currentTextChanged.connect(self.on_tuning_changed)
        right_panel.addWidget(self.tuning_combo)

        self.register_combo = QComboBox()
        self.register_combo.addItems(list(SIKU_REGISTERS.keys()))
        self.register_combo.setCurrentText("Siku (Malta)")
        self.register_combo.currentTextChanged.connect(self.on_register_changed)
        right_panel.addWidget(self.register_combo)
        mid_layout.addLayout(right_panel)

        main_layout.addLayout(mid_layout, stretch=1)

        tracks_header = QHBoxLayout()
        tracks_label = QLabel("  Pistas:")
        tracks_label.setFont(QFont("Sans", 11, QFont.Bold))
        tracks_header.addWidget(tracks_label)

        btn_add_track = QPushButton("+ Añadir pista")
        btn_add_track.setFixedWidth(130)
        btn_add_track.clicked.connect(self.add_new_track)
        tracks_header.addWidget(btn_add_track)
        tracks_header.addStretch()
        main_layout.addLayout(tracks_header)

        self.tracks_container = QVBoxLayout()
        self.tracks_container.setSpacing(2)
        main_layout.addLayout(self.tracks_container)

        self.refresh_tracks_ui()
        self.sync_palette_ui(2, False, False)
        tb_css = """
            QToolBar { spacing: 4px; padding: 3px 4px; }
            QToolBar QToolButton { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #444950, stop:1 #35393F); color: #ECEFF1; border: 1px solid #545B63; border-bottom: 1px solid #22252A; border-radius: 5px; padding: 0px 9px; }
            QToolBar QToolButton:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #50565E, stop:1 #3E434A); border-color: #78909C; }
            QToolBar QToolButton:pressed { background: #2A2D32; border-top: 1px solid #1A1C1F; border-bottom: 1px solid #4E545C; }
        """
        for tb in (self.tb_play, self.tb_tempo, self.tb_edit, self.tb_music):
            tb.setStyleSheet(tb_css)
            for act in tb.actions():
                if not act.isSeparator():
                    w = tb.widgetForAction(act)
                    if w is not None:
                        w.setFixedHeight(30)

    def get_track_octave_shift(self, track):
        reg = getattr(track, "register_name", "Siku (Malta)")
        return SIKU_REGISTERS.get(reg, {"shift": 0})["shift"]

    def preview_single_note(self, midi_val, row, tube):
        tr = self.tracks[self.active_track_idx]
        if getattr(tr, "tube_layout", "7+6") == "7+6":
            if (row == "arka" and tube >= 8) or (row == "ira" and tube >= 7):
                tr.tube_layout = "8+7"
                self.layout_combo.blockSignals(True)
                self.layout_combo.setCurrentIndex(1)
                self.layout_combo.blockSignals(False)
                self.panflute.update()
                self.refresh_tracks_ui()
        self.audio.stop_all()
        shift = self.get_track_octave_shift(self.tracks[self.active_track_idx])
        shifted_midi = midi_val + shift
        self.audio.note_on(0, shifted_midi)
        self.panflute.active_row = row
        self.panflute.active_tube = tube
        self.panflute.update()
        QTimer.singleShot(280, lambda: self.clear_preview(shifted_midi))

    def clear_preview(self, midi_val):
        if not self.is_playing:
            self.audio.note_off(0, midi_val)
            self.panflute.active_row = None
            self.panflute.active_tube = None
            self.panflute.update()
    def ask_time_signature(self):
        choices = ["4/4", "2/4", "3/4", "6/8", "5/4"]
        item, ok = QInputDialog.getItem(self, "Métrica de Compás", "Compás a partir de la posición actual:", choices, 0, False)
        if ok and item:
            num, den = map(int, item.split("/"))
            self.canvas.set_time_signature_at_cursor(num, den)

    def trigger_glissando_cascade(self, ch, track, row, target_tube, target_midi, update_ui=False):
        # Toca rapidamente los 3 tubos mas graves hacia arriba antes de caer en la nota principal
        row_map = track.custom_map.get(row, {})
        max_tube = max(row_map.keys()) if row_map else target_tube
        start_tube = min(max_tube, target_tube + 3)
        cascade = [t for t in range(start_tube, target_tube - 1, -1) if t in row_map]
        for step_i, t_num in enumerate(cascade):
            m_val = row_map[t_num][1] + self.get_track_octave_shift(track)
            delay = step_i * 38
            is_last = (step_i == len(cascade) - 1)
            QTimer.singleShot(delay, lambda mv=m_val, tn=t_num, last=is_last: self._play_cascade_step(ch, row, tn, mv, last, update_ui))

    def _play_cascade_step(self, ch, row, tube, midi_val, is_last, update_ui):
        if ch in self.active_notes:
            self.audio.note_off(ch, self.active_notes.pop(ch))
        self.audio.note_on(ch, midi_val)
        self.active_notes[ch] = midi_val
        if update_ui:
            self.panflute.active_row = row
            self.panflute.active_tube = tube
            self.panflute.update()

    def build_timeline(self):
        timelines = []
        max_ticks = 0
        any_solo = any(getattr(t, "solo", False) for t in self.tracks)
        for tr in self.tracks:
            ev_map = {}
            curr_tick = 0
            is_audible = getattr(tr, "solo", False) if any_solo else not getattr(tr, "muted", False)
            for idx, ev in enumerate(tr.events):
                if ev.row is None and not ev.is_rest:
                    continue
                ticks = max(1, int(round(ev.effective_duration() * 12)))
                midi_val = None
                if is_audible and not ev.is_rest and ev.row in tr.custom_map and ev.tube in tr.custom_map[ev.row]:
                    midi_val = tr.custom_map[ev.row][ev.tube][1] + self.get_track_octave_shift(tr)
                ev_map[curr_tick] = (idx, ev.row, ev.tube, midi_val, ticks, getattr(ev, "glissando", False), getattr(ev, "tied", False))
                curr_tick += ticks
            if curr_tick > 0:
                ev_map[curr_tick] = (-1, None, None, None, 0, False, False)
            timelines.append(ev_map)
            max_ticks = max(max_ticks, curr_tick)
        return timelines, max_ticks

    def toggle_playback(self):
        self.clear_erasers()
        if self.is_playing:
            self.stop_playback()
        else:
            self.start_playback()

    def _update_lcd_from_tick(self, tick):
        # Calcula compas y tiempo actual respetando cambios de metrica (4/4, 2/4, 3/4...)
        ts_map = getattr(self.tracks[self.active_track_idx], "time_sigs", {1: (4, 4)})
        bar = 1
        rem_ticks = tick
        while True:
            active_ts = (4, 4)
            for b_k in sorted(ts_map.keys()):
                if b_k <= bar:
                    active_ts = ts_map[b_k]
                else:
                    break
            num, den = active_ts
            ticks_per_beat = max(1, int(round(12 * (4.0 / den))))
            ticks_per_bar = num * ticks_per_beat
            if rem_ticks < ticks_per_bar:
                beat_in_bar = (rem_ticks // ticks_per_beat) + 1
                is_beat_start = (rem_ticks % ticks_per_beat == 0)
                self.lcd_label.setText(f" {bar:03d} : {beat_in_bar} ")
                return beat_in_bar, is_beat_start
            rem_ticks -= ticks_per_bar
            bar += 1

    def start_playback(self):
        if self.is_playing:
            return
        self.timelines, self.max_ticks = self.build_timeline()
        if self.max_ticks == 0:
            return
        if self.view_stack.currentIndex() == 1:
            start_tick = getattr(self, "tropa_start_tick", 0)
        else:
            start_tick = 0
            for tick, info in self.timelines[self.active_track_idx].items():
                if info[0] == self.canvas.cursor_col:
                    start_tick = tick
                    break
        self.apply_all_tracks_mix()
        self.is_playing = True
        self.play_tick = start_tick
        self.countin_total_ticks = 0
        self.countin_ticks_left = 0
        self.countin_beat_ticks = 12

        if getattr(self, "btn_countin", None) and self.btn_countin.isChecked():
            # Calcular cuantos tiempos tiene el compas donde arranca la reproduccion
            ts_map = getattr(self.tracks[self.active_track_idx], "time_sigs", {1: (4, 4)})
            num, den = ts_map.get(1, (4, 4))
            self.countin_beat_ticks = max(1, int(round(12 * (4.0 / den))))
            self.countin_total_ticks = num * self.countin_beat_ticks
            self.countin_ticks_left = self.countin_total_ticks

        self.act_play.setText("⏸")
        step_ms = int((60000.0 / self.bpm_spin.value()) / 12.0)
        self.play_timer.start(max(15, step_ms))

    def on_playback_step(self):
        if getattr(self, "countin_ticks_left", 0) > 0:
            elapsed_ci = self.countin_total_ticks - self.countin_ticks_left
            bt_len = max(1, getattr(self, "countin_beat_ticks", 12))
            if elapsed_ci % bt_len == 0:
                beat_ci = (elapsed_ci // bt_len) + 1
                self.lcd_label.setStyleSheet(
                    "background-color: #1B2631; color: #FFD54F; border: 1px solid #F57F17;"
                    "border-radius: 4px; padding: 2px 6px;"
                )
                self.lcd_label.setText(f" CNT : {beat_ci} ")
                self.audio.play_metronome_click(is_downbeat=(beat_ci == 1))
            self.countin_ticks_left -= 1
            if self.countin_ticks_left == 0:
                self.lcd_label.setStyleSheet(
                    "background-color: #1B2631; color: #00E676; border: 1px solid #455A64;"
                    "border-radius: 4px; padding: 2px 6px;"
                )
            return

        if self.play_tick >= self.max_ticks:
            self.stop_playback()
            return

        beat_num, is_beat_start = self._update_lcd_from_tick(self.play_tick)
        if self.view_stack.currentIndex() == 1:
            self.tropa_view.update_playhead(self.play_tick)
        if is_beat_start and self.btn_metro.isChecked():
            self.audio.play_metronome_click(is_downbeat=(beat_num == 1))

        for ch, ev_map in enumerate(self.timelines):
            if self.play_tick in ev_map:
                info = ev_map[self.play_tick]
                idx, row, tube, midi_val, _ = info[:5]
                if idx == -1:
                    if ch in self.active_notes:
                        self.audio.note_off(ch, self.active_notes.pop(ch))
                    continue
                has_gliss = info[5] if len(info) > 5 else False

                prev_ev = self.tracks[ch].events[idx - 1] if idx > 0 else None
                is_tied_cont = (
                    prev_ev is not None
                    and getattr(prev_ev, "tied", False)
                    and prev_ev.row == row
                    and prev_ev.tube == tube
                    and midi_val is not None
                )

                if not is_tied_cont and ch in self.active_notes:
                    self.audio.note_off(ch, self.active_notes.pop(ch))

                is_active = (ch == self.active_track_idx)
                if midi_val is not None:
                    if is_tied_cont and ch in self.active_notes:
                        pass
                    elif has_gliss and row and tube:
                        self.trigger_glissando_cascade(ch, self.tracks[ch], row, tube, midi_val, update_ui=is_active)
                    else:
                        self.audio.note_on(ch, midi_val)
                        self.active_notes[ch] = midi_val

                if is_active:
                    self.canvas.cursor_col = idx
                    if row:
                        self.canvas.cursor_row = row
                    self.canvas.update()
                    if not has_gliss:
                        self.panflute.active_row = row
                        self.panflute.active_tube = tube
                        self.panflute.update()
        self.play_tick += 1

    def stop_playback(self):
        self.is_playing = False
        self.countin_ticks_left = 0
        self.lcd_label.setStyleSheet("background-color: #1B2631; color: #00E676; border: 1px solid #455A64; border-radius: 4px; padding: 2px 6px;")
        self.play_timer.stop()
        self.act_play.setText("▶")
        self.audio.stop_all()
        self.active_notes.clear()
        self.panflute.active_row = None
        self.panflute.active_tube = None
        self.panflute.update()
        self.canvas.setFocus()

    def rewind_playback(self):
        self.stop_playback()
        self.canvas.cursor_col = 0
        self.tropa_start_tick = 0
        self.lcd_label.setText(" 001 : 1 ")
        self.canvas.update()
        if self.view_stack.currentIndex() == 1:
            self.tropa_view.update_playhead(0)

    def mark_dirty(self):
        self.refresh_tracks_ui()
        if not self.is_dirty:
            self.is_dirty = True
            title = self.windowTitle()
            if not title.endswith("*"):
                self.setWindowTitle(title + " *")

    def closeEvent(self, event):
        if self.is_dirty:
            box = QMessageBox(self)
            box.setWindowTitle("Cambios sin guardar")
            box.setText("Tienes cambios sin guardar en tu partitura.\n¿Qué deseas hacer?")
            btn_save = box.addButton("Guardar y salir", QMessageBox.AcceptRole)
            btn_discard = box.addButton("Cerrar sin guardar", QMessageBox.DestructiveRole)
            btn_cancel = box.addButton("Cancelar", QMessageBox.RejectRole)
            box.setDefaultButton(btn_save)
            box.exec()

            clicked = box.clickedButton()
            if clicked == btn_save:
                self.save_project()
                if self.is_dirty:
                    event.ignore()
                    return
            elif clicked == btn_discard:
                pass
            else:
                event.ignore()
                return

        self.stop_playback()
        self.audio.close()
        event.accept()

    def get_recent_files(self):
        if os.path.exists(self.recent_cfg):
            try:
                with open(self.recent_cfg, "r", encoding="utf-8") as f:
                    return [p for p in json.load(f) if os.path.exists(p)]
            except Exception:
                return []
        return []

    def add_recent_file(self, path):
        recents = [p for p in self.get_recent_files() if p != path]
        recents.insert(0, path)
        with open(self.recent_cfg, "w", encoding="utf-8") as f:
            json.dump(recents[:5], f, indent=2)
        self.refresh_recent_menu()

    def refresh_recent_menu(self):
        self.recent_menu.clear()
        recents = self.get_recent_files()
        if not recents:
            empty_act = QAction("(Sin archivos recientes)", self)
            empty_act.setEnabled(False)
            self.recent_menu.addAction(empty_act)
            return
        for p in recents:
            act = QAction(os.path.basename(p), self)
            act.setToolTip(p)
            act.triggered.connect(lambda checked, fp=p: self.open_file_path(fp))
            self.recent_menu.addAction(act)

    def save_project(self):
        if self.current_file_path:
            self._write_ztab(self.current_file_path)
        else:
            self.save_project_as()

    def save_project_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Guardar Proyecto Como", "cancion.ztab", "ZampoTab (*.ztab)")
        if not path:
            return
        if not path.endswith(".ztab"):
            path += ".ztab"
        self._write_ztab(path)

    def _write_ztab(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"bpm": self.bpm_spin.value(), "tracks": [t.to_dict() for t in self.tracks]}, f, indent=2)
        self.current_file_path = path
        self.is_dirty = False
        self.setWindowTitle(f"ZampoTab - {os.path.basename(path)}")
        self.add_recent_file(path)

    def load_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir Proyecto", "", "ZampoTab (*.ztab)")
        if path:
            self.open_file_path(path)

    def open_file_path(self, path):
        if not os.path.exists(path):
            return
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        loaded = [Track.from_dict(td) for td in data.get("tracks", [])]
        if loaded:
            self.bpm_spin.blockSignals(True)
            self.bpm_spin.setValue(int(data.get("bpm", 110)))
            self.bpm_spin.blockSignals(False)
            self.tracks = loaded
            self.switch_track(0)
            self.apply_all_tracks_mix()
            self.current_file_path = path
            self.is_dirty = False
            self.setWindowTitle(f"ZampoTab - {os.path.basename(path)}")
            self.add_recent_file(path)

    def select_tool(self, idx, is_rest):
        self.canvas.set_eraser_mode(False)
        self.canvas.set_erase_block_mode(False)
        self.canvas.set_tool_mode(idx, is_rest)
        self.sync_palette_ui(idx, self.canvas.current_dotted, is_rest)
        self.canvas.setFocus()

    def sync_palette_ui(self, dur_idx, is_dotted, is_rest=False):
        if hasattr(self, "btn_eraser"):
            er_on = bool(getattr(self.canvas, "eraser_mode", False))
            self.btn_eraser.blockSignals(True)
            self.btn_eraser.setChecked(er_on)
            self.btn_eraser.setStyleSheet(
                "background-color: #D32F2F; color: #FFFFFF; border-radius: 4px; border: 1px solid #FFCDD2;"
                if er_on else "border-radius: 4px;"
            )
            self.btn_eraser.blockSignals(False)
        if hasattr(self, "act_erase_blk"):
            blk_on = bool(getattr(self.canvas, "erase_block_mode", False))
            self.act_erase_blk.blockSignals(True)
            self.act_erase_blk.setChecked(blk_on)
            self.act_erase_blk.blockSignals(False)
        if self.canvas.cursor_col in self.canvas.event_rects:
            x_l, _, y_off = self.canvas.event_rects[self.canvas.cursor_col]
            self.scroll.ensureVisible(int(x_l), int(y_off + 120), 50, 140)
        for i, btn in enumerate(getattr(self, "note_buttons", [])):
            active = (i == dur_idx and not is_rest)
            btn.setStyleSheet("background-color: #BBDEFB; color: #111111; font-weight: bold; border-radius: 4px;" if active else "border-radius: 4px;")
        for i, btn in enumerate(getattr(self, "rest_buttons", [])):
            active = (i == dur_idx and is_rest)
            btn.setStyleSheet("background-color: #C8E6C9; color: #111111; font-weight: bold; border-radius: 4px;" if active else "border-radius: 4px;")
        self.btn_dot.setStyleSheet("background-color: #BBDEFB; color: #111111; font-weight: bold; border-radius: 4px;" if is_dotted else "border-radius: 4px;")
        if hasattr(self, "btn_triplet"):
            ev_c = self.canvas.track.events[self.canvas.cursor_col]
            tr_act = getattr(ev_c, "triplet", False) if (ev_c.row or ev_c.is_rest) else getattr(self.canvas, "current_triplet", False)
            self.btn_triplet.setStyleSheet("background-color: #BBDEFB; color: #111111; font-weight: bold; border-radius: 4px;" if tr_act else "border-radius: 4px;")

    def refresh_tracks_ui(self):
        while self.tracks_container.count():
            item = self.tracks_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        # Calcular duracion maxima del proyecto para escalar proporcionalmente las miniaturas
        max_ticks = 16
        for t in self.tracks:
            t_ticks = sum(max(1, int(round(e.effective_duration() * 4))) for e in t.events if e.row is not None or e.is_rest)
            max_ticks = max(max_ticks, t_ticks)

        can_del = len(self.tracks) > 1
        for idx, track in enumerate(self.tracks):
            row_w = TrackRowWidget(idx, track, idx == self.active_track_idx, max_ticks, can_delete=can_del)
            row_w.selected.connect(self.switch_track)
            row_w.state_changed.connect(self.on_track_mute_solo_changed)
            row_w.delete_requested.connect(self.delete_track)
            row_w.rename_requested.connect(self.rename_track)
            self.tracks_container.addWidget(row_w)

    def on_tropa_seek(self, tick):
        self.tropa_start_tick = tick
        self._update_lcd_from_tick(tick)
        if self.is_playing:
            self.play_tick = tick
            self.audio.stop_all()
            self.active_notes.clear()

    def toggle_tropa_view(self, checked):
        if checked:
            self.btn_tropa_view.setText("✏️ Regresar al modo de edición")
            self.btn_tropa_view.setMinimumWidth(self.btn_tropa_view.sizeHint().width() + 32)
            self.btn_tropa_view.adjustSize()
            self.btn_tropa_view.updateGeometry()
            self.tb_music.updateGeometry()
            self.tropa_view.rebuild(self.tracks)
            self.view_stack.setCurrentIndex(1)
        else:
            self.btn_tropa_view.setText("🎼 Modo Tropa")
            self.btn_tropa_view.setMinimumWidth(0)
            self.btn_tropa_view.adjustSize()
            self.btn_tropa_view.updateGeometry()
            self.tb_music.updateGeometry()
            self.view_stack.setCurrentIndex(0)
            self.refresh_tracks_ui()

    def apply_all_tracks_mix(self):
        any_solo = any(getattr(t, "solo", False) for t in self.tracks)
        for ch, tr in enumerate(self.tracks):
            midi_ch = ch if ch < 9 else ch + 1
            audible = getattr(tr, "solo", False) if any_solo else not getattr(tr, "muted", False)
            vol = getattr(tr, "volume", 100) if audible else 0
            self.audio.set_channel_mix(midi_ch, vol, getattr(tr, "pan", 64))

    def on_track_mute_solo_changed(self):
        self.apply_all_tracks_mix()
        if self.is_playing:
            self.timelines, self.max_ticks = self.build_timeline()
        if not self.is_dirty:
            self.is_dirty = True
            if not self.windowTitle().endswith("*"):
                self.setWindowTitle(self.windowTitle() + " *")
        for i in range(self.tracks_container.count()):
            w = self.tracks_container.itemAt(i).widget()
            if w is not None and hasattr(w, "minimap"):
                w.minimap.update()

    def delete_track(self, idx):
        if len(self.tracks) <= 1:
            return
        track_name = self.tracks[idx].name
        reply = QMessageBox.question(
            self, "Eliminar pista",
            f"¿Estás seguro de que deseas eliminar la pista \"{track_name}\"?\n(Podrás recuperarla con Ctrl+Z)",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        removed = self.tracks.pop(idx)
        self.deleted_tracks_stack.append((idx, removed))
        self.mark_dirty()
        self.switch_track(min(self.active_track_idx, len(self.tracks) - 1))

    def global_undo(self):
        # Si la pista actual no tiene cambios que deshacer pero hay una pista borrada recientemente, restaurarla
        if not getattr(self.canvas.track, "_cache_undo", None) and self.deleted_tracks_stack:
            idx, restored = self.deleted_tracks_stack.pop()
            self.tracks.insert(min(idx, len(self.tracks)), restored)
            self.switch_track(min(idx, len(self.tracks) - 1))
            self.mark_dirty()
            return
        self.canvas.undo()
        self.refresh_tracks_ui()

    def add_new_track(self):
        name, ok = QInputDialog.getText(self, "Nueva Pista", "Nombre del instrumento / pista (ej. Basto, Sanka, Chuli):")
        if ok and name.strip():
            color = TRACK_COLORS[len(self.tracks) % len(TRACK_COLORS)]
            layout_code = "8+7" if "8" in self.layout_combo.currentText() else "7+6"
            new_track = Track(name.strip(), color, self.tuning_combo.currentText(), layout_code)
            self.tracks.append(new_track)
            self.switch_track(len(self.tracks) - 1)

    def switch_track(self, idx):
        self.active_track_idx = idx
        track = self.tracks[idx]
        self.canvas.load_track(track)
        self.panflute.set_track(track)
        self.tuning_combo.blockSignals(True)
        self.tuning_combo.setCurrentText(track.tuning_name)
        self.tuning_combo.blockSignals(False)
        self.register_combo.blockSignals(True)
        self.register_combo.setCurrentText(getattr(track, "register_name", "Siku (Malta)"))
        self.register_combo.blockSignals(False)
        self.layout_combo.blockSignals(True)
        self.layout_combo.setCurrentIndex(1 if track.tube_layout == "8+7" else 0)
        self.layout_combo.blockSignals(False)
        self.refresh_tracks_ui()
        self.canvas.setFocus()

    def on_layout_changed(self, text):
        layout_code = "8+7" if "8" in text else "7+6"
        self.tracks[self.active_track_idx].tube_layout = layout_code
        self.panflute.update()
        self.refresh_tracks_ui()

    def on_register_changed(self, text):
        self.tracks[self.active_track_idx].register_name = text
        self.canvas.update()
        self.refresh_tracks_ui()

    def on_tuning_changed(self, text):
        self.canvas.set_tuning(text)
        self.panflute.update()
        self.refresh_tracks_ui()

    def select_duration(self, idx):
        self.canvas.set_duration_idx(idx)
        self.sync_palette_ui(idx, self.canvas.current_dotted, self.canvas.rest_mode)
        self.canvas.setFocus()

    def on_rest_clicked(self):
        self.canvas.insert_rest()
        self.canvas.setFocus()

    def on_triplet_clicked(self):
        self.clear_erasers()
        is_tr = self.canvas.toggle_triplet()
        self.btn_triplet.setStyleSheet("background-color: #BBDEFB; font-weight: bold;" if is_tr else "")
        self.canvas.setFocus()

    def on_dot_clicked(self):
        self.clear_erasers()
        is_dotted = self.canvas.toggle_dotted()
        self.sync_palette_ui(self.canvas.current_duration_idx, is_dotted, self.canvas.rest_mode)
        self.canvas.setFocus()

    def toggle_phrase_break(self):
        col = self.canvas.cursor_col
        events = self.canvas.track.events
        target = col
        while target > 0 and (events[target].row is None or events[target].is_rest):
            target -= 1
        if 0 <= target < len(events) and events[target].row is not None and not events[target].is_rest:
            events[target].phrase_break = not getattr(events[target], "phrase_break", False)
            self.mark_dirty()
            self.canvas.update()
        self.canvas.setFocus()



def _dialog_copy_range(self):
    total_bars = max(1, len(self.canvas.build_measures()))
    dlg = QDialog(self)
    dlg.setWindowTitle("Copiar rango de compases")
    form = QFormLayout(dlg)
    sp_from = QSpinBox()
    sp_from.setRange(1, total_bars)
    sp_from.setValue(1)
    sp_to = QSpinBox()
    sp_to.setRange(1, total_bars)
    sp_to.setValue(total_bars)
    form.addRow("Desde compás:", sp_from)
    form.addRow("Hasta compás:", sp_to)
    btns = QDialogButtonBox, QTextBrowser(QDialogButtonBox, QTextBrowser.Ok | QDialogButtonBox, QTextBrowser.Cancel)
    btns.accepted.connect(dlg.accept)
    btns.rejected.connect(dlg.reject)
    form.addRow(btns)
    if dlg.exec() == QDialog.Accepted:
        count = self.canvas.copy_measure_range(sp_from.value(), sp_to.value())
        if count == 0:
            QMessageBox.information(self, "Copiar", "No hay notas ni silencios en ese rango de compases.")

def _dialog_paste_at_measure(self):
    total_bars = max(1, len(self.canvas.build_measures()))
    dlg = QDialog(self)
    dlg.setWindowTitle("Pegar a partir de compás")
    form = QFormLayout(dlg)
    sp_target = QSpinBox()
    sp_target.setRange(1, total_bars + 1)
    sp_target.setValue(total_bars)
    form.addRow("Pegar en el compás:", sp_target)
    btns = QDialogButtonBox, QTextBrowser(QDialogButtonBox, QTextBrowser.Ok | QDialogButtonBox, QTextBrowser.Cancel)
    btns.accepted.connect(dlg.accept)
    btns.rejected.connect(dlg.reject)
    form.addRow(btns)
    if dlg.exec() == QDialog.Accepted:
        if not self.canvas.paste_at_measure(sp_target.value()):
            QMessageBox.information(self, "Pegar", "Primero copia un rango de compases.")

def _reset_toolbars(self):
    for tb in [self.tb_play, self.tb_tempo, self.tb_edit, self.tb_music]:
        self.removeToolBar(tb)
    for tb in [self.tb_play, self.tb_tempo, self.tb_edit]:
        self.addToolBar(tb)
        tb.show()
    self.addToolBarBreak()
    self.addToolBar(self.tb_music)
    self.tb_music.show()

def _duplicate_current_track(self):
    src = self.tracks[self.active_track_idx]
    dup = Track.from_dict(src.to_dict())
    dup.name = f"{src.name} (Copia)"
    dup.color = TRACK_COLORS[len(self.tracks) % len(TRACK_COLORS)]
    ins_idx = self.active_track_idx + 1
    self.tracks.insert(ins_idx, dup)
    self.mark_dirty()
    self.switch_track(ins_idx)
    if self.view_stack.currentIndex() == 1:
        self.tropa_view.rebuild(self.tracks)

def _remove_tracks_dialog(self):
    if len(self.tracks) <= 1:
        QMessageBox.information(self, "Quitar pista", "Debe quedar al menos una pista en el proyecto.")
        return
    names = [f"{i + 1}. {t.name}" for i, t in enumerate(self.tracks)]
    item, ok = QInputDialog.getItem(self, "Quitar pista", "Selecciona la pista a eliminar:", names, self.active_track_idx, False)
    if ok and item:
        idx = int(item.split(".")[0]) - 1
        self.delete_track(idx)
        if self.view_stack.currentIndex() == 1:
            self.tropa_view.rebuild(self.tracks)

def _choose_soundfont(self):
    path, _ = QFileDialog.getOpenFileName(self, "Seleccionar SoundFont (.sf2)", "", "SoundFont (*.sf2)")
    if path and self.audio.load_soundfont(path):
        self.apply_all_tracks_mix()
        self.lbl_audio_status.setText(f"  Audio: {self.audio.backend_name}  ")

def _restore_default_soundfont(self):
    sf_def = self.audio._find_soundfont()
    if sf_def and self.audio.load_soundfont(sf_def):
        self.apply_all_tracks_mix()
        self.lbl_audio_status.setText(f"  Audio: {self.audio.backend_name}  ")

MainWindow.dialog_copy_range = _dialog_copy_range
MainWindow.dialog_paste_at_measure = _dialog_paste_at_measure
MainWindow.reset_toolbars = _reset_toolbars
MainWindow.duplicate_current_track = _duplicate_current_track
MainWindow.remove_tracks_dialog = _remove_tracks_dialog
MainWindow.choose_soundfont = _choose_soundfont
MainWindow.restore_default_soundfont = _restore_default_soundfont

def show_user_guide(self):
    dlg = QDialog(self)
    dlg.setWindowTitle("Guía de Uso - ZampoTab")
    dlg.resize(680, 520)
    lay = QVBoxLayout(dlg)
    browser = QTextBrowser()
    browser.setHtml("""
    <h2>📖 Guía Rápida de ZampoTab</h2>
    <h3>1. Escritura y Edición Magnética</h3>
    <ul>
        <li><b>Teclado (Tubos 1 al 8):</b> Presiona los números <code>1</code> a <code>8</code> para escribir en la fila activa (Arka o Ira). Usa <code>Flecha Arriba / Abajo</code> para alternar entre Arka e Ira.</li>
        <li><b>Ratón en el Pentagrama:</b> Haz clic al final del compás activo para insertar una nota. Haz clic sobre una nota ya escrita para seleccionarla y escucharla, o <b>arrástrala arriba/abajo</b> para cambiar su altura.</li>
        <li><b>Subir / Bajar nota:</b> Tecla <code>W</code> (subir tubo) y tecla <code>A</code> (bajar tubo).</li>
        <li><b>Silencios y Puntillo:</b> Presiona <code>S</code> o <code>0</code> para insertar un silencio de la duración activa, o elige directamente en la paleta izquierda (5 notas y 5 silencios). Usa <code>.</code> para puntillo y <code>+ / -</code> para cambiar duración.</li>
        <li><b>Borrar sin desarmar compases:</b> <code>Supr / Backspace</code> convierte una nota intermedia en silencio de igual duración. Usa <code>Shift + Supr</code> para borrar y compactar.</li>
    </ul>
    <h3>2. Articulaciones y Métrica</h3>
    <ul>
        <li><b>Corte de Respiración (<code>R</code>):</b> Marca la coma de fraseo (<code>’</code>) sin cortar el compás.</li>
        <li><b>Ligadura de Prolongación / Legato (<code>L</code>):</b> Une dos notas iguales consecutivas en un soplido continuo (oculta el número repetido en el TAB y añade <code>...</code>).</li>
        <li><b>Barrido de Tubos / Glissando (<code>G</code>):</b> Ejecuta un arrastre rápido ascendente desde los tubos graves hacia la nota principal.</li>
        <li><b>Cambio de Compás (<code>⏱ Compás</code>):</b> Permite cambiar entre <code>4/4</code>, <code>2/4</code>, <code>3/4</code>, <code>6/8</code> o <code>5/4</code> en cualquier compás.</li>
    </ul>
    <h3>3. Tropa Multipista, Reafinación y Vistas</h3>
    <ul>
        <li><b>Reafinación por tubo:</b> Haz clic directamente sobre cualquier caña de la zampoña derecha para cambiar su nota (ej. colocar piedrita/arveja).</li>
        <li><b>Cortes de Tropa:</b> Selecciona entre <b>Chili (Chuli)</b>, <b>Siku (Malta)</b>, <b>Zanka (Basto)</b> y <b>Toyo</b> (con clave y octava real).</li>
        <li><b>Modo Tropa (DAW):</b> Visualiza todas las pistas apiladas en horizontal con controles de Mute (<code>M</code>), Solo (<code>S</code>), Volumen y Paneo. Haz clic en cualquier punto para mover el cabezal rojo.</li>
        <li><b>Reproducción y Metrónomo:</b> Usa <code>Espacio</code> para Play/Pausa y activa el metrónomo en la barra superior.</li>
    </ul>
    """)
    lay.addWidget(browser)
    btn_ok = QPushButton("Cerrar")
    btn_ok.clicked.connect(dlg.accept)
    lay.addWidget(btn_ok)
    dlg.exec()

def show_about_dialog(self):
    QMessageBox.about(
        self, "Acerca de ZampoTab",
        "<h3>ZampoTab v1.0.1</h3>"
        "<p>Editor libre de tablaturas (Arka / Ira) y partituras multipista para Siku y tropas andinas.</p>"
        "<p><b>Autor y Diseño:</b> Josué Morales (Joshuamalmsteen) — Cajamarca, Perú<br>"
        "<b>Desarrollo:</b> Programado con asistencia de Inteligencia Artificial (Google Gemini)<br>"
        "<b>Licencia:</b> GNU General Public License v3.0 (GPLv3)<br>"
        "<b>Audio libre:</b> FluidSynth (LGPLv2.1+) y SoundFonts libres (FluidR3_GM / TimGM6mb).</p>"
        "<p>Software libre creado para la difusión y enseñanza de la música andina.</p>"
    )

MainWindow.show_user_guide = show_user_guide
MainWindow.show_about_dialog = show_about_dialog

def _split_trenzada_two_musicians(self):
    src = self.tracks[self.active_track_idx]
    has_notes = any(e.row in ("arka", "ira") and e.tube is not None for e in src.events)
    if not has_notes:
        QMessageBox.information(self, "Trenzado de dos músicos", "La pista actual no tiene notas escritas para separar.")
        return

    msg = QMessageBox(self)
    msg.setWindowTitle("Trenzado de dos músicos (Arka / Ira)")
    msg.setText(
        f"Se dividirá la pista \"{src.name}\" en dos pistas independientes:\n"
        f"• {src.name} (Arka) → Paneada a la Izquierda\n"
        f"• {src.name} (Ira) → Paneada a la Derecha\n\n"
        "¿Qué deseas hacer con la pista original después de la separación?"
    )
    btn_keep = msg.addButton("Mantener original (muteada)", QMessageBox.AcceptRole)
    btn_remove = msg.addButton("Quitar original", QMessageBox.DestructiveRole)
    btn_cancel = msg.addButton("Cancelar", QMessageBox.RejectRole)
    msg.exec()

    clicked = msg.clickedButton()
    if clicked == btn_cancel or clicked is None:
        return

    def _build_half_track(target_row, suffix, pan_val, color_hex):
        tr_new = Track.from_dict(src.to_dict())
        tr_new.name = f"{src.name} ({suffix})"
        tr_new.pan = pan_val
        tr_new.muted = False
        tr_new.solo = False
        tr_new.color = color_hex
        new_events = []
        for ev in tr_new.events:
            if ev.row is None and not ev.is_rest:
                new_events.append(copy.deepcopy(ev))
            elif ev.row == target_row and not ev.is_rest:
                new_events.append(copy.deepcopy(ev))
            else:
                # Convertir nota de la otra fila en silencio de identica duracion, puntillo y tresillo
                new_events.append(NoteEvent(
                    None, None, ev.duration, ev.dotted,
                    phrase_break=False, is_rest=True,
                    glissando=False, tied=False,
                    triplet=getattr(ev, "triplet", False)
                ))
        tr_new.events = new_events
        return tr_new

    c_arka = TRACK_COLORS[(self.active_track_idx + 1) % len(TRACK_COLORS)]
    c_ira = TRACK_COLORS[(self.active_track_idx + 2) % len(TRACK_COLORS)]
    track_arka = _build_half_track("arka", "Arka", 20, c_arka)
    track_ira = _build_half_track("ira", "Ira", 108, c_ira)

    ins_pos = self.active_track_idx
    if clicked == btn_keep:
        src.muted = True
        self.tracks.insert(ins_pos + 1, track_arka)
        self.tracks.insert(ins_pos + 2, track_ira)
        next_active = ins_pos + 1
    else:
        removed = self.tracks.pop(ins_pos)
        self.deleted_tracks_stack.append((ins_pos, removed))
        self.tracks.insert(ins_pos, track_arka)
        self.tracks.insert(ins_pos + 1, track_ira)
        next_active = ins_pos

    self.apply_all_tracks_mix()
    self.mark_dirty()
    self.switch_track(next_active)
    if self.view_stack.currentIndex() == 1:
        self.tropa_view.rebuild(self.tracks)

MainWindow.split_trenzada_two_musicians = _split_trenzada_two_musicians

def _apply_dark_fusion_palette(app):
    from PySide6.QtGui import QPalette
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(45, 48, 52))
    pal.setColor(QPalette.WindowText, QColor(235, 238, 240))
    pal.setColor(QPalette.Base, QColor(32, 34, 37))
    pal.setColor(QPalette.AlternateBase, QColor(45, 48, 52))
    pal.setColor(QPalette.ToolTipBase, QColor(30, 32, 35))
    pal.setColor(QPalette.ToolTipText, QColor(235, 238, 240))
    pal.setColor(QPalette.Text, QColor(235, 238, 240))
    pal.setColor(QPalette.Button, QColor(56, 60, 66))
    pal.setColor(QPalette.ButtonText, QColor(235, 238, 240))
    pal.setColor(QPalette.BrightText, QColor(255, 85, 85))
    pal.setColor(QPalette.Highlight, QColor(42, 130, 218))
    pal.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(127, 132, 140))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(127, 132, 140))
    app.setPalette(pal)
    if sys.platform == "darwin":
        app.setFont(QFont("Helvetica Neue", 11))
        app.setStyleSheet("""
            QToolBar { spacing: 3px; padding: 2px; border: none; }
            QToolButton { padding: 3px 5px; font-size: 11px; }
            QPushButton { padding: 3px 8px; font-size: 11px; }
            QComboBox, QSpinBox { padding: 2px 6px; font-size: 11px; }
            QLabel { font-size: 11px; }
            QMenuBar { background-color: #2D3034; color: #EBEFF0; font-size: 12px; }
            QMenuBar::item:selected { background-color: #3E4349; }
            QMenu { background-color: #2D3034; color: #EBEFF0; border: 1px solid #4A4F55; }
            QMenu::item:selected { background-color: #2A82DA; }
        """)

def _rename_track_fn(self, idx):
    if 0 <= idx < len(self.tracks):
        curr_name = self.tracks[idx].name
        new_name, ok = QInputDialog.getText(self, "Renombrar pista", "Nuevo nombre para la pista:", text=curr_name)
        if ok and new_name.strip() and new_name.strip() != curr_name:
            self.tracks[idx].name = new_name.strip()
            self.mark_dirty()
            self.refresh_tracks_ui()
            if self.view_stack.currentIndex() == 1:
                self.tropa_view.rebuild(self.tracks)

MainWindow.rename_track = _rename_track_fn


def _maybe_save_fn(self):
    if not self.is_dirty:
        return True
    box = QMessageBox(self)
    box.setWindowTitle("Cambios sin guardar")
    box.setText("Tienes cambios sin guardar en tu partitura.\n¿Qué deseas hacer?")
    b_save = box.addButton("Guardar", QMessageBox.AcceptRole)
    b_disc = box.addButton("Descartar cambios", QMessageBox.DestructiveRole)
    b_canc = box.addButton("Cancelar", QMessageBox.RejectRole)
    box.setDefaultButton(b_save)
    box.exec()
    if box.clickedButton() == b_save:
        self.save_project()
        return not self.is_dirty
    return box.clickedButton() == b_disc

def _new_project_fn(self):
    if not self.maybe_save():
        return
    self.stop_playback()
    self.clear_erasers()
    self.tracks = [Track("Malta", next(iter(TRACK_COLORS)))]
    self.deleted_tracks_stack = []
    self.active_track_idx = 0
    self.current_file_path = None
    self.tropa_start_tick = 0
    self.bpm_spin.blockSignals(True)
    self.bpm_spin.setValue(110)
    self.bpm_spin.blockSignals(False)
    self.lcd_label.setText(" 001 : 1 ")
    self.switch_track(0)
    self.is_dirty = False
    self.setWindowTitle("ZampoTab - Editor de Tablaturas para Siku")
    if hasattr(self, "view_stack") and self.view_stack.currentIndex() == 1:
        self.tropa_view.rebuild(self.tracks)
    self.canvas.setFocus()

MainWindow.maybe_save = _maybe_save_fn
MainWindow.new_project = _new_project_fn


def _sync_modes(self):
    if hasattr(self, "btn_eraser"):
        er_on = bool(getattr(self.canvas, "eraser_mode", False))
        self.btn_eraser.blockSignals(True)
        self.btn_eraser.setChecked(er_on)
        self.btn_eraser.setStyleSheet(
            "background-color: #D32F2F; color: #FFFFFF; border-radius: 4px; border: 1px solid #FFCDD2;"
            if er_on else "border-radius: 4px;"
        )
        self.btn_eraser.blockSignals(False)
    if hasattr(self, "act_erase_blk"):
        blk_on = bool(getattr(self.canvas, "erase_block_mode", False))
        self.act_erase_blk.blockSignals(True)
        self.act_erase_blk.setChecked(blk_on)
        self.act_erase_blk.blockSignals(False)
        tb_w = self.tb_edit.widgetForAction(self.act_erase_blk)
        if tb_w:
            tb_w.setDown(False)
            tb_w.setStyleSheet("background-color: #C62828; color: #FFFFFF; border-radius: 4px;" if blk_on else "")
    if hasattr(self, "act_sel"):
        sel_on = bool(getattr(self.canvas, "select_mode", False))
        self.act_sel.blockSignals(True)
        self.act_sel.setChecked(sel_on)
        self.act_sel.blockSignals(False)
        tb_s = self.tb_edit.widgetForAction(self.act_sel)
        if tb_s:
            tb_s.setDown(False)
            tb_s.setStyleSheet("background-color: #1565C0; color: #FFFFFF; border-radius: 4px;" if sel_on else "")
MainWindow.sync_tool_modes_ui = _sync_modes


def _clear_erasers(self):
    if getattr(self.canvas, "eraser_mode", False):
        self.canvas.set_eraser_mode(False)
    if getattr(self.canvas, "erase_block_mode", False):
        self.canvas.set_erase_block_mode(False)

MainWindow.clear_erasers = _clear_erasers


from PySide6.QtCore import QEvent

def _global_eraser_guard(self, obj, event):
    if event.type() == QEvent.MouseButtonPress and isinstance(obj, QWidget):
        if getattr(self.canvas, "eraser_mode", False) or getattr(self.canvas, "erase_block_mode", False):
            in_canvas = (obj is self.canvas) or (hasattr(self, "scroll") and self.scroll.isAncestorOf(obj))
            if not in_canvas:
                is_eraser_btn = (obj is getattr(self, "btn_eraser", None))
                tb_blk_w = self.tb_edit.widgetForAction(self.act_erase_blk) if hasattr(self, "act_erase_blk") else None
                is_blk_btn = (obj is tb_blk_w) or (tb_blk_w is not None and tb_blk_w.isAncestorOf(obj))
                if not is_eraser_btn and not is_blk_btn:
                    self.clear_erasers()
    return False

MainWindow.eventFilter = _global_eraser_guard

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeMenuBar, True)
    if sys.platform in ("darwin", "win32"):
        _apply_dark_fusion_palette(app)
    else:
        app.setStyle("Fusion")
    base_d = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    from PySide6.QtGui import QFontDatabase
    import glob
    for ttf_path in glob.glob(os.path.join(base_d, "assets", "*.ttf")):
        QFontDatabase.addApplicationFont(ttf_path)
    app.setWindowIcon(QIcon(os.path.join(base_d, "assets", "zampotab_icon.svg")))

    splash = ZampoSplashScreen()
    splash.show()
    app.processEvents()

    app.setStyleSheet(app.styleSheet() + "\nQToolTip { background-color: #263238; color: #FFFFFF; border: 1px solid #546E7A; padding: 4px 8px; border-radius: 4px; }")
    window = MainWindow()
    app.installEventFilter(window)

    def _finish_splash():
        splash.close()
        window.show()
        window.activateWindow()
        window.canvas.setFocus()

    QTimer.singleShot(3000, _finish_splash)
    sys.exit(app.exec())

