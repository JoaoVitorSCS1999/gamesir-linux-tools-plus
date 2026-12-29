import QtQuick
import App 1.0

// Top-bar contents while the 8BitDo controller is the active device: its three
// profiles, a reload button and its status. A pill picks what the pages EDIT; the
// dot marks the one the controller is running (switched on the controller itself).
Row {
    id: root
    property bool compact: false
    spacing: 8

    Repeater {
        model: pad8.present ? pad8.profiles : []
        delegate: PillButton {
            required property var modelData
            anchors.verticalCenter: parent.verticalCenter
            label: root.compact ? "P" + (modelData.index + 1) : modelData.label
            enabled: modelData.exists && !pad8.busy
            highlight: pad8.selectedProfile === modelData.index
            statusDot: pad8.activeProfile === modelData.index ? Theme.ok : "transparent"
            onClicked: pad8.selectProfile(modelData.index)
        }
    }
    PillButton {
        anchors.verticalCenter: parent.verticalCenter
        visible: pad8.present
        enabled: !pad8.busy && pad8.pendingCount === 0
        label: root.compact ? "⟳" : "⟳ " + I18n.t("Reload")
        onClicked: pad8.refresh()
    }
    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: 8; height: 8; radius: 4
        color: pad8.present ? Theme.ok : Theme.warn
    }
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: I18n.t(pad8.present ? "Connected" : "Not connected")
              + (pad8.present && !root.compact
                 ? " · " + I18n.t(pad8.wireless ? "Wireless" : "Wired") + " · v" + pad8.firmware : "")
        color: Theme.textDim
        font.family: Theme.fontFamily; font.pixelSize: Theme.fontS
    }
    BatteryIndicator {
        anchors.verticalCenter: parent.verticalCenter
        visible: pad8.present && pad8.battery >= 0
        level: pad8.battery
        charging: pad8.charging
    }
}
