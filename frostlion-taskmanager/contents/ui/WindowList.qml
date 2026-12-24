pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami
import "Windows.js" as Windows

ListView {
    id: list
    required property var tasks
    required property int taskRow
    required property string appName
    required property var appIcon
    required property bool showing
    property int availableHeight: 480
    signal activated()
    property url previewSource: Qt.platform.pluginName.startsWith("wayland")
                                ? Qt.resolvedUrl("WindowPreview.qml") : ""
    readonly property int footerHeight: Math.max(48, Math.ceil(metrics.height * 2 + 8))
    readonly property int rowHeight: Math.min(availableHeight, 216 + footerHeight + 20)
    FontMetrics { id: metrics; font: Kirigami.Theme.defaultFont }
    implicitWidth: Math.min(420, Screen.width > 0 ? Screen.width - 56 : 420)
    implicitHeight: Math.min(availableHeight, Math.max(1, count) * rowHeight)
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    model: ListModel { id: records }
    QQC.ScrollBar.vertical: QQC.ScrollBar {}

    property bool holding: false
    function endGesture() {
        holding = false
        Qt.callLater(refresh)
    }

    function refresh() {
        if (!showing || !tasks) {
            holding = false
            records.clear()
            return
        }
        // A sort must not move a close button out from under a pressed pointer.
        // Keep the presented order until dismissal, updating live roles by ID.
        const pending = new Map()
        for (const entry of Windows.entries(tasks, taskRow, appName))
            pending.set(entry.key, entry)
        for (let i = records.count - 1; i >= 0; --i) {
            const id = records.get(i).key
            if (!pending.has(id)) {
                // Delay geometry changes, never permission changes, until release.
                if (holding) records.setProperty(i, "preview", false)
                else records.remove(i)
            }
            else {
                const entry = pending.get(id)
                entry.ordinal = i + 1
                records.set(i, entry)
                pending.delete(id)
            }
        }
        if (holding) return
        pending.forEach(entry => {
            entry.ordinal = records.count + 1
            records.append(entry)
        })
        for (let i = 0; i < records.count; ++i)
            if (records.get(i).ordinal !== i + 1) records.setProperty(i, "ordinal", i + 1)
    }
    Component.onCompleted: refresh()
    onShowingChanged: refresh()
    onTaskRowChanged: if (showing) Qt.callLater(refresh)
    Connections {
        target: list.showing ? list.tasks : null
        function onDataChanged() { list.refresh() }
        function onRowsInserted() { list.refresh() }
        function onRowsRemoved() { list.refresh() }
        function onRowsMoved() { list.refresh() }
        function onLayoutChanged() { list.refresh() }
        function onModelReset() { list.refresh() }
    }
    QQC.Label {
        anchors.centerIn: parent
        visible: list.count === 0
        text: list.appName
        textFormat: Text.PlainText
    }
    delegate: Item {
        id: row
        required property string key
        required property string label
        required property int ordinal
        required property bool current
        required property bool closable
        required property bool preview
        property bool requested: false
        height: list.rowHeight
        width: list.width - 10
        QQC.Button {
            id: focusWindow
            objectName: "activate-" + row.key
            anchors.fill: parent
            anchors.margins: 2
            padding: 6
            hoverEnabled: true
            flat: true
            highlighted: row.current
            Accessible.name: "Activate window " + row.ordinal + " · " + row.label
            property string pressedId: ""
            onPressed: {
                pressedId = row.key
                list.holding = true
            }
            onReleased: list.endGesture()
            onCanceled: {
                pressedId = ""
                list.endGesture()
            }
            onClicked: {
                if (Windows.request(list.tasks, list.taskRow, pressedId || row.key, false))
                    list.activated()
                pressedId = ""
            }
            contentItem: Item {
                Rectangle {
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: footer.top
                    anchors.bottomMargin: 4
                    radius: 6
                    color: "#24000000"
                    clip: true
                    // A hidden PipeWire item can remain suspended before its first frame.
                    // Keep the source visible while connecting and overlay the fallback.
                    Loader {
                        id: image
                        objectName: "thumbnail-" + row.key
                        anchors.fill: parent
                        anchors.margins: 2
                        asynchronous: true
                        active: list.showing && list.visible && !!list.Window.window?.visible
                                && row.preview && list.previewSource.toString().length > 0
                                && row.y + row.height > list.contentY && row.y < list.contentY + list.height
                        source: list.previewSource
                        onLoaded: item.uuid = row.key
                    }
                    Kirigami.Icon {
                        objectName: "fallback-" + row.key
                        anchors.centerIn: parent
                        width: Math.min(64, parent.height)
                        height: width
                        source: list.appIcon || "application-x-executable"
                        visible: !image.active || !image.item?.ready
                    }
                }
                Item {
                    id: footer
                    height: list.footerHeight
                    anchors.bottom: parent.bottom
                    anchors.left: parent.left
                    anchors.leftMargin: 6
                    anchors.right: parent.right
                    anchors.rightMargin: 48
                    Item {
                        id: viewport
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.topMargin: 3
                        height: caption.implicitHeight
                        clip: true
                        readonly property real overflow: Math.max(0, caption.implicitWidth - width)
                        readonly property bool scrolling: overflow > 0 && list.showing
                            && (focusWindow.hovered || focusWindow.visualFocus)
                        QQC.Label {
                            id: caption
                            objectName: "caption-" + row.key
                            text: row.label.replace(/[\r\n\u2028\u2029]+/g, " ")
                            textFormat: Text.PlainText
                            wrapMode: Text.NoWrap
                            font.weight: Font.DemiBold
                            onTextChanged: {
                                x = 0
                                if (viewport.scrolling) marquee.restart()
                            }
                        }
                        SequentialAnimation {
                            id: marquee
                            running: viewport.scrolling
                            loops: Animation.Infinite
                            onStopped: caption.x = 0
                            PauseAnimation { duration: 750 }
                            NumberAnimation {
                                target: caption
                                property: "x"
                                from: 0
                                to: -viewport.overflow
                                duration: Math.max(500, viewport.overflow * 26)
                            }
                            PauseAnimation { duration: 1100 }
                            NumberAnimation {
                                target: caption
                                property: "x"
                                to: 0
                                duration: 450
                                easing.type: Easing.InOutQuad
                            }
                        }
                    }
                    QQC.Label {
                        anchors.top: viewport.bottom
                        anchors.topMargin: 2
                        width: parent.width
                        text: "Window " + row.ordinal + (row.current ? " · Active" : "")
                              + (row.requested ? " · Close requested" : "")
                        font: Kirigami.Theme.smallFont
                        opacity: 0.8
                        elide: Text.ElideRight
                    }
                }
            }
        }
        QQC.ToolButton {
            objectName: "close-" + row.key
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 8
            anchors.right: parent.right
            anchors.rightMargin: 8
            width: 42
            height: list.footerHeight
            icon.name: "window-close"
            enabled: row.closable
            Accessible.name: "Close window " + row.ordinal + " · " + row.label
            QQC.ToolTip.visible: hovered
            QQC.ToolTip.text: "Request close for window " + row.ordinal
            property string pressedId: ""
            onPressed: {
                pressedId = row.key
                list.holding = true
            }
            onReleased: list.endGesture()
            onCanceled: {
                pressedId = ""
                list.endGesture()
            }
            onClicked: {
                row.requested = Windows.request(list.tasks, list.taskRow, pressedId || row.key, true)
                pressedId = ""
            }
        }
    }
}
