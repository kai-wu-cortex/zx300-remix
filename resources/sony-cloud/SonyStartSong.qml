// SPDX-License-Identifier: MIT
// Sony 2.02. Visit the real library below the NetEase overlay. The host
// validates RX2 and the user's current selection before calling start().
// Dispatch means only that Sony received a row selection, never playback.
import QtQuick 2.3
Item {
 id:sonyStart
 visible:false
 property var bridge
 readonly property bool busy:attempt!==null
 signal dispatched(string name,var accepted)
 signal failed(string reason)
 property var attempt:null
 property var watchedModel:null
 // The online path has one freshly indexed directory per producer. Keep
 // it separate from the RX2 branch, whose closeApp() kills the download.
 function catalogValid(o,file){
  return !!(file&&file.stream===true&&file.direct!==true&&
    typeof file.folder==="string"&&/^ZXStream-[A-Za-z0-9]{6}$/.test(file.folder)&&file.folder.length===15&&
    (file.name==="track.mp3"||file.name==="track.flac")&&
    typeof file.entry==="number"&&file.entry>0&&file.entry<4294967295&&file.entry===Math.floor(file.entry)&&
    typeof file.ticket==="number"&&file.ticket>0&&file.ticket<=4294967295&&file.ticket===Math.floor(file.ticket)&&
    typeof file.durationMs==="number"&&file.durationMs>0&&file.durationMs<=3599999000&&
    file.durationMs===Math.floor(file.durationMs)&&o.catalogTarget===file.id&&o.sessionData&&o.sessionData.pcm4Open===false&&
    o.player&&o.player.running===false&&!o.player.paused&&!o.pending&&
    typeof o.catalogCurrent==="function"&&o.catalogCurrent(file)===true&&
    typeof o.confirmCatalog==="function");
 }
 // Do not hold row indices across a resort, a model reset, or a change
 // that happens to preserve the number of rows. Normal asynchronous role
 // updates are expected and are checked again on the final visible row.
 Connections {
  target:sonyStart.watchedModel
  onModelReset:sonyStart.invalidateModel()
  onLayoutChanged:sonyStart.invalidateModel()
  onRowsMoved:sonyStart.invalidateModel()
  onRowsInserted:sonyStart.invalidateModel()
  onRowsRemoved:sonyStart.invalidateModel()
 }
 function invalidateModel(){if(attempt)attempt.invalid=true;}
 readonly property string folderIcon:"file:/opt2/appresouce/btn_music_library_filter_folders_normal.png"
 function cancel(){stepClock.stop();stepClock.interval=55;grantDeadline.stop();watchedModel=null;attempt=null;}
 Timer {id:grantDeadline;interval:1500;repeat:false
  onTriggered:if(sonyStart.attempt&&sonyStart.attempt.stream)sonyStart.fail("Sony 曲目核对超时，已取消选歌")
 }
 function fail(reason){
  if(!busy)return;
  cancel();failed(reason);
 }
 function allowed(a,direct){
  var b=bridge,o=b&&b.nativeApp,g=b&&b.gesture;
  if(!b||!o)return false;
  var file=a?a.direct:direct;
  var stream=!!(file&&file.stream),target=o&&(stream?o.catalogTarget:file?o.sonyAutoTarget:o.sonyTarget);
  // During a direct handoff closeApp() deliberately clears the live ticket
  // and marks the cloud session inactive before it calls onGrant.  The
  // original token is still held by this attempt and the host remains covered
  // by `closing`; accept that narrow release window without weakening any
  // checks before the close or after Sony row selection.
  var releaseWindow=!!(a&&a.releasing&&o.closing&&o.sonyHandoff===file&&file&&file.direct&&
                       file.ticket>0&&o.sonyAutoTarget===file.id&&o.sessionData&&
                       o.sessionData.active===false);
  var liveTicket=!!(file&&o.directTicket>0&&o.directTicket===file.ticket);
  return !!(b&&!b.stopped&&o&&o.visible&&((a&&a.releasing)?o.closing:!o.closing)&&
    (!o.analysisOpen||(stream&&!o.analysisSony))&&!o.playerMenu&&
    (file&&file.stream?catalogValid(o,file):file?(o.directWired&&o.sonyHandoff===file&&file.direct&&
       (liveTicket||releaseWindow)&&o.sonyAutoTarget===file.id):
       (o.sonyWired===true&&o.sonyTicket>0))&&target&&o.sessionData&&
    (o.sessionData.active===true||releaseWindow)&&!o.sessionData.outputSwitching&&!o.sessionData.downloadRecovering&&
    !o.requestedOutput&&!o.batchRunning&&(file||!(o.player&&(o.player.paused||o.player.waiting||o.player.running)))&&
    (o.sessionData.audioOutput==="wired"||o.sessionData.audioOutput==="balanced")&&
    (!a||(!a.invalid&&a.host===o&&a.bridge===b&&
          (a.ticket===(stream?file.ticket:file?o.directTicket:o.sonyTicket)||
           (releaseWindow&&file&&a.ticket===file.ticket))&&a.target===target&&
          (!file||!file.stream||(a.dir===file.folder&&a.file===file.name&&a.entry===file.entry&&a.duration===file.durationMs))&&
          a.output===o.sessionData.audioOutput))&&
    !b.currentDialog()&&!b.handoffGrid&&!b.settlingGrid&&!(g&&(g.pressed||g.swipeDirection)));
 }
 function firstStage(p){
  if(!p||!p.enabled||p.opacity!==1||p.width!==480||p.scale!==1||p.rotation!==0)return "";
  if(p.objectName==="MusicPlayerTop"&&bridge.isHome(p))return "home";
  if(bridge.isPlayer(p)||p.objectName==="StorageTop"||
     (/^(First|Second|Third)LayerFolderList$/.test(p.objectName)&&
      p.storage_icon_path===bridge.memoryIcon&&p.state==="DataExists"))return "return";
  return "";
 }
 function start(fileName,direct){
  if(busy||typeof fileName!=="string"||fileName.length>=240||
     !/^.+\.(mp3|flac)$/.test(fileName)||/^[. ]|[\\/:*?"<>|\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]/.test(fileName))return false;
  if(!allowed(null,direct)||(direct&&direct.name!==fileName))return false;
  var o=bridge.nativeApp,p=bridge.centerPage(true),phase=firstStage(p),t=Date.now();
  if(!phase)return false;
  var stream=!!(direct&&direct.stream);
  attempt={host:o,bridge:bridge,direct:direct||null,ticket:stream?direct.ticket:direct?o.directTicket:o.sonyTicket,target:stream?o.catalogTarget:direct?o.sonyAutoTarget:o.sonyTarget,output:o.sessionData.audioOutput,
           stream:stream,dir:stream?direct.folder:"NetEase",entry:stream?direct.entry:0,duration:stream?direct.durationMs:0,
           file:fileName,last:t,began:t,progress:t,phase:phase,page:p,beat:0};
  stepClock.start();return true;
 }
 function ready(a,obj,index,name,offset,t){
  var s=a.seen;
  if(!s||s.beat!==a.beat-1||s.obj!==obj||s.index!==index||s.name!==name||s.offset!==offset||t-s.at>700){
   a.seen={obj:obj,index:index,name:name,offset:offset,at:t,beat:a.beat};
   return false;
  }
  s.beat=a.beat;
  return t-s.at>=85;
 }
 // Issue each navigation action once. Waiting never replays it, even if
 // the original page is still at the centre of Sony's transition grid.
 function advance(a,phase,t){
  watchedModel=null;a.old=a.page;a.page=null;a.phase=phase;a.progress=t;a.seen=null;a.scan=null;
 }
 function navBar(){
  var queue=[bridge.rootItem],levels=[0],bar=null;
  for(var i=0;i<queue.length&&i<220;i++){
   var p=queue[i];
   if(!p||!p.visible||p===bridge.nativeApp||p===bridge)continue;
   if(p.properties&&p.properties.FunctionTopButton&&typeof p.library==="function"&&
      typeof p.play==="function"&&typeof p.back==="function"&&typeof p.option==="function"){
    if(bar||!p.enabled||p.opacity!==1||p.optionMenuOpened!==false||
       p.properties.FunctionTopButton.Enabled!==true||p.properties.FunctionTopButton.Visible!==true)return null;
    var button=null;
    for(var j=0;j<p.children.length;j++)if(p.children[j].objectName==="FunctionTopButton")button=p.children[j];
    if(!button||!button.enabled||!button.visible||button.pressing)return null;
    bar=p;continue;
   }
   // Limit inspection to the shell. Do not enumerate the song list.
   if(p===bridge.swipe||levels[i]>=5)continue;
   for(var k=0;k<p.children.length;k++){
    if(queue.length>=220)return null;
    queue.push(p.children[k]);levels.push(levels[i]+1);
   }
  }
  return bar;
 }
 function home(a,p,t){
  var model=p.icon_list;
  if(!bridge.isHome(p)||p.objectName!=="MusicPlayerTop"||
     typeof p.touchListAt!=="function"||typeof p.daIconClicked!=="function"||
     !model||typeof model.get!=="function"){fail("Sony 曲库入口不可用");return;}
  var n=typeof model.count==="function"?model.count():model.count,at=-1;
  if(!(n>0&&n<=64&&n===Math.floor(n)))return;
  for(var i=0;i<n;i++){
   var row=model.get(i);
   if(!row||!row.file_name)return;
   if(String(row.file_name)!==folderIcon)continue;
   if(at!==-1){fail("Sony 文件夹入口重复");return;}
   at=i;
  }
  if(at<0){fail("未找到 Sony 文件夹入口");return;}
  if(!ready(a,model,at,folderIcon,n,t))return;
  advance(a,"storage",t);
  p.touchListAt(at);
 }
 function listFor(p,model){
  var found=null;
  if(!model||typeof p.touchListAt!=="function")return null;
  for(var i=0;i<p.children.length;i++){
   var v=p.children[i];
   if(v.model!==model||typeof v.indexAt!=="function"||typeof v.itemAt!=="function")continue;
   if(found)return null;
   found=v;
  }
  return found&&found.visible&&found.enabled&&found.opacity===1&&found.width===480&&found.y>=88&&
         found.height>=85&&found.count>0?found:null;
 }
 function still(v){return !v.moving&&!v.dragging&&!v.flicking;}
 function storage(a,p,t){
  var v=listFor(p,p.storageTopList);
  if(!v||p.state!=="DataExists"||!still(v))return;
  if(v.count>2){fail("无法确认内部存储器");return;}
  var index=-1,label="",y=v.originY;
  for(var i=0;i<v.count;i++){
   var row=v.itemAt(8,y+42),text=bridge.child(row,1);
   if(!row||v.indexAt(8,y+42)!==i||!text||!row.visible||!row.enabled||!text.visible||
      !text.enabled||text.isPressed!==false||!text.item_source||!text.item_text||row.height<84)return;
   if(text.item_source===bridge.memoryIcon){
    if(index>=0){fail("内部存储器标识重复");return;}
    index=i;label=text.item_text;
   }
   y=row.y+row.height;
  }
  if(index<0){fail("未确认 Sony 内部存储器");return;}
  if(!ready(a,v,index,label,v.contentY,t))return;
  advance(a,"first",t);p.touchListAt(index,label);
 }
 function readRow(v,i){
  var y=v.originY+i*85+42,row=v.itemAt(8,y),item=bridge.child(row,1);
  if(!row||!item||row.height!==85||v.indexAt(8,y)!==i||!row.visible||!row.enabled||
     row.opacity!==1||row.y<v.contentY||row.y+85>v.contentY+v.height||
     !item.visible||!item.enabled||item.opacity!==1||item.is_pressed!==false||
     item.is_show!==true||item.is_exist_contents_cache!==true||
     typeof item.item_text!=="string"||!item.item_text)return null;
  return item;
 }
 function songPage(a){return a.flat?"SecondLayerFolderList":"ThirdLayerFolderList";}
 function sameRow(s,item){
  return item.item_text===s.label&&(!s.duration||item.file_meta_information===s.duration);
 }
 function sameDuration(label,ms){
  var fields=label.split(":"),seconds=0;
  for(var i=0;i<fields.length;i++)seconds=seconds*60+Number(fields[i]);
  return seconds>0&&Math.abs(seconds*1000-ms)<1000;
 }
 // A real Sony folder renders just five complete rows at a time. After
 // moving to another window yield one frame, then back off if Sony is
 // still populating it. Do not create delegates or skip the duplicate scan.
 function positionWindow(a,v,i){
  v.positionViewAtIndex(i,ListView.Beginning);
  if(a.stream&&attempt===a)stepClock.interval=16;
 }
 function folder(a,p,t){
  var first=a.phase==="first",last=a.phase==="song";
  var goal=first?"MUSIC":last?a.file:a.dir;
  if(p.state!=="DataExists"||!p.list||!p.storage_icon_path)return;
  if(p.storage_icon_path!==bridge.memoryIcon||(!first&&p.title!==(last?a.dir:"MUSIC"))||
     typeof p.createContextMenu!=="function"||typeof p.setScrollPositionResume!=="function"||
     p.update_db_counter===undefined||p.update_db_counter===null){fail("Sony 文件夹路径未核实");return;}
  var v=listFor(p,p.list);
  if(!v||!still(v))return;
  if(a.stream&&last&&v.count!==1){fail("Sony 在线目录不唯一");return;}
  if(v.count>2048||typeof v.positionViewAtIndex!=="function"){fail("目录过大或无法定位歌曲");return;}
  var s=a.scan;
  if(!s){
   s=a.scan={model:p.list,view:v,size:v.count,revision:p.update_db_counter,next:0,match:-1,position:-1};
   watchedModel=p.list;
  }
  if(s.model!==p.list||s.view!==v||s.size!==v.count||s.revision!==p.update_db_counter){
   fail("Sony 曲库有变化，请重新选歌");return;
  }
  // Visit a single visible window at a time. Do not create delegates or
  // retain their references when paging through a large native library.
  var locating=s.next===s.size,i=locating?s.match:s.next;
  if(i<0){fail("Sony 曲库尚未识别 "+goal);return;}
  if(s.position!==i){
   s.position=i;
   var y=v.originY+i*85;
   if(y<v.contentY||y+85>v.contentY+v.height){positionWindow(a,v,i);return;}
  }
  if(!locating){
   for(var stop=Math.min(s.size,i+8);i<stop;i++){
    var cell=readRow(v,i);
    if(!cell)break;
    // Sony can expose MUSIC's children directly and hide audio suffixes.
    // Only a timed track may match by stem. Count both spellings in the
    // same scan, including across windows, before releasing cloud audio.
    var hidden=last&&cell.item_text===goal.slice(0,goal.lastIndexOf("."));
    if(cell.item_text===goal||(first&&cell.item_text===a.dir)||hidden){
     if(s.match!==-1){fail("Sony 曲库内有重复名称");return;}
     // FileMetaInformationRole is populated asynchronously even after
     // the delegate has a name and IsExistContentsCacheRole is true.
     // Do not count the row or refresh the deadline on an empty binding.
     if(last&&a.stream){
      if(s.pendingLabel&&s.pendingLabel!==cell.item_text){fail("Sony 曲目已变化");return;}
      if(cell.file_meta_information===""){s.pendingLabel=cell.item_text;return;}
     }
     if((hidden||(last&&a.stream))&&(typeof cell.file_meta_information!=="string"||
        !/^[0-9]{1,3}:[0-5][0-9](:[0-5][0-9])?$/.test(cell.file_meta_information))){
      fail("未能核实 Sony 曲目时长");return;
     }
     if(last&&a.stream&&!sameDuration(cell.file_meta_information,a.duration)){
      fail("Sony 曲目时长不符，已取消选歌");return;
     }
     s.match=i;s.label=cell.item_text;s.duration=hidden||(last&&a.stream)?cell.file_meta_information:"";
    }
    s.next=i+1;a.progress=t;
   }
   if(s.next>s.position&&s.next<s.size&&v.originY+85*(s.next+1)>v.contentY+v.height){
    s.position=s.next;
    positionWindow(a,v,s.next);
   }
   if(!a.stream||s.next!==s.size||s.match<0)return;
   i=s.match;
   s.position=-1;
   // The final window can already contain the unique match. Start its
   // stability check now, still requiring a second independent observation.
   if(!readRow(v,i))return;
  }
  var item=readRow(v,i);
  if(!item){a.seen=null;return;}
  if(!sameRow(s,item)){fail("Sony 曲目已变化");return;}
  if(!ready(a,item,i,s.label,v.contentY,t))return;
  if(!allowed(a)||p!==bridge.centerPage(true)||readRow(v,i)!==item){fail("Sony 页面已变化");return;}
  if(last){
   if(a.direct){
    // RX2 closes the cloud session. Online keeps the producer pinned and
    // requests only the audio release and selection grant.
    stepClock.stop();a.releasing=!a.stream;
    var onGrant=function(granted){
     if(attempt!==a)return;
     try{
      var age=Date.now()-t;
      if(granted!==true||age<0||age>(a.stream?1500:5000)||!allowed(a)||bridge.centerPage(true)!==p||
         !p.enabled||p.is_activated===false||p.state!=="DataExists"||
         p.objectName!==songPage(a)||p.storage_icon_path!==bridge.memoryIcon||p.title!==a.dir||
         p.list!==s.model||p.update_db_counter!==s.revision||listFor(p,p.list)!==v||
         !still(v)||v.contentY!==a.seen.offset||v.count!==s.size||readRow(v,i)!==item||!sameRow(s,item)){
       fail("曲目或输出已变化，已取消 Sony 播放");return;
      }
      cancel();p.touchListAt(i,s.label);dispatched(goal,a.direct);
     }catch(e){cancel();failed("Sony 曲库暂不可用");}
    };
    if(a.stream){grantDeadline.start();a.host.confirmCatalog(a.direct,onGrant);}
    else a.host.closeApp(true,a.direct,onGrant);
    return;
   }
   stepClock.stop();watchedModel=null;
   p.touchListAt(i,s.label);
   if(attempt===a){cancel();dispatched(goal,null);}
   return;
  }
  if(first)a.flat=s.label===a.dir;
  advance(a,first&&!a.flat?"music":"song",t);p.touchListAt(i,s.label);
 }
 function tick(){
  var a=attempt;
  if(!a)return;
  if(stepClock.interval!==55)stepClock.interval=55;
  var t=Date.now();
  if(a.invalid){fail("Sony 曲库有变化，请重新选歌");return;}
  if(!allowed(a)){fail("已取消原厂选歌");return;}
  if(t<a.last||t-a.last>2000||t-a.began>45000||t-a.progress>4500){
   fail("等待 Sony 曲库超时");return;
  }
  a.last=t;a.beat++;
  var p=bridge.centerPage(true);
  if(!p||p===a.old){
   if(a.page)fail("Sony 页面正在切换");
   return;
  }
  if(!p.enabled||p.rotation!==0||p.scale!==1||p.width!==480||p.is_activated===false)return;
  if(a.page&&a.page!==p){fail("Sony 页面已切换");return;}
  a.page=p;
  if(a.phase==="return"){
   if(firstStage(p)!=="return"){fail("无法返回 Sony 曲库");return;}
   var bar=navBar();
   if(!bar||!ready(a,bar,0,"",0,t))return;
   advance(a,"home",t);bar.library();return;
  }
  if(a.phase==="home"){home(a,p,t);return;}
  if(a.phase==="storage"&&p.objectName==="FirstLayerFolderList")a.phase="first";
  var expected={storage:"StorageTop",first:"FirstLayerFolderList",music:"SecondLayerFolderList",song:songPage(a)};
  if(expected[a.phase]!==p.objectName){fail("未进入目标 Sony 文件夹");return;}
  if(a.phase==="storage")storage(a,p,t);else folder(a,p,t);
 }
 Timer {
  id:stepClock;repeat:true;interval:55
  onTriggered:{
   try{sonyStart.tick();}
   catch(e){sonyStart.fail("Sony 曲库接口暂不可用");}
  }
 }
}
