"""Cute pink theme."""
ACCENT = "#FF6FA8"      # hot pink
ACCENT_HOVER = "#FF8FBC"
ACCENT_SOFT = "#FFE0EC"
BG = "#FFF0F6"
CARD = "#FFFFFF"
BORDER = "#FFC2DA"
TEXT = "#5A2A45"
MUTED = "#B0809A"
PLUM = "#3A1F2E"
GREEN = "#4CD6A0"       # mint
RED = "#FF5470"
AMBER = "#FFB347"

QSS = f"""
* {{ font-family: 'Nunito', 'Quicksand', 'Segoe UI'; font-size: 13px; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#card {{ background: {CARD}; border: 2px solid {BORDER}; border-radius: 18px; }}
QLabel#h {{ font-size: 11px; font-weight: 700; color: {MUTED}; letter-spacing: 1px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#big {{ font-size: 16px; font-weight: 700; color: {ACCENT}; }}
QPushButton {{ background: {ACCENT_SOFT}; border: 2px solid {BORDER}; border-radius: 14px;
    padding: 7px 16px; font-weight: 600; }}
QPushButton:hover {{ background: #FFD0E3; }}
QPushButton:pressed {{ background: #FFC2DA; }}
QPushButton:disabled {{ color: #D9B8C9; background: #FFF6FA; border-color: #FFE3EE; }}
QPushButton#primary {{ background: {ACCENT}; border: none; color: white; font-weight: 700; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #FFC9DD; color: #FFF; }}
QPushButton#success {{ background: {GREEN}; border: none; color: #0E3A2A; font-weight: 800; }}
QPushButton#success:hover {{ background: #6FE3B2; }}
QPushButton#success:disabled {{ background: #C8F1E1; color: #7FB8A2; }}
QPushButton#danger {{ background: {RED}; border: none; color: white; font-weight: 800; }}
QPushButton#danger:disabled {{ background: #FFC4CE; color: #FFF; }}
QPushButton#mode {{ padding: 9px 0; font-weight: 700; }}
QPushButton#mode:checked {{ background: {ACCENT}; border-color: {ACCENT}; color: white; }}
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QPlainTextEdit {{
    background: #FFFFFF; border: 2px solid {BORDER}; border-radius: 12px; padding: 5px 10px;
    selection-background-color: {ACCENT}; selection-color: white; }}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: #FFFFFF; border: 2px solid {BORDER};
    selection-background-color: {ACCENT}; selection-color: white; }}
QListWidget {{ background: #FFFFFF; border: 2px solid {BORDER}; border-radius: 14px; padding: 4px; }}
QListWidget::item {{ padding: 6px 8px; border-radius: 10px; }}
QListWidget::item:selected {{ background: {ACCENT}; color: white; }}
QProgressBar {{ background: #FFFFFF; border: 2px solid {BORDER}; border-radius: 9px;
    height: 14px; text-align: center; font-size: 10px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 7px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
    width: 20px; border: none; background: transparent; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::down-button:hover {{ background: {ACCENT_SOFT}; border-radius: 6px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ width: 0; height: 0; border-left: 4px solid transparent;
    border-right: 4px solid transparent; border-bottom: 6px solid {ACCENT}; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ width: 0; height: 0; border-left: 4px solid transparent;
    border-right: 4px solid transparent; border-top: 6px solid {ACCENT}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 6px; border: 2px solid {BORDER};
    background: #FFFFFF; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QPlainTextEdit {{ font-family: Consolas; font-size: 12px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: #FFFFFF; color: {TEXT}; border: 2px solid {BORDER}; }}
QWidget#kiosk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #FFE3EF, stop:1 #FFF6FA); }}
QLabel#kioskTitle {{ font-size: 34px; font-weight: 800; color: {ACCENT}; }}
QLabel#kioskSub {{ font-size: 16px; color: {MUTED}; }}
QLabel#kioskText {{ font-size: 20px; font-weight: 700; }}
"""
