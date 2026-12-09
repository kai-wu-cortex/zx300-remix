import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true
  function action(cmd,arg,extra){test.calls.push({cmd:cmd,arg:arg});}
  function poll(){}
  function ensureArt(){}
 }
 TestCase {
  id:test;name:"BluetoothDiscovery";when:windowShown
  property var calls:[]
  function state(mode,busy,revision,kind,result,message){return {active:true,audioOutput:mode,busy:busy,revision:revision,kind:kind||"",result:result||"",message:message||"",network:"disconnected",lyricRevision:0,player:{volume:24},queue:[],panAudioAvailable:true};}
  function init(){calls=[];app.page="audio-output";app.visible=true;app.history=[];app.rows=[];app.pending=false;app.seen=10;app.accountAfterConnect=false;app.audioScanPending=false;app.scanState="idle";app.requestedOutput="";app.outputToast="";app.sessionData=state("wired",false,10);}
  function test_scan_when_already_wired_starts_immediately(){app.scanHeadphones();compare(calls.length,1);compare(calls[0].cmd,"scan-headphones");compare(app.page,"headphones");}
  function test_experimental_scan_preserves_output(){app.sessionData=state("pan-bluetooth",false,10);app.scanHeadphones();compare(calls.length,1);compare(calls[0].cmd,"scan-headphones");compare(app.sessionData.audioOutput,"pan-bluetooth");}
  function test_scan_waits_for_handoff_to_finish(){app.sessionData=state("sony-bluetooth",false,10);app.scanHeadphones();compare(calls[0].cmd,"audio-output");compare(calls[0].arg,"wired");app.consume(state("wired",true,11,"audio-output"));compare(calls.length,1);app.consume(state("wired",false,11,"audio-output"));compare(calls.length,2);compare(calls[1].cmd,"scan-headphones");app.consume(state("wired",false,11,"audio-output"));compare(calls.length,2);}
  function test_failed_handoff_does_not_scan(){app.sessionData=state("sony-bluetooth",false,10);app.scanHeadphones();app.consume(state("sony-bluetooth",false,11,"audio-output","","切换失败"));compare(calls.length,1);compare(app.scanState,"error");verify(!app.audioScanPending);}
  function test_unnamed_and_duplicate_results_are_kept_once(){app.scanHeadphones();app.consume(state("wired",false,11,"scan-headphones","00:11:22:33:44:55\nAA:BB:CC:DD:EE:FF name=Other\n00:11:22:33:44:55 name=HUAWEI FreeBuds 5\nAA:BB:CC:DD:EE:FF\ninvalid name=bad"));compare(app.rows.length,2);compare(app.rows[0].name,"HUAWEI FreeBuds 5");compare(app.rows[1].name,"Other");compare(app.scanState,"done");}
  function test_unnamed_result_has_identifiable_label(){app.scanHeadphones();app.consume(state("wired",false,11,"scan-headphones","00:11:22:33:44:55"));compare(app.rows.length,1);verify(app.rows[0].name.indexOf("44:55")>=0);}
  function test_selected_phone_is_not_a_headphone(){app.scanHeadphones();var s=state("wired",false,11,"scan-headphones","00:11:22:33:44:55 name=Phone\nAA:BB:CC:DD:EE:FF name=Earbuds");s.phone="00:11:22:33:44:55";app.consume(s);compare(app.rows.length,1);compare(app.rows[0].name,"Earbuds");}
  function test_scan_result_does_not_replace_music_list(){app.page="list";app.rows=[{id:"12",name:"Song",artist:"Artist",duration:1000}];app.consume(state("wired",false,11,"scan-headphones","00:11:22:33:44:55 name=Headphones"));compare(app.rows[0].id,"12");}
  function test_scan_cannot_be_repeated_while_running(){app.scanHeadphones();app.scanHeadphones();compare(calls.length,1);}
  function test_empty_and_error_are_distinct(){app.scanHeadphones();app.consume(state("wired",false,11,"scan-headphones",""));compare(app.scanState,"done");app.scanHeadphones();app.consume(state("wired",false,12,"scan-headphones","","控制器忙"));compare(app.scanState,"error");}
  function test_back_cancels_deferred_scan(){app.sessionData=state("sony-bluetooth",false,10);app.scanHeadphones();app.back();app.consume(state("wired",false,11,"audio-output"));compare(calls.length,1);}
  function test_toast_waits_for_confirmed_mode(){app.chooseOutput("balanced");compare(app.outputToast,"");compare(app.sessionData.audioOutput,"wired");app.consume(state("balanced",false,11,"audio-output"));verify(app.outputToast.indexOf("4.4")>=0);compare(app.sessionData.audioOutput,"balanced");verify(!app.modal);}
  function test_same_mode_has_feedback_without_request(){app.chooseOutput("wired");compare(calls.length,0);verify(app.outputToast.indexOf("3.5")>=0);}
  function test_failed_mode_has_no_success_toast(){app.chooseOutput("pan-bluetooth");app.consume(state("wired",false,11,"audio-output","","请先扫描并选择实验耳机"));compare(app.outputToast,"");compare(app.requestedOutput,"");}
 }
}
