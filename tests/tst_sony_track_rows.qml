import QtQuick 2.3
import QtTest 1.0
import "../resources/astrapod" as Addons
Item {
 id:root;width:480;height:800
 ListModel{id:tracks}
 Item {
  id:page;width:480;height:700
  property int clickedIndex:-1
  property int menuIndex:-1
  property int resumes:0
  function touchListAt(i,title){clickedIndex=i;}
  function createContextMenu(i,title){menuIndex=i;}
  function setScrollPositionResume(){resumes++;}
  Component{id:original;Item{width:480;height:85}}
  ListView {
   id:list;width:480;height:600;model:tracks;delegate:original;clip:true
   property bool need_edge_detect:false
   function setFirstPressedYPosition(y){}
   function movingYPosition(y){}
   function onReleasedEvent(){}
  }
 }
 Component{id:factory;Addons.SonyTrackRows{}}
 TestCase {
  name:"SonyTrackRows";when:windowShown
  property var adapter
  function cleanupTestCase(){list.model=null;wait(100);}
  function init(){
   tracks.clear();for(var i=0;i<20;i++)tracks.append({IsExistContentsCacheRole:true,NameQstringRole:"测试歌曲 "+i,CodecUint32Role:"FLAC",IsHighResolutionRole:i===1,AdditionalTextQstringRole:"演出者",TrackDurationUint32Role:"3:20"});
   page.clickedIndex=-1;page.menuIndex=-1;page.resumes=0;
   adapter=factory.createObject(root);verify(adapter.install(list,page));list.contentY=0;wait(80);
  }
  function cleanup(){adapter.uninstall();compare(list.delegate,original);adapter.destroy();wait(20);}
  function test_deferred_metadata(){
   tracks.setProperty(0,"IsExistContentsCacheRole",false);wait(20);
   var row=list.itemAt(10,10);verify(row);compare(row.title,"");
   tracks.setProperty(0,"NameQstringRole","新标题 中文");tracks.setProperty(0,"IsExistContentsCacheRole",true);wait(20);compare(row.title,"新标题 中文");
  }
  function test_click_and_context(){
   mouseClick(list,80,40);compare(page.clickedIndex,0);
   mouseClick(list,440,125);compare(page.menuIndex,1);compare(page.resumes,1);
  }
  function test_long_press(){mousePress(list,80,40);wait(900);mouseRelease(list,80,40);compare(page.menuIndex,0);compare(page.clickedIndex,-1);}
  function test_drag_does_not_activate(){mousePress(list,80,260);mouseMove(list,80,160,100);mouseRelease(list,80,160);wait(50);compare(page.clickedIndex,-1);compare(page.menuIndex,-1);list.cancelFlick();}
  function test_reject_unknown_screen(){var a=factory.createObject(root);verify(!a.install(list,root));compare(a.installed,false);a.destroy();}
 }
}
