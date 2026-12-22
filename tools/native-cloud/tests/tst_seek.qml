import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true;property var sent:[];function poll(){}function request(method,path,data,done){sent=sent.concat([data]);}}
 TestCase {
  name:"DragSeek";when:windowShown
  function init(){app.visible=true;app.page="player";app.pending=false;app.sent=[];app.sessionData={player:{song:{id:"123",name:"测试歌曲",artist:"测试歌手",duration:240000},elapsed:10000,paused:false,volume:24},queue:[]};}
  function test_drag_commits_release_position_once(){
   var area=findChild(app,"CloudPlayerSeek");mousePress(area,41,20);mouseMove(area,206,20,20);
   compare(app.sent.length,0);compare(Math.round(area.preview),120000);
   mouseMove(area,309,20,20);mouseRelease(area,309,20);compare(app.sent.length,1);
   compare(app.sent[0].command,"seek");compare(app.sent[0].value,180000);
  }
  function test_click_and_clamp(){var area=findChild(app,"CloudPlayerSeek");mouseClick(area,103,20);compare(app.sent.length,1);compare(app.sent[0].value,60000);compare(area.position(-20),0);compare(area.position(500),240000);}
  function test_queue_change_cancels_drag_even_with_same_id(){
   var player=app.sessionData.player,area=findChild(app,"CloudPlayerSeek");
   app.sessionData={player:player,queueRevision:7};mousePress(area,41,20);
   app.sessionData={player:player,queueRevision:8};mouseRelease(area,309,20);
   compare(app.sent.length,0);mouseClick(area,206,20);compare(app.sent[0].queueRevision,8);
  }
  function test_track_change_cancels_drag(){var area=findChild(app,"CloudPlayerSeek");mousePress(area,41,20);app.sessionData={player:{song:{id:"456",name:"下一首",artist:"测试歌手",duration:240000},elapsed:0}};mouseRelease(area,309,20);compare(app.sent.length,0);}
  function test_paused_seek_does_not_toggle(){app.sessionData={player:{song:{id:"123",name:"测试歌曲",artist:"测试歌手",duration:240000},elapsed:10000,paused:true}};var area=findChild(app,"CloudPlayerSeek");mouseClick(area,206,20);compare(app.sent.length,1);compare(app.sent[0].command,"seek");}
 }
}
