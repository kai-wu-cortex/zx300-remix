import QtQuick 2.3
import QtTest 1.1
import "../../../resources/astrapod" as Sony
Item {
 id:screen;width:480;height:800
 Item {id:cloud;property bool opening:false}
 Item {id:home;width:480;height:600
  property var function_icon_info:({})
  property var icon_list:({count:function(){return test.count;},get:function(i){return {icon_name:i===test.sensme?"SensMe channels":"Other",file_name:i===test.sensme?"filter_sensme_normal.png":"other.png"};}})
  Flickable {id:stock;width:480;height:400;y:94;contentWidth:960;contentHeight:400
   property int columnCount:2;property int iconCountPerPage:8;property int cellWidth:240;property int cellHeight:100;property bool iconAnimation:false
   function gridViewBinding(page){}
  }
  Flickable {id:pager;objectName:"ZX300SonyHomeMotion";width:480;height:400;y:94;contentWidth:960;contentHeight:400;clip:true}
 }
 Sony.SonyWiliEntry {id:entry;rootItem:screen;nativeApp:cloud}
 TestCase {
  id:test;name:"WiliLibraryPlacement";when:windowShown
  property int count:12
  property int sensme:10
  function init(){cloud.visible=false;count=12;sensme=10;home.visible=true;stock.iconAnimation=false;pager.contentX=0;verify(entry.placeInLibrary(home));}
  function test_second_page_below_sensme(){compare(entry.parent,pager.contentItem);compare(entry.x,480);compare(entry.y,200);compare(entry.width,240);compare(entry.height,100);compare(entry.mapToItem(pager,0,0).x,480);pager.contentX=480;compare(entry.mapToItem(pager,0,0).x,0);}
  function test_stock_reordering_cannot_be_covered(){count=13;verify(!entry.placeInLibrary(home));verify(!entry.visible);}
  function test_sensme_on_page_one_not_replaced(){sensme=2;verify(!entry.placeInLibrary(home));verify(!entry.visible);}
  function test_reordering_and_cloud_hide_entry(){stock.iconAnimation=true;verify(!entry.visible);stock.iconAnimation=false;cloud.visible=true;verify(!entry.visible);}
  function test_missing_model_can_be_retried(){count=0;verify(!entry.placeInLibrary(home));count=12;verify(entry.placeInLibrary(home));compare(entry.librarySlot,12);}
 }
}
