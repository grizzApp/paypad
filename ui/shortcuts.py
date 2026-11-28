"""Window-scoped shortcuts. Future feature bindings remain unclaimed."""
from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut

from ui.main_window import MainWindow


def install_shortcuts(window: MainWindow, actions: dict[str, Callable[[], None]]) -> list[QShortcut]:
    bindings: dict[str, Callable[[], None]] = {
        "Ctrl+1": lambda: window.select_workspace(0),
        "Ctrl+2": lambda: window.select_workspace(1),
        "Ctrl+3": lambda: window.select_workspace(2),
        "Ctrl+L": lambda: focus_runner(window),
        "Ctrl+K": lambda: focus_history(window),
        "Ctrl+,": window.show_preferences,
        "Ctrl+Shift+V": actions["clipboard"],
        "Escape": actions["dismiss"],
        "Ctrl+Q": actions["quit"],
    }
    shortcuts = []
    for sequence, callback in bindings.items():
        shortcut = QShortcut(QKeySequence(sequence), window)
        shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        shortcut.activated.connect(callback)
        shortcuts.append(shortcut)
    return shortcuts


def focus_runner(window: MainWindow) -> None:
    window.select_workspace(1)
    window.runner.url.setFocus()
    window.runner.url.selectAll()


def focus_history(window: MainWindow) -> None:
    window.select_workspace(2)
    window.history.search.setFocus()
