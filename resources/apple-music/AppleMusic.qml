// SPDX-License-Identifier: MIT
import QtQuick 2.3

Rectangle {
 id: music
 objectName: "ZX300AppleMusic"
 width: 480; height: 800
 color: "#101012"
 signal dismissed()
 property string api: ""
 property var pinyin: ({})
 property var pinyinPhrases: ({})
 property string uiFont: "Noto Sans CJK SC"
 readonly property color accent: "#ff4964"
 readonly property color muted: "#aeacb5"
 readonly property var stores: ["cn","us","hk","jp","tw","gb"]
 readonly property var regions: ["中国大陆","美国","中国香港","日本","中国台湾","英国"]
 property int region: 0
 property string page: "list"
 property string runtimeBack: "list"
 property string query: ""
 property string status: "loading"
 property var songs: []
 property var selected: null
 property string task: ""
 property string codeBits: ""
 property bool qrError: false
 property bool pageExpired: false
 property bool ready: false
 property int generation: 0
 property var xhr: null
 readonly property bool loading: status==="loading"
 property bool open: false

 // Only the on-device service receives requests. No credentials or remote
 // artwork URLs are supplied to Qt's network stack.
 function abortIO(io){
  io.generation++;
  var old=io.xhr; io.xhr=null;
  if(old){old.onreadystatechange=function(){};old.abort();}
 }
 function stopIO(){
  deadline.stop(); poll.stop();
  abortIO(music);
 }
 function request(method,path,body,done){
  // Local diagnostics must not steal a pending chart, search or QR reply.
  var io=path==="runtime"?runtimePanel:music;
  var r=new XMLHttpRequest(), epoch=io.generation;
  io.xhr=r;
  try{
   r.open(method,api+"apple/"+path);
   r.onreadystatechange=function(){
    if(r.readyState!==4||epoch!==io.generation||io.xhr!==r)return;
    io.xhr=null;
    done(r.status,r.responseText);
   };
   if(body!==null)r.setRequestHeader("Content-Type","application/json");
   r.send(body===null?"":JSON.stringify(body));
  }catch(e){if(io.xhr===r){io.xhr=null;done(0,"");}}
 }
 function parseReply(text){
  try{return JSON.parse(text)||{};}catch(e){return {};}
 }
 function fail(reason){
  stopIO(); status=reason||"invalid_response";
 }
 function fetch(){
  stopIO();
  if(!api||!ready||!open)return;
  selected=null; task=""; status="loading"; songs=[];
  list.positionViewAtBeginning();
  deadline.restart();
  var epoch=generation;
  request("POST","request",{kind:query?"search":"charts",store:stores[region],term:query},function(code,text){
   if(epoch!==generation)return;
   var reply=parseReply(text);
   if(code!==202){fail(code===409?"busy":"http_error");return;}
   if(!/^[1-9]\d{0,9}$/.test(String(reply.id))){fail("invalid_response");return;}
   task=String(reply.id);poll.restart();
  });
 }
 function check(){
  var epoch=generation;
  request("GET","status/"+task,null,function(code,text){
   if(epoch!==generation)return;
   if(code!==200){fail(code===409?"busy":"http_error");return;}
   var r=parseReply(text);
   if(r.status==="loading"){poll.restart();return;}
   if(r.status!=="ok"){fail(r.status);return;}
   if(!Array.isArray(r.items)){fail("invalid_response");return;}
   var rows=[];
   for(var i=0;i<Math.min(r.items.length,20);i++){
    var s=r.items[i];
    if(s&&typeof s.id==="string"&&/^[0-9]{1,18}$/.test(s.id)&&typeof s.name==="string"&&s.name)rows.push(s);
   }
   if(r.items.length&&!rows.length){fail("invalid_response");return;}
   deadline.stop(); songs=rows; status="ok";
  });
 }
 function showSong(song){
  if(loading||page!=="list"||!song)return;
  selected=song; page="detail"; loadCode();
 }
 function loadCode(){
  stopIO(); codeBits=""; qrError=false;pageExpired=false;
  if(!selected||!selected.url)return;
  var epoch=generation; deadline.restart();
  request("GET","qr/"+task+"/"+selected.id,null,function(code,text){
   if(epoch!==generation)return;
   deadline.stop();
   if(code===404){pageExpired=true;qrError=true;return;}
   var n=Math.sqrt(text.length);
   if(code!==200||n<21||n>57||n%4!==1||/[^01]/.test(text)){qrError=true;return;}
   codeBits=text;qr.requestPaint();
  });
 }
 function chooseRegion(i){
  page="list";
  if(i===region)return;
  region=i;fetch();
 }
 function back(){
  if(page==="runtime"){page=runtimeBack;return;}
  if(page==="list"){
   open=false;stopIO();dismissed();return;
  }
  if(page==="detail"){stopIO();selected=null;codeBits="";}
  page="list";
 }
 function errorLabel(){
  switch(status){
  case "loading": return query?"正在搜索…":"正在获取排行榜…";
  case "ok": return query?"没有找到相关歌曲":"这里暂时没有榜单";
  case "developer_token_required": return "尚未配置曲库凭证";
  case "developer_token_rejected": return "曲库凭证失效";
  case "access_denied": return "当前曲库不可用";
  case "rate_limited": return "请求过于频繁";
  case "invalid_query": return "请修改搜索内容";
  case "busy": return "曲库服务正忙";
  case "offline": return "尚未联网";
  case "clock_required": return "请先同步播放器时间";
  case "timeout": return "请求超时";
  default:return "暂时无法获取歌曲";
  }
 }
 function hint(){
  if(loading)return "";
  if(status==="ok")return query?"试试其他歌名或歌手":"可以切换地区再试";
  if(status==="access_denied")return "试试切换地区或检查 MusicKit 配置";
  if(status==="developer_token_required"||status==="developer_token_rejected")
   return "请在电脑上为播放器配置开发者令牌";
  if(status==="offline"||status==="network_error")return "连接手机蓝牙热点后重试";
  if(status==="clock_required")return "请检查日期和时间";
  return "请稍后重试";
 }
 function lengthLabel(ms){
  if(!(ms>0&&ms<=86400000))return "";
  var t=Math.floor(ms/1000);
  return Math.floor(t/60)+":"+(t%60<10?"0":"")+(t%60);
 }
 onApiChanged: if(ready&&open){if(page==="runtime")page="list";fetch();}
 Component.onCompleted: {ready=true;open=true;if(api)fetch();}
 Component.onDestruction: {stopIO();cancelCover();abortIO(runtimePanel);}
 Timer {id:poll;interval:600;onTriggered:music.check()}
 Timer {id:deadline;interval:25000;onTriggered:{
  if(music.page==="detail"||(music.page==="runtime"&&music.runtimeBack==="detail")){
   music.stopIO();music.qrError=true;
  }else music.fail("timeout");
 }}

 MouseArea {anchors.fill:parent;onWheel:wheel.accepted=true}
 // The launcher runs one artwork job at a time. Poll only the front of
 // the visible queue, so neither stale delegates nor initial 202 replies
 // launch image decoders. Covers lose their source when they leave view.
 readonly property int rowHeight:94
 readonly property var viewport: {
  if(!open||!task||status!=="ok")return [];
  if(page==="detail")return selected&&selected.artwork?[task+"/"+selected.id]:[];
  if(page!=="list"||!list)return [];
  var top=list.contentY-list.originY,keys=[];
  var last=Math.min(songs.length,Math.ceil((top+list.height)/rowHeight));
  for(var i=Math.max(0,Math.floor(top/rowHeight));i<last;i++)
   if(songs[i].artwork)keys.push(task+"/"+songs[i].id);
  return keys;
 }
 property var readyCovers:[]
 property var skippedCovers:[]
 property var coverRequest:null
 property string loadingCover:""
 property int coverRetries:0
 property int coverEpoch:0
 Timer {id:coverDelay;onTriggered:music.probeNext()}
 Timer {id:coverDeadline;interval:4700;onTriggered:{
  var key=music.loadingCover;
  music.cancelCover();music.skippedCovers=music.skippedCovers.concat([key]);music.scheduleCover(200);
 }}
 function cancelCover(){
  coverEpoch++;coverDeadline.stop();coverDelay.stop();
  var old=coverRequest;coverRequest=null;loadingCover="";coverRetries=0;
  if(old){old.onreadystatechange=function(){};old.abort();}
 }
 function scheduleCover(ms){
  if(!open||!viewport.length||coverRequest||coverDelay.running)return;
  coverDelay.interval=ms;coverDelay.restart();
 }
 onViewportChanged:{
  if(!ready)return;
  if(viewport.indexOf(loadingCover)<0)cancelCover();
  readyCovers=readyCovers.filter(function(k){return music.viewport.indexOf(k)>=0;});
  skippedCovers=skippedCovers.filter(function(k){return music.viewport.indexOf(k)>=0;});
  scheduleCover(180);
 }
 function probe(path,done){
  var r=new XMLHttpRequest();coverRequest=r;
  try{
   r.open("GET",api+"apple/art-ready/"+path);
   r.onreadystatechange=function(){
    if(r.readyState===4&&coverRequest===r)done(r.status,r.responseText);
   };
   r.send();
  }catch(e){if(coverRequest===r)done(0,"");}
 }
 function probeNext(){
  if(!open||coverRequest||!viewport.length)return;
  for(var i=0;!loadingCover&&i<viewport.length;i++){
   var candidate=viewport[i];
   if(readyCovers.indexOf(candidate)<0&&skippedCovers.indexOf(candidate)<0)loadingCover=candidate;
  }
  if(!loadingCover)return;
  var key=loadingCover,epoch=++coverEpoch;
  coverDeadline.restart();
  probe(key+(coverRetries?"?r="+coverRetries:""),function(code,text){
   if(epoch!==coverEpoch||loadingCover!==key)return;
   coverRequest=null;coverDeadline.stop();
   if(code===202&&coverRetries<7){
    scheduleCover([400,600,900,1400,2200,2900,3800][coverRetries++]);return;
   }
   if(code===200&&text==="ready")readyCovers=readyCovers.concat([key]);
   else skippedCovers=skippedCovers.concat([key]);
   loadingCover="";coverRetries=0;scheduleCover(180);
  });
 }
 Component {
  id:note
  Item {
   property color ink:parent.ink
   Rectangle {x:parent.width*0.24;y:parent.height*0.12;width:parent.width*0.66;height:parent.height*0.15;rotation:-11;radius:height/4;color:parent.ink;antialiasing:true}
   Repeater {model:2
    Item {width:parent.width;height:parent.height;x:index?width*0.56:0;y:index?-height*0.11:0
     Rectangle {x:parent.width*0.25;y:parent.height*0.2;width:parent.width*0.09;height:parent.height*0.65;color:parent.parent.ink}
     Rectangle {x:0;y:parent.height*0.71;width:parent.width*0.34;height:parent.height*0.26;radius:height/2;rotation:-14;color:parent.parent.ink;antialiasing:true}
    }
   }
  }
 }
 Component {
  id:cover
  Rectangle {
   id:tile;anchors.fill:parent;radius:width/8
   property var song:parent?parent.song:null
   property string key:song&&song.artwork?music.task+"/"+song.id:""
   color:["#49202d","#2e3046","#353127","#213a3c","#382944"][song?Number(song.id.slice(-1))%5:0]
   Loader {anchors.centerIn:parent;width:parent.width*0.46;height:width;active:art.status!==Image.Ready;sourceComponent:note;property color ink:"#cfc4c8"}
   Image {
    id:art;anchors.fill:parent;asynchronous:true;cache:false
    sourceSize.width:Math.min(tile.width,160);sourceSize.height:Math.min(tile.height,160)
    source:tile.visible&&tile.key&&music.readyCovers.indexOf(tile.key)>=0?music.api+"apple/art/"+tile.key:""
   }
  }
 }
 // Navigation and the currently selected storefront.
 Rectangle {
  id:nav; width:parent.width;height:84;color:music.color
  MouseArea {id:backHit;objectName:"AppleBack";width:72;height:parent.height;onClicked:music.back()
   Item {x:23;y:29;width:20;height:26;opacity:backHit.pressed?0.45:1
    Repeater {model:2;Rectangle {x:1;y:index?17:5;width:18;height:4;radius:2;color:music.accent;rotation:index?45:-45;antialiasing:true}}
   }
  }
  Text {anchors.centerIn:parent;font.family:music.uiFont;font.pixelSize:26;font.bold:true;color:"white";text:music.page==="runtime"?"本机播放":music.page==="store"?"选择地区":music.page==="keyboard"?"搜索":"Apple Music"}
  Rectangle {
   visible:music.page==="list";x:354;y:16;width:108;height:52;radius:26
   color:pick.pressed?"#38383d":"#222226"
   Text {x:6;y:0;width:78;height:parent.height;verticalAlignment:Text.AlignVCenter;horizontalAlignment:Text.AlignHCenter;font.family:music.uiFont;font.pixelSize:17;color:"#f4f3f5";text:music.regions[music.region]}
   Rectangle {x:87;y:23;width:7;height:7;color:"transparent";border.width:1;border.color:music.muted;rotation:45}
   Rectangle {x:83;y:19;width:15;height:7;color:parent.color}
   MouseArea {id:pick;objectName:"AppleStore";anchors.fill:parent;onClicked:music.page="store"}
  }
 }
 Component {
  id:runtimeBadge
  Rectangle {
   radius:height/2;color:runtimeHit.pressed?"#38383d":"#222226"
   Text {x:17;anchors.verticalCenter:parent.verticalCenter;font.family:music.uiFont;font.pixelSize:18;color:"white";text:"本机播放"}
   Text {x:101;anchors.verticalCenter:parent.verticalCenter;font.family:music.uiFont;font.pixelSize:18;color:music.accent;text:"暂不可用"}
   Text {x:186;anchors.verticalCenter:parent.verticalCenter;font.pixelSize:26;color:music.muted;text:"›"}
   MouseArea {id:runtimeHit;objectName:"AppleRuntime";anchors.fill:parent;onClicked:{music.runtimeBack=music.page;music.page="runtime";}}
  }
 }
 Item {
  id:browse;visible:music.page==="list";y:84;width:480;height:716
  Rectangle {
   x:20;y:4;width:440;height:62;radius:16;color:searchHit.pressed?"#323236":"#232326"
   Rectangle {x:21;y:19;width:20;height:20;radius:10;color:"transparent";border.color:music.muted;border.width:2;antialiasing:true}
   Rectangle {x:36;y:39;width:10;height:3;radius:2;rotation:45;color:music.muted;antialiasing:true}
   Text {x:59;width:314;height:parent.height;verticalAlignment:Text.AlignVCenter;font.family:music.uiFont;font.pixelSize:22;elide:Text.ElideRight;color:music.query?"white":music.muted;text:music.query||"搜索歌曲或歌手";textFormat:Text.PlainText}
   MouseArea {id:searchHit;objectName:"AppleSearch";anchors.fill:parent;onClicked:music.edit()}
   MouseArea {visible:!!music.query;objectName:"AppleClearSearch";anchors.right:parent.right;width:60;height:parent.height;onClicked:{music.query="";music.fetch();}
    Text {anchors.centerIn:parent;font.pixelSize:32;text:"×";color:music.muted}
   }
  }
  Text {x:22;y:92;font.family:music.uiFont;font.pixelSize:28;font.bold:true;text:music.query?"搜索结果":"热门歌曲";color:"white"}
  Text {x:148;y:103;width:80;font.family:music.uiFont;font.pixelSize:17;color:music.muted;text:music.songs.length?music.songs.length+" 首":""}
  Loader {x:246;y:84;width:214;height:54;active:parent.visible;sourceComponent:runtimeBadge}
  Item {
   visible:!music.songs.length;y:244;width:480;height:294
   Loader {anchors.horizontalCenter:parent.horizontalCenter;y:0;width:61;height:61;active:parent.visible;sourceComponent:note;property color ink:music.accent}
   Text {objectName:"AppleStatus";anchors.horizontalCenter:parent.horizontalCenter;y:99;color:"white";font.family:music.uiFont;font.pixelSize:24;font.bold:true;text:music.errorLabel()}
   Text {anchors.horizontalCenter:parent.horizontalCenter;y:147;color:music.muted;font.family:music.uiFont;font.pixelSize:18;text:music.hint()}
   Rectangle {
    visible:!music.loading;anchors.horizontalCenter:parent.horizontalCenter;y:210;width:184;height:58;radius:29;color:retryHit.pressed?"#a52b3f":"#dd2546"
    Text {anchors.centerIn:parent;font.family:music.uiFont;font.pixelSize:21;color:"white";text:music.status==="ok"&&music.query?"重新搜索":"重试"}
    MouseArea {id:retryHit;objectName:"AppleRetry";anchors.fill:parent;onClicked:music.status==="ok"&&music.query?music.edit():music.fetch()}
   }
  }
  ListView {
   id:list;objectName:"AppleResults";y:146;width:480;height:570;clip:true
   visible:music.songs.length>0;model:music.songs;cacheBuffer:0;boundsBehavior:Flickable.StopAtBounds
   delegate:Rectangle {
    width:480;height:music.rowHeight;color:rowHit.pressed?"#28282b":"transparent"
    Text {x:8;width:40;height:parent.height;verticalAlignment:Text.AlignVCenter;horizontalAlignment:Text.AlignHCenter;visible:!music.query;text:index+1;font.family:music.uiFont;font.bold:true;font.pixelSize:18;color:index<3?music.accent:music.muted}
    Loader {
     id:thumb;x:music.query?20:52;y:12;width:68;height:68;sourceComponent:cover
     property var song:modelData
    }
    Column {x:thumb.x+84;y:15;spacing:4
     Text {width:428-parent.x;text:modelData.name;textFormat:Text.PlainText;elide:Text.ElideRight;font.family:music.uiFont;font.pixelSize:22;font.bold:true;color:"white"}
     Text {width:428-parent.x;text:modelData.artist||modelData.album||"未知歌手";textFormat:Text.PlainText;elide:Text.ElideRight;font.family:music.uiFont;font.pixelSize:18;color:music.muted}
    }
    Text {x:438;y:26;color:"#7c7c83";font.pixelSize:32;text:"›"}
    Rectangle {x:thumb.x+84;width:460-x;height:1;y:93;color:"#2b2b2f"}
    MouseArea {id:rowHit;objectName:"AppleSong"+index;anchors.fill:parent;onClicked:music.showSong(modelData)}
   }
  }
 }
 Item {
  visible:music.page==="detail";y:84;width:480;height:716
  Loader {id:detailCover;anchors.horizontalCenter:parent.horizontalCenter;width:160;height:160;y:8;sourceComponent:cover;active:parent.visible;property var song:music.selected}
  Column {
   x:22;y:191;spacing:5
   Text {objectName:"AppleTitle";width:436;text:music.selected?music.selected.name:"";textFormat:Text.PlainText;font.family:music.uiFont;font.pixelSize:26;font.bold:true;color:"white";elide:Text.ElideRight;horizontalAlignment:Text.AlignHCenter}
   Text {width:436;text:music.selected?music.selected.artist||"未知歌手":"";textFormat:Text.PlainText;font.family:music.uiFont;font.pixelSize:22;color:music.accent;elide:Text.ElideRight;horizontalAlignment:Text.AlignHCenter}
   Text {width:436;text:music.selected?[music.selected.album,music.lengthLabel(music.selected.duration)].filter(function(s){return !!s;}).join("  ·  "):"";textFormat:Text.PlainText;font.family:music.uiFont;font.pixelSize:18;color:music.muted;elide:Text.ElideRight;horizontalAlignment:Text.AlignHCenter}
  }
  Rectangle {
   anchors.horizontalCenter:parent.horizontalCenter;y:331;width:262;height:262;radius:16;visible:!!music.codeBits;color:"white"
   Canvas {
    id:qr;objectName:"AppleQr";anchors.centerIn:parent;width:260;height:260
    onVisibleChanged:if(visible)requestPaint()
    onPaint:{
     if(!available||!visible||!parent||!music.open||!music.codeBits)return;
     var ctx=getContext("2d");if(!ctx)return;
     var n=Math.sqrt(music.codeBits.length),unit=Math.floor(width/(n+8)),pad=Math.floor((width-n*unit)/2);
     ctx.fillStyle="white";ctx.fillRect(0,0,width,height);ctx.fillStyle="black";
     for(var j=0;j<n;j++)for(var i=0;i<n;i++)if(music.codeBits[j*n+i]==="1")ctx.fillRect(pad+i*unit,pad+j*unit,unit,unit);
    }
   }
  }
  Text {
   y:426;anchors.horizontalCenter:parent.horizontalCenter;visible:!music.codeBits;color:music.qrError?music.accent:music.muted;font.family:music.uiFont;font.pixelSize:21
   text:music.pageExpired?"列表已过期，点此刷新":music.qrError?"重新加载二维码":music.selected&&music.selected.url?"正在生成二维码…":"暂时没有歌曲链接"
   MouseArea {objectName:"AppleQrRetry";anchors.fill:parent;anchors.margins:-22;enabled:music.qrError;onClicked:{
    if(music.pageExpired){music.page="list";music.fetch();}else music.loadCode();
   }}
  }
  Text {y:611;anchors.horizontalCenter:parent.horizontalCenter;font.family:music.uiFont;font.pixelSize:20;color:music.muted;visible:!!music.codeBits;text:"扫码打开 Apple Music 歌曲链接"}
  Loader {anchors.horizontalCenter:parent.horizontalCenter;y:650;width:214;height:54;active:parent.visible;sourceComponent:runtimeBadge}
 }
 Loader {
  id:runtimePanel
  active:music.open&&music.page==="runtime";y:84;width:480;height:716
  property int generation:0
  property var xhr:null
  property var info:null
  property bool pending:false
  function stop(){
   runtimeTimeout.stop();music.abortIO(runtimePanel);pending=false;info=null;
  }
  function refresh(){
   stop();
   if(!active||!music.api)return;
   var epoch=generation;
   pending=true;runtimeTimeout.restart();
   music.request("GET","runtime",null,function(code,text){
    if(epoch!==generation||!active)return;
    runtimeTimeout.stop();pending=false;
    var r=music.parseReply(text);
    // This client has no authorization or playback host. Do not infer
    // playback from files, a successful catalog call or an unknown reply.
    if(code!==200||r.playable!==false||r.musicKitIntegrated!==false||
       r.authorization!=="unchecked"||r.protectedMedia!=="unchecked"||
       typeof r.catalogTokenPresent!=="boolean"||typeof r.wpeCandidate!=="boolean"||
       typeof r.gstreamerCandidate!=="boolean")return;
    info={token:r.catalogTokenPresent,wpe:r.wpeCandidate,gst:r.gstreamerCandidate};
   });
  }
  function value(i){
   if(i===3)return "未接入";
   if(i>=4)return "未验证";
   if(!info)return pending?"检测中…":"检测失败";
   if(i===0){
    if(!info.token)return "未检测到文件";
    if(music.status==="developer_token_rejected")return "上次验证未通过";
    return music.status==="ok"?"本次查询通过":"已检测到文件";
   }
   return (i===1?info.wpe:info.gst)?"检测到候选库":"未检测到";
  }
  onActiveChanged:if(active)refresh();else stop()
  Timer {id:runtimeTimeout;interval:4000;onTriggered:runtimePanel.stop()}
  sourceComponent:Component {
   Item {
    Rectangle {
     x:20;y:8;width:440;height:154;radius:20;color:"#2c1b21"
     Text {objectName:"AppleRuntimeStatus";x:24;y:15;font.family:music.uiFont;font.pixelSize:30;font.bold:true;color:music.accent;text:"暂不可用"}
     Text {x:24;y:69;font.family:music.uiFont;font.pixelSize:20;color:"white";text:"当前版本支持浏览曲库和查看歌曲链接。\nZX300 尚未接入 MusicKit 授权播放。"}
    }
    Rectangle {
     x:20;y:182;width:440;height:342;radius:18;color:"#202023"
     Repeater {
      model:["曲库令牌","WPE WebKit","GStreamer","MusicKit 播放环境","用户授权与订阅","受保护媒体"]
      Item {
       width:440;height:57;y:index*height
       Text {x:20;anchors.verticalCenter:parent.verticalCenter;font.family:music.uiFont;font.pixelSize:20;color:"white";text:modelData}
       Text {objectName:"AppleRuntimeValue"+index;anchors.right:parent.right;anchors.rightMargin:20;anchors.verticalCenter:parent.verticalCenter;font.family:music.uiFont;font.pixelSize:18;color:music.muted;text:runtimePanel.value(index)}
       Rectangle {visible:index!==5;x:20;y:56;width:400;height:1;color:"#313135"}
      }
     }
    }
    Text {x:28;y:543;width:424;wrapMode:Text.Wrap;font.family:music.uiFont;font.pixelSize:18;color:music.muted;text:"曲库令牌用于查询歌曲。检测到候选库仅表示本机存在相关文件，播放能力仍需实测。"}
    Rectangle {anchors.horizontalCenter:parent.horizontalCenter;y:632;width:190;height:58;radius:29;color:again.pressed?"#a52b3f":"#dd2546"
     Text {anchors.centerIn:parent;font.family:music.uiFont;font.pixelSize:21;color:"white";text:runtimePanel.pending?"检测中…":"重新检测"}
     MouseArea {id:again;objectName:"AppleRuntimeRetry";anchors.fill:parent;enabled:!runtimePanel.pending;onClicked:runtimePanel.refresh()}
    }
   }
  }
 }
 Column {
  visible:music.page==="store";x:20;y:98;spacing:8
  Repeater {
   model:music.regions
   Rectangle {width:440;height:82;radius:16;color:storeHit.pressed?"#37373c":"#202023"
    Text {x:24;anchors.verticalCenter:parent.verticalCenter;text:modelData;font.family:music.uiFont;font.pixelSize:23;color:"white"}
    Text {x:326;anchors.verticalCenter:parent.verticalCenter;text:music.stores[index].toUpperCase();font.family:music.uiFont;font.pixelSize:16;color:music.muted}
    Item {x:383;anchors.verticalCenter:parent.verticalCenter;width:24;height:24;visible:music.region===index
     Rectangle {x:1;y:14;width:11;height:3;radius:1;rotation:45;color:music.accent;antialiasing:true}
     Rectangle {x:6;y:10;width:21;height:3;radius:1;rotation:-47;color:music.accent;antialiasing:true}
    }
    MouseArea {id:storeHit;objectName:"AppleRegion"+index;anchors.fill:parent;onClicked:music.chooseRegion(index)}
   }
  }
  Text {x:10;y:10;font.family:music.uiFont;font.pixelSize:17;color:music.muted;text:"地区仅用于浏览曲库，不会更改你的账号地区。"}
 }

 // The shell shares the read-only pinyin tables. Only the keyboard owns
 // temporary input state and candidates, never the other music apps.
 property string draft: ""
 property string composing: ""
 property bool chinese: true
 property bool numeric: false
 property int group: 0
 property var choices: suggestions(composing)
 onComposingChanged:group=0
 function suggestions(raw){
  if(!raw||!pinyin)return [];
  var out=[],seen={};
  function add(text,n){
   if(text&&!seen[text]&&out.length<96){seen[text]=true;out.push({text:text,n:n});}
  }
  // Longest exact phrase first. Matching an initial syllable leaves the
  // remaining letters available for the next candidate.
  var n,i,k,words;
  for(n=raw.length;n>0;n--){
   words=pinyinPhrases&&pinyinPhrases[raw.slice(0,n)];
   if(Array.isArray(words))for(i=0;i<words.length;i++)add(words[i],n);
  }
  if(raw.length>1)for(k in pinyinPhrases){
   if(k.length>raw.length&&k.indexOf(raw)===0&&out.length<8)add(pinyinPhrases[k][0],raw.length);
  }
  for(n=Math.min(6,raw.length);n>0;n--){
   var chars=pinyin[raw.slice(0,n)];
   if(typeof chars==="string"&&chars){
    for(i=0;i<chars.length&&out.length<96;i++)add(chars.charAt(i),n);
    break;
   }
  }
  return out;
 }
 function edit(){
  draft=query;composing="";numeric=false;
  if(!pinyin||!pinyin.a)chinese=false;
  page="keyboard";
 }
 function appendText(t){draft=(draft+t).slice(0,64);}
 function choose(i){
  var pick=choices[i];
  if(pick){appendText(pick.text);composing=composing.slice(pick.n);}
  else{appendText(composing);composing="";}
 }
 function finish(){
  while(composing)choose(0);
 }
 function typeKey(k){
  if(chinese&&/^[a-z]$/.test(k)){if(composing.length<24)composing+=k;}
  else{finish();appendText(k);}
 }
 function submit(){
  finish();var value=draft.trim();
  if(!value)return;
  page="list";query=value;fetch();
 }
 function control(i){
  if(i===0){finish();numeric=!numeric;}
  if(i===1){finish();chinese=!chinese;numeric=false;}
  if(i===2){if(composing)choose(group*4);else appendText(" ");}
  if(i===3){if(composing)composing=composing.slice(0,-1);else draft=draft.slice(0,-1);}
  if(i===4)submit();
 }
 Loader {
  active:music.page==="keyboard";y:84;width:480;height:716
  sourceComponent:Component {
   Item {
    Rectangle {x:16;y:8;width:448;height:76;radius:16;color:"#242427"
     Text {objectName:"AppleEditor";x:16;width:366;anchors.verticalCenter:parent.verticalCenter;elide:Text.ElideLeft;textFormat:Text.PlainText;font.family:music.uiFont;font.pixelSize:25;color:music.draft?"white":music.muted;text:music.draft||"歌曲或歌手"}
     MouseArea {objectName:"AppleErase";width:64;height:parent.height;anchors.right:parent.right;onClicked:{music.draft="";music.composing="";}
      Text {anchors.centerIn:parent;text:"×";font.pixelSize:32;color:music.muted}
     }
    }
    Text {x:24;y:109;width:430;elide:Text.ElideLeft;font.family:music.uiFont;font.pixelSize:22;color:music.composing?"white":music.muted;text:music.composing||(music.numeric?"数字与符号":music.chinese?"输入拼音，轻点候选词":"英文输入")}
    Row {
     x:10;y:165;spacing:4
     Repeater {
      model:6
      Rectangle {width:index===0||index===5?44:88;height:74;radius:10;color:candidateHit.pressed?"#424246":"#202023"
       property int option:music.group*4+index-1
       Text {anchors.centerIn:parent;width:parent.width-8;horizontalAlignment:Text.AlignHCenter;font.family:music.uiFont;font.pixelSize:25;minimumPixelSize:15;fontSizeMode:Text.HorizontalFit;elide:Text.ElideRight;color:candidateHit.enabled?"white":"#59595f";text:index===0?"‹":index===5?"›":music.choices[option]?music.choices[option].text:""}
       MouseArea {id:candidateHit;objectName:"AppleOption"+index;anchors.fill:parent;enabled:index===0?music.group>0:index===5?(music.group+1)*4<music.choices.length:!!music.choices[parent.option]
        onClicked:{if(index===0)music.group--;else if(index===5)music.group++;else music.choose(parent.option);}
       }
      }
     }
    }
    Column {
     x:5;y:280;spacing:10
     Repeater {
      model:music.numeric?["1234567890","-/:()&@+#",".,?!'_"]:["qwertyuiop","asdfghjkl","zxcvbnm"]
      Row {
       x:(470-modelData.length*47)/2;spacing:3
       Repeater {
        model:modelData.split("")
        Rectangle {width:44;height:85;radius:8;color:keyHit.pressed?"#67676e":"#333338"
         Text {anchors.centerIn:parent;font.family:music.uiFont;font.pixelSize:25;text:modelData;color:"white"}
         MouseArea {id:keyHit;objectName:"AppleKey_"+modelData;anchors.fill:parent;onClicked:music.typeKey(modelData)}
        }
       }
      }
     }
     Row {
      spacing:5
      Repeater {
       model:5
       Rectangle {width:index===2?114:84;height:83;radius:10;color:ctlHit.pressed?"#67676e":index===4?"#dd2546":"#242427";opacity:ctlHit.enabled?1:0.5
        Text {anchors.centerIn:parent;font.family:music.uiFont;font.pixelSize:index===1?18:21;text:[music.numeric?"ABC":"123",music.chinese?"中 / 英":"英 / 中","空格","退格","搜索"][index];color:"white"}
        MouseArea {id:ctlHit;objectName:"AppleControl"+index;anchors.fill:parent;enabled:index===1?!!(music.pinyin&&music.pinyin.a):index!==4||!!(music.draft.trim()||music.composing);onClicked:music.control(index)}
       }
      }
     }
    }
   }
  }
 }
}
