"""Central DiagramEditor QObject exposed to QML and the canvas."""

import json
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QUndoStack

from canvas import export_shapes_png
from commands import (
    AddShapeCommand,
    DeleteShapeCommand,
    GeometryCommand,
    PropertyCommand,
    ZOrderCommand,
)
from geometry import (
    KIND_LABELS,
    Shape,
    is_valid_hex_color,
    is_valid_name,
    next_default_name,
    validate_diagram_dict,
)
from model import ShapeListModel

DEFAULT_FILLS = {
    "rect": "#cfe2ff",
    "ellipse": "#d1e7dd",
    "arrow": "",
}


def _url_to_path(url_or_path: str) -> Path:
    if url_or_path.startswith("file:"):
        return Path(QUrl(url_or_path).toLocalFile())
    return Path(url_or_path)


class DiagramEditor(QObject):
    selectedShapeChanged = Signal()
    activeToolChanged = Signal()
    undoStateChanged = Signal()
    fileStateChanged = Signal()
    shapeCountChanged = Signal()
    statusMessageChanged = Signal()
    canvasUpdateRequested = Signal()
    errorOccurred = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model = ShapeListModel(self)
        self._undo_stack = QUndoStack(self)
        self._selected_id: int = -1
        self._active_tool: str = "select"
        self._next_id: int = 1
        self._file_path: Optional[Path] = None
        self._status_message: str = "Ready"

        self._model.shapesChanged.connect(self._on_model_changed)
        self._undo_stack.canUndoChanged.connect(self._on_undo_changed)
        self._undo_stack.canRedoChanged.connect(self._on_undo_changed)
        self._undo_stack.undoTextChanged.connect(self._on_undo_changed)
        self._undo_stack.redoTextChanged.connect(self._on_undo_changed)
        self._undo_stack.cleanChanged.connect(self._on_clean_changed)
        self._undo_stack.setClean()

    # --- Internal signal wiring ---

    def _on_model_changed(self) -> None:
        if self._selected_id != -1 and self._model.get_shape(self._selected_id) is None:
            self._selected_id = -1
        self.selectedShapeChanged.emit()
        self.shapeCountChanged.emit()
        self.canvasUpdateRequested.emit()

    def _on_undo_changed(self) -> None:
        self.undoStateChanged.emit()

    def _on_clean_changed(self, _is_clean: bool) -> None:
        self.fileStateChanged.emit()

    def _set_status(self, msg: str) -> None:
        if self._status_message != msg:
            self._status_message = msg
            self.statusMessageChanged.emit()

    def _selected_shape(self) -> Optional[Shape]:
        return self._model.get_shape(self._selected_id)

    @property
    def shapes(self) -> list[Shape]:
        return self._model.shapes

    # --- Properties exposed to QML ---

    @Property(QObject, constant=True)
    def shapesModel(self) -> ShapeListModel:
        return self._model

    @Property(int, notify=selectedShapeChanged)
    def selectedId(self) -> int:
        return self._selected_id

    @Property(str, notify=activeToolChanged)
    def activeTool(self) -> str:
        return self._active_tool

    @Property(str, notify=selectedShapeChanged)
    def selectedName(self) -> str:
        s = self._selected_shape()
        return s.name if s else ""

    @Property(str, notify=selectedShapeChanged)
    def selectedKind(self) -> str:
        s = self._selected_shape()
        return s.kind if s else ""

    @Property(str, notify=selectedShapeChanged)
    def selectedKindLabel(self) -> str:
        s = self._selected_shape()
        return KIND_LABELS.get(s.kind, "") if s else ""

    @Property(str, notify=selectedShapeChanged)
    def selectedFill(self) -> str:
        s = self._selected_shape()
        return s.fill if s else ""

    @Property(str, notify=selectedShapeChanged)
    def selectedStroke(self) -> str:
        s = self._selected_shape()
        return s.stroke if s else ""

    @Property(int, notify=selectedShapeChanged)
    def selectedLineWidth(self) -> int:
        s = self._selected_shape()
        return s.line_width if s else 2

    @Property(int, notify=shapeCountChanged)
    def shapeCount(self) -> int:
        return self._model.rowCount()

    @Property(bool, notify=undoStateChanged)
    def canUndo(self) -> bool:
        return self._undo_stack.canUndo()

    @Property(bool, notify=undoStateChanged)
    def canRedo(self) -> bool:
        return self._undo_stack.canRedo()

    @Property(str, notify=undoStateChanged)
    def undoText(self) -> str:
        return self._undo_stack.undoText()

    @Property(str, notify=undoStateChanged)
    def redoText(self) -> str:
        return self._undo_stack.redoText()

    @Property(str, notify=fileStateChanged)
    def fileName(self) -> str:
        return self._file_path.name if self._file_path else "Untitled"

    @Property(bool, notify=fileStateChanged)
    def hasFile(self) -> bool:
        return self._file_path is not None

    @Property(bool, notify=fileStateChanged)
    def isDirty(self) -> bool:
        return not self._undo_stack.isClean()

    @Property(str, notify=statusMessageChanged)
    def statusMessage(self) -> str:
        return self._status_message

    # --- Tool and selection slots ---

    @Slot(str)
    def setActiveTool(self, tool: str) -> None:
        if tool in ("select", "rect", "ellipse", "arrow") and tool != self._active_tool:
            self._active_tool = tool
            self.activeToolChanged.emit()
            self.canvasUpdateRequested.emit()

    @Slot(int)
    def selectShape(self, shape_id: int) -> None:
        if shape_id != -1 and self._model.get_shape(shape_id) is None:
            shape_id = -1
        if self._selected_id != shape_id:
            self._selected_id = shape_id
            self.selectedShapeChanged.emit()
            self.canvasUpdateRequested.emit()

    @Slot()
    def clearSelection(self) -> None:
        self.selectShape(-1)

    @Slot()
    def escapeAction(self) -> None:
        self.setActiveTool("select")
        self.selectShape(-1)

    # --- Shape creation and editing (always via QUndoStack) ---

    def create_shape_from_canvas(
        self, kind: str, x: float, y: float, w: float, h: float
    ) -> None:
        if kind not in ("rect", "ellipse", "arrow"):
            return
        name = next_default_name(self._model.shapes, kind)
        shape = Shape(
            id=self._next_id,
            kind=kind,
            x=x,
            y=y,
            w=w,
            h=h,
            name=name,
            fill=DEFAULT_FILLS[kind],
            stroke="#1f2328",
            line_width=2,
        )
        self._next_id += 1
        self._undo_stack.push(AddShapeCommand(self._model, shape, self.selectShape))
        self.setActiveTool("select")
        self._set_status(f"Last: Add {KIND_LABELS[kind]}")

    def apply_geometry_drag(
        self,
        shape_id: int,
        x: float,
        y: float,
        w: float,
        h: float,
        is_resize: bool,
        drag_id: int,
    ) -> None:
        shape = self._model.get_shape(shape_id)
        if shape is None:
            return
        old_geom = (shape.x, shape.y, shape.w, shape.h)
        new_geom = (x, y, w, h)
        if old_geom == new_geom:
            return
        cmd = GeometryCommand(
            self._model, shape_id, old_geom, new_geom, is_resize, drag_id
        )
        self._undo_stack.push(cmd)
        self._set_status("Last: Resize" if is_resize else "Last: Move")

    @Slot(str, result=bool)
    def setSelectedName(self, new_name: str) -> bool:
        shape = self._selected_shape()
        if shape is None:
            return False
        cleaned = new_name.strip()
        if not is_valid_name(cleaned):
            # Emit signal so QML restores the previous valid name
            self.selectedShapeChanged.emit()
            self._set_status("Name must be 1–40 non-empty characters")
            return False
        if cleaned == shape.name:
            if new_name != cleaned:
                self.selectedShapeChanged.emit()
            return True
        self._undo_stack.push(
            PropertyCommand(self._model, shape.id, "name", shape.name, cleaned)
        )
        self._set_status("Last: Rename")
        return True

    @Slot(str)
    def setSelectedFill(self, color: str) -> None:
        shape = self._selected_shape()
        if shape is None or shape.kind == "arrow" or not is_valid_hex_color(color):
            return
        if color.lower() == shape.fill.lower():
            return
        self._undo_stack.push(
            PropertyCommand(self._model, shape.id, "fill", shape.fill, color.lower())
        )
        self._set_status("Last: Fill Colour")

    @Slot(str)
    def setSelectedStroke(self, color: str) -> None:
        shape = self._selected_shape()
        if shape is None or not is_valid_hex_color(color):
            return
        if color.lower() == shape.stroke.lower():
            return
        self._undo_stack.push(
            PropertyCommand(
                self._model, shape.id, "stroke", shape.stroke, color.lower()
            )
        )
        self._set_status("Last: Line Colour")

    @Slot(int)
    def setSelectedLineWidth(self, width: int) -> None:
        shape = self._selected_shape()
        if shape is None:
            return
        clamped = max(1, min(20, int(width)))
        if clamped == shape.line_width:
            return
        self._undo_stack.push(
            PropertyCommand(
                self._model, shape.id, "line_width", shape.line_width, clamped
            )
        )
        self._set_status("Last: Line Width")

    @Slot()
    def bringToFront(self) -> None:
        if self._selected_id == -1:
            return
        idx = self._model.index_of_id(self._selected_id)
        last = self._model.rowCount() - 1
        if idx == -1 or idx >= last:
            return
        self._undo_stack.push(ZOrderCommand(self._model, idx, last, "To Front"))
        self._set_status("Last: To Front")

    @Slot()
    def sendToBack(self) -> None:
        if self._selected_id == -1:
            return
        idx = self._model.index_of_id(self._selected_id)
        if idx <= 0:
            return
        self._undo_stack.push(ZOrderCommand(self._model, idx, 0, "To Back"))
        self._set_status("Last: To Back")

    @Slot()
    def deleteSelected(self) -> None:
        if self._selected_id == -1:
            return
        self._undo_stack.push(
            DeleteShapeCommand(self._model, self._selected_id, self.selectShape)
        )
        self._set_status("Last: Delete")

    # --- Undo / Redo ---

    @Slot()
    def undo(self) -> None:
        if self._undo_stack.canUndo():
            text = self._undo_stack.undoText()
            self._undo_stack.undo()
            self._set_status(f"Undone: {text}")

    @Slot()
    def redo(self) -> None:
        if self._undo_stack.canRedo():
            text = self._undo_stack.redoText()
            self._undo_stack.redo()
            self._set_status(f"Redone: {text}")

    # --- File operations (New, Open, Save, Export PNG) ---

    @Slot()
    def newDiagram(self) -> None:
        self._model.replace_all([])
        self.selectShape(-1)
        self.setActiveTool("select")
        self._undo_stack.clear()
        self._undo_stack.setClean()
        self._file_path = None
        self.fileStateChanged.emit()
        self._set_status("New diagram")

    @Slot(str, result=bool)
    def openDiagram(self, file_url: str) -> bool:
        path = _url_to_path(file_url)
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
            loaded_shapes = validate_diagram_dict(data)
        except Exception as exc:
            self.errorOccurred.emit(f"Could not open '{path.name}':\n{exc}")
            return False

        self._model.replace_all(loaded_shapes)
        self._next_id = max((s.id for s in loaded_shapes), default=0) + 1
        self.selectShape(-1)
        self.setActiveTool("select")
        self._undo_stack.clear()
        self._undo_stack.setClean()
        self._file_path = path
        self.fileStateChanged.emit()
        self._set_status(f"Opened {path.name}")
        return True

    @Slot(result=bool)
    def saveCurrentDiagram(self) -> bool:
        if self._file_path is None:
            return False
        return self._write_json(self._file_path)

    @Slot(str, result=bool)
    def saveDiagramAs(self, file_url: str) -> bool:
        path = _url_to_path(file_url)
        if path.suffix == "":
            path = path.with_suffix(".json")
        return self._write_json(path)

    def _write_json(self, path: Path) -> bool:
        payload = {
            "version": 1,
            "shapes": [s.to_dict() for s in self._model.shapes],
        }
        try:
            path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        except Exception as exc:
            self.errorOccurred.emit(f"Could not save '{path.name}':\n{exc}")
            return False

        self._file_path = path
        self._undo_stack.setClean()
        self.fileStateChanged.emit()
        self._set_status(f"Saved {path.name}")
        return True

    @Slot(str, result=bool)
    def exportPng(self, file_url: str) -> bool:
        path = _url_to_path(file_url)
        if path.suffix == "":
            path = path.with_suffix(".png")
        try:
            export_shapes_png(self._model.shapes, str(path))
        except Exception as exc:
            self.errorOccurred.emit(f"Could not export PNG:\n{exc}")
            return False

        self._set_status(f"Exported {path.name}")
        return True
