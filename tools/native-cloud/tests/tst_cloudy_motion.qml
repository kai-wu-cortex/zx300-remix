// SPDX-License-Identifier: AGPL-3.0-only
import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud/CloudyMotion.js" as Motion
TestCase {
 name:"CloudyMotion"
 function words(s){return s.map(function(t){return {text:t};});}
 function estimatedWidth(s){return s.replace(/[^\x00-\xff]/g,"aa").length*20;}
 function test_phrase_boundaries(){
  compare(Motion.units(words(["雨","中 ","相","逢 ","是","你"])),[2,4,6]);
  compare(Motion.units(words(["Wait",", ","don","’","t ","go"])),[2,5,6]);
  compare(Motion.units(words("看着小船驶向远方".split(""))),[4,8]);
  var w=words(["风","吹","过","海","岸","线","了，","晚","霞","落","下"]);
  compare(Motion.split(w,Motion.units(w),2),[7,11]);
 }
 function test_timing_and_spark_lifetime(){
  var s=Motion.spread("来 Fly",1000,5000);
  compare(s.length,2);compare(s[1].at,1850);compare(s[1].end,4400);
  compare(Motion.latest(s,999),null);compare(Motion.latest(s,1599).text,"来 ");
  compare(Motion.latest(s,1600),null);compare(Motion.latest(s,1850).text,"Fly");
  compare(Motion.swell(-1,200),0);compare(Motion.swell(100,75),1);
 }
 function test_seeking_is_deterministic_and_bounded(){
  var modes=["cloudyClassic","cloudyPartita","cloudyTilt"];
  for(var i=0;i<modes.length;i++){
   for(var n=0;n<30;n++){
    var l={at:2317*n,text:"收起船帆，follow the light"};
    var p=Motion.arrange(modes[i],l,l.at+4000,estimatedWidth);
    verify(p.words.length>0&&p.words.length<=28);verify(p.guides.length<=3);
    compare(p.words.map(function(w){return w.text;}).join(""),l.text);
    compare(JSON.stringify(p),JSON.stringify(Motion.arrange(modes[i],l,l.at+4000,estimatedWidth)));
    verify(l.words===undefined);
    for(var j=0;j<p.words.length;j++){
     var w=p.words[j];verify(w.x>0&&w.x<480&&w.y>145&&w.y<575);
     verify(w.end>=w.at&&w.at>=l.at&&w.end<=l.at+4000);
    }
   }
  }
 }
 function test_complex_text_uses_single_label(){
  var samples=["看🌙升起","cafe\u0301","هلال",new Array(30).join("风")];
  for(var i=0;i<samples.length;i++)
   compare(Motion.arrange("cloudyTilt",{at:0,text:samples[i]},4000,estimatedWidth).words.length,0);
 }
}
