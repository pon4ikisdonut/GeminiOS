import QtQuick
import org.kde.plasma.plasma5support as Plasma5Support
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PlasmaComponents

PlasmoidItem {
    id: root
    property string aiMode: "Gemini Cloud"
    property color dotColor: "#B2C5FF"
    property string cloudModel: "gemini-3.5-flash-lite"

    Plasma5Support.DataSource {
        id: status
        engine: "executable"
        connectedSources: ["gemini status"]
        interval: 15000
        onNewData: function(source, data) {
            try {
                const result = JSON.parse(data.stdout)
                if (result.ok === false) throw Error()
                const cloud = result.cloud_configured
                const local = result.fallback_enabled
                root.aiMode = cloud ? "Gemini Cloud" : local ? "Gemma Local" : "Setup AI"
                root.dotColor = cloud ? "#B2C5FF" : local ? "#93DAC9" : "#FBBC05"
                root.cloudModel = cloud ? result.cloud_model : local ? result.fallback_model : "Super+G"
            } catch (e) {
                root.aiMode = "AI Offline"
                root.dotColor = "#FFB4AB"
                root.cloudModel = "geminid"
            }
        }
    }

    // ChromeOS Material Design 3 Pill Representation
    compactRepresentation: Item {
        id: compactItem
        implicitWidth: pillRect.width
        implicitHeight: 34

        Layout.minimumWidth: pillRect.width
        Layout.preferredWidth: pillRect.width
        Layout.maximumWidth: pillRect.width
        Layout.preferredHeight: 34
        Layout.alignment: Qt.AlignVCenter

        Rectangle {
            id: pillRect
            anchors.centerIn: parent
            width: contentRow.implicitWidth + 24
            height: 32
            radius: 16
            color: mouseArea.containsMouse ? "#2C313C" : "#232634"
            border.color: mouseArea.containsMouse ? root.dotColor : "#3D434F"
            border.width: 1

            Behavior on color { ColorAnimation { duration: 150 } }
            Behavior on border.color { ColorAnimation { duration: 150 } }

            RowLayout {
                id: contentRow
                anchors.centerIn: parent
                spacing: 7

                // Glowing AI status indicator dot
                Rectangle {
                    width: 8
                    height: 8
                    radius: 4
                    color: root.dotColor
                    Layout.alignment: Qt.AlignVCenter
                }

                // AI Mode Label (auto-sized, zero overflow)
                Text {
                    id: modeText
                    text: root.aiMode
                    color: "#E5E6F3"
                    font.family: "Roboto"
                    font.pixelSize: 12
                    font.weight: Font.Medium
                    verticalAlignment: Text.AlignVCenter
                    Layout.alignment: Qt.AlignVCenter
                }
            }

            MouseArea {
                id: mouseArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.expanded = !root.expanded
            }
        }
    }

    // Material 3 Dark Floating Card
    fullRepresentation: Rectangle {
        Layout.preferredWidth: 320
        Layout.preferredHeight: 180
        color: "#1A1C26"
        radius: 20
        border.color: "#353945"
        border.width: 1

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 18
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 10

                Rectangle {
                    width: 32
                    height: 32
                    radius: 16
                    color: "#282C37"

                    Text {
                        anchors.centerIn: parent
                        text: "✦"
                        color: root.dotColor
                        font.pixelSize: 16
                    }
                }

                ColumnLayout {
                    spacing: 2
                    Text {
                        text: "GeminiOS System AI"
                        font.family: "Roboto"
                        font.bold: true
                        font.pixelSize: 14
                        color: "#E5E6F3"
                    }
                    Text {
                        text: root.aiMode + " (" + root.cloudModel + ")"
                        font.family: "Roboto"
                        font.pixelSize: 12
                        color: root.dotColor
                    }
                }
            }

            Text {
                text: "Global shortcut: Super+G to invoke Spotlight AI & Agent Mode.\nRun 'gemini <query>' in Konsole for instant answers."
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
                font.family: "Roboto"
                font.pixelSize: 12
                color: "#C4C6D0"
                lineHeight: 1.3
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignRight
                spacing: 8

                Rectangle {
                    width: 110
                    height: 32
                    radius: 16
                    color: refreshArea.containsMouse ? "#3A3F4D" : "#2A2E38"

                    Text {
                        anchors.centerIn: parent
                        text: "Check Status"
                        font.family: "Roboto"
                        font.pixelSize: 12
                        color: "#E5E6F3"
                    }

                    MouseArea {
                        id: refreshArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { status.disconnectSource("gemini status"); status.connectSource("gemini status") }
                    }
                }
            }
        }
    }
}
