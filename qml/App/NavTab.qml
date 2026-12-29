import QtQuick

// A top-nav item: icon glyph + label, with an animated active pill behind it.
Item {
    id: root
    property string label: I18n.t("")
    property bool active: false
    property string pad8Icon: ""          // 8BitDo tabs: icon from its program, if installed
    signal clicked()

    implicitWidth: row.implicitWidth + 28
    implicitHeight: 38

    Rectangle {
        anchors.fill: parent
        radius: 8
        color: root.active ? Theme.accent
                           : (hover.hovered ? Theme.cardHover : "transparent")
        Behavior on color { ColorAnimation { duration: 120 } }
    }

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 7
        Pad8Icon {
            visible: root.pad8Icon !== "" && status === Image.Ready
            anchors.verticalCenter: parent.verticalCenter
            name: root.pad8Icon; size: 16
            ink: root.active ? Theme.textOnAccent : Theme.textDim
        }
        Text {
            text: I18n.t(root.label)
            anchors.verticalCenter: parent.verticalCenter
            color: root.active ? Theme.textOnAccent : Theme.textDim
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontM
            font.weight: root.active ? Font.DemiBold : Font.Normal
        }
    }

    HoverHandler { id: hover }
    TapHandler { onTapped: root.clicked() }
}
