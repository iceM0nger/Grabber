pragma ComponentBehavior: Bound
import QtQuick
import org.kde.plasma.workspace.dbus as DBus
import org.kde.kirigami as Kirigami

Item {
    id: face
    readonly property string appId: "io.github.snippy.Grabber"
    DBus.DBusServiceWatcher {
        id: watcher
        busType: DBus.BusType.Session
        watchedService: face.appId
    }
    DBus.Properties {
        id: meter
        busType: DBus.BusType.Session
        service: face.appId
        path: "/io/github/snippy/Grabber/Meter"
        iface: "io.github.snippy.Grabber.Meter"
    }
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
}
