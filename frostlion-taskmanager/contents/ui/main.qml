pragma ComponentBehavior: Bound
import QtQuick
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.taskmanager as Tasks
import "Defaults.js" as Defaults
import "Pins.js" as Pins

PlasmoidItem {
    id: root
    preferredRepresentation: fullRepresentation
    Plasmoid.constraintHints: Plasmoid.CanFillArea
    readonly property bool vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property var settings: Plasmoid.configuration
    Tasks.ActivityInfo { id: activities }
    Tasks.TasksModel {
        id: windowModel
        property bool ready: false
        screenGeometry: Plasmoid.containment.screenGeometry
        activity: activities.currentActivity
        filterByCurrentVirtualDesktop: root.settings.showOnlyCurrentDesktop
        filterByScreen: root.settings.showOnlyCurrentScreen
        filterByActivity: root.settings.showOnlyCurrentActivity
        groupMode: Tasks.TasksModel.GroupApplications
        sortMode: Tasks.TasksModel.SortManual
        separateLaunchers: true
        hideActivatedLaunchers: true
        launchInPlace: true
        onLauncherListChanged: {
            if (ready) root.settings.launchers = launcherList
        }
        Component.onCompleted: {
            const saved = root.settings.launchers || []
            launcherList = root.settings.initialized ? saved : Pins.initial(saved, Defaults.pins, Defaults.before)
            root.settings.launchers = launcherList
            root.settings.initialized = true
            ready = true
        }
    }
    fullRepresentation: TaskStrip {
        tasks: windowModel
        vertical: root.vertical
        editing: Plasmoid.containment.corona?.editMode ?? false
        animationsEnabled: root.settings.animationsEnabled
        animationMode: root.settings.animationMode
        animationSpeed: root.settings.animationSpeed
        animationChoices: root.settings.animationChoices
        onAnimationSettingsRequested: Plasmoid.internalAction("configure")?.trigger()
    }
}
