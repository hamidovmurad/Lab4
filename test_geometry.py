"""Unit tests for plain-Python geometry, hit-testing, resizing, and validation."""

import unittest

from geometry import (
    Shape,
    find_topmost_shape,
    hit_test_shape,
    next_default_name,
    resize_shape_geometry,
    scene_to_screen,
    screen_to_scene,
    validate_diagram_dict,
    zoom_around_point,
)


class TestGeometry(unittest.TestCase):
    def test_coordinate_transforms_and_zoom_around_cursor(self):
        px, py = scene_to_screen(50.0, 80.0, zoom=2.0, pan_x=30.0, pan_y=-10.0)
        self.assertAlmostEqual(px, 130.0)
        self.assertAlmostEqual(py, 150.0)

        sx, sy = screen_to_scene(px, py, zoom=2.0, pan_x=30.0, pan_y=-10.0)
        self.assertAlmostEqual(sx, 50.0)
        self.assertAlmostEqual(sy, 80.0)

        # Point under cursor (200, 150) must stay fixed after zooming
        before_sx, before_sy = screen_to_scene(200.0, 150.0, 1.0, 20.0, 40.0)
        z, npan_x, npan_y = zoom_around_point(1.0, 2.5, 20.0, 40.0, 200.0, 150.0)
        after_sx, after_sy = screen_to_scene(200.0, 150.0, z, npan_x, npan_y)
        self.assertAlmostEqual(before_sx, after_sx)
        self.assertAlmostEqual(before_sy, after_sy)

    def test_ellipse_rejects_box_corners(self):
        ellipse = Shape(1, "ellipse", 100, 100, 100, 60, "Ellipse 1", "#d1e7dd", "#1f2328", 2)
        self.assertTrue(hit_test_shape(ellipse, 150, 130))   # centre
        self.assertFalse(hit_test_shape(ellipse, 102, 102))  # inside box corner, outside ellipse

    def test_arrow_hit_test_and_topmost_overlap(self):
        rect = Shape(1, "rect", 0, 0, 100, 100, "Rectangle 1", "#cfe2ff", "#1f2328", 2)
        top_rect = Shape(2, "rect", 50, 50, 100, 100, "Rectangle 2", "#fff3cd", "#1f2328", 2)
        arrow = Shape(3, "arrow", 0, 200, 100, 0, "Arrow 1", "", "#1f2328", 2)

        hit = find_topmost_shape([rect, top_rect, arrow], 75, 75)
        self.assertEqual(hit.id, 2)

        self.assertTrue(hit_test_shape(arrow, 50, 204, arrow_padding=6.0))
        self.assertFalse(hit_test_shape(arrow, 50, 220, arrow_padding=6.0))

    def test_box_resize_clamps_to_10x10_without_inverting(self):
        orig = (100.0, 100.0, 80.0, 60.0)
        # Drag east handle far to the left past x=100 -> must clamp width to 10, x stays 100
        nx, ny, nw, nh = resize_shape_geometry("rect", orig, "e", 20.0, 120.0)
        self.assertEqual((nx, ny, nw, nh), (100.0, 100.0, 10.0, 60.0))

        # Drag nw handle past bottom-right (180, 160) -> clamps to (170, 150, 10, 10)
        nx, ny, nw, nh = resize_shape_geometry("rect", orig, "nw", 250.0, 250.0)
        self.assertEqual((nx, ny, nw, nh), (170.0, 150.0, 10.0, 10.0))

    def test_next_default_name_finds_first_free_number(self):
        shapes = [
            Shape(1, "rect", 0, 0, 20, 20, "Rectangle 1", "#ffffff", "#000000", 1),
            Shape(2, "rect", 0, 0, 20, 20, "Rectangle 3", "#ffffff", "#000000", 1),
        ]
        self.assertEqual(next_default_name(shapes, "rect"), "Rectangle 2")

    def test_json_validation(self):
        valid = {
            "version": 1,
            "shapes": [
                {
                    "id": 1,
                    "kind": "rect",
                    "x": 10,
                    "y": 20,
                    "w": 100,
                    "h": 50,
                    "name": "Start",
                    "fill": "#cfe2ff",
                    "stroke": "#1f2328",
                    "line_width": 2,
                },
                {
                    "id": 2,
                    "kind": "arrow",
                    "x": 110,
                    "y": 45,
                    "w": 80,
                    "h": -20,
                    "name": "Arrow 1",
                    "fill": "",
                    "stroke": "#1f2328",
                    "line_width": 2,
                },
            ],
        }
        parsed = validate_diagram_dict(valid)
        self.assertEqual(len(parsed), 2)

        with self.assertRaises(ValueError):
            validate_diagram_dict({"version": 2, "shapes": []})

        bad_size = {
            "version": 1,
            "shapes": [{**valid["shapes"][0], "w": 5}],
        }
        with self.assertRaises(ValueError):
            validate_diagram_dict(bad_size)


if __name__ == "__main__":
    unittest.main()
