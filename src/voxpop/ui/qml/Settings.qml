import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Window {
    id: root
    width: 1020
    height: 700
    minimumWidth: 900
    minimumHeight: 620
    visible: false
    title: "VoxPop Settings"
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint
           | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint
           | Qt.WindowCloseButtonHint

    property var t: appBackend.theme
    property string page: "general"
    property string searchQuery: ""
    property var navItems: [
        { id: "general", title: "General", hint: "Shortcut & endpoint", glyph: "⌘" },
        { id: "languages", title: "Language & Models", hint: "Packs and downloads", glyph: "文" },
        { id: "about", title: "About", hint: "Version and privacy", glyph: "i" }
    ]
    property var visiblePacks: {
        var query = root.searchQuery.toLowerCase().trim()
        var source = appBackend.packs
        var out = []
        for (var i = 0; i < source.length; ++i) {
            var p = source[i]
            var haystack = (p.label + " " + p.codes.join(" ") + " " + p.file).toLowerCase()
            if (query === "" || haystack.indexOf(query) >= 0) out.push(p)
        }
        return out
    }

    function pageTitleFor(id) {
        if (id === "languages") return "Language & Models"
        if (id === "about") return "About VoxPop"
        return "General"
    }
    function pageSubtitleFor(id) {
        if (id === "languages") return "Choose a dictation language and manage verified TinyASR model packs."
        if (id === "about") return "Local-first dictation that keeps your voice on your machine."
        return "Shortcut, cloud endpoint and appearance. Local TinyASR is always the default."
    }
    function statusColor() {
        if (appBackend.statusKind === "error") return t.danger
        if (appBackend.statusKind === "success") return t.success
        return t.neutralBadgeText
    }
    function statusBackground() {
        if (appBackend.statusKind === "error") return t.dangerSoft
        if (appBackend.statusKind === "success") return t.successSoft
        return t.neutralBadgeBg
    }

    // Soft outer shadow + rounded glass shell.
    Rectangle {
        anchors.fill: parent
        anchors.leftMargin: 14
        anchors.rightMargin: 14
        anchors.topMargin: 22
        anchors.bottomMargin: 6
        radius: 24
        color: root.t.shadow
    }

    Rectangle {
        id: frame
        anchors.fill: parent
        anchors.margins: 14
        radius: 22
        color: "transparent"
        border.width: 1
        border.color: root.t.panelBorder

        // Layered translucent background (no compositor blur required).
        Rectangle {
            anchors.fill: parent
            radius: 22
            gradient: Gradient {
                GradientStop { position: 0.0; color: root.t.windowTop }
                GradientStop { position: 1.0; color: root.t.windowBottom }
            }
        }
        Rectangle {
            x: -90; y: -150
            width: 460; height: 460; radius: 230
            color: root.t.glowA
        }
        Rectangle {
            x: frame.width - 260; y: frame.height - 300
            width: 480; height: 480; radius: 240
            color: root.t.glowB
        }
        Rectangle {
            x: frame.width * 0.42; y: -190
            width: 360; height: 360; radius: 180
            color: root.t.glowC
        }
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 1
            height: 1
            radius: 1
            color: root.t.topEdge
        }
        // Thin inner lower edge for depth.
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 1
            height: 1
            radius: 1
            color: root.t.divider
        }

        // ---------------- Sidebar ----------------
        Rectangle {
            id: sidebar
            x: 12; y: 12
            width: 224
            height: parent.height - 24
            radius: 18
            color: root.t.sidebar
            border.width: 1
            border.color: root.t.sidebarBorder

            // macOS-style traffic lights: close, minimize, maximize/restore.
            Row {
                id: traffic
                x: 12; y: 12
                spacing: 2

                Item {
                    width: 24; height: 24
                    Rectangle {
                        anchors.centerIn: parent
                        width: 13; height: 13; radius: 6.5
                        color: root.t.trafficClose
                        border.width: 1; border.color: root.t.shadow
                        opacity: closeHit.containsMouse ? 1.0 : 0.9
                    }
                    MouseArea {
                        id: closeHit
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: appBackend.closeWindow()
                    }
                    ToolTip.visible: closeHit.containsMouse
                    ToolTip.delay: 400
                    ToolTip.text: "Close"
                }
                Item {
                    width: 24; height: 24
                    Rectangle {
                        anchors.centerIn: parent
                        width: 13; height: 13; radius: 6.5
                        color: root.t.trafficMin
                        border.width: 1; border.color: root.t.shadow
                        opacity: minHit.containsMouse ? 1.0 : 0.9
                    }
                    MouseArea {
                        id: minHit
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: appBackend.minimizeWindow()
                    }
                    ToolTip.visible: minHit.containsMouse
                    ToolTip.delay: 400
                    ToolTip.text: "Minimize"
                }
                Item {
                    width: 24; height: 24
                    Rectangle {
                        anchors.centerIn: parent
                        width: 13; height: 13; radius: 6.5
                        color: root.t.trafficMax
                        border.width: 1; border.color: root.t.shadow
                        opacity: maxHit.containsMouse ? 1.0 : 0.9
                    }
                    MouseArea {
                        id: maxHit
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: appBackend.toggleMaximizeWindow()
                    }
                    ToolTip.visible: maxHit.containsMouse
                    ToolTip.delay: 400
                    ToolTip.text: root.visibility === Window.Maximized ? "Restore" : "Maximize"
                }
            }

            // Brand block.
            Row {
                id: brand
                x: 18; y: 58
                spacing: 11
                Rectangle {
                    width: 40; height: 40; radius: 12
                    color: root.t.accent
                    Rectangle {
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.margins: 1; height: 1; radius: 1
                        color: root.t.cardTopEdge; opacity: 0.45
                    }
                    Text {
                        anchors.centerIn: parent
                        text: "V"
                        color: root.t.textOnAccent
                        font.pixelSize: 21
                        font.weight: Font.Bold
                    }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 1
                    Text { text: "VoxPop"; color: root.t.textPrimary; font.pixelSize: 18; font.weight: Font.Bold }
                    Text { text: "Local dictation"; color: root.t.textMuted; font.pixelSize: 11 }
                }
            }

            // Navigation.
            Column {
                id: navList
                x: 12; y: 126
                width: parent.width - 24
                spacing: 6
                Repeater {
                    model: root.navItems
                    delegate: Rectangle {
                        id: navRow
                        width: navList.width
                        height: 56
                        radius: 12
                        color: root.page === modelData.id
                            ? root.t.card
                            : (navMouse.containsMouse ? root.t.cardHover : root.t.sidebar)
                        border.width: root.page === modelData.id ? 1 : 0
                        border.color: root.t.accentBorder
                        Rectangle {
                            visible: root.page === modelData.id
                            x: 0; y: 12
                            width: 3; height: 32; radius: 1.5
                            color: root.t.accent
                        }
                        Rectangle {
                            id: navGlyph
                            x: 14; y: 14
                            width: 28; height: 28; radius: 8
                            color: root.page === modelData.id ? root.t.accentSoft : root.t.neutralBadgeBg
                            Text {
                                anchors.centerIn: parent
                                text: modelData.glyph
                                color: root.page === modelData.id ? root.t.accent : root.t.neutralBadgeText
                                font.pixelSize: 13
                                font.weight: Font.DemiBold
                            }
                        }
                        Column {
                            x: 52; y: 11
                            width: parent.width - 62
                            spacing: 1
                            Text {
                                text: modelData.title
                                color: root.t.textPrimary
                                font.pixelSize: 13
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                                width: parent.width
                            }
                            Text {
                                text: modelData.hint
                                color: root.t.textMuted
                                font.pixelSize: 11
                                elide: Text.ElideRight
                                width: parent.width
                            }
                        }
                        MouseArea {
                            id: navMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.page = modelData.id
                        }
                    }
                }
            }

            // Appearance switch pinned near the bottom.
            Column {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.leftMargin: 14
                anchors.rightMargin: 14
                anchors.bottomMargin: 16
                spacing: 8
                Text { text: "APPEARANCE"; color: root.t.textMuted; font.pixelSize: 10; font.weight: Font.DemiBold; leftPadding: 4 }
                Rectangle {
                    width: parent.width; height: 40; radius: 12
                    color: root.t.track
                    Row {
                        anchors.fill: parent
                        anchors.margins: 3
                        spacing: 3
                        Repeater {
                            model: [ { label: "Light", dark: false }, { label: "Dark", dark: true } ]
                            delegate: Rectangle {
                                width: (parent.width - 3) / 2
                                height: parent.height
                                radius: 9
                                color: appBackend.dark === modelData.dark ? root.t.accent : root.t.card
                                border.width: appBackend.dark === modelData.dark ? 0 : 1
                                border.color: root.t.cardBorder
                                Text {
                                    anchors.centerIn: parent
                                    text: modelData.label
                                    color: appBackend.dark === modelData.dark ? root.t.textOnAccent : root.t.textSecondary
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: appBackend.setDark(modelData.dark)
                                }
                            }
                        }
                    }
                }
                Text {
                    text: "v" + appBackend.appVersion + " · TinyASR " + appBackend.revisionShort
                    color: root.t.textMuted
                    font.pixelSize: 10
                    leftPadding: 4
                }
            }
        }

        // ---------------- Content ----------------
        Item {
            id: contentArea
            anchors.left: sidebar.right
            anchors.leftMargin: 24
            anchors.right: parent.right
            anchors.rightMargin: 22
            anchors.top: parent.top
            anchors.topMargin: 22
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 18

            Item {
                id: pageHeader
                width: parent.width
                height: 72
                Column {
                    x: 2; y: 4
                    spacing: 5
                    Text {
                        text: root.pageTitleFor(root.page)
                        color: root.t.textPrimary
                        font.pixelSize: 27
                        font.weight: Font.Bold
                    }
                    Text {
                        text: root.pageSubtitleFor(root.page)
                        color: root.t.textSecondary
                        font.pixelSize: 13
                        width: contentArea.width - 8
                        wrapMode: Text.WordWrap
                    }
                }
                // Drag the frameless window by its title area; double-click
                // toggles maximize/restore like a native title bar.
                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton
                    onPressed: root.startSystemMove()
                    onDoubleClicked: appBackend.toggleMaximizeWindow()
                }
            }

            Item {
                id: pageBody
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: pageHeader.bottom
                anchors.bottom: statusBar.top
                anchors.bottomMargin: 10

                // ---------- General ----------
                ScrollView {
                    id: generalPage
                    anchors.fill: parent
                    visible: root.page === "general"
                    clip: true
                    contentWidth: availableWidth
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded

                    Column {
                        width: generalPage.availableWidth - 8
                        spacing: 14

                        GlassCard {
                            theme: root.t
                            width: parent.width
                            implicitHeight: 154
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 8
                                Text { text: "Dictation shortcut"; color: root.t.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold }
                                Text {
                                    text: "Press this shortcut anywhere to start listening and again to finish. On GNOME it becomes a custom keybinding; on Windows it is registered globally."
                                    color: root.t.textSecondary; font.pixelSize: 12
                                    wrapMode: Text.WordWrap; Layout.fillWidth: true
                                }
                                RowLayout {
                                    spacing: 12
                                    GlassTextField {
                                        id: shortcutField
                                        theme: root.t
                                        text: appBackend.shortcut
                                        Layout.preferredWidth: 240
                                        onAccepted: saveButton.clicked()
                                    }
                                    Text {
                                        text: "Example: Ctrl+Q, Super+Space, Ctrl+Shift+Space"
                                        color: root.t.textMuted; font.pixelSize: 11
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                    }
                                }
                            }
                        }

                        GlassCard {
                            theme: root.t
                            width: parent.width
                            implicitHeight: 188
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 8
                                RowLayout {
                                    spacing: 8
                                    Text { text: "Cloud transcription"; color: root.t.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold }
                                    Rectangle {
                                        width: optionalLabel.implicitWidth + 16; height: 22; radius: 11
                                        color: root.t.neutralBadgeBg
                                        Text { id: optionalLabel; anchors.centerIn: parent; text: "Optional"; color: root.t.neutralBadgeText; font.pixelSize: 10; font.weight: Font.DemiBold }
                                    }
                                }
                                Text {
                                    text: "Used only when VOXPOP_BACKEND=openai. TinyASR mode never calls this URL and never reads the API key."
                                    color: root.t.textSecondary; font.pixelSize: 12
                                    wrapMode: Text.WordWrap; Layout.fillWidth: true
                                }
                                GlassTextField {
                                    id: urlField
                                    theme: root.t
                                    text: appBackend.apiUrl
                                    Layout.fillWidth: true
                                    onAccepted: saveButton.clicked()
                                }
                                Text {
                                    text: "Your key stays in ~/.config/voxpop/env and is never shown in this window."
                                    color: root.t.textMuted; font.pixelSize: 11
                                    wrapMode: Text.WordWrap; Layout.fillWidth: true
                                }
                            }
                        }

                        GlassCard {
                            theme: root.t
                            width: parent.width
                            implicitHeight: 112
                            RowLayout {
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 14
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 4
                                    Text { text: "Dictation language"; color: root.t.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold }
                                    Text {
                                        text: appBackend.selectedInstalled
                                            ? "Selected: " + appBackend.selectedLanguageName + ". One language is active per TinyASR session."
                                            : "Selected: " + appBackend.selectedLanguageName + ". Its model is not installed; download it under Language & Models."
                                        color: appBackend.selectedInstalled ? root.t.textSecondary : root.t.danger
                                        font.pixelSize: 12
                                        wrapMode: Text.WordWrap
                                        Layout.fillWidth: true
                                    }
                                }
                                GlassButton {
                                    theme: root.t
                                    text: "Manage languages"
                                    kind: "secondary"
                                    onClicked: root.page = "languages"
                                }
                            }
                        }

                        Item {
                            width: parent.width
                            height: 40
                            Row {
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 10
                                GlassButton {
                                    theme: root.t
                                    text: "Reload"
                                    kind: "secondary"
                                    onClicked: {
                                        appBackend.refresh()
                                        shortcutField.text = appBackend.shortcut
                                        urlField.text = appBackend.apiUrl
                                    }
                                }
                                GlassButton {
                                    id: saveButton
                                    theme: root.t
                                    text: "Save changes"
                                    kind: "primary"
                                    onClicked: {
                                        if (appBackend.saveSettings(urlField.text, shortcutField.text)) {
                                            shortcutField.text = appBackend.shortcut
                                            urlField.text = appBackend.apiUrl
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // ---------- Language & Models ----------
                ScrollView {
                    id: languagesPage
                    anchors.fill: parent
                    visible: root.page === "languages"
                    clip: true
                    contentWidth: availableWidth
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded

                    Column {
                        width: languagesPage.availableWidth - 8
                        spacing: 14

                        GlassCard {
                            theme: root.t
                            width: parent.width
                            implicitHeight: 156
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 10
                                RowLayout {
                                    spacing: 10
                                    Text { text: "Dictation language"; color: root.t.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold }
                                    Rectangle {
                                        width: selectedBadge.implicitWidth + 16; height: 22; radius: 11
                                        color: appBackend.selectedInstalled ? root.t.badgeBg : root.t.dangerSoft
                                        Text {
                                            id: selectedBadge
                                            anchors.centerIn: parent
                                            text: appBackend.selectedInstalled ? appBackend.selectedLanguageName : appBackend.selectedLanguageName + " · model missing"
                                            color: appBackend.selectedInstalled ? root.t.badgeText : root.t.danger
                                            font.pixelSize: 10; font.weight: Font.DemiBold
                                        }
                                    }
                                    Item { Layout.fillWidth: true }
                                    Text {
                                        text: appBackend.languages.length + " language" + (appBackend.languages.length === 1 ? "" : "s") + " installed"
                                        color: root.t.textMuted; font.pixelSize: 11
                                    }
                                }
                                Text {
                                    text: appBackend.languages.length > 0
                                        ? "Pick a language. It is saved immediately and applies to the next dictation session; already committed text is never changed."
                                        : "No language packs are installed yet. Download one below to start dictating locally."
                                    color: root.t.textSecondary; font.pixelSize: 12
                                    wrapMode: Text.WordWrap; Layout.fillWidth: true
                                }
                                Item {
                                    Layout.fillWidth: true
                                    implicitHeight: languageFlow.height
                                    Flow {
                                        id: languageFlow
                                        width: parent.width
                                        spacing: 8
                                        Repeater {
                                            model: appBackend.languages
                                            delegate: Rectangle {
                                                width: chipText.implicitWidth + 28
                                                height: 34
                                                radius: 17
                                                color: modelData.selected ? root.t.accent : root.t.card
                                                border.width: modelData.selected ? 0 : 1
                                                border.color: root.t.cardBorder
                                                Text {
                                                    id: chipText
                                                    anchors.centerIn: parent
                                                    text: modelData.name
                                                    color: modelData.selected ? root.t.textOnAccent : root.t.textPrimary
                                                    font.pixelSize: 12
                                                    font.weight: Font.DemiBold
                                                }
                                                MouseArea {
                                                    anchors.fill: parent
                                                    cursorShape: Qt.PointingHandCursor
                                                    onClicked: appBackend.setLanguage(modelData.code)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        GlassTextField {
                            id: searchField
                            theme: root.t
                            width: parent.width
                            placeholderText: "Search languages, codes or model files…"
                            onTextChanged: root.searchQuery = text
                        }

                        GlassCard {
                            theme: root.t
                            width: parent.width
                            implicitHeight: 82
                            RowLayout {
                                anchors.fill: parent
                                anchors.margins: 14
                                spacing: 12
                                Rectangle {
                                    width: 46; height: 46; radius: 12
                                    color: appBackend.vad.installed ? root.t.successSoft : root.t.neutralBadgeBg
                                    Text { anchors.centerIn: parent; text: "VAD"; color: appBackend.vad.installed ? root.t.success : root.t.neutralBadgeText; font.pixelSize: 11; font.weight: Font.Bold }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text { text: "Speech detection · Silero VAD"; color: root.t.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Text { text: "silero_vad.onnx · " + appBackend.vad.sizeLabel + " · trims silence before TinyASR"; color: root.t.textMuted; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                                }
                                RowLayout {
                                    spacing: 8
                                    Rectangle {
                                        visible: appBackend.vad.downloading
                                        width: 120; height: 6; radius: 3; color: root.t.track
                                        Rectangle { width: parent.width * appBackend.vad.progress / 100.0; height: parent.height; radius: 3; color: root.t.accent }
                                    }
                                    Text { visible: appBackend.vad.downloading; text: appBackend.vad.progress + "%"; color: root.t.accent; font.pixelSize: 12; font.weight: Font.DemiBold }
                                    Rectangle {
                                        visible: appBackend.vad.installed && !appBackend.vad.downloading
                                        width: vadBadge.implicitWidth + 18; height: 24; radius: 12; color: root.t.badgeBg
                                        Text { id: vadBadge; anchors.centerIn: parent; text: "Installed"; color: root.t.badgeText; font.pixelSize: 10; font.weight: Font.DemiBold }
                                    }
                                    GlassButton {
                                        visible: appBackend.vad.downloading
                                        theme: root.t; text: "Cancel"; kind: "secondary"
                                        onClicked: appBackend.cancelDownload(appBackend.vad.name)
                                    }
                                    GlassButton {
                                        visible: !appBackend.vad.installed && !appBackend.vad.downloading
                                        theme: root.t; text: "Download"; kind: "primary"
                                        onClicked: appBackend.downloadPack(appBackend.vad.name)
                                    }
                                }
                            }
                        }

                        RowLayout {
                            width: parent.width
                            spacing: 8
                            Text { text: "Language packs"; color: root.t.textPrimary; font.pixelSize: 16; font.weight: Font.Bold }
                            Text {
                                text: "official TelegramMessenger/TinyASR · pinned " + appBackend.revisionShort + " · SHA-256 verified"
                                color: root.t.textMuted; font.pixelSize: 11
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                        }

                        Repeater {
                            model: root.visiblePacks
                            delegate: GlassCard {
                                theme: root.t
                                width: parent.width
                                height: 80
                                tint: modelData.installed ? root.t.card : (modelData.downloading ? root.t.cardSelected : root.t.card)
                                borderTint: modelData.selected ? root.t.accentBorder : root.t.cardBorder
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 14
                                    spacing: 12
                                    Rectangle {
                                        width: 46; height: 46; radius: 12
                                        color: modelData.installed ? root.t.successSoft : root.t.neutralBadgeBg
                                        Text {
                                            anchors.centerIn: parent
                                            text: (modelData.codes.length > 0 ? modelData.codes[0] : "?").toUpperCase()
                                            color: modelData.installed ? root.t.success : root.t.neutralBadgeText
                                            font.pixelSize: 15; font.weight: Font.Bold
                                        }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 2
                                        Text {
                                            text: modelData.label
                                            color: root.t.textPrimary
                                            font.pixelSize: 14; font.weight: Font.DemiBold
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            text: modelData.file + " · " + modelData.sizeLabel + (modelData.selected ? " · current language" : "")
                                            color: root.t.textMuted
                                            font.pixelSize: 11
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                    RowLayout {
                                        spacing: 8
                                        Rectangle {
                                            visible: modelData.downloading
                                            width: 110; height: 6; radius: 3; color: root.t.track
                                            Rectangle { width: parent.width * modelData.progress / 100.0; height: parent.height; radius: 3; color: root.t.accent }
                                        }
                                        Text {
                                            visible: modelData.downloading
                                            text: modelData.progress + "%"
                                            color: root.t.accent; font.pixelSize: 12; font.weight: Font.DemiBold
                                        }
                                        Rectangle {
                                            visible: modelData.installed && !modelData.downloading
                                            width: installedLabel.implicitWidth + 18; height: 24; radius: 12
                                            color: root.t.badgeBg
                                            Text { id: installedLabel; anchors.centerIn: parent; text: "Installed"; color: root.t.badgeText; font.pixelSize: 10; font.weight: Font.DemiBold }
                                        }
                                        GlassButton {
                                            visible: modelData.downloading
                                            theme: root.t; text: "Cancel"; kind: "secondary"
                                            onClicked: appBackend.cancelDownload(modelData.name)
                                        }
                                        GlassButton {
                                            visible: modelData.installed && !modelData.downloading
                                            theme: root.t; text: "Remove"; kind: "secondary"
                                            onClicked: appBackend.removePack(modelData.name)
                                        }
                                        GlassButton {
                                            visible: !modelData.installed && !modelData.downloading
                                            theme: root.t; text: "Download"; kind: "primary"
                                            onClicked: appBackend.downloadPack(modelData.name)
                                        }
                                    }
                                }
                            }
                        }

                        Text {
                            visible: root.visiblePacks.length === 0
                            width: parent.width
                            text: "No language packs match your search."
                            color: root.t.textMuted
                            font.pixelSize: 13
                            horizontalAlignment: Text.AlignHCenter
                            topPadding: 24
                            bottomPadding: 24
                        }

                        Text {
                            width: parent.width
                            text: "Downloads are fetched from huggingface.co/TelegramMessenger/TinyASR at revision " + appBackend.revision + ". Each archive is checked against its pinned SHA-256 before it is decompressed into " + appBackend.modelsDir + ". Removing a pack deletes only its .tzf file; the VAD model stays installed."
                            color: root.t.textMuted
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                            lineHeight: 1.25
                            bottomPadding: 8
                        }
                    }
                }

                // ---------- About ----------
                ScrollView {
                    id: aboutPage
                    anchors.fill: parent
                    visible: root.page === "about"
                    clip: true
                    contentWidth: availableWidth
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded

                    Column {
                        width: aboutPage.availableWidth - 8
                        spacing: 14

                        GlassCard {
                            theme: root.t
                            width: parent.width
                            implicitHeight: 150
                            RowLayout {
                                anchors.fill: parent
                                anchors.margins: 22
                                spacing: 18
                                Rectangle {
                                    width: 74; height: 74; radius: 22
                                    color: root.t.accent
                                    Text { anchors.centerIn: parent; text: "V"; color: root.t.textOnAccent; font.pixelSize: 38; font.weight: Font.Bold }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 4
                                    Text { text: "VoxPop"; color: root.t.textPrimary; font.pixelSize: 25; font.weight: Font.Bold }
                                    Text { text: "Version " + appBackend.appVersion + " · Local live dictation"; color: root.t.textSecondary; font.pixelSize: 13 }
                                    Text {
                                        text: "Press a shortcut, speak naturally, and watch words land in the focused field. TinyASR runs on this machine, so the default mode sends no audio or text to the network."
                                        color: root.t.textMuted; font.pixelSize: 12
                                        wrapMode: Text.WordWrap; Layout.fillWidth: true
                                    }
                                }
                            }
                        }

                        GlassCard {
                            theme: root.t
                            width: parent.width
                            implicitHeight: 118
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 18; spacing: 6
                                Text { text: "Private by default"; color: root.t.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold }
                                Text {
                                    text: "Local TinyASR mode makes no cloud requests. The optional OpenAI-compatible appBackend is used only when VOXPOP_BACKEND=openai; its key lives in ~/.config/voxpop/env and is never displayed here."
                                    color: root.t.textSecondary; font.pixelSize: 12; wrapMode: Text.WordWrap; Layout.fillWidth: true
                                }
                            }
                        }

                        GlassCard {
                            theme: root.t
                            width: parent.width
                            implicitHeight: 118
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 18; spacing: 6
                                Text { text: "Verified model packs"; color: root.t.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold }
                                Text {
                                    text: "Language models and Silero VAD come from TelegramMessenger/TinyASR at revision " + appBackend.revision + ". Every archive is checked with SHA-256 before installation. One language is active per TinyASR session."
                                    color: root.t.textSecondary; font.pixelSize: 12; wrapMode: Text.WordWrap; Layout.fillWidth: true
                                }
                            }
                        }

                        GlassCard {
                            theme: root.t
                            width: parent.width
                            implicitHeight: 104
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 18; spacing: 6
                                Text { text: "Files and logs"; color: root.t.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold }
                                Text {
                                    text: "Config: ~/.config/voxpop/config.json   ·   Environment: ~/.config/voxpop/env   ·   Logs: ~/.cache/voxpop/voxpop.log   ·   Models: " + appBackend.modelsDir
                                    color: root.t.textSecondary; font.pixelSize: 12; wrapMode: Text.WrapAnywhere; Layout.fillWidth: true
                                }
                            }
                        }
                    }
                }
            }

            // Shared status strip.
            Rectangle {
                id: statusBar
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: visible ? 40 : 0
                visible: appBackend.status.length > 0
                radius: 10
                color: root.statusBackground()
                border.width: 1
                border.color: appBackend.statusKind === "error" ? root.t.dangerBorder : (appBackend.statusKind === "success" ? root.t.successBorder : root.t.divider)
                Text {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    text: appBackend.status
                    color: root.statusColor()
                    font.pixelSize: 12
                    elide: Text.ElideRight
                }
            }
        }
    }
}
