# Lab 4 Report – Diagram Editor (Qt Quick / QML with Python)

**Course:** Building Graphical User Interfaces – Laboratory  
**Student:** Murad Hamidov  
**Technology:** Python 3, PySide6 (Qt Quick / QML, `QPainter`, `QUndoStack`)

---

## 1. Objective
The goal of this laboratory was to build an interactive 2D diagram editor combining a declarative **QML** user interface (`Fusion` style) with **Python** application logic and custom `QPainter` rendering. The editor supports creating, selecting, moving, resizing, styling, and reordering rectangles, ellipses, and arrows, along with zoom/pan navigation, full undo/redo history, JSON file persistence, and PNG image export.

## 2. Architecture & Module Responsibilities
Following the rule *"Layout in QML, logic in Python"*, QML holds no copy of the diagram data or tool state. All state lives in Python and updates the UI reactively through Qt signals and property bindings:

- **`main.py`** – Application entry point; initializes `QGuiApplication`, sets the `Fusion` style, injects `DiagramEditor` via `engine.setInitialProperties`, and loads `Main.qml`.
- **`Main.qml`** – Declarative `ApplicationWindow` containing the top `ToolBar`, keyboard `Shortcut`s (disabled for single-key shortcuts while editing text), three-pane `SplitView` (shape `ListView`, `DiagramCanvas`, and `Properties` panel), status bar, and file/confirmation dialogs.
- **`geometry.py`** – Pure Python module (no Qt dependencies) containing the `Shape` dataclass, scene/screen coordinate transforms, hit-testing functions, handle positions, clamped resize logic, and JSON schema validation.
- **`model.py`** – `ShapeListModel(QAbstractListModel)` storing shapes in z-order and exposing `shapeId`, `name`, `kind`, `kindLabel`, `fill`, `stroke`, and `lineWidth` roles to QML.
- **`commands.py`** – `QUndoCommand` implementations (`AddShapeCommand`, `DeleteShapeCommand`, `GeometryCommand`, `PropertyCommand`, `ZOrderCommand`).
- **`editor.py`** – Central `DiagramEditor(QObject)` managing the model, `QUndoStack`, selection, active tool, dirty state (`*` in window title), JSON save/open, and PNG export.
- **`canvas.py`** – `@QmlElement` `DiagramCanvas(QQuickPaintedItem)` handling `QPainter` rendering, mouse/wheel interaction, cursor feedback, and the shared `draw_shapes()` routine used for both on-screen painting and PNG export.
- **`test_geometry.py`** – Unit tests verifying coordinate math, hit testing, box resize clamping, default naming, and JSON validation.

## 3. Key Implementation Details
1. **Coordinate System & Zoom/Pan:** Shapes are stored in zoom-independent scene units and mapped to canvas pixels with `screen = scene * zoom + pan` (inverse: `scene = (screen - pan) / zoom`). Mouse-wheel zooming (20%–500%) anchors the scene point under the cursor, while selection handles are drawn in screen coordinates so they keep a constant `8 × 8` px size at any zoom level.
2. **Hit Testing & Resizing:** Overlapping shapes are tested in reverse list order so the topmost shape is selected first. Ellipses test the normalized ellipse equation rather than their bounding box, arrows test point-to-segment distance, and box resizing clamps dimensions to at least `10 × 10` without turning shapes inside out.
3. **Undo/Redo & Command Merging:** Every diagram modification is pushed onto one `QUndoStack`. `GeometryCommand.mergeWith()` merges mouse-move updates sharing the same `drag_id` so one drag equals one undo step while the next drag (`drag_id + 1`) stays separate. Consecutive line-width spin-box edits also merge, and undoing a deletion re-inserts the shape at its original z-index.
4. **Files & Export:** Diagrams are saved and validated in `{"version": 1, "shapes": [...]}` JSON format. Malformed files trigger an error dialog without overwriting the open diagram. Unsaved changes (`!undo_stack.isClean()`) prompt `Save / Discard / Cancel` before `New`, `Open`, or closing the window.

## 4. Running the Project & Tests
```bash
python3 main.py
python3 -m unittest -v test_geometry.py
```
