import QtQuick

// Battery drawing + percentage in the top bar, shared by the GameSir and 8BitDo pads.
Row {
    id: root
    property int level: 0                // 0..100
    property bool charging: false
    readonly property color tint: charging ? Theme.ok : level <= 15 ? Theme.warn : Theme.textDim
    spacing: 5

    Item {
        width: 24; height: 12
        anchors.verticalCenter: parent.verticalCenter
        Rectangle {                      // body
            width: 21; height: 12; radius: 3
            color: "transparent"; border.color: root.tint; border.width: 1
            Rectangle {                  // charge
                x: 2; y: 2; height: 8; radius: 1.5
                width: Math.max(1.5, 17 * Math.min(100, root.level) / 100)
                color: root.tint
            }
        }
        Rectangle { x: 22; y: 4; width: 2; height: 4; radius: 1; color: root.tint }
    }
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: (root.charging ? "⚡ " : "") + root.level + "%"
        color: root.tint
        font.family: Theme.fontFamily; font.pixelSize: Theme.fontS
    }
}
