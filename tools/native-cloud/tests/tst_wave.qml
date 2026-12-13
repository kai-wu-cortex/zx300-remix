// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {
  id:app
  function art(id){return "";}
  function poll(){}
  function action(cmd,arg,opts){spec.command=cmd;spec.opts=opts||{};}
  function request(method,path,body,done){
   spec.paths.push(path);
   if(path==="wave-card")done(200,'{"seconds":3661,"artist":"A","song":"B","level":4,"days":5}');
   else if(path==="analysis-health")done(200,'{"pressure":0,"cpu":29}');
  }
 }
 TestCase {
  id:spec;name:"WaveLibrary";when:windowShown
  property string command:""
  property var opts:({})
  property var paths:[]
  function item(n){return findChild(app,n);}
  function init(){
   app.api="";app.visible=true;app.history=[];app.page="list";app.listing="cached";app.flowVertical=false;
   var songs=[];for(var i=0;i<12;i++)songs.push({id:String(i+1),name:"曲目 "+i,artist:"歌手",duration:190000});
   app.rows=songs;app.sessionData={active:true,network:"disconnected",player:{running:false,song:songs[0]},queue:songs};
   command="";opts={};paths=[];app.openFlow();wait(300);
  }
  function cleanup(){app.api="";app.visible=false;}
  function test_choose_then_offline(){
   var w=item("WaveLibrary");verify(!!w);
   var flow=item("CloudCoverFlow");mouseClick(flow,380,240);compare(w.selected,1);compare(command,"");wait(350);
   mouseClick(flow,234,240);compare(command,"play");verify(opts.offline);compare(opts.index,1);compare(opts.queue.length,12);
   compare(app.page,"player");tryVerify(function(){return !item("WaveLibrary");});
  }
  function test_shelf_wrap_and_wall(){
   var w=item("WaveLibrary"),flow=item("CloudCoverFlow");
   verify(!w.showWall);compare(item("WaveJacket0").angle,0);
   compare(item("WaveJacket11").angle,70);compare(item("WaveJacket1").angle,-70);
   mouseClick(flow,84,240);wait(350);compare(w.selected,11);compare(command,"");
   mouseClick(item("WaveLayout"));verify(w.showWall);wait(100);
   mouseClick(item("WaveLayout"));wait(100);compare(item("WaveJacket11").angle,0);compare(command,"");
  }
  function test_short_cache(){
   app.back();app.rows=app.rows.slice(0,2);app.openFlow();wait(300);
   var flow=item("CloudCoverFlow");mouseClick(flow,85,225);wait(320);compare(flow.currentIndex,1);
   mouseClick(flow,380,225);wait(320);compare(flow.currentIndex,0);compare(command,"");
   app.back();app.rows=app.rows.slice(0,1);app.openFlow();wait(300);
   flow=item("CloudCoverFlow");mouseClick(flow,85,225);wait(320);compare(flow.currentIndex,0);compare(command,"");
   mouseClick(flow,230,225);compare(command,"play");verify(opts.offline);compare(opts.index,0);
  }
  function test_mini_player_is_independent(){
   app.sessionData={active:true,player:{running:true,song:app.rows[5]}};
   mouseClick(item("CloudCoverFlow"),380,225);wait(350);
   var w=item("WaveLibrary");compare(w.selected,1);compare(w.displaySong.id,app.rows[5].id);
   mouseClick(item("WavePlay"));compare(command,"toggle");compare(app.page,"flow");
   mouseClick(item("CloudCoverFlow"),234,225);compare(command,"play");compare(opts.index,1);verify(opts.offline);
  }
  function test_landscape_and_edge_back(){
   var w=item("WaveLibrary"),b=item("WaveBody"),flow=item("CloudCoverFlow");
   verify(!item("WaveTab2"));mouseClick(item("CloudFlowOrientation"));
   compare(b.rotation,90);compare(b.width,800);compare(b.height,480);
   verify(!item("WaveTab0").visible&&!item("CloudNavBack").visible&&!item("WavePlay").visible);
   mouseClick(app,210,595);wait(340);compare(w.selected,1);compare(command,"");
   mousePress(app,210,10);mouseMove(app,210,90,30);mouseRelease(app,210,105);
   verify(!w.wide);compare(w.selected,1);compare(app.page,"flow");compare(b.rotation,0);
   verify(item("CloudNavBack").visible&&item("WavePlay").visible);
  }
  function test_portrait_button_and_unshaded_edges(){
   var w=item("WaveLibrary");
   verify(!item("WavePortrait").visible);verify(!!item("WaveEdgeShade0"));
   mouseClick(item("CloudFlowOrientation"));wait(50);
   verify(item("WavePortrait").visible);verify(!item("WaveEdgeShade0")&&!item("WaveEdgeShade1"));
   compare(item("WaveJacket3").opacity,1);compare(item("WaveJacket9").opacity,1);
   mouseClick(app,210,595);wait(320);compare(w.selected,1);
   // Landscape (736,37) is (443,736) on the portrait touchscreen.
   mouseClick(app,443,736);verify(!w.wide);compare(w.selected,1);compare(app.page,"flow");
   verify(!!item("WaveEdgeShade0"));verify(!item("WavePortrait").visible);
   mouseClick(item("WaveLayout"));mouseClick(item("CloudFlowOrientation"));wait(50);
   mouseClick(app,443,736);verify(!w.wide);verify(w.showWall);compare(w.selected,1);
   mouseClick(item("CloudFlowOrientation"));w.pressure=2;wait(50);verify(!item("WaveWall"));
   mouseClick(app,443,736);verify(!w.wide);compare(command,"");
  }
  function test_fling_then_stop(){
   var flow=item("CloudCoverFlow");
   mousePress(flow,350,240);
   for(var i=1;i<=5;i++)mouseMove(flow,350-30*i,240,20);
   mouseRelease(flow,200,240);
   verify(flow.currentIndex>1,"a quick one-cover flick should coast beyond the first cover");
   verify(flow.moving);var atLift=flow.position;wait(90);verify(flow.position>atLift);
   mousePress(flow,234,230);var held=flow.position;wait(80);compare(flow.position,held);
   mouseRelease(flow,234,230);wait(350);verify(!flow.moving);compare(command,"");
  }
  function test_drag_and_hold(){
   var flow=item("CloudCoverFlow");
   mousePress(flow,340,240);mouseMove(flow,265,240,30);mouseMove(flow,195,240,30);
   wait(145);mouseRelease(flow,195,240);wait(320);
   compare(flow.currentIndex,1);compare(command,"");
  }
  function test_column_motion(){
   var w=item("WaveLibrary");mouseClick(item("WaveLayout"));wait(110);
   var left=item("WaveColumn0"),middle=item("WaveColumn1"),a=left.offset,b=middle.offset;
   wait(200);verify(left.offset>a&&middle.offset<b);verify(!app.sceneMoving);
   w.screenOff=true;a=left.offset;b=middle.offset;wait(105);compare(left.offset,a);compare(middle.offset,b);
   w.screenOff=false;
   mousePress(left,60,315);var held=left.offset;b=middle.offset;wait(110);
   compare(left.offset,held);verify(middle.offset<b);
   mouseMove(left,60,230,30);mouseMove(left,60,150,30);verify(app.sceneMoving);
   mouseRelease(left,60,150);var released=left.offset;wait(90);
   verify(left.offset>released);compare(command,"");
   tryVerify(function(){return !app.sceneMoving;},1300);
   mouseClick(left,70,200);verify(w.hasSelection);var selected=w.selected;compare(command,"");
   mouseClick(left,70,200);compare(command,"play");compare(opts.index,selected);verify(opts.offline);
  }
  function test_small_wall(){
   app.back();app.rows=app.rows.slice(0,4);app.openFlow();wait(300);
   mouseClick(item("WaveLayout"));mouseClick(item("CloudFlowOrientation"));
   compare(item("WaveWall").columns,4);
   for(var i=0;i<4;i++){
    var lane=item("WaveColumn"+i);
    compare(lane.songAt(0),i);compare(lane.songAt(-1),(i+3)%4);
    compare(lane.songAt(4),i);
   }
   app.back();app.back();app.rows=app.rows.slice(0,1);app.openFlow();wait(300);
   mouseClick(item("WaveLayout"));mouseClick(item("CloudFlowOrientation"));
   var single=item("WaveColumn0");compare(single.pool,1);compare(single.offset,0);
   wait(140);compare(single.offset,0);
   mouseClick(app,240,400);compare(command,"");mouseClick(app,240,400);
   compare(command,"play");compare(opts.index,0);verify(opts.offline);
  }
  function test_wide_wall_pressure(){
   var w=item("WaveLibrary");mouseClick(item("WaveLayout"));mouseClick(item("CloudFlowOrientation"));
   compare(item("WaveWall").columns,5);verify(!item("WaveLayout").visible);
   w.pressure=1;wait(60);var c=item("WaveColumn2"),pos=c.offset;wait(120);compare(c.offset,pos);
   w.pressure=2;wait(60);verify(!item("WaveWall"));app.back();verify(!w.wide);
   w.pressure=0;wait(60);compare(item("WaveWall").columns,3);
  }
  function test_card(){
   app.api="http://fixture/";var w=item("WaveLibrary");mouseClick(item("WaveTab1"));wait(50);
   compare(w.stats.level,4);compare(w.timeText(w.stats.seconds),"1 小时 1 分");
   mouseClick(item("WaveFlip"));wait(520);verify(item("WaveIdentity").backSide);
   mouseClick(item("WaveFlip"));wait(520);verify(!item("WaveIdentity").backSide);
   app.back();compare(app.page,"list");compare(app.listing,"cached");tryVerify(function(){return !item("WaveLibrary");});
  }
  function test_other_lists_unchanged(){
   app.back();app.listing="favorites";app.openFlow();
   tryVerify(function(){return !item("WaveLibrary");});verify(!!item("CloudCoverFlow"));
  }
 }
}
