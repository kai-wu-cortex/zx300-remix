import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {
  id:app;visible:true
  function action(cmd,arg,extra){test.command=cmd;test.body=extra||{};}
  function poll(){}
  function art(id){return "";}
  function request(method,route,body,callback){}
 }
 TestCase {
  id:test;name:"LyricMotion";when:windowShown
  property string command:""
  property var body:({})
  function state(elapsed){return {active:true,network:"disconnected",revision:1,lyricRevision:1,player:{volume:24,elapsed:elapsed,song:{id:"1",name:"Fixture",duration:240000}},queue:[]};}
  function lines(){var a=[];for(var i=0;i<30;i++)a.push({at:i*5000,text:"Lyric line "+i});return a;}
  function init(){app.page="player";app.history=[];app.coverMode=false;app.playerMenu=false;app.modal=false;app.pending=false;app.volumeVisible=false;app.deferredSession=null;app.seen=1;app.lyricSeen=1;app.sessionData=state(60000);app.lyrics=lines();command="";body={};wait(80);}
  function list(){return findChild(app,"CloudLyrics");}
  function centered(index){var row=findChild(app,"CloudLyricRow"+index);return row!==null&&Math.abs(row.mapToItem(list(),0,row.height/2).y-list().height/2)<3;}
  function open(){app.openLyrics();tryVerify(function(){return !app.lyricEntering&&!app.lyricAnimating;});}
  function test_player_reuses_the_active_lyric(){
   var line=findChild(app,"CloudPlayerLyric");
   compare(line.cues,null);compare(line.text,"Lyric line 12");
   app.consume(state(5000));compare(line.text,"Lyric line 1");
   open();verify(!line.visible);verify(centered(1));
   app.consume(state(65000));app.back();compare(line.text,"Lyric line 13");
   app.lyrics=[];compare(line.text,"");
  }
  function test_page_transition_and_cancel(){
   app.openLyrics();verify(app.lyricAnimating);compare(app.lyricReveal,0);compare(findChild(app,"CloudPlayerMetadata").y,0);compare(findChild(app,"CloudCoverPosition").y,0);compare(list().y,480);compare(list().opacity,0);
   tryVerify(function(){return app.lyricAnimating&&app.lyricReveal>0&&app.lyricReveal<1&&centered(12);},800,"active lyric centered during entry");
   var n=app.history.length,progress=app.lyricReveal;app.openLyrics();compare(app.history.length,n);verify(app.lyricReveal>=progress);
   app.back();compare(app.page,"player");verify(!app.lyricAnimating);compare(app.lyricReveal,1);wait(30);var cover=findChild(app,"CloudCoverFade");compare(cover.y,0);compare(cover.opacity,1);compare(list().opacity,0);
   app.openLyrics();tryVerify(function(){return !app.lyricAnimating;},800);compare(app.lyricReveal,1);verify(centered(12));
  }
  function test_entry_freezes_layout_until_transition_finishes(){
   app.openLyrics();wait(90);var before=list().contentY,oldRows=app.lyricRows;
   app.sessionData=state(65000);app.updateActiveLyric();compare(app.activeLine,12);
   var fresh=lines();fresh[13].text="Late arriving lyric with more than one line and different layout";app.lyrics=fresh;
   compare(app.lyricRows,oldRows);compare(list().contentY,before);verify(app.lyricRefreshPending);verify(!app.lyricEntering);
   tryVerify(function(){return !app.lyricAnimating&&!app.lyricEntering;},1200);compare(app.activeLine,13);compare(app.lyricRows,fresh);verify(centered(13));
  }
  function test_warmup_does_not_leave_a_second_scroll_running(){
   wait(220);app.sessionData=state(110000);app.updateActiveLyric();wait(220);
   compare(list().highlightMoveDuration,0);verify(centered(22));app.openLyrics();wait(50);var y=list().contentY;wait(120);compare(list().contentY,y);
  }
  function test_entry_centers_unchanged_active_line(){compare(app.activeLine,12);open();verify(centered(12));app.page="player";list().positionViewAtBeginning();open();verify(centered(12));}
  function test_line_change_animates(){open();var start=list().contentY;app.consume(state(65000));compare(app.activeLine,13);wait(120);var row=findChild(app,"CloudLyricRow13");verify(row!==null);verify(row.opacity>0.3&&row.opacity<1,"highlight fades gradually");verify(list().contentY>start&& !centered(13),"scroll must have intermediate positions");verify(!app.sceneMoving,"auto follow must not defer playback status");tryVerify(function(){return centered(13)&&row.opacity>0.99;},1200);}
  function test_seek_backward_and_endpoints(){open();app.consume(state(10000));tryVerify(function(){return centered(2);},1200);app.consume(state(145000));tryVerify(function(){return centered(29);},1500);app.page="player";app.sessionData=state(0);open();verify(centered(0));}
  function test_late_lyrics_and_multiline(){app.lyrics=[];open();compare(list().count,0);var a=lines();a[12].text="A long lyric with several wrapped lines that must be centered as one complete row";app.lyrics=a;tryVerify(function(){return !app.lyricEntering&&centered(12);},1200);}
  function test_before_first_line(){app.sessionData=state(0);app.lyrics=[{at:10000,text:"First line"}];open();compare(app.activeLine,-1);verify(centered(0));}
  function test_bounded_timestamp_lookup_and_duplicate_seek(){
   var reads=0,rows=[];
   function line(timestamp){
    var row={text:"Test"};
    Object.defineProperty(row,"at",{get:function(){reads++;return timestamp;}});
    return row;
   }
   for(var i=0;i<1024;i++)rows.push(line(1000*(1+Math.floor(i/2))));
   app.lyrics=rows;
   function position(elapsed,expected,budget){
    app.sessionData=state(elapsed);reads=0;app.updateActiveLyric();
    compare(app.activeLine,expected);verify(reads<=budget,"timestamp reads: "+reads);
   }
   position(512000,1023,14);position(513000,1023,2);
   position(234000,467,14);position(234999,467,2);
   position(999,-1,14);position(1000,1,14);
   app.lyrics=[line(2000),line(3000)];compare(app.activeLine,-1);
   app.lyrics=[];compare(app.activeLine,-1);
  }
  function test_manual_scroll_and_resume(){open();mousePress(list(),210,230);for(var i=1;i<=6;i++)mouseMove(list(),210,230-i*22,30);mouseRelease(list(),210,98);verify(!app.lyricFollowing);tryVerify(function(){return !list().moving;},2000);verify(!centered(12));wait(400);verify(!app.lyricFollowing);tryVerify(function(){return app.lyricFollowing&&centered(12);},4500);}
  function test_cover_tap_and_hold(){wait(100);var cover=findChild(app,"ZX300CoverHit");mouseClick(cover,200,160);compare(app.page,"lyrics");verify(!app.coverMode);var n=app.history.length;mouseClick(cover,200,160);compare(app.history.length,n);tryVerify(function(){return centered(12);});app.back();compare(app.page,"player");mousePress(cover,200,160);wait(1000);mouseRelease(cover,200,160);verify(app.coverMode);compare(app.page,"player");mouseClick(findChild(app,"ZX300FullCover"),200,300);verify(!app.coverMode);}
  function test_repeated_cover_taps_keep_scrolling_lyrics(){
   open();
   var cover=findChild(app,"ZX300CoverHit"),depth=app.history.length;
   for(var i=0;i<4;i++){
    mouseClick(cover,200,150);wait(30);
    compare(app.page,"lyrics");compare(app.history.length,depth);
    verify(list().visible&&list().enabled);compare(list().opacity,1);
   }
   app.consume(state(65000));tryVerify(function(){return centered(13);},1200);
   mouseClick(list(),170,list().height/2);compare(command,"seek");compare(body.value,65000);
  }
  function test_tap_lyric_seeks(){open();mouseClick(list(),170,list().height/2);compare(command,"seek");compare(body.value,60000);}
 }
}
