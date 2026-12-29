import QtQuick
import QtQuick.Shapes
import App 1.0

// Vector drawing of the 8BitDo Ultimate 2. The outline is a set of points measured
// from the real controller's silhouette; everything on it is drawn here. Used by
// the Buttons tab (live presses, remaps, click to edit) and by the Lights tab (the
// two rings of 12 lights around the sticks, click to select).
//
// PL/PR sit on the back and L4/R4 beside the bumpers, so they are drawn in a lighter outline.
Item {
    id: root
    property bool lightsMode: false
    property string selected: ""            // button being edited
    property var outputs: ({})              // {button: output} from the settings
    property var lights: []                 // 24 colours: left ring, then right ring
    property var selectedLights: []
    readonly property var pressed: pad8.live.pressed
    signal buttonTapped(string name)
    signal lightTapped(int index, bool additive)

    readonly property real aspect: 1.28
    implicitWidth: 560
    implicitHeight: implicitWidth / aspect

    readonly property var outline: [[0.2341,0.0],[0.2738,0.0],[0.302,0.006],[0.3156,0.0254],[0.3208,0.0209],[0.3657,0.0194],[0.6353,0.0194],[0.6782,0.0209],[0.6855,0.0254],[0.6876,0.0179],[0.698,0.006],[0.7273,0.0],[0.7649,0.0],[0.8056,0.009],[0.8349,0.0224],[0.8704,0.0493],[0.8986,0.0806],[0.8997,0.1075],[0.907,0.1104],[0.9227,0.1358],[0.9467,0.2],[0.9624,0.2731],[0.9739,0.3582],[0.9916,0.5552],[1.0,0.7104],[0.9979,0.806],[0.9885,0.8731],[0.9749,0.9179],[0.954,0.9537],[0.9206,0.9836],[0.8892,1.0],[0.8819,1.0],[0.8537,0.9627],[0.8297,0.9194],[0.7618,0.7567],[0.7482,0.7284],[0.7325,0.706],[0.7189,0.6955],[0.6949,0.6881],[0.3166,0.6866],[0.2978,0.6896],[0.2706,0.703],[0.2529,0.7269],[0.2341,0.7657],[0.1682,0.9239],[0.1484,0.9597],[0.1202,0.9985],[0.1108,1.0],[0.0794,0.9836],[0.0554,0.9642],[0.0355,0.9388],[0.0178,0.897],[0.0084,0.8567],[0.001,0.7881],[0.0,0.7164],[0.0052,0.6],[0.0199,0.4209],[0.0303,0.3239],[0.047,0.2254],[0.0564,0.1896],[0.0711,0.1493],[0.093,0.1104],[0.1003,0.109],[0.1003,0.0836],[0.1087,0.0701],[0.1421,0.0388],[0.1703,0.0194],[0.2038,0.006]]
    // name: [x, y, width, height, corner] in parts of the drawing's width (y of its height)
    readonly property var spots: ({
        "LT": [0.17, -0.075, 0.13, 0.042, 0.4], "RT": [0.83, -0.075, 0.13, 0.042, 0.4],
        "LB": [0.215, 0.052, 0.15, 0.042, 0.4], "RB": [0.785, 0.052, 0.15, 0.042, 0.4],
        "L4": [0.36, -0.045, 0.075, 0.042, 0.4], "R4": [0.64, -0.045, 0.075, 0.042, 0.4],
        "L3": [0.211, 0.277, 0.112, 0.112, 0.5], "R3": [0.638, 0.505, 0.112, 0.112, 0.5],
        "Y": [0.7895, 0.1755, 0.069, 0.069, 0.5], "B": [0.8605, 0.2787, 0.069, 0.069, 0.5],
        "X": [0.7185, 0.2787, 0.069, 0.069, 0.5], "A": [0.7895, 0.3819, 0.069, 0.069, 0.5],
        "Up": [0.362, 0.425, 0.05, 0.055, 0.15], "Down": [0.362, 0.585, 0.05, 0.055, 0.15],
        "Left": [0.305, 0.505, 0.055, 0.05, 0.15], "Right": [0.419, 0.505, 0.055, 0.05, 0.15],
        "View": [0.3685, 0.1575, 0.047, 0.047, 0.5], "Home": [0.4994, 0.1553, 0.06, 0.06, 0.5],
        "Menu": [0.63, 0.1575, 0.047, 0.047, 0.5], "Star": [0.567, 0.268, 0.047, 0.047, 0.5],
        "PL": [0.2, 0.66, 0.075, 0.075, 0.3], "PR": [0.8, 0.66, 0.075, 0.075, 0.3]
    })
    readonly property var glyphs: ({ "View": "−", "Menu": "+", "Star": "★", "Home": "⌂",
                                     "Up": "▲", "Down": "▼", "Left": "◀", "Right": "▶" })

    Item {
        id: box                              // the body, with room above for the triggers
        width: Math.min(root.width, root.height * root.aspect)
        height: width / 1.4284
        anchors.horizontalCenter: parent.horizontalCenter
        y: (root.height - height * 1.115) / 2 + height * 0.115

        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: Theme.textFaint; strokeWidth: 1.5
                joinStyle: ShapePath.RoundJoin
                fillGradient: LinearGradient {
                    x1: 0; y1: 0; x2: 0; y2: box.height
                    GradientStop { position: 0; color: "#34373f" }
                    GradientStop { position: 1; color: "#1d1f25" }
                }
                PathPolyline {
                    path: root.outline.concat([root.outline[0]]).map(function (p) {
                        return Qt.point(p[0] * box.width, p[1] * box.height) })
                }
            }
        }
        Rectangle {                          // D-pad base
            x: 0.362 * box.width - width / 2; y: 0.505 * box.height - height / 2
            width: 0.19 * box.width; height: width; radius: width / 2
            color: "#17181d"
        }

        Repeater {                           // buttons the controller keeps to itself
            model: [[0.4316, 0.268, 0.047], [0.4994, 0.384, 0.05]]
            Rectangle {
                required property var modelData
                width: modelData[2] * box.width; height: width * (modelData[1] > 0.3 ? 0.55 : 1)
                x: modelData[0] * box.width - width / 2; y: modelData[1] * box.height - height / 2
                radius: height / 2; color: "#1a1b20"; border.color: "#3a3d46"; border.width: 1
            }
        }

        // ---- the two light rings
        Repeater {
            model: 24
            Shape {
                id: arc
                required property int index
                readonly property bool sel: root.lightsMode && root.selectedLights.indexOf(index) >= 0
                readonly property real r: box.width * 0.083
                readonly property var c: index < 12 ? root.spots["L3"] : root.spots["R3"]
                x: c[0] * box.width; y: c[1] * box.height
                preferredRendererType: Shape.CurveRenderer
                ShapePath {                  // selection halo, under the light
                    strokeColor: arc.sel ? "white" : "transparent"; fillColor: "transparent"
                    strokeWidth: box.width * 0.034; capStyle: ShapePath.FlatCap
                    PathAngleArc { radiusX: arc.r; radiusY: arc.r
                                   startAngle: 76 + 30 * arc.index - 1; sweepAngle: 30 }
                }
                ShapePath {
                    strokeColor: root.lights[arc.index] || "#101115"; fillColor: "transparent"
                    strokeWidth: box.width * 0.024; capStyle: ShapePath.FlatCap
                    PathAngleArc { radiusX: arc.r; radiusY: arc.r
                                   startAngle: 76 + 30 * arc.index; sweepAngle: 28 }
                }
            }
        }

        // ---- buttons
        Repeater {
            model: pad8.buttons
            Rectangle {
                id: b
                required property string modelData
                readonly property var s: root.spots[modelData]
                readonly property bool held: root.pressed.indexOf(modelData) >= 0
                readonly property bool stick: modelData === "L3" || modelData === "R3"
                readonly property bool hidden: ["PL", "PR", "L4", "R4"].indexOf(modelData) >= 0
                readonly property string out: root.outputs["key_" + modelData] || ""
                readonly property bool changed: !root.lightsMode && out !== ""
                    && out !== modelData && !(hidden && out === "None")
                readonly property var axis: modelData === "L3" ? pad8.live.left
                                          : modelData === "R3" ? pad8.live.right : [0, 0]
                width: s[2] * box.width; height: s[3] * box.width
                x: s[0] * box.width - width / 2 + axis[0] * box.width * 0.014
                y: s[1] * box.height - height / 2 + axis[1] * box.width * 0.014
                radius: height * s[4]
                visible: !(root.lightsMode && hidden)
                opacity: root.lightsMode && !stick ? 0.55 : 1
                color: held ? Theme.accent : hov.hovered && !root.lightsMode ? "#4a4e59"
                     : hidden ? "#262930" : "#0f1013"
                border.width: root.selected === modelData ? 2.5 : 1
                border.color: root.selected === modelData ? Theme.accent
                            : hidden ? "#8a8f9c" : "#4a4e59"
                Text {
                    anchors.centerIn: parent
                    text: root.glyphs[b.modelData] || b.modelData
                    color: "white"; font.family: Theme.fontFamily; font.weight: Font.DemiBold
                    font.pixelSize: Math.max(8, box.width * (b.s[2] < 0.06 ? 0.02 : 0.023))
                }
                Rectangle {                  // what a remapped button does
                    visible: b.changed
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.top: parent.bottom; anchors.topMargin: b.stick ? box.width * 0.045 : 2
                    width: tag.implicitWidth + 10; height: tag.implicitHeight + 4; radius: 5
                    color: Theme.accent; z: 5
                    Text {
                        id: tag
                        anchors.centerIn: parent
                        text: "→ " + (b.out.indexOf("0x") === 0 ? I18n.t("Special") : I18n.t(b.out))
                        color: Theme.textOnAccent; font.family: Theme.fontFamily
                        font.pixelSize: Math.max(8, box.width * 0.02)
                    }
                }
                HoverHandler { id: hov; enabled: !root.lightsMode }
                TapHandler { enabled: !root.lightsMode; onTapped: root.buttonTapped(b.modelData) }
            }
        }

        // ---- picking lights: the angle around the stick gives the index
        Repeater {
            model: root.lightsMode ? ["L3", "R3"] : []
            MouseArea {
                required property int index
                required property string modelData
                width: box.width * 0.22; height: width
                x: root.spots[modelData][0] * box.width - width / 2
                y: root.spots[modelData][1] * box.height - height / 2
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
