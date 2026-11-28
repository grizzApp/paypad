"""Render actual widgets offscreen with empty editors; never access clipboard."""
from pathlib import Path

from tests.qt_support import APP
from ui.main_window import MainWindow


def main() -> None:
    output = Path("docs/evidence")
    output.mkdir(exist_ok=True)
    window = MainWindow()
    window.show()
    APP.processEvents()
    for name, width, height in (("default", 860, 520), ("minimum", 720, 460)):
        window.resize(width, height)
        APP.processEvents()
        path = output / f"phase1-offscreen-{name}.png"
        if not window.grab().save(str(path)):
            raise RuntimeError("Unable to save offscreen render")
        print(f"{path}: {width}x{height} logical pixels (offscreen, not KDE evidence)")
    window.finish_close()


if __name__ == "__main__":
    main()
