"""Colors and the Qt stylesheet."""
BG, CARD, CANVAS, LINE = "#0b0c0f", "#14161b", "#090a0c", "#262a33"
TEXT, MUTED, ACCENT = "#eceef2", "#98a0ae", "#ffb454"
BAD, GOOD = "#ff7b72", "#7ddb9a"

SHEET = f"""
* {{ font-family: "Segoe UI Variable", "Segoe UI", "SF Pro Text", "Noto Sans", sans-serif; font-size: 14px; color: {TEXT}; }}
QMainWindow, QDialog, #page, QScrollArea {{ background: {BG}; border: none; }}
QLabel {{ background: transparent; }}
#pageTitle {{ font-size: 27px; font-weight: 650; padding: 4px 0; }}
#statusBadge {{ color: {ACCENT}; background: #2a2115; border: 1px solid #5f4729; border-radius: 11px; padding: 6px 12px; font-size: 12px; font-weight: 600; }}
#imagePreview {{ background: {CANVAS}; color: {MUTED}; border: 1px dashed #3b414e; border-radius: 10px; padding: 12px; }}
QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar::tab {{ background: #151820; color: {MUTED}; padding: 11px 22px; margin-right: 8px; border: 1px solid {LINE}; border-radius: 9px; }}
QTabBar::tab:selected {{ color: {ACCENT}; background: #2a2115; border-color: #5f4729; }}
QTabBar::tab:disabled {{ color: #565d6a; }}
#sidebar {{ background: #101217; border-right: 1px solid {LINE}; }}
#brand {{ font-size: 19px; font-weight: 650; padding: 6px 8px 18px 8px; }}
#nav {{ text-align: left; background: transparent; border: none; color: {MUTED}; padding: 10px 14px; }}
#nav:hover {{ color: {TEXT}; }}
#nav:checked {{ color: {ACCENT}; background: #2a2115; font-weight: 600; }}
#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; }}
#title {{ font-size: 15px; font-weight: 600; }}
#muted {{ color: {MUTED}; }}
#stat {{ color: {ACCENT}; font-weight: 600; }}
QPushButton {{ background: #1d2027; border: 1px solid {LINE}; border-radius: 9px; padding: 9px 16px; }}
QPushButton:hover {{ border-color: #454c5a; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #666d7a; background: #17191f; }}
#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: #1c1204; font-weight: 600; }}
#primary:hover {{ background: #ffc477; }}
#primary:focus {{ border-color: {TEXT}; }}
#primary:disabled {{ background: #6b5230; border-color: #6b5230; color: #1c1204; }}
#stage {{ background: transparent; border-color: transparent; color: {MUTED}; padding: 6px 2px; font-size: 13px; }}
#stage:checked {{ color: {ACCENT}; background: #2a2115; }}
#ok, #bad {{ border: 1px solid; border-radius: 9px; padding: 7px 10px; }}
#ok {{ color: {GOOD}; border-color: #2c5a3c; }}
#bad {{ color: {BAD}; border-color: #6b302c; }}
#toast {{ background: #2b1a19; color: #ffd2ce; border: 1px solid #6b302c; border-radius: 11px; padding: 10px 18px; }}
QComboBox, QSpinBox {{ background: {BG}; border: 1px solid {LINE}; border-radius: 7px; padding: 6px 8px; }}
QComboBox QAbstractItemView {{ background: {CARD}; color: {TEXT}; selection-background-color: #7a5527; }}
QCheckBox {{ background: transparent; spacing: 8px; }}
QTextEdit {{ background: {BG}; border: 1px solid {LINE}; border-radius: 9px; padding: 9px 11px; selection-background-color: #7a5527; }}
QLineEdit {{ background: {BG}; border: 1px solid {LINE}; border-radius: 9px; padding: 9px 11px; selection-background-color: #7a5527; }}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {ACCENT}; }}
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled {{ background: #454c5a; }}
QTableWidget {{ background: {CARD}; border: none; gridline-color: {LINE}; }}
QHeaderView::section {{ background: {CARD}; color: {MUTED}; border: none; border-bottom: 1px solid {LINE}; padding: 6px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #333945; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; }}
"""
