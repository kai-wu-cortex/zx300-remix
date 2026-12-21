// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../resources/sony-cloud" as Cloud
Item {
 id:scene;width:480;height:800
 property string nameWanted:"归途 - 雨声.flac"
 property string memoryIcon:"qrc:/common/ic_music_library_list_storage_internal_memory.png"
 property int songActions:0
 property int lastRow:-1
 property string lastLabel:""
 Item {
  id:window;anchors.fill:parent
  Item {} Item {} Item {} Item {} Item {} Item {}
  Item {Item {Item {} Item {} Item {property var item:dialog}}}
 }
 Item {id:app;visible:false;property bool analysisOpen:false;property var analysisSony:null;property string uiFont:"sans-serif"}
 Item {
  id:swipe;width:480;height:542
  Item {width:480;height:542
   Item {id:grid;x:-480;y:-542;width:1440;height:1626
    property var cache:({"FirstLayerFolderList":first,"SecondLayerFolderList":music,"ThirdLayerFolderList":folder})
    Loader {id:topSlot;sourceComponent:folderView}
    Loader {id:musicSlot;sourceComponent:folderView}
    Loader {id:folderSlot;sourceComponent:folderView}
   }
  }
 }
 property Item first:topSlot.item
 property Item music:musicSlot.item
 property Item folder:folderSlot.item
 Component {
  id:folderView
  Item {
   id:screen;x:480;y:542;z:2;width:480;height:542
   property string title:""
   property string storage_icon_path:scene.memoryIcon
   property int update_db_counter:9
   property var list:songs
   property alias view:rows
   signal touchListAt(int index,string item_text)
   signal createContextMenu(int list_index,string contents_name)
   signal setScrollPositionResume()
   onTouchListAt:if(screen===scene.folder){scene.songActions++;scene.lastRow=index;scene.lastLabel=item_text;}
   states:[State{name:"DataExists"}]
   state:"DataExists"
   ListView {
    id:rows;width:480;height:453;y:89
    model:screen.list
    delegate:Item {
     width:480;height:85
     Item {}
     Item {width:480;height:84
      property bool is_show:readyFlag
      property bool is_exist_contents_cache:readyFlag
      property string item_text:label
      property bool is_pressed:false
     }
    }
   }
  }
 }
 ListModel {id:songs}
 Item {id:dialog;visible:false}
 Cloud.SonyAnalyzerEntry {id:bridge;rootItem:window;nativeApp:app;swipe:swipe}
 TestCase {
  name:"SonyFolderMatch";when:windowShown
  function show(p){
   first.visible=p===first;music.visible=p===music;folder.visible=p===folder;
   wait(20);bridge.refresh();
  }
  function init(){
   app.visible=false;app.analysisOpen=false;dialog.visible=false;grid.x=-480;
   bridge.stopped=false;
   first.objectName="FirstLayerFolderList";first.title="内部存储器";
   music.objectName="SecondLayerFolderList";music.title="MUSIC";
   folder.objectName="ThirdLayerFolderList";folder.title="NetEase";
   folder.storage_icon_path=memoryIcon;folder.state="DataExists";folder.enabled=true;
   songs.clear();
   songs.append({label:"春蝉.mp3",readyFlag:true});
   songs.append({label:nameWanted,readyFlag:true});
   songs.append({label:"雨声.flac",readyFlag:true});
   songActions=0;lastRow=-1;lastLabel="";
   verify(bridge.guideSonyFile(nameWanted));show(null);
  }
  function cleanup(){bridge.guideSonyFile("");show(null);}
  function action(){return findChild(scene,"SonySelectFile")}
  function follow(){
   show(first);first.touchListAt(0,"MUSIC");
   show(music);music.touchListAt(2,"NetEase");
   show(folder);
  }
  function settle(){wait(330);bridge.refresh();}
  function test_explicit_click_only(){
   follow();verify(!action().visible);
   settle();verify(action().visible);compare(songActions,0);
   mouseClick(action());compare(songActions,1);
   compare(lastRow,1);compare(lastLabel,nameWanted);
   settle();verify(!action().visible);compare(songActions,1);
  }
  function test_unproven_path_and_sd(){
   show(folder);settle();verify(!action().visible);
   verify(findChild(scene,"SonyFolderGuide").visible);
   folder.storage_icon_path="qrc:/ic_music_library_list_storage_sd_card.png";
   follow();settle();verify(!action().visible);verify(!findChild(scene,"SonyFolderGuide").visible);compare(songActions,0);
  }
  function test_reopen_ends_guide(){
   follow();settle();verify(action().visible);
   app.visible=true;app.visible=false;settle();verify(!action().visible);
   verify(!findChild(scene,"SonyFolderGuide").visible);compare(songActions,0);
  }
  function test_wrong_path_then_resume(){
   show(first);first.touchListAt(0,"Podcasts");
   show(music);music.touchListAt(1,"NetEase");show(folder);
   settle();verify(!action().visible);
   follow();settle();verify(action().visible);
   folder.storage_icon_path="qrc:/ic_music_library_list_storage_sd_card.png";
   bridge.refresh();folder.storage_icon_path=memoryIcon;
   settle();settle();verify(!action().visible);compare(songActions,0);
  }
  function test_stale_duplicate_partial(){
   songs.setProperty(2,"label",nameWanted);follow();settle();verify(!action().visible);
   songs.setProperty(2,"readyFlag",false);songs.setProperty(2,"label","Other.mp3");settle();
   verify(!action().visible);
   songs.setProperty(2,"readyFlag",true);settle();settle();verify(action().visible);
   mousePress(action());folder.update_db_counter++;mouseRelease(action());compare(songActions,0);
   songs.setProperty(1,"label","归途 - 雨声");settle();verify(!action().visible);
  }
  function test_hidden_or_disabled_native_row(){
   follow();settle();verify(action().visible);
   var label=folder.view.itemAt(8,127).children[1];
   try{
    label.opacity=0;bridge.refresh();verify(!action().visible);
    label.opacity=1;label.enabled=false;settle();settle();verify(!action().visible);
   }finally{label.enabled=true;label.opacity=1;}
   compare(songActions,0);
  }
  function test_recheck_at_click(){
   follow();settle();verify(action().visible);
   mousePress(action());grid.x=-478;mouseRelease(action());compare(songActions,0);
   grid.x=-480;settle();verify(!action().visible);
   follow();settle();verify(action().visible);
   mousePress(action());dialog.visible=true;mouseRelease(action());compare(songActions,0);
  }
  function test_expiry_close_uninstall(){
   follow();settle();verify(action().visible);bridge.guideUntil=Date.now()-1;
   mouseClick(action());compare(songActions,0);bridge.refresh();verify(!action().visible);
   verify(bridge.guideSonyFile(nameWanted));follow();settle();
   mouseClick(findChild(scene,"SonyGuideClose"));compare(songActions,0);
   verify(!findChild(scene,"SonyFolderGuide").visible);
   verify(bridge.guideSonyFile(nameWanted));follow();settle();bridge.uninstall();
   verify(!findChild(scene,"SonyFolderGuide").visible);compare(songActions,0);
  }
  function test_no_guessing_large_list(){
   for(var i=0;i<211;i++)songs.append({label:i+".mp3",readyFlag:true});
   follow();settle();verify(!action().visible);verify(findChild(scene,"SonyFolderGuide").visible);
   compare(songActions,0);
  }
  function test_invalid(){
   var invalid=["/a.mp3","../s.mp3","D:\\a.flac"," .mp3","a\nb.mp3","a.mp3.bak","a.mp3\n","a.WAV","",null,12];
   for(var i=0;i<invalid.length;i++)verify(!bridge.guideSonyFile(invalid[i]));
   follow();verify(!findChild(scene,"SonyFolderGuide").visible);
  }
 }
}
