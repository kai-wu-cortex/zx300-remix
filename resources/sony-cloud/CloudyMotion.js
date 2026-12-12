// SPDX-License-Identifier: AGPL-3.0-only
// Adapted from nya-owo/cloudy v1.4.2. See third_party/cloudy/NOTICE.md.
// Only the focused line is arranged. All time values use playback milliseconds.
function random(seed,k){
    var v=Math.sin(seed+k)*10000;
    return v-Math.floor(v);
}
function ease(t){
    t=1-Math.min(1,Math.max(0,t));
    return 1-t*t;
}
function swell(t,d){
    d=Math.max(200,Math.min(900,d));
    return t<=0?0:t<=d?Math.sin(t*Math.PI/d):.25*Math.min(1,(t-d)/(1.2*d));
}

// SpreadWords for plain LRC. Keep whitespace and punctuation for reconstruction.
// The estimates live only in the view, never in the shared lyric data.
function spread(text,at,end){
    var parts=text.match(/[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]\s*|[^\s\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+\s*|\s+/g)||[];
    var total=text.replace(/\s/g,"").length,words=[],used=0;
    if(!total)return [];
    var step=(end-at)*.85/total;
    for(var i=0;i<parts.length;i++){
        var start=at+step*used;
        used+=parts[i].trim().length;
        words.push({text:parts[i],at:start,end:at+step*used});
    }
    return words;
}

// Return exclusive break positions, keeping contractions and punctuation intact.
function units(words){
    var breaks=[],first=0,mark=/[\s!-/:-@[-\x60{-~\u2000-\u206f\u3000-\u303f，！：；？（）]/;
    for(var i=0;i<words.length;i++){
        var s=words[i].text,last=s.slice(-1);
        if(first===i&&breaks.length&&!s.split(mark).join("")){
            breaks[breaks.length-1]=first=i+1;
        }else if(i+1===words.length||(mark.test(last)&&"'’-".indexOf(last)<0)){
            var length=i+1-first,n=length<=6?1:Math.ceil(length/4);
            for(var k=1;k<=n;k++)breaks.push(first+Math.floor(length*k/n));
            first=i+1;
        }
    }
    return breaks;
}
function split(words,ends,n){
    var before=[0],cuts=[],start=0,i;
    for(i=0;i<words.length;i++)before.push(before[i]+words[i].text.trim().length);
    var total=before[words.length];
    for(var k=1;k<n;k++){
        var best=Infinity,pick=start;
        for(i=start;i<=ends.length-1-(n-k);i++){
            var gap=Math.abs(before[ends[i]]-total*k/n);
            if(/[，。！？、；：,.:;!?]$/.test(words[ends[i]-1].text.trim()))gap-=total*.15;
            if(gap<best){best=gap;pick=i;}
        }
        cuts.push(ends[pick]);start=pick+1;
    }
    cuts.push(words.length);
    return cuts;
}
function stairs(ends,seed){
    var count=Math.min(3,ends.length),rows=[],u=0,k=0;
    for(var i=0;i<count;i++){
        var left=ends.length-u,avg=left/(count-i);
        var n=i===count-1?left:Math.round(avg*(.5+random(seed,++k)));
        u+=Math.max(1,Math.min(n,left-(count-i-1)));
        var side=i%2===0?-1:1;
        rows.push({to:ends[u-1],side:side,offset:side*(20+80*random(seed,++k)),
                   size:36*(.8+.9*random(seed,++k))});
    }
    return rows;
}
function phrases(words,ends,chars,seed,measure,tilt){
    var score=Math.log(chars+4)/Math.log(24)*(.7+.6*random(seed,1))*.75;
    var n=tilt?(score<.45?1:score<1.05?2:score<1.7?3:4):1;
    for(;;n++){
        var cuts=split(words,ends,Math.min(n,ends.length)),candidates=[],rows=[],start=0,wide=false;
        for(var i=0;i<cuts.length;i++)if(tilt&&random(seed,100+i)<.35)candidates.push(i);
        var lean=candidates[Math.floor(random(seed,200)*candidates.length)];
        for(i=0;i<cuts.length;i++){
            var len=0,w=0;
            for(var j=start;j<cuts[i];j++){
                len+=words[j].text.trim().length;
                w+=measure(words[j].text)+(tilt?4:9);
            }
            var tail=tilt&&i>0&&i===cuts.length-1&&len<=2&&len*2<=rows[i-1].length;
            rows.push({to:cuts[i],length:len,lean:i===lean,size:tilt?(tail?51:42):47});
            if(w>374)wide=true;
            start=cuts[i];
        }
        if(!wide||n>=4||n>=ends.length)return rows;
    }
}

// Use measured advances at 40 px, then fit each group to the portrait viewport.
// Never split surrogate pairs, complex scripts or long lines across delegates.
function arrange(mode,line,end,advance){
    var plan={words:[],guides:[]};
    if(!line||!line.text||line.text.length>64||
       /[\u0300-\u036f\u0590-\u109f\u200c-\u200f\ud800-\udfff\ufe00-\ufe0f]/.test(line.text))return plan;
    var words=line.words||spread(line.text,line.at,end);
    if(!words.length||words.length>28)return plan;
    var widths={};
    function measure(s){
        var key="$"+s;
        if(widths[key]===undefined)widths[key]=advance(s);
        return widths[key];
    }
    var tilt=mode==="cloudyTilt",partita=mode==="cloudyPartita";
    var seed=line.at/1000,ends=units(words);
    var rows=partita?stairs(ends,seed):phrases(words,ends,line.text.trim().length,seed,measure,tilt);
    if(partita){
        // A seeded step can put most of a mixed-script line in one row.
        // Rebalance at phrase boundaries before reducing the font below 18px.
        var k=0;
        for(var r=0;r<rows.length;r++){
            var natural=0;
            for(;k<rows[r].to;k++)natural+=measure(words[k].text)+6;
            if(natural*18>338*40){
                var cuts=split(words,ends,rows.length);
                for(var c=0;c<cuts.length;c++)rows[c].to=cuts[c];
                break;
            }
        }
    }
    var from=0;
    for(var i=0;i<rows.length;i++){
        var row=rows[i],start=words[from].at,finish=words[row.to-1],width=0,items=[];
        for(var j=from;j<row.to;j++){
            var word=words[j],str=word.text;
            var pieces=tilt&&/^[a-zA-Z0-9]+ *$/.test(str)&&line.text.length<=28?
                       str.trim().split(""):[str];
            if(pieces.length>1)pieces[pieces.length-1]+=str.slice(str.trim().length);
            var duration=(word.end-word.at)/pieces.length;
            for(var p=0;p<pieces.length;p++){
                var ws=partita?start/1000+(j-from)*7.13:line.at+j;
                var w=measure(pieces[p]),pad=tilt?(row.lean?6:3):partita?6:10;
                items.push({text:pieces[p],at:word.at+duration*p,end:word.at+duration*(p+1),
                            x:width+(w+pad)/2,seed:ws,part:start,lean:!!row.lean,
                            order:items.length,side:row.side||0});
                width+=w+pad;
            }
        }
        var size=Math.min(row.size,40*(partita?338:376)/Math.max(1,width));
        if(size<18)return {words:[],guides:[]};
        var span=width*size/40,limit=(376-span)/2;
        var dx=partita?row.side*Math.min(limit,Math.abs(row.offset)):tilt?0:(line.at%3-1)*limit;
        var y=363+(i-(rows.length-1)/2)*(partita?116:tilt?82:90);
        if(!partita&&!tilt)y+=[-48,0,46][line.at*2%3];
        var left=240+dx-span/2;
        if(partita)plan.guides.push({x:left-12,y:y+size*.83,w:span+24,side:row.side,
                                     at:start,end:Math.max(finish.at+150,finish.end)});
        for(j=0;j<items.length;j++){
            var token=items[j],s=token.seed;
            token.size=Math.round(size);
            token.x=left+token.x*size/40+(tilt?0:(random(s,1)-.5)*(partita?4:8));
            token.y=y+(tilt?(row.lean?(j%2?1:-1)*size/6:0):(random(s,2)-.5)*(partita?11:29));
            token.angle=tilt?0:(random(s,3)-.5)*(partita?6:10);
            token.drift=(random(s,partita?8:5)-.5)*(partita?14:9);
            token.scale=tilt||partita?1:1+random(s,4)*.13;
            plan.words.push(token);
        }
        from=row.to;
    }
    return plan;
}
function latest(words,position){
    for(var i=words.length-1;i>=0;i--){
        if(position>=words[i].at)return position-words[i].at<600?words[i]:null;
    }
    return null;
}
