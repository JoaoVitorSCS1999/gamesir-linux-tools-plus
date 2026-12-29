import QtQuick
import QtQuick.Shapes
import App 1.0

// The controller, as photos from the user's 8BitDo program (front, top, back) with
// live presses, lights and click areas drawn over them in Deadband's style.
// Without the photos it shows Pad8View, the drawing.
Item {
    id: root
    property string side: "front"            // front | top | back
    property bool interactive: false         // buttons can be clicked
    property var tagged: []                  // buttons that show their new function on the photo
    property int margin: 8
    property bool lightsMode: false
    property string selected: ""
    property var outputs: ({})
    property var lights: []
    property var selectedLights: []
    signal buttonTapped(string name)
    signal lightTapped(int index, bool additive)

    readonly property var sides: ({
        front: { ratio: 1.4284, spots: {
            "LB": [0.215, 0.032, 0.13, 0.034, 0.5], "RB": [0.785, 0.032, 0.13, 0.034, 0.5],
            "L3": [0.211, 0.277, 0.13, 0.13, 0.5], "R3": [0.638, 0.505, 0.13, 0.13, 0.5],
            "Y": [0.7895, 0.1755, 0.072, 0.072, 0.5], "B": [0.8605, 0.2787, 0.072, 0.072, 0.5],
            "X": [0.7185, 0.2787, 0.072, 0.072, 0.5], "A": [0.7895, 0.3819, 0.072, 0.072, 0.5],
            "Up": [0.362, 0.425, 0.052, 0.056, 0.15], "Down": [0.362, 0.585, 0.052, 0.056, 0.15],
            "Left": [0.305, 0.505, 0.056, 0.052, 0.15], "Right": [0.419, 0.505, 0.056, 0.052, 0.15],
            "View": [0.3685, 0.1575, 0.05, 0.05, 0.5], "Home": [0.4994, 0.1553, 0.064, 0.064, 0.5],
            "Menu": [0.63, 0.1575, 0.05, 0.05, 0.5], "Star": [0.567, 0.268, 0.05, 0.05, 0.5] } },
        top: { ratio: 2.375, spots: {
            "LT": [0.152, 0.30, 0.14, 0.11, 0.2], "RT": [0.848, 0.30, 0.14, 0.11, 0.2],
            "LB": [0.165, 0.62, 0.17, 0.065, 0.3], "RB": [0.835, 0.62, 0.17, 0.065, 0.3],
            "L4": [0.264, 0.475, 0.075, 0.05, 0.3], "R4": [0.736, 0.475, 0.075, 0.05, 0.3] } },
        back: { ratio: 1.433, spots: {
            "PR": [0.274, 0.512, 0.12, 0.15, 0.35], "PL": [0.726, 0.512, 0.12, 0.15, 0.35],
            "RB": [0.18, 0.04, 0.13, 0.035, 0.5], "LB": [0.82, 0.04, 0.13, 0.035, 0.5],
            "RT": [0.17, 0.135, 0.12, 0.075, 0.4], "LT": [0.83, 0.135, 0.12, 0.075, 0.4],
            "R4": [0.30, 0.075, 0.07, 0.04, 0.4], "L4": [0.70, 0.075, 0.07, 0.04, 0.4] } }
    })
    readonly property var here: sides[side]
    readonly property var pressed: pad8.live.pressed
    function changed(n) {
        var out = outputs["key_" + n] || ""
        return !lightsMode && out !== "" && out !== n && !(out === "None" && ["PL", "PR", "L4", "R4"].indexOf(n) >= 0)
    }
    Pad8View {
        anchors.fill: parent
        visible: !pad8.hasArt
        lightsMode: root.lightsMode; selected: root.selected; outputs: root.outputs
        lights: root.lights; selectedLights: root.selectedLights
        onButtonTapped: function (name) { root.buttonTapped(name) }
        onLightTapped: function (i, additive) { root.lightTapped(i, additive) }
    }

    Item {
        id: box
        visible: pad8.hasArt
        width: Math.min(root.width - root.margin, (root.height - root.margin) * root.here.ratio); height: width / root.here.ratio
        anchors.centerIn: parent

        Image {
            anchors.fill: parent
            source: pad8.hasArt ? "image://pad8/photo/" + root.side + pad8.finish : ""
            fillMode: Image.Stretch; smooth: true; mipmap: true
        }

        Repeater {                           // the 24 lights, only where they are the subject
            model: root.lightsMode ? 24 : 0
            Shape {
                id: arc
                required property int index
                readonly property bool sel: root.selectedLights.indexOf(index) >= 0
                readonly property real r: box.width * 0.083
                readonly property var c: root.sides.front.spots[index < 12 ? "L3" : "R3"]
                x: c[0] * box.width; y: c[1] * box.height
                opacity: arc.sel || root.selectedLights.length === 0 ? 1 : 0.6
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: arc.sel ? "black" : "#70000000"; fillColor: "transparent"
                    strokeWidth: box.width * (arc.sel ? 0.044 : 0.032); capStyle: ShapePath.FlatCap
                    PathAngleArc { radiusX: arc.r; radiusY: arc.r; startAngle: 75 + 30 * arc.index; sweepAngle: 30 }
                }
                ShapePath {
                    strokeColor: root.lights[arc.index] || "#101115"; fillColor: "transparent"
                    strokeWidth: box.width * 0.024; capStyle: ShapePath.FlatCap
                    PathAngleArc { radiusX: arc.r; radiusY: arc.r; startAngle: 76.5 + 30 * arc.index; sweepAngle: 27 }
                }
            }
        }

        Repeater {
            model: root.lightsMode ? [] : Object.keys(root.here.spots)
            Rectangle {
                id: b
                required property string modelData
                readonly property var s: root.here.spots[modelData]
                readonly property bool held: root.pressed.indexOf(modelData) >= 0
                readonly property bool sel: root.selected === modelData
                readonly property var axis: modelData === "L3" ? pad8.live.left
                                          : modelData === "R3" ? pad8.live.right : null
                readonly property color tint: Theme.accent
                width: s[2] * box.width; height: s[3] * box.width
                x: s[0] * box.width - width / 2; y: s[1] * box.height - height / 2
                radius: Math.min(width, height) * s[4]
                color: held ? Qt.rgba(tint.r, tint.g, tint.b, 0.7)
                     : hov.hovered && root.interactive ? Qt.rgba(tint.r, tint.g, tint.b, 0.3) : "transparent"
                border.width: sel ? 3 : root.changed(modelData) && root.interactive || held ? 2 : 0
                border.color: Theme.accent
                Rectangle {                  // where the stick points
                    visible: b.axis !== null && (b.axis[0] !== 0 || b.axis[1] !== 0)
                    width: parent.width * 0.22; height: width; radius: width / 2
                    color: Theme.accent; border.color: "white"; border.width: 2
                    x: (parent.width - width) / 2 * (1 + (b.axis ? b.axis[0] : 0))
                    y: (parent.height - height) / 2 * (1 + (b.axis ? b.axis[1] : 0))
                }
                Rectangle {                  // what a remapped button does
                    visible: root.tagged.indexOf(b.modelData) >= 0 && root.changed(b.modelData)
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.top: parent.bottom; anchors.topMargin: 3
                    width: tag.width + 14; height: 24; radius: 6; color: Theme.accent; z: 5
                    Row {
                        id: tag
                        readonly property string out: root.outputs["key_" + b.modelData] || ""
                        readonly property bool icon: out !== "Star" && out !== "None" && out.indexOf("0x") !== 0
                        anchors.centerIn: parent; spacing: 3
                        Text { anchors.verticalCenter: parent.verticalCenter; color: Theme.textOnAccent
                               font.family: Theme.fontFamily; font.pixelSize: Theme.fontS
                               text: tag.icon ? "→" : tag.out === "Star" ? "→ Turbo"
                                   : tag.out === "None" ? "→ " + I18n.t("None") : I18n.t("Special") }
                        Pad8Icon { visible: tag.icon; size: 22
                                   name: visible ? "key_" + tag.out : "key_A"; ink: Theme.textOnAccent }
                    }
                }
                HoverHandler { id: hov }
                TapHandler { enabled: root.interactive; onTapped: root.buttonTapped(b.modelData) }
            }
        }

        Repeater {
            model: root.lightsMode ? ["L3", "R3"] : []
            MouseArea {
                required property int index
                required property string modelData
                width: box.width * 0.22; height: width
                x: root.sides.front.spots[modelData][0] * box.width - width / 2
                y: root.sides.front.spots[modelData][1] * box.height - height / 2
                cursorShape: Qt.PointingHandCursor
                onClicked: function (m) {
                    var a = Math.atan2(m.y - height / 2, m.x - width / 2) * 180 / Math.PI
                    var i = ((Math.round((a - 90) / 30) % 12) + 12) % 12
                    root.lightTapped(index * 12 + i, (m.modifiers & (Qt.ControlModifier | Qt.ShiftModifier)) !== 0)
                }
            }
        }
    }
}
