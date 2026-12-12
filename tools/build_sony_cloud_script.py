#!/usr/bin/env python3
"""Only newly authored QML is shipped; never packages extracted Sony QML."""
import json,argparse
from pathlib import Path
r=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--output',type=Path);p.add_argument('--wili-entry',type=Path)
a=p.parse_args();out=a.output or r/'build/sony-cloud-r31/sony-cloud-body.js';out.parent.mkdir(exist_ok=True)
wili=(a.wili_entry or r/'resources/astrapod/SonyWiliEntry.qml').read_text()
entry=(r/'resources/astrapod/SonyCloudEntry.qml').read_text()
source=r/'resources/sony-cloud'
app=(source/'NativeCloud.qml').read_text(encoding='utf-8')

def inline_js(qml, alias, slot, exports, anchor):
    # The device loads the UI from a single string. Preserve JS scope and
    # instantiate layout helpers only inside the lazy lyric component.
    marker='import "'+alias+'.js" as '+('Layout' if alias=='FoliaLayout' else alias)
    if qml.count(marker)!=1 or qml.count(anchor)!=1:
        raise ValueError('Unexpected lyric component structure: '+alias)
    code=(source/(alias+'.js')).read_text(encoding='utf-8')
    refs=','.join(n+':'+n for n in exports)
    namespace=marker.split()[-1]
    return qml.replace(marker,'').replace(namespace+'.',slot+'.').replace(
        anchor,anchor+'\n property var '+slot+':(function(){\n'+code+'\nreturn {'+refs+'};})()\n',1)

app=inline_js(app,'FoliaTimeline','foliaTimeline',['currentIndex','trackLines','positionAt'],'id: app;')
stage=(source/'FoliaCarousel.qml').read_text(encoding='utf-8')
cloudy=(source/'CloudyStage.qml').read_text(encoding='utf-8')
cloudy=inline_js(cloudy,'CloudyMotion','cloudyMotion',
                 ['arrange','latest','random','ease','swell'],'id:sky')
child='CloudyStage { timeline:stage }'
if stage.count(child)!=1 or cloudy.count('property var timeline:null')!=1:
    raise ValueError('Unexpected Cloudy loader structure')
stage=stage.replace(child,cloudy[cloudy.index('Item {'):].replace('property var timeline:null','property var timeline:stage'))
stage=inline_js(stage,'FoliaLayout','foliaLayout',
                ['row','style','out','pulse','breath','ringText','paint','spring'],'id:stage')
marker='FoliaCarousel { cloud:app }'
if app.count(marker)!=1 or stage.count('property var cloud:null')!=1:
    raise ValueError('Unexpected lyric loader structure')
app=app.replace(marker,stage[stage.index('Item {'):].replace('property var cloud:null','property var cloud:app'))
if any(ref in app for ref in ('FoliaCarousel {','import "Folia','CloudyStage {','import "Cloudy','CloudyMotion.')):
    raise ValueError('Unresolved external lyric dependency')
guard=(r/'resources/sony-cloud/SonyBluetoothGuard.qml').read_text()
motion=(r/'resources/astrapod/SonyScrollMotion.qml').read_text()
page_motion=(r/'resources/astrapod/SonyPageMotion.qml').read_text()
track_rows=(r/'resources/astrapod/SonyTrackRows.qml').read_text()
# The device receives one authored source string. Inline the component once
# so each new TrackView instantiates compiled QML instead of reparsing it.
assert motion.count('SonyTrackRows {}') == 1
motion=motion.replace('SonyTrackRows {}',track_rows[track_rows.index('Item {'):])
home=(r/'resources/astrapod/SonyHomeMotion.qml').read_text()
assert motion.count('SonyHomeMotion{}') == 1
motion=motion.replace('SonyHomeMotion{}',home[home.index('Flickable {'):])
album=(r/'resources/astrapod/SonyAlbumFlow.qml').read_text()
assert motion.count('SonyAlbumFlow{}') == 1
motion=motion.replace('SonyAlbumFlow{}',album[album.index('Item {'):])
out.write_text('''// SPDX-License-Identifier: AGPL-3.0-only
// Includes adapted Folia UI by chthollyphile and contributors. See third_party/folia.
// Includes adapted Cloudy stage by nya-owo and contributors. See third_party/cloudy.
try {
var root=swipeItem.parent;
function collect(p,d,a){if(!p||d>12)return;if(p.objectName==="ZX300SonyBluetoothGuard"||p.objectName==="ZX300SonyWiliEntry"||p.objectName==="ZX300SonyCloudEntry"||p.objectName==="ZX300NativeCloud"||p.objectName==="ZX300SonyScrollMotion"||p.objectName==="ZX300SonyPageMotion"||p.objectName==="ZX300SonyTrackRows"){a.push(p);return;}var c=p.children||[];for(var i=0;i<c.length;i++)collect(c[i],d+1,a);}
var old=[];collect(root,0,old);for(var i=0;i<old.length;i++){old[i].visible=false;if(typeof old[i].uninstall==="function")old[i].uninstall();old[i].destroy();}
var app=Qt.createQmlObject('''+json.dumps(app)+''',root,"ZX300NativeCloud.qml");
app.api=launchUrl.slice(0,-4);
app.pinyin='''+(r/'resources/sony-cloud/Pinyin.json').read_text()+''';
app.pinyinPhrases='''+(r/'resources/sony-cloud/PinyinPhrases.json').read_text()+''';
var guard=Qt.createQmlObject('''+json.dumps(guard)+''',root,"ZX300SonyBluetoothGuard.qml");
guard.rootItem=root;guard.nativeApp=app;guard.refresh();
var o=Qt.createQmlObject('''+json.dumps(entry)+''',root,"ZX300SonyCloudEntry.qml");
o.rootItem=root;o.swipe=swipeItem;o.nativeApp=app;o.launchUrl=launchUrl;o.refresh();
if(typeof wiliUrl!=="undefined"&&wiliUrl){
var w=Qt.createQmlObject('''+json.dumps(wili)+''',root,"ZX300SonyWiliEntry.qml");
w.rootItem=root;w.swipe=swipeItem;w.nativeApp=app;w.api=wiliUrl;w.refresh();o.externalApp=w;
}
var motion=Qt.createQmlObject('''+json.dumps(motion)+''',root,"ZX300SonyScrollMotion.qml");
motion.rootItem=root;motion.swipe=swipeItem;
motion.style=viewstyle;
function findTouch(o,d){if(!o||d>3)return null;if(o.objectName==="SwipeGrid")return o;var c=o.children||[];for(var i=0;i<c.length;i++){var t=findTouch(c[i],d+1);if(t)return t;}return null;}
motion.touchGrid=findTouch(root,0);
motion.refresh();
var pageMotion=Qt.createQmlObject('''+json.dumps(page_motion)+''',root,"ZX300SonyPageMotion.qml");
motion.pageMotionEnabled=pageMotion.install(root,motion.touchGrid,motion.pageGrid);
return "ZX300_CLOUD_"+"READY_"+tag;
} catch(e) { return "ZX300_CLOUD_ERROR: "+String(e); }
''')
