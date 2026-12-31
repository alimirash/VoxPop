import QtQuick

Item {
    id: root
    property var theme: ({})
    property color tint: theme.card !== undefined ? theme.card : "transparent"
    property color borderTint: theme.cardBorder !== undefined ? theme.cardBorder : "transparent"
    default property alias content: card.data
    implicitHeight: 100

    Rectangle {
        id: card
        anchors.fill: parent
        radius: 14
        color: root.tint
        border.width: 1
        border.color: root.borderTint
    }
}
