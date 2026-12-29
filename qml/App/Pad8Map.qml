import QtQuick
import App 1.0

// The Buttons screen, laid out like the original program: the controller in the middle,
// a column of buttons on each side joined to it by lines, Front/Back below. Each button
// shows what it does now; a remapped one and its line take the accent colour.
// Coordinates are the original's (its 1080-wide page), moved so that x0,y0 is 0,0.
Item {
    id: map
    property var outputs: ({})
    property string side: "front"
    signal buttonTapped(string name)

    readonly property real x0: 197
    readonly property real y0: 36
    readonly property real k: Math.min(width / 686, height / 446, 1.6)      // scale
    // button: points of its line, from the controller to the column
    readonly property var lines: side === "front" ? {
        "View": [480, 115, 470, 105, 250, 105], "L3": [405, 155, 355, 155, 250, 155],
        "Up": [476, 205, 385, 205, 250, 205], "Left": [445, 238, 428, 255, 250, 255],
        "Right": [500, 238, 476, 238, 409, 305, 250, 305], "Down": [476, 265, 386, 355, 250, 355],
        "Menu": [605, 115, 615, 105, 830, 105], "Y": [688, 127, 715, 127, 743, 155, 830, 155],
        "B": [725, 165, 765, 205, 830, 205], "X": [655, 165, 675, 165, 765, 255, 830, 255],
        "A": [688, 195, 798, 305, 830, 305], "R3": [608, 245, 718, 355, 830, 355]
    } : {
        "RB": [380, 75, 250, 75], "RT": [380, 105, 360, 125, 250, 125],
        "R4": [440, 85, 350, 175, 250, 175], "PR": [420, 225, 250, 225],
        "LB": [695, 75, 830, 75], "LT": [695, 105, 715, 125, 830, 125],
        "L4": [635, 85, 725, 175, 830, 175], "PL": [660, 225, 830, 225]
    }
    function changed(n) {
        var out = outputs["key_" + n] || ""
        return out !== "" && out !== n && !(out === "None" && ["PL", "PR", "L4", "R4"].indexOf(n) >= 0)
    }
    function busy(names) {
        return names.some(function (n) { return map.changed(n) || pad8.live.pressed.indexOf(n) >= 0 })
    }

    Item {
        id: stage
        width: 686 * map.k; height: 446 * map.k
        anchors.centerIn: parent

        Pad8Photo {
            x: (290 - map.x0) * map.k; y: (58.5 - map.y0) * map.k
            width: 501 * map.k; height: 351 * map.k; margin: 0
            side: map.side; outputs: map.outputs; interactive: true
            tagged: ["Star", "Home"]                 // these two have no column entry
            onButtonTapped: function (name) { map.buttonTapped(name) }
        }

        Canvas {
            id: wires
            anchors.fill: parent
            property var inputs: [map.lines, map.outputs, map.k, pad8.live.pressed, Theme.accent, Theme.textDim, hot]
            property string hot: ""
            onInputsChanged: requestPaint()
            onPaint: {
                var c = getContext("2d")
                c.reset()
                Object.keys(map.lines).forEach(function (n) {
                    var on = map.changed(n) || pad8.live.pressed.indexOf(n) >= 0 || wires.hot === n
                    var p = map.lines[n], x = function (i) { return (p[i] - map.x0) * map.k },
                        y = function (i) { return (p[i + 1] - map.y0) * map.k }
                    c.strokeStyle = on ? Theme.accent : Theme.textDim
                    c.fillStyle = c.strokeStyle
                    c.lineWidth = on ? 2.5 : 1.5
                    c.beginPath(); c.moveTo(x(0), y(0))
                    for (var i = 2; i < p.length; i += 2) c.lineTo(x(i), y(i))
                    c.stroke()
                    c.beginPath(); c.arc(x(0), y(0), 3.5, 0, 2 * Math.PI); c.fill()
                })
            }
        }

        Repeater {
            model: Object.keys(map.lines)
            Rectangle {
                id: key
                required property string modelData
                readonly property var p: map.lines[modelData]
                readonly property bool leftSide: p[p.length - 2] < 540
                readonly property bool on: map.changed(modelData)
                readonly property bool held: pad8.live.pressed.indexOf(modelData) >= 0
                readonly property string out: map.outputs["key_" + modelData] || ""
                readonly property bool icon: out !== "" && out !== "None" && out !== "Star" && out.indexOf("0x") !== 0
                readonly property color ink: held ? Theme.textOnAccent : on ? Theme.accent : Theme.text
                width: 46 * map.k; height: 42 * map.k; radius: 8
                x: (leftSide ? 250 - 46 - map.x0 : 830 - map.x0) * map.k
                y: (p[p.length - 1] - map.y0) * map.k - height / 2
                color: held ? Theme.accent : hov.hovered ? Theme.buttonHover : Theme.button
                border.width: on ? 2 : 1; border.color: on || hov.hovered ? Theme.accent : Theme.cardBorder
                Pad8Icon { anchors.centerIn: parent; visible: key.icon; size: 32 * map.k
                           name: key.icon ? "key_" + key.out : "key_A"; ink: key.ink }
                Text {
                    anchors.centerIn: parent; visible: !key.icon
                    width: parent.width - 4; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                    text: key.out === "Star" ? "★" : key.out === "None" ? "—" : I18n.t("Special")
                    color: key.out === "None" && !key.on ? Theme.textDim : key.ink
                    font.family: Theme.fontFamily; font.pixelSize: Theme.fontS
                }
                HoverHandler { id: hov; onHoveredChanged: wires.hot = hovered ? key.modelData : "" }
                TapHandler { onTapped: map.buttonTapped(key.modelData) }
            }
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom
            spacing: 24
            PillButton {
                label: I18n.t("Front"); highlight: map.side === "front"
                statusDot: map.side !== "front" && map.busy(["View", "L3", "Up", "Left", "Right", "Down", "Menu", "Y", "B", "X", "A", "R3", "Star", "Home"]) ? Theme.accent : "transparent"
                onClicked: map.side = "front"
            }
            PillButton {
                label: I18n.t("Back"); highlight: map.side === "back"
                statusDot: map.side !== "back" && map.busy(["RB", "RT", "R4", "PR", "LB", "LT", "L4", "PL"]) ? Theme.accent : "transparent"
                onClicked: map.side = "back"
            }
        }
    }
}
