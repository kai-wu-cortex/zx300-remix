// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.0
Item {
 id:scene;width:480;height:800
 Item {id:swipeItem;Item {Item {width:480;height:800}}}
 Item {objectName:"SwipeGrid";property bool pressed:false;signal finishedAnimation()}
 property int creates:0
 property int attempts:0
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
    var tag="test"+scene.attempts,viewstyle=scene.selectedStyle,launchUrl="open",wiliUrl="";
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
   var first=dispatch("cold",5);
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
   var replacement=dispatch("missing-guard",5);
   replacement.shellReady=false;
   dispatch("partial-marker",5);
   dispatch("repeat-after-repair",0);
   scene.replaceStyle();
   dispatch("style-changed",5);
   dispatch("repeat-style",0);
  }
 }
}
