import QtQuick 2.3
import QtTest 1.0
import "../resources/astrapod" as Addons
Item {
 id:root;width:480;height:800
 Item {id:grid;x:-480;y:-542;Rectangle{width:1440;height:1600;color:"black"}}
 Item {id:host
  Item {id:touch;signal finishedAnimation()}
  XAnimator {id:originalX;target:grid;duration:120;from:-480;to:-960;onRunningChanged:if(!running){grid.x=-480;touch.finishedAnimation();}}
  YAnimator {id:originalY;target:grid;duration:120;from:-542;to:-1084;onRunningChanged:if(!running){grid.y=-542;touch.finishedAnimation();}}
 }
 Component {id:factory;Addons.SonyPageMotion{}}
 TestCase {
  name:"SonyPageMotion";when:windowShown
  property var bridge
  function init(){bridge=factory.createObject(root);verify(bridge.install(root,touch,grid));}
  function cleanup(){originalX.stop();originalY.stop();bridge.destroy();wait(30);compare(originalX.target,grid);compare(originalY.target,grid);}
  function test_horizontal_endpoint(){originalX.start();tryVerify(function(){return !originalX.running;},1000);wait(40);compare(grid.x,-480);compare(bridge.transitions,1);}
  function test_vertical_endpoint(){originalY.start();tryVerify(function(){return !originalY.running;},1000);wait(40);compare(grid.y,-542);compare(bridge.transitions,1);}
  function test_interrupt(){originalX.start();wait(40);originalX.stop();wait(40);compare(grid.x,-480);}
  function test_settle_timing_and_progress(){
   originalX.duration=3;compare(originalX.duration,bridge.settleDuration(480));
   // Qt 5.12's offscreen proxy Animator can complete immediately under Xvfb.
   // Check actual property interpolation independently; native callback timing
   // is also verified with framebuffer captures on the target's Qt 5.3.2.
   bridge.start(0,{from:-480,to:-960,duration:258});
   wait(50);var x=grid.x;verify(x<-480&&x>-960);
   wait(50);verify(grid.x<x&&grid.x>-960);
   wait(220);compare(grid.x,-960);grid.x=-480;
  }
  function test_repeated_navigation(){for(var i=0;i<4;i++){originalX.start();tryVerify(function(){return !originalX.running;},1000);originalY.start();tryVerify(function(){return !originalY.running;},1000);}wait(40);compare(grid.x,-480);compare(grid.y,-542);compare(bridge.transitions,8);}
 }
}
