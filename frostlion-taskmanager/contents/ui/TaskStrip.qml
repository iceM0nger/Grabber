pragma ComponentBehavior: Bound
import QtQuick
import "Windows.js" as Windows
import "Animations.js" as Animations
import QtQuick.Controls as QQC
import QtQuick.Layouts
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.kirigami as Kirigami
import org.kde.taskmanager as Tasks

Flickable {
    id: strip
    required property Tasks.TasksModel tasks
    required property bool vertical
    readonly property real side: Math.max(26, (vertical ? width : height) || 44)
    readonly property real extent: Math.max(1, buttons.count) * side
    implicitWidth: vertical ? 44 : extent
    implicitHeight: vertical ? extent : 44
    Layout.minimumWidth: 26
    Layout.minimumHeight: 26
    Layout.preferredWidth: implicitWidth
    Layout.preferredHeight: implicitHeight
    Layout.fillWidth: vertical
    Layout.fillHeight: !vertical
    contentWidth: vertical ? width : extent
    contentHeight: vertical ? extent : height
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    interactive: false
    property int dropIndex: -1
    property bool editing: false
    property bool animationsEnabled: true
    property int animationMode: AnimatedIcon.Mode.Hover
    property int animationSpeed: 100
    property var animationChoices: []
    signal animationSettingsRequested()
    function scroll(direction) {
        if (vertical)
            contentY = Math.max(0, Math.min(contentHeight - height, contentY + side * direction))
        else
            contentX = Math.max(0, Math.min(contentWidth - width, contentX + side * direction))
    }
    WheelHandler {
        onWheel: event => strip.scroll(event.angleDelta.y > 0 ? -1 : 1)
    }
    Repeater {
        id: buttons
        model: strip.tasks
        delegate: PlasmaCore.ToolTipArea {
            id: task
            required property int index
            required property var model
            readonly property string url: String(model?.LauncherUrlWithoutIcon || "")
            readonly property bool grabber: model?.AppId === "io.github.snippy.Grabber" ||
                url.endsWith("io.github.snippy.Grabber.desktop")
            readonly property bool pinned: !!model?.IsLauncher || !!model?.HasLauncher
            readonly property bool group: !!model?.IsGroupParent
            readonly property bool windowActive: !!model?.IsActive
            readonly property string title: model?.AppName || model?.display || ""
            function idx() { return strip.tasks.makeModelIndex(index) }
            function activate() {
                if (group) windows.open()
                else if (windowActive && model.IsMinimizable) strip.tasks.requestToggleMinimized(idx())
                else strip.tasks.requestActivate(idx())
            }
            x: strip.vertical ? 0 : index * strip.side
            y: strip.vertical ? index * strip.side : 0
            width: strip.side
            height: strip.side
            Accessible.role: Accessible.Button
            Accessible.name: title
            Accessible.onPressAction: activate()
            activeFocusOnTab: true
            Keys.onReturnPressed: activate()
            Keys.onSpacePressed: activate()
            // Plasma positions its tooltip window outside the panel on the correct edge.
            location: Plasmoid.location ?? PlasmaCore.Types.BottomEdge
            readonly property bool hasWindows: group || !!model?.IsWindow
            property bool hovering: false
            interactive: hasWindows
            mainText: title
            onAboutToShow: hovering = true
            onToolTipVisibleChanged: shown => hovering = shown
            mainItem: Loader {
                active: task.hovering
                sourceComponent: task.hasWindows ? previewList : launcherTitle
            }
            Component {
                id: launcherTitle
                QQC.Label { text: task.title; textFormat: Text.PlainText }
            }
            Component {
                id: previewList
                WindowList {
                    tasks: strip.tasks
                    taskRow: task.index
                    appName: task.title
                    appIcon: task.model?.decoration
                    showing: task.hovering
                    availableHeight: Math.max(82, task.Screen.height - strip.side - 48)
                    onActivated: task.hideImmediately()
                }
            }
            textFormat: Text.PlainText
            active: !strip.editing && !pointer.pressed && !actionsMenu.visible && !windows.visible && (hasWindows || title.length > 0)
            hideOnClick: true
            Rectangle {
                anchors.fill: parent
                anchors.margins: 2
                radius: width * .24
                color: task.windowActive ? "#3825cee7" : pointer.containsMouse ? "#26a0dfff" : "transparent"
                border.color: strip.dropIndex === task.index || task.activeFocus ? "#91f5ff" :
                              task.windowActive ? "#665cdcef" : "transparent"
                Behavior on color { ColorAnimation { duration: 110 } }
            }
            Item {
                anchors.centerIn: parent
                width: Math.round(parent.width * .74)
                height: width
                scale: pointer.pressed ? .90 : pointer.containsMouse ? 1.08 : 1
                Behavior on scale { NumberAnimation { duration: 110 } }
                Kirigami.Icon {
                    anchors.fill: parent
                    visible: !task.grabber && !motion.item?.ready
                    source: task.model?.decoration || "application-x-executable"
                }
                Loader {
                    id: motion
                    readonly property string animation: Animations.resolve(strip.animationChoices, task.url, task.model?.AppId)
                    anchors.fill: parent
                    active: strip.animationsEnabled && !task.grabber && animation !== ""
                    sourceComponent: AnimatedIcon {
                        animation: motion.animation
                        mode: strip.animationMode
                        speed: strip.animationSpeed
                        hovered: pointer.containsMouse || !!task.model?.IsStartup
                        onScreen: strip.vertical
                            ? task.y + task.height > strip.contentY && task.y < strip.contentY + strip.height
                            : task.x + task.width > strip.contentX && task.x < strip.contentX + strip.width
                    }
                }
                Loader {
                    anchors.fill: parent
                    active: task.grabber
                    source: "GrabberIcon.qml"
                }
            }
            Rectangle {
                visible: !!task.model?.IsWindow || task.group || !!task.model?.IsStartup
                readonly property real length: task.windowActive ? strip.side * .58 : strip.side * .24
                width: strip.vertical ? 3 : length
                height: strip.vertical ? length : 3
                x: strip.vertical ? 1 : (parent.width-width)/2
                y: strip.vertical ? (parent.height-height)/2 : parent.height-height-1
                radius: 2
                color: task.model?.IsDemandingAttention ? "#ffac69" : task.windowActive ? "#5bfff2" : "#b7c8f2"
            }
            Rectangle {
                visible: task.group
                anchors.right: parent.right
                width: Math.max(15, countLabel.implicitWidth + 5)
                height: 15
                radius: 7
                color: "#244b70"
                Text {
                    id: countLabel
                    anchors.centerIn: parent
                    color: "white"
                    font.pixelSize: 11
                    text: task.model?.ChildCount || ""
                }
            }
            MouseArea {
                id: pointer
                enabled: !strip.editing
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                preventStealing: true
                property point origin
                property bool moving: false
                onPressed: mouse => {
                    origin = Qt.point(mouse.x, mouse.y)
                    moving = false
                }
                onPositionChanged: mouse => {
                    if (!(pressedButtons & Qt.LeftButton)) return
                    if (!moving && Math.hypot(mouse.x-origin.x, mouse.y-origin.y) < 8) return
                    moving = true
                    const point = mapToItem(strip.contentItem, mouse.x, mouse.y)
                    const axis = strip.vertical ? point.y : point.x
                    strip.dropIndex = Math.max(0, Math.min(buttons.count-1, Math.floor(axis/strip.side)))
                }
                onCanceled: { moving = false; strip.dropIndex = -1 }
                onReleased: mouse => {
                    const dest = strip.dropIndex
                    strip.dropIndex = -1
                    if (moving) {
                        moving = false
                        if (dest >= 0 && dest !== task.index && strip.tasks.move(task.index, dest))
                            strip.tasks.syncLaunchers()
                    } else if (containsMouse) {
                        if (mouse.button === Qt.RightButton) actionsMenu.open()
                        else if (mouse.button === Qt.MiddleButton) strip.tasks.requestNewInstance(task.idx())
                        else task.activate()
                    }
                }
            }
            QQC.Popup {
                id: windows
                popupType: QQC.Popup.Window
                parent: task
                margins: -1
                focus: true
                x: strip.vertical
                    ? (task.location === PlasmaCore.Types.RightEdge ? -width - 6 : task.width + 6)
                    : (task.width - width) / 2
                y: strip.vertical ? (task.height - height) / 2
                    : (task.location === PlasmaCore.Types.TopEdge ? task.height + 6 : -height - 6)
                onAboutToShow: task.hideImmediately()
                contentItem: WindowList {
                    tasks: strip.tasks
                    taskRow: task.index
                    appName: task.title
                    appIcon: task.model?.decoration
                    showing: windows.visible
                    availableHeight: Math.max(82, task.Screen.height - strip.side - 48)
                    onActivated: windows.close()
                }
            }
            QQC.Menu {
                id: actionsMenu
                property string singleId: ""
                onAboutToShow: singleId = !task.group ? Windows.identity(task.model?.WinIdList) : ""
                // A panel is only one icon high. Give its menu a separate surface.
                popupType: QQC.Popup.Window
                parent: task
                margins: -1
                readonly property int gap: 6
                width: Math.min(320, Math.max(190, implicitWidth))
                // Some styles include invisible window controls in implicitHeight.
                readonly property real rowsHeight: {
                    let total = topPadding + bottomPadding
                    let visibleRows = 0
                    for (let i = 0; i < count; ++i) {
                        const row = itemAt(i)
                        if (row && (row.included ?? true)) {
                            total += row.implicitHeight
                            visibleRows++
                        }
                    }
                    return total + Math.max(0, visibleRows - 1) * spacing
                }
                height: Math.min(rowsHeight, Math.max(100, task.Screen.height - strip.side - 24))
                x: strip.vertical
                    ? (task.location === PlasmaCore.Types.RightEdge ? -width - gap : task.width + gap)
                    : (task.width - width) / 2
                y: strip.vertical ? (task.height - height) / 2
                    : (task.location === PlasmaCore.Types.TopEdge ? task.height + gap : -height - gap)
                QQC.MenuItem {
                    readonly property bool included: task.group
                    visible: included
                    text: "Choose or close a window…"
                    onTriggered: windows.open()
                }
                QQC.MenuSeparator { readonly property bool included: task.group; visible: included }
                QQC.MenuItem {
                    text: task.model?.IsLauncher ? "Launch" : "New window"
                    enabled: task.model?.IsLauncher || task.model?.CanLaunchNewInstance
                    onTriggered: strip.tasks.requestNewInstance(task.idx())
                }
                QQC.MenuItem {
                    text: task.pinned ? "Unpin" : "Pin to task manager"
                    enabled: task.url.length > 0
                    onTriggered: {
                        if (task.pinned) strip.tasks.requestRemoveLauncher(task.model.LauncherUrlWithoutIcon)
                        else strip.tasks.requestAddLauncher(task.model.LauncherUrlWithoutIcon)
                    }
                }
                QQC.MenuItem {
                    text: "Animated icons…"
                    onTriggered: strip.animationSettingsRequested()
                }
                QQC.MenuSeparator { readonly property bool included: !!task.model?.IsWindow || task.group; visible: included }
                QQC.MenuItem {
                    readonly property bool included: !!task.model?.IsWindow || task.group
                    visible: included
                    text: task.model?.IsMinimized ? "Restore" : "Minimize"
                    enabled: !!task.model?.IsMinimizable
                    onTriggered: strip.tasks.requestToggleMinimized(task.idx())
                }
                QQC.MenuItem {
                    readonly property bool included: !!task.model?.IsWindow || task.group
                    visible: included
                    text: task.model?.IsMaximized ? "Unmaximize" : "Maximize"
                    enabled: !!task.model?.IsMaximizable
                    onTriggered: strip.tasks.requestToggleMaximized(task.idx())
                }
                QQC.MenuItem {
                    readonly property bool included: !!task.model?.IsWindow && !task.group
                    visible: included
                    text: task.model?.IsFullScreen ? "Leave full screen" : "Full screen"
                    enabled: !!task.model?.IsFullScreenable
                    onTriggered: strip.tasks.requestToggleFullScreen(task.idx())
                }
                QQC.MenuItem {
                    readonly property bool included: !!task.model?.IsWindow && !task.group
                    visible: included
                    text: "Keep above others"
                    checkable: true
                    checked: !!task.model?.IsKeepAbove
                    onTriggered: strip.tasks.requestToggleKeepAbove(task.idx())
                }
                QQC.MenuSeparator { readonly property bool included: !!task.model?.IsWindow && !task.group; visible: included }
                QQC.MenuItem {
                    readonly property bool included: !!task.model?.IsWindow && !task.group
                    visible: included
                    text: "Close"
                    enabled: included && !!task.model?.IsClosable && actionsMenu.singleId.length > 0
                    onTriggered: Windows.request(strip.tasks, task.index, actionsMenu.singleId, true)
                }
            }
        }
    }
}
