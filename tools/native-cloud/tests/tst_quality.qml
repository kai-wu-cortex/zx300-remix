import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true;property var sent:[];function poll(){}function request(method,path,data,done){sent=sent.concat([data]);}}
 TestCase {
  name:"SourceQuality";when:windowShown
  function state(q){return {active:true,quality:q,busy:false,revision:0,lyricRevision:0,kind:"",result:"",network:"disconnected",player:{volume:24},queue:[]};}
  function init(){app.visible=true;app.page="source-quality";app.history=[{}];app.pending=false;app.requestedQuality="";app.sent=[];app.accountAfterConnect=false;app.sessionData=state("default");}
  function test_all_levels_and_default(){compare(app.qualityOptions.length,9);var levels=["default","standard","exhigh","lossless","hires","jyeffect","sky","jymaster","vivid"];for(var i=0;i<levels.length;i++){compare(app.qualityOptions[i].id,levels[i]);verify(findChild(app,"CloudQuality_"+levels[i])!==null);}}
  function test_selection_waits_for_saved_state(){app.chooseQuality("hires");compare(app.sent[0].command,"quality");compare(app.sent[0].arg,"hires");verify(findChild(app,"CloudQualitySelected_default").visible);verify(!findChild(app,"CloudQualitySelected_hires").visible);app.pending=false;app.consume(state("hires"));verify(findChild(app,"CloudQualitySelected_hires").visible);compare(app.requestedQuality,"");}
  function test_duplicate_and_invalid_selection(){app.chooseQuality("wrong");compare(app.sent.length,0);app.chooseQuality("default");compare(app.sent.length,0);app.chooseQuality("lossless");app.chooseQuality("sky");compare(app.sent.length,1);}
  function test_actual_quality_not_requested_label(){app.sessionData={sourceQuality:{requested:"hires",level:"exhigh",format:"mp3",br:320000}};var text=app.sourceQualityText();verify(text.indexOf("极高音质")>=0);verify(text.indexOf("320 kbps")>=0);verify(text.indexOf("与所选不同")>=0);}
  function test_high_resolution_metadata(){app.sessionData={sourceQuality:{requested:"hires",level:"hires",format:"flac"},sourceRate:96000,sourceBits:24};verify(app.sourceQualityText().indexOf("96 kHz / 24 bit")>=0);}
  function test_header_alignment(){var title=findChild(app,"CloudNavTitle"),back=findChild(app,"CloudNavBack");compare(title.y+title.height/2,back.y+back.height/2);compare(title.verticalAlignment,Text.AlignVCenter);}
  function test_wired_quality_and_effects_follow_the_current_decoder(){
   function playing(mode,decoded){
    var s=state("standard");
    s.stockDirect=true;s.audioOutput=mode;s.pcm4Open=mode==="wired";
    s.stockDecoded=decoded;s.stockRate=44100;
    s.sourceRate=44100;s.sourceChannels=2;s.sourceQuality={level:"standard",format:"mp3"};
    s.dspRequested=7;s.dspPersistent=true;s.dspLaunched=7;s.dspActive=7;s.hxMode=4;
    s.player={volume:24,song:{id:"123",duration:240000},running:true,paused:false};
    return s;
   }
   app.page="player";app.sessionData=playing("wired","pending");
   var quality=findChild(app,"CloudSourceBadge"),rate=findChild(app,"CloudDecoderBadge");
   verify(!rate.active);compare(app.dspLive,0);
   app.sessionData=playing("wired","mp3");
   verify(rate.visible);compare(rate.badgeStyle.label,"44.1 kHz");
   compare(quality.badgeStyle.label,"标准音质");verify(quality.x+quality.width<rate.x);
   var symbols=["hx-wave","hf-spark","z1-filter"];
   for(var i=0;i<3;i++){
    var name="CloudDspBadge"+(1<<i);
    verify(findChild(app,name).applied);
    compare(findChild(app,name+"Icon").symbol,symbols[i]);
   }
   app.sessionData=playing("pan-bluetooth","mp3");
   verify(!rate.visible);compare(app.dspLive,0);compare(app.dspRequested,7);
   compare(quality.x+quality.width/2,206);
   app.openSetting("dsp");verify(app.dspPersistent);
   for(i=0;i<3;i++)verify(findChild(app,"CloudDsp_"+(1<<i)).enabled);
  }
  function test_badge_all_levels_same_size_and_position(){app.page="player";var badge=findChild(app,"CloudSourceBadge");var levels=["standard","exhigh","lossless","hires","jyeffect","sky","jymaster","vivid"];for(var i=0;i<levels.length;i++){app.sessionData={sourceQuality:{level:levels[i]},player:{song:{id:"123",duration:240000},volume:24},queue:[]};compare(badge.width,88);compare(badge.height,24);compare(badge.x+badge.width/2,206);compare(badge.y,23);compare(badge.tier,i);verify(findChild(app,"CloudSourceBadgeText").text.length>0);}}
  function test_cached_badges_follow_each_file(){app.page="list";app.listing="cached";app.rows=[{id:"1",name:"曲目一",artist:"歌手",quality:{level:"hires"}},{id:"2",name:"曲目二",artist:"歌手",quality:{level:"lossless"}},{id:"3",name:"旧缓存",artist:"歌手"}];wait(100);var b=findChild(app,"CloudCachedBadge0");verify(b!==null);verify(b.visible);compare(b.width,88);compare(b.height,24);compare(findChild(app,"CloudCachedBadge0Text").text,"Hi-Res");compare(findChild(app,"CloudCachedBadge1Text").text,"无损音质");compare(findChild(app,"CloudCachedBadge2Text").text,"音源待确认");verify(findChild(app,"CloudCachedBadge0Icon")===null);app.rows=[];}
  function test_badge_uses_returned_quality(){app.sessionData={quality:"vivid",sourceQuality:{requested:"vivid",level:"lossless",format:"flac"},player:{volume:24}};compare(app.sourceBadge.label,"无损音质");compare(app.sourceBadge.tier,2);app.sessionData={quality:"vivid",player:{volume:24}};compare(app.sourceBadge.label,"音源待确认");compare(app.sourceBadge.tier,0);}
 }
}
