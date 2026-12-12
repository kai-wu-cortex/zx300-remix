import QtQuick 2.3
import QtTest 1.1
import "../../../resources/sony-cloud/FoliaTimeline.js" as Timeline
TestCase {
 name:"FoliaTimeline"
 function test_native_timing(){var r=Timeline.parseYrc('[1000,2000](1000,500,0)风(1700,1300,0)经过');compare(r.lines.length,1);compare(r.lines[0].text,'风经过');compare(r.lines[0].words[1].at,1700);compare(r.lines[0].words[1].end,3000);}
 function test_never_invent_words(){compare(Timeline.parseYrc('[00:01]plain lrc').lines.length,0);compare(Timeline.parseYrc('[1000,2000]plain text').lines.length,0);}
 function test_zero_duration_punctuation(){var r=Timeline.parseYrc('[0,1000](0,1000,0)风(1000,0,0)。');compare(r.lines.length,1);compare(r.lines[0].text,'风。');compare(r.lines[0].words[1].end,1000);}
 function test_invalid_times(){var samples=['[1000,0](1000,1,0)A','[1000,1000](900,500,0)A','[1000,1000](1000,1001,0)A','[1000,1000](1800,100,0)A(1100,100,0)B'];for(var i=0;i<samples.length;i++)compare(Timeline.parseYrc(samples[i]).lines.length,0);}
 function test_unicode_and_plain_text(){var r=Timeline.parseYrc('[0,1000](0,1000,0)<b>风🌙</b>');compare(r.lines[0].words[0].text,'<b>风🌙</b>');}
 function test_seek_is_stateless(){var w={at:1000,end:2000};compare(Timeline.wordState(w,2500),'passed');compare(Timeline.wordState(w,500),'waiting');compare(Timeline.wordState(w,1500),'active');compare(Timeline.wordState(w,2000),'passed');}
 function test_limits(){compare(Timeline.parseYrc(new Array(256002).join('x')).error,'invalid_size');}
 function test_translation_priority_exact_and_immutable(){var lines=Timeline.parseYrc('[1000,1000](1000,1000,0)A\n[2000,1000](2000,1000,0)B\n[3000,1000](3000,1000,0)C').lines;var result=Timeline.withTranslations(lines,[{at:1000,text:'首选'},{at:1000,text:'首选'},{at:1000,text:'第二行'},{at:2999,text:'错位'}],[{at:1000,text:'旧'},{at:2000,text:'回退'}]);compare(result[0].translation,'首选\n第二行');compare(result[1].translation,'回退');compare(result[2].translation,'');compare(lines[0].translation,'');compare(result[0].words,lines[0].words);}
 function test_clock_keeps_raw_anchor_and_resets_on_discontinuity(){
  var sample=Timeline.reconcileClock(2400,2500,true);
  compare(sample.base,2400);compare(sample.position,2500);
  compare(Math.max(sample.position,Timeline.positionAt(sample.base,500,550,true)),2500);
  compare(Timeline.positionAt(sample.base,500,700,true),2600);
  compare(Timeline.reconcileClock(400,2600,false).position,400);
 }
 function test_clock_pause_stall_seek(){compare(Timeline.positionAt(2000,100,350,true),2250);compare(Timeline.positionAt(2000,100,9000,true),3000);compare(Timeline.positionAt(2000,100,350,false),2000);compare(Timeline.positionAt(500,400,450,true),550);compare(Timeline.positionAt(500,400,300,true),500);}
}
