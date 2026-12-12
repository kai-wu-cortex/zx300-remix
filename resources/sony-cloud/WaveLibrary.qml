// SPDX-License-Identifier: MIT
// Independent 480 x 800 implementation. Only cached entries are passed in.
import QtQuick 2.3
Item {
 id:wave
 objectName:"WaveLibrary"
 property var host:null
 property string face:host?host.uiFont:"sans-serif"
 property int section:0
 property int selected:0
 property bool showWall:false
 property bool hasSelection:false
 property int mode:0
 property bool flipped:false
 property bool loading:false
 property bool statsPending:false
 property bool checking:false
 property int pressure:0
 property var stats:({})
 property var snapshot:({})
 property real lastFrame:0
 property var tracks:host?host.rows:[]
 property var chosen:tracks[selected]||({})
 property var playing:host?host.player:({})
 property var current:host?host.song:({})
 property bool audible:!!playing.running&&!playing.paused&&!playing.waiting
 property bool hasPlayer:!!playing.running&&!!current.id
 property var displaySong:hasPlayer?current:chosen
 property bool moving:!!body.item&&section===0&&!!body.item.moving
 property var scenes:["粒子专辑","黑洞","音域回响","粒子球"]
 property color bright:"#f7f7fb"
 property color dim:"#b8b7ca"
 property color mint:"#b8f8de"
 function pick(i){
  if(i<0||i>=tracks.length)return;
  if(hasSelection&&selected===i)host.playFlow(i);
  else {selected=i;hasSelection=true;}
 }
 function play(){
  if(section===1&&hasPlayer)host.action("toggle");
  else if(chosen.id){
   if(section===0)host.playFlow(selected);
   else host.action("play","",{queue:tracks,index:selected,offline:true});
  }
 }
 function refreshCard(){
  if(!host||!host.api||section!==2||statsPending)return;
  statsPending=true;
  host.request("GET","wave-card",null,function(code,text){
   if(!wave)return;
   wave.statsPending=false;
   if(code===200&&text.length<4096){try{wave.stats=JSON.parse(text)||{};}catch(e){}}
  });
 }
 function sample(){
  if(!host||!host.api||loading||section!==1||!audible||pressure===2)return;
  loading=true;
  host.request("GET","analysis/0",null,function(code,text){
   if(!wave)return;
   wave.loading=false;
   if(wave.section!==1||!wave.audible||wave.pressure===2)return;
   if(code===200&&text.length<=8192){
    try{var d=JSON.parse(text);if(d&&d.live&&d.left&&d.left.length===64){wave.snapshot=d;wave.lastFrame=Date.now();return;}}catch(e){}
   }
   wave.snapshot=({});
  });
 }
 function health(){
  if(!host||!host.api||checking)return;
  checking=true;host.request("GET","analysis-health",null,function(code,text){
   if(!wave)return;
   wave.checking=false;
   if(code===200&&text.length<160){try{var d=JSON.parse(text);if(d.pressure>=0&&d.pressure<=2)wave.pressure=d.pressure;}catch(e){}}
  });
 }
 function timeText(sec){
  if(typeof sec!=="number")return "暂无记录";
  return sec>=3600?Math.floor(sec/3600)+" 小时 "+Math.floor(sec%3600/60)+" 分":sec>=60?Math.floor(sec/60)+" 分 "+sec%60+" 秒":sec+" 秒";
 }
 onSectionChanged:{snapshot=({});flipped=false;refreshCard();}
 onAudibleChanged:if(!audible)snapshot=({})
 onPressureChanged:if(pressure===2)snapshot=({})
 Timer {running:wave.visible;repeat:true;triggeredOnStart:true;interval:1500;onTriggered:wave.health()}
 Timer {running:wave.visible&&wave.section===2;repeat:true;interval:5000;onTriggered:wave.refreshCard()}
 Timer {running:wave.visible&&wave.section===1&&wave.audible&&wave.pressure<2;repeat:true;triggeredOnStart:true;interval:wave.pressure?250:100;onTriggered:wave.sample()}
 Rectangle {anchors.fill:parent;gradient:Gradient {GradientStop {position:0;color:wave.section===0?"#131416":"#242333"} GradientStop {position:0.48;color:wave.section===0?"#030405":"#101018"} GradientStop {position:1;color:wave.section===0?"#141619":"#14151e"}}}
 Row {
  x:18;y:87;spacing:4
  Repeater {
   model:["封面漫游","WAVE 空间","WAVE CARD"]
   Rectangle {
    width:145;height:46;radius:23;color:index===wave.section?"#edefef":"transparent"
    Text {anchors.centerIn:parent;font.family:wave.face;font.pixelSize:17;font.bold:true;color:index===wave.section?"#16151d":wave.dim;text:modelData}
    MouseArea {objectName:"WaveTab"+index;anchors.fill:parent;onClicked:wave.section=index}
   }
  }
 }
 Loader {
  id:body;x:6;y:152;width:468;height:wave.section===2?622:468
  active:wave.pressure!==2||wave.section===2
  sourceComponent:wave.section===0?(wave.showWall?wall:albumFlow):wave.section===1?space:card
 }
 Text {visible:!body.active;anchors.centerIn:parent;font.family:wave.face;color:wave.dim;font.pixelSize:20;text:"内存紧张，画面已暂停"}
 Component {
  id:albumFlow
  Item {
   id:strip;objectName:"CloudCoverFlow";clip:true
   property int count:wave.tracks.length
   property real position:0
   property int currentIndex:wave.selected
   property bool moving:gesture.dragging||snap.running
   function wrap(i){return count?(i%count+count)%count:0;}
   function settle(to){
    snap.stop();
    if(!count)return;
    wave.selected=wrap(to);wave.hasSelection=false;
    snap.from=position;snap.to=to;snap.start();
   }
   Component.onCompleted:position=wave.selected
   NumberAnimation {id:snap;target:strip;property:"position";duration:280;easing.type:Easing.OutCubic}
   // Only recycle jackets outside the viewport. A drag never rebuilds the library.
   Repeater {
    model:strip.count===2?4:Math.min(7,strip.count)
    Item {
     id:jacket
     property int span:strip.count===2?4:Math.min(7,strip.count)
     property int logical:index+span*Math.round((strip.position-index)/Math.max(1,span))
     property int row:strip.wrap(logical)
     property var song:wave.tracks[row]||({})
     property real delta:logical-strip.position
     property real depth:Math.abs(delta)
     property real turn:Math.min(1,depth)
     property int side:delta<0?-1:1
     property real offset:turn*145+Math.max(0,depth-1)*68
     property real angle:side*-70*turn
     property real half:100*Math.cos(angle*Math.PI/180)
     objectName:"WaveJacket"+row
     visible:depth<3.2&&(strip.count!==2||depth<1.5)
     x:strip.width/2+side*offset;y:238;z:5-depth
     opacity:Math.max(0,1-Math.max(0,depth-1)*(strip.count===2?2:.46))
     Item {
      x:-half;y:-183;width:Math.max(56,half*2-5);height:60
      opacity:Math.max(0,1-.28*jacket.turn-Math.max(0,jacket.depth-1)*.9)
      Text {width:parent.width;text:jacket.song.name||"";font.family:wave.face;font.pixelSize:20-jacket.turn*5;font.bold:true;textFormat:Text.PlainText;color:wave.bright;elide:Text.ElideRight}
      Text {width:parent.width;y:30-jacket.turn*5;text:jacket.song.artist||"";font.family:wave.face;font.pixelSize:16-jacket.turn*3;textFormat:Text.PlainText;color:wave.dim;elide:Text.ElideRight}
     }
     Rectangle {
      id:sleeve;x:-100;y:-100;width:200;height:200;color:"#252632"
      transform:Rotation {origin.x:100;origin.y:100;axis.x:0;axis.y:1;axis.z:0;angle:jacket.angle}
      Text {visible:artwork.status!==Image.Ready;anchors.centerIn:parent;font.family:wave.face;font.pixelSize:60;color:"#9293a2";text:"♫"}
      Image {
       id:artwork;anchors.fill:parent;fillMode:Image.PreserveAspectCrop
       source:wave.host.art(jacket.song.id);asynchronous:true;cache:false
       sourceSize.width:wave.pressure?96:200;sourceSize.height:wave.pressure?96:200
      }
      Rectangle {
       anchors.fill:parent;opacity:jacket.turn;rotation:jacket.side*90
       gradient:Gradient {GradientStop {position:0;color:"#08ffffff"} GradientStop {position:.5;color:"#08000000"} GradientStop {position:1;color:"#b0000000"}}
      }
      Rectangle {anchors.fill:parent;color:"transparent";border.color:"#38ffffff"}
     }
     // The outer edge stays legible as the jacket turns almost edge-on.
     Rectangle {
      width:9;height:218;x:jacket.side<0?-jacket.half-12:jacket.half+3;y:-109
      color:"#24242c";border.color:"#58ffffff";opacity:jacket.turn
      Text {anchors.centerIn:parent;rotation:-90;width:192;text:jacket.song.name||"";textFormat:Text.PlainText;elide:Text.ElideRight;font.family:wave.face;font.pixelSize:8;color:"#dedee6";font.letterSpacing:1}
     }
    }
   }
   Repeater {
    model:2
    Rectangle {
     z:6;width:256;height:52;x:index?314:-102;y:212;rotation:index?90:-90
     gradient:Gradient {GradientStop {position:0;color:"#ef050608"} GradientStop {position:1;color:"transparent"}}
    }
   }
   Row {
    anchors.horizontalCenter:parent.horizontalCenter;y:402;spacing:6
    Repeater {
     model:Math.min(strip.count,9)
     Rectangle {
      property int first:Math.max(0,Math.min(strip.count-9,strip.currentIndex-4))
      property bool active:index+first===strip.currentIndex
      height:4;width:active?24:5;radius:2;color:active?wave.bright:"#52535a"
     }
    }
   }
   MouseArea {
    id:gesture;anchors.fill:parent;preventStealing:true
    property real startX:0
    property real startY:0
    property real startPos:0
    property bool dragging:false
    property bool interrupted:false
    onPressed:{
     dragging=false;interrupted=snap.running;snap.stop();
     startX=mouseX;startY=mouseY;startPos=strip.position;
    }
    onPositionChanged:{
     if(!pressed)return;
     var dx=startX-mouseX,dy=startY-mouseY;
     if(Math.abs(dx)+Math.abs(dy)>10)dragging=true;
     if(dragging&&strip.count>1)strip.position=startPos+(wave.host.flowVertical?dy:dx)/145;
    }
    onReleased:{
     var dx=mouseX-width/2,dist=Math.abs(dx),target=Math.round(strip.position);
     if(!dragging&&!interrupted&&mouseY>=48&&mouseY<=352&&strip.count){
      if(dist<=100){wave.play();return;}
      var step=dist>189?2:1;
      if(strip.count>=step*2 && (strip.count===2||strip.count!==step*2||dx>0))
       target+=dx<0?-step:step;
     }
     strip.settle(target);dragging=false;
    }
    onCanceled:{strip.settle(Math.round(strip.position));dragging=false;}
   }
  }
 }
 Component {
  id:wall
  GridView {
   id:shelf;objectName:"CloudCoverFlow";clip:true
   model:wave.tracks;cacheBuffer:0
   flow:wave.host.flowVertical?GridView.FlowLeftToRight:GridView.FlowTopToBottom
   cellWidth:count===1?468:count<=4?234:156;cellHeight:cellWidth
   boundsBehavior:Flickable.StopAtBounds
   snapMode:GridView.SnapToRow
   highlightFollowsCurrentItem:false
   currentIndex:wave.selected
   onMovementEnded:{
    var i=indexAt(contentX+cellWidth/2,contentY+cellHeight/2);
    if(i>=0){wave.selected=i;wave.hasSelection=false;}
   }
   delegate:Item {
    id:tile
    property bool focusTile:wave.selected===index
    width:shelf.cellWidth;height:shelf.cellHeight
    scale:focusTile?1:tileHit.pressed ? .92 : .97
    Behavior on scale {NumberAnimation {duration:180;easing.type:Easing.OutCubic}}
    Rectangle {
     anchors.fill:parent;anchors.margins:4;radius:focusTile?0:15
     color:["#514269","#2d5460","#60413f","#3c5266","#425748"][index%5]
     Text {anchors.centerIn:parent;font.family:wave.face;font.pixelSize:36;color:"#e0dcee";text:"♫"}
     Image {
      id:cover;anchors.fill:parent;fillMode:Image.PreserveAspectCrop;source:wave.host.art(modelData.id)
      sourceSize.width:wave.pressure?96:Math.min(256,shelf.cellWidth);sourceSize.height:wave.pressure?96:Math.min(256,shelf.cellHeight)
      asynchronous:true;cache:false
     }
     // Cover only the four corners. No per-tile layer or blur target.
     Repeater {model:tile.focusTile?0:4
      Item {
       width:14;height:14;clip:true;x:index%2?parent.width-14:0;y:index>1?parent.height-14:0
       Rectangle {width:58;height:58;radius:29;border.color:"#14141e";border.width:15;color:"transparent";x:index%2?-29:-15;y:index>1?-29:-15}
      }
     }
     Rectangle {
      anchors.fill:parent;visible:tile.focusTile||cover.status!==Image.Ready
      gradient:Gradient {GradientStop {position:0.48;color:"transparent"} GradientStop {position:1;color:"#d6070812"}}
      Text {x:10;y:parent.height-35;width:parent.width-20;text:modelData.name||"";textFormat:Text.PlainText;font.family:wave.face;font.bold:true;font.pixelSize:17;color:wave.bright;elide:Text.ElideRight}
     }
     Rectangle {anchors.fill:parent;color:"transparent";visible:tile.focusTile;border.width:2;border.color:wave.mint}
    }
    MouseArea {id:tileHit;anchors.fill:parent;objectName:"CloudFlowCard"+index;onClicked:wave.pick(index)}
   }
  }
 }
 Item {
  visible:wave.section!==2;x:20;y:637;width:440;height:149
  Rectangle {x:-9;y:-12;width:458;height:88;radius:22;color:"#10ffffff";border.color:"#12ffffff";visible:wave.section===0}
  Image {
   visible:wave.section===0;width:56;height:56;y:4;source:visible?wave.host.art(wave.displaySong.id):""
   asynchronous:true;sourceSize.width:56;sourceSize.height:56;fillMode:Image.PreserveAspectCrop
   Text {visible:parent.status!==Image.Ready;anchors.centerIn:parent;text:"♫";color:wave.dim;font.pixelSize:25}
  }
  Text {x:wave.section===0?70:0;width:342-x;elide:Text.ElideRight;font.family:wave.face;font.bold:true;font.pixelSize:26;color:wave.bright;text:wave.displaySong.name||"暂无歌曲";textFormat:Text.PlainText}
  Text {x:wave.section===0?70:0;y:39;width:342-x;elide:Text.ElideRight;font.family:wave.face;font.pixelSize:18;color:wave.dim;text:wave.displaySong.artist||"";textFormat:Text.PlainText}
  Rectangle {
   x:372;width:64;height:64;radius:32;color:wave.mint
   Text {anchors.centerIn:parent;font.family:wave.face;font.pixelSize:23;font.bold:true;color:"#112226";text:wave.hasPlayer&&wave.audible?"Ⅱ":"▶"}
   MouseArea {anchors.fill:parent;objectName:"WavePlay";onClicked:if(wave.hasPlayer)wave.host.action("toggle");else wave.play()}
  }
  Item {
   visible:wave.section===0;y:90;width:parent.width;height:53
   Text {y:14;color:wave.dim;font.family:wave.face;font.pixelSize:17;text:(wave.selected+1)+"  /  "+wave.tracks.length+"   ·   离线"}
   Rectangle {
    x:146;width:108;height:52;radius:26;color:"#18ffffff";border.color:"#28ffffff"
    Text {anchors.centerIn:parent;font.family:wave.face;color:wave.bright;font.pixelSize:17;text:wave.showWall?"封面流":"唱片墙"}
    MouseArea {objectName:"WaveLayout";anchors.fill:parent;onClicked:{wave.showWall=!wave.showWall;wave.hasSelection=false;}}
   }
   Rectangle {
    x:262;width:175;height:52;radius:26;color:"#18ffffff";border.color:"#28ffffff"
    Text {anchors.centerIn:parent;font.family:wave.face;color:wave.bright;font.pixelSize:17;text:wave.host.flowVertical?"切换横向浏览":"切换纵向浏览"}
    MouseArea {objectName:"CloudFlowOrientation";anchors.fill:parent;onClicked:wave.host.flowVertical=!wave.host.flowVertical}
   }
  }
  Row {
   visible:wave.section===1;y:81;spacing:4
   Repeater {
    model:wave.scenes
    Rectangle {
     width:107;height:52;radius:26;color:wave.mode===index?"#443950":"#0cffffff"
     Text {anchors.centerIn:parent;color:wave.mode===index?wave.bright:wave.dim;text:modelData;font.family:wave.face;font.pixelSize:17}
     MouseArea {anchors.fill:parent;objectName:"WaveScene"+index;onClicked:wave.mode=index}
    }
   }
  }
 }
 Component {
  id:space
  Item {
   id:stage
   property int frame:0
   property bool drawing:false
   property int effect:wave.mode
   Canvas {
    anchors.centerIn:parent;width:156;height:156;scale:3
    property int kind:wave.mode
    onKindChanged:requestPaint()
    onPaint:{
     var c=getContext("2d");c.reset();c.clearRect(0,0,156,156);
     var g=c.createRadialGradient(78,78,6,78,78,78);
     g.addColorStop(0,kind===1?"#c98e58":"#406279");g.addColorStop(.55,kind===1?"#54354b":"#353459");
     g.addColorStop(1,"transparent");c.fillStyle=g;c.fillRect(0,0,156,156);
    }
   }
   onEffectChanged:particles.requestPaint()
   Timer {
    interval:wave.pressure?100:40;repeat:true;running:stage.visible&&wave.audible
    onTriggered:if(!stage.drawing){stage.frame++;particles.requestPaint();}
   }
   Image {
    id:sceneCover;visible:wave.mode===0||wave.mode===2;anchors.horizontalCenter:parent.horizontalCenter
    y:wave.mode===0?119:70;width:wave.mode===0?230:148;height:width
    source:wave.host.art(wave.displaySong.id);sourceSize.width:230;sourceSize.height:230
    asynchronous:true;fillMode:Image.PreserveAspectCrop
   }
   Text {
    visible:sceneCover.visible&&sceneCover.status!==Image.Ready;anchors.centerIn:sceneCover
    text:"♫";color:wave.mint;font.pixelSize:68
   }
   Canvas {
    id:particles;objectName:"WaveVisualizer"
    anchors.centerIn:parent;width:300;height:300;scale:1.56;renderStrategy:Canvas.Threaded
    onPainted:stage.drawing=false
    onPaint:{
     stage.drawing=true;
     var c=getContext("2d"),t=stage.frame*.048,mode=stage.effect;
     c.reset();c.clearRect(0,0,300,300);c.translate(150,150);
     var bins=Date.now()-wave.lastFrame<600?wave.snapshot.left:null;
     function amp(i){return bins?Math.max(0,Math.min(1,(bins[i%64]+76)/76)):0;}
     var n=wave.pressure?140:360,pi=Math.PI;
     if(mode===1){
      c.save();c.rotate(-.29);c.scale(1,.42);
      for(var ring=0;ring<10;ring++){
       c.beginPath();c.arc(0,0,50+ring*7+amp(ring)*5,0,pi*2);
       c.globalAlpha=.33-.025*ring;c.strokeStyle=ring%2?"#ffe8ac":"#fc926c";c.lineWidth=1.6;c.stroke();
      }
      c.restore();
     }
     for(var layer=0;layer<3;layer++){
      c.fillStyle=layer===0?"#9285fa":layer===1?"#91fae0":"#fff5d6";
      c.globalAlpha=.45+layer*.24;c.beginPath();
      for(var i=layer;i<n;i+=3){
       var u=i/n,a=i*2.399963+(.15+layer*.06)*t,e=amp(i),x,y,r;
       if(mode===0){
        var side=Math.floor(u*4),s=(u*4-side)*2-1;
        r=79+7*Math.sin(i+t)+e*38;
        x=side===0?r:side===2?-r:s*r;y=side===1?r:side===3?-r:s*r;
       }else if(mode===1){
        r=37+u*101;
        a=u*16+t*(2.5-1.8*u)+layer*.11;
        x=Math.cos(a)*(r+e*12);y=Math.sin(a)*r*.44-x*.29+Math.cos(i*31)*e*10;
       }else if(mode===2){
        x=(u-.5)*284;
        y=45+layer*21+Math.sin(u*18+t*2+layer)*(.2+amp(Math.floor(u*63)))*33+Math.sin(i*5)*6;
       }else{
        var v=2*u-1,q=Math.sqrt(1-v*v);
        r=100+e*30;
        x=r*q*Math.cos(a);y=r*(v*.86+.5*q*Math.sin(a));
       }
       var size=(.8+layer*.34+e)*(wave.pressure?1.3:1);
       c.rect(x,y,size,size);
      }
      c.fill();
     }
     if(mode===1){
      c.globalAlpha=1;c.fillStyle="#060710";c.beginPath();c.arc(0,0,34,0,pi*2);c.fill();
      c.strokeStyle="#ffe5c0";c.lineWidth=1.4;c.stroke();
      c.beginPath();c.moveTo(-39,12);c.quadraticCurveTo(2,-4,39,-11);c.stroke();
     }
    }
   }
   Text {anchors.horizontalCenter:parent.horizontalCenter;y:438;font.family:wave.face;font.pixelSize:15;color:wave.dim
    text:!wave.audible?"播放音乐后随节奏律动":wave.snapshot.live?"●  LIVE   /   "+wave.scenes[wave.mode]:wave.scenes[wave.mode]}
   MouseArea {
    anchors.fill:parent;property real sx
    onPressed:sx=mouseX
    onReleased:if(Math.abs(mouseX-sx)>48)wave.mode=(wave.mode+(mouseX<sx?1:3))%4
   }
  }
 }
 Component {
  id:card
  Item {
   Rectangle {
    id:plastic;objectName:"WaveIdentity"
    x:38;y:11;width:392;height:525;radius:32
    property bool backSide:turn.angle>90
    gradient:Gradient {
     GradientStop {position:0;color:plastic.backSide?"#20363e":"#7377ae"}
     GradientStop {position:.47;color:plastic.backSide?"#14232d":"#47446f"}
     GradientStop {position:1;color:"#19192a"}
    }
    border.width:1;border.color:"#65ffffff"
    transform:Rotation {id:turn;origin.x:196;origin.y:262;axis.x:0;axis.y:1;axis.z:0;angle:wave.flipped?180:0
     Behavior on angle {enabled:wave.pressure===0;NumberAnimation {duration:460;easing.type:Easing.InOutCubic}}}
    Item {
     anchors.fill:parent;visible:!plastic.backSide
     Text {x:30;y:29;text:"W A V E    /    C A R D";font.pixelSize:17;font.bold:true;color:wave.bright}
     Text {x:30;y:68;text:"ZX300   ·   本机听歌档案";font.family:wave.face;font.pixelSize:16;color:"#d4daec"}
     Repeater {
      model:24
      Rectangle {x:48+index*5;y:137;width:176;height:176;radius:85;color:"transparent";border.width:2
       rotation:index*7;border.color:Qt.hsla(.47+index*.012,.74,.79,.8)
       transform:Scale {origin.x:88;origin.y:88;xScale:.42+.23*Math.sin(index/4);yScale:1}}
     }
     Text {x:30;y:350;width:332;font.family:wave.face;color:wave.bright;font.pixelSize:33;font.bold:true
      elide:Text.ElideRight;textFormat:Text.PlainText;text:wave.host.account||"本机听众"}
     Rectangle {x:30;y:414;width:332;height:1;color:"#50ffffff"}
     Text {x:30;y:443;font.pixelSize:20;color:wave.mint;font.family:wave.face;text:"本机 LV. "+(wave.stats.level||"—")}
     Text {anchors.right:parent.right;anchors.rightMargin:30;y:443;font.pixelSize:20;color:wave.bright;font.family:wave.face;text:"乐龄  "+(wave.stats.days?wave.stats.days+" 天":"—")}
    }
    Item {
     visible:plastic.backSide;anchors.fill:parent
     transform:Rotation {origin.x:196;origin.y:262;axis.x:0;axis.y:1;axis.z:0;angle:180}
     Text {x:30;y:28;color:wave.mint;text:"W E E K L Y    /    本 周";font.pixelSize:18;font.family:wave.face}
     Repeater {
      model:["累计听歌","最爱的歌手","最爱的歌曲"]
      Item {
       x:30;y:104+index*134;width:332;height:125
       Text {font.family:wave.face;font.pixelSize:18;color:wave.dim;text:modelData}
       Text {y:33;width:332;color:wave.bright;font.pixelSize:27;font.bold:true;font.family:wave.face;elide:Text.ElideRight;textFormat:Text.PlainText
        text:index===0?wave.timeText(wave.stats.seconds):(index===1?wave.stats.artist:wave.stats.song)||"暂无记录"}
       Rectangle {y:99;width:332;height:1;color:"#30ffffff"}
      }
     }
    }
    MouseArea {objectName:"WaveFlip";anchors.fill:parent;onClicked:wave.flipped=!wave.flipped}
   }
   Text {y:559;width:468;text:"轻点翻面  ·  仅统计本机网易云播放";color:wave.dim;font.family:wave.face;font.pixelSize:17;horizontalAlignment:Text.AlignHCenter}
  }
 }
}
