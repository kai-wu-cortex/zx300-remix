// SPDX-License-Identifier: MIT
// Native Sony album model + coverart provider; no AstraPod process or database.
import QtQuick 2.3
Item {
    id: adapter
    objectName: "ZX300SonyAlbumFlow"
    property var view: null
    property var motionOwner: null
    property var page: null
    property var originalDelegate: null
    property bool originalVisible: true
    property bool originalEnabled: true
    property var scrollbars: []
    property bool installed: false
    property bool restoring: false
    property string fontFamily: ""
    property string unknownText: "未知"
    property alias currentIndex: flow.currentIndex
    property alias albumCount: flow.count
    property alias moving: flow.moving
    property alias contentX: flow.contentX
    property int cardSize: 300
    property int step: 156
    // Tests may use local images; production always uses Sony's image provider.
    property string imagePrefix: "image://coverart/"
    property int openedIndex: -1
    property var resumeStore: ({hasSelection:false,index:0,db:0})
    function saveSelection(index) {
        if(!installed || restoring || index<0 || index>=flow.count)return;
        resumeStore.index=index;resumeStore.db=page.update_db_counter||0;resumeStore.hasSelection=true;
    }
    function restoreNativeState() {
        if(!page || !view || flow.count<=0)return;
        // Sony resets its blind/title state on navigation even when the reused
        // model keeps the same count. Reapply its existing non-empty state.
        var states=page.states||[];
        for(var i=0;i<states.length;i++)if(states[i].name==="DataExists"){page.state="DataExists";break;}
    }
    function restoreSelection() {
        if(!installed || !visible || !flow.count || flow.moving)return;
        restoreNativeState();
        restoring=true;
        var index=resumeStore.hasSelection && resumeStore.db===(page.update_db_counter||0)?resumeStore.index:page.selected_index;
        flow.currentIndex=Math.max(0,Math.min(flow.count-1,index));
        flow.positionViewAtIndex(flow.currentIndex,ListView.Center);
        restoring=false;
    }
    Timer {id:restoreSoon;interval:16;onTriggered:adapter.restoreSelection()}
    onVisibleChanged:if(visible)restoreSoon.restart()
    x:0
    y:0
    width: page ? page.width : 480
    height: page ? page.height : 700
    visible: installed && page && page.visible
    enabled: installed && page && page.enabled
    z: 3
    clip: true
    function coverSource(id) {
        return id ? imagePrefix+id+(imagePrefix==="image://coverart/"?"?320?"+(page.update_db_counter||0):"") : "";
    }
    function remember(index) {
        if(!page || !view)return;
        saveSelection(index);
        page.requestUpdateSelectedIndex(index);
        view.positionViewAtIndex(index,ListView.Contain);
        page.setScrollPositionResume();
    }
    function open(index,title) {
        if(!installed || index<0 || index>=flow.count)return;
        remember(index);openedIndex=index;page.touchListAt(index,title);
    }
    function menu(index,title) {
        if(!installed || index<0 || index>=flow.count)return;
        remember(index);page.createContextMenu(index,title);
    }
    function choose(index) {
        if(!flow.count)return;
        flow.currentIndex=Math.max(0,Math.min(flow.count-1,index));
    }
    Rectangle {anchors.fill:parent;color:"#000000"}
    Text {x:20;y:0;height:body.y-2;width:parent.width-40;text:adapter.page&&adapter.page.title?adapter.page.title:"专辑";color:"#eeeeee";font.family:adapter.fontFamily;font.pixelSize:28;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight}
    Rectangle {x:0;y:body.y-2;width:parent.width;height:2;color:"#777777"}
    Item {id:body;x:adapter.view?adapter.view.x:0;y:adapter.view?adapter.view.y:90;width:adapter.view?adapter.view.width:480;height:adapter.view?adapter.view.height:608
    ListView {
        id:flow;objectName:"ZX300AlbumFlowView"
        x:0;y:0;width:parent.width;height:Math.min(430,parent.height-170)
        model:adapter.view ? adapter.view.model : null
        orientation:ListView.Horizontal
        onCountChanged:if(count>0)restoreSoon.restart()
        onModelChanged:restoreSoon.restart()
        onMovementEnded:{if(!restoreSoon.running)adapter.saveSelection(currentIndex);if(adapter.motionOwner)adapter.motionOwner.defer();}
        preferredHighlightBegin:(width-adapter.step)/2
        preferredHighlightEnd:preferredHighlightBegin
        highlightRangeMode:ListView.StrictlyEnforceRange
        snapMode:ListView.SnapToItem
        highlightMoveDuration:240
        highlightMoveVelocity:-1
        // Bound fling travel to avoid outrunning nearby Sony cover metadata.
        flickDeceleration:1800
        maximumFlickVelocity:1200
        boundsBehavior:Flickable.StopAtBounds
        pixelAligned:false
        cacheBuffer:adapter.step*2
        displayMarginBeginning:adapter.cardSize/2
        displayMarginEnd:adapter.cardSize/2
        delegate:Item {
            id:card;objectName:"ZX300AlbumCard"
            width:adapter.step;height:flow.height
            property int albumIndex:index
            property bool ready:!!IsExistContentsCacheRole
            property string albumTitle:ready?(NameQstringRole||adapter.unknownText):"正在读取专辑"
            property string artist:ready?(AdditionalTextQstringRole||""):""
            property string coverId:ready?(MainCoverArtRole||""):""
            // Never query ContentsNumUint32Role here: Sony performs a synchronous
            // album-track lookup on the GUI thread, even after a flick has ended.
            // The native album detail page already owns the track count.
            property real relative:(x+width/2-flow.contentX-flow.width/2)/adapter.step
            property real distance:Math.min(1,Math.abs(relative))
            property string imageUrl:adapter.coverSource(coverId)
            property alias imageStatus:art.status
            // Only reorder at the half-card crossing, not on every pixel.
            z:100-Math.abs(index-flow.currentIndex)
            Item {
                id:plane;x:(card.width-adapter.cardSize)/2;y:48
                width:adapter.cardSize;height:adapter.cardSize
                scale:1-0.14*card.distance
                transform:Rotation {origin.x:plane.width/2;origin.y:plane.height/2;axis.x:0;axis.y:1;axis.z:0;angle:-Math.max(-1,Math.min(1,card.relative))*58}
                Rectangle {anchors.fill:parent;color:"#191919";border.color:"#353535";border.width:1}
                Canvas {
                    anchors.centerIn:parent;width:90;height:90;visible:art.status!==Image.Ready
                    onPaint:{var c=getContext("2d");c.reset();c.strokeStyle="#666666";c.lineWidth=2;c.beginPath();c.arc(45,45,36,0,Math.PI*2);c.stroke();c.beginPath();c.arc(45,45,8,0,Math.PI*2);c.stroke();}
                }
                Image {id:art;anchors.fill:parent;source:card.imageUrl;fillMode:Image.PreserveAspectFit;sourceSize.width:320;sourceSize.height:320;asynchronous:true;smooth:true}
                Item {x:0;y:plane.height+5;width:plane.width;height:68;clip:true;visible:art.status===Image.Ready
                    Image {width:plane.width;height:plane.height;opacity:0.22;source:card.imageUrl;fillMode:Image.PreserveAspectFit;sourceSize.width:320;sourceSize.height:320;asynchronous:true;smooth:true;transform:Scale{origin.y:plane.height/2;yScale:-1}}
                    Rectangle {anchors.fill:parent;gradient:Gradient{GradientStop{position:0;color:"#00000000"}GradientStop{position:1;color:"#ff000000"}}}
                }
                MouseArea {
                    id:hit;objectName:"ZX300AlbumCoverHit";anchors.fill:parent
                    property real downX;property real downY;property bool moved:false;property bool wasMoving:false;property bool held:false
                    onPressed:{var p=mapToItem(adapter,mouse.x,mouse.y);downX=p.x;downY=p.y;moved=false;held=false;wasMoving=flow.moving||Math.abs(card.relative)>0.08;}
                    onPositionChanged:{var p=mapToItem(adapter,mouse.x,mouse.y);if(Math.abs(p.x-downX)>12||Math.abs(p.y-downY)>12)moved=true;}
                    onClicked:{if(moved||held||!card.ready)return;if(wasMoving||Math.abs(card.relative)>0.12)adapter.choose(index);else adapter.open(index,card.albumTitle);}
                    onPressAndHold:{if(!moved&&!wasMoving&&card.ready){held=true;adapter.menu(index,card.albumTitle);}}
                }
            }
        }
    }
    Text {x:24;y:flow.height+10;width:parent.width-48;height:42;text:flow.currentItem?flow.currentItem.albumTitle:"暂无专辑";color:"#eeeeee";font.family:adapter.fontFamily;font.pixelSize:28;horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight}
    Text {x:24;y:flow.height+54;width:parent.width-48;height:32;text:flow.currentItem?flow.currentItem.artist:"";color:"#a0a0a0";font.family:adapter.fontFamily;font.pixelSize:22;horizontalAlignment:Text.AlignHCenter;elide:Text.ElideRight}
    Text {x:100;y:body.height-70;width:parent.width-200;height:28;text:flow.count?(flow.currentIndex+1)+" / "+flow.count:"";color:"#888888";font.family:adapter.fontFamily;font.pixelSize:19;horizontalAlignment:Text.AlignHCenter}
    Text {x:24;y:body.height-33;width:parent.width-48;text:"左右滑动 · 点封面查看曲目";color:"#888888";font.family:adapter.fontFamily;font.pixelSize:19;horizontalAlignment:Text.AlignHCenter}
    Repeater {model:[-1,1]
        Item {x:index===0?24:adapter.width-76;y:body.height-86;width:52;height:54
            Text {anchors.centerIn:parent;text:index===0?"‹":"›";color:"#dddddd";font.pixelSize:38}
            MouseArea {anchors.fill:parent;onClicked:adapter.choose(flow.currentIndex+modelData)}
        }
    }
    }
    Connections {target:adapter.page;onSelected_indexChanged:if(adapter.installed&&!flow.moving)restoreSoon.restart();onListChanged:restoreSoon.restart();}
    function install(list,screen) {
        if(installed || !list || !screen || typeof screen.touchListAt!=="function" || typeof screen.requestUpdateSelectedIndex!=="function" || typeof screen.createContextMenu!=="function")return false;
        view=list;page=screen;originalDelegate=list.delegate;originalVisible=list.visible;originalEnabled=list.enabled;
        var bars=[],c=screen.children;
        for(var i=0;i<c.length;i++)if(c[i].flickable===list){bars.push({item:c[i],visible:c[i].visible});c[i].visible=false;}
        scrollbars=bars;
        list.visible=false;list.enabled=false;list.delegate=null;
        installed=true;flow.currentIndex=Math.max(0,Math.min(flow.count-1,screen.selected_index));
        restoreSelection();
        return true;
    }
    function uninstall() {
        if(!installed)return;
        restoring=true;installed=false;restoreSoon.stop();flow.cancelFlick();
        restoreNativeState();
        if(view){view.delegate=originalDelegate;view.visible=originalVisible;view.enabled=originalEnabled;}
        for(var i=0;i<scrollbars.length;i++)if(scrollbars[i].item)scrollbars[i].item.visible=scrollbars[i].visible;
        scrollbars=[];view=null;page=null;originalDelegate=null;restoring=false;
    }
    Component.onDestruction:uninstall()
}
