// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {
  id:app
  function art(id){return spec.holdHealth&&id?Qt.resolvedUrl("artwork-fixture.png")+"?id="+id:"";}
  function poll(){}
  function action(cmd,arg,opts){spec.command=cmd;spec.opts=opts||{};}
  function request(method,path,body,done){
   spec.paths.push(path);
   if(path==="wave-card")done(200,'{"seconds":3661,"artist":"A","song":"B","level":4,"days":5}');
   else if(path==="analysis-health"){
    if(spec.holdHealth)spec.healthReads.push(done);
    else done(200,'{"pressure":0,"cpu":29}');
   }
   else if(path.indexOf("catalog/")===0){
    var parts=path.split("/"),start=Number(parts[2]),limit=Number(parts[3]),items=[];
    for(var i=start;i<Math.min(start+limit,rows.length);i++)items.push({id:String(i+1),name:"曲目 "+i});
    done(200,JSON.stringify({offset:start,total:rows.length,items:items}));
   }
  }
 }
 // The large catalog fixture holds no song array. Simulate delivery by
 // changing only the revision, like the native host after a page read.
 QtObject {
  id:feed
  property var rows:({catalog:"641",length:1000000})
  property int catalogRevision:0
  property var probe:({})
  property string uiFont:app.uiFont
  property int artThumbnailSize:160
  property string api:""
  property var player:({})
  property var song:({})
  property var sessionData:({hold:true})
  function catalogRow(i){
   probe.reads.push(i);
   return probe.ready&&i!==probe.missing?{id:String(i+1),name:"曲目 "+i}:null;
  }
  function cachedArt(row){return "";}
  function playFlow(i){probe.played.push(i);}
 }
 TestCase {
  id:spec;name:"WaveLibrary";when:windowShown
  property string command:""
  property var opts:({})
  property var paths:[]
  property bool holdHealth:false
  property var healthReads:[]
  function item(n){return findChild(app,n);}
  function init(){
   holdHealth=false;healthReads=[];
   app.api="";app.visible=true;app.history=[];app.page="list";app.listing="cached";app.flowVertical=false;
   var songs=[];for(var i=0;i<12;i++)songs.push({id:String(i+1),name:"曲目 "+i,artist:"歌手",duration:190000});
   app.rows=songs;app.sessionData={active:true,network:"disconnected",player:{running:false,song:songs[0]},queue:songs};
   command="";opts={};paths=[];app.openFlow();wait(300);
  }
  function cleanup(){app.api="";app.visible=false;}
  function test_health_budget_gates_new_and_retired_hosts(){
   app.back();holdHealth=true;app.api="http://fixture/";app.openFlow();
   var w=item("WaveLibrary"),body=item("WaveBody");
   verify(!body.active);compare(w.visibleArtIds(),[]);compare(healthReads.length,1);
   var old=healthReads.shift();app.api="http://fixture2/";
   old(200,'{"pressure":0}');verify(!body.active);verify(w.checking);
   healthReads.shift()(200,'{"pressure":0,"artPressure":2,"flowRadius":0}');
   verify(!body.active);
   w.health();healthReads.shift()(200,'{"pressure":0}');
   verify(body.active);compare(w.flowRadius,3);
   w.health();healthReads.shift()(0,"");verify(!body.active);
   w.health();healthReads.shift()(200,'{"pressure":0,"artPressure":1,"flowRadius":0.5}');
   verify(!body.active);
   w.health();healthReads.shift()(200,'{"pressure":0,"artPressure":0,"flowRadius":3}');
   verify(body.active);compare(w.visibleArtIds().length,7);
   app.api="";verify(!body.active,"a disconnected host must not allow unbudgeted covers");
  }
  function test_host_radius_preserves_overlap_and_limits_downloads(){
   app.back();holdHealth=true;app.api="http://fixture/";app.openFlow();
   var w=item("WaveLibrary");
   healthReads.shift()(200,'{"pressure":0,"artPressure":1,"flowRadius":1}');
   var strip=item("CloudCoverFlow"),shared=item("WaveArt1");
   tryCompare(shared,"status",Image.Ready);verify(!shared.cache);
   compare(w.visibleArtIds(),["1","2","12"]);compare(String(item("WaveArt2").source),"");
   compare(String(item("WaveMiniArt").source),"");
   strip.position=1;w.selected=1;
   compare(w.visibleArtIds(),["2","3","1"]);compare(item("WaveArt1"),shared);compare(shared.status,Image.Ready);
   w.health();healthReads.shift()(200,'{"pressure":0,"artPressure":1,"flowRadius":0}');
   compare(w.visibleArtIds(),["2"]);compare(item("WaveArt1"),shared);compare(shared.status,Image.Ready);
   compare(String(item("WaveArt0").source),"");compare(String(item("WaveArt2").source),"");
   w.showWall=true;verify(!item("WaveTileArt1").cache);
  }
  function test_thumbnail_poll_only_reads_bound_songs(){
   app.back();
   var songs=[],reads=0;
   for(var i=0;i<500;i++)songs.push({id:String(i+1),name:"Track",artLocal:true});
   app.rows=songs;app.openFlow();
   var w=item("WaveLibrary"),strip=item("CloudCoverFlow");
   strip.position=482;w.selected=482;
   compare(w.visibleArtRows()[0],songs[482]);
   Object.defineProperty(songs[10],"id",{get:function(){reads++;return "11";}});
   app.sessionData={active:true,network:"connected",player:{}};
   app.api="http://fixture/";app.fetchVisibleArtwork();
   compare(reads,0,"do not scan offscreen songs to fetch visible artwork");
   w.showWall=true;verify(w.visibleArtRows().length>0);
   w.screenOff=true;compare(w.visibleArtRows().length,0);
  }
  function indexed(ready){
   feed.probe={ready:ready,missing:-1,reads:[],played:[]};
   var w=item("WaveLibrary");w.host=feed;
   return w;
  }
  function test_indexed_flow_rebinds_and_wraps(){
   var w=indexed(false),strip=item("CloudCoverFlow");
   compare(strip.count,1000000);
   compare(w.visibleArtIds().length,0);
   mouseClick(strip,234,240);compare(feed.probe.played.length,0);
   feed.probe.reads=[];feed.probe.ready=true;feed.catalogRevision++;
   compare(w.chosen.id,"1");compare(item("WaveJacket999999").song.id,"1000000");
   verify(!item("WaveArt0").cache);
   verify(feed.probe.reads.length<=8);
   var n=feed.probe.reads.length;
   compare(w.visibleArtIds(),["1","2","1000000","3","999999","4","999998"]);
   compare(feed.probe.reads.length,n,"artwork polling must reuse visible rows");
   strip.position=999999;w.selected=999999;
   compare(w.chosen.id,"1000000");mouseClick(strip,234,240);
   compare(feed.probe.played,[999999]);
   feed.probe.missing=999999;feed.catalogRevision++;
   verify(!w.chosen.id);verify(w.visibleArtIds().indexOf("1000000")===-1);
   w.play();compare(feed.probe.played.length,1);
  }
  function test_indexed_wall_only_resident_rows(){
   var w=indexed(true);w.selected=543210;
   feed.probe.reads=[];w.showWall=true;
   var wall=item("WaveWall");compare(wall.count,1000000);
   verify(feed.probe.reads.length<=13,"the portrait wall should only read its 12 cells and focus");
   var n=feed.probe.reads.length,ids=w.visibleArtIds();
   verify(ids.indexOf("543211")!==-1);verify(ids.length<=12);compare(feed.probe.reads.length,n);
   w.wide=true;tryVerify(function(){return !w.turning;},1000);
   feed.probe.reads=[];feed.catalogRevision++;
   verify(w.visibleArtIds().length>12);
   verify(feed.probe.reads.length<=21,"the landscape wall should only read its 20 cells and focus");
   feed.probe.ready=false;feed.catalogRevision++;
   compare(w.visibleArtIds().length,0);w.pick(543210,2);w.pick(543210,2);
   verify(!w.hasSelection);compare(feed.probe.played.length,0);
   feed.probe.ready=true;feed.catalogRevision++;
   w.pick(543210,2);w.pick(543210,2);compare(feed.probe.played,[543210]);
   w.screenOff=true;feed.probe.reads=[];feed.catalogRevision++;compare(feed.probe.reads.length,0);
   w.screenOff=false;verify(w.visibleArtIds().length>0);
   w.pressure=2;feed.probe.reads=[];feed.catalogRevision++;compare(feed.probe.reads.length,0);
   w.pressure=0;w.section=1;feed.probe.reads=[];feed.catalogRevision++;compare(feed.probe.reads.length,0);
  }
  function test_indexed_wall_window_reaches_tail_and_stops(){
   app.back();app.page="player";
   // A one-row tail block forces the central lane across the final two
   // blocks and back to row zero. Other lanes are far apart.
   app.sessionData={active:true,hold:true,player:{offlineOnly:true,catalog:"881",catalogTotal:999993,catalogIndex:999991}};
   paths=[];app.openFlow();
   var w=item("WaveLibrary");compare(w.selected,999991);
   tryVerify(function(){return w.visibleArtIds().length===7;},1500);
   compare(w.chosen.id,"999992");verify(paths.length<=3);
   w.showWall=true;w.wide=true;
   tryVerify(function(){return !w.turning&&w.visibleArtIds().length===20;},2000);
   var calls=paths.length,ids=w.visibleArtIds();
   verify(ids.indexOf("999993")!==-1&&ids.indexOf("1")!==-1);
   verify(app.catalogWindow.pages.length<=12);verify(calls<=12);
   wait(150);compare(paths.length,calls,"all visible lanes must fit without evicting one another");
  }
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
   tryVerify(function(){return b.rotation>0&&b.rotation<90;},600,"expected an intermediate angle");
   tryVerify(function(){return b.rotation===90;},900);compare(b.width,800);compare(b.height,480);
   verify(!item("WaveTab0").visible&&!item("CloudNavBack").visible&&!item("WavePlay").visible);
   mouseClick(app,210,595);wait(340);compare(w.selected,1);compare(command,"");
   mousePress(app,210,10);mouseMove(app,210,90,30);mouseRelease(app,210,105);
   verify(!w.wide);compare(w.selected,1);compare(app.page,"flow");
   tryVerify(function(){return b.rotation>0&&b.rotation<90;},600);tryVerify(function(){return b.rotation===0;},900);
   verify(item("CloudNavBack").visible&&item("WavePlay").visible);
  }
  function test_portrait_button_and_unshaded_edges(){
   var w=item("WaveLibrary");
   verify(!item("WavePortrait").visible);verify(!!item("WaveEdgeShade0"));
   mouseClick(item("CloudFlowOrientation"));verify(!item("WavePortrait").visible,"no button before rotation");
   tryVerify(function(){return item("WaveBody").rotation===90&&!item("WaveLibrary").turning;},900);
   verify(item("WavePortrait").visible);verify(!item("WaveEdgeShade0")&&!item("WaveEdgeShade1"));
   compare(item("WaveJacket3").opacity,1);compare(item("WaveJacket9").opacity,1);
   mouseClick(app,210,595);wait(320);compare(w.selected,1);
   // Landscape (736,37) is (443,736) on the portrait touchscreen.
   mouseClick(app,443,736);verify(!w.wide);compare(w.selected,1);compare(app.page,"flow");
   tryVerify(function(){return item("WaveBody").rotation===0&&!item("WaveLibrary").turning;},900);
   verify(!!item("WaveEdgeShade0"));verify(!item("WavePortrait").visible);
   mouseClick(item("WaveLayout"));verify(w.showWall,"layout should be interactive again");
   mouseClick(item("CloudFlowOrientation"));tryVerify(function(){return item("WavePortrait").visible;},850);
   compare(item("WaveBody").rotation,90);
   mouseClick(app,443,736);verify(!w.wide,"portrait button missed the rotated hit area");
   verify(w.showWall,"wall mode must survive the round trip");compare(w.selected,1);
   tryVerify(function(){return item("WaveBody").rotation===0&&!item("WaveLibrary").turning;},900);
   mouseClick(item("CloudFlowOrientation"));verify(w.wide);w.pressure=2;wait(50);verify(!item("WaveWall"));
   verify(item("WavePortrait").visible,"critical pressure must leave the exit usable, angle "+item("WaveBody").rotation);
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
   tryVerify(function(){return item("WaveBody").rotation===90&&!item("WaveLibrary").turning;},900);compare(item("WaveWall").columns,4);
   for(var i=0;i<4;i++){
    var lane=item("WaveColumn"+i);
    compare(lane.songAt(0),i);compare(lane.songAt(-1),(i+3)%4);
    compare(lane.songAt(4),i);
   }
   app.back();tryVerify(function(){return item("WaveBody").rotation===0&&!item("WaveLibrary").turning;},900);app.back();app.rows=app.rows.slice(0,1);app.openFlow();wait(300);
   mouseClick(item("WaveLayout"));mouseClick(item("CloudFlowOrientation"));
   tryVerify(function(){return item("WaveBody").rotation===90&&!item("WaveLibrary").turning;},900);var single=item("WaveColumn0");compare(single.pool,1);compare(single.offset,0);
   wait(140);compare(single.offset,0);
   mouseClick(app,240,400);compare(command,"");mouseClick(app,240,400);
   compare(command,"play");compare(opts.index,0);verify(opts.offline);
  }
  function test_wide_wall_pressure(){
   var w=item("WaveLibrary");w.pressure=1;mouseClick(item("WaveLayout"));mouseClick(item("CloudFlowOrientation"));
   tryVerify(function(){return item("WaveBody").rotation===90&&!item("WaveLibrary").turning;},900);
   compare(item("WaveWall").columns,5);verify(!item("WaveLayout").visible);
   var start=[],speed=[];
   for(var j=0;j<5;j++)start.push(item("WaveColumn"+j).offset);
   wait(280);
   for(var k=0;k<5;k++){
    var d=item("WaveColumn"+k).offset-start[k];
    verify(k%2?d<0:d>0,"stationary or reversed column "+k);speed.push(Math.abs(d));
   }
   verify(speed[1]>speed[0]&&speed[2]>speed[3]);
   var c=item("WaveColumn2");
   app.sessionData={hold:true,player:{}};var held=c.offset;wait(150);compare(c.offset,held);
   app.sessionData={hold:false,player:{}};tryVerify(function(){return c.offset>held;},500);
   w.screenOff=true;held=c.offset;wait(155);compare(c.offset,held);
   w.screenOff=false;tryVerify(function(){return c.offset>held;},500);
   w.pressure=2;wait(60);verify(!item("WaveWall"));app.back();verify(!w.wide);
   w.pressure=0;wait(60);compare(item("WaveWall").columns,3);
  }
  function test_wall_fades_under_moderate_pressure(){
   var w=item("WaveLibrary"),b=item("WaveBody");w.pressure=1;
   mouseClick(item("WaveLayout"));mouseClick(item("CloudFlowOrientation"));
   var shade=item("WaveWallFade");
   verify(!!shade,"wall uses a single fade overlay");
   tryVerify(function(){return shade.opacity>0&&shade.opacity<1&&b.rotation===0;},500);
   verify(!item("WavePortrait").visible);verify(!b.enabled);
   tryVerify(function(){return shade.opacity>0&&b.rotation===90;},500);
   tryVerify(function(){return !w.turning&&b.rotation===90&&shade.opacity===0;},900);
   mouseClick(item("WavePortrait"));
   tryVerify(function(){return shade.opacity>0&&b.rotation===90;},500);
   tryVerify(function(){return shade.opacity>0&&b.rotation===0;},500);
   tryVerify(function(){return !w.turning&&b.rotation===0&&shade.opacity===0;},900);
   compare(item("WaveWall").columns,3);verify(item("WavePlay").visible);compare(command,"");
  }
  function test_wall_interrupt_and_reopen(){
   var w=item("WaveLibrary"),b=item("WaveBody");w.pressure=1;
   mouseClick(item("WaveLayout"));w.wide=true;wait(70);app.back();wait(40);
   w.screenOff=true;wait(40);w.screenOff=false;verify(!w.turning);compare(b.rotation,0);
   for(var n=0;n<3;n++){
    w.wide=true;tryVerify(function(){return !w.turning&&b.rotation===90;},950);
    w.wide=false;tryVerify(function(){return !w.turning&&b.rotation===0;},950);
    compare(b.scale,1);verify(item("WaveLayout").visible);
   }
   app.back();tryVerify(function(){return !item("WaveLibrary");});
   compare(app.page,"list");verify(!item("WaveWall"));
  }
  function test_card_turns_under_moderate_pressure(){
   var w=item("WaveLibrary");w.pressure=1;mouseClick(item("WaveTab1"));
   var card=item("WaveIdentity"),spin=card.transform[0];
   mouseClick(item("WaveFlip"));
   tryVerify(function(){return spin.angle>0&&spin.angle<180;},650);tryCompare(spin,"angle",180);
   verify(card.backSide);mouseClick(item("WaveFlip"));
   tryVerify(function(){return spin.angle>0&&spin.angle<180;},650);tryCompare(spin,"angle",0);
   verify(!card.backSide);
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
