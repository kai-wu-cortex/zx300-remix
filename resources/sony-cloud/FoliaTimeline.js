// SPDX-License-Identifier: MIT
// Shared with the original scrolling page. Keep a single set of line objects.
function parseLrc(input) {
    var raw=String(input||"").slice(0,65536), rows=raw.split("\n"), result=[];
    var offset=/\[offset:([+-]?\d+)\]/i.exec(raw);
    var delta=offset&&isFinite(Number(offset[1]))?Number(offset[1]):0;
    for(var i=0;i<rows.length&&result.length<2000;i++){
        var words=rows[i].replace(/\[[^\]]*\]/g,"").trim();
        if(!words)continue;
        var re=/\[(\d+):(\d+(?:\.\d+)?)\]/g, m;
        while(result.length<2000&&(m=re.exec(rows[i]))!==null){
            var at=Math.round(Number(m[1])*60000+Number(m[2])*1000+delta);
            if(isFinite(at)&&Number(m[2])<60&&at<=86400000)
                result.push({at:Math.max(0,at),text:words});
        }
    }
    result.sort(function(a,b){return a.at-b.at;});
    return result;
}

function currentIndex(lines,elapsed) {
    var left=0,right=lines.length;
    while(left<right){
        var mid=(left+right)>>>1;
        if(lines[mid].at<=elapsed)left=mid+1;
        else right=mid;
    }
    return left-1;
}

function trackLines(text,translation,yrc,wordTranslation) {
    var lines=parseLrc(text);
    // Preserve the scrolling page's text and timing. Only attach word cues
    // to identical lines, never to a nearby timestamp or a different version.
    if(yrc){
        var timed=parseYrc(yrc).lines;
        if(!lines.length)lines=timed;
        else for(var i=0;i<timed.length;i++){
            var cue=timed[i],j=currentIndex(lines,cue.at);
            if(j>=0&&lines[j].at===cue.at&&lines[j].text===cue.text){
                lines[j].words=cue.words;
                lines[j].end=cue.end;
            }
        }
    }
    if(!translation&&!wordTranslation)return lines;
    return withTranslations(lines,parseLrc(wordTranslation),parseLrc(translation));
}

// Native YRC timestamps are milliseconds. Never fabricate per-word timing.
function parseYrc(input) {
    if (typeof input !== "string" || input.length > 256000)
        return {lines:[], error:"invalid_size"};
    var records=input.split(/\r?\n/), lines=[], total=0;
    for (var i=0;i<records.length;i++) {
        var raw=records[i], head=/^\[(\d+),(\d+)\]/.exec(raw);
        if (!head) continue;
        var at=Number(head[1]), duration=Number(head[2]), end=at+duration;
        if (!isFinite(end)||at>86400000||duration<=0||end>86400000) continue;
        var body=raw.slice(head[0].length), re=/\((\d+),(\d+),(\d+)\)/g, marks=[], m;
        while((m=re.exec(body))!==null && marks.length<=512)
            marks.push({index:m.index, next:re.lastIndex, at:Number(m[1]), duration:Number(m[2])});
        if (!marks.length||marks.length>512||marks[0].index!==0) continue;
        var words=[], text="", valid=true, previous=at;
        for(var k=0;k<marks.length;k++) {
            var mark=marks[k], word=body.slice(mark.next,k+1<marks.length?marks[k+1].index:body.length);
            var finish=mark.at+mark.duration;
            if (!word||mark.at<previous||mark.at<at||finish>end||!isFinite(finish)) {valid=false;break;}
            words.push({at:mark.at,end:finish,text:word});text+=word;previous=mark.at;
        }
        if (!valid) continue;
        total+=words.length;
        if(total>10000||lines.length>=2000)return {lines:[],error:"too_many_words"};
        lines.push({at:at,end:end,text:text,translation:"",words:words,timing:"word"});
    }
    lines.sort(function(a,b){return a.at-b.at;});
    return {lines:lines,error:""};
}
function wordState(word,elapsed) {
    if(elapsed<word.at)return "waiting";
    return elapsed<word.end?"active":"passed";
}

// Word-synchronised translations (ytlrc) take precedence at the same exact
// timestamp. Never attach a neighbouring line merely because it is close.
function withTranslations(lines, translations, fallback) {
    function index(input) {
        var map={};
        for(var i=0;i<input.length;i++) {
            var entry=input[i],key=String(entry.at);
            if(!map[key])map[key]=[];
            if(entry.text&&map[key].indexOf(entry.text)<0)map[key].push(entry.text);
        }
        return map;
    }
    var preferred=index(translations||[]),secondary=index(fallback||[]),out=[];
    for(var i=0;i<lines.length;i++) {
        var line=lines[i],copy={},key=String(line.at);
        for(var property in line)if(line.hasOwnProperty(property))copy[property]=line[property];
        copy.translation=(preferred[key]||secondary[key]||[]).join("\n");out.push(copy);
    }
    return out;
}
// Hold a displayed position while interpolation catches up with a delayed
// sample. Keep the raw sample as the anchor so timing error cannot accumulate.
function reconcileClock(elapsed, displayed, continuous) {
    var base = Math.max(0, Number(elapsed) || 0);
    return {base:base, position:continuous ? Math.max(base, displayed) : base};
}

// Smooth between 500ms status samples, but never run away on a stalled source.
function positionAt(base,receivedAt,now,running) {
    if(!isFinite(base)||base<0)return 0;
    if(!running)return base;
    return base+Math.max(0,Math.min(1000,now-receivedAt));
}
