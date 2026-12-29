import QtQuick
import App 1.0

// Lights tab: the effect, and the colours of the chosen effect. In Custom each of
// the 24 lights has its own colour, picked on the drawing.
Item {
    id: tab
    property var s
    property real room: 800                  // height of the page, limits the drawing
    property var picked: []                  // selected lights
    property bool mirror: true               // edit the same light of both rings
    property string part: "color"            // color | bg, for the two-colour effects
    readonly property bool custom: s.theme === "Custom"
    readonly property bool twoColours: s.theme === "Dynamic" || s.theme === "Hot wheel"
    readonly property string prefix: s.theme === "Dynamic" ? "dynamic_" : "hotwheel_"
    readonly property var presets: ["#ff0000", "#ff7a00", "#ffd000", "#3cff00", "#00ffc8",
                                    "#0080ff", "#4b00ff", "#c800ff", "#ff0080", "#ffffff", "#000000"]
    implicitHeight: Math.max(left.implicitHeight, right.implicitHeight)

    function range(a, b) { var r = []; for (var i = a; i < b; ++i) r.push(i); return r }
    function current() {
        if (custom) return picked.length ? s["light_" + picked[0]] : "#ffffff"
        return s[prefix + part]
    }
    function paint(c) {
        if (custom) { if (picked.length) pad8.stageLights(picked, c.toString()) }
        else if (twoColours) pad8.stage(prefix + part, c.toString())
    }
    function syncPicker() { picker.setColor(current()) }
    function tap(i, additive) {
        var twin = (i + 12) % 24
        var next = additive ? picked.slice() : []
        var had = picked.indexOf(i) >= 0
        next = next.filter(function (n) { return n !== i && !(tab.mirror && n === twin) })
        if (!additive || !had) next = next.concat(mirror ? [i, twin] : [i])
        picked = next
    }
    onPickedChanged: syncPicker()
    onPartChanged: syncPicker()
    onPrefixChanged: syncPicker()
    Component.onCompleted: { picked = range(0, 24); syncPicker() }

    // what the drawing shows: an approximation for the animated effects
    property int phase: 0
    Timer { interval: Math.max(30, 260 - 15 * tab.s.hotwheel_speed); repeat: true
            running: tab.visible && tab.s.theme === "Hot wheel"
            onTriggered: tab.phase = (tab.phase + 1) % 12 }
    function towards(i) {                    // Dynamic: lights nearest to where the stick points
        var a = i < 12 ? pad8.live.left : pad8.live.right
        if (Math.abs(a[0]) + Math.abs(a[1]) < 0.3) return false
        var d = Math.abs(((Math.atan2(a[1], a[0]) * 180 / Math.PI - (90 + 30 * i)) % 360 + 540) % 360 - 180)
        return d <= 45
    }
    readonly property var shown: range(0, 24).map(function (i) {
        if (tab.custom) return tab.s["light_" + i]
        if (tab.s.theme === "Dynamic") return tab.towards(i) ? tab.s.dynamic_color : tab.s.dynamic_bg
        if (tab.s.theme === "Hot wheel")
            return (i + 12 - tab.phase) % 12 < 4 ? tab.s.hotwheel_color : tab.s.hotwheel_bg
        return "#101115"
    })

    component Label: Text {
        color: Theme.textDim; font.family: Theme.fontFamily; font.pixelSize: Theme.fontS
    }

    Card {
        id: left
        anchors.right: parent.right
        width: Math.floor((parent.width - 14) * 0.6)
        Pad8Photo {
            width: parent.width; height: Math.min(430, width / 1.28, Math.max(220, tab.room - 170))
            lightsMode: true
            lights: tab.shown
            selectedLights: tab.custom ? tab.picked : []
            onLightTapped: function (i, additive) { if (tab.custom) tab.tap(i, additive) }
        }
        Label {
            width: parent.width; wrapMode: Text.WordWrap
            text: tab.custom ? I18n.t("Click a light to select it; Ctrl+click adds more.")
                             : I18n.t("The effect applies to the whole controller; colours belong to each profile.")
        }
    }
    Card {
        id: right
        width: parent.width - left.width - 14
        title: I18n.t("Lights")
        Flow {
            width: parent.width; spacing: 8
            Repeater {
                model: pad8.themes
                PillButton {
                    required property string modelData
                    label: I18n.t(modelData)
                    highlight: tab.s.theme === modelData
                    onClicked: pad8.stage("theme", modelData)
                }
            }
        }
        Label { visible: !tab.custom && !tab.twoColours; text: I18n.t("Choose an effect to edit its colours.") }
        Flow {
            visible: tab.custom
            width: parent.width; spacing: 8
            PillButton { label: I18n.t("All"); onClicked: tab.picked = tab.range(0, 24) }
            PillButton { label: I18n.t("Left ring"); onClicked: { tab.mirror = false; tab.picked = tab.range(0, 12) } }
            PillButton { label: I18n.t("Right ring"); onClicked: { tab.mirror = false; tab.picked = tab.range(12, 24) } }
        }
        Item {
            visible: tab.custom
            width: parent.width; height: 26
            Label { anchors.verticalCenter: parent.verticalCenter; color: Theme.text
                    text: I18n.t("Same colours on both rings") }
            ToggleSwitch {
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                Binding on checked { value: tab.mirror }
                onToggled: function (on) { tab.mirror = on }
            }
        }
        Row {
            visible: tab.twoColours
            spacing: 8
            PillButton { label: I18n.t("Colour"); highlight: tab.part === "color"; onClicked: tab.part = "color" }
            PillButton { label: I18n.t("Background"); highlight: tab.part === "bg"; onClicked: tab.part = "bg" }
        }
        ColorPicker {
            id: picker
            visible: tab.custom || tab.twoColours
            enabled: !tab.custom || tab.picked.length > 0
            width: parent.width
            fieldRatio: tab.room < 640 ? 0.42 : 0.62
            onEdited: function (c) { tab.paint(c) }
        }
        Flow {
            visible: tab.custom || tab.twoColours
            width: parent.width; spacing: 6
            Repeater {
                model: tab.presets
                Rectangle {
                    required property string modelData
                    width: 24; height: 24; radius: 6; color: modelData
                    border.color: Theme.cardBorder; border.width: 1
                    TapHandler { onTapped: { tab.paint(modelData); picker.setColor(modelData) } }
                }
            }
        }
        Item {
            visible: tab.s.theme === "Hot wheel"
            width: parent.width; height: 44
            Label { text: I18n.t("Speed"); color: Theme.text }
            Label { anchors.right: parent.right; text: tab.s.hotwheel_speed }
            AccentSlider {
                y: 22; width: parent.width; from: 1; to: 15
                Binding on value { value: tab.s.hotwheel_speed }
                onMoved: function (v) { pad8.stage("hotwheel_speed", v) }
            }
        }
    }
}
