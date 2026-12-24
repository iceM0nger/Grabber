import QtQuick
import QtTest
import org.kde.taskmanager as Tasks
import "../../frostlion-taskmanager/contents/ui" as Frost

Item {
    width: 440
    height: 48
    Tasks.TasksModel { id: tasks }
    Frost.TaskStrip {
        id: strip
        anchors.fill: parent
        tasks: tasks
        vertical: false
    }
    TestCase {
        name: "TaskStrip"
        when: windowShown
        function test_model() {
            compare(strip.tasks, tasks)
            tasks.launcherList = [Qt.resolvedUrl("../../io.github.snippy.Grabber.desktop").toString()]
            wait(25)
            verify(tasks.rowCount() > 0)
            const c = Qt.createComponent("../../frostlion-taskmanager/contents/ui/WindowPreview.qml")
            compare(c.status, Component.Ready, c.errorString())
        }
    }
}
