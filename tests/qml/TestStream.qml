import QtQuick

// Stand-in for a Wayland stream that can't become ready while hidden.
Rectangle {
    property string uuid: ""
    property bool ready: false
    color: ready ? (uuid === "A" ? "blue" : "green") : "transparent"
}
