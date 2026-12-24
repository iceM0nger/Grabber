// [FL-SHELL-TASKS] Volume art, only while the default output is audible.
import QtQuick
import org.kde.plasma.private.volume as Volume

Item {
    readonly property var sink: Volume.PreferredDevice.sink
    readonly property string art: artFor(sink)
    function artFor(device) {
        return device && !device.muted && device.volume > 0 ? "volume" : ""
    }
}
