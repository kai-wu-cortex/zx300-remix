import QtQuick 2.3
import QtTest 1.0
import "../resources/astrapod" as Addons
Item {
 id:root;width:480;height:800
 ListModel {id:albums}
 Item {id:page;width:480;height:700;objectName:"AlbumList"
  states:State{name:"DataExists"}
  property int selected_index:0
  property int update_db_counter:0
  property int clickedIndex:-1
  property int menuIndex:-1
  property int resumes:0
  signal listChanged()
  function touchListAt(i,title){clickedIndex=i;}
  function createContextMenu(i,title){menuIndex=i;}
  function requestUpdateSelectedIndex(i){selected_index=i;}
  function setScrollPositionResume(){resumes++;}
  Component {id:original;Item{width:480;height:85}}
  ListView {id:list;y:90;width:480;height:608;model:albums;delegate:original;clip:true}
  Item {id:bar;property var flickable:list;visible:true}
 }
 Component {id:factory;Addons.SonyAlbumFlow{}}
 TestCase {
  name:"SonyAlbumFlow";when:windowShown
  property var adapter
  function init(){
   albums.clear();for(var i=0;i<30;i++)albums.append({IsExistContentsCacheRole:true,NameQstringRole:"测试专辑 "+i,AdditionalTextQstringRole:"演出者",MainCoverArtRole:"",ContentsNumUint32Role:"12 首"});
   page.selected_index=0;page.clickedIndex=-1;page.menuIndex=-1;page.resumes=0;
   adapter=factory.createObject(page);verify(adapter.install(list,page));wait(100);
  }
  function cleanup(){adapter.uninstall();verify(list.visible&&list.enabled&&bar.visible);compare(list.delegate,original);adapter.destroy();wait(30);}
  function test_initial_and_bounded(){compare(adapter.albumCount,30);compare(adapter.currentIndex,0);var v=findChild(adapter,"ZX300AlbumFlowView");verify(v.currentItem);verify(Math.abs(v.currentItem.relative)<0.02);verify(v.contentItem.children.length<15,"Do not create every album");}
  function test_center_opens_native_album(){mouseClick(adapter,240,200);compare(page.clickedIndex,0);compare(page.resumes,1);}
  function test_hold_uses_native_menu(){mousePress(adapter,240,200);wait(950);mouseRelease(adapter,240,200);compare(page.menuIndex,0);compare(page.clickedIndex,-1);}
  function test_swipe_and_back_position(){
   mousePress(adapter,370,200);mouseMove(adapter,340,200,30);mouseMove(adapter,270,200,100);mouseMove(adapter,170,200,100);mouseRelease(adapter,170,200);wait(1500);
   verify(adapter.currentIndex>0);compare(page.clickedIndex,-1);compare(page.menuIndex,-1);
   var i=adapter.currentIndex;mouseClick(adapter,240,200);compare(page.clickedIndex,i);compare(page.selected_index,i);
   adapter.uninstall();adapter.destroy();wait(30);adapter=factory.createObject(page);verify(adapter.install(list,page));wait(100);compare(adapter.currentIndex,i);
  }
  function test_metadata_arrives(){var v=findChild(adapter,"ZX300AlbumFlowView");albums.setProperty(0,"IsExistContentsCacheRole",false);wait(30);mouseClick(adapter,240,200);compare(page.clickedIndex,-1);albums.setProperty(0,"NameQstringRole","中文专辑 完整名称");albums.setProperty(0,"IsExistContentsCacheRole",true);wait(30);compare(v.currentItem.albumTitle,"中文专辑 完整名称");}
  function test_native_reset_preserves_selection(){
   adapter.choose(5);wait(500);mouseClick(adapter,240,200);compare(page.clickedIndex,5);
   page.selected_index=0;page.state="";
   albums.clear();wait(30);for(var i=0;i<30;i++)albums.append({IsExistContentsCacheRole:true,NameQstringRole:"恢复专辑 "+i,AdditionalTextQstringRole:"演出者",MainCoverArtRole:"",ContentsNumUint32Role:"10 首"});
   page.listChanged();wait(200);compare(adapter.currentIndex,5);compare(page.state,"DataExists");
   var store=adapter.resumeStore;adapter.uninstall();adapter.destroy();wait(30);adapter=factory.createObject(page,{resumeStore:store});verify(adapter.install(list,page));wait(100);compare(adapter.currentIndex,5);
  }
  function test_empty_and_model_reset(){albums.clear();wait(50);compare(adapter.albumCount,0);adapter.choose(5);mouseClick(adapter,240,200);compare(page.clickedIndex,-1);albums.append({IsExistContentsCacheRole:true,NameQstringRole:"新增",AdditionalTextQstringRole:"演出者",MainCoverArtRole:"",ContentsNumUint32Role:"1 首"});wait(100);adapter.choose(0);compare(adapter.albumCount,1);compare(adapter.currentIndex,0);}
  function test_interrupt_flick(){mousePress(adapter,400,200);mouseMove(adapter,360,200,20);mouseMove(adapter,100,200,40);mouseRelease(adapter,100,200);wait(60);mousePress(adapter,240,200);var at=adapter.contentX;wait(100);verify(Math.abs(adapter.contentX-at)<1);mouseRelease(adapter,240,200);wait(600);compare(page.clickedIndex,-1);}
 }
}
