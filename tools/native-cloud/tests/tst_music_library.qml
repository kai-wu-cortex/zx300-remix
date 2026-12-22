// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {
  id:app;visible:true
  function poll(){}
  function art(id){return "";}
  function request(method,route,body,callback){
   suite.calls.push({route:route,body:body,finish:callback});
   if(method==="POST"&&suite.result)callback(suite.result,"");
  }
 }
 TestCase {
  id:suite;name:"MusicLibrary";when:windowShown
  property var calls:[]
  property int result:202
  function song(id){return {id:id,name:"歌曲 "+id,artist:"歌手",duration:180000};}
  function state(id){return {active:true,network:"connected",revision:1,lyricRevision:1,player:{song:song(id),elapsed:1400,volume:23},queue:[]};}
  function item(key){return findChild(app,"Cloud"+key);}
  function tap(key){
   var button=item(key);verify(!!button&&button.visible&&button.enabled,key);
   mouseClick(button,button.width/2,button.height/2);
  }
  function init(){
   result=202;app.visible=true;app.page="home";app.history=[];app.rows=[];app.listing="";
   app.cachePrompt=null;app.playerMenu=false;app.outputToast="";app.notice="";
   app.cancelBrowse();app.resetActions();app.lyricSeen=-1;app.firstStatus=false;
   app.seen=1;app.sessionData=state("1");calls=[];
  }
  function cleanup(){app.visible=false;}
  function test_album_pages_and_art_keys(){
   app.load("albums","收藏的专辑");
   compare(calls[0].body.command,"albums");compare(calls[0].body.arg,"0");
   var s=state("1");s.revision=2;s.kind="albums";s.result="page\t0\t1\n11\t22\t专辑\t演唱者";
   app.consume(s);compare(app.rows.length,1);compare(app.coverKey(app.rows[0]),"a11");
   app.playAt(0);compare(calls[1].body.command,"album");compare(calls[1].body.arg,"11:0");
   app.offset=20;app.fetchRows();compare(calls[2].body.arg,"11:20");
   s=state("1");s.revision=3;s.kind="album";s.result="page\t20\t21\n12\t60000\t单曲\t演唱者";
   app.consume(s);compare(app.coverKey(app.rows[0]),"s12");app.playAt(0);
   compare(calls[3].body.command,"play");compare(calls[3].body.queue[0].id,"12");
   compare(app.coverKey(app.rows[0]),"12");
   app.back();app.back();compare(app.listing,"albums");compare(app.rows[0].id,"11");
  }
  function test_folder_browser_and_selection(){
   app.page="cache-settings";app.openFolder("download");compare(calls[0].route,"download-folders");
   calls[0].finish(202,"");tryVerify(function(){return calls.length===2;},1500);
   calls[1].finish(200,JSON.stringify({folders:["i:","i:Rock","i:Rock/Jazz","i:Rockabilly","sd:"]}));
   compare(app.folderChildren("i:Rock",app.folderRows),["i:Rock/Jazz"]);
   compare(app.folderParent("sd:Jazz"),"sd:");
   compare(item("FolderList").count,2);
   tap("FolderRow0");compare(app.folderBrowse,"i:");
   wait(50);tap("FolderRow0");compare(app.folderBrowse,"i:Rock");
   tap("FolderSelect");compare(app.page,"cache-settings");compare(calls[2].body.command,"download-folder");
   compare(calls[2].body.arg,"i:Rock");
  }
  function test_local_page_replaces_old_rows_and_plays_offline(){
   app.load("local","本地音乐");compare(calls[0].route,"local-tracks?offset=0");
   var tracks=[];
   for(var i=0;i<20;i++)tracks.push(song(String(i+1)));
   calls[0].finish(200,JSON.stringify({items:tracks,total:21,more:true,offset:0,folder:"i:"}));
   compare(app.rows.length,20);verify(app.localMore);
   app.fetchLocal(20);compare(calls[1].route,"local-tracks?offset=20");
   var local=song("21");local.local=true;local.localPath="/contents/MUSIC/A.flac";local.artLocal=false;
   calls[1].finish(200,JSON.stringify({items:[local],total:21,more:false,offset:20,folder:"i:"}));
   compare(app.rows.length,1);verify(!app.localMore);
   verify(!app.fetchThumbnail(app.rows[0],Date.now()));app.playAt(0);
   compare(calls[2].body.command,"play");verify(calls[2].body.offline);
   compare(calls[2].body.queue[0].localPath,local.localPath);
  }
  function test_local_long_tags_stay_inside_action_size_limit(){
   var rows=[],title=new Array(160).join("歌"),path="/contents/MUSIC/"+new Array(136).join("曲");
   for(var i=0;i<20;i++){
    var t=song(String(i+1));t.name=title;t.artist=title;t.album=title;
    t.local=true;t.localPath=path+i+".flac";rows.push(t);
   }
   app.page="list";app.listing="local";app.rows=rows;
   app.playAt(19);
   var body=calls[0].body;
   compare(body.index,19);compare(body.queue.length,20);compare(body.queue[19].localPath,rows[19].localPath);
   verify(encodeURIComponent(JSON.stringify(body)).replace(/%../g,"x").length<=24000);
   compare(rows[19].name,title);
  }
  function test_local_play_failure_restores_list(){
   app.load("local","本地音乐");var t=song("1");t.local=true;t.localPath="/contents/MUSIC/A.mp3";
   calls[0].finish(200,JSON.stringify({offset:0,items:[t]}));result=409;
   app.playAt(0);compare(app.page,"list");compare(app.rows[0].id,"1");
   verify(app.notice.indexOf("本地歌曲不可用")>=0);
  }
  function test_late_folder_ack_does_not_dismiss_a_new_picker(){
   app.page="cache-settings";app.openFolder("download");
   calls[0].finish(200,JSON.stringify({folders:["i:","sd:"]}));
   result=0;app.folderBrowse="i:";app.chooseFolder();compare(calls[1].body.arg,"i:");
   app.back();app.openFolder("download");
   calls[1].finish(202,"");compare(app.page,"folders");
   calls[2].finish(200,JSON.stringify({folders:["i:","sd:"]}));
   app.folderBrowse="sd:";result=422;app.chooseFolder();
   compare(app.page,"folders");verify(app.outputToast.indexOf("目录不可用")>=0);
  }
  function test_single_save_finishes_between_polls(){
   app.page="player";app.offerCurrentCache();app.confirmCachePrompt();
   var s=state("1");s.batch={current:true,running:false,status:"network"};
   app.consume(s);verify(app.outputToast.indexOf("下载中断")>=0);
   app.outputToast="";app.consume(s);compare(app.outputToast,"");
  }
  function test_expired_and_retired_commands_do_not_replay(){
   result=0;app.action("toggle");app.action("next");
   app.actionQueue[0].until=0;
   app.load("albums","收藏的专辑");app.back();
   calls[0].finish(202,"");compare(calls.length,1);verify(!app.pending);
   compare(app.actionQueue.length,0);
  }
  function test_delayed_local_reply_is_discarded(){
   app.load("local","本地音乐");app.back();app.load("local","本地音乐");
   calls[0].finish(200,JSON.stringify({offset:0,items:[song("2")]}));
   compare(app.rows.length,0);verify(app.browseBusy);
   calls[1].finish(200,JSON.stringify({offset:0,items:[song("3")]}));
   compare(app.rows[0].id,"3");verify(!app.browseBusy);
  }
  function test_lyric_pairing_and_size(){
   app.page="player";var s=state("1");
   s.lyrics="[00:01]Good day\n[00:01]〔译〕你好\n[00:02]Next";
   s.lyricSize=38;app.consume(s);
   compare(app.lyrics.length,2);compare(item("PlayerLyric").text,"Good day");
   compare(item("PlayerLyricTranslation").text,"你好");
   var cues=app.parseLyrics(s.lyrics,true);
   compare(app.compactLyric(s.lyrics,cues,1400).translation,"你好");
   compare(app.compactLyric(s.lyrics,cues,2000).translation,"");
   app.openLyrics();tryVerify(function(){return !app.lyricAnimating;});
   compare(item("LyricTranslationRow0").text,"你好");
   tap("LyricSizeUp");compare(calls[0].body.command,"lyric-size");compare(calls[0].body.arg,"42");
   compare(item("LyricTranslationRow0").font.pixelSize,33);
   app.changeLyricSize(40);compare(app.lyricFontSize,60);
   app.changeLyricSize(-40);compare(app.lyricFontSize,28);
  }
  function test_single_save_follows_confirmed_track_only(){
   app.page="player";tap("CacheRingAction");compare(app.cachePrompt.id,"1");
   app.sessionData=state("2");tap("CacheConfirm");compare(calls.length,0);
   tap("CacheRingAction");tap("CacheConfirm");compare(calls[0].body.command,"cache-current");
   compare(calls[0].body.arg,"2");verify(calls[0].body.confirm);
   var s=state("3");s.player.song.local=true;app.sessionData=s;verify(!item("CacheRingAction").enabled);
  }
  function test_cache_switches_and_progress(){
   app.page="cache-settings";wait(50);
   tap("AutoCacheToggle");compare(calls[0].body.command,"auto-cache");compare(calls[0].body.arg,"0");
   var view=item("CacheSettings");view.contentY=view.contentHeight-view.height;wait(40);
   tap("NextCacheToggle");compare(calls[1].body.command,"next-cache");compare(calls[1].body.arg,"0");
   var b={running:true,saved:1,skipped:1,failed:1,total:4,percent:50};
   compare(app.batchProgress(b),0.875);b.percent=-1;compare(app.batchProgress(b),0.75);
   app.page="player";var s=state("1");s.player.paused=true;s.cache={target:"current",phase:"downloading",percent:50};
   app.sessionData=s;compare(item("CacheRingLabel").text,"已暂停");
   s=state("1");s.player.paused=true;s.batch={running:true,current:true,total:1,percent:52};
   app.sessionData=s;compare(item("CacheRingLabel").text,"保存中");
   compare(findChild(app,"ZX300CacheRing").percent,52);
  }
 }
}
