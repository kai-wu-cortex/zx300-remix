import QtQuick 2.3
import QtTest 1.0
import "../resources/astrapod" as Addons
Item {
 id:root;width:480;height:400
 Flickable {id:library;width:480;height:400;contentWidth:960;contentHeight:400;clip:true
  property int pageCount:2
  property int pageIndex:0
  property bool iconAnimation:false
  property var swipeArea:hit
  property int taps:0
  property int holds:0
  property var boundPages: []
  property int bindingCalls: 0
  property bool gridsReady: true
  function gridViewBinding(p){bindingCalls++;if(!gridsReady)throw Error("Repeater not ready");var a=boundPages.slice();if(a.indexOf(p)<0)a.push(p);boundPages=a;}
  Row {id:icons;Rectangle {width:480;height:400;color:"#222222"} Rectangle{width:480;height:400;color:"#444444"}}
  MouseArea {id:hit;width:960;height:400;onClicked:library.taps++;onPressAndHold:{library.holds++;library.iconAnimation=true;}onReleased:library.iconAnimation=false}
 }
 MouseArea {
  id:selector;objectName:"swipeSelector";anchors.fill:library
  property var target:library
  property int registeredPresses:0
  signal pressedSelector()
  // Sony observes the press, then passes it to the icon/pager underneath.
  onPressed:{registeredPresses++;pressedSelector();mouse.accepted=false;}
 }
 Component {id:factory;Addons.SonyHomeMotion{}}
 TestCase {name:"SonyHomeMotion";when:windowShown
  property var pager
  function init(){library.pageCount=2;library.boundPages=[];library.bindingCalls=0;library.gridsReady=true;selector.registeredPresses=0;library.pageIndex=0;library.contentX=0;library.taps=0;library.holds=0;library.iconAnimation=false;pager=factory.createObject(root);verify(pager.install(library));wait(30);}
  function cleanup(){pager.uninstall();pager.destroy();wait(30);compare(hit.parent,library.contentItem);verify(library.interactive);compare(selector.z,0);}
  function test_model_arrives_after_install(){pager.uninstall();library.pageCount=0;library.boundPages=[];verify(pager.install(library));wait(30);compare(library.boundPages.length,0);library.pageCount=2;tryCompare(library,"boundPages",[0,1]);compare(library.pageIndex,0);}
  function test_delegates_arrive_after_page_count(){library.boundPages=[];library.gridsReady=false;pager.schedulePages();wait(40);compare(library.boundPages.length,0);library.gridsReady=true;tryVerify(function(){return library.boundPages.length===2;});}
  function test_uninstall_cancels_pending_prepare(){library.boundPages=[];pager.schedulePages();pager.uninstall();wait(40);compare(library.boundPages.length,0);}
  function test_drag_does_not_rebind_each_frame(){var before=library.bindingCalls;mousePress(root,400,160);mouseMove(root,350,160,40);mouseMove(root,260,160,40);mouseRelease(root,260,160);wait(400);compare(library.bindingCalls,before);}
  function test_tracks_finger_and_no_click(){mousePress(root,400,160);mouseMove(root,370,160,40);mouseMove(root,320,160,50);mouseMove(root,260,160,60);var before=pager.contentX;mouseMove(root,200,160,70);verify(Math.abs(pager.contentX-before-60)<3,"follow delta="+(pager.contentX-before));mouseRelease(root,200,160);wait(650);compare(library.taps,0);verify(pager.contentX===0||pager.contentX===480,"rest x="+pager.contentX);}
  function test_selector_above_pager(){verify(selector.z>pager.z);}
  function test_vertical_registration_both_pages(){
   for(var i=0;i<2;i++){
    library.pageIndex=i;pager.contentX=i*480;wait(30);
    mousePress(root,220,300);mouseMove(root,242,100,100);mouseRelease(root,242,100);wait(100);
    compare(selector.registeredPresses,i+1);
   }
  }
  function test_projection_direction(){compare(pager.choosePage(160,1100),1);compare(pager.choosePage(320,-1100),0);compare(pager.choosePage(40,0),0);compare(pager.choosePage(440,0),1);}
  function test_release_and_interrupt(){pager.contentX=170;pager.settle(1100);wait(50);verify(pager.contentX>170&&pager.contentX<480,"settle x="+pager.contentX+" width="+pager.width+" count="+pager.settles);mousePress(root,260,160);var x=pager.contentX;wait(100);compare(pager.contentX,x);mouseRelease(root,260,160);wait(650);verify(pager.contentX===0||pager.contentX===480,"rest x="+pager.contentX);}
  function test_tap_and_hold_preserved(){mouseClick(root,100,100);compare(library.taps,1);mousePress(root,100,100);wait(1000);compare(library.holds,1);verify(!pager.interactive);mouseRelease(root,100,100);}
  function test_reorder_page_change(){library.iconAnimation=true;library.contentX=480;compare(pager.contentX,480);library.iconAnimation=false;}
 }
}
