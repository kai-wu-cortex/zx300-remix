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
 }
}
