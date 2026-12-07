import QtQuick 2.3
import QtTest 1.1
import "../../../resources/astrapod" as Port
Item {
 id:screen;width:480;height:800
 Item {id:home;width:480;height:800;property var function_icon_info:({dac_icon_normal:""})}
 QtObject {id:cloud;property bool visible:false;property bool opening:false}
 Port.SonyWiliEntry {id:entry;rootItem:screen;homeItem:home;nativeApp:cloud;api:"test/";function request(method,path,done){test.calls.push(path);entry.pending=false;}}
 TestCase {
  id:test
  name:"WiliNetworkGate";when:windowShown
  property var calls:[]
  function init(){
   entry.restore();entry.networkBusy=false;entry.networkWaiting=false;entry.networkRevision=-1;entry.phones=[];calls=[];

  }
  function test_diagnostics_blocks_handoff(){entry.openApp();entry.openDiagnostics();entry.consumeNetwork({online:true,busy:false});compare(entry.phase,"network");verify(entry.diagOpen);entry.restore();verify(!entry.diagOpen);}
  function test_check_before_handoff(){entry.openApp();compare(entry.phase,"network");verify(screen.visible);verify(entry.networkOpen);compare(calls[0],"network/check");verify(calls.indexOf("prepare")<0);}
  function test_offline_keeps_sony(){entry.openApp();entry.consumeNetwork({online:false,busy:false,revision:1,operation:"check",phone:"11:22:33:44:55:66"});compare(entry.phase,"network");verify(entry.networkOpen);verify(screen.visible);}
  function test_online_enters_prepare(){entry.openApp();entry.consumeNetwork({online:true,busy:false});compare(entry.phase,"preparing");compare(calls[calls.length-1],"prepare");verify(!entry.networkOpen);}
  function test_scan_and_selection(){entry.openApp();entry.consumeNetwork({online:false,busy:false,revision:2,operation:"scan",scan:"AA:BB:CC:DD:EE:FF name=Redmi 9\nAA:BB:CC:DD:EE:FF name=Redmi 9"});compare(entry.phones.length,1);compare(entry.phones[0].name,"Redmi 9");entry.consumeNetwork({online:false,busy:false,revision:3,operation:"select"});compare(calls[calls.length-1],"network/connect");verify(entry.networkWaiting);}
  function test_scan_unnamed_and_late_name(){
   entry.openApp();entry.consumeNetwork({online:false,busy:false,revision:2,operation:"scan",scan:"11:22:33:44:55:66\ndevice=aa:bb:cc:dd:ee:ff\nAA:BB:CC:DD:EE:FF name=Redmi 9\nnoise=AA:BB:CC:DD:EE:FF\n"});
   compare(entry.phones.length,2);verify(entry.phones[0].name.indexOf("未命名设备")===0);compare(entry.phones[1].name,"Redmi 9");compare(entry.phones[1].address,"AA:BB:CC:DD:EE:FF");
  }
  function test_scan_result_not_replaced_by_auto_launch(){entry.openApp();entry.consumeNetwork({online:true,busy:false,revision:2,operation:"scan",scan:"AA:BB:CC:DD:EE:FF name=Redmi 9"});compare(entry.phase,"network");compare(entry.phones.length,1);verify(calls.indexOf("prepare")<0);}
  function test_saved_phone_without_inquiry(){entry.openApp();entry.consumeNetwork({online:false,busy:false,revision:2,operation:"scan",phone:"11:22:33:44:55:66",state:"connected",scan:"apply pid=1\nrestore pid=1\n"});compare(entry.phones.length,1);compare(entry.phones[0].address,"11:22:33:44:55:66");verify(entry.phones[0].name.indexOf("已保存手机")===0);verify(entry.networkText.indexOf("未发现新设备")===0);}
  function test_selection_during_poll_is_queued(){entry.openApp();entry.networkBusy=false;entry.pending=true;entry.networkCommand("select/11:22:33:44:55:66");compare(entry.queuedNetworkOp,"select/11:22:33:44:55:66");entry.pending=false;tryCompare(entry,"queuedNetworkOp","",300);compare(calls[calls.length-1],"network/select/11:22:33:44:55:66");}
  function test_cancel_clears_queued_selection(){entry.openApp();entry.networkBusy=false;entry.pending=true;entry.networkCommand("scan");entry.restore();compare(entry.queuedNetworkOp,"");entry.pending=false;wait(80);verify(calls.indexOf("network/scan")<0);}
  function test_connected_requires_https(){entry.openApp();entry.networkWaiting=true;entry.connectStarted=Date.now();entry.nextCheck=0;entry.consumeNetwork({online:false,busy:false,revision:2,operation:"connect",state:"connected"});compare(entry.phase,"network");compare(calls[calls.length-1],"network/check");}
  function test_offline_entry_while_checking(){entry.openApp();entry.networkBusy=true;entry.pending=true;var epoch=entry.requestEpoch;entry.enterOffline();compare(entry.phase,"cache");verify(screen.visible);verify(!entry.networkOpen);verify(entry.requestEpoch>epoch);compare(calls[calls.length-1],"cache");entry.consumeNetwork({online:true});compare(entry.phase,"cache");verify(calls.indexOf("prepare")<0);}
  function test_local_file_uses_offline_route(){entry.openApp();entry.enterOffline();entry.beginApp("prepare-local/3/0");compare(entry.phase,"preparing");compare(calls[calls.length-1],"prepare-local/3/0");}
  function test_timeout_and_cancel(){entry.openApp();entry.networkWaiting=true;entry.connectStarted=Date.now()-151000;entry.consumeNetwork({online:false,busy:false,revision:2,operation:"connect",state:"connecting"});verify(!entry.networkWaiting);verify(entry.networkText.indexOf("超时")>=0);entry.cancelNetwork();compare(entry.phase,"idle");verify(screen.visible);verify(!entry.networkOpen);}
 }
}
