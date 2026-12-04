"""Qt list model holding the diagram shapes in z-order."""

from typing import Optional

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, Signal

from geometry import KIND_LABELS, Shape


class ShapeListModel(QAbstractListModel):
    ShapeIdRole = Qt.UserRole + 1
    NameRole = Qt.UserRole + 2
    KindRole = Qt.UserRole + 3
    KindLabelRole = Qt.UserRole + 4
    FillRole = Qt.UserRole + 5
    StrokeRole = Qt.UserRole + 6
    LineWidthRole = Qt.UserRole + 7

    shapesChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._shapes: list[Shape] = []

    @property
    def shapes(self) -> list[Shape]:
        return self._shapes

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._shapes)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._shapes)):
            return None
        shape = self._shapes[index.row()]
        if role == self.ShapeIdRole:
            return shape.id
        if role == self.NameRole:
            return shape.name
        if role == self.KindRole:
            return shape.kind
        if role == self.KindLabelRole:
            return KIND_LABELS.get(shape.kind, shape.kind)
        if role == self.FillRole:
            return shape.fill
        if role == self.StrokeRole:
            return shape.stroke
        if role == self.LineWidthRole:
            return shape.line_width
        return None

    def roleNames(self) -> dict[int, bytes]:
        return {
            self.ShapeIdRole: b"shapeId",
            self.NameRole: b"name",
            self.KindRole: b"kind",
            self.KindLabelRole: b"kindLabel",
            self.FillRole: b"fill",
            self.StrokeRole: b"stroke",
            self.LineWidthRole: b"lineWidth",
        }

    def index_of_id(self, shape_id: int) -> int:
        for i, shape in enumerate(self._shapes):
            if shape.id == shape_id:
                return i
        return -1

    def get_shape(self, shape_id: int) -> Optional[Shape]:
        idx = self.index_of_id(shape_id)
        if idx == -1:
            return None
        return self._shapes[idx]

    def insert_shape(self, index: int, shape: Shape) -> None:
        index = max(0, min(index, len(self._shapes)))
        self.beginInsertRows(QModelIndex(), index, index)
        self._shapes.insert(index, shape.copy())
        self.endInsertRows()
        self.shapesChanged.emit()

    def remove_shape(self, shape_id: int) -> Optional[tuple[int, Shape]]:
        idx = self.index_of_id(shape_id)
        if idx == -1:
            return None
        self.beginRemoveRows(QModelIndex(), idx, idx)
        removed = self._shapes.pop(idx)
        self.endRemoveRows()
        self.shapesChanged.emit()
        return idx, removed

    def set_geometry(
        self, shape_id: int, x: float, y: float, w: float, h: float
    ) -> None:
        idx = self.index_of_id(shape_id)
        if idx == -1:
            return
        s = self._shapes[idx]
        s.x, s.y, s.w, s.h = x, y, w, h
        self.shapesChanged.emit()

    def set_field(self, shape_id: int, field: str, value) -> None:
        idx = self.index_of_id(shape_id)
        if idx == -1:
            return
        setattr(self._shapes[idx], field, value)
        model_idx = self.index(idx, 0)
        self.dataChanged.emit(model_idx, model_idx)
        self.shapesChanged.emit()

    def move_shape(self, old_index: int, new_index: int) -> None:
        n = len(self._shapes)
        if old_index == new_index or not (0 <= old_index < n) or not (0 <= new_index < n):
            return
        dest_row = new_index + 1 if new_index > old_index else new_index
        self.beginMoveRows(QModelIndex(), old_index, old_index, QModelIndex(), dest_row)
        shape = self._shapes.pop(old_index)
        self._shapes.insert(new_index, shape)
        self.endMoveRows()
        self.shapesChanged.emit()

    def replace_all(self, shapes: list[Shape]) -> None:
        self.beginResetModel()
        self._shapes = [s.copy() for s in shapes]
        self.endResetModel()
        self.shapesChanged.emit()
