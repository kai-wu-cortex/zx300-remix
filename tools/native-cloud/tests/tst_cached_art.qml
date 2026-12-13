// SPDX-License-Identifier: MIT
import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {
  id:app;visible:true
  property string fixture:Qt.resolvedUrl("artwork-fixture.png")
  function art(id){return id?fixture+"?id="+id+"&v="+artVersion(id):"";}
  function poll(){}
  function request(method,route,body,callback){if(body)spec.fail("unexpected action "+body.command);}
 }
 TestCase {
  id:spec;name:"CachedArtwork";when:windowShown
  function item(n){return findChild(app,n);}
  function init(){
   app.api="";app.visible=true;app.history=[];app.page="list";app.listing="cached";
   app.thumbnailVersions=({});app.sessionData={active:true,network:"disconnected",player:{volume:22},queue:[]};
   var rows=[];for(var i=0;i<12;i++)rows.push({id:String(i+1),name:"Track "+i,artist:"Artist"});
   app.rows=rows;
   tryVerify(function(){return !!item("CloudRowArt0");});
  }
  function cleanup(){app.visible=false;}
  function test_share_list_strip_and_wall(){
   var list=item("CloudRowArt0");tryCompare(list,"status",Image.Ready);
   var url=String(list.source),size=list.sourceSize.width;
   verify(list.cache);compare(size,160);app.openFlow();
   var jacket=item("WaveArt0");verify(!!jacket);verify(jacket.cache);
   compare(String(jacket.source),url);compare(jacket.sourceSize.width,size);
   compare(jacket.sourceSize.height,size);tryCompare(jacket,"status",Image.Ready);
   compare(app.backgroundId,"");
   var mini=item("WaveMiniArt");verify(mini.cache);compare(mini.sourceSize.width,size);compare(String(mini.source),url);
   var w=item("WaveLibrary");w.screenOff=true;w.showWall=true;
   var tile=item("WaveTileArt0");verify(!!tile);verify(tile.cache);compare(tile.sourceSize.width,size);
   compare(tile.sourceSize.height,size);compare(String(tile.source),url);
   tryCompare(tile,"status",Image.Ready);
   app.thumbnailVersions={"1":3};verify(String(tile.source)!==url);tryCompare(tile,"status",Image.Ready);
  }
  function test_single_detail_after_motion(){
   app.openFlow();
   var strip=item("CloudCoverFlow"),detail=item("WaveDetail0");
   tryCompare(detail,"status",Image.Ready);compare(detail.sourceSize.width,264);
   compare(String(item("WaveDetail1").source),"");
   strip.settle(1,.36);verify(strip.moving);
   compare(String(detail.source),"");compare(String(item("WaveDetail1").source),"");
   tryCompare(strip,"moving",false);tryCompare(item("WaveDetail1"),"status",Image.Ready);
   compare(String(item("WaveDetail1").source),String(item("WaveArt1").source));
   compare(String(detail.source),"");
  }
  function test_memory_backoff(){
   app.openFlow();
   var w=item("WaveLibrary");tryCompare(item("WaveDetail0"),"status",Image.Ready);
   w.pressure=1;compare(String(item("WaveDetail0").source),"");
   verify(!item("WaveArt0").cache);compare(item("WaveArt0").sourceSize.width,80);
   w.showWall=true;verify(!item("WaveTileArt0").cache);compare(item("WaveTileArt0").sourceSize.width,80);
   w.pressure=2;tryVerify(function(){return !item("WaveWall");});
   compare(String(item("WaveMiniArt").source),"");
   w.pressure=0;tryVerify(function(){return !!item("WaveWall");});
   tryCompare(item("WaveTileArt0"),"status",Image.Ready);
  }
 }
}
