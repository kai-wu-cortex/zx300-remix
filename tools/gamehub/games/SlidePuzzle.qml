// SPDX-License-Identifier: MIT
import QtQuick 2.3
Rectangle {
 id:g;objectName:"ZX300ClassicHuarong";color:"#141b22";focus:true
 signal exitRequested()
 property real u:Math.min(width/480,height/800)
 // Classic 4-column / 5-row board: 2x2 Cao Cao, four vertical generals,
 // one horizontal general, four soldiers, and two unoccupied squares.
 property var defs:[
  {w:2,h:2,name:"曹操",color:"#a83d2f",edge:"#e9a583"},
  {w:1,h:2,name:"张飞",color:"#5a7563",edge:"#a7c1a2"},
  {w:1,h:2,name:"赵云",color:"#446c80",edge:"#a6cad6"},
  {w:1,h:2,name:"马超",color:"#84674c",edge:"#dfc49a"},
  {w:1,h:2,name:"黄忠",color:"#6f637e",edge:"#c9b8dc"},
  {w:2,h:1,name:"关羽",color:"#587d66",edge:"#a9cfac"},
  {w:1,h:1,name:"兵",color:"#b38b53",edge:"#ead3aa"},
  {w:1,h:1,name:"兵",color:"#b38b53",edge:"#ead3aa"},
  {w:1,h:1,name:"兵",color:"#b38b53",edge:"#ead3aa"},
  {w:1,h:1,name:"兵",color:"#b38b53",edge:"#ead3aa"}]
 property var positions:[1,0,3,8,11,9,13,14,16,19]
 property var history:[]
 property int moves:0
 property bool won:false
 property int activeIndex:-1
 property int dragAxis:0
 property real dragOffset:0
 property real sx:0
 property real sy:0
 function checkWin(){won=positions[0]===13;}
 function occupiedValid(a){
  if(!a||a.length!==10)return false;
  var seen=[];
  for(var i=0;i<a.length;i++){
   if(typeof a[i]!=="number"||a[i]<0||a[i]>=20||a[i]%1!==0)return false;
   var d=defs[i],x=a[i]%4,y=Math.floor(a[i]/4);
   if(x+d.w>4||y+d.h>5)return false;
   for(var yy=y;yy<y+d.h;yy++)for(var xx=x;xx<x+d.w;xx++){
    var k=yy*4+xx;if(seen[k])return false;seen[k]=true;
   }
  }
  return true;
 }
 function legal(i,dx,dy){
  if(i<0||i>=defs.length||(dx!==0&&dy!==0))return false;
  var p=positions[i],a=defs[i],x=p%4+dx,y=Math.floor(p/4)+dy;
  if(x<0||y<0||x+a.w>4||y+a.h>5)return false;
  for(var j=0;j<defs.length;j++)if(i!==j){
   var q=positions[j],b=defs[j],xx=q%4,yy=Math.floor(q/4);
   if(x<xx+b.w&&x+a.w>xx&&y<yy+b.h&&y+a.h>yy)return false;
  }
  return true;
 }
 function travel(i,dx,dy){var n=0;while(n<5&&legal(i,dx*(n+1),dy*(n+1)))n++;return n;}
 function move(i,dx,dy,n){
  if(won||n<1||n%1||i<0||i>=defs.length||Math.abs(dx)+Math.abs(dy)!==1||travel(i,dx,dy)<n)return false;
  var prev=positions.slice(0),next=prev.slice(0);next[i]+=n*(dx+4*dy);
  if(!occupiedValid(next))return false;
  history=history.concat([prev]);if(history.length>120)history=history.slice(1);
  positions=next;moves++;checkWin();return true;
 }
 function clearDrag(){activeIndex=-1;dragAxis=0;dragOffset=0;}
 function newGame(){clearDrag();positions=[1,0,3,8,11,9,13,14,16,19];history=[];moves=0;won=false;}
 function undo(){if(!history.length)return;clearDrag();positions=history[history.length-1];history=history.slice(0,-1);moves=Math.max(0,moves-1);checkWin();}
 function pick(x,y){
  if(x<0||y<0||x>=4*board.cell||y>=5*board.cell)return -1;
  var xx=Math.floor(x/board.cell),yy=Math.floor(y/board.cell);
  for(var i=0;i<defs.length;i++){var px=positions[i]%4,py=Math.floor(positions[i]/4),d=defs[i];if(xx>=px&&xx<px+d.w&&yy>=py&&yy<py+d.h)return i;}
  return -1;
 }
 function beginDrag(x,y){if(won)return;clearDrag();sx=x;sy=y;activeIndex=pick(x,y);}
 function trackDrag(x,y){
  if(activeIndex<0||won)return;
  var dx=x-sx,dy=y-sy;
  if(dragAxis===0){if(Math.max(Math.abs(dx),Math.abs(dy))<10*u)return;dragAxis=Math.abs(dx)>=Math.abs(dy)?1:2;}
  var d=dragAxis===1?dx:dy,sign=d>=0?1:-1,n=travel(activeIndex,dragAxis===1?sign:0,dragAxis===2?sign:0);
  dragOffset=sign*Math.min(Math.abs(d),n*board.cell);
 }
 function endDrag(x,y){
  if(activeIndex<0)return;
  trackDrag(x,y);
  var i=activeIndex,axis=dragAxis,d=dragOffset,sign=d>=0?1:-1;
  var n=Math.floor(Math.abs(d)/board.cell+0.65);
  clearDrag();
  if(axis&&n>0)move(i,axis===1?sign:0,axis===2?sign:0,n);
 }
 function saveSession(){clearDrag();return {version:2,positions:positions,moves:moves,history:history};}
 function restoreSession(s){
  if(!s||s.version!==2||!occupiedValid(s.positions))return;
  clearDrag();positions=s.positions.slice(0);moves=Math.max(0,Math.floor(s.moves||0));
  var h=[];if(s.history)for(var i=0;i<s.history.length;i++)if(occupiedValid(s.history[i]))h.push(s.history[i].slice(0));
  history=h.slice(-120);checkWin();
 }
 Component.onCompleted:forceActiveFocus()
 Keys.onPressed:{if(event.key===Qt.Key_Escape||event.key===Qt.Key_Back){g.exitRequested();event.accepted=true;}}
 MouseArea{anchors.fill:parent;preventStealing:true}
 Column{
  anchors.horizontalCenter:parent.horizontalCenter;anchors.top:parent.top;anchors.topMargin:18*g.u;width:440*g.u;spacing:12*g.u
  Row{width:parent.width;height:54*g.u;spacing:12*g.u
   Rectangle{width:55*g.u;height:54*g.u;radius:10*g.u;color:"#283740";Text{anchors.centerIn:parent;text:"‹";font.pixelSize:38*g.u;color:"#f4e9d5"}MouseArea{anchors.fill:parent;onClicked:g.exitRequested()}}
   Text{width:232*g.u;height:54*g.u;text:"华容道";font.pixelSize:31*g.u;font.bold:true;color:"#f2e5d1";verticalAlignment:Text.AlignVCenter}
   Text{height:54*g.u;text:g.moves+" 步";font.pixelSize:23*g.u;color:"#e1b980";verticalAlignment:Text.AlignVCenter}
  }
  Text{width:parent.width;height:27*g.u;text:g.won?"曹操已到出口！":"横刀立马 · 滑动方块，让曹操抵达出口";font.pixelSize:17*g.u;color:g.won?"#ebd09e":"#bfc3bb";horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter}
  Rectangle{
   id:frame;width:420*g.u;height:516*g.u;radius:10*g.u;color:"#9a7148";border.width:2*g.u;border.color:"#bc986d";anchors.horizontalCenter:parent.horizontalCenter
   Rectangle{
    id:board;objectName:"HuarongBoard";property real cell:100*g.u;x:10*g.u;y:8*g.u;width:4*cell;height:5*cell;color:"#342920";radius:3*g.u
    Repeater{model:20;Rectangle{x:(index%4)*board.cell+2*g.u;y:Math.floor(index/4)*board.cell+2*g.u;width:board.cell-4*g.u;height:board.cell-4*g.u;radius:5*g.u;color:"#403328";border.width:1;border.color:"#4e3c2c"}}
    Repeater{
     model:g.defs.length
     Rectangle{
      id:tile;property var d:g.defs[index]
      property bool selected:g.activeIndex===index
      property int pos:g.positions[index]
      x:(pos%4)*board.cell+3*g.u+(selected&&g.dragAxis===1?g.dragOffset:0)
      y:Math.floor(pos/4)*board.cell+3*g.u+(selected&&g.dragAxis===2?g.dragOffset:0)
      z:selected?3:2;width:d.w*board.cell-6*g.u;height:d.h*board.cell-6*g.u;radius:8*g.u;color:d.color
      border.color:selected?"#fff0d1":d.edge;border.width:selected?3*g.u:1.5*g.u
      Behavior on x{enabled:!tile.selected;NumberAnimation{duration:100;easing.type:Easing.OutCubic}}
      Behavior on y{enabled:!tile.selected;NumberAnimation{duration:100;easing.type:Easing.OutCubic}}
      Rectangle{anchors.fill:parent;anchors.margins:6*g.u;radius:5*g.u;color:"transparent";border.color:d.edge;border.width:1;opacity:0.4}
      Text{anchors.centerIn:parent;text:d.w===1&&d.h===2?d.name.charAt(0)+"\n"+d.name.charAt(1):d.name;color:index===0?"#fff1d8":"#fff4df";font.pixelSize:index===0?42*g.u:d.h===2?28*g.u:26*g.u;font.bold:true;horizontalAlignment:Text.AlignHCenter;lineHeight:1.12}
     }
    }
    MouseArea{objectName:"HuarongSwipe";z:9;anchors.fill:parent;preventStealing:true;onPressed:g.beginDrag(mouse.x,mouse.y);onPositionChanged:{if(pressed)g.trackDrag(mouse.x,mouse.y)}onReleased:g.endDrag(mouse.x,mouse.y);onCanceled:g.clearDrag()}
   }
   Rectangle{x:110*g.u;y:508*g.u;width:200*g.u;height:8*g.u;color:"#171c21"}
  }
  Text{width:parent.width;height:20*g.u;text:"↓  出口  ↓";font.pixelSize:17*g.u;color:"#e6bf82";horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter}
  Row{width:parent.width;height:54*g.u;spacing:8*g.u
   Rectangle{width:216*g.u;height:parent.height;radius:9*g.u;color:"#25343e";opacity:g.history.length?1:0.45;Text{anchors.centerIn:parent;text:"撤销";font.pixelSize:22*g.u;color:"#f0e8d9"}MouseArea{anchors.fill:parent;enabled:g.history.length>0;onClicked:g.undo()}}
   Rectangle{width:216*g.u;height:parent.height;radius:9*g.u;color:"#c69b61";Text{anchors.centerIn:parent;text:"重新开始";font.pixelSize:22*g.u;font.bold:true;color:"#2b2014"}MouseArea{anchors.fill:parent;onClicked:g.newGame()}}
  }
 }
}
