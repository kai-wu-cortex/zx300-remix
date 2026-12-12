import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {
  id:app;visible:true
  function action(cmd,arg,extra){test.command=cmd;test.value=extra?extra.value:-1;}
  function poll(){}
  function art(id){return "";}
  function request(method,route,body,callback){}
 }
 TestCase {
  id:test;name:"FoliaCarousel";when:windowShown
  property string command:""
  property real value:-1
  function state(track,t,text){
   return {active:true,network:"disconnected",revision:1,lyricRevision:4,lyrics:text,
    translationLyrics:"[00:02]译文",player:{running:true,paused:false,volume:20,elapsed:t,
    song:{id:track,name:"日落之后",artist:"北岸",duration:103000}},queue:[]};
  }
  function sample(){
   return "[00:00]前奏\n[00:02]海风绕过街角\n[00:06]火车驶向远方\n[00:10]We meet again\n[00:14]再见";
  }
  function surface(){return findChild(app,"CloudFoliaLoader").item;}
  function tap(x,y){mouseClick(app,x,y);wait(18);}
  function init(){
   app.visible=true;app.page="player";app.lyricStyle="scroll";app.history=[];app.lyricSeen=-1;
   app.consume(state("1",2700,sample()));app.openLyrics();
   tryVerify(function(){return !app.lyricEntering&&!app.lyricAnimating;});
   command="";
  }
  function test_full_rotation_one_surface(){
   var expected=["still","classic","partita","tilt","cadenza","fume","claddagh","monet","pendolo",
                 "cappella","sonnet","tempera","lumiere","hanabi","machi","nebbia","metaphor","diorama",
                 "cloudyClassic","cloudyPartita","cloudyTilt"];
   var original=app.lyrics, stage=null;
   for(var i=0;i<expected.length;i++){
    tap(i%2?455:30,i%2?404:115);
    compare(app.lyricStyle,expected[i]);
    tryVerify(function(){return !!surface();});
    if(!stage)stage=surface();
    verify(stage===surface());verify(app.lyrics===original);
    compare(stage.currentText,"海风绕过街角");compare(stage.translation,"译文");
    verify(stage.visible);compare(stage.mode,expected[i]);verify(stage.rowCount<=7);
    compare(app.history.length,1);
   }
   tap(240,320);compare(app.lyricStyle,"scroll");tryVerify(function(){return !surface();});
   compare(app.activeLine,1);compare(command,"");verify(findChild(app,"CloudLyrics").visible);
  }
  function test_track_change_late_data_pause_and_seek(){
   tap(124,311);tap(120,255);
   app.consume(state("2",3100,""));compare(surface().currentText,"");
   app.consume(state("2",3100,sample()));compare(surface().currentText,"海风绕过街角");
   var paused=state("2",12000,sample());paused.player.paused=true;app.consume(paused);
   compare(surface().currentText,"We meet again");verify(!surface().playing);
   var position=surface().position;wait(200);compare(surface().position,position);
   app.consume(state("2",100,sample()));compare(surface().currentText,"前奏");
   app.visible=false;tryVerify(function(){return !surface();});
   app.visible=true;tryVerify(function(){return !!surface();});compare(surface().mode,"classic");
   app.back();compare(app.page,"player");tryVerify(function(){return !surface();});
  }
  function test_duplicate_offsets_pause_and_displayed_text(){
   var data=state("3",2100,"[offset:-100]\n[00:02]旧行\n[00:02.1]新行\n[00:06]尾声");
   data.player.paused=true;app.consume(data);tap(224,312);
   compare(surface().currentText,"新行");compare(surface().cursor,1);
   compare(findChild(app,"FoliaText3").text,"新行");
   data=state("4",2100,"");data.wordLyrics="[2000,900](2000,500,0)风(2500,400,0)声";
   app.consume(data);compare(surface().currentText,"风声");
   compare(surface().translation,"译文");
   data=state("5",3100,"[00:01]<b>plain</b>");data.player.waiting=true;app.consume(data);
   verify(!surface().playing);compare(surface().translation,"");
   compare(findChild(app,"FoliaText3").textFormat,Text.PlainText);
  }
  function test_cloudy_clock_interlude_and_fallback(){
   var d=state("8",1000,"[00:02]海风绕过街角\n[00:19]尾声");
   d.player.paused=true;app.consume(d);app.lyricStyle="cloudyClassic";
   tryVerify(function(){return !!findChild(app,"CloudyStage");});
   var panel=findChild(app,"CloudyStage");
   verify(panel.quiet);compare(panel.nextText,"海风绕过街角");
   d.player.elapsed=2180;app.consume(d);
   tryVerify(function(){return !!panel.burst;});
   compare(panel.burst.text,"海");verify(!panel.quiet);compare(panel.nextText,"尾声");
   compare(panel.plan.words.length,6);compare(panel.plan.words[1].at,2850);
   var x=findChild(app,"CloudyWord0").x;wait(120);
   compare(findChild(app,"CloudyWord0").x,x);
   d.player.elapsed=12000;app.consume(d);verify(panel.quiet);
   d.player.elapsed=3100;app.consume(d);verify(!panel.quiet);compare(panel.burst.text,"风");
   app.lyricStyle="cloudyPartita";
   tryVerify(function(){return panel.plan.guides.length===1;});
   app.lyricStyle="cloudyTilt";tryCompare(panel,"tilt",true);
   d=state("9",3000,"");app.consume(d);compare(panel.plan.words.length,0);compare(panel.nextText,"");
   var longLine=new Array(90).join("月");
   app.consume(state("9",3000,"[00:02]"+longLine));
   compare(panel.plan.words.length,0);compare(findChild(app,"CloudyFallback").text,longLine);
   app.lyricStyle="classic";tryVerify(function(){return !findChild(app,"CloudyStage");});
  }
  function test_cloudy_yrc_exact_match_and_stale_timing(){
   var d=state("10",2650,"[00:02]海风");d.player.paused=true;
   d.wordLyrics="[2000,1500](2000,450,0)海(2600,900,0)风";
   app.consume(d);app.lyricStyle="cloudyPartita";
   tryVerify(function(){return !!findChild(app,"CloudyStage");});
   var panel=findChild(app,"CloudyStage");
   compare(panel.plan.words[1].at,2600);compare(panel.burst.text,"风");
   d.wordLyrics="[2000,1500](2000,450,0)海(2600,900,0)浪";d.lyricRevision++;
   app.consume(d);compare(panel.plan.words[1].at,4550);compare(panel.plan.words[1].text,"风");
   d=state("11",2650,"");d.wordLyrics="[2000,1500](2000,450,0)夜(2600,900,0)色";
   app.consume(d);compare(panel.plan.words[1].at,2600);compare(panel.plan.words[1].text,"色");
  }
  function test_long_mixed_line_stays_visible(){
   var txt="这里有一段比较长的中英文歌词 wandering far across the sea";
   var data=state("7",2700,"[00:02]"+txt);data.player.paused=true;app.consume(data);
   for(var i=1;i<app.lyricStyles.length;i++){
    app.cycleLyricStyle();wait(24);
    var panel=findChild(app,"CloudyStage");
    if(panel){
     var joined="";
     for(var j=0;j<panel.plan.words.length;j++){
      var word=findChild(panel,"CloudyWord"+j);
      verify(word.visible);verify(!word.truncated);joined+=word.text;
     }
     compare(joined,txt,app.lyricStyle);continue;
    }
    var label=findChild(app,"FoliaText3");
    compare(label.text,txt);verify(label.visible);verify(!label.truncated,app.lyricStyle);
   }
  }
  function test_bound_long_song_and_control_priority(){
   var rows=[];for(var i=0;i<2000;i++)rows.push({at:i*40,text:"第"+i+"行"});
   app.lyrics=rows;app.updateActiveLyric();tap(300,150);
   for(i=0;i<90;i++)app.cycleLyricStyle();
   wait(100);verify(surface()!==null);verify(surface().rowCount<=7);
   mouseClick(findChild(app,"CloudFoliaPause"),30,26);compare(command,"toggle");
   var before=app.lyricStyle;
   mousePress(app,270,265);mouseMove(app,212,180,50);mouseRelease(app,212,180);
   compare(app.lyricStyle,before);
  }
 }
}
