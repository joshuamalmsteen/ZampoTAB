import os
import sys
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QFrame
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon

class ZampoSplashScreen(QWidget):
    def __init__(self):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setFixedSize(650, 340)
        self.setAttribute(Qt.WA_TranslucentBackground, False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FFFFFF, stop:0.65 #F0F9FF, stop:1 #E1F5FE);"
            "border: 2px solid #0277BD; border-radius: 12px; }"
            "QLabel { border: none; background: transparent; }"
        )
        outer.addWidget(card)

        hbox = QHBoxLayout(card)
        hbox.setContentsMargins(28, 24, 28, 24)
        hbox.setSpacing(24)

        # Logo grande a la izquierda
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        icon_path = os.path.join(base_dir, "assets", "zampotab_icon.svg")
        lbl_logo = QLabel()
        from PySide6.QtSvg import QSvgRenderer
        from PySide6.QtGui import QPainter, QPixmap
        pm_logo = QPixmap(255, 255)
        pm_logo.fill(Qt.transparent)
        p_logo = QPainter(pm_logo)
        QSvgRenderer(icon_path).render(p_logo)
        p_logo.end()
        lbl_logo.setPixmap(pm_logo)
        lbl_logo.setAlignment(Qt.AlignCenter)
        hbox.addWidget(lbl_logo)

        # Bloque de texto elegante a la derecha
        v_text = QVBoxLayout()
        v_text.setSpacing(6)
        v_text.addStretch()

        lbl_title = QLabel(
            "<span style='color:#0277BD; font-size:38px; font-weight:300;'>Zampo</span>"
            "<span style='color:#01579B; font-size:38px; font-weight:800;'>TAB</span>"
        )
        v_text.addWidget(lbl_title)

        lbl_ver = QLabel("v 1.00")
        lbl_ver.setFont(QFont("Sans", 11, QFont.Bold))
        lbl_ver.setStyleSheet("color: #111111;")
        v_text.addWidget(lbl_ver)

        v_text.addSpacing(6)

        lbl_author = QLabel("Josué Morales")
        lbl_author.setFont(QFont("Sans", 12, QFont.Bold))
        lbl_author.setStyleSheet("color: #263238;")
        v_text.addWidget(lbl_author)

        lbl_lic = QLabel("Bajo licencia GNU GPL v3.0")
        lbl_lic.setFont(QFont("Sans", 9))
        lbl_lic.setStyleSheet("color: #455A64;")
        v_text.addWidget(lbl_lic)

        v_text.addSpacing(12)

        lbl_motto = QLabel("“Aprende, crea y comparte”")
        lbl_motto.setFont(QFont("Sans", 12, QFont.Bold, True))
        lbl_motto.setStyleSheet("color: #0277BD;")
        v_text.addWidget(lbl_motto)

        v_text.addStretch()
        hbox.addLayout(v_text, stretch=1)
