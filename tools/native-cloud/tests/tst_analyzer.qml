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
  Item {width:480;height:542
   Item {id:grid;x:-480;y:-542;width:1440;height:1626
    property var cache:({SoundEnhancementSetting:effects,DseeHx:hxDetail})
    Item {property var item:hxDetail}
    Item {property var item:effects}
    Item {property var item:playerPage}
    Item {property var item:oldPage}
   }
  }
 }
 Item {
  id:hxDetail;objectName:"DseeHx";x:480;y:542;z:2;visible:false
  property bool dsee_hx:true
  property string dsee_hx_type_name:"弦乐"
  property bool is_available_dseehx_custom:true
  property int selectedIndex:-1
  property int changes:0
  property var dsee_hx_type_list:hxTypes
  ListModel {id:hxTypes
   ListElement {label:"男声";check:false}
   ListElement {label:"弦乐";check:true}
   ListElement {label:"打击乐";check:false}
   ListElement {label:"标准";check:false}
   ListElement {label:"女声";check:false}
  }
  function dseeHxTypeNameChange(index){changes++;selectedIndex=index;}
  property bool is_source_direct:false
  property bool is_clear_audio_plus:false
  property bool usb_connect:false
  signal dseeHxChange(bool enabled)
 }
 Item {
  id:effects;objectName:"SoundEnhancementSetting";x:480;y:542;z:2;visible:false
  property var has_feature_dsee_ai:false
  property bool dsee_hx_enabled:true
  property string dsee_hx_type:""
  property bool is_dsee_ai_on:false
  property bool is_source_direct:false
  property bool is_clear_audio_plus:false
  property bool usb_connect:false
  signal selectDseeAi()
  signal goToDseeHx()
 }
 Item {
  id:oldPage;x:0;y:542
  property bool is_activated:false
  property int currently_playing_time:0
  property int total_playback_time:100
 }
 Item {
  id:playerPage;x:480;y:542
  function initializeSpeAnaView(){}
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
  property var playCalls:[]
  property var fileCalls:[]
  property var closeCalls:[]
  property var closePayload:null
  property var guide:""
  property var selection:null
  property var releases:[]
  property var shellAnalyzer:({guideSonyFile:function(name){app.guide=name;},
   beginSong:function(file){app.selection=file;return true;},
   notifyReleaseFailure:function(reason){bridge.notifyReleaseFailure(reason);}})
  property var outputCalls:[]
  function request(method,route,body,callback){
   if(route==="action"&&body.command==="play")playCalls.push(body);
   if(route.indexOf("sony-file/")===0)fileCalls.push(callback);
   if(route.indexOf("sony-release/")===0)releases.push({method:method,path:route,done:callback});
   if(route==="analysis-sony")outputCalls.push(callback);
   if(route==="action"&&body.command==="close")closePayload=body;
   if((route==="action"&&body.command==="close")||route==="status")closeCalls.push(callback);
   // Unrelated commands still receive an ACK; dropping account replies
   // would leave pending=true and suppress the handoff under test.
   else if(route==="action"&&body.command!=="close")callback(202,"");
  }
 }
 Cloud.SonyAnalyzerEntry {id:bridge;rootItem:fakeRoot;nativeApp:app;swipe:swipe}
 TestCase {
  name:"Analyzer";when:windowShown
  function init(){
   app.closeAnalyzer();dialog.visible=false;title.firstLine="更改播放画面";playerPage.output_device_connect=0;
   // The mock drops unrelated requests (including automatic online lyrics).
   app.pending=false;app.visible=true;app.page="player";app.playerMenu=false;
   app.sessionData={active:true,network:"disconnected",player:{volume:21,song:{id:"1",name:"Fixture",artist:"Test",duration:240000},elapsed:10000},queue:[]};
   wait(60);
  }
  function panel(){return findChild(scene,"AudioAnalyzer");}
  function dataPoint(seq){return {series:1,seq:seq,live:true,bpm:126,lufs:-14.2,peak:-1.3,key:18,
   left:[-10],right:[-15],corr:.82,width:30,trace:[-1,20,12,17],buffer:8.4,output:"balanced",drops:0};}
  function test_player_shortcut(){
   var symbols=["lyrics","coverflow","sequence","analysis"];
   for(var i=0;i<symbols.length;i++){
    var icon=findChild(app,"CloudPlayerUtilityIcon"+i);
    verify(!!icon);compare(icon.symbol,symbols[i]);
    verify(!!icon.item);compare(icon.item.name,symbols[i]);
    compare(icon.x*2+icon.width,icon.parent.width);
    var pos=icon.parent.mapToItem(app,0,0);
    verify(pos.x>=0&&pos.x+icon.parent.width<=app.width);
   }
   var shortcut=findChild(app,"V3AnalysisShortcut");
   verify(!!shortcut&&shortcut.visible&&shortcut.enabled);
   var loader=findChild(app,"AnalyzerLoader");
   for(var pass=0;pass<2;pass++){
    mouseClick(shortcut);verify(app.analysisOpen);verify(!app.playerMenu);
    verify(loader.item&&loader.item.visible);compare(app.analysisSony,null);
    if(pass===0)mouseClick(findChild(loader.item,"AnalyzerBack"));else app.back();
    verify(!app.analysisOpen);compare(app.page,"player");verify(!loader.item);
   }
  }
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
   compare(v.history.length,80);compare(v.traces.length,4);compare(v.trend.length,0);
   v.switchTab(2);
   for(var j=0;j<101;j++)v.accept(dataPoint(j));
   compare(v.trend.length,87);v.switchTab(0);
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
   var water=findChild(v,"AnalyzerWaterfall");
   tryCompare(water,"lastRow",5);tryCompare(water,"y",-2*water.offset);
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
  function firstBand(node){
   if(node.upper!==undefined&&node.lower!==undefined&&node.x===0)return node.children[0];
   for(var i=0;i<node.children.length;i++){
    var bar=firstBand(node.children[i]);if(bar)return bar;
   }
   return null;
  }
  function test_spectrum_interpolation_and_hold(){
   app.openAnalyzer(null);var v=panel();v.gpuFailed=true;
   var quiet=dataPoint(1),loud=dataPoint(2);
   quiet.stamp=1000;quiet.left=[-76];loud.stamp=1180;loud.left=[0];
   v.accept(quiet);wait(150);
   var bar=firstBand(v);verify(!!bar);compare(bar.height,0);
   v.accept(loud);wait(115);
   verify(bar.height>0&&bar.height<98,"the spectrum must still move after 90 ms on a slow source");
   compare(v.sample.left[0],0);compare(v.sample.seq,2);
   v.hold=true;var h=bar.height;wait(130);compare(bar.height,h);
   v.hold=false;tryCompare(bar,"height",98);
  }
  function test_gpu_retarget_uses_current_image(){
   app.openAnalyzer(null);var v=panel(),a=[],b=[];
   var low={left:[-76],right:[0]},high={left:[0],right:[-76]};
   v.stageBands(a,b,low,1,false);
   v.stageBands(a,b,high,1,true);
   v.stageBands(a,b,low,.25,true);
   compare(a[0],.25);compare(a[64],.75);compare(b[0],0);compare(b[64],1);
   compare(a.length,128);compare(b.length,128);
   v.stageBands(a,b,high,.5,false);
   compare(a[0],1);compare(a[64],0);
  }
  function test_compact_cadence_and_duplicate_samples(){
   app.openAnalyzer(null);var v=panel();v.gpuFailed=true;
   v.healthReply(200,'{"pressure":1}');compare(v.cadence,125);
   var water=findChild(v,"AnalyzerWaterfall");compare(water.width,109);
   var d=dataPoint(4);d.stamp=1000;d.left=[-76];v.accept(d);wait(145);
   d=dataPoint(5);d.stamp=1125;d.left=[0];v.accept(d);wait(50);
   var bar=firstBand(v);verify(bar.height>0&&bar.height<98);
   verify(-water.y>2*water.offset);var rev=v.revision;
   var duplicate=dataPoint(5);duplicate.stamp=1250;duplicate.left=[-76];
   v.accept(duplicate);compare(v.revision,rev);compare(v.sample.left[0],0);compare(v.historyRow,1);
   v.reply(503,"");verify(!v.live);compare(bar.height,0);compare(water.y,-2*water.offset);
  }
  function test_waterfall_interpolates_without_inventing_rows(){
   app.openAnalyzer(null);var v=panel(),water=findChild(v,"AnalyzerWaterfall");
   var d=dataPoint(1);d.stamp=1000;v.accept(d);tryCompare(water,"lastRow",0);
   d=dataPoint(2);d.stamp=1125;v.accept(d);wait(55);
   var pending=-water.y-2*water.offset;
   verify(pending>0&&pending<2,"the wrapped ring must scroll rather than jump");
   v.hold=true;var frozen=water.y;wait(150);compare(water.y,frozen);
   v.hold=false;tryCompare(water,"y",-2*water.offset);
   compare(v.historyRow,1);compare(v.history.length,2);compare(v.sample.seq,2);
   d=dataPoint(3);d.stamp=1500;v.accept(d);tryCompare(water,"lastRow",4);
   compare(water.y,-2*water.offset);verify(!v.history[2]&&!v.history[3]);
  }
  function test_waterfall_noop_repaint_after_instant_sample(){
   app.openAnalyzer(null);var v=panel(),water=findChild(v,"AnalyzerWaterfall");
   var d=dataPoint(1);d.stamp=1000;v.accept(d);
   tryCompare(water,"lastRow",0);tryCompare(water,"inFlight",false);
   // The first exposure may cause another paint with no pending rows. Qt's
   // software renderer can omit painted() for an empty command buffer.
   water.requestPaint();wait(110);
   compare(water.inFlight,false);
   d=dataPoint(2);d.stamp=1125;v.accept(d);tryCompare(water,"lastRow",1,500);
  }
  function test_waterfall_wrap_and_gap(){
   app.openAnalyzer(null);var v=panel(),d,i;
   function row(i){
    var a=dataPoint(i);a.stamp=2000+125*i;a.water=[-15,-15];return a;
   }
   v.accept(row(0));var slot=v.history[0],bins=slot.bins,gen=v.generation;
   for(i=1;i<=240;i++)v.accept(row(i));
   checkRows(v,240,218);
   compare(v.history.length,80);compare(v.historyRow,240);verify(v.history[0]===slot&&slot.bins===bins);
   v.accept({live:false,gap:true});verify(!v.live);compare(v.history.length,80);
   v.accept(row(243));compare(v.generation,gen);compare(v.advance,3);
   // The ring offset advances before the threaded canvas publishes its
   // texture. Capture the missing rows only after that frame has painted.
   var water=findChild(v,"AnalyzerWaterfall");
   tryCompare(water,"lastRow",243,500);
   tryCompare(water,"inFlight",false,500);
   tryVerify(function(){return grabImage(v).red(120,378)<30;},500);
   var image=grabImage(v);verify(image.red(120,376)>100&&image.red(120,386)>100);
   compare(v.history[1].count,0);compare(v.history[2].count,0);
   verify(image.red(120,378)<30&&image.red(120,380)<30,"missing rows "+image.red(120,378)+"/"+image.red(120,380));
   for(i=244;i<400;i++)v.accept(row(i));
   checkRows(v,399,218);compare(v.history.length,80);
   v.accept({live:false});compare(v.history.length,0);
  }
  function test_screen_sleep(){
   app.openAnalyzer(null);var v=panel(),p=dataPoint(1);p.stamp=1000;v.accept(p);
   v.healthReply(200,'{"pressure":0,"dark":true}');wait(50);verify(v.suspended);
   verify(!findChild(v,"AnalyzerMetric0"));verify(!findChild(v,"AnalyzerWaterfall"));
   for(var i=1;i<=160;i++)v.reply(200,JSON.stringify({live:true,series:1,seq:i+1,stamp:1000+125*i,water:[-15,-15]}),0);
   compare(v.historyRow,160);compare(v.history.length,80);compare(v.traces.length,0);
   v.healthReply(200,'{"pressure":0}');p=dataPoint(162);p.stamp=21125;v.accept(p);
   verify(!v.suspended);compare(v.sample.seq,162);
   checkRows(v,161,218);
  }
  function test_canvas_lifetime(){
   app.openAnalyzer(null);var v=panel(),water=findChild(v,"AnalyzerWaterfall");
   tryCompare(water,"available",true);
   var calls=0,probe={visible:true,available:true,parent:water.parent,
    getContext:function(name){calls++;return name;}};
   compare(v.context2d(probe),"2d");
   probe.visible=false;verify(!v.context2d(probe));probe.visible=true;
   probe.available=false;verify(!v.context2d(probe));probe.available=true;
   probe.parent=scene;verify(!v.context2d(probe));
   probe.parent=water.parent;v.visible=false;verify(!v.context2d(probe));v.visible=true;
   compare(calls,1,"a late callback must not enter getContext");
   for(var i=0;i<6;i++){
    v.accept(dataPoint(i));v.switchTab(1);app.closeAnalyzer();
    app.openAnalyzer(null);v=panel();wait(30);
   }
   v.accept(dataPoint(0));tryCompare(findChild(v,"AnalyzerWaterfall"),"lastRow",0);
  }
  function checkRows(v,last,width){
   var canvas=findChild(v,"AnalyzerWaterfall");
   verify(!!canvas);compare(canvas.width,width);
   tryCompare(canvas,"lastRow",last);tryCompare(canvas,"filled",80);
   tryCompare(canvas,"inFlight",false,500);
   var img=grabImage(v);
   verify(img.red(120,376)>100&&img.red(120,532)>100,"both the latest and oldest visible rows must render");
  }
  function test_pressure_recovery(){
   app.openAnalyzer(null);var v=panel();v.accept(dataPoint(0));
   var first=v.history[0].bins,gen=v.generation;
   v.healthReply(200,'{"pressure":1}');
   for(var i=1;i<=160;i++)v.accept(dataPoint(i));
   compare(v.traces.length,1);checkRows(v,160,109);
   v.healthReply(200,'{"pressure":2}');verify(!v.suspended);verify(v.live);
   wait(50);verify(!findChild(v,"AnalyzerMetric0"));compare(v.trend.length,0);
   for(i=161;i<=400;i++)v.accept({live:true,seq:i,series:1,water:[-10]});
   checkRows(v,400,109);
   v.hold=true;v.accept(dataPoint(401));compare(v.historyRow,400);v.hold=false;
   v.healthReply(200,'{"pressure":0}');v.accept(dataPoint(402));checkRows(v,401,218);
   compare(v.history.length,80);verify(first===v.history[0].bins);
   compare(v.generation,gen);verify(!!findChild(v,"AnalyzerMetric0"));
  }
  function test_memory_evidence_is_separate_from_missing_frames(){
   app.openAnalyzer(null);var v=panel();v.accept(dataPoint(0));
   var health={pressure:0,cpu:23,dark:false,artPressure:1,flowRadius:1,rowPixels:96,playerPixels:240,
    spacingMs:120,memKiB:45056,swapKiB:16380,usedKiB:4096};
   var text=JSON.stringify(health);verify(text.length>160&&text.length<=320);
   v.healthReply(200,text);compare(v.memoryKiB,45056);compare(v.swapKiB,16380);
   verify(v.memoryHint.indexOf("SWAP 4.0/16.0 MiB")>=0);
   v.accept({live:false,gap:true,reason:"paused"});compare(v.sampleReason,"paused");
   compare(v.pressure,0);compare(v.idleHint,"播放已暂停");
   v.reply(503,"");compare(v.sampleReason,"transport");compare(v.pressure,0);
   v.accept(dataPoint(1));compare(v.sampleReason,"");verify(v.live);
   v.healthReply(200,'{"pressure":2,"memKiB":18000,"swapKiB":0,"usedKiB":0}');
   verify(!v.hold&&!v.suspended);verify(v.memoryHint.indexOf("SWAP 未启用")>=0);
   v.accept({live:false,gap:true,reason:"paused"});
   verify(findChild(v,"AnalyzerStatusHint").text.indexOf("播放已暂停")===0);
   v.reply(503,"");verify(findChild(v,"AnalyzerStatusHint").text.indexOf("等待新采样")===0);
   v.healthReply(200,'{"pressure":0,"memKiB":-1,"swapKiB":1,"usedKiB":2}');
   compare(v.memoryKiB,-1);compare(v.swapKiB,-1);
  }
  function test_pressure_full_width(){
   app.openAnalyzer(null);var v=panel(),bins=[];
   for(var i=0;i<218;i++)bins.push(i%2?-15:-100);
   for(i=0;i<80;i++){
    var d=dataPoint(i);d.water=bins;v.accept(d);
   }
   v.healthReply(200,'{"pressure":2}');checkRows(v,79,109);
   var image=grabImage(v);
   verify(image.red(121,376)>100&&image.red(123,376)>100,"narrow mode must keep the stronger bin");
   v.healthReply(200,'{"pressure":0}');
   var canvas=findChild(v,"AnalyzerWaterfall");
   tryCompare(canvas,"paintWidth",218);tryCompare(canvas,"filled",80);wait(60);
   image=grabImage(v);
   verify(image.red(121,376)>100&&image.red(123,376)<30,"full-width history survives pressure "+image.red(121,376)+"/"+image.red(123,376));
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
   verify(v.canvasReady(findChild(v,"AnalyzerWaterfall")),"Sony loader is above the hidden app");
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
  function test_sony_menu_reports_stable_switch_only(){
   app.visible=false;effects.visible=true;
   try{
    verify(typeof bridge.readSetting==="function");
    bridge.readSetting(1000);compare(bridge.lastSetting,"");
    playerPage.x=960;
    bridge.readSetting(1100);compare(bridge.lastSetting,"");
    bridge.readSetting(1350);compare(bridge.lastSetting,"DSEE HX · 开");
    compare(bridge.recentSetting(1349),"");
    compare(bridge.recentSetting(181349),"DSEE HX · 开");
    compare(bridge.recentSetting(181350),"");
    effects.dsee_hx_type="标准";bridge.readSetting(1370);compare(bridge.lastSetting,"");
    bridge.readSetting(1550);compare(bridge.lastSetting,"DSEE HX · 标准");
    effects.has_feature_dsee_ai=true;
    bridge.readSetting(1450);compare(bridge.lastSetting,"");
    bridge.readSetting(1700);compare(bridge.lastSetting,"DSEE AI · 关");
    effects.is_dsee_ai_on=true;
    bridge.readSetting(1800);bridge.readSetting(2050);compare(bridge.lastSetting,"DSEE AI · 开");
    effects.is_source_direct=true;bridge.readSetting(2060);compare(bridge.lastSetting,"");
    compare(bridge.recentSetting(2070),"");
    effects.is_source_direct=false;effects.is_clear_audio_plus=true;
    bridge.readSetting(2070);bridge.readSetting(2280);compare(bridge.lastSetting,"");
    effects.is_clear_audio_plus=false;effects.usb_connect=true;bridge.readSetting(2300);compare(bridge.lastSetting,"");
    effects.usb_connect=false;effects.has_feature_dsee_ai=undefined;
    bridge.readSetting(2400);bridge.readSetting(2800);compare(bridge.lastSetting,"");
   }finally{effects.is_source_direct=false;effects.is_clear_audio_plus=false;
    effects.dsee_hx_type="";effects.visible=false;playerPage.x=480;}
  }
  function test_sony_hx_reads_detail_only_when_stable(){
   app.visible=false;playerPage.x=0;hxDetail.visible=true;
   try{
    bridge.readSetting(100);compare(bridge.lastSetting,"");
    bridge.readSetting(380);compare(bridge.lastSetting,"DSEE HX · 弦乐");
    hxDetail.is_source_direct=true;bridge.readSetting(600);compare(bridge.lastSetting,"");
    hxDetail.is_source_direct=false;hxDetail.usb_connect=true;
    bridge.readSetting(900);bridge.readSetting(1200);compare(bridge.lastSetting,"");
   }finally{hxDetail.visible=false;hxDetail.usb_connect=false;playerPage.x=480;app.visible=true;}
  }
  function test_sony_hx_output_family_and_stream_change(){
   app.visible=false;bridge.releaseNotice="";app.sonySelectHx=true;
   try{
    bridge.observeSelection({ticket:881,direct:true,rate:48000});
    var o=bridge.observation;
    function sample(i,hz,bits,stream){
     playerPage.currently_playing_time=10*i;
     var wire={match:true,ticket:881,rate:hz,bits:bits,hint:4,stream:stream};
     bridge.receiveSession(o,200,JSON.stringify(wire),o.start+i*650);
    }
    sample(1,176400,32,"92");sample(2,176400,32,"92");
    sample(3,192000,16,"92");sample(4,192000,16,"92");
    sample(5,192000,32,"92");sample(6,192000,32,"93");
    compare(bridge.releaseNotice,"");verify(!o.confirmed);
    sample(7,192000,32,"93");o=bridge.observation;verify(!!o.confirmed);
    sample(1,192000,32,"94");verify(!bridge.observation);
   }finally{
    app.sonySelectHx=false;bridge.stopObservation();bridge.releaseNotice="";
    playerPage.currently_playing_time=123;app.visible=true;
   }
  }
  function test_sony_dispatch_needs_live_clock_file_and_service(){
   app.visible=false;bridge.releaseNotice="";playerPage.currently_playing_time=1;
   try{
    bridge.observeSelection({ticket:71,direct:true,rate:44100});
    var o=bridge.observation;
    function send(k,ms,match){
     playerPage.currently_playing_time=ms;
     bridge.receiveSession(o,200,JSON.stringify({match:match,ticket:k,rate:44100,bits:16,hint:4,stream:"1234"}),o.start+ms*20);
    }
    send(70,10,true);send(71,30,true);send(71,30,true);
    send(71,50,false);send(71,70,true);compare(bridge.releaseNotice,"");
    playerPage.entry_id++;send(71,90,true);compare(bridge.releaseNotice,"");
    send(71,110,true);verify(bridge.releaseNotice.indexOf("Sony 原厂播放已确认")===0);
    verify(bridge.releaseNotice.indexOf("打击乐")>0);verify(!bridge.observation);
    bridge.releaseNotice="";send(71,130,true);compare(bridge.releaseNotice,"");
   }finally{bridge.stopObservation();bridge.releaseNotice="";playerPage.entry_id=2;playerPage.currently_playing_time=123;app.visible=true;}
  }
  function test_sony_one_shot_hx_requires_opt_in_current_stream_and_readback(){
   var originalId=playerPage.entry_id;
   app.visible=false;hxDetail.changes=0;hxDetail.selectedIndex=-1;
   var wire=JSON.stringify({match:true,ticket:80,rate:176400,bits:32,hint:4,stream:"1672"});
   function sample(o,age){
    o.sent=o.start+age-100;
    bridge.receiveSession(o,200,wire,o.start+age);
   }
   try{
    app.sonySelectHx=true;
    bridge.observeSelection({ticket:80,direct:true,rate:44100});
    var pre=bridge.observation;playerPage.currently_playing_time=10;sample(pre,800);
    playerPage.currently_playing_time=40;sample(pre,1450);
    var o=bridge.observation;verify(!!o.confirmed);
    compare(o.rate,44100);compare(o.confirmed.rate,176400);
    verify(bridge.releaseNotice.indexOf("176.4 kHz")>0);
    playerPage.x=0;hxDetail.visible=true;bridge.readSetting(1500);bridge.readSetting(1800);wait(10);
    hxDetail.is_source_direct=true;sample(o,2000);compare(hxDetail.changes,0);
    hxDetail.is_source_direct=false;hxTypes.setProperty(0,"label","标准");
    sample(o,2700);sample(o,3400);compare(hxDetail.changes,0);
    hxTypes.setProperty(0,"label","男声");sample(o,4100);compare(hxDetail.changes,0);
    sample(o,4800);compare(hxDetail.selectedIndex,2);compare(hxDetail.changes,1);
    sample(o,5500);verify(!!bridge.observation);compare(hxDetail.changes,1);
    hxDetail.dsee_hx_type_name="打击乐";hxTypes.setProperty(1,"check",false);hxTypes.setProperty(2,"check",true);
    bridge.readSetting(6000);bridge.readSetting(6300);sample(o,6500);verify(!bridge.observation);
    verify(bridge.releaseNotice.indexOf("已读回")>0);compare(hxDetail.changes,1);
   }finally{
    app.sonySelectHx=false;bridge.stopObservation();hxDetail.visible=false;hxDetail.dsee_hx_type_name="弦乐";
    hxTypes.setProperty(0,"label","男声");hxTypes.setProperty(1,"check",true);hxTypes.setProperty(2,"check",false);
    hxDetail.is_source_direct=false;playerPage.x=480;playerPage.entry_id=originalId;playerPage.currently_playing_time=123;
    app.visible=true;bridge.releaseNotice="";
   }
  }
  function test_sony_wait_for_publication_then_dispatch_only_once(){
   // This case exercises explicit confirmation, not the separately tested
   // automatic offer; don't let it add a second publication callback.
   function state(t){app.sonyDirectOffered=t;return {active:true,network:"connected",queue:[],revision:0,sonyWired:true,stockDirect:true,
    audioOutput:"wired",pcm4Open:true,stockDecoded:"flac",stockRate:48000,sonyDirectTicket:t,
    player:{song:{id:"321",duration:72000},running:true}};}
   var ack=JSON.stringify({name:"曲目.flac",codec:"FLAC",rate:48000});
   app.fileCalls=[];app.closeCalls=[];app.selection=null;app.sonyHandoff=null;
   try{
    app.closing=false;app.requestedOutput="";app.consume(state(777));app.page="player";app.pending=false;
    compare(app.directTicket,777);verify(!!app.sonyTarget);app.requestSonyFile(true);
    compare(app.fileCalls.length,1);app.fileCalls.shift()(202,"");
    verify(app.sonyHandoff.awaiting);verify(!app.sonyHandoff.accepted);verify(!app.selection);
    app.awaitSonyPublication(app.sonyHandoff);verify(app.sonyHandoff.accepted);
    tryCompare(app.fileCalls,"length",1,3000);
    var late=app.fileCalls.shift();app.consume(state(778));app.pending=false;late(200,ack);verify(!app.selection);
    app.requestSonyFile(true);app.fileCalls.shift()(202,"");
    mouseClick(findChild(app,"CloudSonyReturn"));verify(app.sonyHandoff.accepted);
    tryCompare(app.fileCalls,"length",1,3000);app.fileCalls.shift()(200,ack);
    compare(app.selection.ticket,778);verify(app.locatingSong);compare(app.closeCalls.length,0);
   }finally{app.sonyHandoff=null;app.selection=null;}
  }
  function test_sony_direct_requires_current_child_and_release(){
   function playing(ticket){
    app.sonyDirectOffered=ticket; // Isolate the manual current-child/release path.
    return {active:true,network:"disconnected",queue:[],revision:0,sonyWired:true,stockDirect:true,
     audioOutput:"wired",pcm4Open:true,stockDecoded:"mp3",stockRate:44100,sonyDirectTicket:ticket,
     player:{song:{id:"123",name:"A",duration:90000},waiting:false,paused:false,running:true}};
   }
   var file=JSON.stringify({name:"A.mp3",codec:"MP3",rate:44100});
   app.fileCalls=[];app.closeCalls=[];app.selection=null;app.releases=[];app.sonyHandoff=null;
   app.consume(playing(38));mouseClick(findChild(app,"CloudPlayerMore"));wait(1);
   var item=findChild(app,"CloudSonyPlayCached");verify(item&&item.visible);
   mouseClick(item);compare(app.fileCalls.length,1);
   app.consume(playing(39));app.fileCalls.shift()(200,file);verify(!app.sonyHandoff);
   for(var k=0;k<2;k++){
    app.visible=true;app.page="player";app.consume(playing(40+k));app.selection=null;
    app.requestSonyFile(true);app.fileCalls.shift()(200,file);
    verify(!app.selection);compare(app.closeCalls.length,0);
    mouseClick(findChild(app,"CloudSonyReturn"));verify(app.selection===app.sonyHandoff&&!!app.selection);
    verify(app.locatingSong);compare(app.closeCalls.length,0);
    var result=null;
    app.closeApp(true,app.selection,function(ok){result=ok;});
    compare(app.closePayload.sonyTicket,40+k);compare(app.closePayload.sonyId,"123");
    app.closeCalls.shift()(202,"");compare(app.releases.length,0);
    app.closeCalls.shift()(200,JSON.stringify({active:false,player:{running:false},pcm4Open:false}));
    compare(app.releases.length,1);compare(result,null);verify(app.visible);
    var grant=app.releases.shift();compare(grant.method,"POST");compare(grant.path,"sony-release/"+(40+k));
    grant.done(k===0?409:202,"");compare(result,k===1);verify(!app.visible);verify(!app.sonyHandoff);
    if(k===0){verify(!!bridge.releaseNotice);bridge.releaseNotice="";}
    else compare(bridge.releaseNotice,"");
   }
  }
  function test_stock_direct_keeps_current_page_and_requires_decoded_frames(){
   app.fileCalls=[];app.closeCalls=[];app.guide="";app.sonyHandoff=null;
   function state(mode,codec,pcm){
    return {active:true,network:"connected",queue:[],revision:0,sonyWired:true,stockDirect:true,
     audioOutput:mode,sonyReady:128,pcm4Open:pcm,stockDecoded:codec,player:{song:{id:"123",name:"A"},waiting:false,paused:false,running:true}};
   }
   app.consume(state("wired","pending",false));
   verify(app.directWired&&!app.sonyTicket);verify(app.stockStatus.indexOf("MP3")<0);
   app.consume(state("wired","mp3",false));verify(app.stockStatus.indexOf("MP3")>=0);
   verify(app.stockStatus.indexOf("PCM4")<0);
   app.consume(state("balanced","flac",true));verify(app.stockStatus.indexOf("FLAC")>=0);
   verify(app.stockStatus.indexOf("PCM4")>=0);
   mouseClick(findChild(app,"CloudPlayerMore"));verify(app.playerMenu);
   wait(1);
   var menuItem=findChild(app,"CloudSonyHandoff");verify(!!menuItem&&menuItem.visible);
   mouseClick(menuItem);verify(!app.playerMenu);
   verify(app.visible);compare(app.page,"player");compare(app.fileCalls.length,0);compare(app.closeCalls.length,0);
   verify(!app.sonyHandoff);compare(app.outputToast,app.stockStatus);compare(app.guide,"");
   app.consume(state("pan-bluetooth","mp3",true));compare(app.stockStatus,"");
   app.consume(state("sony-bluetooth","flac",true));compare(app.stockStatus,"");
  }
  function test_wired_auto_offer_only_for_completed_generation(){
   app.fileCalls=[];app.closeCalls=[];app.guide="";app.sonyHandoff=null;
   function state(mode,ticket,waiting){
    return {active:true,network:"disconnected",queue:[],revision:0,sonyWired:true,
     audioOutput:mode,sonyReady:ticket,player:{song:{id:"123",name:"A"},waiting:waiting,paused:false,running:false}};
   }
   var answer=JSON.stringify({name:"A.mp3",codec:"MP3",rate:44100});
   app.consume(state("wired",0,true));compare(app.fileCalls.length,0);
   app.consume(state("sony-bluetooth",91,false));
   app.consume(state("pan-bluetooth",91,false));compare(app.fileCalls.length,0);
   app.consume(state("wired",91,false));
   compare(app.fileCalls.length,1);
   app.consume(state("wired",91,false));compare(app.fileCalls.length,1);
   app.consume(state("balanced",92,false));compare(app.fileCalls.length,2);
   app.fileCalls.shift()(200,answer);verify(!app.sonyHandoff.name);
   app.fileCalls.shift()(200,answer);compare(app.sonyHandoff.name,"A.mp3");
   app.back();app.consume(state("balanced",92,false));compare(app.fileCalls.length,0);
   app.consume(state("wired",93,false));app.fileCalls.shift()(200,answer);
   mouseClick(findChild(app,"CloudSonyReturn"));compare(app.closePayload.sonyTicket,93);
   app.closeCalls.shift()(202,"");compare(app.guide,"");
   app.closeCalls.shift()(200,JSON.stringify({active:false,player:{running:false},pcm4Open:false}));
   compare(app.guide,"A.mp3");verify(!app.visible);
  }
  function test_stock_direct_click_stays_with_pcm4_by_default(){
   app.fileCalls=[];app.closeCalls=[];app.playCalls=[];app.selection=null;
   app.sonyHandoff=null;app.sonyDirectOffered=0;app.closing=false;
   app.page="search";app.listing="search";
   app.rows=[{id:"123",duration:90000,name:"A",artist:"Test"}];
   app.playFlow(0);
   compare(app.playCalls.length,1);compare(app.playCalls[0].queue[0].id,"123");
   compare(app.playCalls[0].offline,false);compare(app.page,"player");
   function state(running){return {active:true,network:"disconnected",queue:[],revision:1,
    sonyWired:true,stockDirect:true,audioOutput:"wired",pcm4Open:running,
    stockDecoded:running?"flac":"pending",stockRate:running?48000:0,sonyDirectTicket:running?901:0,
    player:{song:{id:"123",name:"A",duration:90000},waiting:!running,paused:false,running:running}};}
   app.consume(state(false));compare(app.fileCalls.length,0);
   app.consume(state(true));app.consume(state(true));
   compare(app.fileCalls.length,0,"normal selection must not request a Sony file");
   compare(app.closeCalls.length,0);compare(app.selection,null);compare(app.sonyHandoff,null);
   verify(app.visible&&!app.closing&&app.player.running&&app.sessionData.pcm4Open);
   verify(app.outputOptions[0].hint.indexOf("整首")>=0);
   verify(app.outputOptions[1].hint.indexOf("边下边播")<0);
  }
  function test_stock_direct_auto_handoff_polls_then_dispatches(){
   var originalAuto=app.sonyAutomaticHandoff;
   app.sonyAutomaticHandoff=true;
   try {
   app.fileCalls=[];app.selection=null;app.sonyHandoff=null;app.sonyDirectOffered=0;
   var state={active:true,network:"connected",queue:[],revision:0,sonyWired:true,stockDirect:true,
    audioOutput:"wired",pcm4Open:true,stockDecoded:"flac",stockRate:48000,sonyDirectTicket:901,
    player:{song:{id:"123",name:"A",duration:90000},waiting:false,paused:false,running:true}};
   app.consume(state);compare(app.directTicket,901);compare(app.fileCalls.length,1);
   app.fileCalls.shift()(202,"");verify(!!app.sonyHandoff&&app.sonyHandoff.accepted);
   var token=app.sonyHandoff;app.lookupSonyFile(token);compare(app.fileCalls.length,1);
   app.fileCalls.shift()(200,JSON.stringify({name:"A.flac",codec:"FLAC",rate:48000}));
   verify(!!app.selection);compare(app.selection.ticket,901);verify(app.locatingSong);
   app.sonyHandoff=null;app.sonyDirectOffered=0;
   } finally { app.sonyAutomaticHandoff=originalAuto; }
  }
  function test_sony_handoff_waits_for_complete_file_and_rejects_late_reply(){
   app.fileCalls=[];
   mouseClick(findChild(app,"CloudPlayerMore"));
   var item=findChild(app,"CloudSonyHandoff");verify(!!item);mouseClick(item);
   compare(app.fileCalls.length,1);
   app.fileCalls.shift()(409,"");verify(!app.sonyHandoff);verify(app.visible);
   app.requestSonyFile();app.back();app.fileCalls.shift()(200,JSON.stringify({name:"A.mp3",codec:"MP3",rate:44100}));
   verify(!app.sonyHandoff);
   app.requestSonyFile();app.fileCalls.shift()(200,JSON.stringify({name:"A.mp3",codec:"MP3",rate:44100}));
   compare(app.sonyHandoff.name,"A.mp3");verify(app.visible);
   app.back();verify(!app.sonyHandoff);
   app.requestSonyFile();
   app.sessionData={active:true,player:{song:{id:"42",name:"Other"}}};
   app.fileCalls.shift()(200,JSON.stringify({name:"A.mp3",codec:"MP3",rate:44100}));
   verify(!app.sonyHandoff);verify(app.visible);
  }
  function test_wired_exit_waits_for_power_keys_and_idle(){
   app.closeCalls=[];app.closeApp();
   app.closeCalls.shift()(202,"");
   var state={active:false,player:{running:false},pcm4Open:false,releasePending:true};
   app.closeCalls.shift()(200,JSON.stringify(state));
   verify(app.visible);verify(app.closing);
   tryVerify(function(){return app.closeCalls.length===1;},1200);
   state.releasePending=false;
   app.closeCalls.shift()(200,JSON.stringify(state));
   verify(!app.visible);verify(!app.closing);
  }
  function test_sony_handoff_requires_explicit_release_before_hiding(){
   app.fileCalls=[];app.closeCalls=[];
   for(var pass=0;pass<3;pass++){
    app.requestSonyFile();
    var confirm=findChild(app,"CloudSonyReturn");
    verify(!!confirm);verify(!confirm.enabled);compare(app.closeCalls.length,0);
    app.fileCalls.shift()(200,JSON.stringify({name:"完整歌曲.flac",codec:"FLAC",rate:96000}));
    verify(confirm.enabled);verify(app.visible);compare(app.closeCalls.length,0);
    mouseClick(confirm);verify(app.closing);verify(app.visible);
    compare(app.closePayload.sonyId,"1");
    app.closeCalls.shift()(202,"");verify(app.visible);
    var status={active:false,player:{running:false}};
    if(pass!==0)status.pcm4Open=pass===1;
    app.closeCalls.shift()(200,JSON.stringify(status));
    verify(!app.closing);compare(app.visible,pass!==2);
   }
  }
  function test_signal_owner_and_contiguous_buffer(){
   app.openAnalyzer(null);var v=panel();verify(!!v);v.switchTab(2);
   var s=dataPoint(1);s.format="FLAC";s.bits=24;s.rate=96000;
   s.pcm4=true;s.leadBytes=196608;s.decoder="sony-library";v.accept(s);
   compare(v.details(0)[1],"24 bit / 96 kHz");
   compare(v.details(1)[0],"Sony 解码库");compare(v.details(1)[1],"cloud-player");
   compare(v.details(2)[0],"ALSA · PCM4");compare(v.details(3)[1],"4.4 mm");
   compare(v.leadText(s),"连续分片  192.0 KiB");verify(v.effectStatus.indexOf("未接入")>=0);
   s=dataPoint(2);s.format="MP3";s.output="wired";s.decoder="unknown";v.accept(s);
   compare(v.details(1)[0],"未核实");compare(v.details(2)[0],"未核实");compare(v.details(3)[1],"3.5 mm");
   compare(v.leadText(s),"连续分片  —");
   s=dataPoint(3);s.format="MP3";s.output="pan-bluetooth";s.decoder="software";s.offline=true;v.accept(s);
   compare(v.details(1)[0],"软件解码");compare(v.details(3)[0],"BLUETOOTH");compare(v.leadText(s),"本地缓存");
  }
  function test_sony_output_requires_fresh_matching_evidence(){
   app.visible=false;dialog.visible=true;bridge.refresh();
   mouseClick(findChild(scene,"SonyAnalysisAction"),120,30);bridge.refresh();
   var v=panel();v.switchTab(2);v.refresh();
   var series=v.sample.series;
   var ok=JSON.stringify({rate:192000,bits:32});
   verify(typeof v.outputReply==="function");
   v.outputReply(200,ok,series,123);compare(v.details(3)[0],"SONY");
   playerPage.currently_playing_time+=12;v.refresh();
   v.outputReply(200,ok,series,110);
   compare(v.details(3)[0],"SoundService");compare(v.details(3)[1],"PCM4");
   compare(v.details(1)[1],"192 kHz");
   compare(v.details(2)[0],"未核实");
   v.outputReply(200,'{"rate":192000,"bits":32,"jack":44}',series,110);compare(v.outputJack,"4.4 mm");
   v.outputReply(200,'{"rate":192000,"bits":32,"match":true,"hint":4}',series,110);
   compare(v.details(2)[1],"已核对缓存读取");
   compare(v.confirmedHint,"HX 建议 · 打击乐");
   v.outputReply(200,'{"rate":192000,"bits":32,"match":"true","hint":4}',series,110);
   compare(v.confirmedHint,"");
   compare(v.details(2)[0],"未核实");compare(v.outputJack,"");
   v.outputReply(200,ok,series,v.sample.elapsed);compare(v.details(3)[0],"SONY");
   v.outputReply(200,ok,series,110);verify(v.details(3)[0]==="SoundService");
   playerPage.entry_id++;v.refresh();compare(v.details(3)[0],"SONY");
   v.outputReply(200,ok,series,110);compare(v.details(3)[0],"SONY");
   v.outputReply(200,'{"rate":1,"bits":32}',v.sample.series,110);compare(v.details(3)[0],"SONY");
   playerPage.output_device_connect=4;v.refresh();
   v.outputReply(200,ok,v.sample.series,110);compare(v.details(3)[0],"BLUETOOTH");
   playerPage.entry_id--;playerPage.currently_playing_time=123;
  }
  function test_sony_output_discards_inflight_reply_after_hold(){
   app.visible=false;dialog.visible=true;bridge.refresh();
   mouseClick(findChild(scene,"SonyAnalysisAction"),120,30);bridge.refresh();
   var v=panel();v.switchTab(2);v.refresh();app.outputCalls=[];
   var ok=JSON.stringify({rate:48000,bits:16});
   app.fetchSonyOutput(v,v.sample.series,v.sample.elapsed-10);
   v.hold=true;v.hold=false;
   app.outputCalls.shift()(200,ok);
   compare(v.details(3)[0],"SONY");
   app.fetchSonyOutput(v,v.sample.series,v.sample.elapsed-10);
   app.fetchSonyOutput(v,v.sample.series,v.sample.elapsed-10);
   app.outputCalls.pop()(200,ok);
   compare(v.details(3)[0],"SoundService");
   app.outputCalls.shift()(503,"");
   compare(v.details(3)[0],"SoundService");
  }
  function test_sony_transition(){
   app.visible=false;dialog.visible=true;bridge.refresh();verify(!!bridge.panel);
   mouseClick(findChild(scene,"SonyAnalysisAction"),120,30);
   verify(!dialog.visible);
   // The old page stays active until Sony commits the new selection.
   playerPage.x=960;oldPage.x=480;oldPage.is_activated=true;
   bridge.refresh();verify(!app.analysisOpen);
   oldPage.x=0;oldPage.is_activated=false;playerPage.x=480;
   grid.x=-235;bridge.refresh();verify(!app.analysisOpen);
   grid.x=-480;bridge.refresh();verify(app.analysisOpen);
   playerPage.x=960;bridge.refresh();verify(!app.analysisOpen);
   verify(!bridge.meter);verify(!bridge.meterPage);
   playerPage.x=480;bridge.refresh();verify(!app.analysisOpen);
  }
 }
}
