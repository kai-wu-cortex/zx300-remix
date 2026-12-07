// SPDX-License-Identifier: MIT
// Compact, authored delegate for Sony's plain track browser. The original
// model, navigation, context menu and ListView continue to own all actions.
import QtQuick 2.3
Item {
    id: adapter
    objectName: "ZX300SonyTrackRows"
    visible: false
    property var view: null
    property var page: null
    property var originalDelegate: null
    property string fontFamily: ""
    property int titleSize: 28
    property int detailSize: 24
    property int artistSize: 22
    property string unknownText: "未知"
    property color foreground: "white"
    property color secondary: "#999999"
    property color highResolution: "#cabd7c"
    property bool installed: false
    function install(list, screen) {
        if(installed || !list || !screen || typeof screen.touchListAt!=="function" || typeof screen.createContextMenu!=="function" || typeof screen.setScrollPositionResume!=="function")return false;
        view=list;page=screen;originalDelegate=list.delegate;
        list.delegate=rows;installed=true;return true;
    }
    function uninstall() {
        if(installed && view && view.delegate===rows)view.delegate=originalDelegate;
        installed=false;view=null;page=null;originalDelegate=null;
    }
    Component.onDestruction: uninstall()
    Component {
        id: rows
        Item {
            id: row
            objectName: "ZX300SonyTrackRow"
            width: adapter.view ? adapter.view.width : 480
            height: 85
            property bool ready: !!IsExistContentsCacheRole
            property string title: ready ? (NameQstringRole || adapter.unknownText) : ""
            function menu() {
                if(!ready || !adapter.page)return;
                adapter.page.setScrollPositionResume();
                adapter.page.createContextMenu(index,title);
            }
            Rectangle {anchors.fill:parent;visible:hit.pressed;color:"#303030"}
            Text {
                x:20;y:8;width:row.width-168;height:36
                text:row.title;color:adapter.foreground
                font.family:adapter.fontFamily;font.pixelSize:adapter.titleSize;font.weight:Font.Light
                verticalAlignment:Text.AlignVCenter
                elide:Text.ElideRight;maximumLineCount:1
            }
            Text {
                x:row.width-148;y:8;width:80;height:36
                text:row.ready ? (CodecUint32Role || adapter.unknownText) : ""
                color:row.ready && IsHighResolutionRole ? adapter.highResolution : adapter.foreground
                font.family:adapter.fontFamily;font.pixelSize:adapter.detailSize;font.weight:Font.Light
                horizontalAlignment:Text.AlignRight;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight
            }
            Text {
                x:20;y:44;width:row.width-168;height:32
                text:row.ready ? (AdditionalTextQstringRole || adapter.unknownText) : ""
                color:adapter.secondary
                font.family:adapter.fontFamily;font.pixelSize:adapter.artistSize;font.weight:Font.Light
                verticalAlignment:Text.AlignVCenter
                elide:Text.ElideRight;maximumLineCount:1
            }
            Text {
                x:row.width-148;y:44;width:80;height:32
                text:row.ready ? TrackDurationUint32Role : "";color:adapter.secondary
                font.family:adapter.fontFamily;font.pixelSize:adapter.detailSize;font.weight:Font.Light
                horizontalAlignment:Text.AlignRight;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight
            }
            // An ordinary text glyph avoids loading an image for every row.
            Text {
                x:row.width-66;y:0;width:66;height:84;text:"…";color:adapter.secondary
                font.family:adapter.fontFamily;font.pixelSize:30
                horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
            }
            Rectangle {y:84;width:parent.width;height:1;color:"#333333"}
            MouseArea {
                id:hit;objectName:"ZX300TrackHit";anchors.fill:parent
                property bool moved:false
                property real firstX:0
                property real firstY:0
                onPressed:{moved=false;firstX=mouse.x;firstY=mouse.y;if(adapter.view)adapter.view.setFirstPressedYPosition(mouse.y);}
                onPositionChanged:{if(Math.abs(mouse.x-firstX)>5||Math.abs(mouse.y-firstY)>5)moved=true;if(adapter.view && adapter.view.need_edge_detect)adapter.view.movingYPosition(mouse.y);}
                onReleased:if(adapter.view)adapter.view.onReleasedEvent();
                onCanceled:if(adapter.view)adapter.view.onReleasedEvent();
                onClicked:{if(row.ready&&!moved){if(mouse.x>=row.width-84)row.menu();else adapter.page.touchListAt(index,row.title);}}
                onPressAndHold:if(!moved)row.menu();
            }
        }
    }
}
