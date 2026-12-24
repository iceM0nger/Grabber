// [FL-SHELL-TASKS] Cable or Wi-Fi art, only while that connection really works.
import QtQuick
import org.kde.plasma.networkmanagement as NM

Item {
    property NM.ConnectionIcon link: NM.ConnectionIcon {}
    // Offline, connecting, limited and VPN states keep the normal icon.
    readonly property string art: artFor(link.connectionIcon)
    function artFor(name) {
        if (/^network-wired-activated$/.test(name)) return "cable"
        if (/^network-wireless-connected-\d+$/.test(name)) return "wifi"
        return ""
    }
}
