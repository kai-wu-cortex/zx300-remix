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
 property real seen:0
 signal dismissed()
 readonly property bool live:!!sample.live
 readonly property bool empty:!live&&!history.length
 readonly property var names:["SPECTRUM","STEREO","SIGNAL"]
 readonly property var captions:tab===0?["响度   LUFS","真峰值   dBTP","速度   BPM","调性   KEY"]:
                                tab===1?["相关性   CORR","宽度   WIDTH"]:["码率   kbps","缓冲   s","CPU   %","中断   DROP"]
 function val(n,precision){return typeof n==="number"&&isFinite(n)?n.toFixed(precision):"--";}
 function value(index){
  var d=sample;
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
 function details(i){
  var d=sample;
  if(i===0)return [d.format||"--",(d.bits?d.bits+" bit / ":"")+(d.rate?Number((d.rate/1000).toFixed(2))+" kHz":"")];
  if(i===1)return [sony?"--":d.format?"SOFTWARE":"--",""];
  if(i===2)return [sony?"SONY PLAYER":!d.output?"--":d.output==="sony-bluetooth"?"Sony Bluetooth":d.output==="pan-bluetooth"?"PAN Audio":"ALSA PCM",""];
  return route();
 }
 function clear(){
  history=[];historyStart=-1;historyRow=-1;advance=0;traces=[];trend=[];peaks=[];generation++;seen=0;
 }
 function accept(d){
  if(hold||!visible||!d)return;
  if(d.series!==sample.series){clear();sample=({});}
  if(!d.live){
   if(live)clear();
   sample=d;revision++;return;
  }
  if(d.seq!==undefined&&sample.seq===d.seq){if(Date.now()-seen>650){clear();sample=({});revision++;}return;}
  seen=Date.now();sample=d;
  var i,src=d.mono||d.left||[];
  for(i=0;i<src.length;i++)peaks[i]=Math.max(d.mono?(d.hold||src)[i]:Plot.energy(src[i]),(peaks[i]||0)-.045);
  // Clock the waterfall by sample time. Lost intervals stay dark.
  var row=historyRow+1;
  if(typeof d.stamp==="number"){
   if(historyStart<0)historyStart=d.stamp;
   row=Math.max(historyRow,Math.round((d.stamp-historyStart)/125));
  }
  advance=Math.min(80,row-historyRow);
  for(i=0;i<advance;i++)history.push({});
  if(history.length>80)history.splice(0,history.length-80);
  history[history.length-1]={water:d.water||null,left:d.left||null,mono:d.mono||null};
  historyRow=row;
  if(d.trace){traces.push(d.trace);if(traces.length>7)traces.shift();}
  if(typeof d.buffer==="number"){trend.push(d.buffer);if(trend.length>87)trend.shift();}
  revision++;
 }
 function refresh(){
  if(!visible||hold||busy)return;
  if(sony){accept(sony.sample());return;}
  if(!host||!host.api)return;
  busy=true;
  host.fetchAnalysis(instrument);
 }
 function reply(code,text){
  busy=false;
  if(hold||!visible)return;
  if(code===200){try{accept(JSON.parse(text));return;}catch(e){}}
  accept({live:false});
 }
 function closeView(){if(enlarged)enlarged=false;else dismissed();}
 function switchTab(n){enlarged=false;tab=(n+3)%3;}
 onTabChanged:revision++
 Timer {interval:125;repeat:true;running:instrument.visible&&!instrument.hold;triggeredOnStart:true;onTriggered:instrument.refresh()}
 MouseArea {
  objectName:"AnalyzerGesture";anchors.fill:parent
  property real sx;property real sy
  onPressed:{sx=mouse.x;sy=mouse.y;}
  onReleased:{
   var x=mouse.x-sx,y=mouse.y-sy;
   if(Math.abs(x)>55&&Math.abs(x)>Math.abs(y)*1.3)instrument.switchTab(instrument.tab+(x<0?1:-1));
   else if(Math.abs(x)<14&&Math.abs(y)<14&&sy>92&&sy<(instrument.enlarged?800:530))
    instrument.enlarged=!instrument.enlarged;
  }
 }
 Rectangle {x:22;y:47;width:436;height:1;color:"#555"}
 Rectangle {x:22;y:86;width:436;height:1;color:"#555"}
 Canvas {x:22;y:14;width:19;height:24;onPaint:{
  var c=getContext("2d");c.strokeStyle="#fff";c.lineWidth=2.4;c.beginPath();c.moveTo(12,1);c.lineTo(2,11);c.lineTo(12,21);c.stroke();
 }}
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
  text:instrument.tab===0?(instrument.sony?"原生频谱":"立体声频谱"):instrument.tab===1?"相位示波器":"信号链路"}
 Text {x:283;y:97;width:174;horizontalAlignment:Text.AlignRight;color:"#bbb";font.pixelSize:16;font.family:instrument.mono
  text:instrument.tab===0?(instrument.sony?"12 BAND":"dBFS"):instrument.tab===1?"L / R":""}
 Loader {
  id:graph;x:22;width:436;height:instrument.tab===1?492:416
  z:2
  rotation:instrument.enlarged&&instrument.tab!==1?90:0
  y:rotation?435-height/2:126
  transform:Scale {origin.x:218;origin.y:208;xScale:graph.rotation?1.06:1;yScale:graph.rotation?1.38:1}
  sourceComponent:instrument.tab===0?spectrum:instrument.tab===1?stereo:signalPage
 }
 Rectangle {visible:instrument.enlarged;z:1;y:123;width:480;height:618;color:instrument.color}
 Rectangle {x:22;y:instrument.tab===1?641:541;width:436;height:1;color:"#595959"}
 Rectangle {x:240;y:instrument.tab===1?650:548;width:1;height:instrument.tab===1?94:194;color:"#525252"}
 Rectangle {visible:instrument.tab!==1;x:22;y:640;width:436;height:1;color:"#525252"}
 Repeater {
  model:instrument.captions.length
  Item {
   x:index%2?264:26;y:(instrument.tab===1?653:548)+Math.floor(index/2)*102
   Text {text:instrument.captions[index]||"";font.pixelSize:17;font.bold:true;font.family:instrument.face;font.letterSpacing:1;color:instrument.ink}
   Canvas {
    objectName:"AnalyzerMetric"+index;y:26;width:188;height:53
    property string label:instrument.value(index)
    onLabelChanged:requestPaint()
    onPaint:Plot.number(getContext("2d"),label,width,height)
   }
   Rectangle {x:144;y:48;width:12;height:12;radius:6;color:"#ff3833"
    visible:index===2&&instrument.tab===0&&!!instrument.sample.bpm;opacity:instrument.sample.beat?1:.28}
  }
 }
 Rectangle {x:22;y:742;width:436;height:1;color:"#525252"}
 Text {x:22;y:753;width:436;height:34;horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
  text:instrument.hold?"已冻结读数 · 音乐继续播放":instrument.sony?(instrument.sample.hint||"Sony 原生频谱 · 未提供双声道 PCM"):
       instrument.empty?"等待播放信号":instrument.tab===0?"400 ms   /   BPM、调性为估算":instrument.tab===1?"L + R    /    R − L":"缓冲为估算 · CPU 为整机占用"
  color:"#aaa";font.family:instrument.face;font.pixelSize:15;elide:Text.ElideRight}
 Component {
  id:spectrum
  Item {
   Canvas {width:436;height:196;onPaint:Plot.bars(getContext("2d"),instrument.sony?{mono:[]}:({}),[],true)}
   Canvas {
    width:436;height:196
    property int rev:instrument.revision
    onRevChanged:requestPaint()
    onPaint:Plot.bars(getContext("2d"),instrument.sample,instrument.peaks,false)
   }
   Repeater {model:instrument.sony?0:2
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
     width:218;height:160;y:-2*offset;transformOrigin:Item.TopLeft;scale:2
     property int rev:instrument.revision
     property int previous:-1
     property int epoch:-1
     property int offset:0
     onRevChanged:requestPaint()
     onPaint:{
      var step=previous+1===rev&&epoch===instrument.generation?instrument.advance:80;
      offset=(offset+80-step)%80;
      Plot.history(getContext("2d"),instrument.history,step,offset);
      previous=rev;epoch=instrument.generation;
     }
    }
   }
   Canvas {y:249;width:10;height:14;onPaint:{
    var c=getContext("2d");c.fillStyle="#ff3932";c.beginPath();c.moveTo(0,0);c.lineTo(9,6);c.lineTo(0,12);c.fill();
   }}
  }
 }
 Component {
  id:stereo
  Item {
   Item {
    x:43;width:350;height:350
    scale:instrument.enlarged?1.28:1
    y:instrument.enlarged?58:0
    Canvas {anchors.fill:parent;onPaint:Plot.dial(getContext("2d"))}
    Canvas {
     anchors.fill:parent
     property int rev:instrument.revision
     onRevChanged:requestPaint()
     onPaint:Plot.scope(getContext("2d"),instrument.traces)
    }
    Repeater {model:["L","R"]
     Text {x:index?303:33;y:27;text:modelData;font.family:instrument.mono;font.pixelSize:16;color:instrument.ink}
    }
    Canvas {x:169;y:-4;width:12;height:9;onPaint:{
     var c=getContext("2d");c.fillStyle="#ff742c";c.beginPath();c.moveTo(0,0);c.lineTo(12,0);c.lineTo(6,8);c.fill();
    }}
    Text {visible:!instrument.sample.trace;anchors.centerIn:parent;text:instrument.sony?"原生未提供相位数据":"等待信号";font.family:instrument.face;font.pixelSize:16;color:"#ddd"}
   }
   Item {
    y:instrument.enlarged?478:350
    Canvas {
     x:33;width:400;height:65
     property int rev:instrument.revision
     onRevChanged:requestPaint()
     onPaint:Plot.levels(getContext("2d"),instrument.sample)
    }
    Repeater {model:["L","R"]
     Text {x:4;y:2+26*index;text:modelData;font.family:instrument.mono;font.pixelSize:16;color:instrument.ink}
    }
    Repeater {model:["-60","-48","-36","-24","-12","0","dBFS"]
     Text {x:index===6?401:33+index*69.4-width/2;y:55;text:modelData;font.family:instrument.mono;font.pixelSize:14;color:instrument.ink}
    }
    Text {x:2;y:100;text:"相关性";font.family:instrument.face;font.pixelSize:18;font.bold:true;color:instrument.ink}
    Canvas {x:85;y:99;width:264;height:32
     property int rev:instrument.revision
     onRevChanged:requestPaint()
     onPaint:Plot.meter(getContext("2d"),instrument.sample.corr)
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
   Canvas {width:72;height:282;onPaint:Plot.jacks(getContext("2d"))}
   Repeater {model:["SOURCE","DECODER","AUDIO ENGINE","OUTPUT"]
    Item {
     y:index*70;width:436;height:70
     property var fields:instrument.details(index)
     Text {x:106;y:9;text:modelData;font.family:instrument.mono;font.pixelSize:14;font.letterSpacing:1;color:"#c6c6c6"}
     Text {x:106;y:28;width:318-subline.width;text:parent.fields[0];font.family:instrument.mono;font.pixelSize:24;font.letterSpacing:1;color:instrument.ink;elide:Text.ElideRight}
     Text {id:subline;x:436-width;y:34;text:parent.fields[1];font.family:instrument.mono;font.pixelSize:16;color:instrument.ink}
     Rectangle {x:28;y:69;width:408;height:1;color:"#666"}
    }
   }
   Canvas {y:289;width:436;height:103
    property int rev:instrument.revision
    onRevChanged:requestPaint()
    onPaint:Plot.signal(getContext("2d"),instrument.trend)
   }
   Text {visible:typeof instrument.sample.buffer!=="number";y:330;width:436;horizontalAlignment:Text.AlignHCenter
    text:"无流式缓冲数据";font.family:instrument.face;font.pixelSize:16;color:"#ccc"}
  }
 }
}
