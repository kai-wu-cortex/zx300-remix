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
  function request(method,path,data,done){
   if(path==="action"){spec.calls.push(data);done(spec.code,"");}
  }
 }
 TestCase {
  id:spec;name:"DailyRecommendations";when:windowShown
  property var calls:[]
  property int code:202
  function state(){
   return {active:true,revision:1,lyricRevision:1,network:"connected",savedAccount:true,
           player:{volume:24},queue:[],audioOutput:"wired",busy:false};
  }
  function reply(rows,message){
   var s=state();s.revision=app.seen+1;s.kind="daily";s.result=rows;s.message=message||"";
   app.consume(s);wait(210);
  }
  function item(id){return findChild(app,id);}
  function tap(id){
   var hit=item(id);verify(!!hit&&hit.visible&&hit.enabled,id);
   mouseClick(hit,16,20);
  }
  function init(){
   calls=[];code=202;app.visible=true;app.chooseTab(0);app.pending=false;
   app.account="";app.loginState=0;app.firstStatus=false;app.seen=1;app.outputToast="";
   app.accountAfterConnect=false;app.restorePending=false;app.sessionData=state();wait(220);
  }
  function test_home_only_fetches_on_tap(){
   compare(calls.length,0);
   var entry=item("CloudDailyEntry");verify(entry.mapToItem(app,0,entry.height).y<=658);
   tap("CloudDailyEntry");compare(app.pageTitle,"每日推荐");compare(app.listing,"daily");
   compare(calls[0].command,"daily");compare(calls[0].arg,"0");compare(app.dailyRequest,0);
   app.openDaily(0);compare(calls.length,1);
   reply("page\t0\t2\n101\t212000\t第一首\t甲\n102\t145000\t第二首\t乙\n");
   compare(app.rows.length,2);compare(app.rows[1].artist,"乙");compare(app.rows[1].duration,145000);
   verify(!item("CloudCacheManage").visible);verify(item("CloudFlowEntry").visible);
   tap("CloudDailyPlay");compare(app.page,"player");compare(calls[1].command,"play");
   compare(calls[1].queue.length,2);compare(calls[1].index,0);compare(calls[1].offline,false);
   app.back();wait(230);compare(app.rows.length,2);tap("CloudTrackRow1");
   compare(calls[2].index,1);compare(calls[2].queue[1].id,"102");
  }
  function test_offline_and_login(){
   var s=state();s.network="disconnected";app.sessionData=s;
   tap("CloudDailyEntry");compare(app.page,"connection");compare(calls.length,0);
   app.back();wait(220);s=state();s.clockNeedsSync=true;app.sessionData=s;
   tap("CloudDailyEntry");compare(app.page,"home");compare(calls.length,0);
   s=state();s.savedAccount=false;app.sessionData=s;
   tap("CloudDailyEntry");compare(app.page,"login");compare(calls.length,1);compare(calls[0].command,"login");
  }
  function test_expired_session(){
   var s=state();s.accountExpired=true;app.sessionData=s;
   tap("CloudDailyEntry");compare(calls[0].command,"login");compare(app.page,"login");
  }
  function test_verification_and_superseded_request(){
   app.loginState=8821;tap("CloudDailyEntry");
   compare(app.page,"login");compare(app.loginState,8821);compare(calls.length,0);
   app.back();app.loginState=0;wait(220);tap("CloudDailyEntry");
   var s=state();s.revision=2;s.kind="account";s.result="account\t1\t测试\n";
   app.consume(s);wait(220);compare(app.dailyRequest,-1);
   tap("CloudDailyRetry");compare(calls.length,2);
   reply("page\t20\t21\n999\t50000\t旧结果\t甲\n");
   compare(app.rows.length,0);compare(app.offset,0);compare(app.dailyRequest,-1);
  }
  function test_empty_and_error_retry(){
   tap("CloudDailyEntry");reply("page\t0\t0\n");
   compare(item("CloudDailyStatus").text,"今天暂无推荐歌曲");
   code=409;tap("CloudDailyRetry");compare(app.dailyRequest,-1);verify(app.notice.length>0);
   code=202;tap("CloudDailyRetry");reply("","每日推荐暂时不可用，请稍后重试");
   compare(app.rows.length,0);compare(app.dailyRequest,-1);
   tap("CloudDailyRetry");reply("page\t0\t1\n33\t123000\t今日\t歌手\n");
   compare(app.history.length,1);compare(app.rows[0].id,"33");
  }
  function test_paging_and_stale_result(){
   tap("CloudDailyEntry");var first="page\t0\t21\n";
   for(var i=0;i<20;i++)first+=(100+i)+"\t40400\t歌\t歌手\n";
   reply(first);compare(app.total,21);
   var list=item("CloudResults");list.positionViewAtEnd();wait(80);
   tap("CloudScanAgain");compare(calls[1].arg,"20");
   reply("","网络错误");compare(app.offset,0);compare(app.rows.length,20);
   tap("CloudScanAgain");compare(calls[2].arg,"20");
   reply("page\t20\t21\n120\t89999\t最后一首\t乙\n");
   compare(app.offset,20);compare(app.rows.length,1);
   tap("CloudScanAgain");compare(calls[3].arg,"0");app.back();
   app.load("favorites","喜欢的歌曲");reply(first);
   compare(app.listing,"favorites");compare(app.rows.length,0);compare(app.dailyRequest,-1);
  }
 }
}
