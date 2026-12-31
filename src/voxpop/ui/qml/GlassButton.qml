import QtQuick

Item {
    id: root
    property var theme: ({})
    property string text: ""
    property string kind: "secondary"   // primary | secondary
    property bool hovered: mouse.containsMouse
    signal clicked()

    implicitWidth: Math.max(84, label.implicitWidth + 30)
    implicitHeight: 36
    opacity: enabled ? 1.0 : 0.45

    Rectangle {
        id: background
        anchors.fill: parent
        radius: 10
        color: {
            if (root.kind === "primary") {
                if (!root.enabled) return root.theme.neutralBadgeBg
                if (mouse.pressed) return root.theme.accentPressed
                if (mouse.containsMouse) return root.theme.accentHover
                return root.theme.accent
            }
            if (mouse.pressed) return root.theme.cardSelected
            if (mouse.containsMouse) return root.theme.cardHover
            return root.theme.card
        }
        border.width: root.kind === "primary" ? 0 : 1
        border.color: root.kind === "primary" ? root.theme.accent : root.theme.cardBorder

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 1
            height: 1
            radius: 1
            color: root.theme.cardTopEdge
            opacity: root.kind === "primary" ? 0.35 : 0.8
        }
    }

    Text {
        id: label
        anchors.centerIn: parent
        text: root.text
        color: root.kind === "primary"
            ? root.theme.textOnAccent
            : (root.enabled ? root.theme.textPrimary : root.theme.textMuted)
        font.pixelSize: 13
        font.weight: Font.DemiBold
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        enabled: root.enabled
        cursorShape: root.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: root.clicked()
    }
}
