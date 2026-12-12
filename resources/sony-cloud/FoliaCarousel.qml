// SPDX-License-Identifier: AGPL-3.0-only
// Only for the you who has yet to exist in this world.
// Lightweight portrait adaptation of Folia. No child engines or live blur.
import QtQuick 2.3
import "FoliaLayout.js" as Layout
Item {
 id:stage
 objectName:"FoliaCarousel"
 property var cloud:null
 readonly property string mode:cloud?cloud.lyricStyle:"still"
 readonly property bool cloudy:mode==="cloudyClassic"||mode==="cloudyPartita"||mode==="cloudyTilt"
 function springAt(ms){return ms>=700?1:Layout.spring(ms);}
 readonly property var lines:cloud?cloud.lyrics:[]
 readonly property var ink:Layout.style(mode)
 readonly property string face:cloud?cloud.uiFont:"sans-serif"
 readonly property var stream:cloud?cloud.player:({})
 readonly property bool playing:!!stream.running&&!stream.paused&&!stream.waiting&&!stream.lyricSeekPending
 property real tick:0
 readonly property real position:cloud?cloud.lyricPosition(tick,playing):0
 readonly property int cursor:cloud?cloud.lyricIndexAt(position):-1
 readonly property int focusIndex:Math.max(0,cursor)
 readonly property var current:lines[focusIndex]||null
 readonly property string currentText:current?current.text:""
 readonly property string translation:current&&current.translation?current.translation:""
 readonly property real age:current?Math.max(0,position-current.at):0
 readonly property real span:Math.max(1,(lines[focusIndex+1]?lines[focusIndex+1].at:
                                 (stream.song&&stream.song.duration||position+3000))-(current?current.at:0))
 readonly property real progress:Math.min(1,age/span)
 readonly property int rowCount:rows.count
 readonly property real enter:cursor<0?1:Layout.out(Math.min(age/410,1))
 readonly property real lift:mode==="tilt"?Layout.pulse(position,current?current.at:0,(current?current.at:0)+span):0
 readonly property var breathing:mode==="classic"||mode==="partita"?Layout.breath(position,"normal",1):null
 readonly property var ring:mode==="claddagh"?Layout.ringText(currentText):[]
 readonly property real phase:position*.001
 // Fit mixed-width lyrics before Qt elides at maximumLineCount.
 function fitSize(line,width,height,size){
  if(!line||line.length<6)return size;
  var units=0;
  for(var i=0;i<line.length&&i<256;i++){
   var ch=line.charCodeAt(i);
   units+=ch===32?.35:ch<128?.61:1;
  }
  return Math.max(18,Math.min(size,Math.floor((width-12)*2/(units+1)),Math.floor(height/2.55)));
 }
 clip:true
 Timer {
  interval:stage.cloudy?50:80;repeat:true
  running:stage.visible&&stage.playing&&stage.lines.length>0&&stage.mode!=="still"
  onTriggered:stage.tick=Date.now()
 }
 Rectangle {
  anchors.fill:parent
  gradient:Gradient {
   GradientStop {position:0;color:stage.ink[0]}
   GradientStop {position:1;color:stage.ink[1]}
  }
 }
 // 240 x 340 backing store. Redraw on a scene change only. The scene graph
 // animates this texture; it is never repainted at the playback clock rate.
 Canvas {
  id:decor;objectName:"FoliaDecor"
  x:0;y:80;width:240;height:340;transformOrigin:Item.TopLeft
  scale:2;visible:stage.mode!=="still"
  property string styleKey:stage.mode
  property int scene:styleKey==="hanabi"||styleKey==="tempera"?stage.focusIndex%5:0
  onStyleKeyChanged:requestPaint()
  onSceneChanged:requestPaint()
  onAvailableChanged:if(available)requestPaint()
  onVisibleChanged:if(visible)requestPaint()
  onPaint:Layout.paint(getContext("2d"),styleKey,scene,Layout.style(styleKey)[2])
  transform:Translate {
   y:stage.mode==="nebbia"?(stage.position%4000)/140-14:
     stage.mode==="lumiere"?Math.sin(stage.phase*.7)*9:
     stage.mode==="hanabi"?(1-stage.enter)*28:0
   x:stage.mode==="machi"?10*Math.sin(stage.phase*.22):
     stage.mode==="metaphor"?12*Math.cos(stage.phase*.55):0
  }
  opacity:stage.mode==="hanabi"?.48+.52*Math.sin(stage.progress*Math.PI):
          stage.mode==="lumiere"?.78+.2*Math.sin(stage.phase):1
 }
 // Static chrome stays out of the lyric hit area, with a reserved pause target.
 Row {
  x:32;y:98;spacing:9
  Rectangle {width:6;height:6;radius:3;y:10;color:stage.ink[2]}
  Text {font.family:stage.face;font.pixelSize:17;color:stage.ink[2]
   text:stage.cloud?stage.cloud.lyricStyles[stage.cloud.lyricStyleIndex].name+"   /   轻量版":""}
 }
 Text {
  x:296;y:97;width:152;horizontalAlignment:Text.AlignRight
  font.family:stage.face;font.pixelSize:17;color:stage.ink[3];opacity:.63
  text:stage.lines.length?(stage.cursor+1)+"   /   "+stage.lines.length:""
 }
 Repeater {
  id:rows;model:stage.cloudy?0:7
  delegate:Item {
   id:row
   readonly property int distance:index-3
   readonly property int lineIndex:stage.focusIndex+distance
   readonly property var line:stage.lines[lineIndex]||null
   readonly property bool selected:distance===0
   readonly property var pose:Layout.row(stage.mode,distance,lineIndex,line?line.at:0,line?line.text.length:0)
   readonly property bool bubble:stage.mode==="cappella"
   readonly property bool single:stage.mode==="fume"||stage.mode==="monet"||bubble||stage.mode==="pendolo"
   readonly property real entry:stage.mode==="still"?1:stage.enter
   visible:!!line&&pose.show&&(!selected||!stage.ring.length)
   objectName:"FoliaRow"+index
   width:pose.w;height:selected?(single?80:126):60
   x:pose.x-width/2+pose.dx*(1-entry)
   y:pose.y-height/2+pose.dy*(1-entry)+(stage.breathing?stage.breathing.y:0)-
     (selected?stage.lift*9:0)+(stage.mode==="pendolo"?Math.sin(stage.phase*.9)*4:0)
   rotation:pose.angle+(stage.mode==="tilt"?(1-entry)*9:stage.mode==="pendolo"?Math.sin(stage.phase*.8)*2:0)
   opacity:pose.alpha*(.66+.34*entry)*(selected&&stage.cursor<0?.58:1)
   scale:!selected?1:stage.breathing?stage.breathing.scale:
         stage.mode==="cadenza"?.90+.10*Layout.spring(stage.age):
         stage.mode==="diorama"?.8+.2*entry:
         stage.mode==="hanabi"?.84+.16*entry:
         stage.mode==="metaphor"?.93+.07*Math.sin(stage.progress*Math.PI):
         stage.mode==="tilt"?1+.04*stage.lift:1
   Rectangle {
    visible:row.bubble
    width:Math.min(row.width+32,label.contentWidth+36);height:Math.min(row.height+14,label.contentHeight+22)
    y:(parent.height-height)/2;x:row.pose.align<0?-16:row.width-width+16
    radius:19;color:row.selected?stage.ink[2]:"#23ffffff"
   }
   Text {
    id:label;objectName:"FoliaText"+index;anchors.fill:parent
    text:row.visible&&row.line?row.line.text:"";textFormat:Text.PlainText
    font.family:stage.face;font.bold:row.pose.bold
    font.pixelSize:row.selected&&row.single?stage.fitSize(text,width,height,row.pose.size):row.pose.size
    fontSizeMode:Text.Fit;minimumPixelSize:row.selected?18:15
    color:row.selected&&row.bubble?stage.ink[0]:row.selected&&stage.mode==="fume"?stage.ink[2]:stage.ink[3]
    horizontalAlignment:row.pose.align<0?Text.AlignLeft:row.pose.align>0?Text.AlignRight:Text.AlignHCenter
    verticalAlignment:Text.AlignVCenter;wrapMode:Text.Wrap
    maximumLineCount:row.selected?(row.single?2:3):1;elide:Text.ElideRight
   }
   Rectangle {
    visible:stage.mode==="partita";height:1;y:parent.height-3
    color:stage.ink[2];opacity:row.selected?.72:.35
    width:row.width*(row.selected?.24+.76*stage.progress:1)
    x:row.pose.align<0?0:row.width-width
    Rectangle {x:row.pose.align<0?0:parent.width-1;y:-16;height:23;width:1;color:stage.ink[2]}
   }
   Rectangle {visible:stage.mode==="monet"&&row.selected;x:-19;y:8;width:3;height:parent.height-16;radius:2;color:stage.ink[2]}
  }
 }
 Loader {
  id:cloudyLoader;anchors.fill:parent;active:stage.cloudy
  sourceComponent:Component { CloudyStage { timeline:stage } }
 }
 // At most 12 plain glyphs, with no texture or blur per glyph. A compact
 // projection follows Claddagh's depth curve and preserves reading order.
 Repeater {
  model:stage.ring.length
  delegate:Text {
   readonly property real angle:(index-(stage.ring.length-1)/2)*Math.min(.32,1.82/Math.max(1,stage.ring.length-1))+
                                (stage.progress-.5)*.34
   readonly property real depth:(1+Math.cos(angle))*.5
   readonly property real shift:206*(.69*angle+.31*Math.sin(angle)*(.35+.65*Math.pow(depth,1.2)))
   x:240+shift*.82-width/2
   y:356-shift*.56+Math.cos(angle)*18-height/2
   font.family:stage.face;font.bold:true;font.pixelSize:Math.min(40,Math.floor(286/stage.ring.length))
   scale:.42+.58*Math.pow(depth,3);rotation:-14+angle*12;opacity:depth;color:stage.ink[3]
   text:stage.ring[index]||"";textFormat:Text.PlainText
  }
 }
 Text {
  anchors.centerIn:parent;visible:!stage.lines.length;text:"暂无同步歌词"
  font.pixelSize:25;font.family:stage.face;color:stage.ink[3]
 }
 Text {
  x:35;y:636;width:410;height:60;text:cloudyLoader.item&&cloudyLoader.item.quiet?"":stage.translation;textFormat:Text.PlainText
  font.family:stage.face;font.pixelSize:20;color:stage.ink[3];opacity:.78
  horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
  wrapMode:Text.Wrap;maximumLineCount:2;elide:Text.ElideRight
 }
 Rectangle {
  x:36;y:716;width:408;height:2;color:"#28ffffff";visible:!!stage.lines.length
  Rectangle {width:parent.width*stage.progress;height:2;color:stage.ink[2]}
 }
 Text {
  x:36;y:737;width:408;color:stage.ink[3];opacity:.7
  font.family:stage.face;font.pixelSize:18;textFormat:Text.PlainText;elide:Text.ElideRight
  text:stage.stream.song?(stage.stream.song.name||"")+(stage.stream.song.artist?"   ·   "+stage.stream.song.artist:""):""
 }
}
