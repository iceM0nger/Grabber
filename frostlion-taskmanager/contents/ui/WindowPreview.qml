pragma ComponentBehavior: Bound
import QtQuick
import org.kde.taskmanager as Tasks
import org.kde.pipewire as PipeWire

// Loaded only while a permitted window is on screen. No image is stored.
PipeWire.PipeWireSourceItem {
    id: preview
    property string uuid: ""
    // Use KWin's node for this window only, as Plasma's task manager does.
    nodeId: request.nodeId
    Tasks.ScreencastingRequest {
        id: request
        uuid: preview.uuid
    }
}
