import QtQuick
import App 1.0

// Macros tab: four slots per profile. `draft` is the macro being edited; every
// valid change is staged at once, so the shared Apply bar saves it. A macro needs a
// trigger button and at least one step before it can be staged.
Item {
    id: tab
    property var s
    property int slot: 0
    property var draft: blank()
    property int step: -1                    // selected step
    property bool recording: false
    property double since: 0
    property bool own: false                 // ignore the settings echo of our own edit
    readonly property bool ready: draft.button !== "" && draft.steps.length > 0
    implicitHeight: Math.max(slots.implicitHeight, editor.implicitHeight)

    function blank() { return { name: "", button: "", repeats: 1, pause: 0, steps: [] } }
    function clone(o) { return JSON.parse(JSON.stringify(o)) }
    function load() {
        var m = s["macro_" + slot]
        draft = m && m.steps ? clone(m) : blank()
        step = Math.min(step, draft.steps.length - 1)
    }
    function change(fn) {
        var d = clone(draft); fn(d); draft = d
        if (d.button !== "" && d.steps.length > 0) {
            own = true; pad8.stage("macro_" + slot, d); own = false
        }
    }
    function setStep(fn) { if (step >= 0) change(function (d) { fn(d.steps[tab.step]) }) }
    function addStep(st) {
        if (draft.steps.length >= 200) { recording = false; return }
        change(function (d) { d.steps.push(st) }); step = draft.steps.length - 1
    }
    onSlotChanged: { recording = false; step = -1; load() }
    onSChanged: if (!own && !recording) load()
    onVisibleChanged: if (!visible) recording = false
    Component.onCompleted: load()

    // ---- recording: each change on the controller closes the step before it
    property var heldKeys: []
    property string heldL: ""
    property string heldR: ""
    function dir(a) {
        return (a[1] < -0.5 ? "N" : a[1] > 0.5 ? "S" : "") + (a[0] < -0.5 ? "W" : a[0] > 0.5 ? "E" : "")
    }
    function startRecording() {
        draft = Object.assign(clone(draft), { steps: [] }); step = -1
        heldKeys = []; heldL = ""; heldR = ""; since = 0; recording = true
    }
    function capture() {
        var keys = pad8.live.pressed.filter(function (k) { return pad8.macroKeys.indexOf(k) >= 0 })
        var l = dir(pad8.live.left), r = dir(pad8.live.right)
        if (keys.join() === heldKeys.join() && l === heldL && r === heldR) return
        var now = Date.now()
        if (since > 0)
            addStep({ ms: Math.max(1, Math.min(65535, now - since)), keys: heldKeys, ls: heldL, rs: heldR })
        since = now; heldKeys = keys; heldL = l; heldR = r
    }
    Connections { target: pad8; enabled: tab.recording; function onLiveChanged() { tab.capture() } }

    readonly property var arrows: ({ "": "•", "N": "↑", "S": "↓", "W": "←", "E": "→",
                                     "NW": "↖", "NE": "↗", "SW": "↙", "SE": "↘" })
    function describe(st, icons) {          // `icons`: the keys are shown as pictures
        var out = icons ? [] : st.keys.slice()
        if (st.ls) out.push("LS " + (arrows[st.ls] || st.ls))
        if (st.rs) out.push("RS " + (arrows[st.rs] || st.rs))
        return out.length || (icons && st.keys.length) ? out.join(" + ") : I18n.t("Nothing pressed")
    }

    component Label: Text {
        color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: Theme.fontM
    }
    component Field: Rectangle {
        id: f
        property string value
        property int maximum: 16
        property bool number: false
        signal edited(string text)
        width: 90; height: 30; radius: 6
        color: Theme.button; border.width: 1
        border.color: input.activeFocus ? Theme.accent : Theme.cardBorder
        TextInput {
            id: input
            anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
            verticalAlignment: TextInput.AlignVCenter; clip: true; selectByMouse: true
            color: Theme.text; selectionColor: Theme.accent
            font.family: Theme.fontFamily; font.pixelSize: Theme.fontM
            maximumLength: f.maximum
            validator: f.number ? digits : null
            Binding on text { when: !input.activeFocus; value: f.value }
            onEditingFinished: if (text !== f.value && text !== "") f.edited(text)
        }
        IntValidator { id: digits; bottom: 0; top: 65535 }
    }
    component DirPad: Row {
        id: dp
        property string value
        signal chosen(string dir)
        spacing: 3
        Repeater {
            model: ["", "N", "NE", "E", "SE", "S", "SW", "W", "NW"]
            PillButton {
                required property string modelData
                label: tab.arrows[modelData]
                highlight: dp.value === modelData
                onClicked: dp.chosen(modelData)
            }
        }
    }

    Card {
        id: slots
        width: 250; title: I18n.t("Macros")
        Repeater {
            model: 4
            Rectangle {
                id: row
                required property int index
                readonly property var m: tab.s["macro_" + index]
                readonly property bool used: m !== undefined && m.steps !== undefined
                width: slots.width - 2 * Theme.pad; height: 46; radius: 8
                color: tab.slot === index ? Theme.accent : rowHov.hovered ? Theme.cardHover : Theme.button
                Label {
                    x: 12; y: 6; font.weight: Font.DemiBold
                    color: tab.slot === row.index ? Theme.textOnAccent : Theme.text
                    text: row.used && row.m.name ? row.m.name : "Macro " + (row.index + 1)
                }
                Label {
                    x: 12; y: 25; font.pixelSize: Theme.fontS
                    color: tab.slot === row.index ? Theme.textOnAccent : Theme.textDim
                    text: row.used ? row.m.button + " · " + row.m.steps.length + " " + I18n.t("steps")
                                   : I18n.t("Empty")
                }
                HoverHandler { id: rowHov }
                TapHandler { onTapped: tab.slot = row.index }
            }
        }
        ConfirmButton {
            visible: tab.s["macro_" + tab.slot] !== undefined && tab.s["macro_" + tab.slot].steps !== undefined
            label: I18n.t("Delete macro"); confirmLabel: I18n.t("Delete?")
            onConfirmed: pad8.stage("macro_" + tab.slot, {})
        }
    }

    Card {
        id: editor
        anchors.left: slots.right; anchors.leftMargin: 14; anchors.right: parent.right
        title: I18n.t("Macro") + " " + (tab.slot + 1)
        Flow {
            width: parent.width; spacing: 10
            Label { height: 30; verticalAlignment: Text.AlignVCenter; text: I18n.t("Name") }
            Field { width: 170; value: tab.draft.name
                    onEdited: function (t) { tab.change(function (d) { d.name = t }) } }
            Label { height: 30; verticalAlignment: Text.AlignVCenter; text: I18n.t("Repeat") }
            PillButton { label: I18n.t("Once"); highlight: tab.draft.repeats === 1
                         onClicked: tab.change(function (d) { d.repeats = 1; d.pause = 0 }) }
            PillButton { label: I18n.t("Continuously"); highlight: tab.draft.repeats === 0
                         onClicked: tab.change(function (d) { d.repeats = 0 }) }
            Field { number: true; maximum: 5; width: 64; value: tab.draft.repeats
                    onEdited: function (t) { tab.change(function (d) { d.repeats = Number(t) }) } }
            Label { height: 30; verticalAlignment: Text.AlignVCenter; visible: tab.draft.repeats !== 1
                    text: I18n.t("Pause (ms)") }
            Field { number: true; maximum: 5; width: 72; visible: tab.draft.repeats !== 1; value: tab.draft.pause
                    onEdited: function (t) { tab.change(function (d) { d.pause = Number(t) }) } }
        }
        Label { text: I18n.t("Started by") ; color: tab.draft.button ? Theme.text : Theme.warn }
        Flow {
            width: parent.width; spacing: 5
            Repeater {
                model: pad8.macroButtons
                Pad8Key {
                    required property string modelData
                    name: modelData; highlight: tab.draft.button === modelData
                    onClicked: tab.change(function (d) { d.button = modelData })
                }
            }
        }
        Row {
            spacing: 8
            PillButton {
                label: tab.recording ? "■ " + I18n.t("Stop") : "● " + I18n.t("Record from the controller")
                highlight: tab.recording
                onClicked: { if (tab.recording) { tab.recording = false } else tab.startRecording() }
            }
            PillButton { label: "+ " + I18n.t("Step"); enabled: !tab.recording && tab.draft.steps.length < 200
                         onClicked: tab.addStep({ ms: 50, keys: [], ls: "", rs: "" }) }
            PillButton { label: "✕ " + I18n.t("Remove step"); enabled: !tab.recording && tab.step >= 0
                         onClicked: { var i = tab.step; tab.change(function (d) { d.steps.splice(i, 1) })
                                      tab.step = Math.min(i, tab.draft.steps.length - 1) } }
        }
        Label {
            visible: tab.draft.steps.length === 0
            color: Theme.textDim; font.pixelSize: Theme.fontS
            text: tab.recording ? I18n.t("Press the buttons on the controller…")
                                : I18n.t("Record or add steps. Each step holds its buttons for the time shown.")
        }
        ListView {
            id: list
            width: parent.width; height: Math.min(190, contentHeight); clip: true; spacing: 3
            model: tab.draft.steps
            onCountChanged: if (tab.recording) positionViewAtEnd()
            delegate: Rectangle {
                id: line
                required property int index
                required property var modelData
                width: list.width; height: 28; radius: 6
                color: tab.step === index ? Theme.cardHover : Theme.button
                border.width: tab.step === index ? 1 : 0; border.color: Theme.accent
                Label { x: 10; anchors.verticalCenter: parent.verticalCenter; color: Theme.textDim
                        text: line.index + 1 }
                Row {
                    x: 44; spacing: 6; anchors.verticalCenter: parent.verticalCenter
                    Repeater {
                        model: pad8.hasArt ? line.modelData.keys : []
                        Pad8Icon { required property string modelData; name: "key_" + modelData; size: 24 }
                    }
                    Label { anchors.verticalCenter: parent.verticalCenter
                            text: tab.describe(line.modelData, pad8.hasArt) }
                }
                Label { anchors.right: parent.right; anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter; color: Theme.textDim
                        text: line.modelData.ms + " ms" }
                TapHandler { onTapped: tab.step = line.index }
            }
        }
        Column {
            width: parent.width; spacing: 8
            visible: !tab.recording && tab.step >= 0 && tab.step < tab.draft.steps.length
            readonly property var st: visible ? tab.draft.steps[tab.step] : ({ ms: 0, keys: [], ls: "", rs: "" })
            id: detail
            Flow {
                width: parent.width; spacing: 5
                Repeater {
                    model: pad8.macroKeys
                    Pad8Key {
                        required property string modelData
                        name: modelData; highlight: detail.st.keys.indexOf(modelData) >= 0
                        onClicked: tab.setStep(function (st) {
                            var i = st.keys.indexOf(modelData)
                            if (i >= 0) st.keys.splice(i, 1); else st.keys.push(modelData)
                        })
                    }
                }
            }
            Flow {
                width: parent.width; spacing: 10
                Label { height: 30; verticalAlignment: Text.AlignVCenter; text: "LS" }
                DirPad { value: detail.st.ls; onChosen: function (d) { tab.setStep(function (st) { st.ls = d }) } }
                Label { height: 30; verticalAlignment: Text.AlignVCenter; text: "RS" }
                DirPad { value: detail.st.rs; onChosen: function (d) { tab.setStep(function (st) { st.rs = d }) } }
                Label { height: 30; verticalAlignment: Text.AlignVCenter; text: I18n.t("Duration (ms)") }
                Field { number: true; maximum: 5; width: 72; value: detail.st.ms
                        onEdited: function (t) { tab.setStep(function (st) { st.ms = Number(t) }) } }
            }
        }
    }
}
