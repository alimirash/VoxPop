import QtQuick

Item {
    id: root
    property var theme: ({})
    property color tint: theme.card !== undefined ? theme.card : "transparent"
    property color borderTint: theme.cardBorder !== undefined ? theme.cardBorder : "transparent"
    default property alias content: card.data
    implicitHeight: 100

    Rectangle {
        id: shadow
        anchors.fill: card
        anchors.topMargin: 7
        anchors.leftMargin: 1
        anchors.rightMargin: 1
        radius: 16
        color: root.theme.cardShadow
    }

    Rectangle {
        id: card
        anchors.fill: parent
        radius: 16
        color: root.tint
        border.width: 1
        border.color: root.borderTint

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 1
            height: 1
            radius: 1
            color: root.theme.cardTopEdge
            opacity: 0.8
        }
    }
}
