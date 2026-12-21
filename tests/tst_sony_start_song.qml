// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../resources/sony-cloud" as Cloud

Item {
 id:scene;width:480;height:800
 property string wanted:"归途 - 山河.flac"
 property string songDuration:"1:29"
 property string foldersIcon:"file:/opt2/appresouce/btn_music_library_filter_folders_normal.png"
 property string internalIcon:"qrc:/common/ic_music_library_list_storage_internal_memory.png"
 property int actions:0
 property int started:-1
 property string labelAtStart:""
 property int failedCount:0
 property int dispatchCount:0
 property int homeCount:0
 property int storageIndex:-1
 property bool skipStorage:false
 property bool stall:false
 Item {
  id:window;anchors.fill:parent
  property var basicPlayerControls:({playState:true,playerButtonEnabled:true})
  property var navigationBar:nav
  Item {} Item {} Item {} Item {} Item {} Item {}
  Item {Item {Item {} Item {} Item {property var item:dialog}}}
  Item {
   property var properties:window.basicPlayerControls
   signal playButtonClicked()
   signal prevButtonClicked()
   signal nextButtonClicked()
  }
  Item {
   id:nav;width:480;height:72
   property var properties:({FunctionTopButton:{Enabled:true,Visible:true}})
   property bool optionMenuOpened:false
   signal library()
   signal back()
   signal play()
   signal option(int index)
   Item {objectName:"FunctionTopButton";width:120;height:72}
   onLibrary:{scene.homeCount++;scene.show(home.item);}
  }
 }
 Item {id:dialog;visible:false}
 Item {
  id:app;visible:true
  property bool analysisOpen:false
  property var analysisSony:null
  property bool closing:false
  property string uiFont:"sans-serif"
  property bool sonyWired:true
  property bool directWired:false
  property var sonyHandoff:null
  property real directTicket:919
  property var releaseCallback:null
  property var catalog:null
  readonly property var sonyCatalogFile:catalog
  function catalogDispatched(file){if(file===catalog)scene.dispatchCount++;}
  property bool pending:false
  function catalogCurrent(file){return catalog===file;}
  function confirmCatalog(file,cb){if(catalog===file)releaseCallback=cb;}
  property string failReason:""
  function sonySelectionFailed(reason){failReason=reason;}
  function closeApp(forSony,file,done){
   if(forSony&&file===sonyHandoff){closing=true;releaseCallback=done;}
  }
  property real sonyTicket:47
  property string sonyTarget:"123"
  readonly property string sonyAutoTarget:sonyTarget
  readonly property string catalogTarget:sonyTarget
  property string page:"player"
  property var sessionData:({active:true,audioOutput:"wired"})
  property var player:({running:false,paused:false,waiting:false})
 }
 Item {
  id:swipe;width:480;height:542
  Item {width:480;height:542
   Item {
    id:grid;x:-480;y:-542;width:1440;height:1626
    property var cache:({"FirstLayerFolderList":first.item,"SecondLayerFolderList":folder.item&&folder.item.objectName==="SecondLayerFolderList"?folder.item:music.item,
                         "ThirdLayerFolderList":folder.item,"StorageTop":storage.item})
    Loader {id:home;sourceComponent:Item {
      objectName:"MusicPlayerTop";x:480;y:542;width:480;height:542;z:2
      property int pageindex:0
      property var icon_list:icons
      signal setpageindex(int index)
      signal daIconClicked()
      signal touchListAt(int index)
      onTouchListAt:function(index){
       scene.actions++;
       if(index===1&&!scene.stall)scene.show(scene.skipStorage?first.item:storage.item);
      }
    }}
    Loader {id:nowPlaying;sourceComponent:Item {
      objectName:"MusicPlayerDefault";x:480;y:542;width:480;height:542;z:2
      property bool is_activated:true
      property real currently_playing_time:0
      property real total_playback_time:10000
      property int currentry_playtrack_num:1
      property int total_playtrack_num:1
      property var entry_id:18
      property var update_db_counter:51
      property var meta_data:({play_title:"track"})
      function onNotifySeekError(){}
      signal pressed()
      signal released(int at)
      signal playEnded()
    }}
    Loader {id:storage;sourceComponent:Item {
      objectName:"StorageTop";x:480;y:542;width:480;height:542;z:2
      property var storageTopList:volumes
      signal touchListAt(int index,string item_text)
      onTouchListAt:function(index,item_text){scene.actions++;scene.storageIndex=index;scene.show(first.item);}
      states:[State{name:"DataExists"}]
      state:"DataExists"
      ListView {
       width:480;height:453;y:89;model:parent.storageTopList
       delegate:Item {
        width:480;height:85
        Item {}
        Item {width:480;height:84
         property string item_source:iconPath
         property string item_text:textValue
         property bool isPressed:false
        }
       }
      }
    }}
    Loader {id:first;sourceComponent:folderView}
    Loader {id:music;sourceComponent:folderView}
    Loader {id:folder;sourceComponent:folderView}
   }
  }
 }
 function show(item){
  var pages=[home.item,storage.item,first.item,music.item,folder.item,nowPlaying.item];
  for(var i=0;i<pages.length;i++)pages[i].visible=pages[i]===item;
 }
 Component {
  id:folderView
  Item {
   id:p;x:480;y:542;width:480;height:542;z:2
   property string title:""
   property string storage_icon_path:scene.internalIcon
   property int update_db_counter:31
   property var list:null
   property alias view:rows
   signal touchListAt(int index,string item_text)
   signal createContextMenu(int list_index,string contents_name)
   signal setScrollPositionResume()
   onTouchListAt:function(index,item_text){
    scene.actions++;
    if(p===first.item&&item_text==="MUSIC"&&index===1)scene.show(music.item);
    if(p===first.item&&item_text==="NetEase"&&index===1)scene.show(folder.item);
    if(p===music.item&&item_text===folder.item.title&&index===0)scene.show(folder.item);
    if(p===folder.item){scene.started=index;scene.labelAtStart=item_text;scene.show(nowPlaying.item);}
   }
   states:[State{name:"DataExists"}]
   state:"DataExists"
   ListView {
    id:rows;width:480;height:453;y:89;cacheBuffer:0
    model:p.list
    delegate:Item {
     width:480;height:85
     Item {}
     Item {
      width:480;height:84
      property bool is_exist_contents_cache:readyFlag
      property bool is_show:readyFlag
      property bool is_pressed:false
      property string item_text:textValue
      property string file_meta_information:p===folder.item?scene.songDuration:"2"
     }
    }
   }
  }
 }
 ListModel {id:icons}
 ListModel {id:volumes}
 ListModel {id:rootDirs}
 ListModel {id:musicDirs}
 ListModel {id:songs}
 Cloud.SonyAnalyzerEntry {id:sessionBridge;rootItem:window;nativeApp:app;swipe:swipe}
 // Exercise the host and the picker together. Only the USB-independent
 // status transport and the stock firmware's folder delegates are fixtures.
 Cloud.NativeCloud {
  id:cloud
  property var shellAnalyzer:sessionBridge
  property var grant:null
  property int submissions:0
  property int endings:0
  property int clockRoute:-1
  property var closeBody:null
  property var closeReply:null
  property var statusReply:null
  property var releaseReply:null
  property int releaseRequests:0
  property real releasedTicket:0
  function poll(){}
  function request(method,route,body,cb){
   if(method==="POST"&&route==="action"&&body.command==="close"){
    closeBody=body;closeReply=cb;return;
   }
   if(method==="GET"&&route==="status"){statusReply=cb;return;}
   if(method==="POST"&&/^sony-release\/[0-9]+$/.test(route)){
    releaseRequests++;releasedTicket=Number(route.split("/")[1]);releaseReply=cb;return;
   }
   if(method==="POST"&&route==="sony-clock"){clockRoute=body.route;cb(body.route===44?202:409,"");return;}
   if(method==="POST"&&route==="sony-step"&&body.route===44&&body.operation===6&&body.ticket===8){
    endings++;cb(202,"");return;
   }
   if(method==="POST"&&/^sony-catalog\/[89]$/.test(route)){
    var ticket=Number(route.slice(-1));
    submissions++;
    grant=function(){cb(202,JSON.stringify({ticket:ticket,entry:body.entry,revision:body.revision,armed:true,remainingMs:2500}));};
   }
  }
 }
 Cloud.SonyStartSong {
  id:startSong;bridge:sessionBridge
  onDispatched:scene.dispatchCount++
  onFailed:scene.failedCount++
 }
 TestCase {
  name:"SonyStartSong";when:windowShown
  function init(){
   startSong.cancel();startSong.bridge=sessionBridge;scene.show(null);
   app.catalog=null;app.pending=false;
   app.directWired=false;app.directTicket=919;app.closing=false;app.releaseCallback=null;app.sonyHandoff=null;app.failReason="";
   actions=dispatchCount=homeCount=failedCount=0;started=storageIndex=-1;labelAtStart="";songDuration="1:29";
   dialog.visible=skipStorage=stall=false;
   app.visible=app.sonyWired=true;app.analysisOpen=false;app.sonyTicket++;app.sonyTarget="123";
   app.sessionData={active:true,audioOutput:"wired"};app.player={running:false,paused:false,waiting:false};nav.optionMenuOpened=false;
   icons.clear();icons.append({file_name:"other.png"});icons.append({file_name:foldersIcon});
   volumes.clear();volumes.append({textValue:"SD",iconPath:"sd.png"});
   volumes.append({textValue:"内部存储器",iconPath:internalIcon});
   rootDirs.clear();rootDirs.append({textValue:"OTHER",readyFlag:true});rootDirs.append({textValue:"MUSIC",readyFlag:true});
   musicDirs.clear();musicDirs.append({textValue:"NetEase",readyFlag:true});
   songs.clear();songs.append({textValue:"Another.mp3",readyFlag:true});songs.append({textValue:wanted,readyFlag:true});
   first.item.objectName="FirstLayerFolderList";first.item.title="存储器";first.item.list=rootDirs;
   music.item.objectName="SecondLayerFolderList";music.item.title="MUSIC";music.item.list=musicDirs;
   folder.item.objectName="ThirdLayerFolderList";folder.item.title="NetEase";folder.item.list=songs;
   folder.item.storage_icon_path=internalIcon;
   grid.x=-480;scene.show(home.item);wait(20);
  }
  function cleanup(){
   sessionBridge.stopObservation();startSong.cancel();startSong.bridge=sessionBridge;scene.show(null);
   sessionBridge.nativeApp=app;cloud.visible=false;cloud.closeAnalyzer();
   cloud.dispatchedCatalog=null;cloud.sonyCatalogFile=null;cloud.catalogAttempt="";
   cloud.grant=null;cloud.submissions=0;cloud.endings=0;
   cloud.closing=false;cloud.sonyHandoff=null;
   cloud.closeBody=null;cloud.closeReply=null;cloud.statusReply=null;cloud.releaseReply=null;
   cloud.releaseRequests=0;cloud.releasedTicket=0;
   window.basicPlayerControls={playState:true,playerButtonEnabled:true};
   nowPlaying.item.entry_id=18;nowPlaying.item.currently_playing_time=0;nowPlaying.item.total_playback_time=10000;
  }
  function confirmSong(i,s){
   tryCompare(scene,"dispatchCount",1,12000);
   compare(labelAtStart,s);compare(started,i);compare(failedCount,0);
   verify(!startSong.busy);verify(app.visible);wait(100);compare(dispatchCount,1);
  }
  function test_exact_cached_item(){
   verify(startSong.start(wanted));verify(!startSong.start(wanted));
   confirmSong(1,wanted);compare(actions,5);compare(storageIndex,1);
  }
  function stageStream(){
   app.sonyWired=false;
   app.catalog={name:"track.flac",folder:"ZXStream-T8c5L2",stream:true,id:"123",entry:18,ticket:8,durationMs:89050};
   app.sessionData={active:true,audioOutput:"balanced",pcm4Open:false};
   app.player={waiting:true,running:false};
   musicDirs.setProperty(0,"textValue",app.catalog.folder);
   folder.item.title=app.catalog.folder;
   songs.clear();songs.append({textValue:"track",readyFlag:true});
  }
  function test_stream_preserves_producer_and_submits_once(){
   stageStream();verify(startSong.start("track.flac",app.catalog));
   tryVerify(function(){return !!app.releaseCallback;},5000);
   verify(!app.closing);compare(started,-1);
   app.releaseCallback(true);app.releaseCallback(true);
   compare(dispatchCount,1);compare(started,0);compare(labelAtStart,"track");verify(!app.closing);
  }
  function stageOverlay(page,analyze){
   stageStream();sessionBridge.nativeApp=cloud;
   cloud.page=page;cloud.visible=true;
   cloud.sessionData={active:true,pcm4Open:false,sonyWired:true,stockDirect:true,audioOutput:"balanced",
     queueRevision:3,player:{running:false,paused:false,waiting:true,song:{id:"123",duration:89050}},
     sonyCatalog:{ready:true,released:true,ticket:8,id:"123",entry:18,revision:51,
                  name:"track.flac",folder:"ZXStream-T8c5L2",durationMs:89050}};
   if(analyze)cloud.openAnalyzer(null);
   compare(cloud.catalogTarget,"123");
   scene.show(nowPlaying.item);
   verify(cloud.offerCatalog());
   tryVerify(function(){return !!cloud.grant;},5000);
   compare(cloud.submissions,1);compare(started,-1);compare(homeCount,1);
  }
  function test_lyrics_grant_keeps_overlay(){
   stageOverlay("lyrics",false);compare(cloud.sonyTarget,"");
   var ticket=cloud.sonyCatalogFile;
   cloud.grant();cloud.grant();
   compare(started,0);compare(cloud.dispatchedCatalog,ticket);
   verify(cloud.visible&&!cloud.closing);compare(cloud.page,"lyrics");
   verify(!cloud.catalogObservation);
  }
  function test_analysis_grant_keeps_overlay(){
   stageOverlay("player",true);
   cloud.grant();compare(started,0);compare(cloud.dispatchedCatalog.entry,18);
   verify(cloud.analysisOpen&&cloud.visible&&!cloud.closing);compare(cloud.submissions,1);
  }
  function test_overlay_change_and_return_reject_late_grant(){
   stageOverlay("player",true);
   cloud.closeAnalyzer();cloud.openAnalyzer(null);cloud.grant();
   compare(started,-1);compare(cloud.dispatchedCatalog,null);compare(cloud.submissions,1);
  }
  function clockFor(f,challenge,ended){
   var p=nowPlaying.item;
   p.entry_id=f.entry;p.total_playback_time=f.durationMs;p.currently_playing_time=ended?f.durationMs:3500;
   window.basicPlayerControls={playState:!ended,playerButtonEnabled:true};
   if(ended)p.playEnded();
   var s={active:true,pcm4Open:false,sonyWired:true,stockDirect:true,audioOutput:"balanced",
          queueRevision:3,player:{running:false,paused:false,waiting:true,song:{id:f.id,duration:f.durationMs}},
          sonyTransport:{wiredJack:44,ticket:f.ticket,id:f.id,entry:f.entry,revision:f.revision,folder:f.folder,
            name:f.name,durationMs:f.durationMs,matched:true,moving:!ended,confirmed:!ended,rate:48000,
            challenge:challenge,position:p.currently_playing_time,idle:ended,atEnd:ended,completeFile:ended}};
   cloud.sessionData=s;cloud.observeCatalog(s);
  }
  function test_two_tracks_under_analyzer(){
   stageOverlay("player",true);
   var firstGrant=cloud.grant;firstGrant();
   var f=cloud.dispatchedCatalog;
   cloud.clockRoute=-1;
   clockFor(f,1,false);compare(cloud.clockRoute,44);verify(!!cloud.boundCatalogControls);
   compare(sessionBridge.playbackSample(),null);
   compare(sessionBridge.playbackSample(false,35).output,35);
   nowPlaying.item.objectName="Unknown";
   compare(sessionBridge.playbackSample(false,44),null);
   nowPlaying.item.objectName="MusicPlayerDefault";
   clockFor(f,2,true);compare(cloud.endings,1);
   var drain={active:true,pcm4Open:false,sonyWired:true,stockDirect:true,audioOutput:"balanced",
              sonyDraining:true,queueRevision:3,player:{running:false,paused:false,waiting:true,song:{id:"123",duration:89050}}};
   cloud.sessionData=drain;cloud.observeCatalog(drain);
   compare(cloud.dispatchedCatalog,null);verify(!cloud.boundCatalogControls);compare(cloud.submissions,1);
   // The next selection reuses the same leaf. A previous ACK must not commit it.
   var second={active:true,pcm4Open:false,sonyWired:true,stockDirect:true,audioOutput:"balanced",
               queueRevision:3,player:{running:false,paused:false,waiting:true,song:{id:"456",duration:89050}},
               sonyCatalog:{ready:true,released:true,ticket:9,id:"456",entry:19,revision:52,
                            name:"track.flac",folder:"ZXStream-T8c5L3",durationMs:89050}};
   musicDirs.setProperty(0,"textValue",second.sonyCatalog.folder);folder.item.title=second.sonyCatalog.folder;
   cloud.sessionData=second;cloud.grant=null;verify(cloud.offerCatalog());
   tryVerify(function(){return !!cloud.grant;},5000);compare(cloud.submissions,2);
   firstGrant();compare(cloud.dispatchedCatalog,null);compare(cloud.endings,1);
   cloud.grant();compare(cloud.dispatchedCatalog.ticket,9);
   clockFor(cloud.dispatchedCatalog,1,false);
   verify(!!cloud.boundCatalogControls);compare(cloud.catalogObservation.entry,19);
   verify(cloud.analysisOpen&&cloud.visible&&!cloud.closing);compare(homeCount,2);
  }
  function test_stream_late_folder_metadata(){
   stageStream();songDuration="";
   verify(sessionBridge.beginCatalog(app.catalog));
   tryVerify(function(){return folder.item.visible;},3000);
   wait(230);
   compare(started,-1);verify(!app.releaseCallback);compare(app.failReason,"");
   songDuration="1:29";
   tryVerify(function(){return !!app.releaseCallback;},1600);
   app.releaseCallback(true);compare(started,0);compare(dispatchCount,1);
  }
  function test_stream_many_folders(){
   stageStream();scene.show(nowPlaying.item);
   for(var i=1;i<321;i++)musicDirs.append({textValue:"Album"+i,readyFlag:true});
   var start=Date.now();
   verify(startSong.start("track.flac",app.catalog));
   tryVerify(function(){return !!app.releaseCallback;},7500);
   var elapsed=Date.now()-start;
   console.log("321 folder selection ms",elapsed);
   verify(elapsed<5000);
   verify(music.item.view.contentItem.children.length<24);
   app.releaseCallback(true);compare(started,0);compare(dispatchCount,1);
  }
  function test_stream_duplicate_last_window(){
   stageStream();
   for(var i=1;i<54;i++)musicDirs.append({textValue:"Album"+i,readyFlag:true});
   musicDirs.append({textValue:app.catalog.folder,readyFlag:true});
   verify(sessionBridge.beginCatalog(app.catalog));
   tryVerify(function(){return !!app.failReason;},4500);
   verify(app.failReason.indexOf("重复")>=0);
   verify(!app.releaseCallback);compare(started,-1);
  }
  function test_stream_stale_pending_duration(){
   stageStream();songDuration="";
   verify(startSong.start("track.flac",app.catalog));
   tryVerify(function(){return folder.item.visible;},3000);
   wait(230);compare(failedCount,0);
   folder.item.update_db_counter++;
   songDuration="1:29";
   tryCompare(scene,"failedCount",1,1500);
   verify(!app.releaseCallback);compare(started,-1);
  }
  function test_stream_wrong_length_rejected_before_grant(){
   stageStream();app.catalog.durationMs=12000;
   verify(startSong.start("track.flac",app.catalog));
   tryCompare(scene,"failedCount",1,5000);
   verify(!app.releaseCallback);compare(started,-1);
   verify(startSong.sameDuration("1:02:03",3723456));
   verify(!startSong.sameDuration("0:00",500));
  }
  property bool catalogLab:true
  function test_stream_bridge_calls_real_picker_once(){
   stageStream();
   verify(!sessionBridge.beginCatalog({stream:true}));
   if(!catalogLab){
    verify(!sessionBridge.beginCatalog(app.catalog));
    compare(homeCount,0);compare(started,-1);verify(!app.releaseCallback);
    return;
   }
   verify(sessionBridge.beginCatalog(app.catalog));verify(!sessionBridge.beginCatalog(app.catalog));
   tryVerify(function(){return !!app.releaseCallback;},5000);
   app.releaseCallback(true);app.releaseCallback(true);
   compare(dispatchCount,1);compare(started,0);verify(!app.closing);
  }
  function test_stream_stale_entry_invalidates_grant(){
   stageStream();verify(startSong.start("track.flac",app.catalog));
   tryVerify(function(){return !!app.releaseCallback;},5000);
   app.catalog.entry++;app.releaseCallback(true);
   compare(failedCount,1);compare(started,-1);
  }
  function test_stream_missing_grant_expires(){
   stageStream();verify(startSong.start("track.flac",app.catalog));
   tryVerify(function(){return !!app.releaseCallback;},5000);
   tryCompare(scene,"failedCount",1,2600);
   app.releaseCallback(true);compare(started,-1);verify(!startSong.busy);
  }
  function test_stream_refuses_unrelated_rows(){
   stageStream();songs.append({textValue:"Another",readyFlag:true});
   verify(startSong.start("track.flac",app.catalog));
   tryCompare(scene,"failedCount",1,5000);compare(started,-1);verify(!app.releaseCallback);
  }
  function test_stream_rejects_arbitrary_paths_and_audio_conflict(){
   stageStream();app.catalog.folder="NetEase";
   verify(!startSong.start("track.flac",app.catalog));
   stageStream();app.player={running:true};verify(!startSong.start("track.flac",app.catalog));
   stageStream();app.sessionData={active:true,audioOutput:"balanced",pcm4Open:true};
   verify(!startSong.start("track.flac",app.catalog));
   stageStream();app.sessionData={active:true,audioOutput:"sony-bluetooth",pcm4Open:false};
   verify(!startSong.start("track.flac",app.catalog));compare(actions,0);
  }
  function prepareDirect(){
   app.sonyWired=false;app.directWired=true;app.player={running:true};
   app.sonyHandoff={direct:true,name:wanted,id:app.sonyTarget,ticket:app.directTicket,rate:44100};
   verify(sessionBridge.beginSong(app.sonyHandoff));
   tryCompare(app,"closing",true,5000);
   verify(!!app.releaseCallback);compare(started,-1);
  }
  function flatLayout(){
   rootDirs.setProperty(1,"textValue","NetEase");
   folder.item.objectName="SecondLayerFolderList";
   songs.setProperty(1,"textValue","归途 - 山河");
  }
  function test_flat_music_root_with_hidden_extensions(){
   flatLayout();prepareDirect();
   app.releaseCallback(true);
   compare(started,1);compare(labelAtStart,"归途 - 山河");compare(app.failReason,"");
   compare(actions,4);
  }
  function test_flat_layout_must_recheck_depth(){
   flatLayout();prepareDirect();
   folder.item.objectName="ThirdLayerFolderList";
   app.releaseCallback(true);compare(started,-1);
  }
  function test_flat_layout_rechecks_duration(){
   flatLayout();prepareDirect();
   scene.songDuration="1:30";
   app.releaseCallback(true);compare(started,-1);verify(!!app.failReason);
  }
  function test_untimed_folder_is_not_a_song(){
   flatLayout();scene.songDuration="2";
   verify(startSong.start(wanted));tryCompare(scene,"failedCount",1);compare(started,-1);
  }
  function test_ambiguous_storage_root(){
   rootDirs.append({textValue:"NetEase",readyFlag:true});
   verify(startSong.start(wanted));tryCompare(scene,"failedCount",1);compare(started,-1);
  }
  function test_different_extension_is_not_a_match(){
   flatLayout();songs.setProperty(1,"textValue","归途 - 山河.mp3");
   verify(startSong.start(wanted));tryCompare(scene,"failedCount",1);compare(started,-1);
  }
  function test_hidden_extension_collision(){
   flatLayout();songs.append({textValue:wanted,readyFlag:true});
   verify(startSong.start(wanted));tryCompare(scene,"failedCount",1);compare(started,-1);
  }
  function test_direct_only_after_release(){
   prepareDirect();
   verify(!sessionBridge.observation);
   app.releaseCallback(true);
   compare(started,1);compare(labelAtStart,wanted);compare(actions,5);
   verify(!!sessionBridge.observation);
   compare(sessionBridge.observation.ticket,app.directTicket);
   compare(sessionBridge.observation.rate,44100);
   app.releaseCallback(true);compare(actions,5);
  }
  function test_direct_release_keeps_original_ticket(){
   prepareDirect();var file=app.sonyHandoff,ticket=file.ticket;
   app.directTicket=0;app.sessionData={active:false,audioOutput:"wired",pcm4Open:false};
   app.releaseCallback(true);
   compare(started,1);compare(labelAtStart,wanted);compare(actions,5);
   verify(!!sessionBridge.observation);compare(sessionBridge.observation.ticket,ticket);
   compare(sessionBridge.observation.rate,44100);
   app.releaseCallback(true);compare(actions,5);
  }
  function test_direct_missing_host_data(){
   return [{tag:"missing-bridge-before-start",bridgeMissing:true,releasing:false},
           {tag:"missing-app-before-start",bridgeMissing:false,releasing:false},
           {tag:"missing-bridge-during-release",bridgeMissing:true,releasing:true},
           {tag:"missing-app-during-release",bridgeMissing:false,releasing:true}];
  }
  function test_direct_missing_host(data){
   app.sonyWired=false;app.directWired=true;app.player={running:true};
   var file={direct:true,name:wanted,id:app.sonyTarget,ticket:app.directTicket,rate:44100};
   app.sonyHandoff=file;
   if(data.releasing){
    verify(startSong.start(wanted,file));tryCompare(app,"closing",true,5000);
    verify(!!app.releaseCallback);compare(started,-1);
   }
   if(data.bridgeMissing)startSong.bridge=null;
   else sessionBridge.nativeApp=null;
   if(data.releasing){
    verify(!startSong.allowed(startSong.attempt));
    app.releaseCallback(true);compare(failedCount,1);verify(!startSong.busy);
   }else verify(!startSong.start(wanted,file));
   compare(started,-1);verify(!sessionBridge.observation);
  }
  function test_direct_release_rejects_changed_context_data(){
   return [{tag:"uncovered",change:"closing"},{tag:"replaced-token",change:"object"},
           {tag:"mutated-ticket",change:"ticket"},{tag:"changed-track",change:"track"},
           {tag:"changed-output",change:"output"}];
  }
  function test_direct_release_rejects_changed_context(data){
   prepareDirect();var file=app.sonyHandoff;
   app.directTicket=0;app.sessionData={active:false,audioOutput:"wired",pcm4Open:false};
   if(data.change==="closing")app.closing=false;
   if(data.change==="object")app.sonyHandoff={direct:true,name:file.name,id:file.id,ticket:file.ticket,rate:file.rate};
   if(data.change==="ticket")file.ticket++;
   if(data.change==="track")app.sonyTarget="456";
   if(data.change==="output")app.sessionData={active:false,audioOutput:"balanced",pcm4Open:false};
   app.releaseCallback(true);
   compare(started,-1);verify(!sessionBridge.observation);
  }
  function test_host_direct_release_from_lyrics(){
   sessionBridge.nativeApp=cloud;cloud.page="lyrics";cloud.visible=true;
   cloud.sessionData={active:true,stockDirect:true,sonyWired:true,stockDecoded:"flac",
    audioOutput:"wired",pcm4Open:true,sonyDirectTicket:919,
    player:{running:true,paused:false,waiting:false,song:{id:"123",title:"track"}}};
   compare(cloud.sonyTarget,"");compare(cloud.sonyAutoTarget,"123");compare(cloud.directTicket,919);
   var file={direct:true,name:wanted,id:"123",ticket:919,rate:44100};
   cloud.sonyHandoff=file;verify(sessionBridge.beginSong(file));
   tryVerify(function(){return !!cloud.closeReply;},5000);
   compare(cloud.closeBody.sonyId,"123");compare(cloud.closeBody.sonyTicket,919);
   verify(cloud.closing);compare(started,-1);
   cloud.closeReply(202,"");verify(!!cloud.statusReply);
   cloud.sessionData={active:false,stockDirect:true,sonyWired:true,audioOutput:"wired",pcm4Open:false,
    player:{running:false,paused:false,waiting:false,song:{id:"123",title:"track"}}};
   compare(cloud.directTicket,0);verify(cloud.sonyHandoff===file);
   cloud.statusReply(200,JSON.stringify(cloud.sessionData));
   compare(cloud.releaseRequests,1);compare(cloud.releasedTicket,919);verify(!!cloud.releaseReply);
   cloud.releaseReply(202,"");
   compare(started,1);compare(labelAtStart,wanted);verify(!cloud.visible);verify(!cloud.closing);
   verify(!!sessionBridge.observation);compare(sessionBridge.observation.ticket,919);
   compare(sessionBridge.observation.rate,44100);
  }
  function test_direct_rejects_ambiguous_release(){
   prepareDirect();app.releaseCallback(false);
   compare(started,-1);verify(!!app.failReason);
  }
  function test_direct_rechecks_model_after_release(){
   prepareDirect();songs.setProperty(1,"textValue","Different.flac");
   wait(20);app.releaseCallback(true);compare(started,-1);verify(!!app.failReason);
  }
  function test_direct_canceled_during_release(){
   prepareDirect();app.sonyHandoff=null;app.releaseCallback(true);compare(started,-1);
  }
  function test_balance_direct_internal_mp3(){
   skipStorage=true;app.sessionData={active:true,audioOutput:"balanced"};verify(startSong.start("Another.mp3"));
   confirmSong(0,"Another.mp3");compare(storageIndex,-1);
  }
  function test_start_from_player(){
   scene.show(nowPlaying.item);verify(startSong.start(wanted));confirmSong(1,wanted);compare(homeCount,1);
  }
  function test_large_list(){
   songs.clear();
   for(var i=0;i<211;i++)songs.append({textValue:i===168?wanted:"Track"+i+".mp3",readyFlag:true});
   verify(startSong.start(wanted));confirmSong(168,wanted);
   verify(folder.item.view.contentItem.children.length<24);
  }
  function test_duplicates_and_partial(){
   for(var i=0;i<12;i++)songs.append({textValue:"Track"+i+".mp3",readyFlag:true});
   songs.append({textValue:wanted,readyFlag:true});
   verify(startSong.start(wanted));tryCompare(scene,"failedCount",1);compare(started,-1);
  }
  function test_unknown_storage(){
   volumes.setProperty(1,"iconPath","other.png");
   verify(startSong.start(wanted));tryCompare(scene,"failedCount",1);compare(storageIndex,-1);
  }
  function test_mismatched_path(){
   music.item.title="Podcasts";verify(startSong.start(wanted));tryCompare(scene,"failedCount",1);
   compare(started,-1);compare(dispatchCount,0);
  }
  function test_navigation_uncertain(){
   stall=true;verify(startSong.start(wanted));tryCompare(scene,"actions",1);wait(320);
   compare(actions,1);verify(startSong.busy);startSong.cancel();verify(!startSong.busy);
   scene.show(first.item);wait(200);compare(actions,1);
  }
  function test_cancel_and_invalidate(){
   verify(startSong.start(wanted));startSong.cancel();wait(120);compare(actions,0);
   verify(startSong.start(wanted));app.sonyTicket++;tryCompare(scene,"failedCount",1);compare(actions,0);
   verify(startSong.start(wanted));app.sonyWired=false;tryCompare(scene,"failedCount",2);compare(actions,0);
  }
  function test_db_change_while_visiting(){
   songs.setProperty(0,"readyFlag",false);
   verify(startSong.start(wanted));tryCompare(scene,"actions",4);wait(300);compare(started,-1);
   folder.item.update_db_counter++;songs.setProperty(0,"readyFlag",true);
   tryCompare(scene,"failedCount",1);compare(started,-1);
  }
  function test_reorder_same_count(){
   songs.setProperty(0,"readyFlag",false);
   verify(startSong.start(wanted));tryCompare(scene,"actions",4);wait(260);
   songs.move(0,1,1);songs.setProperty(1,"readyFlag",true);
   tryCompare(scene,"failedCount",1);compare(started,-1);
  }
  function test_stale_entry(){
   verify(startSong.start(wanted));tryCompare(scene,"actions",4);
   tryVerify(function(){return startSong.attempt&&startSong.attempt.seen!==null;});
   songs.setProperty(1,"textValue","Changed.flac");
   tryCompare(scene,"failedCount",1);compare(started,-1);
  }
  function test_output_or_overlay_changes(){
   verify(startSong.start(wanted));app.sessionData={active:true,audioOutput:"balanced"};
   tryCompare(scene,"failedCount",1);compare(actions,0);
   verify(startSong.start(wanted));app.visible=false;
   tryCompare(scene,"failedCount",2);compare(actions,0);
   app.visible=true;verify(startSong.start(wanted));dialog.visible=true;
   tryCompare(scene,"failedCount",3);compare(actions,0);
  }
  function test_abandoned_navigation_does_not_retry(){
   stall=true;verify(startSong.start(wanted));tryCompare(scene,"actions",1);
   startSong.attempt.progress=Date.now()-5000;
   tryCompare(scene,"failedCount",1);compare(actions,1);
   scene.show(first.item);wait(180);compare(actions,1);
  }
  function test_duplicate_icon_or_ambiguous_memory(){
   icons.append({file_name:foldersIcon});verify(startSong.start(wanted));
   tryCompare(scene,"failedCount",1);compare(actions,0);
   icons.remove(2);volumes.setProperty(0,"iconPath",internalIcon);
   verify(startSong.start(wanted));tryCompare(scene,"failedCount",2);compare(actions,1);
  }
  function test_no_guessing(){
   var names=["","/a.mp3","../a.mp3",":a.flac","a.flac\n"," XXX.mp3","a.wav","a.MP3",null,42];
   for(var i=0;i<names.length;i++)verify(!startSong.start(names[i]));
   dialog.visible=true;verify(!startSong.start(wanted));dialog.visible=false;
   app.sonyWired=false;verify(!startSong.start(wanted));app.sonyWired=true;
   grid.x=-479;verify(!startSong.start(wanted));compare(actions,0);
  }
  function test_old_audio_must_be_released(){
   app.player={running:true};verify(!startSong.start(wanted));
   app.player={waiting:true};verify(!startSong.start(wanted));
   app.player={paused:true};verify(!startSong.start(wanted));
   app.player={running:false};app.sessionData={active:false,audioOutput:"wired"};
   verify(!startSong.start(wanted));compare(actions,0);
  }
 }
}
