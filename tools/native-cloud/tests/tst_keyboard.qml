import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud" as Cloud
Item {
 width:480;height:800
 Cloud.NativeCloud {id:app;visible:true
  property var requests:[]
  function poll(){}
  function request(method,route,body,callback){requests=requests.concat([body]);}
 }
 TestCase {
  name:"ContinuousPinyinKeyboard";when:windowShown
  function readDictionary(name){var xhr=new XMLHttpRequest();xhr.open("GET",Qt.resolvedUrl("../../../resources/sony-cloud/"+name),false);xhr.send();return JSON.parse(xhr.responseText);}
  function initTestCase(){app.pinyin=readDictionary("Pinyin.json");app.pinyinPhrases=readDictionary("PinyinPhrases.json");}
  function init(){app.api="";app.visible=true;app.sessionData={player:{},queue:[]};app.requests=[];app.history=[];app.page="search";app.searchQuery="";app.composing="";app.candidatePage=0;app.chinese=true;app.numbers=false;app.caps=false;app.keyboard=true;wait(20);}
  function type(text){for(var i=0;i<text.length;i++)app.typeKey(text.charAt(i));}
  function click(name){var item=findChild(app,name);verify(item,name);mouseClick(item,item.width/2,item.height/2);}
  function test_touch_continuous_artist(){
   var value="zhoujielun";for(var i=0;i<value.length;i++)click("CloudKey_"+value.charAt(i));
   compare(app.composing,value);compare(app.candidates[0].text,"周杰伦");
   click("CloudCandidate1");compare(app.searchQuery,"周杰伦");compare(app.composing,"");
  }
  function test_phrase_keeps_uncommitted_suffix(){
   type("zhoujielunqingtian");click("CloudCandidate1");compare(app.searchQuery,"周杰伦");compare(app.composing,"qingtian");
   click("CloudCandidate1");compare(app.searchQuery,"周杰伦晴天");compare(app.composing,"");
  }
  function test_unknown_phrase_syllables_and_partial(){
   type("haomao");compare(app.composingParts[0].key,"hao");click("CloudCandidate1");compare(app.searchQuery,"好");compare(app.composing,"mao");
   app.composing="zhongguor";click("CloudCandidate1");compare(app.composing,"r");verify(app.candidates.length>0);
  }
  function test_apostrophe_boundaries(){
   type("zhou'jie'lun'hao");compare(app.candidates[0].text,"周杰伦");click("CloudCandidate1");compare(app.composing,"hao");
   app.composing="xi'an";compare(app.composingParts.length,2);compare(app.composingLabel,"xi · an");
  }
  function test_paging_delete_and_space(){
   type("shi");verify(app.candidates.length>8);var next=app.candidates[4].text;click("CloudCandidate5");compare(app.candidatePage,1);
   click("CloudCandidate1");compare(app.searchQuery,next);compare(app.candidatePage,0);
   type("niha");click("CloudKeyboardControl3");compare(app.composing,"nih");type("ao");click("CloudKeyboardControl2");compare(app.searchQuery,next+"你好");
   click("CloudKeyboardControl3");compare(app.searchQuery,next+"你");
  }
  function test_search_commits_pending_composition(){
   type("chenyixunshinian");click("CloudKeyboardControl4");compare(app.searchQuery,"陈奕迅十年");compare(app.composing,"");verify(!app.keyboard);
   compare(app.requests.length,1);compare(app.requests[0].command,"search");
  }
  function test_english_numbers_and_hide(){
   click("CloudKeyboardControl1");type("hello");compare(app.searchQuery,"hello");compare(app.composing,"");
   click("CloudKeyboardControl0");wait(20);compare(app.numbers,true);click("CloudKey_1");compare(app.searchQuery,"hello1");click("CloudKeyboardHide");verify(!app.keyboard);
  }
  function test_opaque_background_and_candidate_bounds(){
   var panel=findChild(app,"CloudKeyboard"),row=findChild(app,"CloudCandidates"),key=findChild(app,"CloudKey_q");
   compare(panel.color.a,1);verify(row.mapToItem(app,0,row.height).y<=key.mapToItem(app,0,0).y);
   for(var i=0;i<6;i++){var c=findChild(app,"CloudCandidate"+i),p=c.mapToItem(app,0,0);verify(p.x>=0&&p.x+c.width<=480);verify(p.y+c.height<=800);}
   mouseClick(panel,478,470);compare(app.page,"search");verify(app.keyboard);compare(app.requests.length,0);
  }
 }
}
