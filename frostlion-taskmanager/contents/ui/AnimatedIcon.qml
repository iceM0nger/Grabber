// [FL-SHELL-TASKS] One animated icon from a sprite sheet with transparency.
pragma ComponentBehavior: Bound
import QtQuick
import org.kde.kirigami as Kirigami

// Qt's AnimatedSprite redraws the panel on every screen refresh. This moves a
// sheet behind a window instead, so the panel redraws only when the frame changes.
Item {
    id: icon
    enum Mode { Continuous, Hover, Still }
    required property string animation
    property int mode: AnimatedIcon.Mode.Hover
    property int speed: 100
    property bool hovered: false
    property bool onScreen: true
    readonly property string art: animation === "network" || animation === "volume"
                                  ? (device.item?.art ?? "") : animation
    // False means: show the application's own icon.
    readonly property bool ready: art !== "" && sheet.status === Image.Ready
    readonly property bool playing: ready && visible && onScreen && !!Window.window?.visible
                                    && Kirigami.Units.longDuration > 0
                                    && (mode === AnimatedIcon.Mode.Continuous
                                        || mode === AnimatedIcon.Mode.Hover && hovered)
    property int frame: 0
    clip: true
    onPlayingChanged: if (!playing) frame = 0

    Loader {
        id: device
        active: icon.animation === "network" || icon.animation === "volume"
        source: !active ? "" : icon.animation === "network" ? "NetworkState.qml" : "VolumeState.qml"
    }
    Timer {
        interval: Math.round(1000 / 12 * 100 / Math.max(25, Math.min(300, icon.speed)))
        repeat: true
        running: icon.playing
        onTriggered: icon.frame = (icon.frame + 1) % 24
    }
    Image {
        id: sheet
        readonly property int cell: Math.min(128, Math.ceil(icon.width * Screen.devicePixelRatio))
        source: icon.art !== "" && icon.width > 0 ? Qt.resolvedUrl("../icons/" + icon.art + ".png") : ""
        sourceSize: Qt.size(cell * 6, cell * 4)
        asynchronous: true
        visible: icon.ready
        width: icon.width * 6
        height: icon.height * 4
        x: -(icon.frame % 6) * icon.width
        y: -Math.floor(icon.frame / 6) * icon.height
    }
}
