import QtQuick
import QtQuick.Window

Window {
    id: root
    width: 470
    height: 104
    visible: false
    title: "VoxPop Overlay"
    color: "transparent"
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput

    property var t: overlayState.theme
    property string state: overlayState.state
    property real level: overlayState.level
    property bool isRecording: state === "recording" || state === "preparing"
    property bool isError: state === "error"
    property bool isBusy: state === "processing" || state === "finishing" || state === "pasting"
    property bool isSuccess: state === "success"
    property string headline: {
        if (state === "recording") return "Listening…"
        if (state === "preparing") return "Starting…"
        if (state === "finishing" || state === "processing") return "Transcribing…"
        if (state === "pasting") return "Pasting…"
        if (state === "success") return "Done"
        if (state === "error") return "Something went wrong"
        return "VoxPop"
    }
    property string detail: {
        if (overlayState.message !== "") return overlayState.message
        if (state === "recording") return overlayState.languageLabel + " · TinyASR on this device"
        if (state === "success") return "Text inserted"
        if (state === "error") return "Press the shortcut to try again"
        return overlayState.languageLabel + " · local"
    }

    Rectangle {
        anchors.fill: parent
        anchors.leftMargin: 14
        anchors.rightMargin: 14
        anchors.topMargin: 20
        anchors.bottomMargin: 8
        radius: 30
        color: root.t.shadow
    }

    Rectangle {
        id: capsule
        anchors.fill: parent
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        anchors.topMargin: 10
        anchors.bottomMargin: 16
        radius: 28
        color: root.t.overlayBg
        border.width: 1
        border.color: root.t.overlayBorder

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 1
            height: 1
            radius: 1
            color: root.t.overlayTopEdge
            opacity: 0.85
        }
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 1
            height: 1
            radius: 1
            color: root.t.overlayBorder
            opacity: 0.45
        }

        Row {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 18
            spacing: 13

            // Microphone badge.
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 46; height: 46; radius: 23
                color: root.isError ? root.t.dangerSoft : (root.isSuccess ? root.t.overlaySuccessSoft : root.t.accentSoft)
                border.width: 1
                border.color: root.isError ? root.t.dangerBorder : (root.isSuccess ? root.t.overlaySuccessBorder : root.t.accentBorder)
                Text {
                    anchors.centerIn: parent
                    text: root.isError ? "!" : (root.isSuccess ? "✓" : "●")
                    color: root.isError ? root.t.overlayDanger : (root.isSuccess ? root.t.overlaySuccess : root.t.overlayAccent)
                    font.pixelSize: root.isRecording ? 18 : 19
                    font.weight: Font.Bold
                }
                // Soft recording pulse ring.
                Rectangle {
                    anchors.centerIn: parent
                    width: 46; height: 46; radius: 23
                    color: "transparent"
                    border.width: 1
                    border.color: root.t.overlayAccent
                    opacity: root.isRecording ? 0.45 : 0.0
                    SequentialAnimation on scale {
                        running: root.isRecording
                        loops: Animation.Infinite
                        NumberAnimation { from: 1.0; to: 1.45; duration: 1100; easing.type: Easing.OutCubic }
                        NumberAnimation { from: 1.45; to: 1.0; duration: 0 }
                    }
                }
            }

            // Waveform or state glyph.
            Item {
                anchors.verticalCenter: parent.verticalCenter
                width: 76; height: 38
                Row {
                    anchors.centerIn: parent
                    spacing: 4
                    Repeater {
                        model: 7
                        delegate: Rectangle {
                            width: 5
                            height: root.isRecording
                                ? 6 + (0.18 + root.level) * (12 + ((index * 7) % 4) * 5) * (0.55 + 0.45 * Math.abs(Math.sin(index * 1.7 + root.level * 4)))
                                : (root.isBusy ? 8 + ((index % 3) * 5) : 6)
                            radius: 2.5
                            anchors.verticalCenter: parent.verticalCenter
                            color: root.isError ? root.t.overlayDanger : (root.isSuccess ? root.t.overlaySuccess : root.t.overlayAccent)
                            opacity: root.isRecording ? 0.95 : 0.65
                        }
                    }
                }
            }

            Column {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - 46 - 76 - 60 - parent.spacing * 3
                spacing: 3
                Text {
                    text: root.headline
                    color: root.t.overlayText
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                    width: parent.width
                }
                Text {
                    text: root.detail
                    color: root.isError ? root.t.overlayDanger : root.t.overlayMuted
                    font.pixelSize: 11
                    elide: Text.ElideRight
                    width: parent.width
                }
            }

            // Right status pill.
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: stateLabel.implicitWidth + 18
                height: 24
                radius: 12
                color: root.isError ? root.t.dangerSoft : (root.isSuccess ? root.t.overlaySuccessSoft : root.t.accentSoft)
                Text {
                    id: stateLabel
                    anchors.centerIn: parent
                    text: root.isError ? "ERROR" : (root.isSuccess ? "DONE" : (root.isBusy ? "…" : "LIVE"))
                    color: root.isError ? root.t.overlayDanger : (root.isSuccess ? root.t.overlaySuccess : root.t.overlayAccent)
                    font.pixelSize: 10
                    font.weight: Font.Bold
                }
            }
        }
    }
}
