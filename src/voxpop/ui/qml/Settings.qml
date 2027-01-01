import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Window {
    id: root
    width: 1020
    height: 700
    minimumWidth: 640
    minimumHeight: 480
    visible: false
    title: "VoxPop Settings"
    color: root.t.windowTop
    flags: Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint
           | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint
           | Qt.WindowCloseButtonHint

    property var t: appBackend.theme
    property string page: "general"
    property string searchQuery: ""
    readonly property bool compactSidebar: width < 840
    readonly property bool narrowContent: width < 760
    readonly property string defaultLogoUrl: Qt.resolvedUrl("../assets/voxpop-icon.svg")
    property var navItems: [
        { id: "general", title: "General", hint: "Shortcut & endpoint", glyph: "⌘" },
        { id: "languages", title: "Language & Models", hint: "Packs and downloads", glyph: "文" },
        { id: "meetings", title: "Meetings", hint: "Record conversations", glyph: "M" },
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
        if (id === "meetings") return "Meetings"
        if (id === "about") return "About VoxPop"
        return "General"
    }
    function pageSubtitleFor(id) {
        if (id === "languages") return "Choose a dictation language and manage verified TinyASR model packs."
        if (id === "meetings") return "Record and transcribe online meetings in a separate, durable workflow."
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
    function statusGlyph() {
        if (appBackend.statusKind === "error") return "!"
        if (appBackend.statusKind === "success") return "✓"
        return "i"
    }

    // Flat window background behind the native window frame.
    Rectangle {
        id: backdrop
        anchors.fill: parent
        clip: true
        color: root.t.windowTop
    }

    RowLayout {
        id: shell
        anchors.fill: parent
        anchors.margins: 12
        spacing: root.compactSidebar ? 12 : 18

        // ---------------- Sidebar ----------------
        Rectangle {
            id: sidebar
            objectName: "sidebar"
            Layout.fillHeight: true
            Layout.preferredWidth: root.compactSidebar ? 68 : 224
            Layout.minimumWidth: root.compactSidebar ? 68 : 224
            Layout.maximumWidth: root.compactSidebar ? 68 : 224
            radius: 16
            color: root.t.sidebar
            border.width: 1
            border.color: root.t.sidebarBorder

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: root.compactSidebar ? 8 : 12
                spacing: 10

                // Brand block.
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 11
                    Rectangle {
                        Layout.preferredWidth: 42
                        Layout.preferredHeight: 42
                        Layout.alignment: root.compactSidebar ? Qt.AlignHCenter : Qt.AlignVCenter
                        radius: 12
                        color: "transparent"
                        clip: true
                        Rectangle {
                            anchors.fill: parent
                            radius: 12
                            color: root.t.accent
                            visible: !brandLogo.visible
                            Text {
                                anchors.centerIn: parent
                                text: "V"
                                color: root.t.textOnAccent
                                font.pixelSize: 21
                                font.weight: Font.Bold
                            }
                        }
                        Image {
                            id: brandLogo
                            objectName: "brandLogoImage"
                            anchors.fill: parent
                            source: appBackend.logoUrl !== "" ? appBackend.logoUrl : root.defaultLogoUrl
                            sourceSize.width: 84
                            sourceSize.height: 84
                            fillMode: Image.PreserveAspectFit
                            cache: false
                            smooth: true
                            visible: status === Image.Ready
                        }
                    }
                    ColumnLayout {
                        visible: !root.compactSidebar
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            text: "VoxPop"
                            color: root.t.textPrimary
                            font.pixelSize: 18
                            font.weight: Font.Bold
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }
                        Text {
                            text: "Local dictation"
                            color: root.t.textMuted
                            font.pixelSize: 11
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }
                    }
                }

                // Navigation.
                ColumnLayout {
                    id: navList
                    Layout.fillWidth: true
                    spacing: 6
                    Repeater {
                        model: root.navItems
                        delegate: Button {
                            id: navRow
                            property var itemData: modelData
                            readonly property bool current: root.page === itemData.id
                            Layout.fillWidth: true
                            Layout.preferredHeight: root.compactSidebar ? 48 : 56
                            padding: 0
                            hoverEnabled: true
                            focusPolicy: Qt.StrongFocus
                            Accessible.role: Accessible.PageTab
                            Accessible.name: itemData.title
                            Accessible.description: itemData.hint
                            Accessible.checkable: true
                            Accessible.checked: current
                            onClicked: root.page = itemData.id

                            background: Rectangle {
                                radius: 12
                                color: navRow.current
                                    ? root.t.card
                                    : (navRow.hovered ? root.t.cardHover : root.t.sidebar)
                                border.width: navRow.current ? 1 : 0
                                border.color: root.t.accentBorder

                                Rectangle {
                                    visible: navRow.current
                                    x: 0; y: (parent.height - 32) / 2
                                    width: 3; height: 32; radius: 1.5
                                    color: root.t.accent
                                }
                            }

                            contentItem: Item {
                                Rectangle {
                                    id: navGlyph
                                    x: root.compactSidebar ? (parent.width - 28) / 2 : 12
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 28; height: 28; radius: 8
                                    color: navRow.current ? root.t.accentSoft : root.t.neutralBadgeBg
                                    border.width: navRow.current ? 1 : 0
                                    border.color: root.t.accentBorder
                                    Text {
                                        anchors.centerIn: parent
                                        text: navRow.itemData.glyph
                                        color: navRow.current ? root.t.accent : root.t.neutralBadgeText
                                        font.pixelSize: 13
                                        font.weight: Font.DemiBold
                                    }
                                }
                                ColumnLayout {
                                    visible: !root.compactSidebar
                                    x: 52
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width - 62
                                    spacing: 1
                                    Text {
                                        text: navRow.itemData.title
                                        color: root.t.textPrimary
                                        font.pixelSize: 13
                                        font.weight: Font.DemiBold
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: navRow.itemData.hint
                                        color: root.t.textMuted
                                        font.pixelSize: 11
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }
                            }

                            Rectangle {
                                anchors.fill: parent
                                anchors.margins: -2
                                radius: 14
                                color: "transparent"
                                border.width: 2
                                border.color: root.t.accent
                                visible: navRow.activeFocus
                                z: 20
                            }
                        }
                    }
                }

                Item { Layout.fillHeight: true }

                // Appearance switch pinned near the bottom.
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Text {
                        visible: !root.compactSidebar
                        text: "APPEARANCE"
                        color: root.t.textMuted
                        font.pixelSize: 10
                        font.weight: Font.DemiBold
                        leftPadding: 4
                        Layout.fillWidth: true
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 40
                        radius: 12
                        color: root.t.track
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 3
                            spacing: 3
                            Repeater {
                                model: [
                                    { label: "Light", glyph: "☀", dark: false },
                                    { label: "Dark", glyph: "☾", dark: true }
                                ]
                                delegate: Button {
                                    id: themeOption
                                    readonly property bool selected: appBackend.dark === modelData.dark
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 34
                                    padding: 0
                                    hoverEnabled: true
                                    focusPolicy: Qt.StrongFocus
                                    Accessible.role: Accessible.RadioButton
                                    Accessible.name: modelData.label + " theme"
                                    Accessible.checkable: true
                                    Accessible.checked: selected
                                    onClicked: appBackend.setDark(modelData.dark)

                                    background: Rectangle {
                                        radius: 9
                                        color: themeOption.selected
                                            ? root.t.accent
                                            : (themeOption.hovered ? root.t.cardHover : root.t.card)
                                        border.width: themeOption.selected ? 0 : 1
                                        border.color: root.t.cardBorder
                                    }
                                    contentItem: Text {
                                        text: root.compactSidebar ? modelData.glyph : modelData.label
                                        color: themeOption.selected ? root.t.textOnAccent : root.t.textSecondary
                                        font.pixelSize: 12
                                        font.weight: Font.DemiBold
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                    Rectangle {
                                        anchors.fill: parent
                                        anchors.margins: -2
                                        radius: 11
                                        color: "transparent"
                                        border.width: 2
                                        border.color: root.t.accent
                                        visible: themeOption.activeFocus
                                        z: 20
                                    }
                                }
                            }
                        }
                    }
                    Text {
                        id: versionLabel
                        visible: !root.compactSidebar
                        text: "v" + appBackend.appVersion
                        color: root.t.textMuted
                        font.pixelSize: 10
                        leftPadding: 4
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                }
            }
        }

        // ---------------- Content ----------------
        ColumnLayout {
            id: contentArea
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12

            ColumnLayout {
                id: pageHeader
                Layout.fillWidth: true
                Layout.leftMargin: 2
                Layout.rightMargin: 2
                spacing: 4
                Text {
                    text: root.pageTitleFor(root.page)
                    color: root.t.textPrimary
                    font.pixelSize: 27
                    font.weight: Font.Bold
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
                Text {
                    text: root.pageSubtitleFor(root.page)
                    color: root.t.textSecondary
                    font.pixelSize: 13
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
            }

            Item {
                id: pageBody
                Layout.fillWidth: true
                Layout.fillHeight: true

                // ---------- General ----------
                ScrollView {
                    id: generalPage
                    objectName: "generalPage"
                    anchors.fill: parent
                    visible: root.page === "general"
                    clip: true
                    contentWidth: availableWidth
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded

                    ColumnLayout {
                        width: generalPage.availableWidth - 8
                        spacing: 14

                        GlassCard {
                            id: shortcutCard
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: shortcutLayout.implicitHeight + 36
                            ColumnLayout {
                                id: shortcutLayout
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 8
                                Text {
                                    text: "Dictation shortcut"
                                    color: root.t.textPrimary
                                    font.pixelSize: 15
                                    font.weight: Font.DemiBold
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                }
                                Text {
                                    text: "Press this shortcut anywhere to start listening and again to finish. On GNOME it becomes a custom keybinding; on Windows it is registered globally."
                                    color: root.t.textSecondary
                                    font.pixelSize: 12
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                                GridLayout {
                                    Layout.fillWidth: true
                                    columns: root.narrowContent ? 1 : 2
                                    columnSpacing: 12
                                    rowSpacing: 6
                                    GlassTextField {
                                        id: shortcutField
                                        theme: root.t
                                        text: appBackend.shortcut
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 150
                                        Layout.preferredWidth: root.narrowContent ? -1 : 260
                                        Layout.maximumWidth: root.narrowContent ? 100000 : 260
                                        Accessible.name: "Dictation shortcut"
                                        Accessible.description: "Global keyboard shortcut used to start and finish dictation."
                                        onAccepted: saveButton.clicked()
                                    }
                                    Text {
                                        text: "Example: Ctrl+Q, Super+Space, Ctrl+Shift+Space"
                                        color: root.t.textMuted
                                        font.pixelSize: 11
                                        wrapMode: Text.WordWrap
                                        Layout.fillWidth: true
                                    }
                                }
                            }
                        }

                        GlassCard {
                            id: cloudCard
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: cloudLayout.implicitHeight + 36
                            ColumnLayout {
                                id: cloudLayout
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 8
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    Text {
                                        text: "Cloud transcription"
                                        color: root.t.textPrimary
                                        font.pixelSize: 15
                                        font.weight: Font.DemiBold
                                        wrapMode: Text.WordWrap
                                        Layout.fillWidth: true
                                    }
                                    Rectangle {
                                        Layout.preferredWidth: optionalLabel.implicitWidth + 16
                                        Layout.preferredHeight: 22
                                        radius: 11
                                        color: root.t.neutralBadgeBg
                                        Text {
                                            id: optionalLabel
                                            anchors.centerIn: parent
                                            text: "Optional"
                                            color: root.t.neutralBadgeText
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                        }
                                    }
                                }
                                Text {
                                    text: "Used only when VOXPOP_BACKEND=openai. TinyASR mode never calls this URL and never reads the API key."
                                    color: root.t.textSecondary
                                    font.pixelSize: 12
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                                GlassTextField {
                                    id: urlField
                                    theme: root.t
                                    text: appBackend.apiUrl
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 150
                                    Accessible.name: "Cloud transcription URL"
                                    Accessible.description: "OpenAI-compatible transcription endpoint."
                                    onAccepted: saveButton.clicked()
                                }
                                Text {
                                    text: "Your key stays in ~/.config/voxpop/env and is never shown in this window."
                                    color: root.t.textMuted
                                    font.pixelSize: 11
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                            }
                        }

                        GlassCard {
                            id: overlayCard
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: overlayLayout.implicitHeight + 36
                            ColumnLayout {
                                id: overlayLayout
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 8
                                Text {
                                    text: "Recording overlay position"
                                    color: root.t.textPrimary
                                    font.pixelSize: 15
                                    font.weight: Font.DemiBold
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                }
                                Text {
                                    text: "VoxPop automatically places the overlay above the panel or dock on the screen you are using. Drag to lift it live while the overlay is visible; the position is saved automatically."
                                    color: root.t.textSecondary
                                    font.pixelSize: 12
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 14
                                    Slider {
                                        id: overlayOffsetSlider
                                        objectName: "overlayOffsetSlider"
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 120
                                        Layout.minimumHeight: 32
                                        Layout.preferredHeight: 32
                                        implicitHeight: 32
                                        from: 0
                                        to: 240
                                        stepSize: 8
                                        value: appBackend.overlayOffset
                                        focusPolicy: Qt.StrongFocus
                                        Accessible.role: Accessible.Slider
                                        Accessible.name: "Overlay height above the panel or dock"
                                        Accessible.description: "Extra lift in pixels; zero uses automatic placement."
                                        onMoved: appBackend.setOverlayOffset(Math.round(value))

                                        background: Rectangle {
                                            x: overlayOffsetSlider.leftPadding
                                            y: overlayOffsetSlider.topPadding
                                                + (overlayOffsetSlider.availableHeight - height) / 2
                                            width: overlayOffsetSlider.availableWidth
                                            height: 6
                                            radius: 3
                                            color: root.t.track
                                            Rectangle {
                                                width: overlayOffsetSlider.visualPosition
                                                    * parent.width
                                                height: parent.height
                                                radius: 3
                                                color: root.t.accent
                                            }
                                        }
                                        handle: Rectangle {
                                            x: overlayOffsetSlider.leftPadding
                                                + overlayOffsetSlider.visualPosition
                                                * (overlayOffsetSlider.availableWidth - width)
                                            y: overlayOffsetSlider.topPadding
                                                + (overlayOffsetSlider.availableHeight - height) / 2
                                            width: 20
                                            height: 20
                                            radius: 10
                                            color: root.t.card
                                            border.width: overlayOffsetSlider.activeFocus ? 2 : 1
                                            border.color: overlayOffsetSlider.activeFocus
                                                ? root.t.accent
                                                : root.t.cardBorder
                                        }
                                    }
                                    Text {
                                        objectName: "overlayOffsetValue"
                                        Layout.preferredWidth: 74
                                        horizontalAlignment: Text.AlignRight
                                        text: appBackend.overlayOffset === 0
                                            ? "Auto"
                                            : "+" + appBackend.overlayOffset + " px"
                                        color: root.t.textPrimary
                                        font.pixelSize: 12
                                        font.weight: Font.DemiBold
                                    }
                                }
                                Text {
                                    text: "0 px keeps the automatic clearance above the panel or dock; higher values lift the overlay up to 240 px."
                                    color: root.t.textMuted
                                    font.pixelSize: 11
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                            }
                        }

                        GlassCard {
                            id: languageSummaryCard
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: languageSummaryLayout.implicitHeight + 36
                            GridLayout {
                                id: languageSummaryLayout
                                anchors.fill: parent
                                anchors.margins: 18
                                columns: root.narrowContent ? 1 : 2
                                columnSpacing: 14
                                rowSpacing: 10
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 4
                                    Text {
                                        text: "Dictation language"
                                        color: root.t.textPrimary
                                        font.pixelSize: 15
                                        font.weight: Font.DemiBold
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                    }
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
                                    Accessible.name: "Manage languages"
                                    Layout.alignment: root.narrowContent
                                        ? Qt.AlignLeft
                                        : (Qt.AlignRight | Qt.AlignVCenter)
                                    onClicked: root.page = "languages"
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Item { Layout.fillWidth: true }
                            GlassButton {
                                theme: root.t
                                text: "Reload"
                                kind: "secondary"
                                Accessible.name: "Reload settings"
                                onClicked: {
                                    appBackend.refresh()
                                    shortcutField.text = appBackend.shortcut
                                    urlField.text = appBackend.apiUrl
                                    overlayOffsetSlider.value = appBackend.overlayOffset
                                }
                            }
                            GlassButton {
                                id: saveButton
                                theme: root.t
                                text: "Save changes"
                                kind: "primary"
                                Accessible.name: "Save changes"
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

                // ---------- Language & Models ----------
                ScrollView {
                    id: languagesPage
                    objectName: "languagesPage"
                    anchors.fill: parent
                    visible: root.page === "languages"
                    clip: true
                    contentWidth: availableWidth
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded

                    ColumnLayout {
                        width: languagesPage.availableWidth - 8
                        spacing: 14

                        GlassCard {
                            id: languagePickerCard
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: languagePickerLayout.implicitHeight + 36
                            ColumnLayout {
                                id: languagePickerLayout
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 10
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Text {
                                        text: "Dictation language"
                                        color: root.t.textPrimary
                                        font.pixelSize: 15
                                        font.weight: Font.DemiBold
                                    }
                                    Rectangle {
                                        width: Math.min(selectedBadge.implicitWidth + 18, languagePickerLayout.width)
                                        height: 24
                                        radius: 12
                                        color: appBackend.selectedInstalled ? root.t.badgeBg : root.t.dangerSoft
                                        border.width: 1
                                        border.color: appBackend.selectedInstalled ? root.t.successBorder : root.t.dangerBorder
                                        Text {
                                            id: selectedBadge
                                            anchors.centerIn: parent
                                            width: Math.min(implicitWidth, parent.width - 16)
                                            text: appBackend.selectedInstalled
                                                ? appBackend.selectedLanguageName
                                                : appBackend.selectedLanguageName + " · model missing"
                                            color: appBackend.selectedInstalled ? root.t.badgeText : root.t.danger
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                            elide: Text.ElideRight
                                        }
                                    }
                                    Text {
                                        text: appBackend.languages.length + " language"
                                            + (appBackend.languages.length === 1 ? "" : "s") + " installed"
                                        color: root.t.textMuted
                                        font.pixelSize: 11
                                    }
                                }
                                Text {
                                    text: appBackend.languages.length > 0
                                        ? "Pick a language. It is saved immediately and applies to the next dictation session; already committed text is never changed."
                                        : "No language packs are installed yet. Download one below to start dictating locally."
                                    color: root.t.textSecondary
                                    font.pixelSize: 12
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                                Item {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: languageFlow.height
                                    Flow {
                                        id: languageFlow
                                        width: parent.width
                                        spacing: 8
                                        Repeater {
                                            model: appBackend.languages
                                            delegate: Button {
                                                id: languageChip
                                                readonly property bool selected: modelData.selected
                                                implicitWidth: Math.min(chipMetrics.advanceWidth + 34, Math.max(languageFlow.width, 96))
                                                implicitHeight: 34
                                                padding: 0
                                                hoverEnabled: true
                                                focusPolicy: Qt.StrongFocus
                                                Accessible.role: Accessible.RadioButton
                                                Accessible.name: modelData.name + (selected ? ", selected" : "")
                                                Accessible.checkable: true
                                                Accessible.checked: selected
                                                onClicked: appBackend.setLanguage(modelData.code)

                                                TextMetrics {
                                                    id: chipMetrics
                                                    font.pixelSize: 12
                                                    font.weight: Font.DemiBold
                                                    text: (languageChip.selected ? "✓ " : "") + modelData.name
                                                }
                                                background: Rectangle {
                                                    radius: 17
                                                    color: languageChip.selected
                                                        ? root.t.accent
                                                        : (languageChip.hovered ? root.t.cardHover : root.t.card)
                                                    border.width: languageChip.selected ? 0 : 1
                                                    border.color: root.t.cardBorder
                                                }
                                                contentItem: Text {
                                                    id: languageChipLabel
                                                    text: (languageChip.selected ? "✓ " : "") + modelData.name
                                                    color: languageChip.selected ? root.t.textOnAccent : root.t.textPrimary
                                                    font.pixelSize: 12
                                                    font.weight: Font.DemiBold
                                                    horizontalAlignment: Text.AlignHCenter
                                                    verticalAlignment: Text.AlignVCenter
                                                    elide: Text.ElideRight
                                                }
                                                Rectangle {
                                                    anchors.fill: parent
                                                    anchors.margins: -2
                                                    radius: 19
                                                    color: "transparent"
                                                    border.width: 2
                                                    border.color: root.t.accent
                                                    visible: languageChip.activeFocus
                                                    z: 20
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
                            Layout.fillWidth: true
                            Layout.minimumWidth: 150
                            Accessible.name: "Search language packs"
                            placeholderText: "Search languages, codes or model files…"
                            onTextChanged: root.searchQuery = text
                        }

                        GlassCard {
                            id: vadCard
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: vadLayout.implicitHeight + 28
                            GridLayout {
                                id: vadLayout
                                anchors.fill: parent
                                anchors.margins: 14
                                columns: root.narrowContent ? 1 : 2
                                columnSpacing: 12
                                rowSpacing: 10
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 12
                                    Rectangle {
                                        Layout.preferredWidth: 46
                                        Layout.preferredHeight: 46
                                        radius: 12
                                        color: appBackend.vad.installed ? root.t.successSoft : root.t.neutralBadgeBg
                                        Text {
                                            anchors.centerIn: parent
                                            text: "VAD"
                                            color: appBackend.vad.installed ? root.t.success : root.t.neutralBadgeText
                                            font.pixelSize: 11
                                            font.weight: Font.Bold
                                        }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 2
                                        Text {
                                            text: "Speech detection · Silero VAD"
                                            color: root.t.textPrimary
                                            font.pixelSize: 14
                                            font.weight: Font.DemiBold
                                            wrapMode: Text.WordWrap
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            text: "silero_vad.onnx · " + appBackend.vad.sizeLabel + " · trims silence before TinyASR"
                                            color: root.t.textMuted
                                            font.pixelSize: 11
                                            wrapMode: Text.WrapAnywhere
                                            Layout.fillWidth: true
                                        }
                                    }
                                }
                                RowLayout {
                                    spacing: 8
                                    Layout.alignment: root.narrowContent
                                        ? Qt.AlignLeft
                                        : (Qt.AlignRight | Qt.AlignVCenter)
                                    Rectangle {
                                        visible: appBackend.vad.downloading
                                        Layout.preferredWidth: 120
                                        Layout.preferredHeight: 6
                                        radius: 3
                                        color: root.t.track
                                        Rectangle {
                                            width: parent.width * appBackend.vad.progress / 100.0
                                            height: parent.height
                                            radius: 3
                                            color: root.t.accent
                                        }
                                    }
                                    Text {
                                        visible: appBackend.vad.downloading
                                        text: appBackend.vad.progress + "%"
                                        color: root.t.accent
                                        font.pixelSize: 12
                                        font.weight: Font.DemiBold
                                    }
                                    Rectangle {
                                        visible: appBackend.vad.installed && !appBackend.vad.downloading
                                        implicitWidth: vadBadge.implicitWidth + 18
                                        implicitHeight: 24
                                        radius: 12
                                        color: root.t.badgeBg
                                        Text {
                                            id: vadBadge
                                            anchors.centerIn: parent
                                            text: "✓ Installed"
                                            color: root.t.badgeText
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                        }
                                    }
                                    GlassButton {
                                        visible: appBackend.vad.downloading
                                        theme: root.t
                                        text: "Cancel"
                                        kind: "secondary"
                                        Accessible.name: "Cancel Silero VAD download"
                                        onClicked: appBackend.cancelDownload(appBackend.vad.name)
                                    }
                                    GlassButton {
                                        visible: !appBackend.vad.installed && !appBackend.vad.downloading
                                        theme: root.t
                                        text: "Download"
                                        kind: "primary"
                                        Accessible.name: "Download Silero VAD"
                                        onClicked: appBackend.downloadPack(appBackend.vad.name)
                                    }
                                }
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            Text {
                                text: "Language packs"
                                color: root.t.textPrimary
                                font.pixelSize: 16
                                font.weight: Font.Bold
                            }
                            Text {
                                text: "official TelegramMessenger/TinyASR · pinned "
                                    + appBackend.revisionShort + " · SHA-256 verified"
                                color: root.t.textMuted
                                font.pixelSize: 11
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }

                        Repeater {
                            model: root.visiblePacks
                            delegate: GlassCard {
                                id: packCard
                                objectName: "packCard"
                                readonly property var packData: modelData
                                theme: root.t
                                Layout.fillWidth: true
                                implicitHeight: packLayout.implicitHeight + 28
                                tint: modelData.installed ? root.t.card : (modelData.downloading ? root.t.cardSelected : root.t.card)
                                borderTint: modelData.selected ? root.t.accentBorder : root.t.cardBorder

                                GridLayout {
                                    id: packLayout
                                    anchors.fill: parent
                                    anchors.margins: 14
                                    columns: root.narrowContent ? 1 : 2
                                    columnSpacing: 12
                                    rowSpacing: 10

                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 12
                                        Rectangle {
                                            Layout.preferredWidth: 46
                                            Layout.preferredHeight: 46
                                            radius: 12
                                            color: modelData.installed ? root.t.successSoft : root.t.neutralBadgeBg
                                            Text {
                                                anchors.centerIn: parent
                                                text: (modelData.codes.length > 0 ? modelData.codes[0] : "?").toUpperCase()
                                                color: modelData.installed ? root.t.success : root.t.neutralBadgeText
                                                font.pixelSize: 15
                                                font.weight: Font.Bold
                                            }
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 3
                                            Text {
                                                text: modelData.label
                                                color: root.t.textPrimary
                                                font.pixelSize: 14
                                                font.weight: Font.DemiBold
                                                wrapMode: Text.WordWrap
                                                Layout.fillWidth: true
                                            }
                                            Text {
                                                id: packFileText
                                                text: modelData.file + " · " + modelData.sizeLabel
                                                    + (modelData.selected ? " · current language" : "")
                                                color: root.t.textMuted
                                                font.pixelSize: 11
                                                wrapMode: Text.WrapAnywhere
                                                Layout.fillWidth: true
                                            }
                                        }
                                    }

                                    RowLayout {
                                        spacing: 8
                                        Layout.alignment: root.narrowContent
                                            ? Qt.AlignLeft
                                            : (Qt.AlignRight | Qt.AlignVCenter)
                                        Rectangle {
                                            visible: modelData.downloading
                                            Layout.preferredWidth: 110
                                            Layout.preferredHeight: 6
                                            radius: 3
                                            color: root.t.track
                                            Rectangle {
                                                width: parent.width * modelData.progress / 100.0
                                                height: parent.height
                                                radius: 3
                                                color: root.t.accent
                                            }
                                        }
                                        Text {
                                            visible: modelData.downloading
                                            text: modelData.progress + "%"
                                            color: root.t.accent
                                            font.pixelSize: 12
                                            font.weight: Font.DemiBold
                                        }
                                        Rectangle {
                                            visible: modelData.installed && !modelData.downloading
                                            implicitWidth: installedLabel.implicitWidth + 18
                                            implicitHeight: 24
                                            radius: 12
                                            color: root.t.badgeBg
                                            Text {
                                                id: installedLabel
                                                anchors.centerIn: parent
                                                text: "✓ Installed"
                                                color: root.t.badgeText
                                                font.pixelSize: 10
                                                font.weight: Font.DemiBold
                                            }
                                        }
                                        GlassButton {
                                            objectName: "packActionButton"
                                            visible: modelData.downloading
                                            theme: root.t
                                            text: "Cancel"
                                            kind: "secondary"
                                            Accessible.name: "Cancel download of " + modelData.label
                                            onClicked: appBackend.cancelDownload(modelData.name)
                                        }
                                        GlassButton {
                                            objectName: "packActionButton"
                                            visible: modelData.installed && !modelData.downloading
                                            theme: root.t
                                            text: "Remove"
                                            kind: "secondary"
                                            Accessible.name: "Remove " + modelData.label
                                            onClicked: appBackend.removePack(modelData.name)
                                        }
                                        GlassButton {
                                            objectName: "packActionButton"
                                            visible: !modelData.installed && !modelData.downloading
                                            theme: root.t
                                            text: "Download"
                                            kind: "primary"
                                            Accessible.name: "Download " + modelData.label
                                            onClicked: appBackend.downloadPack(modelData.name)
                                        }
                                    }
                                }
                            }
                        }

                        Text {
                            visible: root.visiblePacks.length === 0
                            Layout.fillWidth: true
                            text: "No language packs match your search."
                            color: root.t.textMuted
                            font.pixelSize: 13
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.WordWrap
                            topPadding: 24
                            bottomPadding: 24
                        }

                        Text {
                            Layout.fillWidth: true
                            text: "Downloads are fetched from huggingface.co/TelegramMessenger/TinyASR at revision "
                                + appBackend.revision + ". Each archive is checked against its pinned SHA-256 before it is decompressed into "
                                + appBackend.modelsDir + ". Removing a pack deletes only its .tzf file; the VAD model stays installed."
                            color: root.t.textMuted
                            font.pixelSize: 11
                            wrapMode: Text.WrapAnywhere
                            lineHeight: 1.25
                            bottomPadding: 8
                        }
                    }
                }

                // ---------- Meetings ----------
                ScrollView {
                    id: meetingsPage
                    objectName: "meetingsPage"
                    anchors.fill: parent
                    visible: root.page === "meetings"
                    clip: true
                    contentWidth: availableWidth
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded

                    ColumnLayout {
                        width: meetingsPage.availableWidth - 8
                        spacing: 14
                        GlassCard {
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: meetingsIntro.implicitHeight + 40
                            ColumnLayout {
                                id: meetingsIntro
                                anchors.fill: parent
                                anchors.margins: 20
                                spacing: 10
                                Text {
                                    text: "Meeting Mode"
                                    color: root.t.textPrimary
                                    font.pixelSize: 20
                                    font.weight: Font.DemiBold
                                }
                                Text {
                                    text: "Record your microphone together with one application or all system audio. Meetings are saved as folders containing audio and Markdown transcripts. Recording and dictation cannot capture at the same time."
                                    color: root.t.textSecondary
                                    font.pixelSize: 13
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                                Button {
                                    text: "Open Meetings"
                                    onClicked: appBackend.openMeetings()
                                    Accessible.name: "Open Meetings"
                                }
                                Text {
                                    text: "Output folder, audio retention, maximum duration and the independent local-LLM correction settings are inside Meetings → Settings."
                                    color: root.t.textMuted
                                    font.pixelSize: 12
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                            }
                        }
                    }
                }

                // ---------- About ----------
                ScrollView {
                    id: aboutPage
                    objectName: "aboutPage"
                    anchors.fill: parent
                    visible: root.page === "about"
                    clip: true
                    contentWidth: availableWidth
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded

                    ColumnLayout {
                        width: aboutPage.availableWidth - 8
                        spacing: 14

                        GlassCard {
                            id: aboutHeroCard
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: aboutHeroLayout.implicitHeight + 44
                            GridLayout {
                                id: aboutHeroLayout
                                anchors.fill: parent
                                anchors.margins: 22
                                columns: root.narrowContent ? 1 : 2
                                columnSpacing: 20
                                rowSpacing: 12
                                Rectangle {
                                    Layout.preferredWidth: 84
                                    Layout.preferredHeight: 84
                                    Layout.alignment: root.narrowContent
                                        ? Qt.AlignHCenter : Qt.AlignVCenter
                                    radius: 22
                                    color: "transparent"
                                    clip: true
                                    Rectangle {
                                        anchors.fill: parent
                                        radius: 22
                                        color: root.t.accent
                                        visible: !aboutLogo.visible
                                        Text {
                                            anchors.centerIn: parent
                                            text: "V"
                                            color: root.t.textOnAccent
                                            font.pixelSize: 42
                                            font.weight: Font.Bold
                                        }
                                    }
                                    Image {
                                        id: aboutLogo
                                        objectName: "aboutLogoImage"
                                        anchors.fill: parent
                                        source: appBackend.logoUrl !== "" ? appBackend.logoUrl : root.defaultLogoUrl
                                        sourceSize.width: 184
                                        sourceSize.height: 184
                                        fillMode: Image.PreserveAspectFit
                                        cache: false
                                        smooth: true
                                        visible: status === Image.Ready
                                    }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 10
                                        Text {
                                            text: "VoxPop"
                                            color: root.t.textPrimary
                                            font.pixelSize: 27
                                            font.weight: Font.Bold
                                        }
                                        Rectangle {
                                            Layout.preferredWidth: versionBadge.implicitWidth + 16
                                            Layout.preferredHeight: 22
                                            radius: 11
                                            color: root.t.accentSoft
                                            border.width: 1
                                            border.color: root.t.accentBorder
                                            Text {
                                                id: versionBadge
                                                anchors.centerIn: parent
                                                text: "v" + appBackend.appVersion
                                                color: root.t.accent
                                                font.pixelSize: 10
                                                font.weight: Font.DemiBold
                                            }
                                        }
                                        Item { Layout.fillWidth: true }
                                    }
                                    Text {
                                        text: "Speak naturally. Let VoxPop handle the typing."
                                        color: root.t.textPrimary
                                        font.pixelSize: 14
                                        font.weight: Font.DemiBold
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                    }
                                    Text {
                                        text: "VoxPop is a local-first dictation companion: press a shortcut, speak, and your words appear in the field you were already using."
                                        color: root.t.textSecondary
                                        font.pixelSize: 12
                                        wrapMode: Text.WordWrap
                                        Layout.fillWidth: true
                                    }
                                }
                            }
                        }

                        GlassCard {
                            id: highlightsCard
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: highlightsLayout.implicitHeight + 36
                            ColumnLayout {
                                id: highlightsLayout
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 12
                                Text {
                                    text: "Why you will like it"
                                    color: root.t.textPrimary
                                    font.pixelSize: 15
                                    font.weight: Font.DemiBold
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                }
                                GridLayout {
                                    Layout.fillWidth: true
                                    columns: root.narrowContent ? 1 : 2
                                    columnSpacing: 20
                                    rowSpacing: 14
                                    Repeater {
                                        model: [
                                            {
                                                glyph: "✦",
                                                title: "Speak, don't type",
                                                body: "Press your shortcut, talk naturally, and keep your train of thought moving."
                                            },
                                            {
                                                glyph: "●",
                                                title: "Private by default",
                                                body: "Local TinyASR transcription runs on this machine, so your voice stays close to you."
                                            },
                                            {
                                                glyph: "文",
                                                title: "38 languages",
                                                body: "Install only the packs you need. Each dictation session uses one active language."
                                            },
                                            {
                                                glyph: "✓",
                                                title: "Verified model packs",
                                                body: "Every TinyASR model download is checked before it is installed."
                                            },
                                            {
                                                glyph: "☁",
                                                title: "Cloud when you choose",
                                                body: "Optionally connect an OpenAI-compatible endpoint if you prefer cloud transcription."
                                            },
                                            {
                                                glyph: "◐",
                                                title: "Quietly polished",
                                                body: "A compact recording overlay and a clean, responsive interface in light and dark themes."
                                            }
                                        ]
                                        delegate: RowLayout {
                                            Layout.fillWidth: true
                                            Layout.alignment: Qt.AlignTop
                                            spacing: 10
                                            Rectangle {
                                                Layout.preferredWidth: 28
                                                Layout.preferredHeight: 28
                                                Layout.alignment: Qt.AlignTop
                                                radius: 9
                                                color: root.t.accentSoft
                                                border.width: 1
                                                border.color: root.t.accentBorder
                                                Text {
                                                    anchors.centerIn: parent
                                                    text: modelData.glyph
                                                    color: root.t.accent
                                                    font.pixelSize: 12
                                                    font.weight: Font.Bold
                                                }
                                            }
                                            ColumnLayout {
                                                Layout.fillWidth: true
                                                spacing: 2
                                                Text {
                                                    text: modelData.title
                                                    color: root.t.textPrimary
                                                    font.pixelSize: 13
                                                    font.weight: Font.DemiBold
                                                    Layout.fillWidth: true
                                                    wrapMode: Text.WordWrap
                                                }
                                                Text {
                                                    text: modelData.body
                                                    color: root.t.textSecondary
                                                    font.pixelSize: 11
                                                    lineHeight: 1.2
                                                    Layout.fillWidth: true
                                                    wrapMode: Text.WordWrap
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        GlassCard {
                            id: aboutFooterCard
                            theme: root.t
                            Layout.fillWidth: true
                            implicitHeight: aboutFooterLayout.implicitHeight + 36
                            ColumnLayout {
                                id: aboutFooterLayout
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 8
                                Text {
                                    text: "Made for calm, focused work"
                                    color: root.t.textPrimary
                                    font.pixelSize: 15
                                    font.weight: Font.DemiBold
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                }
                                Text {
                                    text: "VoxPop is open source under the MIT license. It pairs TinyASR speech recognition with a lightweight Qt interface that stays out of your way while you write."
                                    color: root.t.textSecondary
                                    font.pixelSize: 12
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                            }
                        }
                    }
                }
            }

            // Shared status strip.
            Rectangle {
                id: statusBar
                objectName: "statusBar"
                visible: appBackend.status.length > 0
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? statusContent.implicitHeight + 20 : 0
                implicitHeight: visible ? statusContent.implicitHeight + 20 : 0
                radius: 10
                color: root.statusBackground()
                border.width: 1
                border.color: appBackend.statusKind === "error"
                    ? root.t.dangerBorder
                    : (appBackend.statusKind === "success" ? root.t.successBorder : root.t.divider)

                RowLayout {
                    id: statusContent
                    x: 12
                    y: 10
                    width: parent.width - 24
                    spacing: 8
                    Text {
                        text: root.statusGlyph()
                        color: root.statusColor()
                        font.pixelSize: 12
                        font.weight: Font.Bold
                        Layout.alignment: Qt.AlignTop
                    }
                    Text {
                        text: appBackend.status
                        color: root.statusColor()
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                        Accessible.role: Accessible.StaticText
                        Accessible.name: appBackend.status
                    }
                }
            }
        }
    }
}
