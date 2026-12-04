"""Custom QQuickPaintedItem canvas and shared QPainter shape renderer."""

import math
from typing import Optional

from PySide6.QtCore import Property, QObject, QPointF, QRectF, Qt, Signal, Slot
from PySide6.QtGui import QColor, QCursor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtQml import QmlElement
from PySide6.QtQuick import QQuickPaintedItem

from geometry import (
    Shape,
    find_topmost_shape,
    get_shape_handles,
    hit_test_handles,
    make_new_shape_geometry,
    resize_shape_geometry,
    scene_to_screen,
    screen_to_scene,
    shapes_bounding_box,
    zoom_around_point,
)

QML_IMPORT_NAME = "DiagramEditor"
QML_IMPORT_MAJOR_VERSION = 1

HANDLE_SIZE_PX = 8.0

HANDLE_CURSORS = {
    "nw": Qt.SizeFDiagCursor,
    "se": Qt.SizeFDiagCursor,
    "ne": Qt.SizeBDiagCursor,
    "sw": Qt.SizeBDiagCursor,
    "n": Qt.SizeVerCursor,
    "s": Qt.SizeVerCursor,
    "e": Qt.SizeHorCursor,
    "w": Qt.SizeHorCursor,
    "start": Qt.SizeFDiagCursor,
    "end": Qt.SizeFDiagCursor,
}


def draw_single_shape(p: QPainter, shape: Shape, dashed: bool = False) -> None:
    """Draw one shape in scene coordinates using QPainter."""
    pen_style = Qt.DashLine if dashed else Qt.SolidLine
    stroke_color = QColor(shape.stroke)

    if shape.kind == "rect":
        p.setPen(QPen(stroke_color, shape.line_width, pen_style))
        p.setBrush(QColor(shape.fill) if shape.fill else Qt.NoBrush)
        p.drawRoundedRect(QRectF(shape.x, shape.y, shape.w, shape.h), 6.0, 6.0)
        return

    if shape.kind == "ellipse":
        p.setPen(QPen(stroke_color, shape.line_width, pen_style))
        p.setBrush(QColor(shape.fill) if shape.fill else Qt.NoBrush)
        p.drawEllipse(QRectF(shape.x, shape.y, shape.w, shape.h))
        return

    if shape.kind == "arrow":
        x1, y1 = shape.x, shape.y
        x2, y2 = shape.x + shape.w, shape.y + shape.h
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length < 1.0:
            return

        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        head_len = min(length * 0.7, max(10.0, shape.line_width * 3.0))
        head_half_w = head_len * 0.45
        bx = x2 - ux * head_len
        by = y2 - uy * head_len

        p.setPen(
            QPen(
                stroke_color,
                shape.line_width,
                pen_style,
                Qt.RoundCap,
                Qt.RoundJoin,
            )
        )
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(x1, y1), QPointF(bx + ux * 1.5, by + uy * 1.5))

        head = QPolygonF(
            [
                QPointF(x2, y2),
                QPointF(bx + px * head_half_w, by + py * head_half_w),
                QPointF(bx - px * head_half_w, by - py * head_half_w),
            ]
        )
        p.setPen(Qt.NoPen)
        p.setBrush(stroke_color)
        p.drawPolygon(head)


def draw_shapes(p: QPainter, shapes: list[Shape]) -> None:
    """Draw all shapes in z-order (shared between canvas and PNG export)."""
    for shape in shapes:
        draw_single_shape(p, shape, dashed=False)


def export_shapes_png(shapes: list[Shape], file_path: str, margin: int = 20) -> None:
    """Export all shapes on a white background with a small margin to a PNG file."""
    bounds = shapes_bounding_box(shapes)
    if bounds is None:
        img = QImage(240, 160, QImage.Format_ARGB32)
        img.fill(QColor("#ffffff"))
        if not img.save(file_path, "PNG"):
            raise RuntimeError("Could not save PNG image.")
        return

    min_x, min_y, max_x, max_y = bounds
    width = max(1, int(math.ceil(max_x - min_x + 2 * margin)))
    height = max(1, int(math.ceil(max_y - min_y + 2 * margin)))

    img = QImage(width, height, QImage.Format_ARGB32)
    img.fill(QColor("#ffffff"))

    painter = QPainter(img)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(margin - min_x, margin - min_y)
    draw_shapes(painter, shapes)
    painter.end()

    if not img.save(file_path, "PNG"):
        raise RuntimeError("Could not save PNG image.")


@QmlElement
class DiagramCanvas(QQuickPaintedItem):
    editorChanged = Signal()
    viewChanged = Signal()
    cursorMoved = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptedMouseButtons(Qt.LeftButton | Qt.MiddleButton)
        self.setAcceptHoverEvents(True)
        self.setFlag(QQuickPaintedItem.ItemAcceptsInputMethod, True)

        self._editor = None
        self._zoom: float = 1.0
        self._pan_x: float = 0.0
        self._pan_y: float = 0.0
        self._cursor_sx: float = 0.0
        self._cursor_sy: float = 0.0

        # Mouse interaction state
        self._drag_mode: Optional[str] = None  # "move", "resize", "pan", "create"
        self._drag_id: int = 0
        self._target_id: int = -1
        self._active_handle: str = ""
        self._orig_geom: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self._press_screen: tuple[float, float] = (0.0, 0.0)
        self._press_scene: tuple[float, float] = (0.0, 0.0)
        self._curr_scene: tuple[float, float] = (0.0, 0.0)
        self._pan_start_mouse: tuple[float, float] = (0.0, 0.0)
        self._pan_start_offset: tuple[float, float] = (0.0, 0.0)
        self._create_kind: str = "rect"
        self._has_dragged: bool = False

    # --- QML properties ---

    @Property(QObject, notify=editorChanged)
    def editor(self):
        return self._editor

    @editor.setter
    def editor(self, value) -> None:
        if self._editor is value:
            return
        if self._editor is not None:
            self._editor.canvasUpdateRequested.disconnect(self.update)
            self._editor.activeToolChanged.disconnect(self._on_tool_changed)
        self._editor = value
        if self._editor is not None:
            self._editor.canvasUpdateRequested.connect(self.update)
            self._editor.activeToolChanged.connect(self._on_tool_changed)
        self.editorChanged.emit()
        self.update()

    @Property(int, notify=viewChanged)
    def zoomPercent(self) -> int:
        return int(round(self._zoom * 100))

    @Property(int, notify=cursorMoved)
    def cursorSceneX(self) -> int:
        return int(round(self._cursor_sx))

    @Property(int, notify=cursorMoved)
    def cursorSceneY(self) -> int:
        return int(round(self._cursor_sy))

    # --- Zoom and view slots ---

    @Slot()
    def zoomIn(self) -> None:
        self._zoom_at_center(self._zoom * 1.25)

    @Slot()
    def zoomOut(self) -> None:
        self._zoom_at_center(self._zoom / 1.25)

    @Slot()
    def resetZoom(self) -> None:
        self._zoom_at_center(1.0)

    def _zoom_at_center(self, target_zoom: float) -> None:
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        self._zoom, self._pan_x, self._pan_y = zoom_around_point(
            self._zoom, target_zoom, self._pan_x, self._pan_y, cx, cy
        )
        self.viewChanged.emit()
        self.update()

    @Slot()
    def fitToView(self) -> None:
        if self._editor is None:
            return
        bounds = shapes_bounding_box(self._editor.shapes)
        if bounds is None or self.width() <= 10 or self.height() <= 10:
            self._zoom = 1.0
            self._pan_x = 0.0
            self._pan_y = 0.0
        else:
            min_x, min_y, max_x, max_y = bounds
            bw = max(1.0, max_x - min_x)
            bh = max(1.0, max_y - min_y)
            margin = 40.0
            avail_w = max(40.0, self.width() - 2 * margin)
            avail_h = max(40.0, self.height() - 2 * margin)
            new_zoom = max(0.2, min(5.0, min(avail_w / bw, avail_h / bh)))
            cx = (min_x + max_x) / 2.0
            cy = (min_y + max_y) / 2.0
            self._zoom = new_zoom
            self._pan_x = self.width() / 2.0 - cx * new_zoom
            self._pan_y = self.height() / 2.0 - cy * new_zoom
        self.viewChanged.emit()
        self.update()

    @Slot()
    def cancelInteraction(self) -> None:
        if self._drag_mode is not None:
            self._drag_mode = None
            self.update()

    # --- Painting ---

    def paint(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        h = self.height()

        # 1. Background
        p.fillRect(QRectF(0, 0, w, h), QColor("#f6f7f9"))

        # 2. Light scene grid
        self._draw_grid(p, w, h)

        if self._editor is None:
            return

        # 3. Shapes in scene coordinates (screen = scene * zoom + pan)
        p.save()
        p.translate(self._pan_x, self._pan_y)
        p.scale(self._zoom, self._zoom)
        draw_shapes(p, self._editor.shapes)

        # Dashed preview when dragging to draw a new shape
        if self._drag_mode == "create" and self._has_dragged:
            px, py, pw, ph = make_new_shape_geometry(
                self._create_kind,
                self._press_scene[0],
                self._press_scene[1],
                self._curr_scene[0],
                self._curr_scene[1],
                is_click=False,
            )
            preview = Shape(
                id=-1,
                kind=self._create_kind,
                x=px,
                y=py,
                w=pw,
                h=ph,
                name="Preview",
                fill="" if self._create_kind == "arrow" else "#402563eb",
                stroke="#2563eb",
                line_width=2,
            )
            draw_single_shape(p, preview, dashed=True)
        p.restore()

        # 4. Selection frame & constant-size screen handles
        selected = self._editor.shapesModel.get_shape(self._editor.selectedId)
        if selected is not None:
            self._draw_selection_overlay(p, selected)

    def _draw_grid(self, p: QPainter, w: float, h: float) -> None:
        step = 20.0
        if step * self._zoom < 8.0:
            step = 50.0
        sx0, sy0 = screen_to_scene(0.0, 0.0, self._zoom, self._pan_x, self._pan_y)
        sx1, sy1 = screen_to_scene(w, h, self._zoom, self._pan_x, self._pan_y)

        p.save()
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setPen(QPen(QColor("#e6e9ef"), 1))

        gx = math.floor(sx0 / step) * step
        while gx <= sx1:
            px, _ = scene_to_screen(gx, 0.0, self._zoom, self._pan_x, self._pan_y)
            p.drawLine(QPointF(px, 0.0), QPointF(px, h))
            gx += step

        gy = math.floor(sy0 / step) * step
        while gy <= sy1:
            _, py = scene_to_screen(0.0, gy, self._zoom, self._pan_x, self._pan_y)
            p.drawLine(QPointF(0.0, py), QPointF(w, py))
            gy += step
        p.restore()

    def _draw_selection_overlay(self, p: QPainter, shape: Shape) -> None:
        sx1, sy1 = scene_to_screen(
            shape.x, shape.y, self._zoom, self._pan_x, self._pan_y
        )
        sx2, sy2 = scene_to_screen(
            shape.x + shape.w,
            shape.y + shape.h,
            self._zoom,
            self._pan_x,
            self._pan_y,
        )

        dash_pen = QPen(QColor("#2563eb"), 1.2, Qt.DashLine)
        p.setPen(dash_pen)
        p.setBrush(Qt.NoBrush)
        if shape.kind == "arrow":
            p.drawLine(QPointF(sx1, sy1), QPointF(sx2, sy2))
        else:
            p.drawRect(QRectF(sx1, sy1, sx2 - sx1, sy2 - sy1))

        half = HANDLE_SIZE_PX / 2.0
        p.setPen(QPen(QColor("#2563eb"), 1.5))
        p.setBrush(QColor("#ffffff"))
        for _name, hx, hy in get_shape_handles(shape):
            shx, shy = scene_to_screen(hx, hy, self._zoom, self._pan_x, self._pan_y)
            p.drawRect(QRectF(shx - half, shy - half, HANDLE_SIZE_PX, HANDLE_SIZE_PX))

    # --- Mouse and wheel events ---

    def _on_tool_changed(self) -> None:
        if self._editor is None:
            return
        if self._editor.activeTool != "select":
            self.setCursor(QCursor(Qt.CrossCursor))
        else:
            self.setCursor(QCursor(Qt.ArrowCursor))

    def _update_hover_cursor(self, mx: float, my: float) -> None:
        if self._editor is None:
            return
        if self._editor.activeTool != "select":
            self.setCursor(QCursor(Qt.CrossCursor))
            return

        sel = self._editor.shapesModel.get_shape(self._editor.selectedId)
        if sel is not None:
            handle = hit_test_handles(
                sel, mx, my, self._zoom, self._pan_x, self._pan_y, half_size_px=6.0
            )
            if handle is not None:
                self.setCursor(QCursor(HANDLE_CURSORS[handle]))
                return

        sx, sy = screen_to_scene(mx, my, self._zoom, self._pan_x, self._pan_y)
        hit = find_topmost_shape(
            self._editor.shapes, sx, sy, arrow_padding=6.0 / self._zoom
        )
        if hit is not None:
            self.setCursor(QCursor(Qt.SizeAllCursor))
        else:
            self.setCursor(QCursor(Qt.ArrowCursor))

    def _update_cursor_scene_pos(self, mx: float, my: float) -> None:
        self._cursor_sx, self._cursor_sy = screen_to_scene(
            mx, my, self._zoom, self._pan_x, self._pan_y
        )
        self.cursorMoved.emit()

    def hoverMoveEvent(self, event) -> None:
        pos = event.position()
        mx, my = pos.x(), pos.y()
        self._update_cursor_scene_pos(mx, my)
        self._update_hover_cursor(mx, my)

    def mousePressEvent(self, event) -> None:
        self.forceActiveFocus()
        if self._editor is None:
            return

        pos = event.position()
        mx, my = pos.x(), pos.y()
        sx, sy = screen_to_scene(mx, my, self._zoom, self._pan_x, self._pan_y)
        self._update_cursor_scene_pos(mx, my)

        if event.button() == Qt.MiddleButton:
            self._drag_mode = "pan"
            self._pan_start_mouse = (mx, my)
            self._pan_start_offset = (self._pan_x, self._pan_y)
            self.setCursor(QCursor(Qt.ClosedHandCursor))
            return

        if event.button() != Qt.LeftButton:
            return

        tool = self._editor.activeTool
        if tool in ("rect", "ellipse", "arrow"):
            self._drag_mode = "create"
            self._create_kind = tool
            self._press_screen = (mx, my)
            self._press_scene = (sx, sy)
            self._curr_scene = (sx, sy)
            self._has_dragged = False
            self.setCursor(QCursor(Qt.CrossCursor))
            return

        # Select tool: 1) check handles of selected shape
        sel = self._editor.shapesModel.get_shape(self._editor.selectedId)
        if sel is not None:
            handle = hit_test_handles(
                sel, mx, my, self._zoom, self._pan_x, self._pan_y, half_size_px=6.0
            )
            if handle is not None:
                self._drag_id += 1
                self._drag_mode = "resize"
                self._target_id = sel.id
                self._active_handle = handle
                self._orig_geom = (sel.x, sel.y, sel.w, sel.h)
                self.setCursor(QCursor(HANDLE_CURSORS[handle]))
                return

        # 2) Check topmost shape under cursor
        hit = find_topmost_shape(
            self._editor.shapes, sx, sy, arrow_padding=6.0 / self._zoom
        )
        if hit is not None:
            self._editor.selectShape(hit.id)
            self._drag_id += 1
            self._drag_mode = "move"
            self._target_id = hit.id
            self._press_scene = (sx, sy)
            self._orig_geom = (hit.x, hit.y, hit.w, hit.h)
            self.setCursor(QCursor(Qt.SizeAllCursor))
            return

        # 3) Empty space: deselect and start panning
        self._editor.clearSelection()
        self._drag_mode = "pan"
        self._pan_start_mouse = (mx, my)
        self._pan_start_offset = (self._pan_x, self._pan_y)
        self.setCursor(QCursor(Qt.ClosedHandCursor))

    def mouseMoveEvent(self, event) -> None:
        if self._editor is None or self._drag_mode is None:
            return

        pos = event.position()
        mx, my = pos.x(), pos.y()

        if self._drag_mode == "pan":
            self._pan_x = self._pan_start_offset[0] + (mx - self._pan_start_mouse[0])
            self._pan_y = self._pan_start_offset[1] + (my - self._pan_start_mouse[1])
            self._update_cursor_scene_pos(mx, my)
            self.viewChanged.emit()
            self.update()
            return

        self._update_cursor_scene_pos(mx, my)
        sx, sy = screen_to_scene(mx, my, self._zoom, self._pan_x, self._pan_y)

        if self._drag_mode == "move":
            dx = sx - self._press_scene[0]
            dy = sy - self._press_scene[1]
            ox, oy, ow, oh = self._orig_geom
            self._editor.apply_geometry_drag(
                self._target_id, ox + dx, oy + dy, ow, oh, False, self._drag_id
            )
            return

        if self._drag_mode == "resize":
            shape = self._editor.shapesModel.get_shape(self._target_id)
            if shape is not None:
                nx, ny, nw, nh = resize_shape_geometry(
                    shape.kind, self._orig_geom, self._active_handle, sx, sy
                )
                self._editor.apply_geometry_drag(
                    self._target_id, nx, ny, nw, nh, True, self._drag_id
                )
            return

        if self._drag_mode == "create":
            if math.hypot(mx - self._press_screen[0], my - self._press_screen[1]) >= 4.0:
                self._has_dragged = True
            self._curr_scene = (sx, sy)
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._editor is None:
            return

        pos = event.position()
        mx, my = pos.x(), pos.y()

        if self._drag_mode == "create" and event.button() == Qt.LeftButton:
            sx, sy = screen_to_scene(mx, my, self._zoom, self._pan_x, self._pan_y)
            geom = make_new_shape_geometry(
                self._create_kind,
                self._press_scene[0],
                self._press_scene[1],
                sx,
                sy,
                is_click=not self._has_dragged,
            )
            kind = self._create_kind
            self._drag_mode = None
            self._editor.create_shape_from_canvas(kind, *geom)
            self.update()
        else:
            self._drag_mode = None

        self._update_hover_cursor(mx, my)

    def wheelEvent(self, event) -> None:
        angle = event.angleDelta().y()
        if angle == 0:
            return
        factor = 1.15 if angle > 0 else (1.0 / 1.15)
        pos = event.position()
        self._zoom, self._pan_x, self._pan_y = zoom_around_point(
            self._zoom,
            self._zoom * factor,
            self._pan_x,
            self._pan_y,
            pos.x(),
            pos.y(),
        )
        self._update_cursor_scene_pos(pos.x(), pos.y())
        self.viewChanged.emit()
        self.update()
        event.accept()
