import QtQuick
import QtTest
import org.kde.taskmanager as Tasks
import "../../frostlion-taskmanager/contents/ui" as Frost
import "../../frostlion-taskmanager/contents/ui/Animations.js" as Animations

Item {
    id: scene
    width: 440
    height: 48
    Component {
        id: iconPart
        Frost.AnimatedIcon { width: 33; height: 33; animation: "zen-ripple" }
    }
    Component { id: tasksPart; Tasks.TasksModel {} }
    Component { id: stripPart; Frost.TaskStrip { width: 440; height: 48; vertical: false } }
    TestCase {
        name: "Animations"
        when: windowShown
        function make(props) {
            const icon = createTemporaryObject(iconPart, scene, props)
            verify(icon)
            return icon
        }
        function test_match_data() {
            return [
                { url: "applications:zen.desktop", app: "", want: "zen-ripple" },
                { url: "file:///home/x/.local/share/applications/Zen.desktop", app: "", want: "zen-ripple" },
                { url: "preferred://browser", app: "zen", want: "zen-ripple" },
                { url: "", app: "org.kde.spectacle", want: "spectacle" },
                { url: "applications:kcm_networkmanagement.desktop", app: "systemsettings", want: "network" },
                { url: "applications:org.gnome.Zenity.desktop", app: "zenity", want: "" },
                { url: "", app: "", want: "" }
            ]
        }
        function test_match(d) { compare(Animations.resolve([], d.url, d.app), d.want) }
        function test_choices() {
            const url = "applications:zen.desktop"
            let c = Animations.withChoice(["other=volume"], url, "zen", "zen-orbit")
            compare(Animations.resolve(c, url, "zen"), "zen-orbit")
            c = Animations.withChoice(c, url, "zen", "none")
            compare(c.length, 2)
            compare(Animations.resolve(c, url, "zen"), "")
            c = Animations.withChoice(c, url, "zen", "")
            compare(c, ["other=volume"])
            compare(Animations.resolve(c, url, "zen"), "zen-ripple")
            compare(Animations.resolve(["zen=removed-later"], url, "zen"), "zen-ripple")
        }
        function test_art_loads() {
            for (const art of ["spectacle", "cable", "wifi", "volume-control", "zen-ripple", "zen-orbit"]) {
                const icon = make({ animation: art })
                if (art === "volume-control") { wait(80); verify(!icon.ready); continue }
                tryVerify(() => icon.ready, 2000, art)
            }
        }
        function test_modes() {
            const icon = make({ mode: 1 })
            tryVerify(() => icon.ready)
            verify(!icon.playing)
            icon.hovered = true
            verify(icon.playing)
            tryVerify(() => icon.frame > 1, 1000)
            icon.hovered = false
            verify(!icon.playing)
            compare(icon.frame, 0)
            icon.mode = 0
            verify(icon.playing)
            icon.mode = 2
            icon.hovered = true
            verify(!icon.playing)
            verify(icon.ready)
        }
        function test_hidden_pauses() {
            const icon = make({ mode: 0 })
            tryVerify(() => icon.playing)
            icon.onScreen = false
            verify(!icon.playing)
            icon.onScreen = true
            verify(icon.playing)
            icon.visible = false
            verify(!icon.playing)
        }
        function test_speed() {
            const slow = make({ mode: 0, speed: 25 }), fast = make({ mode: 0, speed: 300 })
            tryVerify(() => slow.playing && fast.playing)
            slow.frame = 0; fast.frame = 0
            wait(500)
            verify(fast.frame >= slow.frame * 4 && fast.frame > 8, fast.frame + " vs " + slow.frame)
        }
        function test_network_state() {
            const part = Qt.createComponent("../../frostlion-taskmanager/contents/ui/NetworkState.qml")
            compare(part.status, Component.Ready, part.errorString())
            const net = createTemporaryObject(part, scene)
            compare(net.artFor("network-wired-activated"), "cable")
            compare(net.artFor("network-wireless-connected-60"), "wifi")
            for (const other of ["network-wired-available", "network-wired-activated-limited", "network-wired-activated-locked",
                                 "network-wireless-connected-60-limited", "network-wireless-disconnected", "network-mobile-100", ""])
                compare(net.artFor(other), "", other)
        }
        function test_volume_state() {
            const part = Qt.createComponent("../../frostlion-taskmanager/contents/ui/VolumeState.qml")
            compare(part.status, Component.Ready, part.errorString())
            const volume = createTemporaryObject(part, scene)
            compare(volume.artFor({ muted: false, volume: 9 }), "volume")
            compare(volume.artFor({ muted: true, volume: 9 }), "")
            compare(volume.artFor({ muted: false, volume: 0 }), "")
            compare(volume.artFor(null), "")
        }
        function playing(item, out) {
            if (item instanceof Frost.AnimatedIcon) out.push(item)
            for (const child of item.children) playing(child, out)
            return out
        }
        function test_strip_switch_and_scroll() {
            const tasks = createTemporaryObject(tasksPart, scene)
            const strip = createTemporaryObject(stripPart, scene, { tasks: tasks, animationMode: 0 })
            tasks.launcherList = [Qt.resolvedUrl("../../io.github.snippy.Grabber.desktop").toString()]
            wait(50)
            compare(playing(strip.contentItem, []).length, 0)  // Grabber keeps its meter
            const spectacle = "applications:org.kde.spectacle.desktop"
            tasks.launcherList = [spectacle]
            tryVerify(() => playing(strip.contentItem, []).some(i => i.playing), 2000)
            strip.contentX = 60
            tryVerify(() => !playing(strip.contentItem, []).some(i => i.playing))
            strip.contentX = 0
            tryVerify(() => playing(strip.contentItem, []).some(i => i.playing))
            strip.animationChoices = ["org.kde.spectacle=none"]
            tryCompare(playing(strip.contentItem, []), "length", 0)
            strip.animationChoices = []
            strip.animationsEnabled = false
            wait(20)
            compare(playing(strip.contentItem, []).length, 0)
        }
    }
}
