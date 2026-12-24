import QtQuick
import QtTest
import org.kde.taskmanager as Tasks
import "../../frostlion-taskmanager/contents/ui" as Frost
import "../../frostlion-taskmanager/contents/ui/Windows.js" as Windows

Item {
    width: 500
    height: 640
    QtObject {
        id: fake
        property var entries: []
        property string action: ""
        signal dataChanged()
        signal rowsInserted()
        signal rowsRemoved()
        signal rowsMoved()
        signal layoutChanged()
        signal modelReset()
        onEntriesChanged: layoutChanged()
        function rowCount(parent) { return parent === undefined ? 1 : entries.length }
        function makeModelIndex(parent, child) { return child === undefined ? -1 : child }
        function data(idx, role) {
            const group = idx === -1 && entries.length > 1
            const item = entries[Math.max(0, idx)]
            if (role === Tasks.AbstractTasksModel.IsGroupParent) return group
            if (role === Tasks.AbstractTasksModel.IsWindow) return !!item
            if (role === Tasks.AbstractTasksModel.WinIdList) return group ? entries.map(e => e.id) : [item.id]
            if (role === Tasks.AbstractTasksModel.IsClosable) return item.closable !== false
            if (role === Tasks.AbstractTasksModel.IsExcludedFromCapture) return item.excluded
            if (role === Qt.DisplayRole) return item.title
            return false
        }
        function name(idx) {
            if (idx === -1 && entries.length > 1) return "GROUP"
            return entries[Math.max(idx,0)].id
        }
        function requestClose(idx) { action = "close " + name(idx) }
        function requestActivate(idx) { action = "activate " + name(idx) }
    }
    Frost.WindowList {
        id: list
        availableHeight: 620
        tasks: fake
        taskRow: 0
        appName: "Zen"
        appIcon: "web-browser"
        showing: true
    }
    TestCase {
        name: "WindowControls"
        when: windowShown
        property var first: ({id:"A", title:"Original", excluded:false})
        property var second: ({id:"B", title:"Second", excluded:false})
        function init() {
            list.showing = false
            list.previewSource = ""
            fake.action = ""
            fake.entries = [first, second]
            list.showing = true
            tryCompare(list, "count", 2)
            list.forceLayout()
        }
        function control(row, name) {
            const button = findChild(list.itemAtIndex(row), name)
            verify(!!button, name)
            return button
        }
        function test_liveSources() {
            list.previewSource = Qt.resolvedUrl("TestStream.qml")
            const a = control(0,"thumbnail-A")
            const b = control(1,"thumbnail-B")
            tryCompare(a, "status", Loader.Ready)
            tryCompare(b, "status", Loader.Ready)
            verify(a.item.visible && b.item.visible)
            compare(a.item.uuid, "A")
            compare(b.item.uuid, "B")
            const icon = control(1,"fallback-B")
            verify(icon.visible)
            b.item.ready = true
            tryCompare(icon, "visible", false)
            verify(control(0,"fallback-A").visible)
            a.item.ready = true
            waitForRendering(a.item)
            const frame = grabImage(list)
            const posA = a.mapToItem(list,20,20)
            const posB = b.mapToItem(list,20,20)
            verify(frame.blue(posA.x,posA.y) > 200)
            verify(frame.green(posB.x,posB.y) > 100)
            verify(frame.blue(posB.x,posB.y) < 10)
            b.item.ready = false
            tryCompare(icon, "visible", true)
            fake.entries = [first, {id:"B",title:"Private window",excluded:false}]
            tryCompare(b,"active",false)
            tryCompare(icon,"visible",true)
            verify(!b.item)
            fake.entries = [{id:"A", title:"Protected",excluded:true},second]
            tryCompare(a,"active",false)
            tryCompare(b,"status",Loader.Ready)
            compare(b.item.uuid,"B")
            list.showing = false
            tryCompare(list, "count", 0)
        }
        function test_caption_scroll() {
            fake.entries = [first, {id:"B",title:"Long video title · ".repeat(9)+"\nZen",excluded:false}]
            const title = control(1,"caption-B")
            const preview = control(1,"thumbnail-B")
            verify(preview.width > 340 && preview.height > 180)
            verify(title.mapToItem(list,0,0).y >= preview.mapToItem(list,0,preview.height).y)
            compare(title.lineCount,1)
            mouseMove(control(1,"activate-B"))
            tryVerify(() => title.x < -1, 2000)
            mouseMove(control(0,"activate-A"))
            tryCompare(title,"x",0)
            verify(!control(0,"caption-A").parent.scrolling)
        }
        function test_normal() {
            verify(list.model.get(0).preview && list.model.get(1).preview)
            mouseClick(control(0,"activate-A"))
            compare(fake.action,"activate A")
            mouseClick(control(1,"close-B"))
            compare(fake.action,"close B")
            compare(list.count,2) // a hung application has not accepted the request
            verify(list.itemAtIndex(1).requested)
        }
        function test_private() {
            fake.entries = [first,{id:"B", title:"Hidden tab — Private Browsing",excluded:false}]
            verify(!list.model.get(1).preview)
            verify(!list.model.get(1).label.includes("Hidden"))
            mouseClick(control(1,"activate-B"))
            compare(fake.action,"activate B")
            mouseClick(control(1,"close-B"))
            compare(fake.action,"close B")
        }
        function test_excludedAndMissing() {
            fake.entries = [{id:"A",title:"Blocked",excluded:true},{id:"B",title:"No policy"}]
            verify(!list.model.get(0).preview && !list.model.get(1).preview)
            verify(!control(1,"thumbnail-B").active)
            mouseClick(control(1,"close-B"))
            compare(fake.action,"close B")
        }
        function test_reorder() {
            const button = control(1,"close-B")
            mousePress(button)
            fake.entries = [second, first]
            list.forceLayout()
            mouseRelease(button)
            compare(fake.action,"close B")
        }
        function test_otherWindowDisappears() {
            const button = control(1,"close-B")
            mousePress(button)
            fake.entries = [second]
            list.forceLayout()
            mouseRelease(button)
            compare(fake.action,"close B")
            tryCompare(list, "count", 1)
        }
        function test_collapse() {
            const button = control(1,"close-B")
            mousePress(button)
            fake.entries = [first]
            mouseRelease(button)
            compare(fake.action,"")
            verify(!Windows.request(fake,0,"B",true))
            tryCompare(list,"count",1)
            mouseClick(control(0,"activate-A"))
            compare(fake.action,"activate A")
        }
        function test_remainingTarget() {
            fake.entries = [second]
            verify(Windows.request(fake,0,"B",true))
            compare(fake.action,"close B")
        }
        function test_disabledAndDuplicate() {
            fake.entries = [first,{id:"B",title:"Busy",closable:false}]
            verify(!control(1,"close-B").enabled)
            verify(!Windows.request(fake,0,"B",true))
            fake.entries = [first,first]
            verify(!Windows.request(fake,0,"A",true))
            compare(fake.action,"")
        }
    }
}
