"""QUndoCommand classes for every diagram edit operation."""

from PySide6.QtGui import QUndoCommand

from geometry import Shape
from model import ShapeListModel

CMD_GEOMETRY = 1001
CMD_LINE_WIDTH = 1002


class AddShapeCommand(QUndoCommand):
    def __init__(self, model: ShapeListModel, shape: Shape, select_cb):
        super().__init__("Add")
        self.model = model
        self.shape = shape.copy()
        self.select_cb = select_cb

    def redo(self) -> None:
        self.model.insert_shape(self.model.rowCount(), self.shape)
        self.select_cb(self.shape.id)

    def undo(self) -> None:
        self.model.remove_shape(self.shape.id)
        self.select_cb(-1)


class DeleteShapeCommand(QUndoCommand):
    def __init__(self, model: ShapeListModel, shape_id: int, select_cb):
        super().__init__("Delete")
        self.model = model
        self.shape_id = shape_id
        self.select_cb = select_cb
        idx = model.index_of_id(shape_id)
        shape = model.get_shape(shape_id)
        self.saved_index = idx
        self.saved_shape = shape.copy() if shape is not None else None

    def redo(self) -> None:
        if self.saved_shape is None:
            return
        self.model.remove_shape(self.shape_id)
        self.select_cb(-1)

    def undo(self) -> None:
        if self.saved_shape is None:
            return
        self.model.insert_shape(self.saved_index, self.saved_shape)
        self.select_cb(self.shape_id)


class GeometryCommand(QUndoCommand):
    """Handles Move and Resize. Merges consecutive mouse events sharing the same drag_id."""

    def __init__(
        self,
        model: ShapeListModel,
        shape_id: int,
        old_geom: tuple[float, float, float, float],
        new_geom: tuple[float, float, float, float],
        is_resize: bool,
        drag_id: int,
    ):
        super().__init__("Resize" if is_resize else "Move")
        self.model = model
        self.shape_id = shape_id
        self.old_geom = old_geom
        self.new_geom = new_geom
        self.is_resize = is_resize
        self.drag_id = drag_id

    def id(self) -> int:
        return CMD_GEOMETRY

    def mergeWith(self, other: QUndoCommand) -> bool:
        if not isinstance(other, GeometryCommand):
            return False
        if (
            other.shape_id != self.shape_id
            or other.drag_id != self.drag_id
            or other.is_resize != self.is_resize
        ):
            return False
        self.new_geom = other.new_geom
        return True

    def redo(self) -> None:
        self.model.set_geometry(self.shape_id, *self.new_geom)

    def undo(self) -> None:
        self.model.set_geometry(self.shape_id, *self.old_geom)


class PropertyCommand(QUndoCommand):
    """Changes name, fill, stroke, or line_width. Consecutive line_width edits merge."""

    LABELS = {
        "name": "Rename",
        "fill": "Fill Colour",
        "stroke": "Line Colour",
        "line_width": "Line Width",
    }

    def __init__(
        self,
        model: ShapeListModel,
        shape_id: int,
        field: str,
        old_value,
        new_value,
    ):
        super().__init__(self.LABELS.get(field, "Edit"))
        self.model = model
        self.shape_id = shape_id
        self.field = field
        self.old_value = old_value
        self.new_value = new_value

    def id(self) -> int:
        return CMD_LINE_WIDTH if self.field == "line_width" else -1

    def mergeWith(self, other: QUndoCommand) -> bool:
        if not isinstance(other, PropertyCommand):
            return False
        if other.shape_id != self.shape_id or other.field != "line_width":
            return False
        self.new_value = other.new_value
        return True

    def redo(self) -> None:
        self.model.set_field(self.shape_id, self.field, self.new_value)

    def undo(self) -> None:
        self.model.set_field(self.shape_id, self.field, self.old_value)


class ZOrderCommand(QUndoCommand):
    def __init__(
        self, model: ShapeListModel, old_index: int, new_index: int, label: str
    ):
        super().__init__(label)
        self.model = model
        self.old_index = old_index
        self.new_index = new_index

    def redo(self) -> None:
        self.model.move_shape(self.old_index, self.new_index)

    def undo(self) -> None:
        self.model.move_shape(self.new_index, self.old_index)
