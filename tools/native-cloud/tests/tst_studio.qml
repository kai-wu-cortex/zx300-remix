import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true;function action(cmd,arg,extra){test.command=cmd;test.body=extra||{};}function poll(){}function request(method,route,body,callback){} }
 TestCase {
  id:test;name:"BlackStudioTouch";when:windowShown
  property string command:""
  property var body:({})
  function init(){app.visible=true;app.page="home";app.history=[];app.pending=false;app.modal=false;app.coverMode=false;app.clearCacheConfirm=false;app.cacheFetchPending=false;app.rows=[];app.notice="";app.sessionData={active:true,network:"disconnected",player:{volume:31},queue:[]};command="";body={};wait(250);}
  function test_home_cache_tap(){var tile=findChild(app,"CloudCachedEntry");verify(tile!==null);mouseClick(tile,60,60);compare(command,"cached");compare(app.page,"list");compare(app.listing,"cached");}
  function test_list_drag_does_not_play(){app.page="list";app.listing="cached";var rows=[];for(var i=0;i<20;i++)rows.push({id:String(i+1),name:"歌曲 "+i,artist:"歌手",duration:180000});app.rows=rows;wait(80);var list=findChild(app,"CloudResults");mousePress(list,220,350);for(var j=1;j<=8;j++){mouseMove(list,220,350-j*25,20);}mouseRelease(list,220,150);wait(80);verify(list.contentY>50);compare(command,"");}
  function test_track_tap_offline(){app.page="list";app.listing="cached";app.rows=[{id:"10",name:"歌曲",artist:"歌手",duration:180000}];wait(80);var list=findChild(app,"CloudResults");list.contentY=0;mouseClick(list,140,76);compare(command,"play");verify(body.offline);}
  function test_cover_open_close(){app.page="player";app.sessionData={active:true,network:"disconnected",player:{volume:31,song:{id:"10",name:"歌曲",artist:"歌手",duration:180000}},queue:[]};wait(80);mouseClick(findChild(app,"ZX300CoverHit"),200,200);verify(app.coverMode);mouseClick(findChild(app,"ZX300FullCover"),200,300);verify(!app.coverMode);}
  function test_settings_controls_fit(){app.page="settings";app.sessionData={active:true,network:"disconnected",player:{volume:31,song:{id:"10",name:"歌曲",artist:"歌手",duration:180000}},queue:[]};wait(80);var scroll=findChild(app,"CloudSettingsScroll");verify(scroll.contentHeight-16<=scroll.height,"controls must fit above the mini player (excluding 16px trailing padding)");compare(command,"");}
  function test_library_visible_actions(){app.chooseTab(2);compare(app.page,"library");compare(command,"");}
 }
}
