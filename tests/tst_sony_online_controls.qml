// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../resources/sony-cloud" as Cloud
Item {
 id:scene;width:480;height:800
 Item {
  id:playerWindow
  property var basicPlayerControls:({playState:true,playerButtonEnabled:true})
  property var navigationBar:({})
  Item {
   id:buttons
   property var properties:playerWindow.basicPlayerControls
   property int clicks:0
   signal playButtonClicked()
   signal prevButtonClicked()
   signal nextButtonClicked()
   onPlayButtonClicked:clicks++
  }
  Item {
   id:duplicate;visible:false
   property var properties:null
   signal playButtonClicked()
  }
 }
 Item {
  id:grid
  Item {
   width:480;height:800
   Item {
    width:1440;height:2400;x:-480;y:-800
    Item {
     property var item:sonyPage
     Item {
      id:sonyPage;x:480;y:800;width:480;height:800
      property bool is_activated:true
      property int output_device_connect:1
      property int currently_playing_time:3200
      property int total_playback_time:65000
      property int entry_id:23451
      property int currentry_playtrack_num:1
      property int total_playtrack_num:1
      property int seeks:0
      property int pressedCount:0
      signal pressed()
      signal released(int at)
      signal playEnded()
      onPressed:pressedCount++
      onReleased:{seeks++;currently_playing_time=at;}
     }
    }
   }
  }
 }
 Cloud.SonyAnalyzerEntry {id:shell;rootItem:scene;swipe:grid;nativeApp:app}
 Cloud.NativeCloud {
  id:app;visible:true;page:"player"
  property var shellAnalyzer:shell
  property var gate:null
  property int other:0
  property var checked:null
  property int transfers:0
  property var modeReply:null
  property string mode:"sequence"
  property int revision:1
  property int cachedAt:-1
  property int operation:0
  function poll(){}
  function request(method,route,data,cb){
   if(route==="sony-clock")cb(202,"");
   else if(route==="sony-control-check"){checked=data;gate=cb;}
   else if(route==="sony-step"){transfers++;operation=data.operation;cb(202,"");}
   else if(route==="action"&&data.command==="play-mode")modeReply=cb;
   else other++;
  }
 }
 TestCase {
  name:"SonyOnlineControls";when:windowShown
  function tick(challenge,confirmed,idle,end){
   var v={wiredJack:35,ticket:9,id:"123",entry:23451,revision:50,name:"track.flac",folder:"ZXStream-T8c5L2",
          durationMs:65000,matched:true,moving:confirmed,confirmed:confirmed,rate:48000,challenge:challenge,position:3200};
   v.idle=idle===true;v.atEnd=end===true;v.position=sonyPage.currently_playing_time;
   var s={active:true,pcm4Open:false,sonyWired:true,stockDirect:true,audioOutput:"wired",sonyTransport:v,
         playMode:app.mode,queueRevision:app.revision,
         player:{running:false,paused:false,waiting:true,song:{id:"123",duration:65000}}};
   if(app.cachedAt>=0){
    s.queue=[s.player.song];s.player.index=0;
    s.player.catalogIndex=app.cachedAt;s.player.catalogTotal=212;
   }
   app.sessionData=s;
   if(!app.dispatchedCatalog){
    var f={ticket:v.ticket,id:v.id,entry:v.entry,revision:v.revision,name:v.name,folder:v.folder,
           durationMs:v.durationMs,output:s.audioOutput};
    app.sonyCatalogFile=f;app.catalogDispatched(f);
   }
   app.observeCatalog(s);
  }
  function init(){
   app.page="player";app.mode="sequence";app.revision=1;app.modeReply=null;app.cachedAt=-1;
   app.dispatchedCatalog=null;app.clockSerial=0;app.gate=null;app.checked=null;app.other=0;app.transfers=0;app.operation=0;
   sonyPage.entry_id=23451;sonyPage.output_device_connect=1;sonyPage.currently_playing_time=3200;
   sonyPage.seeks=0;sonyPage.pressedCount=0;buttons.clicks=0;duplicate.properties=null;
   playerWindow.basicPlayerControls={playState:true,playerButtonEnabled:true};
  }
  function test_nonwired_page_blocks_jack_fallback(){
   var routes=[3,4,-1,44,35];
   for(var i=0;i<routes.length;i++){
    sonyPage.output_device_connect=routes[i];tick(i+1,true);
    verify(!app.catalogObservation);verify(!app.boundCatalogControls);
   }
   compare(buttons.clicks,0);compare(app.transfers,0);
  }
  function cleanup(){app.dispatchedCatalog=null;}
  function test_requires_proof_and_ack(){
   tick(1,false);app.action("toggle");compare(app.gate,null);compare(app.other,0);
   tick(2,true);verify(!!app.boundCatalogControls);app.action("toggle");compare(app.checked.operation,1);
   compare(buttons.clicks,0);app.gate(409);compare(buttons.clicks,0);compare(app.other,0);
  }
  function test_pause_resume(){
   tick(1,true);app.action("toggle");var cb=app.gate;verify(!!cb);
   app.action("toggle");compare(app.gate,cb);cb(202);cb(202);compare(buttons.clicks,1);
   playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   tick(2,false);verify(!app.transportPlaying);
   app.action("toggle");compare(app.checked.operation,2);app.gate(202);compare(buttons.clicks,2);
   playerWindow.basicPlayerControls={playState:true,playerButtonEnabled:true};verify(app.transportPlaying);
   compare(app.other,0);
  }
  function test_seek(){
   tick(1,true);app.action("seek","",{value:65000});compare(app.gate,null);
   app.action("seek","",{value:27000});compare(app.checked.operation,3);
   app.gate(202);compare(sonyPage.seeks,1);compare(sonyPage.pressedCount,1);
   compare(sonyPage.currently_playing_time,27000);compare(app.other,0);
  }
  function test_changed_before_ack(){
   tick(1,true);app.action("toggle");sonyPage.output_device_connect=2;app.gate(202);compare(buttons.clicks,0);
   sonyPage.output_device_connect=1;tick(2,true);app.action("toggle");
   sonyPage.entry_id=221;app.gate(202);compare(buttons.clicks,0);
  }
  function test_stale_ticket(){
   tick(1,true);app.action("toggle");var late=app.gate;
   tick(2,true);late(202);compare(buttons.clicks,0);
   app.action("toggle");late=app.gate;app.dispatchedCatalog=null;late(202);compare(buttons.clicks,0);
  }
  function test_duplicate_control(){
   duplicate.properties=playerWindow.basicPlayerControls;
   tick(1,true);verify(!app.boundCatalogControls);
   app.action("toggle");compare(app.gate,null);compare(app.other,0);
  }
  function test_next_waits_for_pause_and_idle(){
   tick(1,true);app.action("next");compare(app.checked.operation,1);app.gate(202);
   compare(buttons.clicks,1);compare(app.transfers,0);
   tick(2,false,true);compare(app.transfers,0);
   playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   tick(3,false,false);compare(app.transfers,0);
   tick(4,false,true);compare(app.transfers,1);compare(app.operation,4);
   tick(5,false,true);compare(app.transfers,1);compare(app.other,0);
  }
  function test_previous_when_paused(){
   tick(1,true);playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   tick(2,false,true);app.action("previous");compare(buttons.clicks,0);
   tick(3,false,true);compare(app.operation,5);compare(app.transfers,1);
  }
  function test_cached_window_edge_is_not_end_of_queue(){
   tick(1,true);playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   app.cachedAt=211;tick(2,false,true);
   app.action("next");tick(3,false,true);compare(app.transfers,0);
   app.cachedAt=40;tick(4,false,true);
   app.action("next");tick(5,false,true);compare(app.transfers,1);compare(app.operation,4);
  }
  function test_end_needs_signal_and_clock_and_release(){
   tick(1,true);sonyPage.currently_playing_time=65000;
   playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   tick(2,false,true,true);compare(app.transfers,0);
   sonyPage.playEnded();tick(3,false,true,false);compare(app.transfers,0);
   tick(4,false,false,true);compare(app.transfers,0);
   tick(5,false,true,true);compare(app.operation,6);compare(app.transfers,1);
   sonyPage.playEnded();tick(6,false,true,true);compare(app.transfers,1);
  }
  function test_auto_end_in_analyzer_only_with_same_owner(){
   tick(1,true);app.openAnalyzer(null);
   sonyPage.currently_playing_time=65000;
   playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   sonyPage.playEnded();tick(2,false,true,true);
   compare(app.operation,6);compare(app.transfers,1);verify(app.analysisOpen);
   app.closeAnalyzer();
  }
  function test_changing_overlay_during_transfer_retires_step(){
   tick(1,true);playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   tick(2,false,true);app.action("next");app.openAnalyzer(null);app.closeAnalyzer();
   tick(3,false,true);compare(app.transfers,0);
  }
  function test_drag_to_end_never_advances(){
   tick(1,true);sonyPage.pressed();sonyPage.currently_playing_time=65000;
   sonyPage.playEnded();sonyPage.released(65000);
   playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   tick(2,false,true,true);compare(app.transfers,0);
  }
  function test_pause_rejection_and_route_change_cancel_step(){
   tick(1,true);app.action("next");app.gate(409);compare(buttons.clicks,0);
   playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   tick(2,false,true);compare(app.transfers,0);
   app.action("previous");sonyPage.output_device_connect=2;tick(3,false,true);
   sonyPage.output_device_connect=1;tick(4,false,true);compare(app.transfers,0);
  }
  function test_mode_command_retires_late_pause(){
   tick(1,true);app.action("next");var late=app.gate;
   app.action("play-mode","shuffle");verify(!!app.modeReply);app.modeReply(202);
   late(202);compare(buttons.clicks,0);
   playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   tick(2,false,true);compare(app.transfers,0);
  }
  function test_changed_context_invalidates_paused_transfer(){
   tick(1,true);playerWindow.basicPlayerControls={playState:false,playerButtonEnabled:true};
   tick(2,false,true);app.action("previous");app.revision++;
   tick(3,false,true);compare(app.transfers,0);
   app.action("next");app.mode="shuffle";tick(4,false,true);compare(app.transfers,0);
   app.action("next");app.page="lyrics";tick(5,false,true);compare(app.transfers,0);
   app.page="player";tick(6,false,true);compare(app.transfers,0);
   app.action("next");tick(7,false,true);compare(app.transfers,1);
  }
 }
}
