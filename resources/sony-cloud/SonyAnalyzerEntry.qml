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
 property var panel:null
 property var meter:null
 property var meterPage:null
 property double deadline:0
 property double lastTime:-1
 property double changed:0
 property int serial:0
 property bool stopped:false
 function child(p,i){return p&&p.children&&p.children.length>i?p.children[i]:null;}
 function currentDialog(){
  var loader=child(child(child(rootItem,6),0),2);
  return loader&&loader.item&&loader.item.visible?loader.item:null;
 }
 function player(){
  var area=child(child(swipe,0),0);
  if(!area)return null;
  for(var i=0;i<area.children.length;i++){
   var p=area.children[i].item;
   if(p&&p.visible&&p.is_activated&&p.currently_playing_time!==undefined&&p.total_playback_time!==undefined)return p;
  }
  return null;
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
   if(!d&&player()){
    deadline=0;meter=null;meterPage=null;lastTime=-1;
    nativeApp.openAnalyzer(bridge);
   }
   return;
  }
  if(nativeApp.analysisOpen){
   panel=null;
   if(nativeApp.analysisSony===bridge&&!player())nativeApp.closeAnalyzer();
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
  if(!o||depth>5)return null;
  if(o.spectrumIndexList&&o.peakholdIndexList)return o;
  var k=o.children||[];
  for(var i=0;i<k.length;i++){var result=locate(k[i],depth+1);if(result)return result;}
  return null;
 }
 function sample(){
  var p=player();
  if(!p)return {live:false};
  var out=p.output_device_connect;
  if(out===3||out===4)return {live:false,output:out===3?"usb":"sony-bluetooth",hint:"Sony 当前输出未提供频谱"};
  if(!meter||meterPage!==p){meter=locate(p,0);meterPage=p;lastTime=-1;}
  if(!meter||!meter.visible)return {live:false,hint:"等待 Sony 原生频谱"};
  var a=meter.spectrumIndexList,h=meter.peakholdIndexList;
  if(!a||a.length!==12)return {live:false};
  var m=[],peak=[],ok=false;
  for(var i=0;i<12;i++){
   var v=a[i],k=h&&h[i];
   if(v>=0&&v<=30)ok=true;
   m.push(v>=0&&v<=30?(31-v)/31:0);
   peak.push(k>=0&&k<=30?(31-k)/31:0);
  }
  if(lastTime!==p.currently_playing_time){lastTime=p.currently_playing_time;changed=Date.now();}
  if(!ok||Date.now()-changed>2200)return {live:false,hint:"等待 Sony 原生频谱"};
  return {live:true,stamp:Date.now(),series:String(p.entry_id),seq:++serial,mono:m,hold:peak};
 }
 function uninstall(){stopped=true;panel=null;deadline=0;if(nativeApp&&nativeApp.analysisSony===bridge)nativeApp.closeAnalyzer();}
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
