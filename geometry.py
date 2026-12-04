"""Plain Python geometry, hit-testing, resizing, and JSON validation.

Kept free of Qt imports so all geometry rules can be tested directly.
"""

from dataclasses import dataclass, replace
import math
import re
from typing import Optional

VALID_KINDS = ("rect", "ellipse", "arrow")
MIN_BOX_SIZE = 10.0
DEFAULT_BOX_W = 120.0
DEFAULT_BOX_H = 70.0
DEFAULT_ARROW_W = 120.0
DEFAULT_ARROW_H = 0.0

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

KIND_LABELS = {
    "rect": "Rectangle",
    "ellipse": "Ellipse",
    "arrow": "Arrow",
}


@dataclass
class Shape:
    id: int
    kind: str
    x: float
    y: float
    w: float
    h: float
    name: str
    fill: str
    stroke: str
    line_width: int

    def copy(self) -> "Shape":
        return replace(self)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "w": round(self.w, 2),
            "h": round(self.h, 2),
            "name": self.name,
            "fill": "" if self.kind == "arrow" else self.fill,
            "stroke": self.stroke,
            "line_width": self.line_width,
        }


# --- Coordinate transforms: screen = scene * zoom + pan ---

def scene_to_screen(
    sx: float, sy: float, zoom: float, pan_x: float, pan_y: float
) -> tuple[float, float]:
    return sx * zoom + pan_x, sy * zoom + pan_y


def screen_to_scene(
    px: float, py: float, zoom: float, pan_x: float, pan_y: float
) -> tuple[float, float]:
    return (px - pan_x) / zoom, (py - pan_y) / zoom


def zoom_around_point(
    old_zoom: float,
    new_zoom: float,
    pan_x: float,
    pan_y: float,
    anchor_screen_x: float,
    anchor_screen_y: float,
    min_zoom: float = 0.2,
    max_zoom: float = 5.0,
) -> tuple[float, float, float]:
    """Return (clamped_zoom, new_pan_x, new_pan_y) keeping the scene point under anchor fixed."""
    clamped = max(min_zoom, min(max_zoom, new_zoom))
    sx, sy = screen_to_scene(anchor_screen_x, anchor_screen_y, old_zoom, pan_x, pan_y)
    new_pan_x = anchor_screen_x - sx * clamped
    new_pan_y = anchor_screen_y - sy * clamped
    return clamped, new_pan_x, new_pan_y


# --- Hit testing ---

def point_in_rect(px: float, py: float, x: float, y: float, w: float, h: float) -> bool:
    return x <= px <= x + w and y <= py <= y + h


def point_in_ellipse(px: float, py: float, x: float, y: float, w: float, h: float) -> bool:
    if w <= 0 or h <= 0:
        return False
    rx = w / 2.0
    ry = h / 2.0
    cx = x + rx
    cy = y + ry
    dx = (px - cx) / rx
    dy = (py - cy) / ry
    return (dx * dx + dy * dy) <= 1.0


def point_to_segment_distance(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    dx = x2 - x1
    dy = y2 - y1
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-9:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / len_sq
    t = max(0.0, min(1.0, t))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def hit_test_shape(shape: Shape, sx: float, sy: float, arrow_padding: float = 6.0) -> bool:
    """Test whether scene point (sx, sy) hits the given shape."""
    if shape.kind == "rect":
        return point_in_rect(sx, sy, shape.x, shape.y, shape.w, shape.h)
    if shape.kind == "ellipse":
        return point_in_ellipse(sx, sy, shape.x, shape.y, shape.w, shape.h)
    if shape.kind == "arrow":
        tol = max(arrow_padding, shape.line_width / 2.0 + arrow_padding * 0.5)
        dist = point_to_segment_distance(
            sx, sy, shape.x, shape.y, shape.x + shape.w, shape.y + shape.h
        )
        return dist <= tol
    return False


def find_topmost_shape(
    shapes: list[Shape], sx: float, sy: float, arrow_padding: float = 6.0
) -> Optional[Shape]:
    """Return the topmost (latest in z-order) shape at scene point (sx, sy)."""
    for shape in reversed(shapes):
        if hit_test_shape(shape, sx, sy, arrow_padding):
            return shape
    return None


# --- Handles and resizing ---

def get_shape_handles(shape: Shape) -> list[tuple[str, float, float]]:
    """Return handle tuples (name, scene_x, scene_y). 8 for boxes, 2 for arrows."""
    x, y, w, h = shape.x, shape.y, shape.w, shape.h
    if shape.kind == "arrow":
        return [
            ("start", x, y),
            ("end", x + w, y + h),
        ]
    cx = x + w / 2.0
    cy = y + h / 2.0
    return [
        ("nw", x, y),
        ("n", cx, y),
        ("ne", x + w, y),
        ("e", x + w, cy),
        ("se", x + w, y + h),
        ("s", cx, y + h),
        ("sw", x, y + h),
        ("w", x, cy),
    ]


def hit_test_handles(
    shape: Shape,
    screen_x: float,
    screen_y: float,
    zoom: float,
    pan_x: float,
    pan_y: float,
    half_size_px: float = 6.0,
) -> Optional[str]:
    """Check if screen point hits any selection handle (constant screen size)."""
    for name, hx, hy in get_shape_handles(shape):
        shx, shy = scene_to_screen(hx, hy, zoom, pan_x, pan_y)
        if abs(screen_x - shx) <= half_size_px and abs(screen_y - shy) <= half_size_px:
            return name
    return None


def resize_shape_geometry(
    kind: str,
    orig_geom: tuple[float, float, float, float],
    handle: str,
    target_sx: float,
    target_sy: float,
) -> tuple[float, float, float, float]:
    """Compute resized (x, y, w, h) in scene coordinates.

    Boxes never become smaller than 10x10 and never turn inside out.
    """
    x0, y0, w0, h0 = orig_geom

    if kind == "arrow":
        end_x = x0 + w0
        end_y = y0 + h0
        if handle == "start":
            nw = end_x - target_sx
            nh = end_y - target_sy
            if math.hypot(nw, nh) < 5.0:
                return x0, y0, w0, h0
            return target_sx, target_sy, nw, nh
        if handle == "end":
            nw = target_sx - x0
            nh = target_sy - y0
            if math.hypot(nw, nh) < 5.0:
                return x0, y0, w0, h0
            return x0, y0, nw, nh
        return x0, y0, w0, h0

    left = x0
    top = y0
    right = x0 + w0
    bottom = y0 + h0

    if "w" in handle:
        left = min(target_sx, right - MIN_BOX_SIZE)
    if "e" in handle:
        right = max(target_sx, left + MIN_BOX_SIZE)
    if "n" in handle:
        top = min(target_sy, bottom - MIN_BOX_SIZE)
    if "s" in handle:
        bottom = max(target_sy, top + MIN_BOX_SIZE)

    return left, top, right - left, bottom - top


def make_new_shape_geometry(
    kind: str,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    is_click: bool,
) -> tuple[float, float, float, float]:
    """Compute geometry for creating a shape by click or drag."""
    if kind == "arrow":
        if is_click:
            return x0, y0, DEFAULT_ARROW_W, DEFAULT_ARROW_H
        dx = x1 - x0
        dy = y1 - y0
        if math.hypot(dx, dy) < 10.0:
            return x0, y0, DEFAULT_ARROW_W, DEFAULT_ARROW_H
        return x0, y0, dx, dy

    if is_click:
        return x0, y0, DEFAULT_BOX_W, DEFAULT_BOX_H

    left = min(x0, x1)
    top = min(y0, y1)
    w = max(MIN_BOX_SIZE, abs(x1 - x0))
    h = max(MIN_BOX_SIZE, abs(y1 - y0))
    return left, top, w, h


# --- Naming, bounds, and validation ---

def next_default_name(shapes: list[Shape], kind: str) -> str:
    """Return 'Rectangle 1', 'Rectangle 2', ... using the smallest free number."""
    prefix = KIND_LABELS.get(kind, "Shape")
    used = {s.name for s in shapes}
    n = 1
    while f"{prefix} {n}" in used:
        n += 1
    return f"{prefix} {n}"


def shapes_bounding_box(shapes: list[Shape]) -> Optional[tuple[float, float, float, float]]:
    """Return (min_x, min_y, max_x, max_y) including stroke padding, or None if empty."""
    if not shapes:
        return None
    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")
    for s in shapes:
        pad = s.line_width / 2.0 + (6.0 if s.kind == "arrow" else 1.0)
        sx1 = min(s.x, s.x + s.w) - pad
        sy1 = min(s.y, s.y + s.h) - pad
        sx2 = max(s.x, s.x + s.w) + pad
        sy2 = max(s.y, s.y + s.h) + pad
        min_x = min(min_x, sx1)
        min_y = min(min_y, sy1)
        max_x = max(max_x, sx2)
        max_y = max(max_y, sy2)
    return min_x, min_y, max_x, max_y


def is_valid_hex_color(value: str) -> bool:
    return isinstance(value, str) and bool(HEX_COLOR_RE.match(value))


def is_valid_name(name: str) -> bool:
    return isinstance(name, str) and 1 <= len(name.strip()) and len(name) <= 40


def _is_finite_number(val) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def validate_diagram_dict(data: object) -> list[Shape]:
    """Validate loaded JSON data and return a list of Shape objects, or raise ValueError."""
    if not isinstance(data, dict):
        raise ValueError("Root JSON value must be an object.")
    if data.get("version") != 1:
        raise ValueError("Unsupported or missing diagram version (expected version 1).")
    raw_shapes = data.get("shapes")
    if not isinstance(raw_shapes, list):
        raise ValueError("'shapes' must be a list.")

    shapes: list[Shape] = []
    seen_ids: set[int] = set()

    for idx, item in enumerate(raw_shapes):
        if not isinstance(item, dict):
            raise ValueError(f"Shape #{idx + 1} must be an object.")

        sid = item.get("id")
        if not isinstance(sid, int) or isinstance(sid, bool) or sid < 0:
            raise ValueError(f"Shape #{idx + 1} has invalid 'id'.")
        if sid in seen_ids:
            raise ValueError(f"Duplicate shape id {sid}.")
        seen_ids.add(sid)

        kind = item.get("kind")
        if kind not in VALID_KINDS:
            raise ValueError(f"Shape #{idx + 1} has invalid kind '{kind}'.")

        x = item.get("x")
        y = item.get("y")
        w = item.get("w")
        h = item.get("h")
        if not all(_is_finite_number(v) for v in (x, y, w, h)):
            raise ValueError(f"Shape #{idx + 1} coordinates must be finite numbers.")
        x, y, w, h = float(x), float(y), float(w), float(h)

        if kind in ("rect", "ellipse") and (w < MIN_BOX_SIZE or h < MIN_BOX_SIZE):
            raise ValueError(f"Shape #{idx + 1} ({kind}) must be at least 10x10.")
        if kind == "arrow" and math.hypot(w, h) < 1e-3:
            raise ValueError(f"Shape #{idx + 1} (arrow) cannot have zero length.")

        name = item.get("name")
        if not is_valid_name(name):
            raise ValueError(f"Shape #{idx + 1} name must be 1–40 non-empty characters.")

        stroke = item.get("stroke")
        if not is_valid_hex_color(stroke):
            raise ValueError(f"Shape #{idx + 1} has invalid stroke colour '{stroke}'.")

        fill = item.get("fill", "")
        if kind == "arrow":
            if fill != "" and not is_valid_hex_color(fill):
                raise ValueError(f"Shape #{idx + 1} has invalid fill value.")
            fill = ""
        else:
            if not is_valid_hex_color(fill):
                raise ValueError(f"Shape #{idx + 1} has invalid fill colour '{fill}'.")

        lw = item.get("line_width")
        if not isinstance(lw, int) or isinstance(lw, bool) or not (1 <= lw <= 20):
            raise ValueError(f"Shape #{idx + 1} line_width must be an integer 1–20.")

        shapes.append(
            Shape(
                id=sid,
                kind=kind,
                x=x,
                y=y,
                w=w,
                h=h,
                name=name,
                fill=fill,
                stroke=stroke,
                line_width=lw,
            )
        )

    return shapes
