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
   if(path==="action"){test.calls.push(data);done(202,"");}
  }
 }
 TestCase {
  id:test;name:"ForgetPhone";when:windowShown
  property var calls:[]
  function phone(peer,connected){
   return {active:true,autoConnect:true,phone:peer,phoneName:peer?"<b>测试热点</b>":"",
           busy:false,panOwned:connected,audioOutput:"pan-bluetooth",headphoneName:"演示耳机",
           savedAccount:true,network:connected?"connected":"disconnected",
           revision:1,lyricRevision:0,player:{volume:12},queue:[]};
  }
  function init(){
   app.visible=true;app.pending=false;app.page="connection";app.history=[];
   app.sessionData=phone("00:11:22:33:44:55",true);app.notice="";app.outputToast="";
   app.account="已登录";app.seen=1;app.accountAfterConnect=false;calls=[];wait(25);
  }
  function cleanup(){app.back();}
  function tap(id){var hit=findChild(app,id);verify(hit!==null,id);verify(hit.visible&&hit.enabled,id);mouseClick(hit,hit.width/2,hit.height/2);}
  function test_cancel_and_back_do_not_disconnect(){
   tap("CloudNetwork_forget");compare(calls.length,0);
   var title=findChild(app,"CloudConfirmSubject");compare(title.textFormat,Text.PlainText);
   compare(title.text,"<b>测试热点</b>");tap("CloudForgetCancel");verify(!app.forgetTarget);
   tap("CloudNetwork_forget");app.back();compare(app.page,"connection");verify(!app.forgetTarget);
   compare(calls.length,0);verify(app.networkConnected);
  }
  function test_confirm_only_targets_the_shown_phone(){
   app.restorePending=true;app.restoreAfter=Date.now()+30000;
   tap("CloudNetwork_forget");tap("CloudForgetConfirm");
   compare(calls.length,1);compare(calls[0].command,"forget-phone");
   compare(calls[0].arg,"00:11:22:33:44:55");compare(calls[0].confirm,true);
   verify(!app.restorePending);verify(!app.outputToast);
   var s=phone("",false);s.autoConnect=false;s.revision=2;s.kind="forget-phone";
   app.consume(s);compare(app.account,"已登录");compare(app.sessionData.headphoneName,"演示耳机");
   compare(app.hotspotTitle,"尚未选择手机");verify(app.outputToast.indexOf("已忽略")>=0);
   verify(!findChild(app,"CloudNetwork_forget").visible);compare(calls.length,1);
  }
  function test_changed_peer_and_busy_state_cancel_request(){
   tap("CloudNetwork_forget");app.sessionData=phone("00:11:22:33:44:66",true);
   app.confirmForget();compare(calls.length,0);verify(!app.forgetTarget);
   tap("CloudNetwork_forget");var s=phone("00:11:22:33:44:66",true);s.busy=true;
   app.sessionData=s;app.confirmForget();compare(calls.length,0);
  }
  function test_playback_or_batch_blocks_forget(){
   var s=phone("00:11:22:33:44:55",true);s.player.running=true;app.sessionData=s;
   app.networkAction("forget");verify(!app.forgetTarget);
   s=phone("00:11:22:33:44:55",true);s.batch={running:true};app.sessionData=s;
   app.networkAction("forget");verify(!app.forgetTarget);compare(calls.length,0);
  }
  function test_saved_offline_phone_can_be_forgotten(){
   var s=phone("00:11:22:33:44:55",false);s.audioOutput="sony-bluetooth";app.sessionData=s;
   wait(10);tap("CloudNetwork_forget");tap("CloudForgetConfirm");compare(calls.length,1);
   compare(calls[0].command,"forget-phone");compare(app.page,"connection");
   var failed=phone("00:11:22:33:44:55",false);failed.revision=2;failed.kind="forget-phone";
   failed.message="设备已变化";app.consume(failed);verify(!app.outputToast);compare(app.notice,failed.message);
  }
  function test_disconnect_is_separate(){tap("CloudNetwork_disconnect");compare(calls[0].command,"disconnect");verify(!app.forgetTarget);}
  function test_paused_phone_and_backend_veto(){
   var s=phone("00:11:22:33:44:55",true);s.player.running=true;s.player.paused=true;
   s.canForgetPhone=false;app.sessionData=s;app.networkAction("forget");verify(!app.forgetTarget);
   var p=phone("00:11:22:33:44:55",true);p.player.running=true;p.player.paused=true;
   p.canForgetPhone=true;app.sessionData=p;app.networkAction("forget");verify(!!app.forgetTarget);
   app.confirmForget();compare(calls.length,1);compare(calls[0].command,"forget-phone");
  }
  function test_device_actions_fit_above_mini_player(){
   var s=phone("00:11:22:33:44:55",true);s.headphoneName="很长的耳机名称很长的耳机名称很长的耳机名称";s.panAudioAvailable=true;
   s.player.song={id:"123",name:"测试",artist:"某歌手",duration:180000};app.sessionData=s;
   wait(30);var mini=findChild(app,"CloudMiniPlayer");verify(mini.visible);
   var forget=findChild(app,"CloudNetwork_forget");
   verify(forget.mapToItem(app,0,forget.height).y<=mini.y);
   app.page="audio-output";wait(30);var scan=findChild(app,"CloudScanHeadphones");
   verify(scan.visible);verify(scan.mapToItem(app,0,scan.height).y<=mini.y);
  }
 }
}
