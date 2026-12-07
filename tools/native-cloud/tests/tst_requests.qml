import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {
  id:app;visible:false
  function createRequest(){var r={readyState:0,status:0,responseText:"",onreadystatechange:null,aborts:0,open:function(){if(test.throwOpen)throw new Error("transport unavailable");},setRequestHeader:function(){},send:function(){},abort:function(){this.aborts++;},complete:function(code,text){this.status=code;this.responseText=text;this.readyState=4;if(this.onreadystatechange)this.onreadystatechange();}};test.requests.push(r);return r;}
  function ensureArt(){}
 }
 TestCase {
  id:test;name:"RequestRecovery";when:windowShown
  property var requests:[]
  property bool throwOpen:false
  function init(){app.visible=false;app.expireRequests(Date.now()+60000);requests=[];throwOpen=false;app.polling=false;app.pending=false;app.opening=false;app.api="http://fixture/";app.notice="";app.backendNotice="";app.seen=1;app.lyricSeen=1;app.accountAfterConnect=false;app.sessionData={active:true,network:"disconnected",player:{volume:24},queue:[]};}
  function status(){return {active:true,revision:1,lyricRevision:1,network:"disconnected",message:"",player:{volume:24,running:true,elapsed:1500,song:{id:"12",name:"缓存歌曲",artist:"歌手",duration:10000}},queue:[]};}
  function test_abort_without_done_releases_poll(){app.visible=true;app.poll();verify(app.polling);var stalled=requests[0];app.expireRequests(Date.now()+4000);verify(!app.polling);compare(stalled.aborts,1);compare(app.inflight.length,0);app.poll();requests[1].complete(200,JSON.stringify(status()));compare(app.song.id,"12");compare(app.player.elapsed,1500);compare(app.notice,"");verify(!app.polling);}
  function test_hidden_guard_request_times_out(){var calls=0;app.request("GET","status",null,function(code){calls++;compare(code,0);});app.expireRequests(Date.now()+4000);compare(calls,1);compare(app.inflight.length,0);requests[0].complete(200,"{}");compare(calls,1);}
  function test_send_exception_releases_open(){throwOpen=true;app.openApp();verify(!app.opening);compare(app.inflight.length,0);}
  function test_action_timeout_releases_pending(){app.action("play","",{queue:[],index:0});verify(app.pending);app.expireRequests(Date.now()+13000);verify(!app.pending);compare(app.inflight.length,0);}
  function test_error_clears_without_revision_change(){var s=status();s.message="音频输出失败，请返回后重试";app.consume(s);compare(app.notice,s.message);app.consume(status());compare(app.notice,"");compare(app.song.id,"12");app.notice="本地操作提示";app.consume(status());compare(app.notice,"本地操作提示");}
 }
}
