pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.workspace.dbus as DBus
import org.kde.taskmanager as Tasks
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root
    readonly property string appId: "io.github.snippy.Grabber"
    readonly property bool vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool horizontal: Plasmoid.formFactor === PlasmaCore.Types.Horizontal
    Layout.preferredWidth: horizontal ? height : 48
    Layout.preferredHeight: vertical ? width : 48
    Layout.minimumWidth: horizontal ? height : 24
    Layout.minimumHeight: vertical ? width : 24
    Layout.maximumWidth: horizontal ? height : Infinity
    Layout.maximumHeight: vertical ? width : Infinity
    preferredRepresentation: fullRepresentation
    activationTogglesExpanded: false
    toolTipMainText: "Grabber Live"
    toolTipSubText: watcher.registered ? "Show Grabber" : "Launch Grabber"
    Plasmoid.onActivated: activateGrabber()

    DBus.DBusServiceWatcher {
        id: watcher
        busType: DBus.BusType.Session
        watchedService: root.appId
    }
    DBus.Properties {
        id: meter
        busType: DBus.BusType.Session
        service: root.appId
        path: "/io/github/snippy/Grabber/Meter"
        iface: "io.github.snippy.Grabber.Meter"
    }
    Tasks.TasksModel {
        id: tasks
        launcherList: ["applications:" + root.appId + ".desktop"]
        separateLaunchers: true
        hideActivatedLaunchers: false
    }
    function activateGrabber() {
        let launcher = -1
        for (let i = 0; i < tasks.count; ++i) {
            const idx = tasks.makeModelIndex(i)

            if (tasks.data(idx, Tasks.AbstractTasksModel.IsLauncher)) {
                launcher = i
            } else if (tasks.data(idx, Tasks.AbstractTasksModel.AppId) === appId ||
                       String(tasks.data(idx, Tasks.AbstractTasksModel.LauncherUrlWithoutIcon)) === tasks.launcherList[0]) {
                tasks.requestActivate(idx)
                return
            }
        }
        if (launcher >= 0)
            tasks.requestActivate(tasks.makeModelIndex(launcher))
    }
    fullRepresentation: Item {
        id: face
        property real phase: 0
        readonly property real energy: watcher.registered ? Number(meter.properties.Level || 0) : 0
        Timer {
            interval: 50
            repeat: true
            running: watcher.registered && face.visible && Kirigami.Units.longDuration > 0
            onTriggered: face.phase += .05 * (.72 + face.energy)
        }
        Rectangle {
            id: tile
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height) * .92
            height: width
            radius: width * .20
            border.color: "#245ec8"
            gradient: Gradient {
                GradientStop { position: 0; color: "#447ef5" }
                GradientStop { position: .12; color: "#092684" }
                GradientStop { position: .65; color: "#020a42" }
                GradientStop { position: 1; color: "#102c87" }
            }
            Repeater {
                model: 6
                Rectangle {
                    required property int index
                    readonly property real rest: [.25,.45,.69,.43,.24,.39][index]
                    readonly property real t: face.phase * (3.4 + .31 * index) - 1.32 * index
                    readonly property real pulse: .7 * Math.sin(t) + .3 * Math.sin(t * 1.76)
                    readonly property real size: watcher.registered && Kirigami.Units.longDuration > 0
                        ? rest + .045 * pulse + face.energy * (.45 - rest + .30 * pulse) : rest
                    x: tile.width * (.097 + .138 * index)
                    anchors.verticalCenter: tile.verticalCenter
                    width: tile.width * .116
                    height: tile.height * Math.max(.14, size)
                    radius: width / 2
                    color: ["#18ffe0","#06f5ec","#00ddff","#35acff","#708bff","#bf78ff"][index]
                    Behavior on height { NumberAnimation { duration: 65 } }
                }
            }
        }
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.activateGrabber()
        }
    }
}
