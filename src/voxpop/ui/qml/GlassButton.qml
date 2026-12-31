import QtQuick
import QtQuick.Controls

Button {
    id: root
    property var theme: ({})
    property string kind: "secondary"   // primary | secondary
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    padding: 0
    implicitWidth: Math.max(84, label.implicitWidth + 30)
    implicitHeight: 36
    opacity: enabled ? 1.0 : 0.45
    Accessible.role: Accessible.Button
    Accessible.name: root.text

    background: Rectangle {
        id: background
        radius: 10
        color: {
            if (root.kind === "primary") {
                if (!root.enabled) return root.theme.neutralBadgeBg
                if (root.pressed) return root.theme.accentPressed
                if (root.hovered) return root.theme.accentHover
                return root.theme.accent
            }
            if (root.pressed) return root.theme.cardSelected
            if (root.hovered) return root.theme.cardHover
            return root.theme.card
        }
        border.width: root.kind === "primary" ? 0 : 1
        border.color: root.kind === "primary" ? root.theme.accent : root.theme.cardBorder
    }

    contentItem: Text {
        id: label
        text: root.text
        color: root.kind === "primary"
            ? root.theme.textOnAccent
            : (root.enabled ? root.theme.textPrimary : root.theme.textMuted)
        font.pixelSize: 13
        font.weight: Font.DemiBold
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    // Visible keyboard focus ring, drawn outside the button body.
    Rectangle {
        anchors.fill: parent
        anchors.margins: -3
        radius: 13
        color: "transparent"
        border.width: 2
        border.color: root.theme.accent
        visible: root.activeFocus
        z: 10
    }
}
