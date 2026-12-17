// SPDX-License-Identifier: MIT
import QtQuick 2.3
Rectangle {
 id:g;objectName:"ZX300MineField";color:"#101820";focus:true
 signal exitRequested()
 property real u:Math.min(width/480,height/800)
 property int n:8
 property int total:9
 property var mines:[]
 property var numbers:[]
 property var state:[]
 property int flags:0
 property int opened:0
 property bool first:true
 property bool flagMode:false
 property bool lost:false
 property bool won:false
 function zeros(){var a=[];for(var i=0;i<n*n;i++)a.push(0);return a;}
 function neighbors(i){var a=[],r=Math.floor(i/n),c=i%n;for(var y=-1;y<=1;y++)for(var x=-1;x<=1;x++)if((x||y)&&r+y>=0&&r+y<n&&c+x>=0&&c+x<n)a.push((r+y)*n+c+x);return a;}
 function newGame(){mines=zeros();numbers=zeros();state=zeros();flags=0;opened=0;first=true;flagMode=false;lost=false;won=false;}
 function plant(i){var a=zeros(),ns=zeros(),safe=neighbors(i).concat([i]),free=[];for(var j=0;j<n*n;j++)if(safe.indexOf(j)<0)free.push(j);for(j=0;j<total;j++){var k=Math.floor(Math.random()*free.length);a[free[k]]=1;free.splice(k,1);}for(j=0;j<n*n;j++){var near=neighbors(j),sum=0;for(k=0;k<near.length;k++)sum+=a[near[k]];ns[j]=sum;}mines=a;numbers=ns;first=false;}
 function mark(i){if(lost||won||state[i]===1)return;var a=state.slice(0);if(a[i]===2){a[i]=0;flags--;}else if(flags<total){a[i]=2;flags++;}state=a;}
 function tap(i){if(lost||won)return;if(flagMode){mark(i);return;}if(state[i]!==0)return;if(first)plant(i);if(mines[i]){lost=true;return;}
  var a=state.slice(0),todo=[i];a[i]=1;opened++;for(var k=0;k<todo.length;k++){var p=todo[k];if(numbers[p])continue;var near=neighbors(p);for(var j=0;j<near.length;j++){var t=near[j];if(a[t]===0&&!mines[t]){a[t]=1;opened++;todo.push(t);}}}state=a;if(opened===n*n-total)won=true;
 }
 function saveSession(){return {mines:mines,numbers:numbers,state:state,flags:flags,opened:opened,first:first,flagMode:flagMode,lost:lost,won:won};}
 function restoreSession(s){if(!s||!s.state||s.state.length!==n*n)return;mines=s.mines;numbers=s.numbers;state=s.state;flags=s.flags;opened=s.opened;first=s.first;flagMode=s.flagMode;lost=s.lost;won=s.won;}
 Component.onCompleted:{newGame();forceActiveFocus();}
 Keys.onPressed:{if(event.key===Qt.Key_Escape||event.key===Qt.Key_Back){g.exitRequested();event.accepted=true;}}
 MouseArea{anchors.fill:parent;preventStealing:true}
 Column{anchors.horizontalCenter:parent.horizontalCenter;anchors.top:parent.top;anchors.topMargin:24*g.u;width:440*g.u;spacing:16*g.u
  Row{width:parent.width;height:54*g.u;spacing:10*g.u
   Rectangle{width:55*g.u;height:54*g.u;radius:10*g.u;color:"#263946";Text{anchors.centerIn:parent;text:"‹";font.pixelSize:38*g.u;color:"white"}MouseArea{anchors.fill:parent;onClicked:g.exitRequested()}}
   Text{width:210*g.u;height:54*g.u;text:"寻雷";font.pixelSize:31*g.u;font.bold:true;color:"#f6eeeb";verticalAlignment:Text.AlignVCenter}
   Text{height:54*g.u;text:"旗 "+g.flags+"/"+g.total;font.pixelSize:22*g.u;color:"#eb9c99";verticalAlignment:Text.AlignVCenter}
  }
  Text{width:parent.width;height:30*g.u;text:g.won?"全部安全格已找到！":g.lost?"踩到了雷":g.flagMode?"标记可疑格":"第一次点击安全 · 数字代表周围雷数";font.pixelSize:18*g.u;horizontalAlignment:Text.AlignHCenter;color:g.lost?"#ff9c97":"#b5c0c9"}
  Rectangle{id:board;width:432*g.u;height:width;anchors.horizontalCenter:parent.horizontalCenter;color:"#1d2834";radius:8*g.u
   Grid{anchors.fill:parent;columns:g.n;spacing:3*g.u
    Repeater{model:g.n*g.n;Rectangle{property int s:g.state[index]||0;property int num:g.numbers[index]||0;property bool mine:g.lost&&g.mines[index];width:(board.width-21*g.u)/8;height:width;radius:5*g.u;color:mine?"#a85e58":s===1?"#24343e":s===2?"#b67c72":hit.pressed?"#59707b":"#415766"
      Text{anchors.centerIn:parent;text:parent.mine?"✦":parent.s===2?"⚑":parent.s===1&&parent.num?parent.num:"";font.pixelSize:25*g.u;font.bold:true;color:parent.mine||parent.s===2?"#fff0e9":parent.num===1?"#95c8ed":parent.num===2?"#b4db9b":"#f3b18e"}
      MouseArea{id:hit;anchors.fill:parent;onClicked:g.tap(index)}
    }}
   }
  }
  Row{width:parent.width;height:55*g.u;spacing:8*g.u
   Rectangle{width:216*g.u;height:55*g.u;radius:9*g.u;color:g.flagMode?"#eb9c99":"#344b59";Text{anchors.centerIn:parent;text:g.flagMode?"当前：插旗":"当前：揭开";font.pixelSize:22*g.u;color:g.flagMode?"#321b1b":"#f1f4f4"}MouseArea{anchors.fill:parent;onClicked:g.flagMode=!g.flagMode}}
   Rectangle{width:216*g.u;height:55*g.u;radius:9*g.u;color:"#263946";Text{anchors.centerIn:parent;text:"新游戏";font.pixelSize:22*g.u;color:"#f1f4f4"}MouseArea{anchors.fill:parent;onClicked:g.newGame()}}
  }
  Text{width:parent.width;text:"已揭开 "+g.opened+" / "+(g.n*g.n-g.total);font.pixelSize:19*g.u;color:"#aebbc6";horizontalAlignment:Text.AlignHCenter}
 }
}
