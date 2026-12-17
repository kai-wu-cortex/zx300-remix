// SPDX-License-Identifier: MIT
import QtQuick 2.3
Rectangle {
 id:g;objectName:"ZX300NumberGrid";color:"#101820";focus:true
 signal exitRequested()
 property real u:Math.min(width/480,height/800)
 property var puzzles:[[[9,0,4,3,0,0,0,7,5,6,0,2,0,7,0,0,0,8,0,0,7,0,0,9,0,0,3,3,0,0,7,6,5,0,1,0,0,0,0,0,0,8,0,0,0,0,4,1,2,0,3,0,0,0,0,0,8,0,0,0,4,5,0,0,1,5,0,0,2,0,3,0,7,6,0,1,5,0,0,8,0],[9,8,4,3,2,6,1,7,5,6,3,2,5,7,1,9,4,8,1,5,7,8,4,9,6,2,3,3,2,9,7,6,5,8,1,4,5,7,6,4,1,8,3,9,2,8,4,1,2,9,3,5,6,7,2,9,8,6,3,7,4,5,1,4,1,5,9,8,2,7,3,6,7,6,3,1,5,4,2,8,9]],[[7,9,0,0,0,5,0,0,0,0,0,5,0,0,2,0,0,0,8,0,0,0,7,3,1,0,4,0,0,0,8,0,6,0,0,7,3,0,0,7,0,0,0,4,0,5,0,0,0,2,0,3,0,0,9,0,8,0,4,7,6,1,2,0,0,0,3,0,8,0,0,5,4,5,7,2,6,0,0,8,0],[7,9,3,4,1,5,8,2,6,1,4,5,6,8,2,7,3,9,8,6,2,9,7,3,1,5,4,2,1,4,8,3,6,5,9,7,3,8,6,7,5,9,2,4,1,5,7,9,1,2,4,3,6,8,9,3,8,5,4,7,6,1,2,6,2,1,3,9,8,4,7,5,4,5,7,2,6,1,9,8,3]],[[0,0,4,0,7,0,9,8,0,0,1,0,2,3,0,5,7,6,7,6,5,0,0,0,0,0,0,4,0,2,0,0,0,1,0,0,0,3,1,0,4,0,0,0,0,0,0,0,0,9,1,0,4,7,0,0,3,5,2,0,0,0,0,6,0,8,0,0,0,7,2,5,2,0,0,9,6,0,3,1,0],[3,2,4,6,7,5,9,8,1,8,1,9,2,3,4,5,7,6,7,6,5,1,8,9,4,3,2,4,7,2,8,5,6,1,9,3,9,3,1,7,4,2,6,5,8,5,8,6,3,9,1,2,4,7,1,4,3,5,2,7,8,6,9,6,9,8,4,1,3,7,2,5,2,5,7,9,6,8,3,1,4]],[[0,0,0,8,0,4,0,6,0,0,6,0,0,0,0,4,5,8,4,0,0,0,0,0,2,0,9,0,0,2,0,0,5,0,8,1,6,8,1,2,0,0,5,0,0,5,9,4,0,0,0,0,3,0,0,1,7,0,0,9,0,0,0,9,2,5,0,0,8,0,0,0,0,4,0,7,0,3,0,2,0],[2,7,9,8,5,4,1,6,3,1,6,3,9,7,2,4,5,8,4,5,8,3,6,1,2,7,9,7,3,2,4,9,5,6,8,1,6,8,1,2,3,7,5,9,4,5,9,4,1,8,6,7,3,2,3,1,7,5,2,9,8,4,6,9,2,5,6,4,8,3,1,7,8,4,6,7,1,3,9,2,5]],[[0,0,0,0,7,4,0,1,6,0,6,3,5,0,0,0,0,2,4,0,0,0,0,1,0,0,0,5,7,0,0,0,0,0,6,0,2,0,1,9,0,0,4,0,7,6,9,8,0,4,0,1,0,3,3,0,0,4,5,9,2,7,0,9,0,0,0,0,0,0,3,8,0,0,0,0,0,0,5,0,4],[8,5,9,2,7,4,3,1,6,1,6,3,5,9,8,7,4,2,4,2,7,6,3,1,9,8,5,5,7,4,3,1,2,8,6,9,2,3,1,9,8,6,4,5,7,6,9,8,7,4,5,1,2,3,3,8,6,4,5,9,2,7,1,9,4,5,1,2,7,6,3,8,7,1,2,8,6,3,5,9,4]],[[0,6,0,0,7,4,0,5,0,8,0,5,2,0,3,0,0,0,0,7,9,0,0,8,0,0,0,0,0,0,4,5,0,2,0,0,1,5,0,8,0,0,9,0,7,6,0,0,0,0,7,0,4,1,9,0,0,7,0,0,8,0,0,0,0,7,1,8,0,3,6,9,0,0,1,0,0,9,4,0,5],[3,6,2,9,7,4,1,5,8,8,1,5,2,6,3,7,9,4,4,7,9,5,1,8,6,2,3,7,9,3,4,5,1,2,8,6,1,5,4,8,2,6,9,3,7,6,2,8,3,9,7,5,4,1,9,3,6,7,4,5,8,1,2,5,4,7,1,8,2,3,6,9,2,8,1,6,3,9,4,7,5]],[[0,0,0,0,0,0,0,4,0,2,0,9,0,1,0,7,3,6,0,3,0,0,9,2,0,0,0,4,9,0,0,0,0,0,7,0,0,0,0,9,0,0,2,1,0,8,1,0,7,5,3,6,0,0,0,0,0,6,0,0,0,0,0,0,2,4,0,8,7,3,6,0,9,0,3,2,4,0,8,0,0],[5,8,1,3,7,6,9,4,2,2,4,9,8,1,5,7,3,6,6,3,7,4,9,2,1,8,5,4,9,6,1,2,8,5,7,3,3,7,5,9,6,4,2,1,8,8,1,2,7,5,3,6,9,4,7,5,8,6,3,9,4,2,1,1,2,4,5,8,7,3,6,9,9,6,3,2,4,1,8,5,7]],[[9,0,6,0,0,2,8,0,5,0,0,0,0,8,0,9,6,0,8,5,0,0,0,0,0,3,2,1,0,0,4,6,0,3,0,8,3,0,2,0,0,0,6,4,0,0,7,0,0,0,0,1,0,0,0,0,0,8,2,1,0,9,0,5,6,9,0,0,0,2,8,1,0,0,0,0,0,0,4,7,0],[9,4,6,3,7,2,8,1,5,7,2,3,1,8,5,9,6,4,8,5,1,6,9,4,7,3,2,1,9,5,4,6,7,3,2,8,3,8,2,5,1,9,6,4,7,6,7,4,2,3,8,1,5,9,4,3,7,8,2,1,5,9,6,5,6,9,7,4,3,2,8,1,2,1,8,9,5,6,4,7,3]],[[2,0,6,9,3,0,0,8,0,0,5,0,2,0,6,9,4,0,0,0,4,1,0,8,0,0,0,0,0,1,3,4,0,0,0,8,0,0,0,0,6,0,3,0,4,3,0,0,5,0,9,0,1,6,0,1,5,0,2,0,0,0,9,8,0,3,6,0,0,0,0,0,0,2,0,0,0,3,6,0,1],[2,7,6,9,3,4,1,8,5,1,5,8,2,7,6,9,4,3,9,3,4,1,5,8,2,6,7,7,6,1,3,4,2,5,9,8,5,8,9,7,6,1,3,2,4,3,4,2,5,8,9,7,1,6,6,1,5,4,2,7,8,3,9,8,9,3,6,1,5,4,7,2,4,2,7,8,9,3,6,5,1]],[[9,0,0,0,0,2,6,4,0,6,4,0,0,3,0,0,7,8,0,0,8,0,0,0,0,1,0,7,0,6,0,9,0,0,0,0,1,0,0,0,0,7,0,5,9,4,0,0,3,2,0,0,0,0,3,0,7,6,4,0,5,0,0,0,6,0,9,1,5,3,0,7,0,0,0,2,0,0,0,0,4],[9,1,3,7,8,2,6,4,5,6,4,5,1,3,9,2,7,8,2,7,8,4,5,6,9,1,3,7,8,6,5,9,4,1,3,2,1,3,2,8,6,7,4,5,9,4,5,9,3,2,1,7,8,6,3,2,7,6,4,8,5,9,1,8,6,4,9,1,5,3,2,7,5,9,1,2,7,3,8,6,4]],[[0,8,0,6,2,0,1,0,7,0,0,0,0,0,0,0,5,8,4,0,0,0,0,0,2,0,0,9,5,0,2,0,0,8,1,4,2,0,7,1,0,4,0,0,0,0,4,0,9,0,5,0,0,0,3,0,6,0,4,0,5,8,0,0,0,0,0,0,0,0,3,9,8,1,0,3,6,0,4,7,0],[5,8,9,6,2,3,1,4,7,6,3,2,4,1,7,9,5,8,4,7,1,5,9,8,2,6,3,9,5,3,2,7,6,8,1,4,2,6,7,1,8,4,3,9,5,1,4,8,9,3,5,7,2,6,3,9,6,7,4,2,5,8,1,7,2,4,8,5,1,6,3,9,8,1,5,3,6,9,4,7,2]],[[0,0,1,4,0,3,8,7,0,0,0,6,8,0,7,0,0,0,0,0,9,0,1,0,0,3,0,0,0,8,7,0,0,0,0,0,2,1,0,3,0,0,7,9,5,0,0,5,0,0,1,0,6,8,0,0,2,0,3,0,0,0,0,0,0,0,9,0,0,1,4,0,1,4,3,6,0,8,9,5,2],[5,2,1,4,6,3,8,7,9,4,3,6,8,9,7,5,2,1,8,7,9,5,1,2,4,3,6,3,6,8,7,5,9,2,1,4,2,1,4,3,8,6,7,9,5,7,9,5,2,4,1,3,6,8,9,5,2,1,3,4,6,8,7,6,8,7,9,2,5,1,4,3,1,4,3,6,7,8,9,5,2]]]
 property int level:0
 property var clues:[]
 property var solution:[]
 property var cells:[]
 property int selected:-1
 property bool won:false
 property var undoState:null
 function load(n){level=n%puzzles.length;clues=puzzles[level][0].slice(0);solution=puzzles[level][1].slice(0);cells=clues.slice(0);selected=-1;won=false;undoState=null;}
 function conflict(i){var v=cells[i];if(!v)return false;var r=Math.floor(i/9),c=i%9;for(var j=0;j<81;j++)if(j!==i&&cells[j]===v&&(Math.floor(j/9)===r||j%9===c||(Math.floor(j/27)===Math.floor(r/3)&&Math.floor((j%9)/3)===Math.floor(c/3))))return true;return false;}
 function enter(v){if(won||selected<0||clues[selected]||cells[selected]===v)return;var a=cells.slice(0);undoState={i:selected,v:a[selected]};a[selected]=v;cells=a;check();}
 function check(){var ok=true;for(var i=0;i<81;i++)if(cells[i]!==solution[i]){ok=false;break;}won=ok;}
 function undo(){if(!undoState)return;var a=cells.slice(0);a[undoState.i]=undoState.v;selected=undoState.i;cells=a;undoState=null;check();}
 function saveSession(){return {level:level,cells:cells,selected:selected,undo:undoState};}
 function restoreSession(s){if(!s||!s.cells||s.cells.length!==81||s.level<0||s.level>=puzzles.length)return;load(s.level);cells=s.cells;selected=s.selected;undoState=s.undo;check();}
 Component.onCompleted:{load(Math.floor(Math.random()*puzzles.length));forceActiveFocus();}
 Keys.onPressed:{if(event.key===Qt.Key_Escape||event.key===Qt.Key_Back){g.exitRequested();event.accepted=true;}}
 MouseArea{anchors.fill:parent;preventStealing:true}
 Column{anchors.horizontalCenter:parent.horizontalCenter;anchors.top:parent.top;anchors.topMargin:18*g.u;width:440*g.u;spacing:12*g.u
  Row{width:parent.width;height:54*g.u;spacing:10*g.u
   Rectangle{width:55*g.u;height:54*g.u;radius:10*g.u;color:"#263946";Text{anchors.centerIn:parent;text:"‹";font.pixelSize:38*g.u;color:"white"}MouseArea{anchors.fill:parent;onClicked:g.exitRequested()}}
   Text{width:230*g.u;height:54*g.u;text:"数独";font.pixelSize:31*g.u;font.bold:true;color:"#edf5ff";verticalAlignment:Text.AlignVCenter}
   Text{height:54*g.u;text:"关 "+(g.level+1);font.pixelSize:22*g.u;color:"#8ec5f4";verticalAlignment:Text.AlignVCenter}
  }
  Text{width:parent.width;height:27*g.u;text:g.won?"完成！恭喜你":g.selected<0?"选择空格，再选择数字":"红色表示重复数字";horizontalAlignment:Text.AlignHCenter;font.pixelSize:18*g.u;color:g.won?"#bde6b0":"#aec2d0"}
  Rectangle{id:board;width:432*g.u;height:width;anchors.horizontalCenter:parent.horizontalCenter;color:"#8fa7bb"
   Grid{anchors.fill:parent;columns:9;spacing:1.5*g.u
    Repeater{model:81;Rectangle{property bool given:!!g.clues[index];property bool selected:index===g.selected;property bool related:g.selected>=0&&(Math.floor(index/9)===Math.floor(g.selected/9)||index%9===g.selected%9||(Math.floor(index/27)===Math.floor(g.selected/27)&&Math.floor((index%9)/3)===Math.floor((g.selected%9)/3)))
      width:(board.width-12*g.u)/9;height:width;color:selected?"#557d9e":related?"#2d4355":given?"#233443":"#1c2937"
      border.color:(index%3===2||Math.floor(index/9)%3===2)?"#8da6b5":color;border.width:(index%3===2||Math.floor(index/9)%3===2)?1:0
      Text{anchors.centerIn:parent;text:g.cells[index]||"";font.pixelSize:25*g.u;font.bold:parent.given;color:g.conflict(index)?"#ff9c97":parent.given?"#e4edf3":"#91d5f4"}
      MouseArea{anchors.fill:parent;onClicked:g.selected=index}
    }}
   }
  }
  Row{width:parent.width;height:48*g.u;spacing:4*g.u
   Repeater{model:9;Rectangle{width:45*g.u;height:48*g.u;radius:6*g.u;color:hit.pressed?"#5c8aab":"#2a4358";Text{anchors.centerIn:parent;text:index+1;font.pixelSize:25*g.u;color:"#e9f4ff"}MouseArea{id:hit;anchors.fill:parent;onClicked:g.enter(index+1)}}}
  }
  Row{width:parent.width;height:48*g.u;spacing:8*g.u
   Repeater{model:["清除","撤销","下一关"];Rectangle{width:141*g.u;height:48*g.u;radius:8*g.u;color:index===2?"#8ec5f4":"#263946";Text{anchors.centerIn:parent;text:modelData;font.pixelSize:20*g.u;color:index===2?"#122332":"#f1f4f4"}MouseArea{anchors.fill:parent;onClicked:{if(index===0)g.enter(0);else if(index===1)g.undo();else g.load(g.level+1);}}}}
  }
 }
}
