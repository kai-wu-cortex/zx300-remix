// SPDX-License-Identifier: MIT
// Keep Sony's model, icon items and press/hold handlers. Only the scrolling
// owner changes: the stock pager animates every drag and suppresses inertia.
import QtQuick 2.3
Flickable {
    id: pager
    objectName: "ZX300SonyHomeMotion"
    property var library: null
    property var motionOwner: null
    property alias settling: snap.running
    property var movedItems: []
    property var selectors: []
    property bool restoring: false
    property bool planning: false
    property int settles: 0
    property real releaseVelocity: 0
    property real startPosition: 0
    property bool originalInteractive: true
    property int pagePrepareAttempts: 0
    // Sony only binds adjacent pages from its original movementStarted signal.
    // Our pager owns that gesture, and the library model may arrive after install.
    // Wait for the Repeater's event turn when pageCount changes; never do this
    // work from contentX/velocity updates.
    function schedulePages() {
        if(!library || restoring)return;
        pagePrepareAttempts=0;
        preparePagesLater.restart();
    }
    function preparePages() {
        if(!library || restoring)return;
        var ready=true;
        for(var p=0;p<library.pageCount;p++) {
            try { library.gridViewBinding(p); }
            catch(e) { ready=false; }
        }
        // A just-created Repeater delegate may not exist until the next turn.
        // Bound retries so a broken native model cannot cause a permanent timer.
        if(!ready && ++pagePrepareAttempts<8)preparePagesLater.restart();
    }
    Timer {id:preparePagesLater;interval:16;onTriggered:pager.preparePages()}
    onVisibleChanged: if(visible)schedulePages()
    visible: library ? library.visible : false
    enabled: library ? library.enabled : false
    x: library ? library.x : 0
    y: library ? library.y : 0
    width: library ? library.width : 0
    height: library ? library.height : 0
    clip: true
    contentWidth: library ? width * library.pageCount : width
    contentHeight: height
    interactive: library && !library.iconAnimation
    flickableDirection: Flickable.HorizontalFlick
    boundsBehavior: Flickable.StopAtBounds
    maximumFlickVelocity: 2200
    flickDeceleration: 1800
    pixelAligned: false
    function clampPage(p) { return Math.max(0,Math.min(library.pageCount-1,p)); }
    function choosePage(position, velocity) {
        return clampPage(Math.round((position + velocity*Math.abs(velocity)/(2*2400))/Math.max(1,width)));
    }
    function finish() {
        if(!library || restoring)return;
        library.pageIndex=clampPage(Math.round(contentX/Math.max(1,width)));
        library.contentX=library.width*library.pageIndex;
        if(motionOwner)motionOwner.defer();
    }
    function settle(velocity) {
        if(!library || planning || restoring || dragging || library.iconAnimation)return;
        planning=true;
        var position=contentX, page=choosePage(position,velocity);
        cancelFlick();
        snap.stop();snap.from=position;snap.to=page*width;
        // OutCubic initial speed is 3*distance/duration. Match release speed
        // where feasible, with bounded settling for slow/short gestures.
        var distance=Math.abs(snap.to-position);
        snap.duration=Math.round(Math.max(110,Math.min(360,Math.abs(velocity)>150?3000*distance/Math.abs(velocity):140+distance*.5)));
        if(distance<0.5){contentX=snap.to;finish();}else{snap.start();settles++;}
        planning=false;
    }
    NumberAnimation {id:snap;target:pager;property:"contentX";easing.type:Easing.OutCubic;onStopped:if(!pager.dragging&&!pager.planning)pager.finish();}
    onMovementStarted: { if(!planning){planning=true;snap.stop();startPosition=contentX;planning=false;} }
    onFlickStarted: { if(!planning){releaseVelocity=horizontalVelocity;settle(releaseVelocity);} }
    onMovementEnded: if(!planning&&!snap.running)settle(0)
    Connections {
        target:pager.library ? pager.library.swipeArea : null
        onPressed: {pager.planning=true;snap.stop();pager.cancelFlick();pager.planning=false;}
        onReleased: releaseLater.restart()
    }
    Timer {id:releaseLater;interval:0;onTriggered:if(!snap.running&&!pager.moving)pager.settle(0)}
    Connections {
        target:pager.library
        // Retain stock long-press reordering, including dragging across pages.
        onContentXChanged: if(pager.library.iconAnimation&&!pager.restoring)pager.contentX=pager.library.contentX;
        onPageCountChanged: {pager.schedulePages();if(!pager.dragging&&!pager.moving)pager.settle(0);}
    }
    function install(target) {
        if(library || !target || !target.contentItem || !target.swipeArea || target.moving)return false;
        library=target;originalInteractive=target.interactive;
        target.interactive=false;
        // The observer must receive the initial press before our new sibling.
        // Sony then arbitrates vertical page swipes and passes the press on to
        // the icons/Flickable. It rejects the press itself, so taps, horizontal
        // paging and long-press reorder still belong to their original owners.
        var siblings=target.parent.children,observers=[];
        for(var n=0;n<siblings.length;n++) {
            var observer=siblings[n];
            if(observer.objectName==="swipeSelector" && observer.target===target && typeof observer.pressedSelector==="function") {
                observers.push({item:observer,z:observer.z});
                observer.z=Math.max(observer.z,pager.z+1);
            }
        }
        selectors=observers;
        // Prepare both pages outside the input path; never load icons per frame.
        schedulePages();
        var original=target.contentItem.children,items=[];
        for(var i=0;i<original.length;i++)items.push(original[i]);
        for(i=0;i<items.length;i++)items[i].parent=contentItem;
        movedItems=items;contentX=target.pageIndex*target.width;
        return true;
    }
    function uninstall() {
        if(!library)return;
        restoring=true;preparePagesLater.stop();snap.stop();cancelFlick();
        for(var n=0;n<selectors.length;n++)if(selectors[n].item)selectors[n].item.z=selectors[n].z;
        selectors=[];
        for(var i=0;i<movedItems.length;i++)if(movedItems[i])movedItems[i].parent=library.contentItem;
        library.contentX=library.pageIndex*library.width;
        var original=library;original.interactive=Qt.binding(function(){return !original.iconAnimation;});
        movedItems=[];library=null;restoring=false;
    }
    Component.onDestruction: uninstall()
}
