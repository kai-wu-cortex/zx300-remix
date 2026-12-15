// SPDX-License-Identifier: MIT. Independent Sony-to-wiliwili handoff.
import QtQuick 2.3
Rectangle {
 id: entry; objectName:"ZX300SonyWiliEntry"
 property var rootItem
 property var swipe
 property var nativeApp
 property var homeItem:null
 property var libraryPager:null
 property var scrollingPager:null
 property int librarySlot:-1
 property string api:""
 property string phase:"idle"
 property string notice:""
 property bool busy:phase!=="idle"
 property bool diagOpen:false
 property bool diagVerbose:false
 property string diagMessage:""
 property bool pending:false
 property double lastReply:0
 property double started:0
 property bool savedVisible:true
 property bool networkOpen:false
 property bool networkWaiting:false
 property bool networkBusy:false
 property string networkText:""
 property var cachedVideos:[]
 property int cacheRevision:0
 property string cacheText:""
 property string phone:""
 property string queuedNetworkOp:""
 property var phones:[]
 property int networkRevision:-1
 property int requestEpoch:0
 property double connectStarted:0
 property double nextCheck:0
 x:libraryPager&&librarySlot>=0?libraryPager.width+librarySlot%libraryPager.columnCount*width:0
 y:libraryPager&&librarySlot>=0?Math.floor((librarySlot%libraryPager.iconCountPerPage)/libraryPager.columnCount)*height:0
 width:libraryPager?libraryPager.cellWidth:240;height:libraryPager?libraryPager.cellHeight:100;z:91;color:hit.pressed?"#202020":"transparent"
 visible:homeItem!==null && librarySlot>=0 && homeItem.visible && libraryPager && !libraryPager.iconAnimation && nativeApp && !nativeApp.visible
 function placeInLibrary(home){
  var queue=[home],grid=null,pager=null;
  for(var n=0;n<queue.length&&n<250;n++){
   var item=queue[n];if(item===entry)continue;
   if(typeof item.gridViewBinding==="function"&&item.contentItem)grid=item;
   if(item.objectName==="ZX300SonyHomeMotion")pager=item;
   var children=item.children||[];for(var j=0;j<children.length;j++)queue.push(children[j]);
  }
  librarySlot=-1;
  if(!grid||!home.icon_list||typeof home.icon_list.get!=="function")return false;
  var model=home.icon_list,count=typeof model.count==="function"?model.count():model.count;
  for(var i=0;i<count;i++){
   var row=model.get(i);
   if(!/sens.?me/i.test(String(row.file_name)+" "+String(row.icon_name)))continue;
   var slot=i+grid.columnCount;
   // Use only the empty cell below SensMe on page two. Never cover a stock
   // item after the user reorders the library or adds another native entry.
   if(Math.floor(i/grid.iconCountPerPage)!==1||Math.floor(slot/grid.iconCountPerPage)!==1||slot<count)return false;
   homeItem=home;libraryPager=grid;scrollingPager=pager||grid;
   parent=scrollingPager.contentItem;librarySlot=slot;return true;
  }
  return false;
 }
 function refresh(){try{var c=swipe.children[0].children[0].children;for(var i=0;i<c.length;i++){var p=c[i].item;if(p&&typeof p.daIconClicked==="function"&&p.icon_list!==undefined){homeItem=p;placeInLibrary(p);return;}}}catch(e){}homeItem=null;librarySlot=-1;}
 function restore(){queuedNetworkOp="";diagOpen=false;requestEpoch++;handoff.stop();networkOpen=false;networkWaiting=false;if(rootItem)rootItem.visible=savedVisible;phase="idle";pending=false;}
 function request(method,path,done){
  var epoch=requestEpoch;var xhr=new XMLHttpRequest();xhr.open(method,api+path);xhr.onreadystatechange=function(){if(xhr.readyState!==4||epoch!==requestEpoch)return;pending=false;var data=null;try{data=JSON.parse(xhr.responseText);}catch(e){}if(xhr.status>=200&&xhr.status<300){lastReply=Date.now();done(data);}else done(null);};pending=true;xhr.send();
 }
 function openDiagnostics(){diagOpen=true;request("GET","diagnostics",function(s){if(s)diagVerbose=!!s.verbose;});}
 function openApp(){
  if(busy||!api||!nativeApp||nativeApp.visible||nativeApp.opening)return;
  savedVisible=rootItem.visible;notice="";phase="network";networkOpen=true;phones=[];networkRevision=-1;networkWaiting=false;
  networkText="正在检查哔哩哔哩网络…";lastReply=Date.now();networkCommand("check");
 }
 function beginApp(route){
  networkOpen=false;networkWaiting=false;phase="preparing";lastReply=Date.now();
  request("POST",route||"prepare",function(s){if(!s||!s.prepared){notice=route?"缓存已变化或音频正在使用，请返回重试":"请先暂停播放，再打开 wiliwili";phase="idle";return;}
   savedVisible=rootItem.visible;rootItem.visible=false;phase="starting";started=Date.now();handoff.start();});
 }
 function networkCommand(op){
  if(op!=="check"&&nativeApp&&nativeApp.sonyAudioReserved){networkWaiting=false;networkText="蓝牙耳机模式已保留控制器。请在网易云设置 → 音频输出切回有线模式后联网，或离线进入。";return;}
  if(networkBusy)return;
  if(pending){queuedNetworkOp=op;return;}
  networkBusy=true;networkText=op==="check"?"正在检查网络…":op==="scan"?"正在扫描手机，约需 30 秒；完成后恢复原连接…":"正在连接蓝牙网络…";
  if(op==="connect"){networkWaiting=true;connectStarted=Date.now();phones=[];}
  request("POST","network/"+op,function(s){networkBusy=false;if(!s){networkWaiting=false;networkText="操作未完成，请稍后重试";return;}consumeNetwork(s);});
 }
 function consumeNetwork(s){
  if(phase!=="network")return;
  phone=s.phone||"";networkBusy=!!s.busy;
  if(s.online && s.operation!=="scan"){if(!diagOpen)beginApp();return;}
  if(s.busy)return;
  if(s.revision!==networkRevision){
   networkRevision=s.revision;
   if(s.message){networkText=s.message;if(s.operation!=="check")networkWaiting=false;}
   else if(s.operation==="select"){networkCommand("connect");return;}
   else if(s.operation==="scan"){
    var found=[],seen={},lines=(s.scan||"").split("\n");
    for(var i=0;i<lines.length;i++){
     var m=lines[i].match(/^(?:device=)?((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2})(?:\s+name=(.*))?\s*$/);
     if(!m)continue;var address=m[1].toUpperCase(),name=(m[2]||"").replace(/^\s+|\s+$/g,"");
     if(seen[address]!==undefined){if(name)found[seen[address]].name=name;continue;}
     seen[address]=found.length;found.push({address:address,name:name||("未命名设备 · "+address.slice(-5))});
    }
    var discovered=found.length,saved=(s.phone||"").toUpperCase();
    if(/^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$/.test(saved)&&seen[saved]===undefined)
     found.push({address:saved,name:s.state==="connected"?"已保存手机 · 已连接":"已保存手机 · 点击重连"});
    phones=found;networkText=discovered?"选择手机，并在手机上确认配对":found.length?"未发现新设备，可连接已保存手机":"没有找到手机，请保持手机蓝牙设置页亮屏";
   }else if(s.operation==="check"&&!networkWaiting)networkText="尚未联网，请先连接手机的蓝牙网络共享";
  }
  if(networkWaiting){
   if(Date.now()-connectStarted>150000){networkWaiting=false;networkText="连接超时，请检查手机网络共享后重试";return;}
   if(s.state==="connected"&&Date.now()>nextCheck){nextCheck=Date.now()+5000;networkCommand("check");}
   else if(s.state!=="connected")networkText="正在连接手机，请确认蓝牙配对并开启网络共享…";
  }
 }
 function enterOffline(){
  if(phase!=="network")return;
  queuedNetworkOp="";requestEpoch++;pending=false;networkBusy=false;networkWaiting=false;networkOpen=false;phase="cache";
  cachedVideos=[];cacheText="正在读取本地视频…";
  request("GET","cache",function(s){if(!s){cacheText="读取失败，请返回后重试";return;}
   cacheRevision=s.revision;cachedVideos=s.items||[];cacheText=cachedVideos.length?"点击视频即可离线播放":"还没有已保存的视频";});
 }
 function cancelNetwork(){restore();}
 function closeApp(){if(!busy)return;if(phase==="network"||phase==="cache"){cancelNetwork();return;}phase="stopping";request("POST","close",function(s){});}
 function uninstall(){if(busy)closeApp();if(rootItem)rootItem.visible=savedVisible;}
 Timer {interval:50;repeat:true;running:entry.phase==="network"&&entry.queuedNetworkOp!=="";onTriggered:{
  if(entry.pending||entry.networkBusy)return;
  var op=entry.queuedNetworkOp;entry.queuedNetworkOp="";entry.networkCommand(op);
 }}
 Timer {id:handoff;interval:600;onTriggered:request("POST","start",function(s){if(!s||!s.running){notice="播放器未能启动";restore();}else phase="running";})}
 Timer {interval:250;repeat:true;running:entry.busy;onTriggered:{
  if(entry.phase==="network"||entry.phase==="cache")return;
  if(Date.now()-entry.lastReply>8500){entry.notice="播放器连接中断，已恢复 Sony";entry.restore();return;}
  if(entry.pending||entry.phase==="preparing"||entry.phase==="starting")return;
  entry.request("GET","status",function(s){if(!s)return;if(!s.running){if(s.exitCode)entry.notice="播放器已退出 ("+s.exitCode+")";entry.restore();}else if(!s.ready&&Date.now()-entry.started>20000)entry.closeApp();});
 }}
 Timer {interval:500;repeat:true;running:entry.phase==="network";onTriggered:{
  if(entry.pending)return;
  entry.request("GET","network",function(s){if(s)entry.consumeNetwork(s);else{entry.networkBusy=false;entry.networkText="网络服务暂时无法连接，请取消后重试";}});
 }}
 Rectangle {
  parent:entry.rootItem;anchors.fill:parent;z:100000;visible:entry.networkOpen;color:"#bb000000"
  MouseArea {anchors.fill:parent}
  Rectangle {x:20;y:Math.max(20,(parent.height-height)/2);width:parent.width-40;height:640;color:"#171717";radius:12;border.color:"#555555"
   Text {x:24;y:24;width:280;text:"连接网络 · wiliwili";color:"white";font.pixelSize:25}
   Rectangle {x:parent.width-114;y:14;width:90;height:52;radius:8;color:"#333333";Text{anchors.centerIn:parent;text:"日志";color:"white";font.pixelSize:20}MouseArea{anchors.fill:parent;enabled:!entry.pending;onClicked:entry.openDiagnostics()}}
   Text {x:24;y:78;width:parent.width-48;height:90;text:entry.networkText;color:"#dddddd";font.pixelSize:23;wrapMode:Text.Wrap}
   Text {x:24;y:164;width:parent.width-48;height:72;text:"iPhone 开启个人热点；安卓开启蓝牙共享。保持手机蓝牙设置页亮屏并确认配对。";color:"#aaaaaa";font.pixelSize:20;wrapMode:Text.Wrap}
   ListView {x:24;y:242;width:parent.width-48;height:104;clip:true;model:entry.phones
    delegate:Rectangle {width:parent.width;height:72;color:pick.pressed?"#414141":"#252525";border.color:"#444444"
     Text {anchors.fill:parent;anchors.margins:14;text:modelData.name;elide:Text.ElideRight;color:"white";font.pixelSize:23;verticalAlignment:Text.AlignVCenter}
     MouseArea {id:pick;anchors.fill:parent;enabled:!entry.networkBusy&&!entry.networkWaiting;onClicked:entry.networkCommand("select/"+modelData.address)}
    }
   }
   Row {x:24;y:358;spacing:12
    Repeater {model:["连接已保存手机","扫描手机"]
     Rectangle {width:190;height:72;radius:8;color:netHit.pressed?"#555555":"#333333";opacity:netHit.enabled?1:0.45
      Text {anchors.centerIn:parent;text:modelData;color:"white";font.pixelSize:21}
      MouseArea {id:netHit;anchors.fill:parent;enabled:!entry.networkBusy&&!entry.networkWaiting&&(index===1||entry.phone!=="");onClicked:entry.networkCommand(index===0?"connect":"scan")}
     }
    }
   }
   Rectangle {x:24;y:442;width:parent.width-48;height:60;radius:8;color:retry.pressed?"#414141":"#292929"
    Text {anchors.centerIn:parent;text:"重新检测网络";color:"white";font.pixelSize:23}
    MouseArea {id:retry;anchors.fill:parent;enabled:!entry.networkBusy&&!entry.networkWaiting;onClicked:entry.networkCommand("check")}
   }
   Rectangle {x:24;y:514;width:parent.width-48;height:60;radius:8;color:offlineHit.pressed?"#555555":"#383838"
    Text {anchors.centerIn:parent;text:"离线进入 · 已缓存视频";color:"white";font.pixelSize:23}
    MouseArea {id:offlineHit;objectName:"offlineEnter";anchors.fill:parent;onClicked:entry.enterOffline()}
   }
   Text {x:24;y:580;width:parent.width-48;height:52;text:"取消";color:"#cccccc";font.pixelSize:24;horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
    MouseArea {anchors.fill:parent;onClicked:entry.cancelNetwork()}
   }
  }
 }
 Rectangle {
  parent:entry.rootItem;anchors.fill:parent;z:100001;visible:entry.phase==="cache";color:"#111111"
  MouseArea {anchors.fill:parent}
  Text {x:24;y:35;text:"已缓存视频";color:"white";font.pixelSize:30}
  Text {x:24;y:90;width:parent.width-48;text:entry.cacheText;color:"#cccccc";font.pixelSize:21;wrapMode:Text.Wrap}
  Text {x:24;y:140;width:parent.width-48;height:80;text:"播放缓存仅含已保存的片段。也可读取 VIDEO 文件夹里的本地视频。";color:"#aaaaaa";font.pixelSize:20;wrapMode:Text.Wrap}
  ListView {x:16;y:230;width:parent.width-32;height:parent.height-320;clip:true;model:entry.cachedVideos
   delegate:Rectangle {width:parent.width;height:100;color:cachedHit.pressed?"#363636":"#1c1c1c";border.color:"#333333"
    Text {x:18;y:13;width:parent.width-36;text:modelData.title;elide:Text.ElideRight;color:"white";font.pixelSize:23}
    Text {x:18;y:55;text:(modelData.fragment?"已保存片段":"本地视频")+" · "+(modelData.bytes/1048576).toFixed(1)+" MB";color:"#aaaaaa";font.pixelSize:19}
    MouseArea {id:cachedHit;anchors.fill:parent;enabled:!entry.pending;onClicked:entry.beginApp("prepare-local/"+entry.cacheRevision+"/"+modelData.id)}
   }
  }
  Rectangle {x:24;y:parent.height-76;width:parent.width-48;height:60;radius:8;color:cacheBack.pressed?"#444444":"#292929"
   Text {anchors.centerIn:parent;text:"返回 Sony";color:"white";font.pixelSize:23}
   MouseArea {id:cacheBack;anchors.fill:parent;onClicked:entry.restore()}
  }
 }
 Rectangle {
  parent:entry.rootItem;anchors.fill:parent;z:100010;visible:entry.diagOpen;color:"#111111"
  MouseArea{anchors.fill:parent}
  Text{x:24;y:34;text:"诊断日志";font.pixelSize:30;color:"white"}
  Text{x:24;y:100;width:432;text:"记录触控、界面命中、电源事件及应用退出。崩溃记录在重启后保留。不会记录账号密码、Cookie 或播放链接。";wrapMode:Text.Wrap;font.pixelSize:23;color:"#cccccc"}
  Rectangle{x:24;y:270;width:432;height:72;radius:8;color:"#333333"
   Text{anchors.centerIn:parent;text:"Verbose 详细日志："+(entry.diagVerbose?"开":"关");font.pixelSize:23;color:"white"}
   MouseArea{anchors.fill:parent;enabled:!entry.pending;onClicked:entry.request("POST",entry.diagVerbose?"diagnostics/off":"diagnostics/on",function(s){if(s)entry.diagVerbose=!!s.verbose;})}
  }
  Rectangle{x:24;y:365;width:432;height:64;radius:8;color:"#333333";Text{anchors.centerIn:parent;text:"导出日志到播放器存储";font.pixelSize:22;color:"white"}MouseArea{anchors.fill:parent;enabled:!entry.pending;onClicked:entry.request("POST","diagnostics/export",function(s){entry.diagMessage=s?"已导出至 WILIWILI_LOGS 文件夹":"导出失败，请检查剩余空间";})}}
  Text{x:24;y:450;width:432;text:entry.diagMessage;font.pixelSize:20;color:"#dddddd";wrapMode:Text.Wrap}
  Text{x:24;y:530;width:432;text:"详细日志用于复现问题，测试结束后可关闭。基本启动与异常记录始终保留，日志自动轮换限制大小。";wrapMode:Text.Wrap;font.pixelSize:21;color:"#aaaaaa"}
  Rectangle{x:24;y:parent.height-80;width:432;height:60;radius:8;color:"#333333";Text{anchors.centerIn:parent;text:"返回";font.pixelSize:23;color:"white"}MouseArea{anchors.fill:parent;onClicked:entry.diagOpen=false}}
 }
 Timer {interval:1500;repeat:true;running:!homeItem||(homeItem.visible&&nativeApp&&!nativeApp.visible);onTriggered:refresh()}
 Item {x:12;y:(entry.height-height)/2;width:64;height:64
  Image {id:ring;x:-26;y:-12;width:115;height:88;source:entry.homeItem?entry.homeItem.function_icon_info["dac_icon_normal"]:"";smooth:false}
  Rectangle {anchors.fill:parent;radius:32;color:"transparent";border.color:"#aaaaaa";border.width:1;visible:ring.status!==Image.Ready;antialiasing:true}
  Rectangle {x:4;y:4;width:56;height:56;radius:28;color:"black";antialiasing:true}
  Canvas {anchors.centerIn:parent;width:36;height:36;onVisibleChanged:if(visible)requestPaint();onPaint:{if(!visible||!available||!entry.homeItem||!entry.scrollingPager||entry.parent!==entry.scrollingPager.contentItem)return;
   var c=getContext("2d");if(!c)return;c.reset();c.strokeStyle="#cccccc";c.fillStyle="#cccccc";c.lineWidth=2;c.lineJoin="round";c.strokeRect(3,7,30,22);c.beginPath();c.moveTo(15,12);c.lineTo(24,18);c.lineTo(15,24);c.closePath();c.fill();}}
 }
 Text {x:84;width:entry.width-96;anchors.verticalCenter:parent.verticalCenter;text:"wiliwili";color:"#eeeeee";font.pixelSize:24}
 MouseArea {id:hit;objectName:"SonyWiliLibraryHit";anchors.fill:parent;enabled:!entry.busy;onClicked:entry.openApp()}
 Rectangle {parent:entry.rootItem;visible:entry.notice!==""&&entry.homeItem&&entry.homeItem.visible;x:10;y:108;width:460;height:64;color:"#282c33";z:200
  Text {anchors.fill:parent;anchors.margins:10;text:entry.notice;wrapMode:Text.Wrap;color:"white";font.pixelSize:20}
  MouseArea {anchors.fill:parent;onClicked:entry.notice=""}
 }
}
