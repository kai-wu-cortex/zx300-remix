import QtQuick 2.3
import QtTest 1.0
import "../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true;page:"player"}
 TestCase {
  name:"NativeCloudInteraction";when:windowShown
  function init(){app.visible=true;app.page="player";app.coverMode=false;}
  function test_volume_only_after_change(){
   app.volumeSeen=-1;app.volumeVisible=false;
   app.consume({active:true,revision:1,lyricRevision:0,volumeRevision:10,player:{volume:31}});verify(!app.volumeVisible);
   app.consume({active:true,revision:1,lyricRevision:0,volumeRevision:11,player:{volume:32}});verify(app.volumeVisible);compare(app.popupVolume,32);
   wait(1100);app.consume({active:true,revision:1,lyricRevision:0,volumeRevision:12,player:{volume:33}});wait(600);verify(app.volumeVisible);wait(1100);verify(!app.volumeVisible);
  }
  function test_fullscreen_volume_layer(){app.coverMode=true;app.showVolume(31);var popup=findChild(app,"ZX300VolumePopup"),full=findChild(app,"ZX300FullCover");verify(popup.visible&&popup.z>full.z);app.volumeVisible=false;}
  function test_cover_small_touch_jitter(){mousePress(app,240,300);mouseMove(app,248,305,40);mouseRelease(app,248,305);verify(app.coverMode);app.coverMode=false;}
  function test_cover_tap_without_art(){mouseClick(app,240,300);wait(200);verify(app.coverMode);var full=findChild(app,"ZX300FullCover");verify(full.visible);mouseClick(app,240,400);verify(!app.coverMode);}
 }
}
