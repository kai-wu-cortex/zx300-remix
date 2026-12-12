import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true
  function action(cmd,arg,extra){test.command=cmd;}
  function poll(){}
  function request(method,path,data,done){
   if(path.indexOf("project-qr/")===0){test.route=path;done(200,new Array(442).join("0"));}
  }
 }
 TestCase {
  id:test;name:"SettingsAndHotspot";when:windowShown
  property string command:""
  property string route:""
  function test_about_opens_offline_and_shares_public_links(){
   app.page="settings";app.pageTitle="设置";wait(20);
   var menu=findChild(app,"CloudSettingsScroll");
   menu.contentY=Math.max(0,menu.contentHeight-menu.height);wait(30);
   var link=findChild(app,"CloudSetting_about");verify(link!==null);
   mouseClick(link,100,26);tryCompare(app,"page","about");
   compare(app.pageTitle,"关于作者");compare(command,"");
   verify(app.aboutProjects.length>=10);
   for(var i=0;i<app.aboutProjects.length;i++){
    var p=app.aboutProjects[i];verify(/^[a-zA-Z0-9_.-]+\/[a-zA-Z0-9_.-]+$/.test(p.repo));
    verify(p.name.length>0 && p.role.length>0);
   }
   mouseClick(findChild(app,"CloudAboutRepo"),104,30);
   compare(route,"project-qr/kai-wu-cortex/zx300-remix");
   compare(app.page,"project-code");compare(app.projectBits.length,441);
   app.back();compare(app.page,"about");app.back();compare(app.page,"settings");
   menu.contentY=0;
  }
  function state(network,name,phone){return {active:true,busy:false,audioOutput:"wired",network:network,phoneName:name,phone:phone,player:{volume:24},queue:[]};}
  function init(){app.visible=true;app.page="connection";app.history=[];app.pending=false;app.outputMenu=false;app.outputToast="";app.notice="";app.sessionData=state("connected","Test phone","00:11:22:33:44:55");command="";wait(50);}
  function test_current_name_and_saved_name_have_distinct_status(){
   compare(findChild(app,"CloudHotspotName").text,"Test phone");verify(findChild(app,"CloudHotspotState").text.indexOf("已连接")===0);
   app.sessionData=state("disconnected","Test phone","00:11:22:33:44:55");compare(findChild(app,"CloudHotspotState").text,"未连接");compare(findChild(app,"CloudHotspotName").text,"Test phone");
  }
  function test_name_is_plain_text_and_bounded(){app.sessionData=state("connected","<b>A very long phone name that must not cover controls</b>","peer");var label=findChild(app,"CloudHotspotName");compare(label.textFormat,Text.PlainText);compare(label.elide,Text.ElideRight);verify(label.width<432);}
  function test_no_saved_peer_cannot_connect(){app.sessionData=state("disconnected","","");verify(!findChild(app,"CloudNetwork_connect").enabled);compare(findChild(app,"CloudHotspotName").text,"尚未选择手机");app.networkAction("connect");compare(command,"");}
  function test_busy_network_rejects_duplicate_action(){app.pending=true;verify(!findChild(app,"CloudNetwork_disconnect").enabled);app.networkAction("disconnect");compare(command,"");}
  function test_connected_scan_preserves_network(){mouseClick(findChild(app,"CloudNetwork_scan"),100,30);compare(command,"");compare(app.page,"connection");verify(app.outputToast.indexOf("断开")>=0);}
  function test_disconnected_scan_opens_phone_selection(){app.sessionData=state("disconnected","Test phone","peer");mouseClick(findChild(app,"CloudNetwork_scan"),100,30);compare(command,"scan");compare(app.page,"network");}
  function test_sony_audio_redirects_without_claiming_connection(){app.sessionData={audioOutput:"sony-bluetooth",network:"disconnected",phone:"peer",player:{},queue:[]};app.networkAction("connect");compare(app.page,"audio-output");compare(command,"");}
  function test_settings_link_shows_hotspot_and_opens_page(){app.page="settings";wait(20);verify(findChild(app,"CloudSettingDetail_connection").text.indexOf("Test phone")>=0);mouseClick(findChild(app,"CloudSetting_connection"),100,25);compare(app.page,"connection");}
  function test_menu_is_translucent_and_actions_fit(){var card=findChild(app,"CloudHotspotCard");verify(card.color.a>0&&card.color.a<0.3);var page=findChild(app,"CloudConnectionPage"),action=findChild(app,"CloudNetwork_disconnect");var point=action.mapToItem(page,0,action.height);verify(point.y<=page.height);}
 }
}
