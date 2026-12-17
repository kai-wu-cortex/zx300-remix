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
 property int selectedColumn:-1
 property bool wide:false
 property bool flipped:false
 property bool statsPending:false
 property bool checking:false
 // Only the native service chooses the budget. Local previews have no API.
 readonly property string healthApi:host&&host.api?host.api:""
 property int healthGeneration:0
 property bool healthRequired:false
 property var artBudget:null
 property bool screenOff:!!artBudget&&artBudget.dark
 readonly property int flowRadius:artBudget?artBudget.radius:healthRequired?0:3
 property int pressure:artBudget?artBudget.level:healthRequired?2:0
 // A shared list thumbnail is sufficient for a normal wall, not a turned
 // sleeve. Keep one texture per jacket at the largest displayed edge.
 readonly property int previewSize:host?host.artThumbnailSize:160
 readonly property bool artEnabled:visible&&section===0&&!screenOff&&pressure<2
 // A transport queue can be an array even when its offline catalog is
 // large. Bound Qt's decoded image cache by count for both representations.
 readonly property bool shareCovers:!pressure&&tracks.length<=20
 property real orientation:0
 property bool fading:false
 readonly property bool turning:fading||(wide?orientation<1:orientation>0)
 readonly property bool fullView:wide||orientation>0||fading
 property var stats:({})
 property var tracks:host?host.rows:[]
 property var catalogProvider:host
 readonly property bool indexed:!!tracks.catalog&&!Array.isArray(tracks)
 readonly property var emptySong:({})
 property bool positioned:false
 // Capture the entry point once. Later selection belongs to the browser.
 Component.onCompleted:{
  var start=host?Number(host.waveStartIndex):0;
  if(start>0&&start<tracks.length){
   selected=Math.floor(start);
   if(body.item&&section===0&&!showWall)body.item.position=selected;
  }
  positioned=true;
  health();
 }
 // The catalog is a count plus a generation. Read only the bound sleeves
 // and focus row. A miss stays blank until the host publishes a revision.
 function trackAt(i){
  if(i<0||i>=tracks.length)return emptySong;
  if(!indexed)return tracks[i]||emptySong;
  if(!positioned||!visible||section!==0||screenOff||pressure===2||
     !catalogProvider||typeof catalogProvider.catalogRow!=="function")return emptySong;
  var revision=catalogProvider.catalogRevision;
  return catalogProvider.catalogRow(i)||emptySong;
 }
 function coverUrl(row){
  return artEnabled&&row&&row.id?(host.cachedArt?host.cachedArt(row):host.art(row.id)):"";
 }
 function visibleArtIds(){
  var rows=visibleArtRows(),ids=[];
  for(var i=0;i<rows.length;i++)ids.push(String(rows[i].id));
  return ids;
 }
 function visibleArtRows(){
  if(!body.item||section!==0||screenOff||turning||pressure===2||!visible)return [];
  if(showWall)return body.item.visibleRows();
  var rows=[],strip=body.item,len=tracks.length;
  if(!len||strip.moving)return rows;
  var order=[0,1,-1,2,-2,3,-3];
  for(var i=0;i<Math.min(order.length,len);i++){
   var song=strip.boundSong(Math.round(strip.position)+order[i]);
   if(song&&song.id)rows.push(song);
  }
  return rows;
 }
 property var chosen:trackAt(selected)
 property var playing:host?host.player:({})
 property var current:host?host.song:({})
 property bool audible:!!playing.running&&!playing.paused&&!playing.waiting
 property bool hasPlayer:!!playing.running&&!!current.id
 property var displaySong:hasPlayer?current:chosen
 property bool moving:!!body.item&&section===0&&!!body.item.moving
 property color bright:"#f7f7fb"
 property color dim:"#b8b7ca"
 property color mint:"#b8f8de"
 function pick(i,column){
  if(!trackAt(i).id)return;
  if(hasSelection&&selected===i)host.playFlow(i);
  else {selected=i;selectedColumn=column;hasSelection=true;}
 }
 function play(){if(chosen.id)host.playFlow(selected);}
 function beginMotion(x){return {x:x,at:Date.now(),speed:0};}
 function trackMotion(m,x){
  var now=Date.now(),elapsed=now-m.at;
  if(elapsed<5)return;
  var v=(m.x-x)*1000/elapsed;
  m.speed=elapsed>115?0:m.speed*v>0 ? .35*m.speed+.65*v:v;
  m.at=now;m.x=x;
 }
 function velocity(m){
  return Date.now()-m.at>95?0:Math.max(-2800,Math.min(2800,m.speed));
 }
 function refreshCard(){
  if(!host||!host.api||section!==1||statsPending)return;
  statsPending=true;
  host.request("GET","wave-card",null,function(code,text){
   if(!wave)return;
   wave.statsPending=false;
   if(code===200&&text.length<4096){try{wave.stats=JSON.parse(text)||{};}catch(e){}}
  });
 }
 onHealthApiChanged:{
  // Losing a live endpoint must not turn this view into a local preview.
  if(healthApi)healthRequired=true;
  healthGeneration++;checking=false;artBudget=null;
  if(positioned)health();
 }
 function health(){
  if(!healthApi||checking||!visible)return;
  var generation=healthGeneration;
  checking=true;host.request("GET","analysis-health",null,function(code,text){
   if(!wave||generation!==wave.healthGeneration)return;
   wave.checking=false;
   if(code===200&&typeof text==="string"&&text.length<160){
    try{
     var d=JSON.parse(text),legacy=d.artPressure===undefined;
     var level=legacy?d.pressure:d.artPressure;
     var radius=legacy&&d.flowRadius===undefined?3:d.flowRadius;
     if((level===0||level===1||level===2)&&(radius===0||radius===1||radius===2||radius===3)&&
        (d.dark===undefined||typeof d.dark==="boolean")){
      wave.artBudget={level:level,radius:radius,dark:d.dark===true};
      return;
     }
    }catch(e){}
   }
   // NativeCloud delivers a zero status on timeout. Retire stale permission.
   wave.artBudget=null;
  });
 }
 function timeText(sec){
  if(typeof sec!=="number")return "暂无记录";
  return sec>=3600?Math.floor(sec/3600)+" 小时 "+Math.floor(sec%3600/60)+" 分":sec>=60?Math.floor(sec/60)+" 分 "+sec%60+" 秒":sec+" 秒";
 }
 onSectionChanged:{wide=false;flipped=false;refreshCard();}
 // Stop explicitly if the art loader is suspended mid-turn. The exit must
 // remain usable even when the next animation tick cannot be delivered.
 function turn(animate){
  rotateBody.stop();
  wallFade.stop();
  shade.opacity=0;
  fading=false;
  var end=wide?1:0;
  if(!animate||orientation===end){orientation=end;return;}
  if(showWall){fading=true;wallFade.start();return;}
  rotateBody.from=orientation;rotateBody.to=end;rotateBody.start();
 }
 NumberAnimation {id:rotateBody;target:wave;property:"orientation";duration:380;easing.type:Easing.InOutCubic}
 // The wall only changes layout once, while covered. No second scene,
 // snapshot texture, per-tile opacity animation or intermediate clip transform.
 Rectangle {id:shade;objectName:"WaveWallFade";anchors.fill:parent;z:10;color:"#090a0c";opacity:0;visible:opacity>0}
 SequentialAnimation {
  id:wallFade
  NumberAnimation {target:shade;property:"opacity";to:1;duration:130;easing.type:Easing.InOutQuad}
  // Let the two prewarmed lanes finish without exposing half-filled rows.
  // Never block the return on the network or a missing cover.
  PauseAnimation {duration:wave.wide?72:16}
  ScriptAction {script:wave.orientation=wave.wide?1:0}
  NumberAnimation {target:shade;property:"opacity";to:0;duration:160;easing.type:Easing.InOutQuad}
  ScriptAction {script:wave.fading=false}
 }
 onWideChanged:turn(visible&&!screenOff&&pressure<2&&section===0)
 onPressureChanged:if(positioned&&pressure===2)turn(false)
 onScreenOffChanged:{
  if(screenOff)turn(false);
  else if(showWall&&section===0&&body.item)body.item.startImages();
 }
 Timer {running:wave.visible&&!!wave.healthApi;repeat:true;interval:1500;onTriggered:wave.health()}
 Timer {running:wave.visible&&wave.section===1;repeat:true;interval:5000;onTriggered:wave.refreshCard()}
 Rectangle {anchors.fill:parent;visible:wave.fullView;color:"#090a0c"}
 Rectangle {anchors.fill:parent;visible:!wave.fullView;gradient:Gradient {GradientStop {position:0;color:wave.section===0?"#131416":"#242333"} GradientStop {position:0.48;color:wave.section===0?"#030405":"#101018"} GradientStop {position:1;color:wave.section===0?"#141619":"#14151e"}}}
 Row {
  visible:!wave.fullView;x:18;y:87;spacing:4
  Repeater {
   model:["封面漫游","WAVE CARD"]
   Rectangle {
    width:220;height:46;radius:23;color:index===wave.section?"#edefef":"transparent"
    Text {anchors.centerIn:parent;font.family:wave.face;font.pixelSize:17;font.bold:true;color:index===wave.section?"#16151d":wave.dim;text:modelData}
    MouseArea {objectName:"WaveTab"+index;anchors.fill:parent;onClicked:wave.section=index}
   }
  }
 }
 Loader {
  id:body;objectName:"WaveBody"
  x:(wave.width-width)/2;y:152+8*wave.orientation
  width:468+332*wave.orientation;height:wave.section===1?622:468+12*wave.orientation
  rotation:wave.orientation*90
  // Fit the moving rectangle inside the physical display. Animate the
  // existing scene directly, without allocating a second full-screen layer.
  property real radians:rotation*Math.PI/180
  scale:wave.turning&&!wave.showWall?Math.min(1,wave.width/(width*Math.cos(radians)+height*Math.sin(radians))):1
  enabled:!wave.turning
  active:wave.pressure!==2||wave.section===1
  sourceComponent:wave.section===0?(wave.showWall?wall:albumFlow):card
 }
 // Keep the return control available even when memory pressure unloads the art.
 Item {
  visible:wave.wide&&!wave.turning&&body.rotation===90;z:9;anchors.fill:body;rotation:body.rotation
  Rectangle {
   anchors.right:parent.right;anchors.rightMargin:16;y:14;width:96;height:46;radius:23
   color:portraitHit.pressed?"#ee464952":"#d9212328";border.color:"#55ffffff"
   Rectangle {
    x:18;y:12;width:15;height:22;radius:3;color:"transparent";border.width:2;border.color:wave.bright
    Rectangle {anchors.horizontalCenter:parent.horizontalCenter;y:16;width:5;height:2;radius:1;color:wave.bright}
   }
   Text {x:42;anchors.verticalCenter:parent.verticalCenter;text:"竖屏";font.family:wave.face;font.pixelSize:18;color:wave.bright}
   MouseArea {
    id:portraitHit;objectName:"WavePortrait";anchors.fill:parent;anchors.margins:-6
    preventStealing:true;onClicked:wave.wide=false
   }
  }
 }
 // With a clockwise display rotation the logical left edge is the physical top.
 MouseArea {
  objectName:"WaveExitEdge";visible:wave.wide;z:8;width:480;height:26;preventStealing:true
  property real start:0
  onPressed:start=mouseY
  onReleased:if(mouseY-start>=60)wave.wide=false
 }
 Text {rotation:wave.wide?90:0;visible:!body.active;anchors.centerIn:parent;font.family:wave.face;color:wave.dim;font.pixelSize:20
  text:wave.artBudget?"内存紧张，画面已暂停":"正在等待封面服务…"}
 Component {
  id:albumFlow
  Item {
   id:strip;objectName:"CloudCoverFlow";clip:true
   property int count:wave.tracks.length
   property real position:0
   property real zoom:1+.32*wave.orientation
   property real midY:238+32*wave.orientation
   property int currentIndex:wave.selected
   property bool moving:gesture.dragging||snap.running
   function wrap(i){return count?(i%count+count)%count:0;}
   // Artwork polling reads the jackets already on screen. It should never
   // schedule a catalog request just to find out which covers are missing.
   function boundSong(n){
    var size=jackets.count;
    if(!size)return null;
    var jacket=jackets.itemAt((n%size+size)%size);
    // Healthy sessions may prefetch both neighbors from disk or network.
    // Under pressure even missing artwork must be on screen to fetch it.
    return jacket&&jacket.row===wrap(n)&&jacket.inRadius&&(!wave.pressure||jacket.needsImage)?jacket.song:null;
   }
   function settle(to,seconds){
    snap.stop();
    if(!count)return;
    wave.selected=wrap(to);wave.hasSelection=false;
    if(Math.abs(to-position)<.001){position=to;return;}
    snap.duration=Math.max(240,Math.round(1000*(seconds||0)));
    snap.from=position;snap.to=to;snap.start();
   }
   property bool settledOnEntry:false
   Component.onCompleted:{position=wave.selected;settledOnEntry=true;}
   NumberAnimation {id:snap;target:strip;property:"position";duration:280;easing.type:Easing.OutQuad}
   // Only recycle jackets outside the viewport. A drag never rebuilds the library.
   Repeater {
    id:jackets
    model:strip.count===2?4:Math.min(7,strip.count)
    Item {
     id:jacket
     property int span:strip.count===2?4:Math.min(7,strip.count)
     property int logical:index+span*Math.round((strip.position-index)/Math.max(1,span))
     property int row:strip.wrap(logical)
     property var song:strip.settledOnEntry?wave.trackAt(row):wave.emptySong
     property real delta:logical-strip.position
     property real depth:Math.abs(delta)
     property real turn:Math.min(1,depth)
     property int side:delta<0?-1:1
     // Move the last jacket fully offscreen before recycling it without a vignette.
     property real offset:turn*145+Math.max(0,depth-1)*68+(wave.fullView?Math.max(0,depth-3)*76:0)
     property real angle:side*-70*turn
     property real half:100*Math.cos(angle*Math.PI/180)
     // Retain the seven metadata slots. Only five projected sleeves reach
     // the portrait clip at rest. Allow a small perspective margin, and
     // prewarm both edges during motion so dragging and rotation stay smooth.
     // Keep the same delegates and URLs for the overlap as the focus moves.
     readonly property bool inRadius:Math.abs(logical-Math.round(strip.position))<=wave.flowRadius
     readonly property bool needsImage:inRadius&&visible&&(strip.moving||wave.turning||
         (offset-half-8)*strip.zoom<strip.width/2)
     objectName:"WaveJacket"+row
     visible:depth<(wave.fullView?3.5:3.2)&&(strip.count!==2||depth<1.5)
     x:strip.width/2+side*offset*strip.zoom;y:strip.midY;scale:strip.zoom;z:5-depth
     opacity:wave.fullView&&strip.count!==2?1:Math.max(0,1-Math.max(0,depth-1)*(strip.count===2?2:.46))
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
       id:artwork;objectName:"WaveArt"+jacket.row;anchors.fill:parent;fillMode:Image.PreserveAspectCrop
       source:jacket.needsImage?wave.coverUrl(jacket.song):"";asynchronous:true;cache:wave.shareCovers
       onStatusChanged:if(status===Image.Error&&wave.host&&wave.host.queueArtRetry)wave.host.queueArtRetry(jacket.song.id)
       sourceSize:Qt.size(264,264);smooth:true
      }
      Rectangle {
       anchors.fill:parent;visible:!wave.fullView;opacity:jacket.turn;rotation:jacket.side*90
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
    model:wave.fullView?0:2
    Rectangle {
     objectName:"WaveEdgeShade"+index;z:6;width:strip.zoom*256;height:52*strip.zoom;x:(index?strip.width-height/2:height/2)-width/2;y:strip.midY-height/2;rotation:index?90:-90
     gradient:Gradient {GradientStop {position:0;color:"#ef050608"} GradientStop {position:1;color:"transparent"}}
    }
   }
   Row {
    visible:!wave.fullView;anchors.horizontalCenter:parent.horizontalCenter;y:402;spacing:6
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
    property var motion:({})
    onPressed:{
     dragging=false;interrupted=snap.running;snap.stop();
     startX=mouseX;startY=mouseY;startPos=strip.position;
     motion=wave.beginMotion(mouseX);
    }
    onPositionChanged:{
     if(!pressed)return;
     var dx=startX-mouseX,dy=startY-mouseY;
     if(Math.abs(dx)+Math.abs(dy)>10)dragging=true;
     wave.trackMotion(motion,mouseX);
     if(dragging&&strip.count>1)strip.position=startPos+dx/(145*strip.zoom);
    }
    onReleased:{
     var dx=(mouseX-width/2)/strip.zoom,dist=Math.abs(dx),target=Math.round(strip.position);
     var seconds=0;
     if(dragging&&strip.count>1){
      var v=wave.velocity(motion)/(145*strip.zoom);
      // A short cache should not spin past the same jacket a dozen times.
      seconds=Math.min(.72,Math.abs(v)/20);
      var extra=Math.max(-Math.min(5,strip.count-1),Math.min(Math.min(5,strip.count-1),v*seconds*.5));
      target=Math.round(strip.position+extra);
     }else if(!dragging&&!interrupted&&Math.abs(mouseY-strip.midY+32*strip.zoom)<=150*strip.zoom&&strip.count){
      if(dist<=100){wave.play();return;}
      var step=dist>257?3:dist>189?2:1;
      if(strip.count>=step*2 && (strip.count===2||strip.count!==step*2||dx>0))
       target+=dx<0?-step:step;
     }
     strip.settle(target,seconds);dragging=false;
    }
    onCanceled:{strip.settle(Math.round(strip.position),0);dragging=false;}
   }
  }
 }
 Component {
  id:wall
  Item {
   id:shelf;objectName:"WaveWall";clip:true
   property int count:wave.tracks.length
   // Keep the same lanes and row offsets during a turn. The viewport
   // reveals the two outer lanes without rebuilding the visible ones.
   property int laneCount:Math.min(count,5)
   property int columns:Math.min(laneCount,wave.orientation===1?5:3)
   property real portraitPitch:468/Math.max(1,Math.min(laneCount,3))
   property real widePitch:count<2?480:800/laneCount
   property real pitch:portraitPitch+(widePitch-portraitPitch)*wave.orientation
   // Keep the same sourceSize in both orientations, including short lists.
   property int artSize:Math.max(wave.previewSize,Math.ceil(widePitch))
   // Bound outstanding HTTP/decoder requests even on a cold wall.
   // Discover candidates on the live delegates, never retain a queue of
   // song objects or delegates after a layout change.
   function visibleRows(){
    var result=[],seen={};
    for(var i=0;i<lanes.count;i++){
     var col=lanes.itemAt(i);
     if(!col||!col.visible)continue;
     for(var j=0;j<col.pool;j++){
      var tile=col.tileAt(j);
      if(tile&&tile.song.id&&tile.y<shelf.height&&tile.y+tile.height>0){
       var id=String(tile.song.id);
       if(!seen[id]){seen[id]=true;result.push(tile.song);}
      }
     }
    }
    return result;
   }
   property bool ready:false
   function startImages(){
    if(ready&&!wave.screenOff&&shelf.visible&&!pump.running)pump.start();
   }
   Component.onCompleted:{ready=true;startImages();}
   onVisibleChanged:if(visible)startImages()
   Timer {id:pump;interval:1;onTriggered:shelf.advance()}
   property bool dispatching:false
   function advance(){
     if(!ready||!shelf.visible||wave.screenOff||wave.pressure===2)return;
     // A warm cache hit may complete synchronously. Defer it instead of
     // growing the JS stack. Asynchronous completions can pass the slot on.
     if(dispatching){startImages();return;}
     var first=null,second=null,room=wave.pressure===1?1:2;
     for(var i=0;i<lanes.count;i++){
      var col=lanes.itemAt(i);
      if(!col||!col.resident)continue;
      for(var j=0;j<col.pool;j++){
       var tile=col.tileAt(j);
       if(!tile)continue;
       if(tile.loading())room--;
       else if(tile.pending()){if(!first)first=tile;else if(!second)second=tile;}
      }
     }
     dispatching=true;
     if(room>0&&first)first.loadCover();
     if(room>1&&second)second.loadCover();
     dispatching=false;
   }
   // Ambient movement must not defer session updates, only actual touch/flicks.
   property int gestures:0
   property bool moving:gestures>0
   Timer {
    running:shelf.visible&&shelf.count>1&&!wave.screenOff&&wave.pressure<2&&!wave.turning&&!wave.host.sessionData.hold
    interval:wave.pressure===1?50:33;repeat:true
    property real previous:0
    onRunningChanged:previous=0
    onTriggered:{
     var now=Date.now(),dt=previous?Math.max(0,Math.min(100,now-previous)):interval;previous=now;
     for(var i=0;i<lanes.count;i++){
      var col=lanes.itemAt(i);
      if(col&&col.visible&&!col.paused)col.offset+=col.speed*col.units*dt/1000;
     }
    }
   }
   Repeater {
    id:lanes;model:shelf.laneCount
    Item {
     id:lane;objectName:visible?"WaveColumn"+column:"WaveSpare"+slot
     property int slot:index
     property int column:slot-(shelf.laneCount===5&&shelf.columns===3?1:0)
     visible:column>=0&&column<shelf.columns
     // Start the outer lanes under the outgoing fade. Drop their images
     // at the opaque midpoint when returning to the three-column layout.
     property bool resident:visible||wave.wide
     property real speed:visible?(column%2?-1:1)*[18,26,21,16,23][column]:0
     property real units:shelf.portraitPitch/shelf.pitch
     property real offset:0
     property bool paused:touch.pressed||glide.running||resume.running
     property bool handling:touch.dragging||glide.running
     onHandlingChanged:shelf.gestures+=handling?1:-1
     // Spread starting points across the library. Every lane can reach
     // every song, including those initially beyond the portrait edges.
     property int pool:shelf.count===1?1:shelf.count===2?3:4
     property real phase:offset/shelf.portraitPitch
     function songAt(n){
      var size=Math.max(1,shelf.count);
      var first=shelf.laneCount===5?Math.floor((slot-2)*size/5):slot;
      return ((n+first)%size+size)%size;
     }
     // With four lanes only the right-hand one enters the viewport.
     x:(shelf.width-(shelf.laneCount===4?3+wave.orientation:shelf.laneCount)*width)/2+slot*width
     width:shelf.pitch;height:shelf.height
     property bool settledOnEntry:false
     Component.onCompleted:{
      if(shelf.count>1)offset=(wave.selected-1+[.21,.68,.06,.48,.28][slot])*shelf.portraitPitch;
      settledOnEntry=true;
     }
     Timer {id:resume;interval:3200}
     NumberAnimation {id:glide;target:lane;property:"offset";easing.type:Easing.OutQuad}
     function tileAt(i){return cells.itemAt(i);}
     Repeater {
      id:cells;model:lane.resident?lane.pool:0
      Item {
       id:tile
       property int logical:index+lane.pool*Math.ceil((Math.floor(lane.phase)-index)/Math.max(1,lane.pool))
       property int row:lane.songAt(logical)
       property var song:lane.settledOnEntry?wave.trackAt(row):wave.emptySong
       // A short library can leave a spare row fully outside the clip.
       // Do not use effective visibility here: outer lanes prewarm under
       // the turn animation before they become visible.
       readonly property bool intersects:y<lane.height&&y+height>0
       property string wanted:intersects?wave.coverUrl(song):""
       function loading(){return cover.status===Image.Loading;}
       function pending(){return wanted!==""&&String(cover.source)==="";}
       function loadCover(){if(pending())cover.source=wanted;}
       onWantedChanged:{
        if(String(cover.source)!=="")cover.source="";
        if(wanted)shelf.startImages();
       }
       Component.onCompleted:shelf.startImages()
       property bool focusTile:wave.hasSelection&&wave.selected===row&&wave.selectedColumn===lane.slot
       width:lane.width;height:width
       y:shelf.count===1?(lane.height-height)/2:(logical-lane.phase)*height
       Rectangle {
        anchors.fill:parent;anchors.margins:2
        color:cover.status===Image.Ready?"transparent":["#514269","#2d5460","#60413f","#3c5266","#425748"][tile.row%5]
        Text {visible:cover.status!==Image.Ready;anchors.centerIn:parent;font.family:wave.face;font.pixelSize:36;color:"#e0dcee";text:"♫"}
        Image {
         id:cover;objectName:"WaveTileArt"+tile.row;anchors.fill:parent;fillMode:Image.PreserveAspectCrop
         sourceSize:Qt.size(shelf.artSize,shelf.artSize)
         onStatusChanged:{
          if(status===Image.Ready||status===Image.Error)shelf.advance();
          if(status===Image.Error&&wave.host&&wave.host.queueArtRetry)wave.host.queueArtRetry(tile.song.id);
         }
         // Share decoded covers when the library fits the 5 x 4 pool.
         asynchronous:true;smooth:true;cache:wave.shareCovers
        }
        Rectangle {
         anchors.fill:parent;visible:tile.focusTile||cover.status!==Image.Ready
         gradient:Gradient {GradientStop {position:0.48;color:"transparent"} GradientStop {position:1;color:"#e6070812"}}
         Text {x:10;y:parent.height-35;width:parent.width-20;text:tile.song.name||"";textFormat:Text.PlainText;font.family:wave.face;font.bold:true;font.pixelSize:17;color:wave.bright;elide:Text.ElideRight}
        }
        // One shared 22px nine-slice replaces four clipped items per tile.
        BorderImage {
         anchors.fill:parent;border.left:10;border.right:10;border.top:10;border.bottom:10
         source:"data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABYAAAAWCAYAAADEtGw7AAAAkUlEQVR4nO2VKRLAIAwAo5M8AMmj+gj+heSBiIrWhE65ZsqQuIo1HCtyAhJfAzISRyQ+kNgjMTR4uYvytnPA4DAhsRvIZjj5MxWfSBwWhC1BHJ14R/qWV+KkIC2kIs6LMf0S8wySWS1pIYKUjbb4gEmd7uK1hQ+/uBKbJc+s3MwaxKylzYaQ6dg0HfRmq0l1md5FkZPh9pQjAQAAAABJRU5ErkJggg=="
        }
        Rectangle {anchors.fill:parent;radius:10;color:"transparent";visible:tile.focusTile;border.width:2;border.color:wave.mint}
       }
      }
     }
     MouseArea {
      id:touch;anchors.fill:parent;preventStealing:true
      property var motion:({})
      property real startY:0
      property real startX:0
      property real origin:0
      property bool dragging:false
      property bool stopped:false
      onPressed:{
       stopped=glide.running;glide.stop();resume.restart();dragging=false;
       startX=mouseX;startY=mouseY;origin=lane.offset;motion=wave.beginMotion(mouseY);
      }
      onPositionChanged:{
       if(!pressed)return;
       wave.trackMotion(motion,mouseY);
       if(Math.abs(startY-mouseY)+Math.abs(startX-mouseX)>10)dragging=true;
       if(dragging&&shelf.count>1)lane.offset=origin+(startY-mouseY)*lane.units;
      }
      onReleased:{
       resume.restart();
       if(dragging&&shelf.count>1){
        var v=wave.velocity(motion),t=Math.min(.78,Math.abs(v)/3100);
        if(t>.08){glide.from=lane.offset;glide.to=lane.offset+v*t*.5*lane.units;glide.duration=Math.round(t*1000);glide.start();}
       }else if(!dragging&&!stopped&&mouseY>=0&&mouseY<height){
        var n=shelf.count===1?0:Math.floor(lane.phase+mouseY/lane.width);
        wave.pick(lane.songAt(n),lane.slot);
       }
       dragging=false;
      }
      onCanceled:{dragging=false;resume.restart();}
     }
    }
   }
  }
 }
 Item {
  visible:!wave.fullView&&wave.section===0;x:20;y:637;width:440;height:149
  Rectangle {x:-9;y:-12;width:458;height:88;radius:22;color:"#10ffffff";border.color:"#12ffffff"}
  Image {
   objectName:"WaveMiniArt";width:56;height:56;y:4
   source:visible&&!wave.pressure&&wave.flowRadius>0?wave.coverUrl(wave.displaySong):""
   asynchronous:true;cache:wave.shareCovers
   sourceSize:wave.tracks.length<=20?Qt.size(wave.previewSize,wave.previewSize):Qt.size(56,56)
   fillMode:Image.PreserveAspectCrop
   Text {visible:parent.status!==Image.Ready;anchors.centerIn:parent;text:"♫";color:wave.dim;font.pixelSize:25}
  }
  Text {x:70;width:342-x;elide:Text.ElideRight;font.family:wave.face;font.bold:true;font.pixelSize:26;color:wave.bright;text:wave.displaySong.name||"暂无歌曲";textFormat:Text.PlainText}
  Text {x:70;y:39;width:342-x;elide:Text.ElideRight;font.family:wave.face;font.pixelSize:18;color:wave.dim;text:wave.displaySong.artist||"";textFormat:Text.PlainText}
  Rectangle {
   x:372;width:64;height:64;radius:32;color:wave.mint
   Text {anchors.centerIn:parent;font.family:wave.face;font.pixelSize:23;font.bold:true;color:"#112226";text:wave.hasPlayer&&wave.audible?"Ⅱ":"▶"}
   MouseArea {anchors.fill:parent;objectName:"WavePlay";onClicked:if(wave.hasPlayer)wave.host.action("toggle");else wave.play()}
  }
  Item {
   y:90;width:parent.width;height:53
   Text {y:14;color:wave.dim;font.family:wave.face;font.pixelSize:17;text:(wave.selected+1)+"  /  "+wave.tracks.length+"   ·   离线"}
   Rectangle {
    x:146;width:108;height:52;radius:26;color:"#18ffffff";border.color:"#28ffffff"
    Text {anchors.centerIn:parent;font.family:wave.face;color:wave.bright;font.pixelSize:17;text:wave.showWall?"封面流":"唱片墙"}
    MouseArea {objectName:"WaveLayout";anchors.fill:parent;onClicked:{wave.showWall=!wave.showWall;wave.hasSelection=false;}}
   }
   Rectangle {
    x:262;width:175;height:52;radius:26;color:"#18ffffff";border.color:"#28ffffff"
    Text {anchors.centerIn:parent;font.family:wave.face;color:wave.bright;font.pixelSize:17;text:"横向全屏"}
    MouseArea {objectName:"CloudFlowOrientation";anchors.fill:parent;onClicked:wave.wide=true}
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
     Behavior on angle {enabled:wave.pressure<2&&!wave.screenOff;NumberAnimation {duration:460;easing.type:Easing.InOutCubic}}}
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
