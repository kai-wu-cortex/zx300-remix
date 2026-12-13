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
   if(path==="action"){test.calls.push(data.command);done(202,"");}
   else if(path==="open")done(202,"");
   else if(path==="status")done(200,JSON.stringify(test.first));
  }
 }
 TestCase {
  id:test;name:"UpgradeSession";when:windowShown
  property var calls:[]
  property var first:({})
  function state(network,mode){
   return {active:true,autoConnect:true,phone:"peer",busy:false,audioOutput:mode||"wired",
           panAudioAvailable:true,panOwned:network==="connected",savedAccount:true,
           network:network,revision:1,lyricRevision:0,player:{volume:31},queue:[]};
  }
  function init(){
   calls=[];app.pending=false;app.visible=true;app.account="";app.seen=-1;app.history=[];
   app.page="home";app.loginPolling=false;app.sessionData=state("disconnected");first=state("");
  }
  function test_offline_saved_account_does_not_open_qr(){
   first.autoConnect=false;app.openApp();compare(calls.length,0);
   verify(app.accountLabel.indexOf("已保存")>=0);app.openSetting("account");
   compare(app.page,"account");compare(calls.length,0);
  }
  function test_reboot_restores_combined_mode_once_then_checks_login(){
   first=state("","pan-bluetooth");first.busy=true;app.openApp();compare(calls.length,0);
   first.busy=false;app.consume(first);app.consume(first);
   compare(calls.join(","),"restore-network");
   var s=state("reconnecting","pan-bluetooth");s.panOwned=true;app.consume(s);
   s.network="connected";s.clockNeedsSync=true;app.consume(s);compare(calls.length,1);
   s.clockNeedsSync=false;app.consume(s);app.consume(s);compare(calls.join(","),"restore-network,account");
   s.revision=2;s.kind="account";s.result="account\t1\t测试名称\n";app.consume(s);
   compare(app.account,"测试名称");compare(app.sessionData.audioOutput,"pan-bluetooth");
  }
  function test_offline_or_busy_does_not_steal_bluetooth(){
   first=state("","sony-bluetooth");app.openApp();compare(calls.length,0);
   first=state("connecting");first.panOwned=true;app.openApp();compare(calls.length,0);
   first=state("");first.phone="";app.openApp();compare(calls.length,0);
   first=state("failed");app.openApp();compare(calls.length,0);
   first=state("");first.autoConnect=false;app.openApp();compare(calls.length,0);
  }
  function test_busy_sony_radio_defers_then_stops_on_manual_action(){
   app.openApp();compare(calls.join(","),"restore-network");
   var s=state("");s.revision=2;s.kind="restore-network";s.restoreBlocked=true;
   s.message="蓝牙正在使用";app.consume(s);app.consume(s);compare(calls.length,1);
   app.restoreAfter=0;app.consume(s);compare(calls.length,2);
   s.revision=3;app.consume(s);app.action("disconnect");app.restoreAfter=0;app.consume(s);
   compare(calls.join(","),"restore-network,restore-network,disconnect");
  }
  function test_manual_output_change_cancels_deferred_start(){
   first.busy=true;app.openApp();app.action("audio-output","bluetooth");
   first.busy=false;app.consume(first);compare(calls.join(","),"audio-output");
  }
  function test_server_timeout_preserves_name_with_bounded_retries(){
   first=state("connected");app.openApp();app.account="已有账号";
   var s=state("connected");s.kind="account";s.message="请求未完成";
   for(var i=2;i<=6;i++){
    s.revision=i;app.consume(s);compare(app.account,"已有账号");
    app.accountRetryAfter=0;app.consume(s);
   }
   compare(calls.join(","),"account,account,account");
   s.revision=7;s.accountExpired=true;app.consume(s);
   compare(app.account,"");verify(app.accountLabel.indexOf("登录")>=0);compare(calls.length,3);
  }
  function test_logout_does_not_trigger_another_check(){
   first=state("connected");app.openApp();app.account="旧账号";
   var s=state("connected");s.kind="account";s.message="暂时离线";s.revision=2;app.consume(s);
   app.action("logout");s.kind="logout";s.message="";s.savedAccount=false;s.revision=3;app.consume(s);
   app.accountRetryAfter=0;app.consume(s);compare(app.account,"");compare(calls.join(","),"account,logout");
  }
  function test_verification_is_not_treated_as_signed_in(){
   first=state("connected");app.openApp();app.account="旧账号";
   var s=state("connected");s.revision=2;s.kind="account";s.result="login\t8821\n";app.consume(s);
   compare(app.account,"");compare(app.loginState,8821);verify(!app.accountSaved);
  }
  function test_stale_selection_is_not_replayed_on_reopen(){
   first.kind="select-phone";first.autoConnect=false;app.openApp();compare(calls.length,0);
  }
 }
}
