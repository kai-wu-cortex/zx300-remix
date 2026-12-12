#!/usr/bin/env python3
"""Only newly authored QML is shipped; never packages extracted Sony QML."""
import json,argparse
from pathlib import Path
r=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--output',type=Path);p.add_argument('--wili-entry',type=Path)
a=p.parse_args();out=a.output or r/'build/sony-cloud-r31/sony-cloud-body.js';out.parent.mkdir(exist_ok=True)
wili=(a.wili_entry or r/'resources/astrapod/SonyWiliEntry.qml').read_text()
entry=(r/'resources/astrapod/SonyCloudEntry.qml').read_text()
app=(r/'resources/sony-cloud/NativeCloud.qml').read_text()
# Keep the display lazy while shipping it inside the same self-contained QML.
cloud=r/'resources/sony-cloud'
panel=(cloud/'Analyzer.qml').read_text(encoding='utf-8')
drawing=(cloud/'AnalyzerDraw.js').read_text(encoding='utf-8')
sony_analyzer=(cloud/'SonyAnalyzerEntry.qml').read_text(encoding='utf-8')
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
out.write_text('''try {
var root=swipeItem.parent;
function collect(p,d,a){if(!p||d>12)return;if(p.objectName==="ZX300SonyAnalyzerEntry"||p.objectName==="ZX300SonyBluetoothGuard"||p.objectName==="ZX300SonyWiliEntry"||p.objectName==="ZX300SonyCloudEntry"||p.objectName==="ZX300NativeCloud"||p.objectName==="ZX300SonyScrollMotion"||p.objectName==="ZX300SonyPageMotion"||p.objectName==="ZX300SonyTrackRows"){a.push(p);return;}var c=p.children||[];for(var i=0;i<c.length;i++)collect(c[i],d+1,a);}
var old=[];collect(root,0,old);for(var i=0;i<old.length;i++){old[i].visible=false;if(typeof old[i].uninstall==="function")old[i].uninstall();old[i].destroy();}
var app=Qt.createQmlObject('''+json.dumps(app)+''',root,"ZX300NativeCloud.qml");
app.api=launchUrl.slice(0,-4);
app.pinyin='''+(r/'resources/sony-cloud/Pinyin.json').read_text()+''';
app.pinyinPhrases='''+(r/'resources/sony-cloud/PinyinPhrases.json').read_text()+''';
var guard=Qt.createQmlObject('''+json.dumps(guard)+''',root,"ZX300SonyBluetoothGuard.qml");
guard.rootItem=root;guard.nativeApp=app;guard.refresh();
var analyzer=Qt.createQmlObject('''+json.dumps(sony_analyzer)+''',root,"ZX300SonyAnalyzerEntry.qml");
analyzer.rootItem=root;analyzer.swipe=swipeItem;analyzer.nativeApp=app;analyzer.refresh();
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
