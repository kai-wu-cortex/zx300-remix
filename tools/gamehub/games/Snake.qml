// SPDX-License-Identifier: MIT
import QtQuick 2.3
Rectangle {
 id:g;objectName:"ZX300Snake";color:"#101820";focus:true
 signal exitRequested()
 property real u:Math.min(width/480,height/800)
 property int sizeN:12
 property var snake:[]
 property var shown:[]
 property int food:-1
 property int direction:1
 property var turns:[]
 property int score:0
 property bool running:false
 property bool lost:false
 property bool won:false
 function draw(){var a=[],i;for(i=0;i<sizeN*sizeN;i++)a.push(0);if(food>=0)a[food]=3;for(i=snake.length-1;i>=0;i--)a[snake[i]]=i===0?2:1;shown=a;}
 function placeFood(){var free=[];for(var i=0;i<sizeN*sizeN;i++)if(snake.indexOf(i)<0)free.push(i);if(!free.length){food=-1;won=true;running=false;}else food=free[Math.floor(Math.random()*free.length)];}
 function newGame(){running=false;lost=false;won=false;score=0;direction=1;turns=[];snake=[6*sizeN+5,6*sizeN+4,6*sizeN+3];placeFood();draw();}
 function start(){if(lost||won)newGame();running=!running;}
 function steer(d){if(!running||turns.length>=2)return;var last=turns.length?turns[turns.length-1]:direction;if(d===last||(d+2)%4===last)return;turns=turns.concat([d]);}
 function tick(){if(!running)return;if(turns.length){direction=turns[0];turns=turns.slice(1);}var head=snake[0],x=head%sizeN,y=Math.floor(head/sizeN);if(direction===0)y--;else if(direction===1)x++;else if(direction===2)y++;else x--;var n=y*sizeN+x,eating=n===food,stop=snake.length-(eating?0:1);
  if(x<0||x>=sizeN||y<0||y>=sizeN||snake.slice(0,stop).indexOf(n)>=0){lost=true;running=false;return;}
  var a=[n].concat(snake);if(!eating)a.pop();snake=a;if(eating){score+=10;placeFood();}draw();}
 function saveSession(){running=false;turns=[];return {snake:snake,food:food,direction:direction,score:score,lost:lost,won:won};}
 function restoreSession(s){if(!s||!s.snake||!s.snake.length)return;running=false;snake=s.snake;food=s.food;direction=s.direction;turns=[];score=s.score;lost=s.lost;won=s.won;draw();}
 Component.onCompleted:{newGame();forceActiveFocus();}
 Timer{running:g.running&&g.visible;interval:Math.max(125,265-g.score*2);repeat:true;onTriggered:g.tick()}
 Keys.onPressed:{if(event.key===Qt.Key_Escape||event.key===Qt.Key_Back){g.exitRequested();event.accepted=true;}}
 MouseArea{anchors.fill:parent;preventStealing:true}
 Column{anchors.horizontalCenter:parent.horizontalCenter;anchors.top:parent.top;anchors.topMargin:20*g.u;width:440*g.u;spacing:14*g.u
  Row{width:parent.width;height:54*g.u;spacing:10*g.u
   Rectangle{width:55*g.u;height:54*g.u;radius:10*g.u;color:"#263946";Text{anchors.centerIn:parent;text:"‹";font.pixelSize:38*g.u;color:"white"}MouseArea{anchors.fill:parent;onClicked:g.exitRequested()}}
   Text{width:210*g.u;height:54*g.u;text:"游蛇";font.pixelSize:31*g.u;font.bold:true;color:"#e9f4e1";verticalAlignment:Text.AlignVCenter}
   Text{height:54*g.u;text:"分 "+g.score;font.pixelSize:23*g.u;color:"#a5d47d";verticalAlignment:Text.AlignVCenter}
  }
  Text{width:parent.width;height:25*g.u;text:g.won?"完成！":g.lost?"撞到了 · 重开挑战":g.running?"滑动棋盘改变方向":"点击开始，滑动控制";horizontalAlignment:Text.AlignHCenter;font.pixelSize:19*g.u;color:"#adc0b6"}
  Rectangle{id:board;objectName:"SnakeBoard";width:420*g.u;height:width;anchors.horizontalCenter:parent.horizontalCenter;color:"#1c2b2c";radius:8*g.u
   Grid{anchors.fill:parent;columns:g.sizeN;spacing:1*g.u
    Repeater{model:g.sizeN*g.sizeN;Rectangle{property int k:g.shown[index]||0;width:(board.width-11*g.u)/12;height:width;radius:k===3?width/2:3*g.u;color:["#263b3c","#719c62","#c4ec95","#f0b36c"][k]}}
   }
   MouseArea{objectName:"SnakeSwipe";anchors.fill:parent;preventStealing:true;property real sx;property real sy;property bool fired:false
    function swipe(x,y){if(fired)return;var dx=x-sx,dy=y-sy;if(Math.max(Math.abs(dx),Math.abs(dy))<14*g.u)return;fired=true;g.steer(Math.abs(dx)>Math.abs(dy)?(dx>0?1:3):(dy>0?2:0));}
    onPressed:{sx=mouse.x;sy=mouse.y;fired=false;}onPositionChanged:{if(pressed)swipe(mouse.x,mouse.y)}onReleased:swipe(mouse.x,mouse.y)}
  }
  Text{width:parent.width;height:36*g.u;text:"在棋盘上向任意方向滑动，转弯即时生效";font.pixelSize:18*g.u;color:"#adc0b6";horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter}
  Row{width:parent.width;height:52*g.u;spacing:8*g.u
   Repeater{model:[g.lost||g.won?"重开":g.running?"暂停":"开始","新游戏"];Rectangle{width:216*g.u;height:52*g.u;radius:9*g.u;color:index===0?"#a5d47d":"#263946";Text{anchors.centerIn:parent;text:modelData;font.pixelSize:22*g.u;font.bold:true;color:index===0?"#162519":"#f1f4f4"}MouseArea{anchors.fill:parent;onClicked:index===0?g.start():g.newGame()}}}
  }
 }
}
