import QtQuick
import QtQuick.Controls as QQC
import QtQuick.Dialogs
import QtQuick.Layouts
import QtQuick.Shapes
import App 1.0

// Every tab of the 8BitDo Ultimate 2. The frame (scroll area, "not connected"
// panel, output picker, staged-changes bar) is shared; `tab` chooses the cards.
// Edits only call pad8.stage(); nothing reaches the controller before Apply.
Item {
    id: page
    property string tab: "Buttons"
    property var s: null                 // last complete settings map
    readonly property int colW: Math.floor((width - 40 - 14) / 2)

    function seed() { if (pad8.settings.theme !== undefined) s = pad8.settings }
    Component.onCompleted: seed()
    Connections { target: pad8; function onSettingsChanged() { page.seed() } }

    // Live presses are read only while a page that shows them is in front.
    readonly property bool wantsLive: visible && pad8.present && Qt.application.state === Qt.ApplicationActive
                                      && ["Buttons", "Sticks", "Triggers", "Lights", "Macros"].indexOf(tab) >= 0
    onWantsLiveChanged: pad8.setLive(wantsLive)

    component Label: Text {
        color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: Theme.fontM
    }
    component Hint: Text {
        width: parent ? parent.width : 0; wrapMode: Text.WordWrap
        color: Theme.textDim; font.family: Theme.fontFamily; font.pixelSize: Theme.fontS
    }
    // `value` follows the staged settings even after the control was dragged.
    component Toggle: Item {
        id: tg
        property string key
        property string text
        width: parent.width; height: 26
        Label { anchors.verticalCenter: parent.verticalCenter; text: tg.text }
        ToggleSwitch {
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            Binding on checked { value: page.s[tg.key] }
            onToggled: function (on) { pad8.stage(tg.key, on) }
        }
    }
    // Shown in percent. An end the user did not move keeps its exact stored value.
    component Range: Column {
        id: rg
        property string key
        property string text
        property int full: 100
        property int least: 0
        property int gap: 1
        function pct(v) { return Math.round(v * 100 / full) }
        function raw(p, i) {
            var old = page.s[key][i]
            return p === pct(old) ? old : Math.round(p * full / 100)
        }
        width: parent.width; spacing: 6
        Label { text: rg.text }
        RangeSlider {
            width: parent.width
            from: rg.least; to: 100; minGap: rg.gap
            Binding on lo { value: rg.pct(page.s[rg.key][0]) }
            Binding on hi { value: rg.pct(page.s[rg.key][1]) }
            onMoved: function (lo, hi) { pad8.stage(rg.key, [rg.raw(lo, 0), rg.raw(hi, 1)]) }
        }
    }
    component Number: Column {
        id: nm
        property string key
        property string text
        property int from: 0
        property int to: 100
        width: parent.width; spacing: 6
        Item {
            width: parent.width; height: 18
            Label { text: nm.text }
            Label { anchors.right: parent.right; text: page.s[nm.key]; color: Theme.textDim }
        }
        AccentSlider {
            width: parent.width; from: nm.from; to: nm.to
            Binding on value { value: page.s[nm.key] }
            onMoved: function (v) { pad8.stage(nm.key, v) }
        }
    }
    component Choices: Flow {
        id: ch
        property string key
        property var options: []
        width: parent.width; spacing: 8
        Repeater {
            model: ch.options
            PillButton {
                required property string modelData
                label: I18n.t(modelData)
                highlight: page.s[ch.key] === modelData
                onClicked: pad8.stage(ch.key, modelData)
            }
        }
    }

    // ------------------------------------------------------------- the tabs
    // Settings on the left, the controller on the right, as in the original program.
    component Split: Item {
        id: sp
        property string title
        property int room: Math.max(300, page.height - 120)
        default property alias settings: box.content
        property alias picture: stage.data
        implicitHeight: Math.max(box.implicitHeight, view.implicitHeight)
        Card { id: box; width: Math.floor((parent.width - 14) * 0.42); title: sp.title }
        Card {
            id: view
            anchors.right: parent.right; width: parent.width - box.width - 14
            Item { id: stage; width: parent.width; height: Math.min(sp.room, width / 1.25) }
        }
    }
    Component {
        id: buttonsTab
        Item {
            function choose(name) { outputs.pick("key_" + name, I18n.t("Button") + " " + (name === "Star" ? "★" : I18n.t(name))) }
            implicitHeight: card.implicitHeight
            Card {
                id: card
                width: parent.width; title: I18n.t("Buttons")
                Pad8Map {
                    visible: pad8.hasArt
                    width: parent.width; height: Math.max(300, Math.min(width / 1.54, page.height - 205))
                    outputs: page.s
                    onButtonTapped: function (name) { choose(name) }
                }
                Pad8View {
                    visible: !pad8.hasArt
                    width: parent.width; height: Math.max(300, Math.min(width / aspect, page.height - 205))
                    outputs: page.s
                    onButtonTapped: function (name) { choose(name) }
                }
                Hint { horizontalAlignment: Text.AlignHCenter; text: I18n.t("Click a button to choose what it does.") }
            }
        }
    }
    Component {
        id: sticksTab
        Split {
            title: I18n.t("Sticks")
            Range { key: "stick_l"; full: 128; text: I18n.t("Left stick") }
            Range { key: "stick_r"; full: 128; text: I18n.t("Right stick") }
            Toggle { key: "invert_lx"; text: I18n.t("Left stick") + " · " + I18n.t("Invert X") }
            Toggle { key: "invert_ly"; text: I18n.t("Left stick") + " · " + I18n.t("Invert Y") }
            Toggle { key: "invert_rx"; text: I18n.t("Right stick") + " · " + I18n.t("Invert X") }
            Toggle { key: "invert_ry"; text: I18n.t("Right stick") + " · " + I18n.t("Invert Y") }
            Toggle { key: "swap_sticks"; text: I18n.t("Swap left and right sticks") }
            Toggle { key: "swap_dpad"; text: I18n.t("Swap D-pad and left stick") }
            picture: Pad8Photo { anchors.fill: parent; outputs: page.s }
        }
    }
    Component {
        id: triggersTab
        Split {
            title: I18n.t("Triggers")
            Range { key: "trigger_l"; full: 255; text: I18n.t("Left trigger") }
            Range { key: "trigger_r"; full: 255; text: I18n.t("Right trigger") }
            Toggle { key: "swap_triggers"; text: I18n.t("Swap left and right triggers") }
            picture: Item {
                id: tv
                anchors.fill: parent
                readonly property real w: Math.min(width - 8, (height - 8) / 0.62)     // photo width
                Pad8Photo { side: "top"; margin: 0; outputs: page.s
                            anchors.horizontalCenter: parent.horizontalCenter
                            width: tv.w; height: pad8.hasArt ? tv.w / 2.375 : parent.height
                            y: pad8.hasArt ? (parent.height - tv.w * 0.62) / 2 + tv.w * 0.2 : 0 }
                Repeater {                   // pull of each trigger, the active part in colour
                    model: pad8.hasArt ? ["trigger_l", "trigger_r"] : []
                    Shape {
                        id: arc
                        required property int index
                        required property string modelData
                        readonly property var v: page.s[modelData]
                        readonly property int dir: index === 0 ? -1 : 1
                        readonly property int start: index === 0 ? 0 : 180
                        x: (tv.width - tv.w) / 2 + tv.w * (index === 0 ? 0.17 : 0.83)
                        y: (tv.height - tv.w * 0.62) / 2 + tv.w * 0.2
                        preferredRendererType: Shape.CurveRenderer
                        ShapePath {
                            strokeColor: Theme.cardBorder; strokeWidth: 6; fillColor: "transparent"; capStyle: ShapePath.RoundCap
                            PathAngleArc { radiusX: tv.w * 0.18; radiusY: radiusX; startAngle: arc.start; sweepAngle: 90 * arc.dir }
                        }
                        ShapePath {
                            strokeColor: Theme.accent; strokeWidth: 6; fillColor: "transparent"; capStyle: ShapePath.RoundCap
                            PathAngleArc { radiusX: tv.w * 0.18; radiusY: radiusX
                                           startAngle: arc.start + 90 * arc.dir * arc.v[0] / 255
                                           sweepAngle: 90 * arc.dir * (arc.v[1] - arc.v[0]) / 255 }
                        }
                    }
                }
            }
        }
    }
    Component {
        id: vibrationTab
        Split {
            title: I18n.t("Vibration")
            Range { key: "vibration_l"; least: 1; gap: 9; text: I18n.t("Left motor") }
            Range { key: "vibration_r"; least: 1; gap: 9; text: I18n.t("Right motor") }
            picture: Item {
                id: vv
                anchors.fill: parent
                Pad8Photo { anchors.fill: parent }
                Repeater {                   // each motor glows as strong as its maximum
                    model: pad8.hasArt ? ["vibration_l", "vibration_r"] : []
                    Pad8Icon {
                        required property int index
                        required property string modelData
                        readonly property real w: Math.min(vv.width - 8, (vv.height - 8) * 1.4284)
                        name: "glow"; ink: Theme.accent; size: w * 0.3
                        opacity: 0.25 + 0.75 * page.s[modelData][1] / 100
                        x: vv.width / 2 + w * (index === 0 ? -0.4 : 0.4) - width / 2
                        y: vv.height / 2 + w * 0.2975 - height / 2
                    }
                }
            }
        }
    }
    Component {
        id: motionTab
        Row {
            id: mt
            spacing: 14
            readonly property int w: Math.floor((width - 28) / 3)
            readonly property bool on: page.s.motion_output !== pad8.motionOutputs[0]
            Card {
                width: mt.w; title: I18n.t("Motion moves the")
                Choices { key: "motion_output"; options: pad8.motionOutputs }
            }
            Card {
                visible: mt.on; width: mt.w; title: I18n.t("Activation")
                Choices { key: "motion_trigger"; options: pad8.motionTriggers }
                Label { text: I18n.t("Activation button") }
                Pad8Key {
                    name: page.s.motion_button
                    onClicked: outputs.pick("motion_button", I18n.t("Activation button"))
                }
            }
            Card {
                visible: mt.on; width: mt.w; title: I18n.t("Settings")
                Number { key: "motion_sensitivity"; from: 1; to: 10; text: I18n.t("Sensitivity") }
                Number { key: "motion_compensation"; text: I18n.t("Deadzone compensation") }
            }
        }
    }
    Component { id: lightsTab; Pad8Lights { s: page.s; room: page.height } }
    Component { id: macrosTab; Pad8Macros { s: page.s } }
    Component {
        id: profileTab
        Row {
            spacing: 14
            Column {
            spacing: 14
            Card {
                width: page.colW; title: I18n.t("Profile")
                Label { text: I18n.t("Name") }
                Rectangle {
                    width: parent.width; height: 34; radius: 6
                    color: Theme.button; border.width: 1
                    border.color: nameIn.activeFocus ? Theme.accent : Theme.cardBorder
                    TextInput {
                        id: nameIn
                        anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                        verticalAlignment: TextInput.AlignVCenter; maximumLength: 16
                        color: Theme.text; selectionColor: Theme.accent; selectByMouse: true
                        font.family: Theme.fontFamily; font.pixelSize: Theme.fontM
                        Binding on text { when: !nameIn.activeFocus; value: page.s.name }
                        onEditingFinished: pad8.stage("name", text.trim())
                    }
                }
                Label { text: I18n.t("Copy settings from") }
                Flow {
                    width: parent.width; spacing: 8
                    Repeater {
                        model: pad8.profiles
                        PillButton {
                            required property var modelData
                            visible: modelData.exists && modelData.index !== pad8.selectedProfile
                            label: modelData.label; onClicked: pad8.copyFrom(modelData.index)
                        }
                    }
                }
                PillButton { label: "↺ " + I18n.t("Default settings"); onClicked: pad8.stageDefaults() }
                Hint { text: I18n.t("Copying and defaults keep the name and the macros. Nothing is saved before Apply.") }
            }
            Card {
                width: page.colW; title: I18n.t("8BitDo pictures")
                Hint {
                    text: pad8.hasArt ? I18n.t("Photos and icons come from your copy of 8BitDo Ultimate Software V2.")
                                      : I18n.t("Deadband can use the photos and icons of your own copy of 8BitDo Ultimate Software V2. Choose its .exe file; nothing leaves this computer.")
                }
                PillButton { label: pad8.hasArt ? I18n.t("Load again…") : I18n.t("Choose the program…")
                             highlight: !pad8.hasArt; onClicked: programDialog.open() }
            }
            }
            Card {
                width: page.colW; title: I18n.t("Backups")
                Hint { text: I18n.t("One is saved before every change. Restoring brings back all three profiles.") }
                PillButton { label: I18n.t("Back up now"); onClicked: pad8.backUp() }
                Repeater {
                    model: pad8.backups.slice(0, 8)
                    Item {
                        id: bk
                        required property var modelData
                        width: parent.width; height: 36
                        Label { y: 1; text: bk.modelData.label }
                        Label { y: 19; text: bk.modelData.profiles; color: Theme.textDim; font.pixelSize: Theme.fontS }
                        ConfirmButton {
                            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                            label: I18n.t("Restore"); confirmLabel: I18n.t("Restore?")
                            enabled: pad8.pendingCount === 0
                            onConfirmed: pad8.restore(bk.modelData.file)
                        }
                    }
                }
            }
        }
    }

    FitScroll {
        anchors.fill: parent
        anchors.margins: 20
        anchors.bottomMargin: pbar.height + 30     // reserve bar space always (no reflow)
        visible: pad8.present && page.s !== null
        enabled: !pad8.busy
        content: loader
        Loader {
            id: loader
            width: page.width - 40
            active: pad8.present && page.s !== null
            sourceComponent: page.tab === "Buttons" ? buttonsTab : page.tab === "Sticks" ? sticksTab
                             : page.tab === "Triggers" ? triggersTab : page.tab === "Vibration" ? vibrationTab
                             : page.tab === "Motion" ? motionTab : page.tab === "Lights" ? lightsTab
                             : page.tab === "Macros" ? macrosTab : profileTab
        }
    }

    FileDialog {
        id: programDialog
        title: "8BitDo Ultimate Software V2"
        nameFilters: ["8BitDo Ultimate Software (*.exe)"]
        onAccepted: pad8.importArt(selectedFile.toString())
    }

    // --------------------------------------------------------- output picker
    QQC.Popup {
        id: outputs
        property string key
        property string title
        function pick(k, t) { key = k; title = t; open() }
        parent: QQC.Overlay.overlay
        anchors.centerIn: parent
        width: 420; padding: 18; modal: true
        background: Rectangle {
            color: Theme.card; radius: Theme.radius
            border.color: Theme.cardBorder; border.width: 1
        }
        contentItem: Column {
            spacing: 12
            Label { text: outputs.title; font.weight: Font.DemiBold; font.pixelSize: Theme.fontL }
            Flow {
                width: parent.width; spacing: 8
                Repeater {
                    model: pad8.targets
                    Pad8Key {
                        required property string modelData
                        name: modelData
                        highlight: page.s !== null && page.s[outputs.key] === modelData
                        onClicked: { pad8.stage(outputs.key, modelData); outputs.close() }
                    }
                }
            }
            PillButton {
                visible: outputs.key.indexOf("key_") === 0
                label: "↺ " + I18n.t("Default")
                onClicked: {
                    var name = outputs.key.slice(4)
                    pad8.stage(outputs.key, ["PR", "PL", "L4", "R4"].indexOf(name) >= 0 ? "None" : name)
                    outputs.close()
                }
            }
        }
    }

    // --------------------------------------------------------- not available
    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 60, 460)
        visible: !pad8.present
        spacing: 14
        Text {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
            font.family: Theme.fontFamily; font.pixelSize: Theme.fontL; color: Theme.text
            text: pad8.permission === "no-access"
                    ? I18n.t("Your 8BitDo controller is connected, but Deadband can't access it yet.")
                : pad8.permission === "no-link"
                    ? I18n.t("The receiver is connected. Switch the controller on to configure it.")
                : pad8.permission === "error"
                    ? I18n.t("The controller's settings could not be read.")
                    : I18n.t("Reading the controller…")
        }
        Card {
            visible: pad8.permission === "no-access"
            title: I18n.t("Grant access (one-time)")
            Layout.fillWidth: true
            Text {
                width: parent.width; wrapMode: Text.WrapAnywhere
                color: Theme.textDim; font.family: "monospace"; font.pixelSize: Theme.fontS
                text: "sudo cp packaging/udev/70-deadband-8bitdo.rules /etc/udev/rules.d/\n"
                    + "sudo udevadm control --reload && sudo udevadm trigger"
            }
        }
        PillButton {
            Layout.alignment: Qt.AlignHCenter
            label: I18n.t("Retry"); enabled: !pad8.busy; onClicked: pad8.refresh()
        }
    }

    // ---------------------------------------------------------- staged changes
    Rectangle {
        id: pbar
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 20 }
        visible: pad8.present && pad8.pendingCount > 0
        height: 52; radius: Theme.radius
        color: Theme.card; border.color: Theme.accent; border.width: 1
        Label {
            anchors.left: parent.left; anchors.leftMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            text: I18n.t("Staged changes: ") + pad8.pendingCount
        }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter; spacing: 8
            PillButton { label: I18n.t("Discard"); enabled: !pad8.busy; onClicked: pad8.discard() }
            PillButton {
                label: pad8.busy ? I18n.t("Applying…") : I18n.t("Apply")
                highlight: !pad8.busy; enabled: !pad8.busy
                onClicked: pad8.apply()
            }
        }
    }
}
