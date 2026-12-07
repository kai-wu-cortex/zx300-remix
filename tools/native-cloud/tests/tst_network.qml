import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true;function action(command,arg,extra){test.calls.push(command);pending=true;}function poll(){} }
 TestCase {
  id:test;name:"SharedPhoneNetwork";when:windowShown
  property var calls:[]
  function state(network,busy){return {active:true,network:network,busy:busy,revision:1,lyricRevision:0,player:{volume:31},queue:[]};}
  function init(){calls=[];app.visible=true;app.pending=false;app.accountAfterConnect=false;app.networkReturnPending=false;app.cacheFetchPending=false;app.history=[];app.page="home";app.seen=-1;app.sessionData=state("disconnected",false);}
  function test_other_app_connection_refreshes_account_once(){app.consume(state("connected",false));compare(calls.length,1);compare(calls[0],"account");app.pending=false;app.consume(state("connected",false));compare(calls.length,1);}
  function test_selection_returns_to_connection_page(){app.page="connection";app.pageTitle="蓝牙联网";app.go("network","选择手机");app.networkReturnPending=true;app.consume(state("connected",false));compare(app.page,"connection");verify(!app.networkReturnPending);compare(calls[0],"account");}
  function test_scan_does_not_force_navigation(){app.page="network";app.consume(state("connected",false));compare(app.page,"network");}
  function test_busy_job_defers_refresh(){app.consume(state("connected",true));compare(calls.length,0);verify(app.accountAfterConnect);app.consume(state("connected",false));compare(calls.length,1);}
  function test_pairing_is_not_online(){app.consume(state("connecting",false));compare(calls.length,0);}
  function test_login_is_not_interrupted(){app.page="login";app.accountAfterConnect=true;app.consume(state("connected",false));compare(calls.length,0);compare(app.page,"login");}
 }
}
