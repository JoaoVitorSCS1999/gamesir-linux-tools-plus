import QtQuick
import App 1.0

// A choice named after a controller button: the original program's icon in the theme's
// colour when its pictures are installed, otherwise the button's name.
Rectangle {
    id: k
    property string name
    property bool highlight: false
    signal clicked()
    // the original writes these two out, too small to read here
    readonly property bool icon: pad8.hasArt && name !== "None" && name !== "Star"
    readonly property color ink: highlight ? Theme.textOnAccent : Theme.text
    width: icon ? 46 : label.implicitWidth + 20; height: 32; radius: 7
    color: highlight ? Theme.accent : hov.hovered ? Theme.buttonHover : Theme.button
    border.width: 1; border.color: highlight ? Qt.lighter(Theme.accent, 1.2) : Theme.cardBorder
    Behavior on color { ColorAnimation { duration: 100 } }
    Pad8Icon { anchors.centerIn: parent; visible: k.icon; name: "key_" + k.name; ink: k.ink; size: 30 }
    Text {
        id: label
        anchors.centerIn: parent; visible: !k.icon
        text: k.name === "Star" ? "★ Turbo" : I18n.t(k.name)
        color: k.ink; font.family: Theme.fontFamily; font.pixelSize: Theme.fontM
    }
    HoverHandler { id: hov }
    TapHandler { onTapped: k.clicked() }
}
