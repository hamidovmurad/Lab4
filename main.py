"""Entry point for Lab 4 – Diagram Editor (Qt Quick / QML + PySide6)."""

from pathlib import Path
import sys

from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

import canvas  # noqa: F401  registers DiagramCanvas under "import DiagramEditor"
from editor import DiagramEditor


def main() -> int:
    app = QGuiApplication(sys.argv)
    QQuickStyle.setStyle("Fusion")

    editor = DiagramEditor()

    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"editor": editor})
    engine.load(Path(__file__).resolve().parent / "Main.qml")
    if not engine.rootObjects():
        return 1

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
