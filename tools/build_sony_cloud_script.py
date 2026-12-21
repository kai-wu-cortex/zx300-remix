#!/usr/bin/env python3
"""Only newly authored QML is shipped; never packages extracted Sony QML."""
import hashlib,json,argparse
from pathlib import Path
r=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--output',type=Path)
p.add_argument('--sony-catalog-lab',action='store_true',help='include experimental wired catalog transport, requires a separate lab output')
a=p.parse_args()
if a.sony_catalog_lab and (not a.output or a.output.name=='sony-cloud-body.js'):
    p.error('catalog lab requires a distinct --output file')
out=a.output or r/'build/sony-cloud-r31/sony-cloud-body.js';out.parent.mkdir(parents=True,exist_ok=True)
entry=(r/'resources/astrapod/SonyCloudEntry.qml').read_text(encoding='utf-8')
apple_entry=(r/'resources/astrapod/SonyAppleEntry.qml').read_text(encoding='utf-8')
apple_app=(r/'resources/apple-music/AppleMusic.qml').read_text(encoding='utf-8')
app=(r/'resources/sony-cloud/NativeCloud.qml').read_text(encoding='utf-8')
# Use typed Qt item references: a deleted helper must invalidate the shell.
# Library entries can be reparented under a Sony page after startup.
fields="""
 property string shellFingerprint:""
 property Item shellGuard:null
 property Item shellAnalyzer:null
 property Item shellEntry:null
 property Item shellApple:null
 property Item shellMotion:null"""
if 'property bool shellReady:' not in app:
    fields+='\n property bool shellReady:false'
app=app.replace('Rectangle {','Rectangle {'+fields,1)
# Keep the display lazy while shipping it inside the same self-contained QML.
cloud=r/'resources/sony-cloud'
panel=(cloud/'Analyzer.qml').read_text(encoding='utf-8')
drawing=(cloud/'AnalyzerDraw.js').read_text(encoding='utf-8')
sony_analyzer=(cloud/'SonyAnalyzerEntry.qml').read_text(encoding='utf-8')
driver_marker='sourceComponent:Component { SonyOnlineControls {} }'
assert sony_analyzer.count(driver_marker)==1
if a.sony_catalog_lab:
    driver=(cloud/'SonyOnlineControls.qml').read_text(encoding='utf-8')
    session=(cloud/'SonyPlaybackSession.qml').read_text(encoding='utf-8')
    marker='SonyPlaybackSession {\n  id:link'
    assert driver.count(marker)==1
    body=session[session.index('Item {'):session.rindex('}')].replace('id: session','id: link').replace('session.', 'link.')
    driver=driver[driver.index('Item {'):].replace(marker,body)
    sony_analyzer=sony_analyzer.replace(driver_marker,'sourceComponent:Component { '+driver+' }')
else:
    sony_analyzer=sony_analyzer.replace(driver_marker,'sourceComponent:null')
# The device builds the QML from a single script, without an import path.
picker=(cloud/'SonyStartSong.qml').read_text(encoding='utf-8')
assert sony_analyzer.count('SonyStartSong {')==1
sony_analyzer=sony_analyzer.replace('SonyStartSong {',picker[picker.index('Item {'):picker.rindex('}')]+'\n')
marker='Analyzer { host:app;sony:app.analysisSony;onDismissed:app.closeAnalyzer() }'
assert app.count(marker)==1
exports='number energy mask history dial scope levels meter signal jacks'.split()
plot='property var plot:(function(){\n'+drawing+'\nreturn {'+','.join(k+':'+k for k in exports)+'};})()'
panel=panel[panel.index('Rectangle {'):].replace('Plot.','instrument.plot.')
panel=panel.replace('property var host:null','property var host:app')
panel=panel.replace('property var sony:null','property var sony:app.analysisSony')
panel=panel.replace('id:instrument','id:instrument\n onDismissed:app.closeAnalyzer()\n '+plot)
app=app.replace(marker,panel)
wave=(cloud/'WaveLibrary.qml').read_text(encoding='utf-8')
assert app.count('WaveLibrary { host:app }')==1
app=app.replace('WaveLibrary { host:app }',wave[wave.index('Item {'):].replace('property var host:null','property var host:app'))
guard=(r/'resources/sony-cloud/SonyBluetoothGuard.qml').read_text(encoding='utf-8')
motion=(r/'resources/astrapod/SonyScrollMotion.qml').read_text(encoding='utf-8')
track_rows=(r/'resources/astrapod/SonyTrackRows.qml').read_text(encoding='utf-8')
# The device receives one authored source string. Inline the component once
# so each new TrackView instantiates compiled QML instead of reparsing it.
assert motion.count('SonyTrackRows {}') == 1
motion=motion.replace('SonyTrackRows {}',track_rows[track_rows.index('Item {'):])
home=(r/'resources/astrapod/SonyHomeMotion.qml').read_text(encoding='utf-8')
assert motion.count('SonyHomeMotion{}') == 1
motion=motion.replace('SonyHomeMotion{}',home[home.index('Flickable {'):])
album=(r/'resources/astrapod/SonyAlbumFlow.qml').read_text(encoding='utf-8')
assert motion.count('SonyAlbumFlow{}') == 1
motion=motion.replace('SonyAlbumFlow{}',album[album.index('Item {'):])
body='''try {
var root=swipeItem.parent;
var fingerprint="__ZX300_SHELL_SHA256__";
function mounted(item,name){
 if(!item||item.objectName!==name||item.rootItem!==root)return false;
 for(var p=item.parent,d=0;p&&d<32;p=p.parent,d++)if(p===root)return true;
 return false;
}
function complete(a){
 if(!a||a.objectName!=="ZX300NativeCloud"||a.parent!==root||
    a.shellFingerprint!==fingerprint||a.api!==launchUrl.slice(0,-4))return false;
 var g=a.shellGuard,b=a.shellAnalyzer,e=a.shellEntry,m=a.shellMotion,h=a.shellApple;
 return mounted(g,"ZX300SonyBluetoothGuard")&&g.nativeApp===a&&
        mounted(b,"ZX300SonyAnalyzerEntry")&&b.nativeApp===a&&b.swipe===swipeItem&&!b.stopped&&
        mounted(e,"ZX300SonyCloudEntry")&&e.nativeApp===a&&e.swipe===swipeItem&&e.launchUrl===launchUrl&&
        mounted(h,"ZX300SonyAppleEntry")&&h.nativeApp===a&&h.swipe===swipeItem&&!h.stopped&&!!h.applicationSource&&
        mounted(m,"ZX300SonyScrollMotion")&&m.swipe===swipeItem&&m.style===viewstyle&&m.preserveNativePageMotion===true;
}
// A late acknowledgement may redeliver the same shell. Preserve all live
// objects and acknowledge this delivery's tag only after validating the set.
for(var n=0;n<root.children.length;n++){
 var current=root.children[n];
 if(current&&current.objectName==="ZX300NativeCloud"&&current.shellReady===true&&complete(current))
    return "ZX300_CLOUD_"+"READY_"+tag;
}
function collect(p,d,a){if(!p||d>12)return;if(p.objectName==="ZX300SonyAnalyzerEntry"||p.objectName==="ZX300SonyBluetoothGuard"||p.objectName==="ZX300SonyWiliEntry"||p.objectName==="ZX300SonyAppleEntry"||p.objectName==="ZX300SonyCloudEntry"||p.objectName==="ZX300NativeCloud"||p.objectName==="ZX300SonyScrollMotion"||p.objectName==="ZX300SonyPageMotion"||p.objectName==="ZX300SonyTrackRows"){a.push(p);return;}var c=p.children||[];for(var i=0;i<c.length;i++)collect(c[i],d+1,a);}
var old=[];collect(root,0,old);
// The library may reparent our entries below the legacy tree scan's limit.
// Follow only the registered shell's own links, without scanning deeper.
function reclaim(owner,item,name){
 if(!mounted(item,name)||old.indexOf(item)>=0)return;
 if(name==="ZX300SonyScrollMotion"?item.swipe===swipeItem:item.nativeApp===owner)old.push(item);
}
for(var i=0,count=old.length;i<count;i++){
 var owner=old[i];
 if(owner.objectName!=="ZX300NativeCloud"||owner.parent!==root||!owner.shellFingerprint)continue;
 reclaim(owner,owner.shellEntry,"ZX300SonyCloudEntry");
 reclaim(owner,owner.shellWili,"ZX300SonyWiliEntry");
 reclaim(owner,owner.shellApple,"ZX300SonyAppleEntry");
 reclaim(owner,owner.shellAnalyzer,"ZX300SonyAnalyzerEntry");
 reclaim(owner,owner.shellGuard,"ZX300SonyBluetoothGuard");
 reclaim(owner,owner.shellMotion,"ZX300SonyScrollMotion");
}
for(var i=0;i<old.length;i++){
 if(old[i].objectName==="ZX300NativeCloud"&&old[i].shellReady===true)old[i].shellReady=false;
 old[i].visible=false;if(typeof old[i].uninstall==="function")old[i].uninstall();old[i].destroy();
}
var app=Qt.createQmlObject('''+json.dumps(app)+''',root,"ZX300NativeCloud.qml");
app.api=launchUrl.slice(0,-4);
app.shellFingerprint=fingerprint;
app.pinyin='''+(r/'resources/sony-cloud/Pinyin.json').read_text(encoding='utf-8')+''';
app.pinyinPhrases='''+(r/'resources/sony-cloud/PinyinPhrases.json').read_text(encoding='utf-8')+''';
var guard=Qt.createQmlObject('''+json.dumps(guard)+''',root,"ZX300SonyBluetoothGuard.qml");
guard.rootItem=root;guard.nativeApp=app;app.shellGuard=guard;guard.refresh();
var analyzer=Qt.createQmlObject('''+json.dumps(sony_analyzer)+''',root,"ZX300SonyAnalyzerEntry.qml");
analyzer.rootItem=root;analyzer.swipe=swipeItem;analyzer.nativeApp=app;app.shellAnalyzer=analyzer;analyzer.refresh();
var o=Qt.createQmlObject('''+json.dumps(entry)+''',root,"ZX300SonyCloudEntry.qml");
o.rootItem=root;o.swipe=swipeItem;o.nativeApp=app;o.launchUrl=launchUrl;app.shellEntry=o;o.refresh();
var apple=Qt.createQmlObject('''+json.dumps(apple_entry)+''',root,"ZX300SonyAppleEntry.qml");
apple.rootItem=root;apple.swipe=swipeItem;apple.nativeApp=app;app.shellApple=apple;
apple.applicationSource='''+json.dumps(apple_app)+''';
apple.refresh();
var motion=Qt.createQmlObject('''+json.dumps(motion)+''',root,"ZX300SonyScrollMotion.qml");
// Qt 5.3 must retain Sony's original Animator targets across scene graph resume.
motion.preserveNativePageMotion=true;
motion.rootItem=root;motion.swipe=swipeItem;
motion.style=viewstyle;app.shellMotion=motion;
function findTouch(o,d){if(!o||d>3)return null;if(o.objectName==="SwipeGrid")return o;var c=o.children||[];for(var i=0;i<c.length;i++){var t=findTouch(c[i],d+1);if(t)return t;}return null;}
motion.touchGrid=findTouch(root,0);
motion.refresh();
if(!complete(app))return "ZX300_CLOUD_ERROR: incomplete shell";
app.shellReady=true;
if(app.shellReady!==true)return "ZX300_CLOUD_ERROR: missing completion mark";
return "ZX300_CLOUD_"+"READY_"+tag;
} catch(e) { return "ZX300_CLOUD_ERROR: "+String(e); }
'''
# Hash the complete deterministic template, including the dictionaries, QML,
# drawing code and initialization logic, before filling its single digest slot.
slot='__ZX300_SHELL_SHA256__'
if body.count(slot)!=1:
    raise ValueError('Unexpected bundle fingerprint slot count')
fingerprint=hashlib.sha256(body.encode('utf-8')).hexdigest()
out.write_bytes(body.replace(slot,fingerprint).encode('utf-8'))
