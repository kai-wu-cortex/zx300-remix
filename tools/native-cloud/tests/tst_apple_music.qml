// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../../../resources/apple-music" as Apple

Item {
 width:480;height:800
 Apple.AppleMusic {
  id:app
  function request(method,path,body,done){
   spec.calls.push({method:method,path:path,body:body,reply:done});
  }
  function probe(path,done){spec.art.push({path:path,reply:done});}
 }
 SignalSpy {id:exitSpy;target:app;signalName:"dismissed"}
 TestCase {
  id:spec;name:"AppleMusic";when:windowShown
  property var calls:[]
  property var art:[]
  function hit(name){
   var item=findChild(app,name);verify(!!item&&item.visible&&item.enabled,name);
   mouseClick(item,item.width/2,item.height/2);
  }
  function sample(n){
   var a=[];
   for(var i=0;i<n;i++)a.push({id:String(100+i),name:"Song "+i,artist:"Artist",album:"Album",duration:129000,url:"https://music.apple.com/cn/song/100"});
   return a;
  }
  function answer(data){
   var n=calls.length;
   calls[n-1].reply(202,'{"id":73}');
   tryVerify(function(){return calls.length>n;},1600);
   compare(calls[n].path,"status/73");calls[n].reply(200,JSON.stringify(data));
   wait(60);
  }
  function init(){
   app.stopIO();app.api="";app.open=true;app.page="list";app.region=0;
   app.pinyin={a:"啊",ni:"你泥",hao:"好"};app.pinyinPhrases={nihao:["你好"]};
   app.chinese=true;app.query="";calls=[];art=[];exitSpy.clear();
   app.api="http://127.0.0.1:1/mock/";
   compare(calls.length,1);
  }
  function cleanup(){app.stopIO();app.cancelCover();}
  function runtimeData(token,wpe,gst){
   return {catalogTokenPresent:token,wpeCandidate:wpe,gstreamerCandidate:gst,
           musicKitIntegrated:false,authorization:"unchecked",protectedMedia:"unchecked",playable:false};
  }
  function runtimeValue(i){return findChild(app,"AppleRuntimeValue"+i).text;}
  function test_runtime_does_not_cancel_catalog(){
   hit("AppleRuntime");compare(app.page,"runtime");
   compare(calls[1].method,"GET");compare(calls[1].path,"runtime");compare(calls[1].body,null);
   compare(findChild(app,"AppleRuntimeStatus").text,"暂不可用");
   calls[1].reply(200,JSON.stringify(runtimeData(true,true,true)));
   compare(runtimeValue(0),"已检测到文件");
   compare(runtimeValue(1),"检测到候选库");compare(runtimeValue(2),"检测到候选库");
   compare(runtimeValue(3),"未接入");compare(runtimeValue(4),"未验证");compare(runtimeValue(5),"未验证");
   calls[0].reply(202,'{"id":73}');tryVerify(function(){return calls.length===3;},1600);
   compare(calls[2].path,"status/73");calls[2].reply(200,JSON.stringify({status:"ok",items:sample(2)}));
   compare(runtimeValue(0),"本次查询通过");compare(findChild(app,"AppleRuntimeStatus").text,"暂不可用");
   hit("AppleBack");compare(app.page,"list");compare(app.songs.length,2);compare(calls.length,3);
  }
  function test_runtime_offline_and_invalid_responses(){
   answer({status:"offline"});hit("AppleRuntime");
   calls[2].reply(200,JSON.stringify(runtimeData(false,false,true)));
   compare(runtimeValue(0),"未检测到文件");compare(runtimeValue(1),"未检测到");
   compare(runtimeValue(2),"检测到候选库");
   hit("AppleRuntimeRetry");calls[3].reply(409,"");compare(runtimeValue(0),"检测失败");
   hit("AppleRuntimeRetry");var forged=runtimeData(true,true,true);forged.playable=true;
   calls[4].reply(200,JSON.stringify(forged));compare(runtimeValue(1),"检测失败");
   compare(findChild(app,"AppleRuntimeStatus").text,"暂不可用");
   hit("AppleRuntimeRetry");hit("AppleBack");hit("AppleRuntime");
   calls[5].reply(200,JSON.stringify(runtimeData(true,true,true)));compare(runtimeValue(1),"检测中…");
   calls[6].reply(200,JSON.stringify(runtimeData(true,true,false)));compare(runtimeValue(2),"未检测到");
   hit("AppleBack");compare(app.status,"offline");compare(calls.length,7);
  }
  function test_runtime_rejected_token(){
   answer({status:"developer_token_rejected"});hit("AppleRuntime");
   calls[2].reply(200,JSON.stringify(runtimeData(true,false,false)));
   compare(runtimeValue(0),"上次验证未通过");compare(runtimeValue(4),"未验证");
   hit("AppleBack");compare(app.status,"developer_token_rejected");
  }
  function test_runtime_detail_keeps_qr(){
   answer({status:"ok",items:sample(1)});hit("AppleSong0");hit("AppleRuntime");
   calls[2].reply(200,new Array(442).join("0"));
   calls[3].reply(200,JSON.stringify(runtimeData(true,false,false)));
   hit("AppleBack");compare(app.page,"detail");compare(app.codeBits.length,441);
   compare(app.selected.id,"100");verify(findChild(app,"AppleQr").visible);
   hit("AppleBack");compare(app.page,"list");compare(calls.length,4);
  }
  function test_first_open_charts_and_detail(){
   compare(calls[0].method,"POST");compare(calls[0].path,"request");
   compare(calls[0].body.kind,"charts");compare(calls[0].body.term,"");compare(calls[0].body.store,"cn");
   answer({status:"ok",items:sample(21)});compare(app.songs.length,20);
   hit("AppleSong0");compare(app.page,"detail");compare(calls[2].path,"qr/73/100");
   calls[2].reply(200,new Array(442).join("0"));
   compare(app.codeBits.length,441);compare(app.lengthLabel(129000),"2:09");
   hit("AppleBack");compare(app.page,"list");compare(app.codeBits,"");compare(app.songs.length,20);
   hit("AppleBack");compare(exitSpy.count,1);
  }
  function test_store_and_stale_response(){
   hit("AppleStore");hit("AppleRegion1");compare(calls[1].body.store,"us");
   calls[0].reply(202,'{"id":8}');compare(app.task,"");
   calls[1].reply(409,"");compare(app.status,"busy");
   hit("AppleRetry");compare(calls[2].body.store,"us");
   answer({status:"developer_token_required"});compare(app.status,"developer_token_required");
   hit("AppleRetry");answer({status:"ok",items:[]});compare(app.status,"ok");compare(app.songs.length,0);
  }
  function test_pinyin_and_backspace(){
   calls[0].reply(409,"");
   hit("AppleSearch");wait(50);
   var keys="nihao";for(var i=0;i<keys.length;i++)hit("AppleKey_"+keys[i]);
   hit("AppleOption1");compare(app.draft,"你好");compare(app.composing,"");
   hit("AppleControl3");compare(app.draft,"你");hit("AppleControl4");
   compare(calls[1].body.kind,"search");compare(calls[1].body.term,"你");
   answer({status:"ok",items:sample(1)});hit("AppleClearSearch");compare(calls[3].body.kind,"charts");
  }
  function test_english_numeric(){
   calls[0].reply(409,"");hit("AppleSearch");wait(50);
   hit("AppleControl1");hit("AppleKey_a");hit("AppleControl2");hit("AppleControl0");wait(40);
   hit("AppleKey_7");hit("AppleControl4");compare(calls[1].body.term,"a 7");
  }
  function test_missing_url_bad_qr_and_stale(){
   var rows=sample(2);rows[0].url="";
   answer({status:"ok",items:rows});
   hit("AppleSong0");compare(calls.length,2);hit("AppleBack");
   hit("AppleSong1");calls[2].reply(200,"123");verify(app.qrError);
   hit("AppleQrRetry");hit("AppleBack");calls[3].reply(200,new Array(442).join("1"));
   compare(app.codeBits,"");compare(app.page,"list");compare(calls.length,4);
  }
  function test_expired_page_refreshes_instead_of_looping(){
   answer({status:"ok",items:sample(1)});hit("AppleSong0");
   calls[2].reply(404,"");verify(app.pageExpired);
   hit("AppleQrRetry");compare(app.page,"list");compare(calls[3].path,"request");
   answer({status:"ok",items:sample(1)});hit("AppleSong0");verify(!app.pageExpired);
  }
  function test_exit_cancels_loading(){
   hit("AppleBack");compare(exitSpy.count,1);
   calls[0].reply(202,'{"id":23}');wait(700);
   compare(calls.length,1);compare(app.task,"");
  }
  function test_invalid_job(){
   calls[0].reply(202,'{"id":"../bad"}');compare(app.status,"invalid_response");compare(app.task,"");
   hit("AppleRetry");answer({status:"ok",items:[{id:"/",name:"bad"}]});compare(app.status,"invalid_response");
  }
  function test_poll_progress(){
   calls[0].reply(202,'{"id":10}');tryVerify(function(){return calls.length===2;},1600);
   calls[1].reply(200,'{"status":"loading"}');tryVerify(function(){return calls.length===3;},1600);
   compare(calls[2].path,"status/10");calls[2].reply(200,'{"status":"offline"}');compare(app.status,"offline");
  }
  function test_viewport_only_and_stale_art(){
   var rows=sample(20);
   for(var i=0;i<rows.length;i++)rows[i].artwork="mock";
   answer({status:"ok",items:rows});
   tryVerify(function(){return art.length===1;},1200);
   verify(app.viewport.length<=8);compare(art[0].path,"73/100");
   art[0].reply(202,"loading");wait(240);compare(art.length,1);
   tryVerify(function(){return art.length===2;},2000);
   compare(art[1].path,"73/100?r=1");
   var list=findChild(app,"AppleResults");list.positionViewAtEnd();wait(80);
   verify(app.viewport.indexOf("73/100")<0);art[1].reply(200,"ready");
   compare(app.readyCovers.length,0);
   tryVerify(function(){return art.length===3;},1200);
   compare(art[2].path,app.viewport[0]);
   art[2].reply(404,"");tryVerify(function(){return art.length===4;},1200);
   compare(art[3].path,app.viewport[1]);hit("AppleSearch");compare(app.viewport.length,0);
   art[3].reply(200,"ready");wait(300);compare(art.length,4);compare(app.readyCovers.length,0);
  }
 }
}
