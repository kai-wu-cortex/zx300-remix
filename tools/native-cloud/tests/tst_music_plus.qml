import QtQuick 2.3
import QtTest 1.1
import "../../../resources/music-plus" as Plus
Item {
 width:480;height:800
 Plus.MusicPlus {id:app;visible:true
  function poll(){}
  function request(method,path,data,done){test.lastCommand=data?data.command:"";}
 }
 TestCase {
  id:test;name:"MusicPlusIndependent";when:windowShown
  property string lastCommand:""
  function init(){lastCommand="";app.pending=false;app.sessionData={player:{},queue:[],active:true,sourceEnabled:true};app.history=[];}
  function test_apple_status(){compare(app.providerStatus("apple"),"待配置 · 完整播放未接入");}
  function test_apple_not_netease(){app.action("play","",{queue:[{source:"apple",id:"42"}],index:0});compare(lastCommand,"");verify(app.outputToast.indexOf("授权播放")>=0);app.action("enqueue","",{song:{source:"apple",id:"42"}});compare(lastCommand,"");app.action("play","",{queue:[{source:"netease",id:"42"}],index:0});compare(lastCommand,"play");}
  function test_identity(){compare(app.objectName,"ZX300MusicPlus");app.chooseTab(0);compare(app.pageTitle,"音乐+");}
  function test_sources_tab(){app.chooseTab(2);compare(app.page,"library");verify(app.providerCatalog.length>30);compare(lastCommand,"");}
  function test_no_account_actions(){app.action("login");compare(lastCommand,"");app.action("account");compare(lastCommand,"");}
  function test_unchecked_search(){app.sessionData={player:{},sourceEnabled:false};app.submitSearch();compare(lastCommand,"");verify(app.outputToast.indexOf("勾选")>=0);}
  function test_queue_entry(){app.sessionData={queue:[{id:"1",name:"test"}],player:{}};app.load("queue","播放队列");compare(app.page,"queue");compare(app.rows.length,1);}
  function test_local_favorites(){app.page="list";app.listing="favorites";app.seen=-1;app.consume({active:true,player:{},revision:12,kind:"favorites",result:JSON.stringify({total:1,offset:0,items:[{source:"netease",id:"1",name:"test"}]}),lyricRevision:0});compare(app.rows.length,1);compare(app.rows[0].source,"netease");}
 }
}
