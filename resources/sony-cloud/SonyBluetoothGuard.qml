// SPDX-License-Identifier: MIT
import QtQuick 2.3
Item {
 id: guard; objectName:"ZX300SonyBluetoothGuard"
 property var rootItem
 property var nativeApp
 property var page:null
 property bool owned:false
 property bool busy:false
 property bool polling:false
 property string message:""
 property int lastRevision:-1
 property int handoffRevision:-1
 property bool offSent:false
 property bool navigating:false
 function uninstall(){panel.visible=false;panel.parent=guard;}
 function find(o,d){if(!o||d>12)return null;if(o.objectName==="BluetoothConnect")return o;var c=o.children||[];for(var i=0;i<c.length;i++){var p=find(c[i],d+1);if(p)return p;}return null;}
 function settings(o,d){if(!o||d>12)return null;if(o.objectName==="SettingTop")return o;var c=o.children||[];for(var i=0;i<c.length;i++){var p=settings(c[i],d+1);if(p)return p;}return null;}
 function prepareOff(requested){
  if(!requested){offSent=false;navigating=false;return;}
  if(!page||!page.visible||typeof page.modelList==="undefined"){
   if(!navigating){var top=settings(rootItem,0);if(top){top.goToBluetoothSetting();navigating=true;}}return;
  }
  if(page.bluetoothStatus&&!offSent){offSent=true;page.bluetoothStatusToggled();}
 }
 function consumeStatus(s){
  owned=s.panOwned===true;nativeApp.sonyAudioReserved=s.audioOutput==="sony-bluetooth";busy=s.busy===true;
  lastRevision=s.revision;
  // The cloud status also holds scan, account and playback receipts. This
  // panel only owns the response to its own request to hand RF back to Sony.
  if(!owned){message="";handoffRevision=-1;}
  else if(handoffRevision>=0&&!busy&&lastRevision!==handoffRevision){
   message=s.kind==="audio-output"?(s.message||""):"";handoffRevision=-1;
  }
  prepareOff(s.sonyPowerOffRequested===true);
 }
 function refresh(){
  if(!nativeApp||!nativeApp.api||polling)return;
  if(!page)page=find(rootItem,0);
  polling=true;nativeApp.request("GET","status",null,function(code,text){polling=false;if(code===200)consumeStatus(JSON.parse(text));});
 }
 Timer {interval:750;running:true;repeat:true;triggeredOnStart:true;onTriggered:guard.refresh()}
 Rectangle {
  id:panel;objectName:"SonyBluetoothOwnershipPanel";parent:guard.page;visible:guard.page!==null&&guard.owned;z:200;x:0;y:88;width:480;height:parent?parent.height-88:0;color:"#111111"
  MouseArea {anchors.fill:parent}
  Column {x:28;y:40;width:424;spacing:28
   Text {width:424;text:"蓝牙网络正在使用控制器";font.family:guard.nativeApp?guard.nativeApp.uiFont:"sans-serif";font.pixelSize:28;color:"white";wrapMode:Text.Wrap}
   Text {width:424;text:"连接耳机前，请先停止手机蓝牙联网。释放控制器后，这里的 Sony 配对与开关会恢复可用。";font.family:guard.nativeApp?guard.nativeApp.uiFont:"sans-serif";font.pixelSize:23;color:"#bbbbbb";wrapMode:Text.Wrap}
   Rectangle {width:424;height:84;radius:10;color:hit.pressed?"#444444":"#292929";opacity:hit.enabled?1:0.5
    Text {anchors.centerIn:parent;text:guard.busy?"正在交还控制器…":"断开热点，使用蓝牙音频";font.family:guard.nativeApp?guard.nativeApp.uiFont:"sans-serif";font.pixelSize:23;color:"white"}
    MouseArea {id:hit;anchors.fill:parent;enabled:!guard.busy;onClicked:{guard.busy=true;guard.message="";guard.handoffRevision=guard.lastRevision;guard.nativeApp.request("POST","action",{command:"audio-output",arg:"bluetooth"},function(code){if(code!==202){guard.busy=false;guard.handoffRevision=-1;guard.message="切换未完成，请稍后重试";}guard.refresh();});}}
   }
   Text {width:424;text:guard.message;color:"#cccccc";font.pixelSize:21;font.family:guard.nativeApp?guard.nativeApp.uiFont:"sans-serif";wrapMode:Text.Wrap}
  }
 }
}
