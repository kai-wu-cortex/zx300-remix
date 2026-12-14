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
  function action(cmd,arg,extra){test.command=cmd;test.arg=arg||"";test.body=extra||{};}
 }
 TestCase {
  id:test;name:"CacheActions";when:windowShown
  property string command:""
  property string arg:""
  property var body:({})
  function track(i){return {name:"曲目 "+i,artist:"演唱者",id:String(i),duration:250000};}
  function init(){
   command="";arg="";body={};app.visible=true;app.exitCacheSelection();app.cachePrompt=null;
   app.notice="";app.pending=false;app.seen=-1;app.page="list";app.listing="cached";app.playlistId="";
   app.sessionData={active:true,network:"connected",player:{volume:30},queue:[]};
   app.history=[];app.rows=[track(1),track(2),track(3)];app.offset=0;app.total=23;
   wait(100);
  }
  function tap(name){
   var button=findChild(app,"Cloud"+name);verify(!!button&&button.visible&&button.enabled,name);mouseClick(button);
  }
  function test_single_confirm_and_cancel(){
   tap("TrackTool0");compare(command,"");compare(app.cachePrompt.ids[0],"1");
   tap("CacheCancel");compare(command,"");verify(!app.cachePrompt);
   tap("TrackTool1");tap("CacheConfirm");compare(command,"delete-cache");verify(body.confirm);
   compare(body.ids,["2"]);compare(app.page,"list");
   app.applyCacheResult(command,JSON.stringify({total:2,items:[track(1),track(3)],removed:1}));
   compare(app.rows.length,2);verify(app.notice.indexOf("已删除 1")===0);
  }
  function test_multi_page(){
   tap("CacheManage");tap("TrackRow0");tap("TrackTool1");compare(command,"");
   compare(app.selectedCacheIds,["1","2"]);tap("SelectPage");verify(app.selectedPage);
   app.rows=[track(21),track(22),track(23)];app.offset=20;wait(80);
   tap("SelectPage");compare(app.selectedCacheIds.length,6);
   tap("SelectPage");compare(app.selectedCacheIds.length,3);
   tap("TrackRow0");tap("DeleteSelected");app.back();verify(app.selectingCache);compare(command,"");
   tap("DeleteSelected");tap("CacheConfirm");compare(command,"delete-cache");
   compare(body.ids,["1","2","3","21"]);compare(body.offset,20);
   app.applyCacheResult(command,JSON.stringify({total:19,offset:0,items:[track(8)],removed:3,protected:1}));
   verify(!app.selectingCache);compare(app.offset,0);verify(app.notice.indexOf("跳过")>=0);
  }
  function test_hold_and_back(){
   var row=findChild(app,"CloudTrackRow1");
   mousePress(row,250,70);wait(980);mouseRelease(row,250,70);
   verify(app.selectingCache);compare(app.selectedCacheIds,["2"]);compare(command,"");
   app.back();verify(!app.selectingCache);compare(app.page,"list");compare(command,"");
  }
  function test_favorites_and_playlist(){
   app.listing="favorites";wait(60);tap("CacheManage");compare(app.cachePrompt.count,23);
   tap("CacheConfirm");compare(command,"cache-batch");compare(arg,"");verify(body.confirm);
   app.listing="playlist";app.playlistId="9527";app.offset=20;
   tap("CacheManage");tap("CacheConfirm");compare(arg,"9527");verify(!body.queue);
   app.listing="playlists";wait(50);tap("TrackTool1");tap("CacheConfirm");compare(arg,"2");
  }
  function test_batch_controls(){
   compare(app.batchCaption({running:true,status:"media",title:"曲目"}),"正在补齐封面和歌词 · 曲目");
   app.listing="playlist";app.playlistId="42";app.sessionData={active:true,network:"disconnected",player:{volume:12}};
   wait(50);tap("CacheManage");verify(!app.cachePrompt);compare(command,"");app.notice="";
   app.sessionData={active:true,network:"connected",player:{volume:12},batch:{running:true,status:"downloading",saved:18,failed:1,skipped:3,total:94}};
   wait(80);compare(app.batchCount(app.cacheBatch),22);tap("BatchStop");compare(command,"batch-stop");
   app.listing="cached";app.consume({active:true,network:"connected",revision:5,lyricRevision:0,player:{volume:12},batch:{status:"cancelled",running:false}});
   compare(command,"cached");
  }
 }
}
