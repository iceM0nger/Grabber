// [FL-SHELL-TASKS] Settings page: animated icons.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as QQC
import QtQuick.Layouts
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.kde.taskmanager as Tasks
import ".." as Panel
import "../Animations.js" as Animations

KCM.SimpleKCM {
    id: page
    property bool cfg_animationsEnabled
    property bool cfg_animationsEnabledDefault: true
    property int cfg_animationMode
    property int cfg_animationModeDefault: 1
    property int cfg_animationSpeed: 100
    property int cfg_animationSpeedDefault: 100
    property var cfg_animationChoices: []
    property var cfg_animationChoicesDefault: []
    // Read only: saving this page must never write back an old list of pins.
    property var launchers: Plasmoid.configuration?.launchers ?? []

    Tasks.TasksModel {
        id: apps
        groupMode: Tasks.TasksModel.GroupApplications
        sortMode: Tasks.TasksModel.SortManual
        separateLaunchers: true
        hideActivatedLaunchers: true
        launchInPlace: true
        launcherList: page.launchers
    }

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        Kirigami.FormLayout {
            QQC.Switch {
                id: enabledSwitch
                objectName: "enabled"
                Kirigami.FormData.label: "Animated icons:"
                text: checked ? "On" : "Off"
                checked: page.cfg_animationsEnabled
                onToggled: page.cfg_animationsEnabled = checked
            }
            QQC.ComboBox {
                objectName: "mode"
                Kirigami.FormData.label: "Play:"
                enabled: page.cfg_animationsEnabled
                model: ["Continuously", "Only under the pointer", "Never (still picture)"]
                currentIndex: page.cfg_animationMode
                onActivated: index => page.cfg_animationMode = index
            }
            RowLayout {
                Kirigami.FormData.label: "Speed:"
                enabled: page.cfg_animationsEnabled && page.cfg_animationMode !== 2
                QQC.Slider {
                    objectName: "speed"
                    from: 25; to: 300; stepSize: 25
                    snapMode: QQC.Slider.SnapAlways
                    value: page.cfg_animationSpeed
                    onMoved: page.cfg_animationSpeed = Math.round(value)
                    Accessible.name: "Animation speed"
                }
                QQC.Label { text: page.cfg_animationSpeed + " %" }
            }
            QQC.Label {
                visible: Kirigami.Units.longDuration === 0
                text: "Animations are off in System Settings, so icons stay still."
            }
        }
        Kirigami.Separator { Layout.fillWidth: true }
        RowLayout {
            Kirigami.Heading { level: 3; text: "Applications"; Layout.fillWidth: true }
            QQC.Button {
                objectName: "reset"
                text: "Reset all to automatic"
                enabled: page.cfg_animationsEnabled && Array.from(page.cfg_animationChoices || []).length > 0
                onClicked: page.cfg_animationChoices = []
            }
        }
        QQC.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            opacity: .8
            text: "Pinned and open applications. The network animation shows a cable or Wi-Fi, whichever is in use. When the network is not fully connected, a VPN is on or the sound is muted, the application's normal icon is shown."
        }
        Repeater {
            id: rows
            model: apps
            delegate: RowLayout {
                id: row
                required property var model
                readonly property string url: String(model.LauncherUrlWithoutIcon || "")
                readonly property string appId: String(model.AppId || "")
                readonly property string automatic: Animations.automatic(url, appId)
                readonly property string pick: Animations.chosen(page.cfg_animationChoices, url, appId)
                readonly property string animation: page.cfg_animationsEnabled
                    ? Animations.resolve(page.cfg_animationChoices, url, appId) : ""
                // Grabber already has its live sound meter.
                visible: !Animations.keys(url, appId).includes("io.github.snippy.grabber")
                         && Animations.keys(url, appId).length > 0
                enabled: page.cfg_animationsEnabled
                Layout.fillWidth: true
                spacing: Kirigami.Units.largeSpacing
                HoverHandler { id: pointer }
                Item {
                    Layout.preferredWidth: Kirigami.Units.iconSizes.large
                    Layout.preferredHeight: Kirigami.Units.iconSizes.large
                    Kirigami.Icon {
                        anchors.fill: parent
                        source: row.model.decoration
                        visible: !preview.ready
                    }
                    Panel.AnimatedIcon {
                        id: preview
                        anchors.fill: parent
                        animation: row.animation
                        mode: page.cfg_animationMode
                        speed: page.cfg_animationSpeed
                        hovered: pointer.hovered
                    }
                }
                QQC.Label {
                    Layout.fillWidth: true
                    text: row.model.AppName || row.model.display || row.appId
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                }
                QQC.ComboBox {
                    Layout.preferredWidth: Kirigami.Units.gridUnit * 15
                    Accessible.name: "Animation"
                    textRole: "name"
                    valueRole: "id"
                    model: [{ id: "", name: "Automatic (" + (Animations.find(row.automatic)?.name ?? "normal icon") + ")" },
                            { id: Animations.none, name: "Normal icon" }]
                           .concat(Animations.catalog.map(a => ({ id: a.id, name: a.name })))
                    currentIndex: Math.max(0, model.findIndex(o => o.id === row.pick))
                    onActivated: index => page.cfg_animationChoices =
                        Animations.withChoice(page.cfg_animationChoices, row.url, row.appId, model[index].id)
                }
            }
        }
    }
}
