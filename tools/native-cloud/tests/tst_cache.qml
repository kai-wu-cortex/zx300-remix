import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true;function action(command,arg,extra){test.command=command;test.body=extra||{};pending=true;}function poll(){} }
 TestCase {
  id:test;name:"OfflineMusicUI";when:windowShown
  property string command:""
  property var body:({})
  function init(){command="";body={};app.pending=false;app.cacheFetchPending=false;app.accountAfterConnect=false;app.seen=-1;app.notice="";app.clearCacheConfirm=false;app.history=[];app.sessionData={active:true,player:{volume:31},network:"disconnected",queue:[]};}
  function test_cached_folder_no_login(){app.load("cached","已缓存音乐");compare(command,"cached");compare(app.page,"list");compare(app.listing,"cached");}
  function test_cached_play_uses_offline_queue(){app.listing="cached";app.rows=[{id:"123",name:"缓存歌曲",artist:"歌手",duration:1000}];app.playAt(0);compare(command,"play");verify(body.offline);compare(body.index,0);compare(app.page,"player");}
  function test_cache_results(){app.page="list";app.listing="cached";app.consume({active:true,lyricRevision:0,revision:1,kind:"cached",result:JSON.stringify({total:21,bytes:1048576,offset:20,items:[{id:"2",name:"测试",artist:"歌手",duration:1000}]}),player:{volume:31},queue:[]});compare(app.rows.length,1);compare(app.total,21);compare(app.offset,20);compare(app.cachedBytes,1048576);}
  function test_deferred_cache_precedes_account(){app.page="list";app.listing="cached";app.cacheFetchPending=true;app.accountAfterConnect=true;app.consume({active:true,network:"connected",busy:false,lyricRevision:0,revision:1,kind:"",player:{volume:31},queue:[]});compare(command,"cached");verify(app.accountAfterConnect);verify(!app.cacheFetchPending);}
  function test_cancel_is_non_destructive(){app.clearCacheConfirm=true;app.back();verify(!app.clearCacheConfirm);compare(command,"");}
  function test_clear_requires_explicit_action(){app.clearCacheConfirm=true;app.clearPlaybackCache();compare(command,"clear-cache");verify(body.confirm);verify(!app.clearCacheConfirm);}
  function test_clear_keeps_library_and_offline_queue(){
   app.page="list";app.listing="cached";
   app.consume({active:true,lyricRevision:0,revision:1,kind:"clear-cache",result:JSON.stringify({total:1,bytes:123,offset:0,items:[{id:"42",name:"歌曲"}]}),player:{volume:31},queue:[]});
   compare(app.total,1);compare(app.cachedBytes,123);compare(app.rows[0].id,"42");
   verify(app.notice.indexOf("保留")>=0);app.playAt(0);verify(body.offline);
  }
 }
}
