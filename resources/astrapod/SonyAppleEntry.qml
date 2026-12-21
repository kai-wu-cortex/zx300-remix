// SPDX-License-Identifier: MIT
import QtQuick 2.3
Rectangle {
 id: entry
 objectName: "ZX300SonyAppleEntry"
 property Item rootItem: null
 property Item swipe: null
 property Item nativeApp: null
 property Item homeItem: null
 property Item libraryPager: null
 property Item scrollingPager: null
 property int librarySlot: -1
 property string applicationSource: ""
 property Item application: null
 property string sessionApi: ""
 property bool failed: false
 property bool stopped: false
 readonly property bool occupied: !nativeApp || !nativeApp.shellReady ||
    nativeApp.visible || nativeApp.opening || nativeApp.closing || nativeApp.analysisOpen
 onOccupiedChanged: if(occupied && sessionApi)closeApp()

 width: libraryPager ? libraryPager.cellWidth : 240
 height: libraryPager ? libraryPager.cellHeight : 100
 x: libraryPager && librarySlot>=0 ? libraryPager.width + (librarySlot%libraryPager.columnCount)*width : 0
 y: libraryPager && librarySlot>=0 ? Math.floor((librarySlot%libraryPager.iconCountPerPage)/libraryPager.columnCount)*height : 0
 z: 91
 visible: !stopped && !!homeItem && homeItem.visible && !!libraryPager && !libraryPager.iconAnimation &&
          librarySlot>=0 && !occupied && !sessionApi && librarySlot===emptySlot(homeItem,libraryPager)
 color: hit.pressed ? "#202020" : "transparent"

 // Use the first unoccupied cell on the second library page.
 function emptySlot(home,grid) {
  var model=home.icon_list;
  if(!model || typeof model.get!=="function" || !(grid.pageCount>=2))return -1;
  var count=typeof model.count==="function" ? model.count() : model.count;
  var cols=grid.columnCount, per=grid.iconCountPerPage, end=per*2;
  if(!(cols>0 && per>0 && per%cols===0 && count>per && count<end && Math.floor(count)===count))return -1;
  return count;
 }
 function placeInLibrary(home){
  var queue=[home],grid=null,pager=null;
  for(var n=0;n<queue.length && n<250;n++){
   var item=queue[n];
   if(item===entry)continue;
   if(typeof item.gridViewBinding==="function" && item.contentItem)grid=item;
   if(item.objectName==="ZX300SonyHomeMotion" && item.contentItem)pager=item;
   var children=item.children || [];
   for(var j=0;j<children.length && queue.length<250;j++)queue.push(children[j]);
  }
  var next=grid ? emptySlot(home,grid) : -1;
  if(next<0){librarySlot=-1;return false;}
  homeItem=home;libraryPager=grid;
  scrollingPager=pager && (pager.library===undefined || pager.library===grid) ? pager : grid;
  parent=scrollingPager.contentItem;
  librarySlot=next;
  return true;
 }
 function refresh(){
  if(stopped || sessionApi)return;
  try{
   var c=swipe.children[0].children[0].children;
   for(var i=0;i<c.length;i++){
    var p=c[i].item;
    if(p && typeof p.daIconClicked==="function" && p.icon_list!==undefined){
     placeInLibrary(p);return;
    }
   }
  }catch(e){}
  librarySlot=-1;
 }
 Timer {interval:1500;repeat:true;running:!entry.stopped && !entry.sessionApi && !entry.occupied && (!entry.homeItem || entry.homeItem.visible);onTriggered:entry.refresh()}
 Connections {
  target:entry.libraryPager
  onIconAnimationChanged: if(!entry.libraryPager.iconAnimation && entry.homeItem)entry.placeInLibrary(entry.homeItem)
 }

 // Keep Apple Music out of the Sony scene until tapped. A Qt-version
 // mismatch in the optional app cannot invalidate the rest of the shell.
 function openApp(){
  if(!visible || !rootItem || !nativeApp.api || !applicationSource || closePending.running ||
     librarySlot!==emptySlot(homeItem,libraryPager))return;
  sessionApi=nativeApp.api;
  try{
   application=Qt.createQmlObject(applicationSource,overlay,"ZX300AppleMusic.qml");
   application.dismissed.connect(closeApp);
   application.pinyin=nativeApp.pinyin;
   application.pinyinPhrases=nativeApp.pinyinPhrases;
   application.api=sessionApi;
  }catch(e){failed=true;}
 }
 function cancelRequest(api){
  var xhr=new XMLHttpRequest();
  closePending.restart();
  xhr.onreadystatechange=function(){if(xhr.readyState===4)closePending.stop();};
  try{xhr.open("POST",api+"apple/close");xhr.send();}catch(e){closePending.stop();}
 }
 Timer {id:closePending;interval:1800}
 function closeApp(){
  if(!sessionApi)return;
  var api=sessionApi;
  sessionApi="";failed=false;
  if(application){
   application.visible=false;
   application.destroy();
   application=null;
  }
  cancelRequest(api);
 }
 function uninstall(){stopped=true;closeApp();}

 Item {x:12;y:(entry.height-height)/2;width:64;height:64
  Image {id:ring;x:-26;y:-12;width:115;height:88;smooth:false
   source:entry.homeItem && entry.homeItem.function_icon_info ? entry.homeItem.function_icon_info["dac_icon_normal"] || "" : ""}
  Rectangle {anchors.fill:parent;radius:32;color:"transparent";border.color:"#aaaaaa";border.width:1;visible:ring.status!==Image.Ready;antialiasing:true}
  Rectangle {x:4;y:4;width:56;height:56;radius:28;color:"black";antialiasing:true}
  Row {anchors.centerIn:parent;spacing:3;height:36
   Repeater {model:[12,23,32,19,27,13];delegate:Rectangle {
    width:3;height:modelData;radius:1.5;anchors.verticalCenter:parent.verticalCenter;color:"#ff536b"
   }}
  }
 }
 Text {x:84;width:entry.width-92;anchors.verticalCenter:parent.verticalCenter;text:"Apple Music";color:"#eeeeee";font.pixelSize:22;elide:Text.ElideRight}
 MouseArea {id:hit;objectName:"SonyAppleLibraryHit";anchors.fill:parent;onClicked:entry.openApp()}
 Item {
  id:overlay;parent:entry.rootItem;anchors.fill:parent;z:100000;visible:entry.sessionApi!==""
  MouseArea {anchors.fill:parent}
  Rectangle {visible:entry.failed;anchors.fill:parent;z:100001;color:"#101013"
   Text {anchors.centerIn:parent;text:"无法打开 Apple Music\n轻触返回";horizontalAlignment:Text.AlignHCenter;color:"white";font.pixelSize:24}
   MouseArea {anchors.fill:parent;onClicked:entry.closeApp()}
  }
 }
}
