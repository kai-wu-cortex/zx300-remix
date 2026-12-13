// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {
  id:app;visible:true
  function poll(){}
  function request(method,path,data,done){
   if(path==="action"){test.calls.push(data);done(test.reply,"");}
  }
 }
 TestCase {
  id:test;name:"PhoneDiscovery";when:windowShown
  property var calls:[]
  property int reply:202
  readonly property string peer:"00:11:22:33:44:55"
  readonly property string nearby:peer+" name=Test Phone"
  function status(revision,kind){
   return {active:true,revision:revision,kind:kind,network:"disconnected",audioOutput:"wired",
           player:{volume:12},queue:[],lyricRevision:0,busy:false,savedAccount:false};
  }
  function init(){
   app.page="home";app.sessionData=status(1,"");app.visible=true;app.history=[];app.rows=[];
   app.pending=false;app.seen=1;app.firstStatus=false;app.backendNotice="";app.notice="";
   app.networkReturnPending=false;app.accountAfterConnect=false;app.outputToast="";
   app.page="connection";calls=[];reply=202;wait(30);
  }
  function tap(name){
   var control=findChild(app,name);verify(!!control,name);verify(control.visible&&control.enabled,name);
   mouseClick(control,control.width/2,control.height/2);
  }
  function title(){return findChild(app,"CloudPhoneScanTitle").text;}
  function choose(){
   tap("CloudNetwork_scan");compare(app.page,"network");compare(calls[0].command,"scan");
   var s=status(2,"scan");s.result=nearby;app.consume(s);wait(220);
   tap("CloudTrackRow0");compare(calls[1].command,"select-phone");compare(calls[1].arg,peer);
  }
  function test_scan_failure_empty_and_retry_are_distinct(){
   tap("CloudNetwork_scan");compare(title(),"正在搜索手机…");
   verify(!findChild(app,"CloudScanAgain").enabled);
   var bad=status(2,"scan");bad.message="蓝牙控制器暂未就绪";bad.result=nearby;
   app.consume(bad);app.consume(bad);compare(app.rows.length,0);compare(app.notice,"");
   compare(title(),"手机搜索未完成");compare(findChild(app,"CloudPhoneScanHint").text,bad.message);
   wait(220);tap("CloudScanAgain");compare(calls.length,2);compare(app.history.length,1);
   app.consume(bad);compare(title(),"正在搜索手机…");compare(app.notice,"");
   app.consume(status(3,"scan"));compare(title(),"未发现手机");compare(app.rows.length,0);
   verify(findChild(app,"CloudScanAgain").enabled);
  }
  function test_retry_clears_results_and_unlocks_after_http_failure(){
   tap("CloudNetwork_scan");var s=status(2,"scan");s.result=nearby;app.consume(s);
   wait(220);compare(app.rows.length,1);reply=409;tap("CloudScanAgain");wait(20);
   compare(app.rows.length,0);compare(title(),"手机搜索未完成");
   verify(findChild(app,"CloudScanAgain").enabled);
   reply=202;tap("CloudScanAgain");compare(title(),"正在搜索手机…");
  }
  function test_wired_selection_waits_for_real_connection(){
   choose();verify(title().indexOf("连接")>=0);verify(!findChild(app,"CloudTrackRow0").enabled);
   var selected=status(3,"select-phone");selected.phone=peer;app.consume(selected);app.consume(selected);
   compare(calls.length,3);compare(calls[2].command,"connect");compare(app.page,"network");
   var s=status(4,"connect");s.phone=peer;s.network="connecting";s.panOwned=true;
   app.consume(s);compare(app.page,"network");verify(title().indexOf("连接")>=0);
   verify(!findChild(app,"CloudScanAgain").enabled);
   s=status(4,"connect");s.phone=peer;s.network="dhcp";s.panOwned=true;
   app.consume(s);verify(title().indexOf("获取网络")>=0);
   s=status(4,"connect");s.phone=peer;s.phoneName="Test Phone";s.network="connected";s.panOwned=true;
   app.consume(s);compare(app.page,"connection");compare(app.hotspotTitle,"Test Phone");
   compare(app.sessionData.audioOutput,"wired");compare(calls.length,3);
  }
  function test_discard_replaced_or_abandoned_selection(){
   choose();var wrong=status(3,"select-phone");wrong.phone="00:11:22:33:44:66";
   app.consume(wrong);compare(calls.length,2);verify(app.notice.indexOf("手机")>=0);
   tap("CloudTrackRow0");app.back();var late=status(4,"select-phone");late.phone=peer;
   app.consume(late);compare(calls.length,3);compare(app.page,"connection");
  }
  function test_scan_errors_stay_on_their_own_page(){
   var s=status(2,"scan-headphones");s.audioOutput="balanced";s.message="耳机搜索未完成";
   app.consume(s);compare(app.notice,"");app.networkAction("scan");app.back();
   s=status(3,"scan");s.audioOutput="balanced";s.message="手机搜索未完成";
   app.consume(s);app.consume(s);compare(app.notice,"");compare(app.page,"connection");
   app.page="player";s.message="播放出错";app.consume(s);compare(app.notice,"播放出错");
  }
  function test_balanced_output_keeps_mode_on_phone_retry(){
   var s=status(1,"");s.audioOutput="balanced";app.sessionData=s;
   tap("CloudNetwork_scan");s=status(2,"scan");s.audioOutput="balanced";s.message="手机搜索未完成";
   app.consume(s);wait(220);tap("CloudScanAgain");compare(calls.length,2);
   compare(calls[1].command,"scan");compare(app.sessionData.audioOutput,"balanced");
  }
  function test_connection_error_can_be_read_and_dismissed(){
   choose();var failed=status(3,"select-phone");failed.message="选择失败";
   app.consume(failed);app.consume(failed);compare(app.notice,failed.message);
   app.notice="";app.consume(failed);compare(app.notice,"");
   app.back();app.back();app.consume(failed);compare(app.notice,"");
   compare(calls.length,2);
  }
  function test_stop_pending_connection_before_switching_phone(){
   var s=status(1,"");s.network="reconnecting";s.panOwned=true;s.phone=peer;
   app.sessionData=s;wait(40);verify(!findChild(app,"CloudNetwork_connect").visible);
   tap("CloudNetwork_disconnect");compare(calls[0].command,"disconnect");
   s=status(2,"disconnect");s.phone=peer;app.consume(s);wait(40);
   tap("CloudNetwork_scan");compare(calls[1].command,"scan");
  }
  function test_lost_receipt_allows_retry_without_connecting_old_phone(){
   tap("CloudNetwork_scan");
   var s=status(3,"quality");app.consume(s);wait(220);
   verify(findChild(app,"CloudScanAgain").enabled);compare(title(),"手机搜索未完成");
   s=status(4,"select-phone");s.phone=peer;app.consume(s);compare(calls.length,1);
  }
  function test_reopened_scan_failure_never_leaks_to_home(){
   app.page="home";app.firstStatus=true;app.seen=-1;
   var s=status(8,"scan-headphones");s.message="耳机搜索未完成";
   app.consume(s);app.consume(s);verify(app.notice.indexOf("耳机")<0);
  }
 }
}
