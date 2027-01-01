import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Window {
    id: root
    width: 1040
    height: 760
    minimumWidth: 720
    minimumHeight: 520
    visible: false
    title: "VoxPop Meetings"
    color: t.windowTop
    property var t: meetingBackend.themeTokens()
    property string page: "meeting"
    property var sources: []
    property var current: ({})
    property var segments: []
    property var speakers: []
    property var historyRows: []
    property string message: ""
    property var selectedSegment: null
    property var deleteTarget: null
    property var deleteFiles: []
    property bool hasLlmKey: false

    function refresh() {
        var value = meetingBackend.current()
        current = value || {}
        segments = current.segments || []
        speakers = current.speakers || []
    }
    function refreshSources() {
        sources = meetingBackend.sources()
        var labels = []
        for (var i = 0; i < sources.length; ++i) labels.push(sources[i].label)
        sourceBox.model = labels
        sourceBox.currentIndex = -1
    }
    function refreshHistory() {
        historyRows = meetingBackend.history(searchField.text, statusBox.currentText === "All statuses" ? "" : statusBox.currentText, langBox.currentText === "All languages" ? "" : langBox.currentText)
    }
    function elapsed(ms) {
        var s = Math.floor((ms || 0) / 1000)
        var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60
        return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m + ":" + (sec < 10 ? "0" : "") + sec
    }
    function openSegment(segment) {
        selectedSegment = segment
        editText.text = segment.text
        reassignBox.model = speakers.map(function (s) { return s.name })
        var index = 0
        for (var i = 0; i < speakers.length; ++i) if (speakers[i].id === segment.speaker_id) index = i
        reassignBox.currentIndex = index
        segmentDialog.open()
    }
    function saveSegment() {
        if (!selectedSegment) return
        var target = speakers[reassignBox.currentIndex]
        var speakerId = target ? target.id : selectedSegment.speaker_id
        if (meetingBackend.updateSegment(selectedSegment.id, editText.text, speakerId || "", selectedSegment.revision))
            segmentDialog.close()
    }
    function statusKind(status) {
        if (status === "Failed") return "danger"
        if (status === "Completed") return "success"
        if (status === "Awaiting Approval") return "warning"
        return "neutral"
    }

    Connections {
        target: meetingBackend
        function onChanged() { root.refresh(); if (root.page === "history") root.refreshHistory() }
        function onSourcesChanged() { root.refreshSources() }
        function onHistoryChanged() { if (root.page === "history") root.refreshHistory() }
        function onMessage(text) { root.message = text; messageTimer.restart() }
    }
    Timer { id: messageTimer; interval: 7000; onTriggered: root.message = "" }
    Timer { id: elapsedTimer; interval: 500; repeat: true; running: root.current.recording === true
        onTriggered: { if (root.current.recording) elapsedLabel.text = "●  Recording    " + root.elapsed(meetingBackend.elapsedMs()) } }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 14
        Rectangle {
            Layout.preferredWidth: 196
            Layout.fillHeight: true
            radius: 16
            color: t.sidebar
            border.width: 1
            border.color: t.sidebarBorder
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 8
                Text { text: "VoxPop"; color: t.textPrimary; font.pixelSize: 22; font.bold: true }
                Text { text: "Meetings"; color: t.textMuted; font.pixelSize: 13; Layout.bottomMargin: 12 }
                Repeater {
                    model: [ { id: "meeting", label: "Meeting" }, { id: "history", label: "History" }, { id: "settings", label: "Settings" } ]
                    delegate: Button {
                        Layout.fillWidth: true
                        text: modelData.label
                        highlighted: root.page === modelData.id
                        onClicked: {
                            root.page = modelData.id
                            if (modelData.id === "history") root.refreshHistory()
                            if (modelData.id === "settings") root.loadSettings()
                            if (modelData.id === "meeting" && root.current.recording !== true) root.refreshSources()
                        }
                        Accessible.name: modelData.label
                    }
                }
                Item { Layout.fillHeight: true }
                Text { text: "Recordings and transcripts stay on this computer."; color: t.textMuted; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: 16
            color: t.card
            border.width: 1
            border.color: t.cardBorder
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 24
                spacing: 12

                // ---------------- New / live / review ----------------
                ColumnLayout {
                    visible: root.page === "meeting"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 12
                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: root.current.recording ? "Meeting recording" : (root.current.id ? "Meeting transcript" : "New meeting")
                            color: t.textPrimary; font.pixelSize: 24; font.bold: true; Layout.fillWidth: true
                        }
                        Button { visible: !!root.current.id && !root.current.recording; text: "New meeting"; onClicked: { meetingBackend.newMeeting(); root.refresh(); root.refreshSources() } }
                    }
                    Text { visible: !!root.message; text: root.message; color: t.warning; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                    Text { text: "Record microphone and meeting audio. Nothing is inserted into other apps."; visible: !root.current.id; color: t.textMuted; wrapMode: Text.WordWrap; Layout.fillWidth: true }

                    ColumnLayout {
                        visible: !root.current.id
                        Layout.fillWidth: true
                        spacing: 10
                        Text { text: "Language"; color: t.textSecondary; font.weight: Font.DemiBold }
                        ComboBox {
                            id: languageBox
                            Layout.preferredWidth: 280
                            model: ["English (en)", "Persian (fa)"]
                            Accessible.name: "Meeting language"
                        }
                        Text { text: "Meeting audio source (microphone is included automatically)"; color: t.textSecondary; font.weight: Font.DemiBold; Layout.topMargin: 8 }
                        RowLayout {
                            ComboBox {
                                id: sourceBox
                                Layout.fillWidth: true
                                Layout.maximumWidth: 520
                                Accessible.name: "Application or audio source"
                            }
                            Button { text: "Refresh"; onClicked: root.refreshSources() }
                        }
                        Text {
                            visible: sourceBox.count === 0
                            text: "No meeting audio source is available. Refresh, or check microphone and system-audio access."
                            color: t.warning; wrapMode: Text.WordWrap; Layout.fillWidth: true
                        }
                        Text {
                            visible: sourceBox.count > 0
                            text: "Applications are listed only while they are playing audio. The selection is not remembered for the next meeting."
                            color: t.textMuted; font.pixelSize: 12; wrapMode: Text.WordWrap; Layout.fillWidth: true
                        }
                        Button {
                            text: "Start recording"
                            enabled: sourceBox.currentIndex >= 0
                            Layout.topMargin: 12
                            Layout.preferredWidth: 180
                            onClicked: meetingBackend.startMeeting(languageBox.currentIndex === 1 ? "fa" : "en", sourceBox.currentIndex)
                            Accessible.name: "Start meeting recording"
                        }
                    }

                    RowLayout {
                        visible: root.current.recording === true
                        Layout.fillWidth: true
                        Text { id: elapsedLabel; text: "●  Recording    " + root.elapsed(root.current.duration_ms); color: t.accent; font.pixelSize: 18; font.bold: true; Layout.fillWidth: true }
                        Button { text: "Stop"; enabled: !root.current.stopping; onClicked: meetingBackend.stopMeeting(); Accessible.name: "Stop meeting recording" }
                    }
                    Text {
                        visible: !!root.current.attention
                        text: root.current.attention || ""
                        color: t.warning; wrapMode: Text.WordWrap; Layout.fillWidth: true
                    }
                    Text {
                        visible: !!root.current.id && !root.current.recording
                        text: (root.current.status || "") + "  ·  " + (root.current.language_name || "") + "  ·  " + root.elapsed(root.current.duration_ms)
                        color: t.textSecondary
                    }

                    // Speaker consolidation controls (shown only when at least two speakers exist).
                    RowLayout {
                        visible: !!root.current.id && root.speakers.length > 0 && !root.current.recording
                        Layout.fillWidth: true
                        Text { text: "Speakers"; color: t.textSecondary; font.weight: Font.DemiBold }
                        ComboBox { id: speakerRenameBox; Layout.fillWidth: true; model: root.speakers.map(function (s) { return s.name }) }
                        Button {
                            text: "Rename"
                            onClicked: {
                                var speaker = root.speakers[speakerRenameBox.currentIndex]
                                if (speaker) { renameSpeakerId = speaker.id; renameField.text = speaker.name; speakerDialog.open() }
                            }
                        }
                        ComboBox { id: mergeFromBox; Layout.fillWidth: true; model: root.speakers.map(function (s) { return s.name }) }
                        ComboBox { id: mergeIntoBox; Layout.fillWidth: true; model: root.speakers.map(function (s) { return s.name }) }
                        Button {
                            text: "Merge duplicate"
                            onClicked: {
                                var a = root.speakers[mergeFromBox.currentIndex], b = root.speakers[mergeIntoBox.currentIndex]
                                if (a && b && a.id !== b.id) meetingBackend.mergeSpeakers(a.id, b.id)
                            }
                        }
                    }

                    ListView {
                        id: transcriptList
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 8
                        model: root.segments
                        ScrollBar.vertical: ScrollBar {}
                        delegate: Rectangle {
                            width: transcriptList.width - 18
                            height: segmentColumn.implicitHeight + 20
                            radius: 10
                            color: t.field
                            border.width: 1
                            border.color: t.fieldBorder
                            ColumnLayout {
                                id: segmentColumn
                                anchors.fill: parent
                                anchors.margins: 10
                                spacing: 3
                                RowLayout {
                                    Text { text: modelData.speaker || "Speaker"; color: t.accent; font.weight: Font.DemiBold }
                                    Text { visible: modelData.overlap; text: "overlapping speech"; color: t.warning; font.pixelSize: 11 }
                                    Item { Layout.fillWidth: true }
                                    Button { text: "Edit"; onClicked: root.openSegment(modelData); Accessible.name: "Edit transcript segment" }
                                }
                                Text { text: modelData.text; color: t.textPrimary; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            }
                        }
                    }
                    Text { visible: !!root.current.id && root.segments.length === 0; text: "The live transcript appears here as speech is recognised. Processing may lag behind recording; audio continues to be saved."; color: t.textMuted; wrapMode: Text.WordWrap; Layout.fillWidth: true }

                    // Correction preview: never applied until the user approves it.
                    Rectangle {
                        visible: !!root.current.proposal && root.current.proposal.items && root.current.proposal.items.length > 0
                        Layout.fillWidth: true
                        Layout.preferredHeight: 190
                        radius: 12; color: t.warningSoft; border.width: 1; border.color: t.warning
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: 12
                            Text { text: "Correction preview — Meeting.md has not changed yet"; color: t.warning; font.bold: true }
                            ListView {
                                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                                model: root.current.proposal && root.current.proposal.items ? root.current.proposal.items : []
                                delegate: Text {
                                    width: parent ? parent.width : 0
                                    text: modelData.before + "\n→ " + modelData.after
                                    color: t.textPrimary; wrapMode: Text.WordWrap; elide: Text.ElideRight; maximumLineCount: 4
                                }
                            }
                            RowLayout {
                                Button { text: "Approve correction"; onClicked: meetingBackend.approveCorrection([]) }
                                Button { text: "Reject"; onClicked: meetingBackend.rejectCorrection() }
                            }
                        }
                    }
                    RowLayout {
                        visible: !!root.current.id && !root.current.recording && root.segments.length > 0
                        Button { text: "Correct transcript"; enabled: root.current.status !== "LLM Correction" && root.current.status !== "Awaiting Approval"; onClicked: meetingBackend.requestCorrection() }
                        Button { visible: root.current.status === "Failed" && root.current.stages && (root.current.stages.transcription || {}).state === "failed"; text: "Retry transcription"; onClicked: meetingBackend.retryProcessing() }
                        Button { visible: root.current.status === "Failed" && root.current.stages && (root.current.stages.correction || {}).state === "failed"; text: "Retry correction"; onClicked: meetingBackend.requestCorrection() }
                    }
                }

                // ---------------- History ----------------
                ColumnLayout {
                    visible: root.page === "history"
                    Layout.fillWidth: true; Layout.fillHeight: true
                    RowLayout {
                        Text { text: "Meeting history"; color: t.textPrimary; font.pixelSize: 24; font.bold: true; Layout.fillWidth: true }
                        Button { text: "Refresh"; onClicked: root.refreshHistory() }
                    }
                    RowLayout {
                        TextField { id: searchField; Layout.fillWidth: true; placeholderText: "Search transcripts and titles"; onAccepted: root.refreshHistory() }
                        ComboBox { id: statusBox; model: ["All statuses", "Recording", "Transcribing", "Speaker Detection", "LLM Correction", "Awaiting Approval", "Completed", "Failed"]; onActivated: root.refreshHistory() }
                        ComboBox { id: langBox; model: ["All languages", "en", "fa"]; onActivated: root.refreshHistory() }
                    }
                    ListView {
                        Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 8
                        model: root.historyRows
                        ScrollBar.vertical: ScrollBar {}
                        delegate: Rectangle {
                            width: parent ? parent.width - 16 : 0
                            height: 104; radius: 10; color: t.field; border.width: 1; border.color: t.fieldBorder
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 10; spacing: 4
                                RowLayout {
                                    Text { text: modelData.title; color: t.textPrimary; font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight }
                                    Text { text: modelData.status; color: modelData.status === "Failed" ? t.danger : (modelData.status === "Completed" ? t.success : t.warning); font.weight: Font.DemiBold }
                                }
                                Text { text: modelData.date + "  ·  " + modelData.duration + "  ·  " + modelData.language + "  ·  " + modelData.segments + " segments"; color: t.textMuted }
                                RowLayout {
                                    Button { text: "Open"; onClicked: { if (meetingBackend.openSession(modelData.path)) { root.page = "meeting"; root.refresh() } } }
                                    Button { text: "Rename"; onClicked: { renamePath = modelData.path; renameMeetingField.text = modelData.title; renameMeetingDialog.open() } }
                                    Button { text: "Reveal folder"; onClicked: meetingBackend.reveal(modelData.path) }
                                    Button { text: "Delete"; onClicked: {
                                        var info = meetingBackend.deletionInfo(modelData.path)
                                        root.deleteTarget = modelData.path; root.deleteFiles = info.files || []
                                        if (info.ok) deleteDialog.open()
                                        else if (info.error) { root.message = info.error; messageTimer.restart() }
                                    } }
                                }
                            }
                        }
                    }
                    Text { visible: root.historyRows.length === 0; text: "No meetings match these filters."; color: t.textMuted }
                }

                // ---------------- Settings ----------------
                ScrollView {
                    visible: root.page === "settings"
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true
                    ColumnLayout {
                        width: parent.width - 20
                        spacing: 10
                        Text { text: "Meeting settings"; color: t.textPrimary; font.pixelSize: 24; font.bold: true }
                        Text { text: "Output folder"; color: t.textSecondary }
                        TextField { id: outputField; Layout.fillWidth: true; Accessible.name: "Meeting output folder" }
                        CheckBox { id: retainBox; text: "Keep original audio after processing"; Accessible.name: "Retain meeting audio" }
                        Text { text: "Maximum duration (minutes). Recording warns but never stops at this limit."; color: t.textSecondary; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        SpinBox { id: durationBox; from: 1; to: 1440; editable: true; Layout.preferredWidth: 180 }
                        Text { text: "Correction is a separate, optional LLM step. These settings are independent of dictation."; color: t.textMuted; wrapMode: Text.WordWrap; Layout.fillWidth: true; Layout.topMargin: 10 }
                        CheckBox { id: llmEnabledBox; text: "Run LLM correction automatically after transcription"; Accessible.name: "Automatic LLM correction" }
                        TextField { id: llmUrlField; Layout.fillWidth: true; placeholderText: "API base URL, for example http://localhost:11434/v1"; Accessible.name: "Local LLM API base URL" }
                        TextField { id: llmModelField; Layout.fillWidth: true; placeholderText: "Model name"; Accessible.name: "LLM model name" }
                        TextField { id: llmKeyField; Layout.fillWidth: true; echoMode: TextInput.Password; placeholderText: "API key (optional; leave blank to keep existing)"; Accessible.name: "Optional LLM API key" }
                        Text { text: root.hasLlmKey ? "An LLM API key is saved in the environment file." : "No LLM API key is saved."; color: t.textMuted; font.pixelSize: 12 }
                        RowLayout {
                            Text { text: "Timeout (seconds)"; color: t.textSecondary }
                            SpinBox { id: llmTimeoutBox; from: 5; to: 900; editable: true }
                            Text { text: "Connect timeout"; color: t.textSecondary }
                            SpinBox { id: llmConnectTimeoutBox; from: 1; to: 120; editable: true }
                            Button { text: "Clear saved key"; onClicked: {
                                if (meetingBackend.clearLlmKey()) {
                                    // Refresh only key state so unsaved edits in
                                    // the other fields are preserved.
                                    root.hasLlmKey = meetingBackend.settings().has_llm_key === true
                                    llmKeyField.text = ""
                                    root.message = "Saved LLM API key cleared."
                                    messageTimer.restart()
                                }
                            } }
                        }
                        Text { text: "Correction instructions"; color: t.textSecondary }
                        TextArea { id: llmPromptField; Layout.fillWidth: true; Layout.preferredHeight: 120; wrapMode: TextEdit.Wrap; Accessible.name: "Correction instructions" }
                        Button { text: "Save meeting settings"; onClicked: {
                            var ok = meetingBackend.saveSettings({
                                "output_dir": outputField.text,
                                "retain_audio": retainBox.checked,
                                "max_duration_minutes": durationBox.value,
                                "llm_enabled": llmEnabledBox.checked,
                                "llm_url": llmUrlField.text,
                                "llm_model": llmModelField.text,
                                "llm_prompt": llmPromptField.text,
                                "llm_timeout": llmTimeoutBox.value,
                                "llm_connect_timeout": llmConnectTimeoutBox.value
                            }, llmKeyField.text)
                            if (ok) {
                                root.loadSettings()
                                root.message = "Meeting settings saved."
                                messageTimer.restart()
                            }
                        } }
                    }
                }
            }
        }
    }

    // -------- dialogs --------
    property string renameSpeakerId: ""
    property string renamePath: ""
    Dialog {
        id: segmentDialog
        title: "Edit transcript segment"; modal: true; standardButtons: Dialog.NoButton
        anchors.centerIn: parent; width: 560
        ColumnLayout {
            anchors.fill: parent; spacing: 8
            TextArea { id: editText; Layout.fillWidth: true; Layout.preferredHeight: 120; wrapMode: TextEdit.Wrap; Accessible.name: "Segment text" }
            Text { text: "Speaker"; color: t.textSecondary }
            ComboBox { id: reassignBox; Layout.fillWidth: true; Accessible.name: "Segment speaker" }
            RowLayout {
                Button { text: "Save"; onClicked: root.saveSegment() }
                Button { text: "Cancel"; onClicked: segmentDialog.close() }
            }
        }
    }
    Dialog {
        id: speakerDialog
        title: "Rename speaker"; modal: true; standardButtons: Dialog.NoButton
        anchors.centerIn: parent; width: 380
        ColumnLayout {
            anchors.fill: parent; spacing: 8
            TextField { id: renameField; Layout.fillWidth: true; Accessible.name: "Speaker name" }
            RowLayout {
                Button { text: "Save"; onClicked: { if (meetingBackend.renameSpeaker(root.renameSpeakerId, renameField.text)) speakerDialog.close() } }
                Button { text: "Cancel"; onClicked: speakerDialog.close() }
            }
        }
    }
    Dialog {
        id: renameMeetingDialog
        title: "Rename meeting"; modal: true; standardButtons: Dialog.NoButton
        anchors.centerIn: parent; width: 420
        ColumnLayout {
            anchors.fill: parent; spacing: 8
            TextField { id: renameMeetingField; Layout.fillWidth: true; Accessible.name: "Meeting name" }
            RowLayout {
                Button { text: "Save"; onClicked: { if (meetingBackend.renameSession(root.renamePath, renameMeetingField.text)) renameMeetingDialog.close() } }
                Button { text: "Cancel"; onClicked: renameMeetingDialog.close() }
            }
        }
    }
    // Rename path uses a separate field because renameField belongs to speaker renaming.
    Dialog {
        id: deleteDialog
        title: "Delete meeting?"; modal: true; standardButtons: Dialog.NoButton
        anchors.centerIn: parent; width: 520
        ColumnLayout {
            anchors.fill: parent; spacing: 10
            Text { text: "Delete these files permanently?"; color: t.textPrimary; font.bold: true }
            ScrollView {
                Layout.fillWidth: true; Layout.preferredHeight: 180; clip: true
                Column {
                    width: deleteDialog.width - 48
                    Repeater {
                        model: root.deleteFiles
                        Text { text: modelData; color: t.textSecondary; elide: Text.ElideMiddle; width: parent.width }
                    }
                }
            }
            Text { text: "Unlisted files in this folder are never deleted. The folder is removed only if it becomes empty."; color: t.textMuted; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            RowLayout {
                Button { text: "Delete files"; onClicked: { if (meetingBackend.deleteSession(root.deleteTarget)) deleteDialog.close() } }
                Button { text: "Cancel"; onClicked: deleteDialog.close() }
            }
        }
    }
    function loadSettings() {
        var cfg = meetingBackend.settings()
        outputField.text = cfg.output_dir || ""
        retainBox.checked = cfg.retain_audio !== false
        durationBox.value = cfg.max_duration_minutes || 180
        llmEnabledBox.checked = cfg.llm_enabled === true
        llmUrlField.text = cfg.llm_url || ""
        llmModelField.text = cfg.llm_model || ""
        llmPromptField.text = cfg.llm_prompt || ""
        llmTimeoutBox.value = cfg.llm_timeout || 120
        llmConnectTimeoutBox.value = cfg.llm_connect_timeout || 10
        llmKeyField.text = ""
        root.hasLlmKey = cfg.has_llm_key === true
    }
    Component.onCompleted: { refresh(); refreshSources() }
}
