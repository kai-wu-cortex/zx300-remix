// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {
  id:app;visible:true;page:"player"
  property var shellAnalyzer:host
  property var reply:null
  property string posted:""
  property var clockBody:null
  property bool deferClock:false
  function request(method,route,body,callback){
   if(route.indexOf("sony-catalog/")===0){posted=method+" "+route;reply=callback;}
   if(route==="sony-clock"){clockBody=body;if(deferClock)reply=callback;else callback(202,"");}
  }
 }
 QtObject {
  id:host
  property int begins:0
  property var nativeApp:app
  property string setting:""
  function recentSetting(t){return setting;}
  property bool stopped:false
  property var point:null
  function playbackSample(){return point;}
  function beginCatalog(file){begins++;return app.catalogCurrent(file);}
 }
 TestCase {
  name:"OnlineSonyCatalog";when:windowShown
  function snapshot(){
   return {active:true,pcm4Open:false,sonyWired:true,stockDirect:true,audioOutput:"wired",
    player:{running:false,paused:false,waiting:true,song:{id:"123",duration:12000}},
    sonyCatalog:{ready:true,released:true,ticket:9,id:"123",entry:23451,revision:50,
      name:"track.flac",folder:"ZXStream-T8c5L2",durationMs:12000}};
  }
  function init(){
   app.page="player";app.closeAnalyzer();app.outputMenu=false;
   app.deferClock=false;
   host.setting="";host.nativeApp=app;
   app.dispatchedCatalog=null;app.liveClock=null;app.clockBody=null;host.point=null;app.outputToast="";
   app.sonyCatalogFile=null;app.catalogAttempt="";app.locatingSong=false;
   app.sessionData=snapshot();app.reply=null;app.posted="";host.begins=0;
  }
  function reply(entry){
   app.reply(202,JSON.stringify({ticket:9,entry:entry,revision:50,armed:true,remainingMs:2500}));
  }
  function test_grant_cannot_outlive_ticket(){
   var values=[undefined,0,5001,0.5,"2500",1];
   for(var i=0;i<values.length;i++){
    app.sonyCatalogFile=null;app.catalogAttempt="";
    verify(app.offerCatalog());var granted=null;
    app.confirmCatalog(app.sonyCatalogFile,function(ok){granted=ok;});
    if(values[i]===1)wait(30);
    app.reply(202,JSON.stringify({ticket:9,entry:23451,revision:50,armed:true,remainingMs:values[i]}));
    compare(granted,false);
   }
  }
  function transport(challenge){
   var v=snapshot().sonyCatalog;delete v.ready;delete v.released;v.challenge=challenge;v.wiredJack=35;return v;
  }
  function test_consumed_before_reply(){
   verify(app.offerCatalog());var granted=null;
   app.confirmCatalog(app.sonyCatalogFile,function(ok){granted=ok;});
   var s=snapshot();delete s.sonyCatalog;s.sonyTransport=transport(1);app.sessionData=s;
   compare(granted,null);reply(23451);compare(granted,true);
   var stale=transport(2);stale.revision++;
   s=snapshot();delete s.sonyCatalog;s.sonyTransport=stale;app.sessionData=s;
   verify(!app.catalogCurrent(app.sonyCatalogFile));
  }
  function test_one_use(){
   verify(app.offerCatalog());verify(app.offerCatalog());compare(host.begins,1);
   var file=app.sonyCatalogFile,granted=null;
   app.confirmCatalog(file,function(ok){granted=ok;});
   compare(app.posted,"POST sony-catalog/9");compare(granted,null);
   app.sessionData=snapshot();reply(23451);compare(granted,true);
   app.confirmCatalog(file,function(ok){granted=ok;});compare(granted,false);
   app.catalogDispatched(file);verify(!app.closing);verify(!app.locatingSong);
   verify(app.offerCatalog());compare(host.begins,1);
  }
  function test_wrong_or_missing_jack(){
   var invalid=[44,0,"35",undefined];
   for(var i=0;i<invalid.length;i++){
    app.catalogAttempt="";app.sonyCatalogFile=null;app.sessionData=snapshot();
    verify(app.offerCatalog());app.catalogDispatched(app.sonyCatalogFile);
    var s=snapshot();delete s.sonyCatalog;
    s.sonyTransport=transport(i+1);s.sonyTransport.wiredJack=invalid[i];
    host.point={page:{is_activated:true},id:"23451",pos:440,duration:12000,track:1,tracks:1,output:1};
    app.sessionData=s;app.observeCatalog(s);
    compare(app.dispatchedCatalog,null);compare(app.clockBody,null);verify(!app.catalogObservation);
   }
  }
  function test_shared_read_and_pcm_are_not_decoder_proof(){
   verify(app.offerCatalog());app.catalogDispatched(app.sonyCatalogFile);
   var s=snapshot();delete s.sonyCatalog;
   var v=transport(1);v.matched=v.moving=v.sharedPcm=true;v.position=1200;v.rate=44100;v.bits=16;
   s.sonyTransport=v;
   host.point={page:{is_activated:true},id:"23451",pos:1200,track:1,tracks:1,duration:12000,output:1};
   host.setting="DSEE HX · 标准";app.deferClock=true;
   app.sessionData=s;app.observeCatalog(s);verify(!app.catalogObservation);
   app.reply(202);app.openAnalyzer(null);
   var view=findChild(app,"AudioAnalyzer");verify(!!view);
   compare(view.details(1)[0],"解码待核实");compare(view.details(1)[1],"共享进程读取");
   compare(view.details(2)[0],"SoundService");compare(view.details(2)[1],"44.1 kHz");
   verify(!view.onlineVerified);compare(view.onlineSetting,"");
   verify(!app.boundCatalogControls);verify(!app.dispatchedCatalog.announced);
   verify(app.outputToast.indexOf("已确认")<0);
   var next=snapshot();delete next.sonyCatalog;next.sonyTransport=transport(2);
   next.sonyTransport.matched=true;next.sonyTransport.moving=false;
   app.sessionData=next;app.observeCatalog(next);app.reply(202);
   compare(view.details(2)[0],"未核实");app.closeAnalyzer();
  }
  function test_verified_duration_drives_seek_when_cache_length_missing(){
   verify(app.offerCatalog());app.catalogDispatched(app.sonyCatalogFile);
   var s=snapshot();delete s.sonyCatalog;s.player.song.duration=0;
   var v=transport(1);v.matched=v.moving=v.confirmed=true;v.position=440;v.rate=48000;
   s.sonyTransport=v;
   host.point={page:{is_activated:true},id:"23451",pos:440,track:1,tracks:1,duration:12000,output:1};
   var seek=findChild(app,"CloudPlayerSeek");verify(!!seek);
   app.sessionData=s;verify(!seek.enabled);app.observeCatalog(s);
   verify(!!app.catalogObservation);verify(seek.enabled);compare(seek.position(seek.width/2),6000);
   compare(app.song.duration,0);
   // A fresh poll invalidates control proof until its ACK. It must not
   // interrupt an active drag by collapsing the timeline in between.
   app.deferClock=true;
   var next=snapshot();delete next.sonyCatalog;next.player.song.duration=0;
   var newer=transport(2);newer.matched=newer.moving=newer.confirmed=true;
   newer.position=940;newer.rate=48000;next.sonyTransport=newer;host.point.pos=940;
   app.sessionData=next;app.observeCatalog(next);
   verify(!app.catalogObservation);verify(seek.enabled);compare(app.currentPosition,440);
   app.reply(202);compare(app.currentPosition,940);
   var other=snapshot();other.player.song.duration=0;app.sessionData=other;
   app.observeCatalog(other);verify(!seek.enabled);
  }
  function test_clock_after_dispatch(){
   verify(app.offerCatalog());
   var f=app.sonyCatalogFile;
   app.catalogDispatched(f);
   var s=snapshot();delete s.sonyCatalog;
   s.sonyTransport=transport(1);s.sonyTransport.matched=false;
   host.point={page:{is_activated:true},id:"23451",pos:440,track:1,tracks:1,duration:12000,output:1};
   app.sessionData=s;app.observeCatalog(s);
   verify(!!app.clockBody);compare(app.clockBody.position,440);compare(app.clockBody.entry,23451);
   compare(app.clockBody.reader,undefined);compare(app.clockBody.pid,undefined);compare(app.clockBody.rate,undefined);
   verify(app.outputToast.indexOf("已确认")<0);
   app.clockBody=null;app.observeCatalog(s);compare(app.clockBody,null);
   var fresh=snapshot();delete fresh.sonyCatalog;
   var tick=transport(2);tick.matched=tick.moving=tick.confirmed=true;tick.position=440;tick.rate=48000;fresh.sonyTransport=tick;
   app.sessionData=fresh;app.observeCatalog(fresh);compare(app.currentPosition,440);
   verify(app.outputToast.indexOf("已确认")>=0);
   fresh.player.received=1048576;fresh.player.total=2097152;app.sessionData=fresh;
   app.openAnalyzer(null);
   var view=findChild(app,"AudioAnalyzer");
   verify(!!view);compare(view.details(1)[0],"Sony 原厂播放");compare(view.details(2)[1],"48 kHz");
   compare(view.leadText({}),"连续前缀  1.00 / 2.00 MiB");
   compare(view.details(0)[1],"在线分片");
   tick.completeFile=true;fresh.player.received=fresh.player.total;
   compare(view.details(0)[1],"完整文件");
   compare(view.leadText({}),"完整文件  2.00 MiB");
   compare(view.details(3)[1],"DSEE · 未确认");
   host.setting="DSEE HX · 关";compare(view.onlineSetting,host.setting);
   compare(view.details(3)[1],"DSEE · 效果未核实");
   host.nativeApp=null;compare(view.onlineSetting,"");
   host.nativeApp=app;host.setting="DSEE HX · 标准";compare(view.onlineSetting,host.setting);
   host.setting="";compare(view.onlineSetting,"");compare(view.details(3)[1],"DSEE · 未确认");
   app.closeAnalyzer();
   host.point={page:{is_activated:true},id:555,pos:800,track:1,tracks:1,duration:12000,output:1};
   app.clockBody=null;app.observeCatalog(fresh);compare(app.clockBody,null);verify(!app.catalogObservation);
   compare(app.currentPosition,0);
   app.observeCatalog(snapshot());verify(!app.dispatchedCatalog);
  }
  function test_dropped_and_late_confirmation(){
   verify(app.offerCatalog());app.catalogDispatched(app.sonyCatalogFile);
   host.point={page:{is_activated:true},id:"23451",pos:440,track:1,tracks:1,duration:12000,output:1};
   app.deferClock=true;
   function observe(n){
    var s=snapshot();delete s.sonyCatalog;
    var tick=transport(n);tick.matched=tick.moving=tick.confirmed=true;tick.position=440;tick.rate=48000;
    s.sonyTransport=tick;app.sessionData=s;app.observeCatalog(s);return app.reply;
   }
   var fail=observe(1);verify(!app.catalogObservation);fail(409);
   verify(!app.catalogObservation);verify(app.outputToast.indexOf("已确认")<0);
   var late=observe(2),changed=observe(3);late(202);verify(!app.catalogObservation);
   host.point.output=2;changed(202);verify(!app.catalogObservation);
   verify(app.outputToast.indexOf("已确认")<0);
   var fresh=observe(4);fresh(202);verify(!!app.catalogObservation);
   verify(app.outputToast.indexOf("已确认")>=0);
   var denied=observe(5);compare(app.currentPosition,440);denied(409);
   compare(app.currentPosition,0);
   observe(6)(202);observe(7);
   compare(app.currentPosition,440);verify(!app.catalogObservation);
   tryCompare(app,"currentPosition",0,1200);
  }
  function test_foreign_clock(){
   verify(app.offerCatalog());app.catalogDispatched(app.sonyCatalogFile);
   var s=snapshot();s.sonyTransport={ticket:10,challenge:1,id:"123",matched:true,moving:true,confirmed:true};
   app.sessionData=s;app.observeCatalog(s);
   verify(!app.catalogObservation);verify(!app.dispatchedCatalog);compare(app.clockBody,null);
  }
  function test_stale_before_reply(){
   verify(app.offerCatalog());var granted=null;
   app.confirmCatalog(app.sonyCatalogFile,function(ok){granted=ok;});
   var newer=snapshot();newer.sonyCatalog.revision++;app.sessionData=newer;
   reply(23451);compare(granted,false);
  }
  function test_wrong_entry(){
   verify(app.offerCatalog());var granted=null;
   app.confirmCatalog(app.sonyCatalogFile,function(ok){granted=ok;});
   reply(23452);compare(granted,false);
  }
  function test_reject_conflicts(){
   var v=snapshot();v.player.running=true;app.sessionData=v;verify(app.offerCatalog());
   v=snapshot();v.pcm4Open=true;app.sessionData=v;verify(app.offerCatalog());
   v=snapshot();v.audioOutput="pan-bluetooth";app.sessionData=v;verify(app.offerCatalog());
   v=snapshot();v.sonyCatalog.released=false;app.sessionData=v;verify(app.offerCatalog());
   v=snapshot();v.sonyCatalog.id="124";app.sessionData=v;verify(app.offerCatalog());
   v=snapshot();delete v.sonyCatalog;app.sessionData=v;verify(!app.offerCatalog());
   compare(host.begins,0);compare(app.posted,"");
  }
  function test_legacy_and_foreign_views_cannot_grant(){
   app.page="lyrics";compare(app.sonyTarget,"");compare(app.catalogTarget,"123");
   app.outputMenu=true;verify(app.offerCatalog());compare(host.begins,0);
   app.outputMenu=false;app.analysisSony=host;
   verify(app.offerCatalog());compare(host.begins,0);
   app.analysisSony=null;app.page="queue";
   verify(app.offerCatalog());compare(host.begins,0);
   app.page="player";verify(app.offerCatalog());compare(host.begins,1);
   var ok=null;app.confirmCatalog(app.sonyCatalogFile,function(v){ok=v;});
   var s=snapshot();s.queueRevision=55;app.sessionData=s;reply(23451);compare(ok,false);
  }
 }
}
