// SPDX-License-Identifier: MIT
// Original addon. Use Qt's continuous flick once, instead of restarting it
// from every content-position notification. No firmware QML is redistributed.
import QtQuick 2.3
Item {
    id: motion
    objectName: "ZX300SonyScrollMotion"
    visible: false
    property var rootItem: null
    property var controllers: []
    property var homeControllers: []
    property var albumControllers: []
    property var albumResume: ({hasSelection:false,index:0,db:0})
    Component {id:albumFactory;SonyAlbumFlow{}}
    Component {id:homeFactory;SonyHomeMotion{}}
    property var style: null
    property var swipe: null
    property var pageGrid: swipe && swipe.children.length ? swipe.children[0].children[0] : null
    property var touchGrid: null
    property var watchers: []
    property var pending: []
    property bool settling: false
    property bool pageMotionEnabled: false
    property bool preserveNativePageMotion: false
    property int transformSyncs: 0
    property bool restoring: false
    // Compiled once with this addon; no QML parser work on page discovery.
    Component {id:trackRowsFactory; SonyTrackRows {}}
    // Qt 5.3 Animator may retain its render-node endpoint after Sony's
    // finishedAnimation handler re-centres the logical grid. In the next
    // event turn invalidate the transform, keeping the exact coordinates.
    function requestTransformSync() {
        if(!preserveNativePageMotion && !pageMotionEnabled)syncTransformLater.restart();
    }
    function syncTransform() {
        if(!pageGrid || preserveNativePageMotion)return;
        var px=pageGrid.x,py=pageGrid.y;
        restoring=true;
        pageGrid.x=px+0.01;pageGrid.y=py+0.01;
        pageGrid.x=px;pageGrid.y=py;
        restoring=false;transformSyncs++;
    }
    Timer {id:syncTransformLater;interval:0;onTriggered:motion.syncTransform();}
    property int scanCount: 0
    property int maxSliceMs: 0
    function defer() { if(restoring)return;settling=true; quiet.restart(); }
    Connections { target: motion.pageGrid; onXChanged: motion.defer(); onYChanged: motion.defer(); onHeightChanged: {motion.defer();motion.requestTransformSync();} onChildrenChanged: motion.refresh(); }
    Connections { target: motion.touchGrid; onPressedChanged: motion.defer(); onFinishedAnimation: {motion.defer();motion.requestTransformSync();} }
    Timer {id:quiet; interval:250; onTriggered:{motion.settling=false;motion.resume();}}
    Component {
        id: pageWatcher
        Item {
            id: watch
            property var loader: null
            property var page: loader ? loader.item : null
            Connections {target:watch.loader;onItemChanged:motion.schedule(watch.page);}
            Connections {target:watch.page;onVisibleChanged:if(watch.page.visible)motion.schedule(watch.page);}
            Component.onCompleted: motion.schedule(page)
        }
    }
    function schedule(page) {
        if(!page || !page.visible)return;
        for(var i=0;i<pending.length;i++)if(pending[i].item===page)return;
        pending.push({item:page,depth:0}); defer();
    }
    function busy() {
        if(settling || (touchGrid && touchGrid.pressed))return true;
        for(var h=0;h<homeControllers.length;h++)if(homeControllers[h] && (homeControllers[h].moving || homeControllers[h].settling))return true;
        for(var a=0;a<albumControllers.length;a++)if(albumControllers[a] && albumControllers[a].moving)return true;
        for(var i=0;i<controllers.length;i++)if(controllers[i] && controllers[i].targetList && controllers[i].targetList.moving)return true;
        return false;
    }
    function resume(){if(pending.length&&!busy())slices.start();}
    Timer {id:slices;interval:16;repeat:true;onTriggered:motion.slice();}
    function slice() {
        if(busy()){slices.stop();return;}
        var start=Date.now(),n=0;
        while(pending.length && n<24 && Date.now()-start<3){
            var work=pending.shift();scan(work.item,work.depth);n++;
        }
        maxSliceMs=Math.max(maxSliceMs,Date.now()-start);
        if(!pending.length)slices.stop();
    }
    Component {
        id: controller
        Item {
            id: tune
            objectName: "ZX300SmoothFlick"
            property var targetList: null
            property real originalDeceleration
            property bool originalPixels
            property real originalMaximumVelocity
            property real originalMarginBeginning
            property real originalMarginEnd
            property real originalCache
            property var rowsAdapter: null
            Timer {
                id:warmCache;interval:16
                onTriggered:if(tune.targetList)tune.targetList.cacheBuffer=tune.originalCache;
            }
            function warmRows(){warmCache.start();}
            property bool planningFlick: false
            property int inertiaStarts: 0
            // At dragEnded Qt still exposes the last drag velocity, which can
            // spike on a delayed input packet. flickStarted exposes its release
            // estimate. Replan once, never from contentY/velocity notifications.
            function releaseFriction(speed) {
                return Math.min(2800,1100+0.4*Math.abs(speed));
            }
            Connections {
                target:tune.targetList
                onFlickStarted: {
                    if(!tune.targetList || tune.planningFlick)return;
                    var v=tune.targetList.verticalVelocity;
                    if(Math.abs(v)<1)return;
                    tune.planningFlick=true;
                    tune.targetList.flickDeceleration=tune.releaseFriction(v);
                    tune.targetList.flick(0,-v);
                    tune.inertiaStarts++;
                    tune.planningFlick=false;
                }
            }
            Connections {
                target: tune.targetList
                onIs_flick_controlChanged: {
                    if(tune.targetList && tune.targetList.is_flick_control)
                        tune.targetList.is_flick_control=false;
                }
            }
            Connections {target:tune.targetList;onMovingChanged:if(!tune.targetList.moving)motion.defer();}
            function restore() {
                warmCache.stop();
                if(targetList) {
                    targetList.flickDeceleration=originalDeceleration;
                    targetList.pixelAligned=originalPixels;
                    targetList.maximumFlickVelocity=originalMaximumVelocity;
                    targetList.displayMarginBeginning=originalMarginBeginning;
                    targetList.displayMarginEnd=originalMarginEnd;
                    targetList.cacheBuffer=originalCache;
                }
                if(rowsAdapter){rowsAdapter.uninstall();rowsAdapter.destroy();rowsAdapter=null;}
                destroy();
            }
        }
    }
    function scan(o,depth) {
        if(!o || !o.visible || depth>9)return;
        scanCount++;
        if(o.swipeArea!==undefined && typeof o.gridViewBinding==="function") {
            for(var h=0;h<homeControllers.length;h++)if(homeControllers[h].library===o)return;
            var home=homeFactory.createObject(o.parent,{motionOwner:motion});
            if(home.install(o))homeControllers.push(home);else home.destroy();
            return;
        }
        if(o.contentY!==undefined && o.contentItem!==undefined) {
            if(o.parent && o.parent.objectName==="AlbumList" && String(o.parent).indexOf("AlbumView_")===0) {
                for(var f=0;f<albumControllers.length;f++)if(albumControllers[f].view===o)return;
                var album=albumFactory.createObject(o.parent,{resumeStore:motion.albumResume,motionOwner:motion});
                if(style)album.fontFamily=Qt.binding(function(){return motion.style.font_family;});
                if(album.install(o,o.parent))albumControllers.push(album);else album.destroy();
                return;
            }
            if(o.is_flick_control!==undefined && o.flickDeceleration===1) {
                var q=controller.createObject(o);
                q.visible=false;
                q.originalDeceleration=o.flickDeceleration;
                q.originalPixels=o.pixelAligned;
                q.originalMaximumVelocity=o.maximumFlickVelocity;
                q.originalMarginBeginning=o.displayMarginBeginning;
                q.originalMarginEnd=o.displayMarginEnd;
                q.originalCache=o.cacheBuffer;
                q.targetList=o;
                o.is_flick_control=false;
                o.flickDeceleration=1800;
                o.pixelAligned=true;
                o.maximumFlickVelocity=o.maximumFlickVelocity>0?Math.min(o.maximumFlickVelocity,3600):3600;
                // TrackView is the known plain-song schema. Leave artwork,
                // bookmark/queue and settings delegates under Sony's ownership.
                if(String(o.parent).indexOf("TrackView_")===0) {
                    var a=trackRowsFactory.createObject(o);
                    if(style){
                        a.fontFamily=Qt.binding(function(){return motion.style.font_family;});
                        a.titleSize=Qt.binding(function(){return motion.style.textsize.L;});
                        a.detailSize=Qt.binding(function(){return motion.style.textsize.M;});
                        a.artistSize=Qt.binding(function(){return motion.style.textsize.S;});
                        a.foreground=Qt.binding(function(){return motion.style.textcolor.L1;});
                        a.secondary=Qt.binding(function(){return motion.style.textcolor.L2;});
                        a.highResolution=Qt.binding(function(){return motion.style.textcolor.Y1;});
                    }
                    var resources=o.parent.resources;
                    for(var r=0;r<resources.length;r++)if(resources[r].unknown_string!==undefined){
                        a.unknownText=Qt.binding((function(p){return function(){return p.unknown_string;};})(resources[r]));break;
                    }
                    // Build only the visible compact rows synchronously.
                    // Qt incubates the cache rows after the next event/frame.
                    o.cacheBuffer=0;
                    o.displayMarginBeginning=0;o.displayMarginEnd=0;
                    if(a.install(o,o.parent)){
                        q.rowsAdapter=a;
                        q.warmRows();
                    }else {
                        o.cacheBuffer=q.originalCache;
                        o.displayMarginBeginning=q.originalMarginBeginning;
                        o.displayMarginEnd=q.originalMarginEnd;
                        a.destroy();
                    }
                }
                controllers.push(q);
            }
            return;
        }
        var children=o.children;
        if(children)for(var i=0;i<children.length;i++)pending.push({item:children[i],depth:depth+1});
    }
    function refresh(){
        if(!pageGrid)return;
        if(!watchers.length)requestTransformSync();
        var children=pageGrid.children;
        for(var i=0;i<children.length;i++){
            var loader=children[i];
            if(loader.item===undefined || loader.source===undefined)continue;
            var found=false;
            for(var j=0;j<watchers.length;j++)if(watchers[j]&&watchers[j].loader===loader){found=true;break;}
            if(!found)watchers.push(pageWatcher.createObject(motion,{loader:loader}));
        }
    }
    Component.onDestruction: {
        for(var f=0;f<albumControllers.length;f++)if(albumControllers[f]){albumControllers[f].uninstall();albumControllers[f].destroy();}
        for(var h=0;h<homeControllers.length;h++)if(homeControllers[h]){homeControllers[h].uninstall();homeControllers[h].destroy();}
        for(var i=0;i<controllers.length;i++)if(controllers[i])controllers[i].restore();
    }
}
