// SPDX-License-Identifier: MIT
// Lab only. This component never starts a queue. Bind exactly once after
// the host has correlated the actual stock stream with this selection.
import QtQuick 2.3
Item {
 id:driver
 visible:false
 property var owner:null
 property var host:null
 property var selection:null
 property var check:null
 property var step:null
 property double suppressEndUntil:0
 property int serial:0
 property int route:-1
 property string key:""
 readonly property bool playing:!!link.controls&&!!link.controls.properties&&link.controls.properties.playState===true
 readonly property bool bound:selection!==null&&(link.phase==="ready"||link.phase==="pending")
 SonyPlaybackSession {
  id:link
  onCommandCompleted:if(result.result==="error"){driver.clearStep();driver.warn();}
 }
 Timer {id:expiry;interval:4000;onTriggered:{driver.clearStep();driver.warn();}}
 Connections {
  target:link.playerPage
  ignoreUnknownSignals:true
  onPressed:driver.suppressEnd()
  onReleased:driver.suppressEnd()
  onPlayEnded:driver.endSignal()
 }
 function clearStep(){
  expiry.stop();
  if(step&&check&&check.step===step)check=null;
  step=null;
 }
 function beginStep(op){
  step={op:op,since:Date.now(),mode:host.playMode,viewEpoch:host.catalogViewEpoch,
        revision:host.sessionData.queueRevision,index:host.player.index};
  expiry.restart();
 }
 function sameStep(s){
  return !!(host&&s===step&&s.mode===host.playMode&&s.viewEpoch===host.catalogViewEpoch&&
            selection&&host.catalogTarget===selection.id&&
            s.revision===host.sessionData.queueRevision&&s.index===host.player.index);
 }
 function suppressEnd(){
  suppressEndUntil=Date.now()+2500;
  if(step&&step.op===6)clearStep();
 }
 function endSignal(){
  // Sony's slider may also signal its maximum during a drag. It is
  // only a candidate. A later idle clock and host proof are mandatory.
  if(!selection||!host||host.catalogTarget!==selection.id||!bound||check||step||link.phase!=="ready"||Date.now()<suppressEndUntil||
     !link.playerPage||link.playerPage.currently_playing_time!==selection.durationMs||
     String(link.playerPage.entry_id)!==String(selection.entry)||!owner||owner.player()!==link.playerPage)return;
  beginStep(6);
 }
 function afterClock(v){
  if(!step||step.sent||check||!selection)return;
  var f=selection,age=Date.now()-step.since;
  if(age<0||age>4000||!sameStep(step)){clearStep();return;}
  if(link.phase==="pending")return;
  if(!ready(f,v)){clearStep();warn();return;}
  if(playing||!v.idle||v.moving)return;
  if(step.op===6&&(!v.atEnd||v.position!==f.durationMs||
     link.playerPage.currently_playing_time!==f.durationMs||Date.now()<suppressEndUntil))return;
  var sent=step;sent.sent=true;
  host.request("POST","sony-step",{ticket:f.ticket,challenge:v.challenge,entry:f.entry,
   revision:f.revision,route:route,operation:sent.op},function(code){
    if(step!==sent)return;
    if(code!==202){clearStep();warn();return;}
    expiry.stop();host.showToast("正在等待 Sony 释放音频");
   });
 }
 function warn(){
  if(host&&host.visible&&host.dispatchedCatalog===selection)host.showToast("Sony 未确认操作，请检查原厂播放页")
 }
 // PlayerWindow has a single BasicPlayerControls child bound to the same
 // properties object. Do not search delegates or the Remix overlay.
 function findControls(){
  if(!owner||!owner.rootItem)return null;
  var queue=[owner.rootItem],depth=[0],found=null;
  for(var i=0;i<queue.length;i++){
   var w=queue[i];
   if(!w||w===owner.swipe||w===owner||w===host||!w.visible||w.opacity!==1)continue;
   var props=w.basicPlayerControls;
   if(props&&w.navigationBar){
    if(!w.enabled||typeof props.playState!=="boolean"||props.playerButtonEnabled!==true)return null;
    var match=null;
    for(var j=0;j<w.children.length;j++){
     var child=w.children[j];
     if(child.properties!==props||typeof child.playButtonClicked!=="function")continue;
     if(found||match||!child.visible||!child.enabled||child.opacity!==1)return null;
     match=child;
    }
    if(!match)return null;
    found=match;continue;
   }
   if(depth[i]>=5)continue;
   for(var k=0;k<w.children.length;k++){
    if(queue.length>=220)return null;
    queue.push(w.children[k]);depth.push(depth[i]+1);
   }
  }
  return found;
 }
 function current(f,v){
  if(!host||!owner||owner.stopped||owner.nativeApp!==host||host.dispatchedCatalog!==f||
     !f||!v||host.catalogObservation!==v||!host.catalogIdentity(f,v)||!v.matched||
     !host.visible||host.closing||host.pending||host.requestedOutput||host.sessionData.pcm4Open!==false||
     host.player.running!==false||host.sessionData.downloadRecovering||
     owner.currentDialog()||(owner.gesture&&(owner.gesture.pressed||owner.gesture.swipeDirection)))return null;
  var a=host.catalogSample(owner,f,v,true);
  if(!a||!a.page||!a.page.enabled||a.page.is_activated!==true||String(a.id)!==String(f.entry)||
     a.duration!==f.durationMs||a.track!==1||a.tracks!==1||
     !(a.pos>=0&&a.pos<=a.duration))return null;
  return a;
 }
 function bind(b,f,v){
  if(selection||!b||!b.nativeApp||!v||v.confirmed!==true||v.moving!==true||!(v.rate>0))return false;
  owner=b;host=b.nativeApp;
  var sample=current(f,v),controls=sample?findControls():null;
  if(!controls||controls.properties.playState!==true)return false;
  key=f.folder+"_"+f.ticket+"_"+f.entry;
  route=sample.output;link.playerPage=sample.page;link.controls=controls;
  if(!link.acquire(key,host.sessionData.pcm4Open===false&&host.player.running===false,
                   v.confirmed===true,host.wiredSelected&&host.sessionData.audioOutput===f.output))return false;
  selection=f;return true;
 }
 function ready(f,v){
  var sample=current(f,v);
  return !!(sample&&selection===f&&link.phase==="ready"&&sample.output===route&&
            sample.page===link.playerPage&&link.controls&&findControls()===link.controls);
 }
 function submit(cmd,value){
  var f=selection,v=host&&host.catalogObservation;
  if(check||step||!ready(f,v))return false;
  if(cmd==="next"||cmd==="previous"){
   if(host.catalogTarget!==f.id)return false;
   var p=host.player,count=p.catalogTotal>0?p.catalogTotal:host.sessionData.queue&&host.sessionData.queue.length;
   var at=p.catalogTotal>0?p.catalogIndex:p.index;
   if(cmd==="next"&&host.playMode!=="shuffle"&&count>0&&at+1>=count){host.showToast("已是最后一首");return true;}
   beginStep(cmd==="next"?4:5);
   if(!playing)return true;
   cmd="toggle";
  }
  if(cmd!=="toggle"&&cmd!=="seek")return false;
  suppressEnd();
  var action=cmd==="seek"?"seek":playing?"pause":"play";
  if(action==="seek"&&(!link.integer(value)||value<0||value>=f.durationMs))return false;
  var ask={at:Date.now(),playing:playing,step:step};
  check=ask;
  host.request("POST","sony-control-check",{ticket:f.ticket,challenge:v.challenge,entry:f.entry,
   revision:f.revision,route:route,operation:action==="pause"?1:action==="play"?2:3},function(code){
    if(check!==ask)return;
    check=null;
    var elapsed=Date.now()-ask.at;
    if(code!==202||elapsed<0||elapsed>350||(ask.step&&!sameStep(ask.step))||
       !ready(f,v)||playing!==ask.playing){clearStep();warn();return;}
    var result=link.request({protocol:1,session:key,id:++serial,command:action,position_ms:value});
    if(result.result==="error"){clearStep();warn();}
   });
  return true;
 }
 function retire(){check=null;clearStep();selection=null;link.revoke();owner=null;host=null;}
}
