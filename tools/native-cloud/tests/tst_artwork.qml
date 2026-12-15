import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true
  property var requests:[]
  property string fixture:Qt.resolvedUrl("artwork-fixture.png")
  function art(id){return id?fixture:"";}
  function poll(){}
  function request(method,route,body,callback){requests=requests.concat([body]);}
 }
 TestCase {
  name:"PersistentPlayerArtwork";when:windowShown
  function init(){app.api="";app.requests=[];app.artRequested="";app.artRequestedAt=0;app.visible=true;app.history=[];app.page="player";app.sessionData={active:true,player:{song:{id:"123",name:"Fixture",artist:"Test",duration:180000},elapsed:12000},queue:[]};}
  function test_capsule_reentry_retains_and_repaints(){
   var cover=findChild(app,"CloudCoverFade");verify(cover);tryVerify(function(){return cover.available&&cover.isImageLoaded(cover.artwork);},3000);
   var source=cover.artwork;
   for(var i=0;i<4;i++){
    app.chooseTab(0);wait(30);compare(cover.visible,false);compare(cover.artwork,source);verify(cover.isImageLoaded(source));
    mouseClick(findChild(app,"CloudMiniPlayer"),150,32);compare(app.page,"player");wait(100);
    verify(cover.isImageLoaded(source));var pixels=cover.getContext("2d").getImageData(240,100,1,1).data;verify(pixels[0]>150,"large cover must repaint on capsule entry");
   }
   compare(app.player.elapsed,12000);
  }
  function test_failed_cover_reentry_retries_with_cooldown(){
   app.api="http://fixture/";app.sessionData={active:true,network:"connected",artState:"failed",player:{song:{id:"123",name:"Fixture",artist:"Test",duration:180000}},queue:[]};
   app.artRequested="123";app.artRequestedAt=Date.now()-11000;app.ensureArt(true);compare(app.requests.length,1);compare(app.requests[0].command,"art");
   app.ensureArt(true);compare(app.requests.length,1);
   app.artRequestedAt=0;app.sessionData={active:true,network:"connected",artState:"ready",player:{song:{id:"123",name:"Fixture",artist:"Test",duration:180000}},queue:[]};app.ensureArt(true);compare(app.requests.length,1);
   app.api="";
  }
  function test_missing_cached_cover_retries_once_after_reconnect(){
   app.api="http://fixture/";
   var player={offlineOnly:true,song:{id:"123",name:"Fixture",artist:"Test",duration:180000}};
   app.sessionData={active:true,network:"disconnected",artState:"failed",player:player,queue:[]};
   app.ensureArt(true);compare(app.requests.length,0);
   app.sessionData={active:true,network:"connected",artState:"failed",player:player,queue:[]};
   app.ensureArt();app.ensureArt();app.ensureArt(true);compare(app.requests.length,1);
   compare(app.requests[0].command,"art");compare(app.requests[0].arg,"123");
   app.api="";
  }
  function test_capsule_transition_and_cancellation(){
   app.chooseTab(0);var cover=findChild(app,"CloudCoverFade");var source=cover.artwork;
   mouseClick(findChild(app,"CloudMiniPlayer"),150,32);verify(app.capsuleAnimating);verify(app.playerReveal<1);
   var historyLength=app.history.length;app.openFromCapsule();compare(app.history.length,historyLength);
   wait(130);verify(app.playerReveal>0&&app.playerReveal<1);compare(cover.artwork,source);
   tryCompare(app,"playerReveal",1,700);tryCompare(app,"capsuleAnimating",false,700);compare(cover.scale,1);compare(cover.y,0);
   app.back();app.openFromCapsule();verify(app.capsuleAnimating);app.back();verify(!app.capsuleAnimating);compare(app.playerReveal,1);
  }
  function test_full_art_released_when_closed(){
   app.coverMode=true;
   var full=findChild(app,"CloudFullArt");
   tryCompare(full,"status",Image.Ready);verify(!full.cache);
   compare(full.sourceSize.width,384);compare(full.sourceSize.height,384);
   app.back();verify(!app.coverMode);tryCompare(full,"status",Image.Null);
  }
  function test_track_change_releases_previous_artwork(){
   var cover=findChild(app,"CloudCoverFade"),old=cover.artwork;tryVerify(function(){return cover.isImageLoaded(old);},3000);
   app.sessionData={active:true,player:{volume:7},queue:[]};wait(100);compare(cover.artwork,"");verify(!cover.isImageLoaded(old));
  }
 }
}
