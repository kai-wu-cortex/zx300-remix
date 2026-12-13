// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 id:scene;width:480;height:800
 Item {
  id:fakeRoot;anchors.fill:parent
  Item {} Item {} Item {} Item {} Item {} Item {}
  Item {Item {Item {} Item {} Item {property var item:dialog}}}
 }
 Item {
  id:swipe
  Item {Item {Item {property var item:playerPage}}}
 }
 Item {
  id:playerPage
  property bool is_activated:true
  property int currently_playing_time:123
  property int total_playback_time:250
  property int output_device_connect:0
  property int entry_id:2
  property int currentry_playtrack_num:3
  property int total_playtrack_num:9
  property var meta_data:({play_title:"曲目测试",artist_name:"歌手",is_high_resolution:true})
  Item {
   property var spectrumIndexList:[0,1,2,3,4,5,20,30,31,100,12,5]
   property var peakholdIndexList:spectrumIndexList
  }
 }
 Item {
  id:dialog;anchors.fill:parent;visible:false
  signal selected(var index)
  signal accepted()
  Item {
   x:60;y:150;width:361;height:410
   Item {id:title;property string firstLine:"更改播放画面"}
   Item {
    signal clicked()
    property bool checked:false
    onClicked:dialog.visible=false
    Text {text:"频谱分析器"}
   }
  }
 }
 Cloud.NativeCloud {
  id:app
  function poll(){}
  function art(id){return "";}
  function request(method,route,body,callback){}
 }
 Cloud.SonyAnalyzerEntry {id:bridge;rootItem:fakeRoot;nativeApp:app;swipe:swipe}
 TestCase {
  name:"Analyzer";when:windowShown
  function init(){
   app.closeAnalyzer();dialog.visible=false;title.firstLine="更改播放画面";playerPage.output_device_connect=0;
   app.visible=true;app.page="player";app.playerMenu=false;
   app.sessionData={active:true,network:"disconnected",player:{volume:21,song:{id:"1",name:"Fixture",artist:"Test",duration:240000},elapsed:10000},queue:[]};
   wait(60);
  }
  function panel(){return findChild(scene,"AudioAnalyzer");}
  function dataPoint(seq){return {series:1,seq:seq,live:true,bpm:126,lufs:-14.2,peak:-1.3,key:18,
   left:[-10],right:[-15],corr:.82,width:30,trace:[-1,20,12,17],buffer:8.4,output:"balanced",drops:0};}
  function test_menu(){
   mouseClick(findChild(app,"CloudPlayerMore"));verify(app.playerMenu);
   mouseClick(findChild(app,"CloudAnalysisAction"));verify(app.analysisOpen);verify(!app.playerMenu);
   var v=panel();verify(v.visible);v.reply(200,JSON.stringify(dataPoint(1)));wait(45);
   compare(findChild(v,"AnalyzerMetric0").label,"-14.2");compare(v.value(3),"F#m");
   mouseClick(findChild(v,"AnalyzerHold"));v.accept(dataPoint(2));compare(v.sample.seq,1);
   mouseClick(findChild(v,"AnalyzerHold"));verify(!v.hold);
   mousePress(v,400,210);mouseMove(v,70,220);mouseRelease(v,70,220);compare(v.tab,1);wait(40);
   compare(v.value(0),"+0.82");mouseClick(v,200,250);verify(v.enlarged);
   mouseClick(findChild(v,"AnalyzerBack"));verify(!v.enlarged);
   v.switchTab(2);wait(40);compare(v.route()[1],"4.4 mm");compare(v.value(3),"000");
   mouseClick(findChild(v,"AnalyzerBack"));verify(!app.analysisOpen);compare(app.page,"player");
  }
  function test_history_and_expiry(){
   app.openAnalyzer(null);var v=panel();
   for(var i=0;i<101;i++)v.accept(dataPoint(i));wait(60);
   compare(v.history.length,80);compare(v.traces.length,4);compare(v.trend.length,87);
   v.accept(dataPoint(101));wait(40);
   var next=dataPoint(1);next.series=2;v.accept(next);compare(v.history.length,1);
   v.reply(503,"");verify(!v.live);compare(v.history.length,1);compare(v.value(0),"--");
   v.seen=Date.now()-10001;v.reply(503,"");compare(v.history.length,0);
   app.visible=false;verify(!app.analysisOpen);
  }
  function test_waterfall_keeps_rows(){
   app.openAnalyzer(null);var v=panel();
   for(var i=0;i<6;i++){
    var d=dataPoint(i);d.stamp=2000+125*i;d.water=[-15,-15];
    v.accept(d);wait(55);
   }
   var image=grabImage(v);
   verify(image.red(120,376)>100);
   verify(image.red(120,385)>100,"first row should remain visible after five advances");
   verify(image.red(120,400)<30);
  }
  function test_sample_clock(){
   app.openAnalyzer(null);var v=panel(),d=dataPoint(1);d.stamp=4000;v.accept(d);wait(50);
   d=dataPoint(2);d.stamp=4375;v.accept(d);wait(50);
   compare(v.history.length,4);compare(v.advance,3);verify(!v.history[1]||!v.history[1].count);
   d=dataPoint(3);d.stamp=4410;v.accept(d);compare(v.history.length,4);
  }
  function test_waterfall_wrap_and_gap(){
   app.openAnalyzer(null);var v=panel(),d,i;
   function row(i){
    var a=dataPoint(i);a.stamp=2000+125*i;a.water=[-15,-15];return a;
   }
   v.accept(row(0));var slot=v.history[0],bins=slot.bins,gen=v.generation;
   for(i=1;i<=240;i++)v.accept(row(i));
   wait(120);
   compare(v.history.length,80);compare(v.historyRow,240);verify(v.history[0]===slot&&slot.bins===bins);
   var image=grabImage(v);verify(image.red(120,376)>100&&image.red(120,532)>100);
   v.accept({live:false,gap:true});verify(!v.live);compare(v.history.length,80);
   v.accept(row(243));wait(90);compare(v.generation,gen);compare(v.advance,3);
   image=grabImage(v);verify(image.red(120,376)>100&&image.red(120,386)>100);
   compare(v.history[1].count,0);compare(v.history[2].count,0);
   verify(image.red(120,378)<30&&image.red(120,380)<30,"missing rows "+image.red(120,378)+"/"+image.red(120,380));
   for(i=244;i<400;i++)v.accept(row(i));
   wait(100);compare(v.history.length,80);
   image=grabImage(v);verify(image.red(120,376)>100&&image.red(120,532)>100);
   v.accept({live:false});compare(v.history.length,0);
  }
  function test_screen_sleep(){
   app.openAnalyzer(null);var v=panel();v.accept(dataPoint(1));
   v.healthReply(200,'{"pressure":0,"dark":true}');wait(50);verify(v.suspended);
   verify(!findChild(v,"AnalyzerMetric0"));v.accept(dataPoint(2));compare(v.sample.seq,1);
   v.healthReply(200,'{"pressure":0}');v.accept(dataPoint(3));wait(60);
   verify(!v.suspended);compare(v.sample.seq,3);
  }
  function test_pressure_recovery(){
   app.openAnalyzer(null);var v=panel();v.accept(dataPoint(1));
   v.healthReply(200,'{"pressure":1}');compare(v.history.length,1);
   for(var i=0;i<40;i++)v.accept(dataPoint(i));
   compare(v.traces.length,1);compare(v.history.length,1);
   v.healthReply(200,'{"pressure":2}');verify(v.suspended);verify(!v.live);
   wait(50);verify(!findChild(v,"AnalyzerMetric0"));
   v.accept(dataPoint(4));verify(!v.live);
   v.healthReply(200,'{"pressure":0}');v.accept(dataPoint(5));wait(70);
   verify(v.live);compare(v.history.length,1);verify(!!findChild(v,"AnalyzerMetric0"));
  }
  function test_swipe_and_stale_replies(){
   app.openAnalyzer(null);var v=panel();v.switchTab(1);
   v.reply(200,JSON.stringify(dataPoint(10)),0);verify(!v.live);
   v.reply(200,JSON.stringify(dataPoint(11)),1);verify(v.live);
   for(var i=0;i<30;i++){v.switchTab(i%3);v.accept(dataPoint(i));wait(12);}
   compare(v.tab,2);verify(findChild(v,"AnalyzerGlitch").visible);
   wait(350);compare(v.transitionPhase,1);verify(!findChild(v,"AnalyzerGlitch").visible);
   var bad=dataPoint(77);bad.trace=new Array(5000);v.accept(bad);compare(v.sample.seq,29);
  }
  function test_sony(){
   app.visible=false;dialog.visible=true;title.firstLine="设置";bridge.refresh();verify(!bridge.panel);
   title.firstLine="更改播放画面";bridge.refresh();verify(!!bridge.panel);
   var action=findChild(scene,"SonyAnalysisAction");verify(action.visible);mouseClick(action,120,30);
   verify(!dialog.visible);bridge.refresh();verify(app.analysisOpen);verify(!app.visible);
   var v=panel();verify(v.visible);v.refresh();wait(80);
   compare(v.sample.mono.length,12);compare(v.sample.mono[0],1);compare(v.sample.mono[9],0);
   compare(v.value(0),"31");compare(v.value(1),"31");compare(v.value(2),"10");
   compare(v.value(3),"49");compare(v.details(0)[0],"曲目测试");compare(v.details(0)[1],"Hi-Res");
   verify(v.sample.lufs===undefined&&v.sample.trace===undefined);
   v.switchTab(1);compare(v.value(0),"31");wait(40);
   var key=v.sample.series;playerPage.entry_id++;v.refresh();verify(v.sample.series!==key);
   v.switchTab(2);compare(v.value(0),"3");compare(v.value(1),"9");
   playerPage.output_device_connect=4;v.refresh();verify(!v.live);compare(v.route()[0],"BLUETOOTH");
   mouseClick(findChild(v,"AnalyzerBack"));verify(!app.analysisOpen);verify(!app.visible);
  }
 }
}
