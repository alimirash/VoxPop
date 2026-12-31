import QtQuick
import QtQuick.Controls

TextField {
    id: root
    property var theme: ({})
    implicitHeight: 38
    implicitWidth: 220
    color: theme.fieldText
    placeholderTextColor: theme.placeholder
    selectionColor: theme.accent
    selectedTextColor: theme.textOnAccent
    font.pixelSize: 14
    leftPadding: 12
    rightPadding: 12
    topPadding: 0
    bottomPadding: 0
    verticalAlignment: TextInput.AlignVCenter
    selectByMouse: true
    focusPolicy: Qt.StrongFocus
    Accessible.role: Accessible.EditableText

    background: Rectangle {
        radius: 10
        color: root.theme.field
        border.width: root.activeFocus ? 2 : 1
        border.color: root.activeFocus ? root.theme.fieldFocus : root.theme.fieldBorder
    }
}
