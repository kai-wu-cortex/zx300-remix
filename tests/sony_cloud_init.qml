// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.0
Item {
 id:scene;width:480;height:800
 Item {id:swipeItem;Item {Item {width:480;height:800}}}
 Item {objectName:"SwipeGrid";property bool pressed:false;signal finishedAnimation()}
 Item {
  id:home;width:480;height:600
  property var function_icon_info:({dac_icon_normal:""})
  property int icons:12
  property int sensme:10
  property var icon_list:({
   count:function(){return home.icons;},
   get:function(i){return {icon_name:i===home.sensme?"SensMe channels":"other"};}
  })
  Flickable {
   id:stock;width:480;height:400;y:94;contentWidth:960;contentHeight:400
   property int columnCount:2;property int iconCountPerPage:8;property int pageCount:2
   property int cellWidth:240;property int cellHeight:100;property bool iconAnimation:false
   function gridViewBinding(page){}
  }
  Flickable {id:pager;objectName:"ZX300SonyHomeMotion";width:480;height:400;y:94;contentWidth:960;contentHeight:400;clip:true}
 }
 property int creates:0
 property int attempts:0
 property bool mockApi:false
 QtObject {id:styleA}
 QtObject {id:styleB}
 property var selectedStyle:styleA
 function replaceStyle(){selectedStyle=styleB;}
 function deliver(){
  attempts++;
  var forward={createQmlObject:function(source,owner,name){
   scene.creates++;return Qt.createQmlObject(source,owner,name);
  }};
  return (function(Qt){
    var tag="test"+scene.attempts,viewstyle=scene.selectedStyle;
    var launchUrl=scene.mockApi?"mock:/open":"open";
    /* dispatch */
  })(forward);
 }
 function removeGuard(){
  for(var i=0;i<children.length;i++){
   if(children[i].objectName==="ZX300SonyBluetoothGuard"){children[i].destroy();return;}
  }
 }
 TestCase {
  name:"SonyCloudInit"
  when:windowShown
  function dispatch(label,expected){
   var before=scene.creates;
   compare(scene.deliver(),"ZX300_CLOUD_READY_test"+scene.attempts,label);
   var created=scene.creates-before;
   compare(created,expected,label);
   wait(50); // Let deferred .destroy() calls run.
   var roots=0,app=null;
   for(var i=0;i<scene.children.length;i++){
    if(scene.children[i].objectName==="ZX300NativeCloud"){roots++;app=scene.children[i];}
   }
   compare(roots,1,label);
   console.log("INIT_CASE "+label+" "+created);
   return app;
  }
  function test_repeat(){
   var first=dispatch("cold",6);
   first.visible=true;
   first.page="player";
   first.openAnalyzer(null);
   var panel=findChild(first,"AudioAnalyzer");
   verify(!!panel);
   panel.reply(200,JSON.stringify({live:true,series:1,seq:1,stamp:1000,left:[-12],water:[-10]}),0);
   var again=dispatch("repeat-while-analyzer-open",0);
   verify(again===first&&findChild(again,"AudioAnalyzer")===panel);
   first.closeAnalyzer();
   first.visible=false;
   dispatch("repeat-after-close",0);
   scene.removeGuard();
   wait(50);
   verify(!findChild(scene,"ZX300SonyBluetoothGuard"));
   var replacement=dispatch("missing-guard",6);
   replacement.shellReady=false;
   dispatch("partial-marker",6);
   dispatch("repeat-after-repair",0);
   scene.replaceStyle();
   dispatch("style-changed",6);
   var host=dispatch("repeat-style",0);
   var entry=host.shellApple;
   verify(!!entry && !entry.application);
   verify(entry.placeInLibrary(home));
   compare(entry.parent,pager.contentItem);
   compare(entry.librarySlot,12);
   compare(entry.x,480);compare(entry.y,200);
   pager.contentX=480;
   compare(entry.mapToItem(pager,0,0).x,0);
   stock.iconAnimation=true;verify(!entry.visible);home.sensme=11;
   stock.iconAnimation=false;
   compare(entry.librarySlot,12);
   home.icons=14;verify(!entry.visible);verify(entry.placeInLibrary(home));compare(entry.librarySlot,14);
   home.icons=16;verify(!entry.placeInLibrary(home));verify(!entry.visible);
   home.icons=12;stock.pageCount=1;verify(!entry.placeInLibrary(home));
   stock.pageCount=2;verify(entry.placeInLibrary(home));
   host.visible=true;verify(!entry.visible);host.visible=false;
   verify(!findChild(scene,"ZX300AppleMusic"));
   // Use a non-transport URL: exercise the real embedded Apple UI without
   // making any network request. Only the clicked app gets constructed.
   scene.mockApi=true;home.sensme=10;
   host=dispatch("apple-only",6);
   entry=host.shellApple;
   verify(!findChild(scene,"ZX300SonyWiliEntry"));
   verify(entry.placeInLibrary(home));
   compare(entry.librarySlot,12);
   verify(entry.visible);
   mouseClick(findChild(entry,"SonyAppleLibraryHit"),60,40);
   verify(!entry.failed && !!entry.application);
   var apple=entry.application;
   compare(apple.objectName,"ZX300AppleMusic");
   compare(apple.api,host.api);
   verify(apple.pinyin===host.pinyin && apple.pinyinPhrases===host.pinyinPhrases);
   verify(!host.visible && !entry.visible);
   entry.openApp();verify(entry.application===apple);
   compare(dispatch("repeat-apple-open",0).shellApple.application,apple);
   apple.dismissed();wait(50);
   verify(!entry.application && !findChild(scene,"ZX300AppleMusic"));
   verify(entry.visible);
  }
 }
}
