// [FL-SHELL-TASKS] Pages of the Task Manager's settings window.
import QtQuick
import org.kde.plasma.configuration

ConfigModel {
    ConfigCategory {
        name: "Animated Icons"
        icon: "media-playback-start"
        source: "config/ConfigAnimations.qml"
    }
}
