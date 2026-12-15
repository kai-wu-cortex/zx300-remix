// SPDX-License-Identifier: MIT
// Only attach to a recognisable Sony playback-screen chooser. Never write
// Sony's model or assume an item ID. Request spectrum via its own delegate.
import QtQuick 2.3
Item {
 id:bridge
 objectName:"ZX300SonyAnalyzerEntry"
 property var rootItem:null
 property var nativeApp:null
 property var swipe:null
 readonly property Item motion: nativeApp && nativeApp.shellMotion ? nativeApp.shellMotion : null
 readonly property Item gesture: !stopped && motion && motion.preserveNativePageMotion &&
                                motion.swipe===swipe && motion.touchGrid ? motion.touchGrid : null
 property var panel:null
 property var meter:null
 property var meterPage:null
 property double deadline:0
 property double lastTime:-1
 property double changed:0
 property int serial:0
 property int epoch:0
 property string track:""
 property real nextLookup:0
 function resetMeter(){meter=null;meterPage=null;lastTime=-1;changed=0;track="";nextLookup=0;}
 property bool stopped:false
 function child(p,i){return p&&p.children&&p.children.length>i?p.children[i]:null;}
 function currentDialog(){
  var loader=child(child(child(rootItem,6),0),2);
  return loader&&loader.item&&loader.item.visible?loader.item:null;
 }
 function player(){
  // Sony keeps neighbouring screens loaded and visible during a swipe.
  // Only the page at the centre of the settled grid owns playback.
  var viewport=child(swipe,0),area=child(viewport,0);
  if(!area||!area.visible||viewport.width<=0||viewport.height<=0||
     area.width!==3*viewport.width||area.height!==3*viewport.height||
     area.x!==-viewport.width||area.y!==-viewport.height||
     (gesture&&gesture.swipeDirection))return null;
  for(var i=0;i<area.children.length;i++){
   var p=area.children[i].item;
   if(p&&p.visible&&p.is_activated&&p.x===viewport.width&&p.y===viewport.height&&
      p.opacity===1&&p.currently_playing_time!==undefined&&p.total_playback_time!==undefined)return p;
  }
  return null;
 }
 function spectrumPage(){
  var p=player();
  return p&&typeof p.initializeSpeAnaView==="function"?p:null;
 }
 // Qt 5.3 can retain the Animator's last render transform after Sony has
 // re-centred the content. Invalidate it once after a completed transition.
 // Restore scale within this JS turn, before scene sync. Never redirect the
 // stock Animators or write their x/y properties, including during wake.
 function syncPlayer(){
  if(!gesture||gesture.pressed||!nativeApp||nativeApp.visible||nativeApp.analysisOpen||
     currentDialog()||!player())return;
  var area=motion.pageGrid;
  if(!area||area!==child(child(swipe,0),0)||area.scale!==1||area.rotation!==0)return;
  area.scale=1.0001;
  area.scale=1;
 }
 Timer {id:afterSwipe;interval:32;onTriggered:bridge.syncPlayer()}
 Connections {
  target:bridge.gesture
  onPressedChanged:if(bridge.gesture&&bridge.gesture.pressed){afterSwipe.stop();bridge.deadline=0;}
  onFinishedAnimation:afterSwipe.restart()
 }
 Connections {
  target:bridge.nativeApp
  onAnalysisOpenChanged:if(bridge.nativeApp&&!bridge.nativeApp.analysisOpen&&bridge.nativeApp.analysisSony===bridge){
   bridge.resetMeter();
   if(bridge.gesture)afterSwipe.restart();
  }
 }
 function option(d){
  if(!d||typeof d.selected!=="function"||typeof d.accepted!=="function")return null;
  var title=false,other=false,choice=null,budget=350;
  function scan(o,button,depth){
   if(!o||!o.visible||o===entry||depth>15||--budget<0)return;
   if(typeof o.clicked==="function"&&o.checked!==undefined)button=o;
   var label=String(o.firstLine||o.text||"").replace(/\s+/g,"");
   if(/更改播放画面|更改播放畫面|变更播放画面|變更播放畫面|changeplaybackscreen|再生画面の変更/i.test(label))title=true;
   if(button&&/电平表|電平表|电平计|電平計|levelmeter|レベルメーター|VU表/i.test(label))other=true;
   if(button&&button.enabled&&/频谱|頻譜|spectrum|スペクトラム/i.test(label))choice=button;
   var kids=o.children||[];
   for(var i=0;i<kids.length&&budget>0;i++)scan(kids[i],button,depth+1);
  }
  scan(child(d,0),null,0);
  return (title||other)?choice:null;
 }
 function refresh(){
  if(stopped||!nativeApp||nativeApp.visible){panel=null;deadline=0;return;}
  var d=currentDialog();
  if(deadline){
   panel=null;
   if(Date.now()>deadline){deadline=0;return;}
   if(!d&&spectrumPage()){
    deadline=0;resetMeter();
    nativeApp.openAnalyzer(bridge);
   }
   return;
  }
  if(nativeApp.analysisOpen){
   panel=null;
   if(nativeApp.analysisSony===bridge&&!spectrumPage())nativeApp.closeAnalyzer();
   return;
  }
  panel=d&&player()&&option(d)?child(d,0):null;
 }
 function activate(){
  var d=currentDialog(),button=option(d);
  if(!nativeApp||nativeApp.analysisOpen||!player()||!button||child(d,0)!==panel)return;
  deadline=Date.now()+2400;panel=null;
  button.clicked();
 }
 function locate(o,depth){
  if(!o||!o.visible||depth>8)return null;
  if(o.spectrumIndexList&&o.peakholdIndexList)return o;
  var k=o.children||[];
  for(var i=0;i<k.length;i++){var result=locate(k[i],depth+1);if(result)return result;}
  return null;
 }
 function sample(){
  var p=spectrumPage();
  if(!p)return {live:false};
  var out=p.output_device_connect,t=Date.now(),meta=p.meta_data||{};
  var key=String(p.entry_id)+"/"+String(p.currentry_playtrack_num)+"/"+String(out);
  var at=Number(p.currently_playing_time),duration=Number(p.total_playback_time);
  if(p!==meterPage||key!==track||at<lastTime||lastTime>=0&&at-lastTime>3000){
   resetMeter();track=key;meterPage=p;epoch++;
  }
  if(lastTime!==at){lastTime=at;changed=t;}
  var d={live:false,series:key+"/"+epoch,stamp:t,seq:++serial,
         output:out===3?"usb":out===4?"sony-bluetooth":"",
         title:String(meta.play_title||"").slice(0,100),artist:String(meta.artist_name||"").slice(0,80),
         hires:!!meta.is_high_resolution,trackNo:p.currentry_playtrack_num,tracks:p.total_playtrack_num};
  if(duration>0&&at>=0){d.elapsed=Math.min(at,duration);d.duration=duration;}
  if(out===3||out===4){meter=null;d.hint="Sony 当前输出未提供频谱";return d;}
  if((!meter||!meter.visible)&&t>=nextLookup){meter=locate(p,0);nextLookup=t+300;}
  d.hint="等待 Sony 原生频谱";
  if(!meter||!meter.visible||t-changed>2200)return d;
  var a=meter.spectrumIndexList,h=meter.peakholdIndexList;
  if(!a||a.length!==12||!h||h.length!==12)return d;
  var m=[],peak=[],max=0,held=0,active=0;
  for(var i=0;i<12;i++){
   var v=a[i],k=h[i];
   var current=typeof v==="number"&&v>=0&&v<=30?31-v:0;
   var high=typeof k==="number"&&k>=0&&k<=30?31-k:0;
   if(current)active++;
   max=Math.max(max,current);held=Math.max(held,high);
   m.push(current/31);peak.push(high/31);
  }
  if(!active)return d;
  d.live=true;d.mono=m;d.hold=peak;d.maxStep=max;d.heldStep=held;d.bands=active;
  d.hint=d.title?(d.title+(d.artist?"  /  "+d.artist:"")):"Sony 原生频谱 · 31 级";
  return d;
 }
 function uninstall(){afterSwipe.stop();resetMeter();stopped=true;panel=null;deadline=0;if(nativeApp&&nativeApp.analysisSony===bridge)nativeApp.closeAnalyzer();}
 Timer {interval:250;repeat:true;running:!bridge.stopped&&!!bridge.rootItem&&!!bridge.nativeApp&&!bridge.nativeApp.visible;onTriggered:bridge.refresh()}
 Rectangle {
  id:entry;objectName:"SonyAnalysisAction"
  parent:bridge.panel||bridge
  visible:!!bridge.panel
  x:0;y:parent.height+2;width:parent.width;height:78;z:10
  color:tap.pressed?"#4c4c4c":"#242424";radius:4
  Text {x:20;anchors.verticalCenter:parent.verticalCenter;text:"分析";color:"white";font.pixelSize:24;font.family:bridge.nativeApp?bridge.nativeApp.uiFont:"sans-serif"}
  Row {x:parent.width-62;y:23;spacing:4
   Repeater {model:[16,28,22,12]
    Rectangle {width:4;height:modelData;y:(30-height)/2;color:"#ff742c"}
   }
  }
  MouseArea {id:tap;anchors.fill:parent;onClicked:bridge.activate()}
 }
}
