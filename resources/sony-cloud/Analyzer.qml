// SPDX-License-Identifier: MIT
import QtQuick 2.3
import "AnalyzerDraw.js" as Plot
Rectangle {
 id:instrument
 objectName:"AudioAnalyzer"
 width:480;height:800;color:"#060606";clip:true
 property var host:null
 property var sony:null
 property string face:host?host.uiFont:"sans-serif"
 property string mono:Qt.platform.os==="windows"?"Consolas":instrument.face
 property color ink:"#f5f4ef"
 property color accent:"#ff742c"
 property int tab:0
 property bool hold:false
 property bool enlarged:false
 property var sample:({})
 property var history:[]
 property real historyStart:-1
 property int historyRow:-1
 property int advance:0
 property var traces:[]
 property var trend:[]
 property var peaks:[]
 property int revision:0
 property int generation:0
 property bool busy:false
 property bool probing:false
 // Keep proof separate from the meter. It expires even if polling stops.
 property var verifiedOutput:null
 readonly property string confirmedHint:verifiedOutput&&verifiedOutput.match===true&&host&&typeof host.hxLabel==="function"?host.hxLabel(verifiedOutput.hint):""
 property var outputRequest:null
 property string outputSeries:""
 property real previousElapsed:-1
 function resetOutput(){
  outputExpiry.stop();outputRequest=null;verifiedOutput=null;previousElapsed=-1;outputSeries="";
 }
 function outputReply(code,text,series,previous){
  verifiedOutput=null;
  if(!sony||!canSample||screenOff||hold||tab!==2||code!==200||text.length>144||
     !series||series!==sample.series||sample.output||previous<0||
     !(sample.elapsed>previous&&sample.elapsed-previous<3000))return;
  try{
   var reading=JSON.parse(text);
   if([32000,44100,48000,88200,96000,176400,192000].indexOf(reading.rate)<0||
      [16,24,32].indexOf(reading.bits)<0)return;
   verifiedOutput=reading;outputExpiry.restart();
  }catch(e){}
 }
 Timer {id:outputExpiry;interval:2200;onTriggered:instrument.resetOutput()}
 onSuspendedChanged:if(suspended)resetOutput()
 onHoldChanged:if(hold)resetOutput()
 property bool screenOff:false
 property bool gpuFailed:false
 property int pressure:0
 property bool admitted:!host||!host.api
 property int systemCpu:-1
 property int memoryKiB:-1
 property int swapKiB:-1
 property int swapUsedKiB:-1
 property string sampleReason:""
 function measuredKiB(value){
  return typeof value==="number"&&isFinite(value)&&value>=0&&value<=1048576&&Math.floor(value)===value?value:-1;
 }
 readonly property string memoryHint:(memoryKiB>=0?"可用约 "+(memoryKiB/1024).toFixed(1)+" MiB":"内存读数未知")+
  (swapKiB>0?" · SWAP "+(swapUsedKiB/1024).toFixed(1)+"/"+(swapKiB/1024).toFixed(1)+" MiB":
   swapKiB===0?" · SWAP 未启用":" · SWAP 未确认")
 readonly property string idleHint:sampleReason==="paused"?"播放已暂停":sampleReason==="buffering"?"等待歌曲缓冲":
  sampleReason==="seeking"?"正在定位播放进度":sampleReason==="source"?"等待分析音频输入":
  sampleReason==="signal"||sampleReason==="transport"?"等待新采样 · 非内存不足判定":"等待播放信号"
 property int direction:1
 property real transitionPhase:1
 property real drag:0
 property int lastTab:-1
 property real lastStamp:0
 property int bandDuration:90
 // Sampling the waterfall does not require keeping a graph or metric
 // canvases alive. Other tabs never renew the PCM lease in this mode.
 readonly property bool critical:pressure===2
 readonly property bool waterOnly:critical||screenOff
 readonly property bool canSample:admitted&&(!waterOnly||tab===0)
 readonly property bool suspended:!canSample||screenOff
 readonly property bool compact:pressure>0
 readonly property int cadence:compact||screenOff||tab===2?125:sony?33:66
 // Qt 5.3 may deliver queued paint callbacks after a Loader has removed
 // a graph. The Sony overlay and the cloud panel have different parents.
 function canvasReady(canvas){
  if(!canvas||!canvas.visible||!canvas.available||!instrument.visible||instrument.screenOff)return false;
  var owner=instrument.host,loader=instrument.parent;
  if(!owner||!owner.parent||!owner.analysisOpen||owner.analysisSony!==instrument.sony||
     !loader||!loader.active||loader.item!==instrument||
     loader.parent!==(instrument.sony?owner.parent:owner))return false;
  for(var p=canvas.parent,depth=0;p&&depth<16;p=p.parent,depth++){
   if(p===instrument)return true;
  }
  return false;
 }
 function context2d(canvas){
  return canvasReady(canvas)?canvas.getContext("2d"):null;
 }
 function probe(){
  if(!visible||probing||!host||!host.api)return;
  probing=true;host.fetchAnalysis(instrument,tab,true);
  if(sony&&tab===2&&!hold&&canSample&&!screenOff&&!sample.output&&sample.series&&
     typeof sample.elapsed==="number"&&typeof host.fetchSonyOutput==="function"){
   var prior=sample.series===outputSeries?previousElapsed:-1;
   previousElapsed=sample.elapsed;outputSeries=sample.series;
   host.fetchSonyOutput(instrument,outputSeries,prior);
  }
 }
 function healthReply(code,text){
  probing=false;
  var d={};
  if(code===200&&text.length<=320){try{d=JSON.parse(text)||{};}catch(e){}}
  memoryKiB=measuredKiB(d.memKiB);swapKiB=measuredKiB(d.swapKiB);swapUsedKiB=measuredKiB(d.usedKiB);
  if(swapKiB<0||swapUsedKiB<0||swapUsedKiB>swapKiB){swapKiB=-1;swapUsedKiB=-1;}
  if(d.pressure===0||d.pressure===1||d.pressure===2){
   screenOff=d.dark===true;pressure=d.pressure;admitted=true;
   if(d.cpu>=0&&d.cpu<=100)systemCpu=d.cpu;
  }else if(pressure<2){pressure=1;admitted=true;}
 }
 onPressureChanged:{
  if(pressure>0){slide.stop();transitionPhase=1;drag=0;enlarged=false;traces=[];}
 }
 onWaterOnlyChanged:if(waterOnly){
  slide.stop();transitionPhase=1;drag=0;enlarged=false;
  traces=[];trend=[];peaks=[];
 }
 Timer {interval:1000;repeat:true;running:instrument.visible&&!!instrument.host&&!!instrument.host.api;triggeredOnStart:true;onTriggered:instrument.probe()}
 property real seen:0
 signal dismissed()
 readonly property bool live:!!sample.live
 readonly property bool empty:!live&&!history.length
 readonly property var names:sony?["SPECTRUM","PEAK HOLD","SIGNAL"]:["SPECTRUM","STEREO","SIGNAL"]
 readonly property var captions:sony?
  (tab===0?["当前最高   /31","峰值保持   /31","活跃频段   /12","播放进度   %"]:
   tab===1?["当前最高   /31","峰值保持   /31"]:["当前曲序","总曲数","CPU   %","播放进度   %"]):tab===0?["响度   LUFS","真峰值   dBTP","速度   BPM","调性   KEY"]:
                                tab===1?["相关性   CORR","宽度   WIDTH"]:["码率   kbps","缓冲   s","CPU   %","中断   DROP"]
 function val(n,precision){return typeof n==="number"&&isFinite(n)?n.toFixed(precision):"--";}
 function value(index){
  var d=sample;
  if(sony){
   var pct=d.duration?100*d.elapsed/d.duration:undefined;
   return val((tab===2?[d.trackNo,d.tracks,systemCpu>=0?systemCpu:undefined,pct]:[d.maxStep,d.heldStep,d.bands,pct])[index],0);
  }
  if(tab===0){
   if(index===0)return val(d.lufs,1);
   if(index===1)return val(d.peak,1);
   if(index===2)return val(d.bpm,0);
   var k=d.key;
   return typeof k==="number"&&k>=0&&k<24?
    ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"][k%12]+(k>11?"m":""):"--";
  }
  if(tab===1)return index===0?((d.corr>0?"+":"")+val(d.corr,2)):(typeof d.width==="number"?val(d.width,0)+"%":"--");
  if(index===3)return typeof d.drops!=="number"?"--":("00"+Math.min(999,d.drops)).slice(-3);
  return val([d.kbps,d.buffer,d.cpu][index],index===1?1:0);
 }
 function route(){
  var r=sample.output;
  return r==="balanced"?["BALANCED","4.4 mm"]:r==="wired"?["WIRED","3.5 mm"]:
   r==="sony-bluetooth"?["BLUETOOTH","Sony"]:r==="pan-bluetooth"?["BLUETOOTH","PAN"]:
   r==="usb"?["USB","DAC"]:["--",""];
 }
 function sampleRate(rate){
  return typeof rate==="number"&&rate>=8000&&rate<=384000?Number((rate/1000).toFixed(3))+" kHz":"";
 }
 function leadText(d){
  if(onlineClock){
   var prefix=host.player.received,total=host.player.total;
   if(!(typeof prefix==="number"&&typeof total==="number"&&prefix>=0&&prefix<=total&&total>0&&total<=536870912))return "连续前缀  —";
   if(onlineClock.completeFile&&prefix===total)return "完整文件  "+(total/1048576).toFixed(2)+" MiB";
   return "连续前缀  "+(prefix/1048576).toFixed(2)+" / "+(total/1048576).toFixed(2)+" MiB";
  }
  if(d.offline===true)return "本地缓存";
  var b=d.leadBytes;
  if(typeof b!=="number"||!(b>=0&&b<=536870912))return "连续分片  —";
  return "连续分片  "+(b>=1048576?(b/1048576).toFixed(2)+" MiB":b>=1024?(b/1024).toFixed(1)+" KiB":b+" B");
 }
 readonly property var onlineClock:!sony&&host&&host.catalogObservation?host.catalogObservation:null
 readonly property bool onlineMoving:!!onlineClock&&onlineClock.matched===true&&onlineClock.moving===true
 readonly property bool onlineVerified:onlineMoving&&onlineClock.confirmed===true&&onlineClock.sharedPcm!==true
 readonly property bool sharedOutput:onlineMoving&&onlineClock.sharedPcm===true&&onlineClock.confirmed!==true
 // A recent Sony menu reading is not proof of processing on this track.
 readonly property string onlineSetting:{
  var bridge=onlineVerified&&host?host["shellAnalyzer"]:null;
  return bridge&&bridge.nativeApp===host&&typeof bridge.recentSetting==="function"?bridge.recentSetting(Date.now()):"";
 }
 readonly property string effectStatus:sony
  ?(sony.lastSetting?"上次设置  "+sony.lastSetting:"DSEE  ·  状态未知")
  :(live&&(sample.decoder==="sony-library"||sample.decoder==="software")?"DSEE  ·  未接入":"DSEE  ·  未确认")
 readonly property string outputJack:verifiedOutput?(verifiedOutput.jack===35?"3.5 mm":verifiedOutput.jack===44?"4.4 mm":""):""
 function details(i){
  var d=sample;
  if(onlineClock){
   if(i===0)return [host.dispatchedCatalog.name==="track.flac"?"FLAC":"MP3",onlineClock.completeFile?"完整文件":"在线分片"];
   if(i===1&&sharedOutput)return ["解码待核实","共享进程读取"];
   if(i===1)return onlineVerified?["Sony 原厂播放","已核对读取"]:["待核实",onlineClock.moving?"进度前进":"等待时钟"];
   if(i===2)return onlineVerified||sharedOutput?["SoundService",sampleRate(onlineClock.rate)]:["未核实",""];
   return [host.dispatchedCatalog.output==="balanced"?"4.4 mm":"3.5 mm",onlineSetting?"DSEE · 效果未核实":"DSEE · 未确认"];
  }
  if(sony){
   if(i===0)return [d.title||"SONY MUSIC",d.hires?"Hi-Res":""];
   if(i===1)return verifiedOutput?["S"+verifiedOutput.bits+"_LE",String(verifiedOutput.rate/1000)+" kHz"]:["--",""];
   if(i===2)return [verifiedOutput&&verifiedOutput.match===true?"原厂共享进程":"未核实",verifiedOutput&&verifiedOutput.match===true?"已核对缓存读取":""];
   if(verifiedOutput&&!d.output)return ["SoundService","PCM4"];
   return d.output?route():["SONY",""];
  }
  if(i===0)return [d.format||"--",(d.bits?d.bits+" bit / ":"")+sampleRate(d.rate)];
  if(i===1)return [d.decoder==="sony-library"?"Sony 解码库":d.decoder==="software"?"软件解码":"未核实",
                   live&&d.format?"cloud-player":""];
  if(i===2)return [!live?"--":d.output==="sony-bluetooth"?"Sony Bluetooth":d.output==="pan-bluetooth"?"PAN Audio":
                  d.pcm4===true?"ALSA · PCM4":"未核实",live?effectStatus:""];
  return route();
 }
 function clear(){
  history=[];historyStart=-1;historyRow=-1;advance=0;traces=[];trend=[];peaks=[];generation++;seen=0;lastStamp=0;lastTab=-1;
 }
 // One byte per displayed bin, one slot per visible row. A gap invalidates
 // only the expired slots; never keep references to old response arrays.
 function writeRow(row,values,mono){
  advance=Math.min(80,row-historyRow);
  for(var k=row-advance+1;k<=row;k++){
   var old=history[k%80];
   if(old)old.count=0;
  }
  var slot=row%80,line=history[slot];
  if(!line){
   line={count:0,bins:typeof Uint8Array==="function"?new Uint8Array(218):new Array(218)};
   history[slot]=line;
  }
  line.count=values.length;
  for(var j=0;j<line.count;j++){
   var e=mono?values[j]:Plot.energy(values[j]);
   line.bins[j]=e>.87?255:Math.min(254,Math.round(e*e*350));
  }
  historyRow=row;
 }
 function gap(){
  if(!live&&!history.length)return;
  if(Date.now()-seen>=10000){clear();sample=({});revision++;return;}
  if(live){sample={live:false,series:sample.series};traces=[];peaks=[];revision++;}
 }
 // Blend only the picture. Neither the meter values nor the waterfall clock
 // may advance on a redraw. Let a slow source stretch the animation promptly,
 // but shorten it gradually when bursts alternate with faster replies.
 function timeBands(now,stamp){
  var delta=Math.max(now-seen,stamp-lastStamp);
  if(!live||lastTab!==tab||delta<0||delta>350){bandDuration=cadence+12;return;}
  var next=Math.min(200,Math.max(cadence,delta)+12);
  bandDuration=Math.round(next>=bandDuration?next:(3*bandDuration+next)/4);
 }
 // A new texture can arrive while the GPU is still mixing its two rows.
 // Start from that visible value, not from the unshown end of the old ramp.
 function stageBands(start,end,d,phase,continuous){
  for(var i=0;i<128;i++){
   var src=i<64?d.left:d.right,value=src?Plot.energy(src[i%64]):0;
   start[i]=continuous?start[i]+(end[i]-start[i])*phase:value;
   end[i]=value;
  }
 }
 function moveBand(node,animation,level){
  animation.stop();
  if(!live||waterOnly||hold){node.height=level;return;}
  animation.to=level;
  animation.start();
 }
 function accept(d){
  if(hold||!canSample||!visible||!d)return;
  if((d.left&&d.left.length>64)||(d.right&&d.right.length>64)||(d.water&&d.water.length>218)||
     (d.trace&&d.trace.length>320)||(d.mono&&d.mono.length!==12))return;
  sampleReason=d.live?"":(["paused","buffering","seeking","source","signal","memory","screen-off","inactive"].indexOf(d.reason)>=0?d.reason:"");
  if(!d.live&&d.gap){gap();return;}
  if(d.series!==sample.series){resetOutput();clear();}
  if(!d.live){
   if(live&&lastTab!==-1)clear();
   sample=d;revision++;return;
  }
  if(tab===lastTab&&d.seq!==undefined&&sample.seq===d.seq){if(Date.now()-seen>650)gap();return;}
  var now=Date.now(),stamp=typeof d.stamp==="number"?d.stamp:now;
  if(tab===0&&!waterOnly)timeBands(now,stamp);
  seen=now;lastTab=tab;
  var decay=Math.min(1,Math.max(0,stamp-lastStamp)*.00036);
  lastStamp=stamp;
  var i,src=d.mono||d.left||[];
  if(!waterOnly)for(i=0;i<src.length;i++)peaks[i]=Math.max(d.mono?(d.hold||src)[i]:Plot.energy(src[i]),(peaks[i]||0)-decay);
  sample=waterOnly?{live:true,seq:d.seq,series:d.series}:d;
  // Clock the waterfall by sample time. Lost intervals stay dark.
  if((d.water||src).length){
   var row=historyRow+1;
   if(typeof d.stamp==="number"){
    if(historyStart<0)historyStart=d.stamp;
    row=Math.max(historyRow,Math.round((d.stamp-historyStart)/125));
   }
   writeRow(row,d.water||src,!!d.mono);
  }
  if(!waterOnly&&d.trace){traces.push(d.trace);if(traces.length>(compact?1:4))traces.shift();}
  if(tab===2&&!waterOnly&&typeof d.buffer==="number"){trend.push(d.buffer);if(trend.length>87)trend.shift();}
  revision++;
 }
 function refresh(){
  if(!visible||hold||busy||!canSample)return;
  if(sony){accept(sony.sample());return;}
  if(!host||!host.api)return;
  busy=true;
  host.fetchAnalysis(instrument,tab,false);
 }
 function reply(code,text,page){
  busy=false;
  if(hold||!visible||!canSample||(page!==undefined&&page!==tab))return;
  if(code===200&&text.length<=8192){try{accept(JSON.parse(text));return;}catch(e){}}
  sampleReason="transport";
  gap();
 }
 function closeView(){if(enlarged)enlarged=false;else dismissed();}
 function switchTab(n){
  var next=(n+3)%3;drag=0;
  if(next===tab)return;
  direction=(next-tab+3)%3===1?1:-1;
  enlarged=false;tab=next;
  if(!compact&&!suspended)slide.restart();
  refresh();
 }
 NumberAnimation {id:slide;target:instrument;property:"transitionPhase";from:0;to:1;duration:245;easing.type:Easing.OutCubic}
 // One live page and a handful of displaced scan lines, no page-sized snapshots.
 Item {
  objectName:"AnalyzerGlitch";visible:slide.running;z:4;y:90;width:480;height:646
  opacity:1-instrument.transitionPhase
  Repeater {model:8
   Rectangle {
    width:100+index*37;height:index%3===1?5:2;y:25+index*76+index%2*21
    color:index%3===0?"#ff6433":index%3===1?"#bdeeff":"#ffffff"
    x:(index%2?1:-1)*instrument.direction*(1-instrument.transitionPhase)*190+(index%2?12:110)
   }
  }
 }
 onTabChanged:{resetOutput();revision++}
 Timer {interval:instrument.cadence;repeat:true;running:instrument.visible&&!instrument.hold&&instrument.canSample;triggeredOnStart:true;onTriggered:instrument.refresh()}
 MouseArea {
  objectName:"AnalyzerGesture";anchors.fill:parent
  property real sx;property real sy
  onPressed:{sx=mouse.x;sy=mouse.y;}
  onPositionChanged:if(pressed&&!instrument.compact&&Math.abs(mouse.x-sx)>14)instrument.drag=Math.max(-80,Math.min(80,(mouse.x-sx)*.4))
  onCanceled:instrument.drag=0
  onReleased:{
   instrument.drag=0;
   var x=mouse.x-sx,y=mouse.y-sy;
   if(Math.abs(x)>55&&Math.abs(x)>Math.abs(y)*1.3)instrument.switchTab(instrument.tab+(x<0?1:-1));
   else if(!instrument.waterOnly&&Math.abs(x)<14&&Math.abs(y)<14&&sy>92&&sy<(instrument.enlarged?800:530))
    instrument.enlarged=!instrument.enlarged;
  }
 }
 Rectangle {x:22;y:47;width:436;height:1;color:"#555"}
 Rectangle {x:22;y:86;width:436;height:1;color:"#555"}
 Canvas {id:backMark;x:22;y:14;width:19;height:24;onPaint:{
  var c=instrument.context2d(backMark);if(!c)return;
  c.strokeStyle="#fff";c.lineWidth=2.4;c.beginPath();c.moveTo(12,1);c.lineTo(2,11);c.lineTo(12,21);c.stroke();
 }}
 onScreenOffChanged:if(!screenOff&&canvasReady(backMark))backMark.requestPaint()
 Text {x:68;y:4;height:39;verticalAlignment:Text.AlignVCenter;text:"分析";font.family:instrument.face;font.bold:true;font.pixelSize:26;color:instrument.ink}
 MouseArea {objectName:"AnalyzerBack";x:0;y:0;width:110;height:48;onClicked:instrument.closeView()}
 Rectangle {x:344;y:18;width:12;height:12;radius:6;color:instrument.hold?instrument.accent:instrument.live?"#ff3833":"#626262"}
 Text {x:365;y:12;height:24;verticalAlignment:Text.AlignVCenter;text:instrument.hold?"HOLD":instrument.live?"LIVE":"IDLE"
  font.family:instrument.mono;font.pixelSize:17;font.letterSpacing:2;color:instrument.ink}
 Row {x:440;y:14;spacing:6
  Repeater {model:2;Rectangle {width:4;height:19;color:instrument.hold?instrument.accent:instrument.ink}}
 }
 MouseArea {objectName:"AnalyzerHold";x:328;y:0;width:152;height:48;onClicked:instrument.hold=!instrument.hold}
 Text {x:22;y:51;height:31;verticalAlignment:Text.AlignVCenter;text:"0"+(instrument.tab+1)
  font.family:instrument.mono;font.pixelSize:19;font.bold:true;color:instrument.accent}
 Text {x:69;y:51;height:31;verticalAlignment:Text.AlignVCenter;text:instrument.names[instrument.tab]
  font.family:instrument.mono;font.pixelSize:19;font.letterSpacing:3;color:instrument.ink}
 Row {x:340;y:48
  Repeater {model:3
   MouseArea {width:40;height:39;onClicked:instrument.switchTab(index)
    Rectangle {anchors.centerIn:parent;width:22;height:3;color:index===instrument.tab?instrument.accent:"#626262"}
   }
  }
 }
 Text {x:22;y:91;height:33;verticalAlignment:Text.AlignVCenter;color:instrument.ink;font.family:instrument.face;font.pixelSize:22;font.bold:true
  text:instrument.tab===0?(instrument.sony?"原生频谱":"立体声频谱"):instrument.tab===1?(instrument.sony?"频段峰值保持":"相位示波器"):"信号链路"}
 Text {x:283;y:97;width:174;horizontalAlignment:Text.AlignRight;color:"#bbb";font.pixelSize:16;font.family:instrument.mono
  text:instrument.tab===0?(instrument.sony?"12 BAND":"dBFS"):instrument.tab===1?(instrument.sony?"NOW / HOLD":"L / R"):
   instrument.sony?instrument.outputJack:instrument.live&&typeof instrument.sample.offline==="boolean"?(instrument.sample.offline?"LOCAL":"STREAM"):""}
 Loader {
  id:graph;active:!instrument.suspended
  x:22+instrument.drag+instrument.direction*(1-instrument.transitionPhase)*(175+(Math.floor(instrument.transitionPhase*10)%2)*26);width:436;height:instrument.tab===1?492:416
  z:2
  rotation:instrument.enlarged&&instrument.tab!==1?90:0
  y:rotation?435-height/2:126
  transform:Scale {origin.x:218;origin.y:208;xScale:graph.rotation?1.06:1;yScale:graph.rotation?1.38:1}
  sourceComponent:instrument.tab===0?spectrum:instrument.tab===1?(instrument.sony?nativePeaks:stereo):signalPage
 }
 Text {visible:instrument.suspended&&!instrument.screenOff;anchors.centerIn:parent;width:430;color:"#bbb";font.pixelSize:20
  horizontalAlignment:Text.AlignHCenter;wrapMode:Text.Wrap
  text:instrument.critical?"内存保护 · 瀑布仍在第一页运行\n"+instrument.memoryHint:"正在检测可用内存"}
 Rectangle {visible:instrument.enlarged;z:1;y:123;width:480;height:618;color:instrument.color}
 Rectangle {x:22;y:instrument.tab===1?641:541;width:436;height:1;color:"#595959"}
 Rectangle {x:240;y:instrument.tab===1?650:548;width:1;height:instrument.tab===1?94:194;color:"#525252"}
 Rectangle {visible:instrument.tab!==1;x:22;y:640;width:436;height:1;color:"#525252"}
 Repeater {
  model:instrument.suspended||instrument.critical?0:instrument.captions.length
  Item {
   x:index%2?264:26;y:(instrument.tab===1?653:548)+Math.floor(index/2)*102
   Text {text:instrument.captions[index]||"";font.pixelSize:17;font.bold:true;font.family:instrument.face;font.letterSpacing:1;color:instrument.ink}
   Canvas {
    id:metricInk;objectName:"AnalyzerMetric"+index;y:26;width:188;height:53
    property string label:instrument.value(index)
    onLabelChanged:if(instrument.canvasReady(metricInk))requestPaint()
    onPaint:{var c=instrument.context2d(metricInk);if(c)Plot.number(c,label,width,height);}
   }
   Rectangle {x:144;y:48;width:12;height:12;radius:6;color:"#ff3833"
    visible:index===2&&instrument.tab===0&&!!instrument.sample.bpm;opacity:instrument.sample.beat?1:.28}
  }
 }
 Rectangle {x:22;y:742;width:436;height:1;color:"#525252"}
 Text {objectName:"AnalyzerStatusHint";x:22;y:753;width:436;height:34;horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
  text:instrument.hold?"已手动冻结读数 · 点击 HOLD 恢复":!instrument.live&&instrument.sampleReason?instrument.idleHint+(instrument.compact?" · "+instrument.memoryHint:""):
       instrument.compact?instrument.memoryHint:instrument.sony?(instrument.sample.hint||"Sony 原生频谱 · 未提供双声道 PCM"):
       instrument.tab===2&&instrument.onlineClock?(instrument.onlineVerified?"已核对原厂读取、播放进度与输出":
        instrument.sharedOutput?"已核对 PCM4 输出，解码线程待核实":"正在核对原厂读取与输出"):
       !instrument.live?instrument.idleHint:instrument.tab===0?"400 ms   /   BPM、调性为估算":instrument.tab===1?"L + R    /    R − L":"缓冲为估算 · CPU 为整机占用"
  color:"#aaa";font.family:instrument.face;font.pixelSize:15;elide:Text.ElideRight}
 Component {
  id:gpuBands
  Item {
   // R,G = left/right level. B = peak marker. One texel per band per
   // snapshot, irrespective of the size of the visible chart.
   Canvas {
    id:levelsTexture;width:64;height:2
    property var startLevels:[]
    property var endLevels:[]
    property int rev:instrument.revision
    property int epoch:-1
    onRevChanged:if(instrument.canvasReady(levelsTexture))requestPaint()
    onPaint:{
     var c=instrument.context2d(levelsTexture);if(!c)return;
     var d=instrument.sample,h=instrument.peaks;
     var continuous=epoch===instrument.generation&&instrument.live&&!instrument.hold&&!instrument.waterOnly;
     instrument.stageBands(startLevels,endLevels,d,bands.blend,continuous);
     for(var i=0;i<64;i++){
      var peak=h[i]>.35&&h[i]>(h[i-1]||0)&&h[i]>=(h[i+1]||0)?h[i]:0;
      c.fillStyle=Qt.rgba(startLevels[i],startLevels[i+64],0,1);
      c.fillRect(i,0,1,1);
      c.fillStyle=Qt.rgba(endLevels[i],endLevels[i+64],peak,1);
      c.fillRect(i,1,1,1);
     }
     epoch=instrument.live?instrument.generation:-1;
     if(continuous)interpolate.restart();
     else {interpolate.stop();bands.blend=1;}
    }
   }
   ShaderEffectSource {
    id:strip;sourceItem:levelsTexture;hideSource:true;visible:false
    textureSize:Qt.size(64,2);smooth:false;live:true
   }
   ShaderEffect {
    id:bands;anchors.fill:parent
    property variant values:strip
    property real blend:1
    onStatusChanged:if(status===ShaderEffect.Error)fallback.start()
    Timer {id:fallback;interval:1;onTriggered:instrument.gpuFailed=true}
    fragmentShader:
      "varying highp vec2 qt_TexCoord0; uniform lowp float qt_Opacity;"+
      "uniform sampler2D values; uniform lowp float blend;"+
      "void main(){"+
      " highp vec2 p=qt_TexCoord0*vec2(64.0,196.0);"+
      " highp float u=(floor(p.x)+0.5)/64.0;"+
      " lowp vec3 b=texture2D(values,vec2(u,0.75)).rgb;"+
      " lowp vec2 a=texture2D(values,vec2(u,0.25)).rg;"+
      " mediump float dy=p.y-98.0; mediump float row=floor(abs(dy)/6.5);"+
      " mediump vec2 delta=vec2((fract(p.x)-0.5)*6.8125,mod(abs(dy),6.5)-3.25);"+
      " mediump float radius=dot(delta,delta);"+
      " lowp vec2 lr=mix(a,b.rg,blend);"+
      " mediump float top=(dy<0.0?lr.r:lr.g)*15.0;"+
      " lowp vec3 ink=dy<0.0?vec3(0.96,0.96,0.94):vec3(0.72);"+
      " lowp vec3 color=mix(vec3(0.13),ink,clamp(top-row,0.0,1.0));"+
      " if(dy<0.0 && b.b>0.0 && abs(row-floor(b.b*14.0+0.5))<0.5)color=vec3(1.0,0.22,0.2);"+
      " gl_FragColor=vec4(mix(vec3(0.024),color,1.0-smoothstep(4.0,7.0,radius)),1.0)*qt_Opacity;}"
    NumberAnimation {id:interpolate;target:bands;property:"blend";from:0;to:1;duration:instrument.bandDuration;paused:running&&instrument.hold}
   }
  }
 }
 Component {
  id:nodeBands
  Item {
   // Qt Quick batches these solid nodes in the EGL scene graph. Paint the
   // perforated mask once, instead of rasterising 1920 dots each sample.
   Rectangle {width:436;height:196;color:"#222223"}
   Repeater {
    model:instrument.sony?12:64
    Item {
     property real pitch:436/(instrument.sony?12:64)
     x:index*pitch;width:pitch;height:196
     property var point:instrument.sample
     property real upper:instrument.sony?(point.mono?point.mono[index]:0):Plot.energy(point.left?point.left[index]:-100)
     property real lower:Plot.energy(point.right?point.right[index]:-100)
     property real peak:instrument.revision>=0&&instrument.live?(instrument.peaks[index]||0):0
     Rectangle {
      id:topBar
      width:parent.width;y:(instrument.sony?196:98)-height;color:instrument.ink
      property real level:parent.upper*(instrument.sony?196:98)
      onLevelChanged:instrument.moveBand(topBar,topMotion,level)
      NumberAnimation {id:topMotion;target:topBar;property:"height";duration:instrument.bandDuration;paused:running&&instrument.hold}
     }
     Rectangle {
      id:bottomBar
      visible:!instrument.sony;width:parent.width;y:98;color:"#bababa"
      property real level:parent.lower*98
      onLevelChanged:instrument.moveBand(bottomBar,bottomMotion,level)
      NumberAnimation {id:bottomMotion;target:bottomBar;property:"height";duration:instrument.bandDuration;paused:running&&instrument.hold}
     }
     Rectangle {
      visible:parent.peak>.05&&(instrument.sony||(parent.peak>.35&&parent.peak>(instrument.peaks[index-1]||0)&&parent.peak>=(instrument.peaks[index+1]||0)))
      color:"#ff3933";width:parent.width;height:6
      y:instrument.sony?189-Math.round(parent.peak*29)*6.45:91-Math.round(parent.peak*14)*6.4
     }
    }
   }
   Canvas {id:bandMask;width:436;height:196;onPaint:{var c=instrument.context2d(bandMask);if(c)Plot.mask(c,!!instrument.sony);}}
  }
 }
 Component {
  id:spectrum
  Item {
   Loader {
    width:436;height:196;active:!instrument.critical
    sourceComponent:instrument.sony||instrument.gpuFailed||Qt.platform.os!=="linux"?nodeBands:gpuBands
   }
   Text {visible:instrument.critical;y:78;width:436;horizontalAlignment:Text.AlignHCenter
    text:"内存紧张 · 仅显示瀑布";font.family:instrument.face;font.pixelSize:19;color:"#bbb"}
   Repeater {model:instrument.sony||instrument.critical?0:2
    Text {x:3;y:index?169:0;text:index?"R":"L";font.family:instrument.mono;font.pixelSize:16;color:instrument.ink;style:Text.Outline;styleColor:"black"}
   }
   Repeater {model:instrument.sony?["低频","高频"]:["20","100","500","1k","5k","20k"]
    Text {x:instrument.sony?(index?402:0):[0,82,170,240,326,406][index];y:194;text:modelData;font.family:instrument.mono;font.pixelSize:16;color:instrument.ink}
   }
   Rectangle {y:216;width:436;height:1;color:"#666"}
   Text {y:219;text:"频谱瀑布";font.family:instrument.face;font.pixelSize:22;font.bold:true;color:instrument.ink}
   Text {y:224;width:436;horizontalAlignment:Text.AlignRight;text:"10 s";font.family:instrument.mono;font.pixelSize:16;color:instrument.ink}
   Item {
    width:436;height:160;y:249;clip:true
    Canvas {
     id:water;objectName:"AnalyzerWaterfall"
     renderStrategy:Canvas.Threaded
     width:instrument.compact?109:218;height:160;smooth:roll.running;y:-2*offset-travel
     property real travel:0
     NumberAnimation {id:roll;target:water;property:"travel";to:0;duration:125;paused:running&&instrument.hold}
     transform:Scale {xScale:436/water.width;yScale:2}
     property int rev:instrument.revision
     property int epoch:-1
     property int offset:0
     property int lastRow:-1
     property int filled:0
     property int paintWidth:0
     property bool inFlight:false
     function needsPaint(){
      return !inFlight&&(epoch!==instrument.generation||paintWidth!==width||
         lastRow!==instrument.historyRow||filled<Math.min(80,lastRow+1));
     }
     function schedule(){if(needsPaint()&&instrument.canvasReady(water))requestPaint();}
     onRevChanged:{if(!instrument.live){roll.stop();travel=0;}schedule();}
     onWidthChanged:schedule()
     onPainted:{inFlight=false;schedule();}
     onPaint:{
      // Exposure or a sampling-mode change can repaint a complete ring.
      // An empty command buffer need not emit painted() on older canvases.
      if(!needsPaint())return;
      var c=instrument.context2d(water);if(!c)return;
      inFlight=true;
      // Bound the threaded command queue even on wake, pressure changes and
      // tab switches. Paint new rows first and restore older rows in batches.
      var budget=6,step=instrument.historyRow-lastRow;
      if(paintWidth!==width||epoch!==instrument.generation||step<0){
       roll.stop();travel=0;
       c.clearRect(0,0,width,height);offset=0;filled=0;step=0;
       epoch=instrument.generation;paintWidth=width;
      }
      lastRow=instrument.historyRow;
      step=Math.min(80,step);
      offset=(offset+80-step)%80;
      if(step>0){
       // Move the existing two-copy texture. Never interpolate across gaps or
       // expose pixels outside the ring, including the wrap from 0 to 79.
       var distance=Math.min(2+travel,4,2*(80-offset));
       roll.stop();travel=0;
       if(step===1&&filled>0&&instrument.live&&!instrument.hold){
        travel=distance;roll.from=distance;roll.start();
       }
      }
      if(step>budget){
       // A delayed frame expires only the newly exposed rows. Retain the
       // older visible pixels while the missing part is rebuilt.
       c.clearRect(0,offset,width,step);c.clearRect(0,offset+80,width,step);
       if(offset+step>80)c.clearRect(0,0,width,offset+step-80);
       filled=0;step=0;
      }
      if(step>0)Plot.history(c,instrument.history,0,step,offset,lastRow,width);
      var start=Math.min(80,filled+step);
      filled=Math.min(80,lastRow+1,start+budget-step);
      if(filled>start)Plot.history(c,instrument.history,start,filled,offset,lastRow,width);
     }
    }
   }
   Canvas {id:waterHead;y:249;width:10;height:14;onPaint:{
    var c=instrument.context2d(waterHead);if(!c)return;
    c.fillStyle="#ff3932";c.beginPath();c.moveTo(0,0);c.lineTo(9,6);c.lineTo(0,12);c.fill();
   }}
  }
 }
 Component {
  id:nativePeaks
  Item {
   Repeater {model:12
    Item {
     y:index*39;width:436;height:35
     property real current:instrument.sample.mono?instrument.sample.mono[index]:0
     property real maxHold:instrument.sample.hold?instrument.sample.hold[index]:0
     Text {text:("0"+(index+1)).slice(-2);font.family:instrument.mono;font.pixelSize:16;color:"#aaa"}
     Rectangle {x:40;y:4;width:344;height:10;color:"#252525"}
     Rectangle {x:40;y:4;width:344*parent.current;height:10;color:instrument.ink
      Behavior on width {enabled:instrument.live&&!instrument.hold&&!instrument.compact;NumberAnimation {duration:64}}}
     Rectangle {visible:parent.maxHold>0;x:39+344*parent.maxHold;width:3;height:19;color:instrument.accent}
     Text {x:393;width:42;horizontalAlignment:Text.AlignRight;color:instrument.ink;font.family:instrument.mono;font.pixelSize:16
      text:instrument.live?Math.round(parent.current*31):"--"}
    }
   }
  }
 }
 Component {
  id:stereo
  Item {
   Item {
    x:43;width:350;height:350
    scale:instrument.enlarged?1.28:1
    y:instrument.enlarged?58:0
    Canvas {id:dialInk;anchors.fill:parent;onPaint:{var c=instrument.context2d(dialInk);if(c)Plot.dial(c);}}
    Canvas {
     id:scopeInk
     width:instrument.compact?175:252;height:width;scale:350/width;transformOrigin:Item.TopLeft
     renderStrategy:Canvas.Threaded
     property int rev:instrument.revision
     property bool drawing:false
     property int drawn:-1
     onRevChanged:if(!drawing&&instrument.canvasReady(scopeInk))requestPaint()
     onPaint:{
      var c=instrument.context2d(scopeInk);if(!c)return;
      drawing=true;drawn=rev;Plot.scope(c,instrument.traces,width);
     }
     onPainted:{drawing=false;if(drawn!==rev&&instrument.canvasReady(scopeInk))requestPaint();}

    }
    Repeater {model:["L","R"]
     Text {x:index?303:33;y:27;text:modelData;font.family:instrument.mono;font.pixelSize:16;color:instrument.ink}
    }
    Canvas {id:scopeHead;x:169;y:-4;width:12;height:9;onPaint:{
     var c=instrument.context2d(scopeHead);if(!c)return;
     c.fillStyle="#ff742c";c.beginPath();c.moveTo(0,0);c.lineTo(12,0);c.lineTo(6,8);c.fill();
    }}
    Text {visible:!instrument.sample.trace;anchors.centerIn:parent;text:instrument.sony?"原生未提供相位数据":"等待信号";font.family:instrument.face;font.pixelSize:16;color:"#ddd"}
   }
   Item {
    y:instrument.enlarged?478:350
    Canvas {
     id:levelInk;x:33;width:400;height:65
     property int rev:instrument.revision
     onRevChanged:if(instrument.canvasReady(levelInk))requestPaint()
     onPaint:{var c=instrument.context2d(levelInk);if(c)Plot.levels(c,instrument.sample);}
    }
    Repeater {model:["L","R"]
     Text {x:4;y:2+26*index;text:modelData;font.family:instrument.mono;font.pixelSize:16;color:instrument.ink}
    }
    Repeater {model:["-60","-48","-36","-24","-12","0","dBFS"]
     Text {x:index===6?401:33+index*69.4-width/2;y:55;text:modelData;font.family:instrument.mono;font.pixelSize:14;color:instrument.ink}
    }
    Text {x:2;y:100;text:"相关性";font.family:instrument.face;font.pixelSize:18;font.bold:true;color:instrument.ink}
    Canvas {id:meterInk;x:85;y:99;width:264;height:32;onPaint:{var c=instrument.context2d(meterInk);if(c)Plot.meter(c);}}
    Rectangle {
     visible:typeof instrument.sample.corr==="number";y:101;height:26;width:3;color:instrument.accent
     x:216+130*(instrument.sample.corr||0)
     Behavior on x {enabled:!instrument.hold&&!instrument.compact;NumberAnimation {duration:90}}
    }
    Repeater {model:["-1","0","+1"]
     Text {x:87+index*130-width/2;y:126;text:modelData;font.family:instrument.mono;font.pixelSize:14;color:instrument.ink}
    }
    Text {x:354;width:80;y:99;horizontalAlignment:Text.AlignRight;text:instrument.value(0);font.family:instrument.mono;font.pixelSize:18;color:instrument.ink}
   }
  }
 }
 Component {
  id:signalPage
  Item {
   Canvas {id:jackInk;width:72;height:282;onPaint:{var c=instrument.context2d(jackInk);if(c)Plot.jacks(c);}}
   Repeater {model:instrument.sony?["SOURCE","OUTPUT PCM","PLAYER","OUTPUT"]:["SOURCE","DECODER","AUDIO ENGINE","OUTPUT"]
    Item {
     y:index*70;width:436;height:70
     property var fields:instrument.details(index)
     Text {x:106;y:9;text:modelData;font.family:instrument.mono;font.pixelSize:14;font.letterSpacing:1;color:"#c6c6c6"}
     Text {x:106;y:28;width:Math.max(0,318-subline.width);text:parent.fields[0];textFormat:Text.PlainText;font.family:instrument.mono;font.pixelSize:24;font.letterSpacing:1;color:instrument.ink;elide:Text.ElideRight}
     Text {id:subline;x:436-width;y:34;text:parent.fields[1];font.family:instrument.mono;font.pixelSize:16;color:instrument.ink}
     Rectangle {x:28;y:69;width:408;height:1;color:"#666"}
    }
   }
   Item {
    visible:!!instrument.sony;y:300;width:436;height:84
    Text {anchors.horizontalCenter:parent.horizontalCenter;width:252;horizontalAlignment:Text.AlignHCenter
     text:instrument.effectStatus
     textFormat:Text.PlainText;elide:Text.ElideRight;font.family:instrument.face;font.pixelSize:17;color:"#c6c6c6"}
    Text {anchors.horizontalCenter:parent.horizontalCenter;y:26;font.family:instrument.face;font.pixelSize:17;color:instrument.accent;text:instrument.confirmedHint}
    Rectangle {width:436;height:6;y:58;color:"#393939"}
    Rectangle {y:58;height:6;color:instrument.accent;width:instrument.sample.duration?436*instrument.sample.elapsed/instrument.sample.duration:0
     Behavior on width {enabled:!instrument.hold&&!instrument.compact;NumberAnimation {duration:132}}}
    function clock(ms){var s=Math.floor(ms/1000);return ms>=0?Math.floor(s/60)+":"+("0"+s%60).slice(-2):"--";}
    Text {text:parent.clock(instrument.sample.elapsed);font.family:instrument.mono;font.pixelSize:22;color:instrument.ink}
    Text {anchors.right:parent.right;text:parent.clock(instrument.sample.duration);font.family:instrument.mono;font.pixelSize:22;color:instrument.ink}
   }
   Text {id:prefixLabel;visible:!instrument.sony;y:290;width:436;horizontalAlignment:Text.AlignRight
    text:instrument.leadText(instrument.sample);font.family:instrument.mono;font.pixelSize:17;color:instrument.accent}
   Text {visible:!!instrument.onlineSetting;y:290;width:Math.max(0,424-prefixLabel.paintedWidth)
    text:"上次设置  "+instrument.onlineSetting;textFormat:Text.PlainText;elide:Text.ElideRight
    font.family:instrument.face;font.pixelSize:16;color:"#ccc"}
   Item {
    visible:!instrument.sony&&typeof instrument.sample.buffer==="number";y:315;width:436;height:80;clip:true
    Canvas {
     id:trendInk;width:436;height:103
     transform:Scale {yScale:0.77}
     property int rev:instrument.revision
     onRevChanged:if(instrument.canvasReady(trendInk)){requestPaint();if(instrument.live&&!instrument.compact&&!instrument.hold&&instrument.trend.length>1)scroll.restart();}
     onPaint:{var c=instrument.context2d(trendInk);if(c)Plot.signal(c,instrument.trend);}
     NumberAnimation on x {id:scroll;running:false;from:5;to:0;duration:124}
    }
    Rectangle {visible:instrument.trend.length>0&&instrument.live;x:433;y:2;width:2;height:97;color:instrument.accent}
   }
   Text {visible:!instrument.sony&&typeof instrument.sample.buffer!=="number";y:330;width:436;horizontalAlignment:Text.AlignHCenter
    text:instrument.sample.offline?"直接读取本地文件":"等待连续缓冲读数";font.family:instrument.face;font.pixelSize:16;color:"#ccc"}
  }
 }
}
