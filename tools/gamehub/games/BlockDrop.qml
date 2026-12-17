// SPDX-License-Identifier: MIT
import QtQuick 2.3
Rectangle {
 id:g;objectName:"ZX300BlockDrop";color:"#101820";focus:true
 signal exitRequested()
 property real u:Math.min(width/480,height/800)
 property int cols:8
 property int rows:14
 property var palette:["#273741","#75c3b4","#e7ae64","#81b9ec","#c995e4","#e48682","#a2cc76"]
 property var shapes:[[[0,0],[1,0],[0,1]],[[0,0],[1,0],[2,0]],[[0,0],[1,0],[0,1],[1,1]],[[0,0],[0,1],[0,2],[1,2]],[[0,0],[1,0],[2,0],[1,1]],[[0,0],[0,1],[1,1],[1,2],[2,2]]]
 property var fixed:[]
 property var piece:[]
 property var shown:[]
 property int px:0
 property int py:0
 property int ink:1
 property int score:0
 property int lines:0
 property bool running:false
 property bool lost:false
 function empty(){var a=[];for(var i=0;i<cols*rows;i++)a.push(0);return a;}
 function valid(p,xx,yy){for(var i=0;i<p.length;i++){var x=xx+p[i][0],y=yy+p[i][1];if(x<0||x>=cols||y>=rows||y<0||fixed[y*cols+x])return false;}return true;}
 function draw(){var a=fixed.slice(0);for(var i=0;i<piece.length;i++){var x=px+piece[i][0],y=py+piece[i][1];if(x>=0&&x<cols&&y>=0&&y<rows)a[y*cols+x]=ink;}shown=a;}
 function nextPiece(){var i=Math.floor(Math.random()*shapes.length);piece=shapes[i];ink=i+1;px=3;py=0;if(!valid(piece,px,py)){lost=true;running=false;piece=[];}draw();}
 function newGame(){running=false;fixed=empty();score=0;lines=0;lost=false;nextPiece();}
 function start(){if(lost)newGame();running=!running;}
 function settle(){var a=fixed.slice(0),i,j,cleared=0;for(i=0;i<piece.length;i++)a[(py+piece[i][1])*cols+px+piece[i][0]]=ink;
  var out=[];for(i=0;i<rows;i++){var row=a.slice(i*cols,i*cols+cols),full=true;for(j=0;j<cols;j++)if(!row[j]){full=false;break;}if(full)cleared++;else out=out.concat(row);}
  var front=[];for(i=0;i<cleared*cols;i++)front.push(0);fixed=front.concat(out);lines+=cleared;score+=cleared*cleared*100+5;nextPiece();}
 function move(dx){if(running&&!lost&&valid(piece,px+dx,py)){px+=dx;draw();}}
 function drop(){if(!running||lost)return;if(valid(piece,px,py+1)){py++;draw();}else settle();}
 function hardDrop(){if(!running||lost)return;while(valid(piece,px,py+1))py++;settle();}
 function rotate(){if(!running||lost)return;var q=[],minX=99,minY=99,i;for(i=0;i<piece.length;i++){var x=-piece[i][1],y=piece[i][0];q.push([x,y]);minX=Math.min(minX,x);minY=Math.min(minY,y);}for(i=0;i<q.length;i++){q[i][0]-=minX;q[i][1]-=minY;}
  var tries=[0,-1,1,-2,2];for(i=0;i<tries.length;i++)if(valid(q,px+tries[i],py)){px+=tries[i];piece=q;draw();return;}}
 function saveSession(){running=false;return {fixed:fixed,piece:piece,px:px,py:py,ink:ink,score:score,lines:lines,lost:lost};}
 function restoreSession(s){if(!s||!s.fixed||s.fixed.length!==cols*rows)return;running=false;fixed=s.fixed;piece=s.piece;px=s.px;py=s.py;ink=s.ink;score=s.score;lines=s.lines;lost=s.lost;draw();}
 Component.onCompleted:{newGame();forceActiveFocus();}
 Timer{interval:Math.max(170,610-lines*20);repeat:true;running:g.running&&g.visible;onTriggered:g.drop()}
 Keys.onPressed:{if(event.key===Qt.Key_Escape||event.key===Qt.Key_Back){g.exitRequested();event.accepted=true;}}
 MouseArea{anchors.fill:parent;preventStealing:true}
 Column{anchors.horizontalCenter:parent.horizontalCenter;anchors.top:parent.top;anchors.topMargin:12*g.u;width:440*g.u;spacing:9*g.u
  Row{width:parent.width;height:52*g.u;spacing:10*g.u
   Rectangle{width:54*g.u;height:parent.height;radius:10*g.u;color:"#263946";Text{anchors.centerIn:parent;text:"‹";font.pixelSize:38*g.u;color:"white"}MouseArea{anchors.fill:parent;onClicked:g.exitRequested()}}
   Text{width:200*g.u;height:parent.height;text:"积木雨";font.pixelSize:29*g.u;font.bold:true;color:"#f3eee5";verticalAlignment:Text.AlignVCenter}
   Text{height:parent.height;text:"分 "+g.score;font.pixelSize:22*g.u;color:"#f4b86d";verticalAlignment:Text.AlignVCenter}
  }
  Text{width:parent.width;height:24*g.u;text:g.lost?"游戏结束 · 点击重开":g.running?"消除 "+g.lines+" 行":"准备好了就开始";font.pixelSize:18*g.u;color:"#a7b9c1";horizontalAlignment:Text.AlignHCenter}
  Rectangle{id:board;objectName:"BlockBoard";width:280*g.u;height:490*g.u;anchors.horizontalCenter:parent.horizontalCenter;radius:7*g.u;color:"#1b2934"
   Grid{anchors.fill:parent;columns:g.cols;spacing:1*g.u
    Repeater{model:g.cols*g.rows;Rectangle{width:(board.width-7*g.u)/8;height:(board.height-13*g.u)/14;radius:2*g.u;color:g.palette[g.shown[index]||0]}}
   }
   MouseArea{
    id:swipe;objectName:"BlockSwipe";anchors.fill:parent;preventStealing:true
    property real sx:0;property real sy:0;property real lastX:0;property int axis:0
    function track(x,y){
     if(!g.running||g.lost)return;
     var dx=x-sx,dy=y-sy,t=14*g.u;
     if(axis===0){
      if(Math.max(Math.abs(dx),Math.abs(dy))<t)return;
      if(Math.abs(dx)>=Math.abs(dy)){axis=1;g.move(dx>0?1:-1);lastX=sx+(dx>0?t:-t);}
      else{axis=2;if(dy<0)g.rotate();else g.hardDrop();return;}
     }
     if(axis===1){
      var step=30*g.u,n=0;
      while(Math.abs(x-lastX)>=step&&n<9){var sign=x>lastX?1:-1;g.move(sign);lastX+=sign*step;n++;}
     }
    }
    onPressed:{sx=mouse.x;sy=mouse.y;lastX=sx;axis=0;}
    onPositionChanged:{if(pressed)track(mouse.x,mouse.y)}
    onReleased:track(mouse.x,mouse.y)
   }
   Rectangle{anchors.centerIn:parent;width:parent.width-20*g.u;height:50*g.u;radius:6*g.u;color:"#db111921";visible:g.lost;Text{anchors.centerIn:parent;text:"游戏结束";font.pixelSize:24*g.u;color:"#ffe2bc"}}
  }
  Text{width:parent.width;height:48*g.u;text:"左右滑动移位 · 上滑旋转 · 下滑快速落下";font.pixelSize:17*g.u;color:"#a7b9c1";horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter}
  Row{width:parent.width;height:44*g.u;spacing:8*g.u
   Repeater{model:[g.lost?"重开":g.running?"暂停":"开始","新游戏"];Rectangle{width:216*g.u;height:44*g.u;radius:8*g.u;color:index===0?"#f4b86d":"#263946";Text{anchors.centerIn:parent;text:modelData;font.pixelSize:21*g.u;font.bold:true;color:index===0?"#251b13":"#f1f4f4"}MouseArea{anchors.fill:parent;onClicked:index===0?g.start():g.newGame()}}}
  }
 }
}
