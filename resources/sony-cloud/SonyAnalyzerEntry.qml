// SPDX-License-Identifier: MIT
// Only attach to a recognisable Sony playback-screen chooser. Never write
// Sony's model or assume an item ID. Request spectrum via its own delegate.
import QtQuick 2.3
Item {
 id:bridge
 objectName:"ZX300SonyAnalyzerEntry"
 property var rootItem:null
 property var nativeApp:null
 property var swipe:null
 readonly property Item motion: nativeApp && nativeApp.shellMotion ? nativeApp.shellMotion : null
 readonly property Item gesture: !stopped && motion && motion.preserveNativePageMotion &&
                                motion.swipe===swipe && motion.touchGrid ? motion.touchGrid : null
 property var panel:null
 property var meter:null
 property var meterPage:null
 property double deadline:0
 property double lastTime:-1
 property double changed:0
 property int serial:0
 property int epoch:0
 property string track:""
 property real nextLookup:0
 function resetMeter(){meter=null;meterPage=null;lastTime=-1;changed=0;track="";nextLookup=0;}
 property bool stopped:false
 // When the audio service has already stopped, NetEase is hidden before
 // its own toast can be read. Keep cancellation visible on the Sony page.
 property string releaseNotice:""
 function notifyReleaseFailure(reason){
  if(stopped)return;
  releaseNotice=reason;
  noticeTimeout.restart();
 }
 Timer {id:noticeTimeout;interval:3600;onTriggered:bridge.releaseNotice=""}
 Loader {
  objectName:"SonyReleaseNotice";parent:bridge.rootItem||bridge
  active:!!bridge.releaseNotice&&!bridge.stopped&&!!bridge.nativeApp&&!bridge.nativeApp.visible
  x:20;y:575;z:185;width:440;height:100
  sourceComponent:Component {
   Rectangle {
    color:"#eb222326";radius:16
    Text {anchors.fill:parent;anchors.margins:12;horizontalAlignment:Text.AlignHCenter
     verticalAlignment:Text.AlignVCenter;wrapMode:Text.Wrap;maximumLineCount:2;elide:Text.ElideRight
     textFormat:Text.PlainText;color:"white";font.pixelSize:21;text:bridge.releaseNotice}
   }
  }
 }
 // Keep folder navigation dormant until an explicit, wired confirmation.
 Loader {
  id:songPicker;active:false;visible:false
  property var hostBridge:bridge
  sourceComponent:Component {
   SonyStartSong {
    bridge:songPicker.hostBridge
    onDispatched:{
     var host=bridge&&bridge.nativeApp;
     if(host&&accepted&&accepted.stream){
      if(host.sonyCatalogFile===accepted&&accepted.name===name)host.catalogDispatched(accepted);
      return;
     }
     if(host&&host.closing&&host.sonyHandoff&&host.sonyHandoff===accepted&&accepted.direct&&
        host.sonyHandoff.name===name)bridge.observeSelection(host.sonyHandoff);
    }
    onFailed:{var o=bridge&&bridge.nativeApp;if(o&&typeof o.sonySelectionFailed==="function")o.sonySelectionFailed(reason);}
   }
  }
 }
 function beginSong(file){
  if(!file||!file.direct||!nativeApp||file!==nativeApp.sonyHandoff||stopped)return false;
  stopObservation();releaseNotice="";endGuide();
  songPicker.active=true;
  return !!songPicker.item&&songPicker.item.start(file.name,file);
 }
 function beginCatalog(file){
  if(stopped||!catalogControls.sourceComponent||!file||file.stream!==true||!nativeApp||nativeApp.sonyCatalogFile!==file||
     nativeApp.sonyHandoff||observation||typeof nativeApp.catalogCurrent!=="function"||
     !nativeApp.catalogCurrent(file)||typeof nativeApp.catalogDispatched!=="function"||
     (songPicker.item&&songPicker.item.busy))return false;
  releaseNotice="";endGuide();songPicker.active=true;
  return !!songPicker.item&&songPicker.item.start(file.name,file);
 }
 // A click only starts an observation. The file reader, PCM owner and
 // original player clock must agree before reporting a Sony session.
 property var observation:null
 function stopObservation(){sessionPoll.stop();observation=null;}
 function observeSelection(file){
  stopObservation();
  if(!file||!file.direct||!(file.ticket>0)||!(file.rate>0)||stopped)return;
  observation={ticket:file.ticket,rate:file.rate,start:Date.now(),prior:null,inflight:false,
               selectHx:nativeApp&&nativeApp.sonySelectHx===true};
  sessionPoll.start();
 }
 function playbackSample(includeEnd,wiredJack){
  var p=player();
  if(!p||!p.enabled||currentDialog())return null;
  var output=p.output_device_connect;
  // 2.02 omits the route on the ordinary cover page. Never substitute
  // the jack for an explicit USB, Bluetooth or unknown firmware route.
  if(output===undefined&&p.objectName==="MusicPlayerDefault"&&(wiredJack===35||wiredJack===44)&&
     p.update_db_counter!==undefined&&p.meta_data&&typeof p.onNotifySeekError==="function"&&
     typeof p.pressed==="function"&&typeof p.released==="function"&&typeof p.playEnded==="function"){
   output=wiredJack;
  }else if([0,1,2].indexOf(output)<0)return null;
  var at=p.currently_playing_time,duration=p.total_playback_time,id=p.entry_id;
  if(typeof at!=="number"||typeof duration!=="number"||!isFinite(at)||!isFinite(duration)||
     !(duration>0&&at>=0&&(at<duration||(includeEnd===true&&at===duration)))||
     !(p.currentry_playtrack_num>=1&&p.currentry_playtrack_num<=p.total_playtrack_num)||
     !((typeof id==="number"&&id>0)||(typeof id==="string"&&id&&id!=="0")))return null;
  return {page:p,id:id,pos:at,duration:duration,track:p.currentry_playtrack_num,tracks:p.total_playtrack_num,output:output};
 }
 // Compiled into the explicit catalog lab only. The normal bundle has
 // no stock transport component and cannot synthesize a player gesture.
 Loader {
  id:catalogControls;visible:false;active:false
  sourceComponent:Component { SonyOnlineControls {} }
 }
 readonly property var catalogControl:catalogControls.item
 function bindCatalogControls(f,v){
  if(stopped||!nativeApp||!catalogControls.sourceComponent||!v||v.confirmed!==true)return;
  catalogControls.active=true;
  if(catalogControl&&!catalogControl.selection)catalogControl.bind(bridge,f,v);
 }
 function retireCatalogControls(){
  if(catalogControl)catalogControl.retire();
  catalogControls.active=false;
 }
 onStoppedChanged:if(stopped)retireCatalogControls()
 function receiveSession(o,code,text,t){
  if(!o||o!==observation)return;
  o.inflight=false;
  if(stopped||!nativeApp||nativeApp.visible||t<o.start||t-o.start>(o.confirmed?45000:24000)){stopObservation();return;}
  var sample=playbackSample(),prev=o.prior,v=null;
  if(code===200&&typeof text==="string"&&text.length<=256)try{v=JSON.parse(text);}catch(e){}
  // File metadata describes the decoder input. Sony can output 4x PCM
  // with HX enabled. Never infer the effect itself from that ratio.
  var sameFamily=v&&(v.rate===o.rate||
      ((o.rate===44100||o.rate===48000)&&v.rate===4*o.rate&&v.bits===32));
  if(!v||v.ticket!==o.ticket||v.match!==true||!sameFamily||typeof v.stream!=="string"||
     !/^[1-9][0-9]{0,19}$/.test(v.stream)||[16,24,32].indexOf(v.bits)<0){
   if(o.confirmed&&v&&v.ticket&&v.ticket!==o.ticket)stopObservation();
   o.prior=null;o.stable=null;return;
  }
  if(o.confirmed){considerHx(o,v,t);return;}
  if(!sample){o.prior=null;return;}
  sample.t=t;sample.rate=v.rate;sample.bits=v.bits;sample.hint=v.hint;sample.stream=v.stream;o.prior=sample;
  if(!prev||sample.page!==prev.page||sample.track!==prev.track||sample.id!==prev.id||
     sample.duration!==prev.duration||sample.output!==prev.output||prev.rate!==sample.rate||prev.bits!==sample.bits||prev.stream!==sample.stream||
     t<=prev.t||t-prev.t>2200||sample.pos<=prev.pos||sample.pos-prev.pos>t-prev.t+1200)return;
  var hint=prev.hint===v.hint&&typeof nativeApp.hxLabel==="function"?nativeApp.hxLabel(v.hint):"";
  releaseNotice="Sony 原厂播放已确认 · 输出 "+(v.rate/1000)+" kHz"+(hint?"\n"+hint:"");
  if(o.selectHx&&hint&&(o.rate===44100||o.rate===48000)){
   observation={confirmed:sample,selectHx:true,start:t,ticket:o.ticket,rate:o.rate,inflight:false};
   releaseNotice+=" · 请打开 HX 页";
  }else stopObservation();
  noticeTimeout.restart();
 }
 Timer {id:sessionPoll;repeat:true;interval:650;onTriggered:{
  var o=bridge.observation,t=Date.now(),host=bridge.nativeApp;
  if(!o||!host||host.visible||bridge.stopped||typeof host.request!=="function"){bridge.stopObservation();return;}
  if(t<o.start||t-o.start>(o.confirmed?45000:24000)){
   bridge.stopObservation();bridge.notifyReleaseFailure(o.confirmed?"未确认 HX 预设，已结束本次选型":"未确认 Sony 播放进度，请查看原厂播放页");return;
  }
  if(o.inflight||host.analysisOpen)return;
  if(o.confirmed&&(!bridge.settingPage||bridge.settingPage.objectName!=="DseeHx")){o.stable=null;return;}
  o.inflight=true;o.sent=t;
  host.request("GET","analysis-sony",null,function(code,text){bridge.receiveSession(o,code,text,Date.now());});
 }}
 // Read the actual, localized radio rows. Never guess a firmware index.
 Loader {
  id:hxRows;visible:false
  active:!!bridge.observation&&!!bridge.observation.confirmed&&!!bridge.settingPage&&
         bridge.settingPage.objectName==="DseeHx"&&bridge.settingPage.is_available_dseehx_custom===true
  sourceComponent:Component {
   Item {
    property alias options:choices
    Repeater {
     id:choices;model:bridge.settingPage?bridge.settingPage.dsee_hx_type_list:null
     delegate:Item {
      readonly property string title:typeof model.label==="string"?model.label:""
      readonly property bool selected:model.check===true
     }
    }
   }
  }
 }
 function hxIndex(rows,mode,current){
  if(!rows||rows.count!==5||typeof mode!=="number"||mode%1||mode<1||mode>5)return -1;
  var names=[["标准","標準","standard"],["女声","女聲","female vocal"],
             ["男声","男聲","male vocal"],["打击乐","打擊樂","percussion"],["弦乐","弦樂","strings"]];
  var seen=0,checked=0,idx=-1;
  for(var i=0;i<5;i++){
   var row=rows.itemAt(i);
   if(!row||!row.title)return -1;
   var label=row.title.trim().toLowerCase(),which=-1;
   for(var j=0;j<5;j++)if(names[j].indexOf(label)>=0)which=j;
   if(which<0||(seen&(1<<which)))return -1;
   seen|=1<<which;
   if(row.selected){if(row.title!==current)return -1;checked++;}
   if(which===mode-1)idx=i;
  }
  return checked===1&&seen===31?idx:-1;
 }
 function considerHx(o,v,t){
  var p=settingPage,c=o.confirmed;
  if(v.stream!==c.stream||v.rate!==c.rate||v.bits!==c.bits||v.hint!==c.hint||!o.selectHx){stopObservation();return;}
  if(!p||p!==centerPage(true)||p.objectName!=="DseeHx"||currentDialog()||nativeApp.analysisOpen||
     p.dsee_hx!==true||p.usb_connect!==false||p.is_source_direct!==false||p.is_clear_audio_plus!==false||
     !p.enabled||p.is_activated===false||p.is_available_dseehx_custom!==true||
     typeof p.dseeHxTypeNameChange!=="function"||!hxRows.item||!lastSetting||
     t<o.sent||t-o.sent>1200||(gesture&&gesture.pressed)){o.stable=null;return;}
  var rows=hxRows.item.options,current=p.dsee_hx_type_name,idx=hxIndex(rows,v.hint,current);
  if(idx<0){o.stable=null;return;}
  var expected=rows.itemAt(idx).title;
  if(o.sentName){
   if(current===o.sentName&&expected===current&&lastSetting==="DSEE HX · "+current){
    stopObservation();notifyReleaseFailure("Sony HX 预设已读回 · "+current);
   }
   return;
  }
  var old=o.stable;
  o.stable={page:p,from:current,to:expected,index:idx,t:t};
  if(!old||old.page!==p||old.from!==current||old.to!==expected||old.index!==idx||
     t-old.t<150||t-old.t>2200||lastSetting!=="DSEE HX · "+current)return;
  if(current===expected){stopObservation();notifyReleaseFailure("Sony HX 已匹配 · "+current);return;}
  o.sentName=expected; // One shot. Only a subsequent readback can confirm it.
  try{p.dseeHxTypeNameChange(idx);}catch(e){stopObservation();notifyReleaseFailure("未确认 HX 设置，已停止选型");}
 }
 function child(p,i){return p&&p.children&&p.children.length>i?p.children[i]:null;}
 function currentDialog(){
  var loader=child(child(child(rootItem,6),0),2);
  return loader&&loader.item&&loader.item.visible?loader.item:null;
 }
 function isPlayer(p){
  return p.is_activated&&p.currently_playing_time!==undefined&&p.total_playback_time!==undefined;
 }
 function isHome(p){
  return p.pageindex!==undefined&&p.icon_list!==undefined&&typeof p.setpageindex==="function";
 }
 function centerPage(forRefresh){
  // Sony keeps neighbouring screens loaded and visible during a swipe.
  // Only the page at the centre of the settled grid owns playback.
  var viewport=child(swipe,0),area=child(viewport,0);
  if(!area||!area.visible||viewport.width<=0||viewport.height<=0||
     area.width!==3*viewport.width||area.height!==3*viewport.height||
     area.x!==-viewport.width||area.y!==-viewport.height||
     (gesture&&gesture.swipeDirection))return null;
  var match=null;
  for(var i=0;i<area.children.length;i++){
   var p=area.children[i].item;
   if(!p||!p.visible||p.opacity!==1||p.x!==viewport.width||p.y!==viewport.height)continue;
   // Sony's title and controls belong to a separate window. Sound settings
   // and other centre pages can be on screen without playback properties.
   var registered=forRefresh&&p.z===2&&p.objectName&&area.cache&&area.cache[p.objectName]===p;
   if(isPlayer(p)||(forRefresh&&isHome(p))||registered){
    if(match&&match!==p)return null;
    match=p;
   }
  }
  return match;
 }
 function player(){return centerPage(false);}
 function spectrumPage(){
  var p=player();
  return p&&typeof p.initializeSpeAnaView==="function"?p:null;
 }
 // On a return swipe the animator ends at 0 or -2W. Sony re-centres
 // the logical grid at -W and repopulates BOTH neighbours. A delayed
 // first refresh can expose the opposite neighbour for several frames.
 property bool sawDirection:false
 property Item settlingGrid:null
 property Item returningGrid:null
 onGestureChanged:if(settlingGrid||returningGrid||sawDirection||handoffGrid)cancelSync()
 function cancelSync(keepHandoff){
  fallback.stop();afterSwipe.stop();watchResize.stop();
  if(!keepHandoff)endHandoff();
  returningGrid=null;settlingGrid=null;sawDirection=false;
 }
 // On this Qt build the render thread can present the Animator endpoint
 // for another frame even after the logical grid has returned to centre.
 // Draw only the centre rectangle in grid-local coordinates for the
 // handoff. Leave the original grid running underneath, including input.
 property Item handoffGrid:null
 function endHandoff(){releaseFrame.stop();handoffGrid=null;}
 function showCenter(area){
  var v=child(swipe,0);
  if(!area||!v||!gesture||gesture.pressed||gesture.swipeDirection||!nativeApp||
     nativeApp.visible||nativeApp.analysisOpen||currentDialog()||area!==motion.pageGrid||
     area!==child(v,0)||!area.visible||!area.cache||v.width!==480||v.height<=0||v.height>800||
     area.width!==3*v.width||area.height!==3*v.height||area.x!==-v.width||area.y!==-v.height||
     area.scale!==1||area.rotation!==0)return false;
  handoffGrid=area;
  releaseFrame.restart();
  return true;
 }
 Timer {id:releaseFrame;interval:112;onTriggered:bridge.endHandoff()}
 Loader {
  id:handoff;objectName:"SonySwipeHandoff"
  parent:bridge.handoffGrid?bridge.handoffGrid.parent:bridge
  z:1;enabled:false;visible:active
  width:active&&parent?parent.width:0;height:active&&parent?parent.height:0
  active:!!bridge.handoffGrid&&!!bridge.gesture&&!bridge.gesture.pressed&&
         !bridge.gesture.swipeDirection&&!!bridge.nativeApp&&!bridge.nativeApp.visible&&
         !bridge.nativeApp.analysisOpen&&bridge.handoffGrid.visible&&
         bridge.handoffGrid.width===1440&&bridge.handoffGrid.height>0&&bridge.handoffGrid.height<=2400
  sourceComponent:Component {
   Rectangle {
    color:"black"
    ShaderEffectSource {
     objectName:"SonyCenterTexture";anchors.fill:parent
     // An empty sourceRect would capture the entire 3x3 grid. Disconnect
     // during reparenting or a zero-size layout instead.
     sourceItem:width===480&&height>0&&height<=800?bridge.handoffGrid:null
     sourceRect:Qt.rect(width,height,width,height)
     textureSize:Qt.size(480,Math.max(1,Math.min(800,height)))
     live:true;hideSource:false;smooth:false
    }
   }
  }
 }
 function armReturn(){
  if(!gesture||gesture.pressed||gesture.swipeDirection||!sawDirection)return;
  returningGrid=motion.pageGrid;
  fallback.restart();
 }
 function invalidateGrid(area){
  area.scale=1.0001;
  area.scale=1;
 }
 // Sony can redeploy all five screens within the same event as the
 // coordinate reset, before the next timer tick. Mark just the grid dirty
 // at that edge. The incoming page need not be bound or activated yet.
 function gridReturned(){
  var area=returningGrid, viewport=child(swipe,0);
  if(!area||!viewport||area.x!==-viewport.width||area.y!==-viewport.height)return;
  returningGrid=null;
  if(showCenter(area))invalidateGrid(area);
 }
 Connections {
  target:bridge.returningGrid
  onXChanged:bridge.gridReturned()
  onYChanged:bridge.gridReturned()
 }
 function queueSync(delay){
  if(!watchResize.running)return;
  afterSwipe.stop();
  afterSwipe.interval=delay;
  afterSwipe.start();
 }
 function scheduleSync(finished){
  var pending=returningGrid;
  cancelSync(finished&&!!handoffGrid);
  if(!gesture)return;
  if(gesture.pressed){sawDirection=true;return;}
  var viewport=child(swipe,0),area=child(viewport,0);
  if(!area||area!==motion.pageGrid||area.width!==3*viewport.width)return;
  settlingGrid=area;
  if(pending===area)returningGrid=area;
  if(finished&&centerPage(true))showCenter(area);
  watchResize.start();
  // Let Sony finish assigning pages in this signal handler. Invalidate
  // at the first animation tick, even when the new page is already loaded.
  queueSync(1);
 }
 function syncDestination(){
  if(!gesture||gesture.pressed||!nativeApp||nativeApp.visible||nativeApp.analysisOpen||
     currentDialog()){cancelSync();return;}
  var area=motion.pageGrid, page=centerPage(true);
  if(!area||area!==settlingGrid||area!==child(child(swipe,0),0)){cancelSync();return;}
  if(!page||area.scale!==1||area.rotation!==0||page.scale!==1||page.rotation!==0){
   queueSync(40);
   return;
  }
  // Never write x/y or redirect a native Animator. Restore scale before
  // scene sync so neither transform is presented at the temporary size.
  returningGrid=null;
  invalidateGrid(area);
  if(isPlayer(page)||isHome(page)){
   page.scale=1.0001;
   page.scale=1;
  }
 }
 // The independent footer may reconfigure the screen height after the
 // animation. Listen only within this transition and coalesce resizes.
 Timer {id:watchResize;interval:620;onTriggered:bridge.cancelSync()}
 Connections {
  target:bridge.settlingGrid
  onHeightChanged:bridge.queueSync(1)
  // A slow loader can reset the grid one turn after finishedAnimation.
  // Wake a pending retry immediately when both coordinates are back.
  onXChanged:bridge.centeredAgain()
  onYChanged:bridge.centeredAgain()
 }
 function centeredAgain(){
  var area=settlingGrid;
  if(!area||!afterSwipe.running||area.x*3!==-area.width||area.y*3!==-area.height)return;
  if(!handoffGrid&&centerPage(true))showCenter(area);
  if(afterSwipe.interval>1)queueSync(1);
 }
 Timer {id:afterSwipe;interval:1;onTriggered:bridge.syncDestination()}
 // Cancelled fades can reset direction without a finishedAnimation.
 Timer {id:fallback;interval:330;onTriggered:bridge.scheduleSync()}
 Connections {
  target:bridge.gesture
  ignoreUnknownSignals:true
  onPressedChanged:{
   if(bridge.gesture&&bridge.gesture.pressed){bridge.cancelSync();bridge.deadline=0;}
   else bridge.armReturn();
  }
  onSwipeDirectionChanged:{
   if(bridge.gesture&&bridge.gesture.swipeDirection){
    bridge.cancelSync();bridge.sawDirection=true;
   }else bridge.armReturn();
  }
  onFinishedAnimation:bridge.scheduleSync(true)
 }
 Connections {
  target:bridge.nativeApp
  onVisibleChanged:if(bridge.nativeApp&&bridge.nativeApp.visible&&bridge.guideName)bridge.endGuide()
  onAnalysisOpenChanged:if(bridge.nativeApp&&!bridge.nativeApp.analysisOpen&&bridge.nativeApp.analysisSony===bridge){
   bridge.resetMeter();
   bridge.scheduleSync();
  }
 }
 function option(d){
  if(!d||typeof d.selected!=="function"||typeof d.accepted!=="function")return null;
  var title=false,other=false,choice=null,budget=350;
  function scan(o,button,depth){
   if(!o||!o.visible||o===entry||depth>15||--budget<0)return;
   if(typeof o.clicked==="function"&&o.checked!==undefined)button=o;
   var label=String(o.firstLine||o.text||"").replace(/\s+/g,"");
   if(/更改播放画面|更改播放畫面|变更播放画面|變更播放畫面|changeplaybackscreen|再生画面の変更/i.test(label))title=true;
   if(button&&/电平表|電平表|电平计|電平計|levelmeter|レベルメーター|VU表/i.test(label))other=true;
   if(button&&button.enabled&&/频谱|頻譜|spectrum|スペクトラム/i.test(label))choice=button;
   var kids=o.children||[];
   for(var i=0;i<kids.length&&budget>0;i++)scan(kids[i],button,depth+1);
  }
  scan(child(d,0),null,0);
  return (title||other)?choice:null;
 }
 // A menu reports the switch the user selected, never DSP execution.
 // Read only the registered centre page. The model initializes after the
 // first frame, so require two settled observations of this same object.
 property Item settingPage:null
 property string settingCandidate:""
 property string lastSetting:""
 property double lastSettingAt:0
 function recentSetting(t){
  return !stopped&&lastSetting&&t>=lastSettingAt&&t-lastSettingAt<forgetSetting.interval?lastSetting:"";
 }
 property double settingAt:0
 Timer {id:forgetSetting;interval:180000;onTriggered:bridge.lastSetting=""}
 function readSetting(t){
  var p=centerPage(true);
  var hx=p&&p.objectName==="DseeHx";
  if(!p||(!hx&&p.objectName!=="SoundEnhancementSetting")){
   settingPage=null;settingCandidate="";settingAt=0;
   if(p&&(p.objectName==="DseeAi"||p.objectName==="DseeHx"))lastSetting="";
   return;
  }
  var ai=hx?false:p.has_feature_dsee_ai,value=hx?p.dsee_hx:ai?p.is_dsee_ai_on:p.dsee_hx_enabled;
  if(typeof ai!=="boolean"||typeof value!=="boolean"||p.usb_connect!==false||
     p.is_source_direct===true||p.is_clear_audio_plus===true||
     !p.enabled||p.is_activated===false||typeof p[hx?"dseeHxChange":ai?"selectDseeAi":"goToDseeHx"]!=="function"||
     (hx&&(p.is_source_direct!==false||p.is_clear_audio_plus!==false))){
   settingPage=null;settingCandidate="";lastSetting="";return;
  }
  var label=(ai?"DSEE AI":"DSEE HX")+(value?" · 开":" · 关");
  var preset=hx?p.dsee_hx_type_name:p.dsee_hx_type;
  if(!ai&&value&&typeof preset==="string"&&preset.length>0&&
     preset.length<=32&&!/[\x00-\x1f]/.test(preset))
    label="DSEE HX · "+preset;
  if(p!==settingPage||label!==settingCandidate||t<settingAt||t-settingAt>1000){
   settingPage=p;settingCandidate=label;settingAt=t;lastSetting="";
  }else if(t-settingAt>=150){
   lastSettingAt=t;lastSetting=label;settingAt=t;forgetSetting.restart();
  }
 }
 // A Sony row number belongs to one live folder model, never to a cloud
 // song ID. Keep the filename as a manual guide if any evidence is missing.
 property string guideName:""
 property double guideUntil:0
 property Item guidePage:null
 property int guideDepth:0
 property int guideNext:0
 property double guideTapAt:0
 property var guideSeen:null
 property var guideReady:null
 readonly property string memoryIcon:"qrc:/common/ic_music_library_list_storage_internal_memory.png"
 function endGuide(){
  selectHit.pending=null;
  guideExpiry.stop();guideName="";guideUntil=0;guidePage=null;
  guideDepth=0;guideNext=0;guideTapAt=0;guideSeen=null;guideReady=null;
 }
 function guideSonyFile(fileName){
  endGuide();
  if(stopped||typeof fileName!=="string"||fileName.length>=240||
     !/^.+\.(mp3|flac)$/.test(fileName)||/^[. ]|[\\/:*?"<>|\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]/.test(fileName))return false;
  guideName=fileName;guideUntil=Date.now()+180000;guideExpiry.start();return true;
 }
 Timer {id:guideExpiry;interval:180000;onTriggered:bridge.endGuide()}
 function currentFolder(){
  if(stopped||!nativeApp||nativeApp.visible||nativeApp.analysisOpen||currentDialog()||
     handoffGrid||settlingGrid||(gesture&&(gesture.pressed||gesture.swipeDirection)))return null;
  var p=centerPage(true);
  if(!p||!p.enabled||p.is_activated===false||p.rotation!==0||p.scale!==1||
     p.width!==480||p.height<200||p.state!=="DataExists"||!p.list||
     !/^(First|Second|Third|Fourth|Fifth|Sixth|Seventh|Eighth)LayerFolderList$/.test(p.objectName)||
     typeof p.touchListAt!=="function"||typeof p.createContextMenu!=="function"||
     typeof p.setScrollPositionResume!=="function"||p.storage_icon_path!==memoryIcon)return null;
  return p;
 }
 // Observe the user's own taps. An unrelated folder named NetEase on a
 // card, a resumed page or a skipped level cannot establish this path.
 Connections {
  target:bridge.guidePage
  onTouchListAt:{
   var p=bridge.guidePage;
   bridge.guideNext=0;
   if(!p||p.storage_icon_path!==bridge.memoryIcon)return;
   if(bridge.guideDepth===1&&item_text==="MUSIC")bridge.guideNext=2;
   if(bridge.guideDepth===2&&p.title==="MUSIC"&&item_text==="NetEase")bridge.guideNext=3;
   bridge.guideTapAt=Date.now();
   if(bridge.guideDepth===3)bridge.endGuide();
  }
 }
 function findGuideRow(p,t){
  if(!p||p!==guidePage||guideDepth!==3||p.title!=="NetEase"||
     p.objectName!=="ThirdLayerFolderList"||p.storage_icon_path!==memoryIcon||
     p.update_db_counter===undefined||p.update_db_counter===null)return null;
  var view=null;
  for(var i=0;i<p.children.length;i++){
   var v=p.children[i];
   if(v.model!==p.list||typeof v.indexAt!=="function"||typeof v.itemAt!=="function")continue;
   if(view)return null;
   view=v;
  }
  if(!view||!view.visible||!view.enabled||view.opacity!==1||view.moving||view.dragging||
     view.flicking||view.count<1||view.count>16||view.y<88)return null;
  // Only inspect already instantiated 85px rows. Never scroll, populate
  // delegates, or infer uniqueness from the visible portion of a big list.
  var match=null;
  for(i=0;i<view.count;i++){
   var y=view.originY+85*i+42,row=view.itemAt(8,y),label=child(row,1);
   if(!row||!row.enabled||row.height!==85||view.indexAt(8,y)!==i||
      !label||label.is_show!==true||label.is_exist_contents_cache!==true||
      label.is_pressed!==false||typeof label.item_text!=="string"||!label.item_text)return null;
   if(label.item_text!==guideName)continue;
   if(match||!row.visible||row.opacity!==1||!label.visible||!label.enabled||label.opacity!==1||
      row.y<view.contentY||row.y+row.height>view.contentY+view.height)return null;
   match={page:p,view:view,model:p.list,count:view.count,row:row,index:i,offset:view.contentY,
          name:guideName,revision:p.update_db_counter,at:t};
  }
  return match;
 }
 function sameGuide(a,b){
  return !!a&&!!b&&a.page===b.page&&a.view===b.view&&a.model===b.model&&a.count===b.count&&
         a.row===b.row&&a.index===b.index&&a.offset===b.offset&&a.name===b.name&&a.revision===b.revision;
 }
 function refreshGuide(t){
  if(!guideName)return;
  if(t>=guideUntil||t<guideUntil-180000){endGuide();return;}
  var p=currentFolder();
  if(p!==guidePage){
   guideDepth=0;guideSeen=null;guideReady=null;guidePage=p;
   if(p){
    if(p.objectName==="FirstLayerFolderList")guideDepth=1;
    else if(t>=guideTapAt&&t-guideTapAt<2500){
     if(guideNext===2&&p.objectName==="SecondLayerFolderList"&&p.title==="MUSIC")guideDepth=2;
     if(guideNext===3&&p.objectName==="ThirdLayerFolderList"&&p.title==="NetEase")guideDepth=3;
    }
    guideNext=0;
   }
  }
  var item=findGuideRow(p,t);
  if(!sameGuide(item,guideSeen)||t<guideSeen.at||t-guideSeen.at>1000){
   guideReady=null;guideSeen=item;
  }else if(t-guideSeen.at>=150){
   guideReady=guideSeen;guideSeen.at=t;
  }
 }
 Rectangle {
  id:guide;objectName:"SonyFolderGuide";z:10;width:480;height:88
  parent:bridge.guidePage||bridge
  visible:!!bridge.guidePage&&!!bridge.guideName&&!!bridge.nativeApp&&!bridge.nativeApp.visible&&
          !bridge.nativeApp.analysisOpen&&bridge.guidePage.state==="DataExists"&&
          bridge.guidePage.storage_icon_path===bridge.memoryIcon&&
          (bridge.guideDepth===1||bridge.guidePage.title==="MUSIC"||bridge.guidePage.title==="NetEase")
  color:"#202225"
  Text {
   x:14;y:10;color:"#ffaf75";font.pixelSize:18
   text:bridge.guideReady?"NetEase · 已匹配完整文件名":
        bridge.guideDepth===1?"内部存储器 · 请进入 MUSIC":
        bridge.guideDepth===2?"MUSIC · 请进入 NetEase":"请在 MUSIC / NetEase 选择同名文件"
  }
  Text {
   x:14;y:41;width:choose.visible?296:386;color:"white";font.pixelSize:22
   textFormat:Text.PlainText;text:bridge.guideName;elide:Text.ElideMiddle
  }
  Rectangle {
   id:choose;x:320;y:12;width:90;height:64;radius:10
   visible:!!bridge.guideReady;color:selectHit.pressed?"#a54c11":"#ef792c"
   Text {anchors.centerIn:parent;text:"选歌";color:"white";font.pixelSize:22}
   MouseArea {
    id:selectHit;objectName:"SonySelectFile";anchors.fill:parent
    property var pending:null
    onPressed:pending=bridge.guideReady
    onCanceled:pending=null
    onClicked:{
     var before=pending,t=Date.now();pending=null;
     if(!before||before!==bridge.guideReady||t<before.at||t-before.at>750||t>=bridge.guideUntil||
        !bridge.sameGuide(before,bridge.findGuideRow(bridge.currentFolder(),t))){
      bridge.refreshGuide(t);return;
     }
     bridge.endGuide();
     before.page.touchListAt(before.index,before.name);
    }
   }
  }
  MouseArea {
   objectName:"SonyGuideClose";x:412;width:68;height:88;onClicked:bridge.endGuide()
   Text {anchors.centerIn:parent;color:"white";text:"×";font.pixelSize:34}
  }
 }
 function refresh(){
  if(guideName)refreshGuide(Date.now());
  if(stopped||!nativeApp||nativeApp.visible){panel=null;deadline=0;return;}
  var d=currentDialog();
  if(!d&&!nativeApp.analysisOpen&&!deadline)readSetting(Date.now());
  if(deadline){
   panel=null;
   if(Date.now()>deadline){deadline=0;return;}
   if(!d&&spectrumPage()){
    deadline=0;resetMeter();
    nativeApp.openAnalyzer(bridge);
   }
   return;
  }
  if(nativeApp.analysisOpen){
   panel=null;
   if(nativeApp.analysisSony===bridge&&!spectrumPage())nativeApp.closeAnalyzer();
   return;
  }
  panel=d&&player()&&option(d)?child(d,0):null;
 }
 function activate(){
  var d=currentDialog(),button=option(d);
  if(!nativeApp||nativeApp.analysisOpen||!player()||!button||child(d,0)!==panel)return;
  deadline=Date.now()+2400;panel=null;
  button.clicked();
 }
 function locate(o,depth){
  if(!o||!o.visible||depth>8)return null;
  if(o.spectrumIndexList&&o.peakholdIndexList)return o;
  var k=o.children||[];
  for(var i=0;i<k.length;i++){var result=locate(k[i],depth+1);if(result)return result;}
  return null;
 }
 function sample(){
  var p=spectrumPage();
  if(!p)return {live:false};
  var out=p.output_device_connect,t=Date.now(),meta=p.meta_data||{};
  var key=String(p.entry_id)+"/"+String(p.currentry_playtrack_num)+"/"+String(out);
  var at=Number(p.currently_playing_time),duration=Number(p.total_playback_time);
  if(p!==meterPage||key!==track||at<lastTime||lastTime>=0&&at-lastTime>3000){
   resetMeter();track=key;meterPage=p;epoch++;
  }
  if(lastTime!==at){lastTime=at;changed=t;}
  var d={live:false,series:key+"/"+epoch,stamp:t,seq:++serial,
         output:out===3?"usb":out===4?"sony-bluetooth":"",
         title:String(meta.play_title||"").slice(0,100),artist:String(meta.artist_name||"").slice(0,80),
         hires:!!meta.is_high_resolution,trackNo:p.currentry_playtrack_num,tracks:p.total_playtrack_num};
  if(duration>0&&at>=0){d.elapsed=Math.min(at,duration);d.duration=duration;}
  if(out===3||out===4){meter=null;d.hint="Sony 当前输出未提供频谱";return d;}
  if((!meter||!meter.visible)&&t>=nextLookup){meter=locate(p,0);nextLookup=t+300;}
  d.hint="等待 Sony 原生频谱";
  if(!meter||!meter.visible||t-changed>2200)return d;
  var a=meter.spectrumIndexList,h=meter.peakholdIndexList;
  if(!a||a.length!==12||!h||h.length!==12)return d;
  var m=[],peak=[],max=0,held=0,active=0;
  for(var i=0;i<12;i++){
   var v=a[i],k=h[i];
   var current=typeof v==="number"&&v>=0&&v<=30?31-v:0;
   var high=typeof k==="number"&&k>=0&&k<=30?31-k:0;
   if(current)active++;
   max=Math.max(max,current);held=Math.max(held,high);
   m.push(current/31);peak.push(high/31);
  }
  if(!active)return d;
  d.live=true;d.mono=m;d.hold=peak;d.maxStep=max;d.heldStep=held;d.bands=active;
  d.hint=d.title?(d.title+(d.artist?"  /  "+d.artist:"")):"Sony 原生频谱 · 31 级";
  return d;
 }
 function uninstall(){stopObservation();if(songPicker.item)songPicker.item.cancel();songPicker.active=false;endGuide();cancelSync();resetMeter();stopped=true;panel=null;deadline=0;if(nativeApp&&nativeApp.analysisSony===bridge)nativeApp.closeAnalyzer();}
 Timer {interval:250;repeat:true;running:!bridge.stopped&&!!bridge.rootItem&&!!bridge.nativeApp&&!bridge.nativeApp.visible;onTriggered:bridge.refresh()}
 Rectangle {
  id:entry;objectName:"SonyAnalysisAction"
  parent:bridge.panel||bridge
  visible:!!bridge.panel
  x:0;y:parent.height+2;width:parent.width;height:78;z:10
  color:tap.pressed?"#4c4c4c":"#242424";radius:4
  Text {x:20;anchors.verticalCenter:parent.verticalCenter;text:"分析";color:"white";font.pixelSize:24;font.family:bridge.nativeApp?bridge.nativeApp.uiFont:"sans-serif"}
  Row {x:parent.width-62;y:23;spacing:4
   Repeater {model:[16,28,22,12]
    Rectangle {width:4;height:modelData;y:(30-height)/2;color:"#ff742c"}
   }
  }
  MouseArea {id:tap;anchors.fill:parent;onClicked:bridge.activate()}
 }
}
