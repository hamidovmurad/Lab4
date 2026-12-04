import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import DiagramEditor

ApplicationWindow {
    id: root
    required property QtObject editor

    width: 1050
    height: 680
    minimumWidth: 760
    minimumHeight: 480
    visible: true
    title: root.editor.fileName + (root.editor.isDirty ? " *" : "") + " – Diagram Editor (Murad Hamidov)"

    // UI-only continuation when prompting Save / Discard / Cancel ("new", "open", "close")
    property string pendingAction: ""
    property bool allowWindowClose: false

    readonly property bool isTypingText: nameField.activeFocus

    // Reusable colour swatch row (avoids repeating swatch markup for Fill and Stroke)
    component ColorSwatchRow: Row {
        id: swatchRow
        property var colors: []
        property string currentColor: ""
        signal colorPicked(string colorHex)

        spacing: 6

        Repeater {
            model: swatchRow.colors
            delegate: Rectangle {
                required property string modelData
                width: 22
                height: 22
                radius: 11
                color: modelData
                border.width: swatchRow.currentColor.toLowerCase() === modelData.toLowerCase() ? 2.5 : 1
                border.color: swatchRow.currentColor.toLowerCase() === modelData.toLowerCase() ? "#2563eb" : "#8c959f"

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        canvas.forceActiveFocus()
                        swatchRow.colorPicked(parent.modelData)
                    }
                }
            }
        }
    }

    function requestActionWithSaveCheck(actionName) {
        canvas.forceActiveFocus()
        if (root.editor.isDirty) {
            root.pendingAction = actionName
            unsavedDialog.open()
        } else {
            runPendingAction(actionName)
        }
    }

    function runPendingAction(actionName) {
        root.pendingAction = ""
        if (actionName === "new") {
            root.editor.newDiagram()
        } else if (actionName === "open") {
            openDialog.open()
        } else if (actionName === "close") {
            root.allowWindowClose = true
            root.close()
        }
    }

    function triggerSave() {
        canvas.forceActiveFocus()
        if (root.editor.hasFile) {
            root.editor.saveCurrentDiagram()
        } else {
            saveDialog.open()
        }
    }

    onClosing: function(close) {
        canvas.forceActiveFocus()
        if (root.editor.isDirty && !root.allowWindowClose) {
            close.accepted = false
            root.pendingAction = "close"
            unsavedDialog.open()
        }
    }

    Connections {
        target: root.editor
        function onErrorOccurred(message) {
            errorLabel.text = message
            errorDialog.open()
        }
    }

    // --- Keyboard shortcuts ---
    Shortcut { sequence: "Ctrl+N"; onActivated: root.requestActionWithSaveCheck("new") }
    Shortcut { sequence: "Ctrl+O"; onActivated: root.requestActionWithSaveCheck("open") }
    Shortcut { sequence: "Ctrl+S"; onActivated: root.triggerSave() }
    Shortcut { sequence: "Ctrl+Z"; onActivated: { canvas.forceActiveFocus(); root.editor.undo() } }
    Shortcut { sequences: ["Ctrl+Shift+Z", "Ctrl+Y"]; onActivated: { canvas.forceActiveFocus(); root.editor.redo() } }

    Shortcut { sequences: ["Ctrl+=", "Ctrl++"]; onActivated: canvas.zoomIn() }
    Shortcut { sequence: "Ctrl+-"; onActivated: canvas.zoomOut() }
    Shortcut { sequence: "Ctrl+0"; onActivated: canvas.resetZoom() }

    Shortcut {
        sequence: "Escape"
        enabled: !root.isTypingText
        onActivated: {
            canvas.cancelInteraction()
            root.editor.escapeAction()
        }
    }
    Shortcut {
        sequences: ["Delete", "Backspace"]
        enabled: !root.isTypingText
        onActivated: root.editor.deleteSelected()
    }
    Shortcut { sequence: "V"; enabled: !root.isTypingText; onActivated: root.editor.setActiveTool("select") }
    Shortcut { sequence: "R"; enabled: !root.isTypingText; onActivated: root.editor.setActiveTool("rect") }
    Shortcut { sequence: "E"; enabled: !root.isTypingText; onActivated: root.editor.setActiveTool("ellipse") }
    Shortcut { sequence: "A"; enabled: !root.isTypingText; onActivated: root.editor.setActiveTool("arrow") }

    // --- Top Toolbar ---
    header: ToolBar {
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 6
            anchors.rightMargin: 6
            spacing: 2

            ToolButton { text: "New"; onClicked: root.requestActionWithSaveCheck("new") }
            ToolButton { text: "Open..."; onClicked: root.requestActionWithSaveCheck("open") }
            ToolButton { text: "Save"; onClicked: root.triggerSave() }
            ToolButton { text: "Export PNG..."; onClicked: { canvas.forceActiveFocus(); exportDialog.open() } }

            ToolSeparator {}

            ToolButton {
                text: "Select (V)"
                highlighted: root.editor.activeTool === "select"
                onClicked: { canvas.forceActiveFocus(); root.editor.setActiveTool("select") }
            }
            ToolButton {
                text: "Rectangle (R)"
                highlighted: root.editor.activeTool === "rect"
                onClicked: { canvas.forceActiveFocus(); root.editor.setActiveTool("rect") }
            }
            ToolButton {
                text: "Ellipse (E)"
                highlighted: root.editor.activeTool === "ellipse"
                onClicked: { canvas.forceActiveFocus(); root.editor.setActiveTool("ellipse") }
            }
            ToolButton {
                text: "Arrow (A)"
                highlighted: root.editor.activeTool === "arrow"
                onClicked: { canvas.forceActiveFocus(); root.editor.setActiveTool("arrow") }
            }

            ToolSeparator {}

            ToolButton {
                text: root.editor.canUndo ? "Undo " + root.editor.undoText : "Undo"
                enabled: root.editor.canUndo
                onClicked: { canvas.forceActiveFocus(); root.editor.undo() }
            }
            ToolButton {
                text: root.editor.canRedo ? "Redo " + root.editor.redoText : "Redo"
                enabled: root.editor.canRedo
                onClicked: { canvas.forceActiveFocus(); root.editor.redo() }
            }

            ToolSeparator {}

            ToolButton { text: "–"; onClicked: canvas.zoomOut() }
            Label {
                text: canvas.zoomPercent + " %"
                horizontalAlignment: Text.AlignHCenter
                Layout.preferredWidth: 52
            }
            ToolButton { text: "+"; onClicked: canvas.zoomIn() }
            ToolButton { text: "Fit"; onClicked: canvas.fitToView() }

            Item { Layout.fillWidth: true }
        }
    }

    // --- Main SplitView: Left (Shapes) | Center (Canvas) | Right (Properties) ---
    SplitView {
        anchors.fill: parent
        orientation: Qt.Horizontal

        // Left panel: List of shapes
        Rectangle {
            SplitView.preferredWidth: 190
            SplitView.minimumWidth: 140
            SplitView.maximumWidth: 300
            color: "#f8f9fa"

            ColumnLayout {
                anchors.fill: parent
                spacing: 0

                Label {
                    text: "Shapes"
                    font.bold: true
                    padding: 8
                    Layout.fillWidth: true
                }

                Rectangle { height: 1; color: "#d0d7de"; Layout.fillWidth: true }

                ListView {
                    id: shapesListView
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: root.editor.shapesModel

                    delegate: ItemDelegate {
                        id: shapeDelegate
                        required property int shapeId
                        required property string name
                        required property string kind
                        required property string kindLabel
                        required property string fill
                        required property string stroke

                        width: shapesListView.width
                        height: 32
                        highlighted: shapeId === root.editor.selectedId

                        onClicked: {
                            canvas.forceActiveFocus()
                            root.editor.selectShape(shapeId)
                        }

                        contentItem: RowLayout {
                            spacing: 8

                            Rectangle {
                                width: 12
                                height: 12
                                radius: shapeDelegate.kind === "ellipse" ? 6 : 2
                                color: shapeDelegate.kind === "arrow" ? shapeDelegate.stroke : shapeDelegate.fill
                                border.width: 1
                                border.color: shapeDelegate.stroke
                            }

                            Label {
                                text: shapeDelegate.name
                                color: shapeDelegate.highlighted ? "#ffffff" : "#24292f"
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }

                            Label {
                                text: shapeDelegate.kindLabel
                                color: shapeDelegate.highlighted ? "#ffffff" : "#656d76"
                                font.pixelSize: 11
                            }
                        }
                    }
                }
            }
        }

        // Middle: Custom QPainter Canvas
        DiagramCanvas {
            id: canvas
            SplitView.fillWidth: true
            SplitView.minimumWidth: 300
            focus: true
            editor: root.editor
        }

        // Right panel: Properties of selected shape
        Rectangle {
            SplitView.preferredWidth: 230
            SplitView.minimumWidth: 190
            SplitView.maximumWidth: 320
            color: "#f8f9fa"

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 10

                Label {
                    text: "Properties"
                    font.bold: true
                }

                Rectangle { height: 1; color: "#d0d7de"; Layout.fillWidth: true }

                Label {
                    visible: root.editor.selectedId === -1
                    text: "Nothing selected"
                    color: "#656d76"
                }

                ColumnLayout {
                    visible: root.editor.selectedId !== -1
                    Layout.fillWidth: true
                    spacing: 8

                    Label {
                        text: root.editor.selectedKindLabel
                        color: "#57606a"
                    }

                    Label { text: "Name" }
                    TextField {
                        id: nameField
                        Layout.fillWidth: true
                        maximumLength: 40
                        text: root.editor.selectedName

                        onAccepted: canvas.forceActiveFocus()

                        onEditingFinished: {
                            if (root.editor.selectedId !== -1) {
                                root.editor.setSelectedName(text)
                                text = Qt.binding(function() { return root.editor.selectedName })
                            }
                        }

                        Keys.onEscapePressed: {
                            text = Qt.binding(function() { return root.editor.selectedName })
                            canvas.forceActiveFocus()
                        }
                    }

                    ColumnLayout {
                        visible: root.editor.selectedKind !== "arrow"
                        Layout.fillWidth: true
                        spacing: 4

                        Label { text: "Fill" }
                        ColorSwatchRow {
                            colors: ["#ffffff", "#cfe2ff", "#d1e7dd", "#fff3cd", "#f8d7da", "#e2d9f3", "#fed7aa"]
                            currentColor: root.editor.selectedFill
                            onColorPicked: function(c) { root.editor.setSelectedFill(c) }
                        }
                    }

                    Label { text: "Line colour" }
                    ColorSwatchRow {
                        colors: ["#1f2328", "#0d6efd", "#198754", "#d97706", "#dc3545", "#6f42c1", "#6b7280"]
                        currentColor: root.editor.selectedStroke
                        onColorPicked: function(c) { root.editor.setSelectedStroke(c) }
                    }

                    Label { text: "Line width" }
                    SpinBox {
                        id: lineWidthSpin
                        from: 1
                        to: 20
                        editable: false
                        value: root.editor.selectedLineWidth
                        onValueModified: {
                            canvas.forceActiveFocus()
                            root.editor.setSelectedLineWidth(value)
                            value = Qt.binding(function() { return root.editor.selectedLineWidth })
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        Button {
                            text: "To front"
                            Layout.fillWidth: true
                            onClicked: { canvas.forceActiveFocus(); root.editor.bringToFront() }
                        }
                        Button {
                            text: "To back"
                            Layout.fillWidth: true
                            onClicked: { canvas.forceActiveFocus(); root.editor.sendToBack() }
                        }
                    }

                    Button {
                        text: "Delete"
                        Layout.fillWidth: true
                        onClicked: { canvas.forceActiveFocus(); root.editor.deleteSelected() }
                    }
                }

                Item { Layout.fillHeight: true }

                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    font.pixelSize: 11
                    color: "#656d76"
                    text: "Drag empty space or middle button to pan, wheel to zoom. Drag handles to resize."
                }
            }
        }
    }

    // --- Status Bar ---
    footer: Rectangle {
        height: 26
        color: "#eef1f4"
        border.width: 1
        border.color: "#d0d7de"

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 10
            anchors.rightMargin: 10

            Label {
                text: root.editor.statusMessage
                font.pixelSize: 12
                color: "#24292f"
            }

            Item { Layout.fillWidth: true }

            Label {
                text: root.editor.shapeCount + (root.editor.shapeCount === 1 ? " shape" : " shapes")
                      + " · " + canvas.cursorSceneX + ", " + canvas.cursorSceneY
                font.pixelSize: 12
                color: "#24292f"
            }
        }
    }

    // --- File Dialogs ---
    FileDialog {
        id: openDialog
        title: "Open Diagram"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Diagram JSON (*.json)", "All files (*)"]
        onAccepted: root.editor.openDiagram(selectedFile.toString())
    }

    FileDialog {
        id: saveDialog
        title: "Save Diagram"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "json"
        nameFilters: ["Diagram JSON (*.json)"]
        onAccepted: {
            if (root.editor.saveDiagramAs(selectedFile.toString())) {
                if (root.pendingAction !== "") {
                    root.runPendingAction(root.pendingAction)
                }
            } else {
                root.pendingAction = ""
            }
        }
        onRejected: {
            root.pendingAction = ""
        }
    }

    FileDialog {
        id: exportDialog
        title: "Export PNG Image"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "png"
        nameFilters: ["PNG image (*.png)"]
        onAccepted: root.editor.exportPng(selectedFile.toString())
    }

    // --- Unsaved Changes Confirmation Dialog (Save / Discard / Cancel) ---
    Dialog {
        id: unsavedDialog
        title: "Unsaved Changes"
        modal: true
        anchors.centerIn: Overlay.overlay
        width: 360

        ColumnLayout {
            anchors.fill: parent
            spacing: 14

            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: "The diagram has unsaved changes. Do you want to save them before continuing?"
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Item { Layout.fillWidth: true }

                Button {
                    text: "Save"
                    highlighted: true
                    onClicked: {
                        unsavedDialog.close()
                        if (root.editor.hasFile) {
                            if (root.editor.saveCurrentDiagram()) {
                                root.runPendingAction(root.pendingAction)
                            } else {
                                root.pendingAction = ""
                            }
                        } else {
                            saveDialog.open()
                        }
                    }
                }
                Button {
                    text: "Discard"
                    onClicked: {
                        unsavedDialog.close()
                        root.runPendingAction(root.pendingAction)
                    }
                }
                Button {
                    text: "Cancel"
                    onClicked: {
                        root.pendingAction = ""
                        unsavedDialog.close()
                    }
                }
            }
        }

        onRejected: {
            root.pendingAction = ""
        }
    }

    // --- Error Dialog (damaged JSON or I/O error) ---
    Dialog {
        id: errorDialog
        title: "Error"
        modal: true
        standardButtons: Dialog.Ok
        anchors.centerIn: Overlay.overlay
        width: 380

        Label {
            id: errorLabel
            width: parent.width
            wrapMode: Text.WordWrap
        }
    }
}
