# FrostLion Task Manager

A Plasma 6 panel alternative that uses the KDE TasksModel. The Grabber launcher shows six bars driven by the Level property on the local session bus. The icon remains static when Grabber is closed. No audio or caption text is sent to the panel.

## Local installation

Grabber registers the package at first launch on KDE. In panel edit mode, open Show Alternatives on Icons-Only Task Manager and choose FrostLion Task Manager. Remove the separate Grabber Live applet after confirming the row is working.

For a separate test installation from the parent directory, run `kpackagetool6 -t Plasma/Applet -i ./frostlion-taskmanager`. Install Grabber's desktop entry first. For an OS image use the source directory here. The per-user copy may contain personal launcher URLs.

## Controls

Click to launch, focus or minimize. Hover over an icon or click a group to list individual windows. Right-click a group and choose **Choose or close a window…** to open the same list. Click the title or preview to activate that window. Its × sends a normal close request to that specific window. An unresponsive application may ignore it. The panel never escalates to killing the process. Middle-click opens a new instance where supported. Right-click for pinning and window controls. Drag to reorder, or scroll over a crowded row to reach more icons.

## Animated icons

Right-click any icon and choose **Animated icons…**. The page has the ON/OFF switch, the mode (continuous, only under the pointer, still picture), the speed (25 to 300 %) and a choice for each application. Off brings back every application's own icon.

Animations are matched by desktop ID in `contents/ui/Animations.js`. Each sheet in `contents/icons` is a transparent 768x512 PNG with 24 frames of 128 px in 6x4 cells, played at 12 frames per second. To add one, put the PNG there and add a line to the catalog. Icons that are scrolled away or hidden stop, and so does everything when Plasma's animations are off.

The network icon shows a cable or Wi-Fi from NetworkManager's real state. Offline, limited and VPN connections, and muted sound, keep the normal icon. Plasma's own network and volume indicators near the clock are separate widgets and are not touched. Artwork by Snippy; the cable sheet was drawn by Claude to match.

## Rollback

In panel edit mode use Show Alternatives to select Icons-Only Task Manager. The installer leaves the Plasma panel configuration alone. Plasma controls which widget-specific settings survive a switch. Once the FrostLion widget is no longer in use, its local package can be removed with `kpackagetool6 -t Plasma/Applet -r org.frostlion.taskmanager`.

## Window previews

On Plasma Wayland, the list requests live previews through KDE's task manager and PipeWire only for visible rows with an explicit false capture-exclusion flag. Recognized private titles also suppress previews. Private browsing has no universal window title, so titles alone cannot identify every private window. If permission is unknown, the stream fails or the thumbnail provider is missing, the icon and controls remain available. No thumbnails are saved.

After an upgrade, start Grabber once on KDE to install the local package. Reload Plasma Shell to pick up the changed QML. Run `qmltestrunner -input tests/qml` from the Grabber directory to exercise the window controls with simulated window identities.
