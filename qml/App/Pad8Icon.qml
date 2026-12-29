import QtQuick

// One icon of the original program, repainted in `ink`. Empty without its pictures.
Image {
    property string name
    property color ink: Theme.text
    property int size: 24
    height: size; width: implicitHeight > 0 ? size * implicitWidth / implicitHeight : 0
    source: pad8.hasArt ? "image://pad8/icon/" + name + "/" + ink.toString().slice(-6) : ""
    fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true
}
