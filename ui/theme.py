"""Approved design tokens and application-wide Qt styling."""
from pathlib import Path

from PyQt6.QtGui import QFont, QFontDatabase, QPalette, QColor
from PyQt6.QtWidgets import QApplication

RESOURCES = Path(__file__).resolve().parent.parent / "resources"
COLORS = {
    "background": "#191C21", "surface": "#20242B", "editor": "#15181D",
    "border": "#353B46", "text": "#ECEFF4", "muted": "#929CA9",
    "accent": "#81A1C1", "success": "#A3BE8C", "warning": "#EBCB8B",
    "error": "#BF616A", "number": "#B48EAD", "key": "#88C0D0",
    "string": "#A3BE8C",
}
DEFAULT_SIZE = (860, 520)
MINIMUM_SIZE = (720, 460)
OUTER_PADDING = 16
COMPONENT_GAP = 8
SECTION_GAP = 16
TITLE_HEIGHT = 44
FOOTER_HEIGHT = 34


def code_font() -> QFont:
    families = QFontDatabase.families()
    font = QFont("JetBrains Mono") if "JetBrains Mono" in families else QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPixelSize(13)
    return font


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont("Inter" if "Inter" in QFontDatabase.families() else "Noto Sans")
    font.setPixelSize(13)
    app.setFont(font)
    palette = QPalette()
    for role, token in (
        (QPalette.ColorRole.Window, "background"),
        (QPalette.ColorRole.WindowText, "text"),
        (QPalette.ColorRole.Base, "editor"),
        (QPalette.ColorRole.Text, "text"),
        (QPalette.ColorRole.Button, "surface"),
        (QPalette.ColorRole.ButtonText, "text"),
        (QPalette.ColorRole.Highlight, "accent"),
        (QPalette.ColorRole.HighlightedText, "background"),
        (QPalette.ColorRole.PlaceholderText, "muted"),
    ):
        palette.setColor(role, QColor(COLORS[token]))
    app.setPalette(palette)
    qss = (RESOURCES / "styles/dark.qss").read_text(encoding="utf-8")
    for token, value in COLORS.items():
        qss = qss.replace("@" + token + "@", value)
    app.setStyleSheet(qss.replace("@icons@", (RESOURCES / "icons").as_posix()))
