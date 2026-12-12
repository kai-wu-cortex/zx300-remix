// SPDX-License-Identifier: AGPL-3.0-only
// Folia bd027692, via cortex/foila f52c821. Retain GlowTiming and TiltTiming
// motion math but run once per surface, independent of glyph and song length.
function clamp(v,a,b){return Math.max(a,Math.min(b,v));}
function mix(a,b,t){return a+(b-a)*t;}
function bezier(p,x1,y1,x2,y2){if(p<=0)return 0;if(p>=1)return 1;var lo=0,hi=1,t=.5;for(var i=0;i<18;i++){t=(lo+hi)/2;var x=3*(1-t)*(1-t)*t*x1+3*(1-t)*t*t*x2+t*t*t;if(x<p)lo=t;else hi=t;}return 3*(1-t)*(1-t)*t*y1+3*(1-t)*t*t*y2+t*t*t;}
function ease(p){return bezier(p,.42,0,.58,1);}
function out(p){return bezier(p,0,0,.58,1);}
function spring(t){if(t<=0)return 0;var s=t/1000;return 1-Math.exp(-10*s)*(Math.cos(10*s)+Math.sin(10*s));}
function breath(now,intensity,multiplier){var duration=intensity==='calm'?8500:intensity==='chaotic'?5800:7000,distance=(intensity==='calm'?10:intensity==='chaotic'?18:14)*multiplier,t=((now%duration)+duration)%duration/duration*4,index=Math.floor(t),progress=ease(t-index),ys=[0,-distance,0,distance*.45,0],scales=[1,1+.01*multiplier,1,1-.005*multiplier,1];return {y:mix(ys[index],ys[index+1],progress),scale:mix(scales[index],scales[index+1],progress)};}
function pulse(now, at, end) {
    var duration = Math.min(Math.max(Math.max(end - at, 50), 200), 900);
    var elapsed = now - at;
    if (elapsed < 0) return 0;
    if (elapsed <= duration) return Math.sin(elapsed / duration * Math.PI);
    var after = elapsed - duration;
    if (after >= duration * 1.2) return 0.25;
    return 0.25 * after / (duration * 1.2);
}

function seededRandom(seedSeconds, offset) {
    var x = Math.sin(seedSeconds * 1000 + offset) * 10000;
    return x - Math.floor(x);
}

function lineCount(charCount, seedMilliseconds, probability) {
    var normalized = Math.log(charCount + 4) / Math.log(24);
    var jitter = seededRandom(seedMilliseconds / 1000, 1) * 0.6 + 0.7;
    var score = normalized * jitter * probability;
    return score < 0.45 ? 1 : score < 1.05 ? 2 : score < 1.7 ? 3 : 4;
}


// One line window. Geometry changes on a new line or mode, not on each tick.
// Coordinates are centers on Sony's 480x800 portrait surface.
function row(mode, offset, index, at, length) {
    var d=offset, n=Math.abs(d), focus=d===0, side=index%2===0?-1:1;
    var r={x:240,y:366+d*112,w:408,angle:0,alpha:focus?1:n===1?.38:.17,
           size:focus?40:28,align:0,bold:focus,show:n<=1,dx:0,dy:20};
    switch(mode){
    case "still":
        r.size=focus?40:30;r.alpha=focus?1:.30;r.dy=0;break;
    case "classic":
        r.show=focus;r.size=52;r.y=300;r.dy=36;break;
    case "partita":
        r.show=n<=2;r.w=352;r.x=240+side*26;r.y=374+d*99;
        r.size=focus?40:26;r.align=side;r.dx=side*36;r.dy=6;break;
    case "tilt":
        r.w=360;r.angle=side*(6+seededRandom(at/1000,2)*6);
        r.x=240+side*16;r.y=354+d*142;r.dx=-side*46;
        r.size=focus?(lineCount(length,at,.75)>2?36:46):24;break;
    case "cadenza":
        r.show=focus;r.w=360;r.size=51;r.x=240+34*(seededRandom(at/1000,4)-.5);
        r.y=348+90*(seededRandom(at/1000,7)-.5);r.dy=44;break;
    case "fume":
        r.show=n<=3;r.w=372;r.align=-1;r.x=236;r.y=379+d*64+(d<0?-22:d>0?22:0);
        r.size=focus?34:22;r.alpha=focus?1:1-n*.23;r.dy=48;break;
    case "claddagh":
        r.show=focus;r.w=354;r.size=41;r.angle=-17;r.dy=0;break;
    case "monet":
        r.show=n<=2;r.align=-1;r.w=362;r.x=246;
        r.size=focus?38:25;r.y=374+d*96;r.dx=14;r.dy=36;break;
    case "pendolo":
        r.show=n<=2;r.x=202+19*d*d;r.w=focus?314:248;r.angle=d*13;
        r.y=374+90*d;r.size=focus?36:22;r.dx=10;r.dy=34;break;
    case "cappella":
        r.show=n<=2;r.w=286;r.x=240+side*53;r.align=side;r.size=focus?32:22;
        r.alpha=focus?1:n===1?.65:.34;r.y=379+d*99;r.dx=side*28;r.dy=25;break;
    case "sonnet":
        r.show=n<=1;r.w=354;r.align=side;r.x=240+side*24;r.angle=side*3;
        r.size=focus?48:23;r.dy=0;r.dx=side*78;break;
    case "tempera":
        r.show=focus;r.w=386;r.angle=side*6;r.size=54;r.dx=side*64;r.dy=-16;break;
    case "lumiere":
        r.show=n<=1;r.y=394+d*112;r.size=focus?40:22;r.dy=42;break;
    case "hanabi":
        r.show=focus;r.w=394;r.y=422;r.angle=side*4;r.size=50;r.dy=66;break;
    case "machi":
        r.show=focus||d===1;r.y=482+100*d;r.size=focus?38:23;r.dy=16;break;
    case "nebbia":
        r.show=n<=1;r.y=354+d*103;r.w=384;r.size=focus?38:25;r.dy=12;break;
    case "metaphor":
        r.show=focus;r.w=352;r.size=52;r.angle=side*2;r.dy=0;r.dx=side*24;break;
    case "diorama":
        r.show=n<=2;r.y=380+d*99;r.w=360;r.size=focus?42:n===1?25:18;
        r.x=240+36*d;r.angle=d*5;r.dx=-42;r.dy=24;break;
    }
    return r;
}

// Bound the ring to short, unambiguous CJK lines. Complex clusters and long
// lines stay intact in one Qt Text run so shaping is never split.
function ringText(text){
    return /^[\u3400-\u9fff]{2,12}$/.test(text)?text.split(""):[];
}
function style(mode) {
    // top, bottom, highlight, ink
    switch(mode){
    case "classic": return ["#211d35","#35263d","#ffd9ae","#fff5e4"];
    case "partita": return ["#111f34","#142c38","#9eefe4","#efffff"];
    case "tilt": return ["#26182d","#44212f","#ffa6bf","#ffeff2"];
    case "cadenza": return ["#151632","#282045","#d2baff","#fff8ff"];
    case "fume": return ["#262523","#151619","#d8c3ac","#f7eddf"];
    case "claddagh": return ["#0e1428","#1b1c31","#a8d7fc","#f2faff"];
    case "monet": return ["#253f45","#362840","#93e4d0","#ffffff"];
    case "pendolo": return ["#201c24","#13141d","#efc383","#fff1d6"];
    case "cappella": return ["#192335","#162029","#89e3c1","#f4fffd"];
    case "sonnet": return ["#161521","#241734","#ff769a","#fffaff"];
    case "tempera": return ["#622942","#301930","#ffbb83","#fff4dc"];
    case "lumiere": return ["#0c1828","#1b2d45","#ffe7b4","#fffbee"];
    case "hanabi": return ["#161639","#22142e","#f899bd","#fff1fa"];
    case "machi": return ["#162040","#442e4b","#ffbc89","#fff3de"];
    case "nebbia": return ["#142230","#2a4148","#a3d3d7","#f0ffff"];
    case "metaphor": return ["#141418","#202026","#e4d7bc","#fafafa"];
    case "diorama": return ["#0e1928","#182844","#92bfff","#ecf6ff"];
    case "cloudyClassic": return ["#231d38","#101220","#ffcea1","#fff6ea"];
    case "cloudyPartita": return ["#11282e","#0b1521","#81ebd4","#f1fffc"];
    case "cloudyTilt": return ["#321e31","#171223","#ffa6bd","#fff6fc"];
    default: return ["#25232d","#1a1921","#ccc8d5","#ffffff"];
    }
}

// Paint at half display resolution only on mode/scene changes. Every scene is
// deterministic, so seeking backwards reproduces the same sky or composition.
function paint(c,mode,seed,accent) {
    c.reset();
    c.clearRect(0,0,240,340);
    c.lineWidth=.65;c.strokeStyle=accent;c.fillStyle=accent;
    var i,j,x,y,k,a,b;
    function line(x,y,u,v){
        c.beginPath();c.moveTo(x,y);c.lineTo(u,v);c.stroke();
    }
    function circle(x,y,r,solid){
        c.beginPath();c.arc(x,y,r,0,2*Math.PI);
        if(solid)c.fill();else c.stroke();
    }
    function rand(i){return seededRandom(seed+1,i);}
    function light(x,y,r,color,opacity){
        var gradient=c.createRadialGradient(x,y,0,x,y,r);
        gradient.addColorStop(0,color);gradient.addColorStop(1,"transparent");
        c.globalAlpha=opacity;c.fillStyle=gradient;c.fillRect(x-r,y-r,r*2,r*2);c.fillStyle=accent;
    }
    c.globalAlpha=.18;
    switch(mode){
    case "cloudyClassic":
    case "cloudyPartita":
    case "cloudyTilt":
        light(56,101,124,accent,.15);
        light(204,198,112,mode==="cloudyPartita"?"#577dff":"#aa73ff",.19);
        break;
    case "classic":
        light(116,110,108,"#efac78",.28);
        light(208,214,110,"#9575ee",.18);break;
    case "partita":
        for(i=0;i<4;i++){x=20+66*i;line(x,49,x,246);}
        break;
    case "tilt":
        for(i=-1;i<5;i++){x=54*i;c.globalAlpha=i===2?.09:.04;
            c.beginPath();c.moveTo(x,28);c.lineTo(x+20,28);c.lineTo(x+82,268);c.lineTo(x+62,268);c.fill();}
        break;
    case "cadenza":
        light(119,135,116,"#ae95ed",.25);
        for(i=0;i<6;i++){c.globalAlpha=.22-i*.03;circle(120,136,24+i*16,false);}
        break;
    case "fume":
        c.globalAlpha=.45;line(17,40,17,258);line(17,259,223,259);
        for(i=0;i<8;i++)line(16,42+i*30,20,42+i*30);
        break;
    case "claddagh":
        c.save();c.translate(120,146);c.rotate(-.6);c.scale(1,.26);
        c.lineWidth=1.2;circle(0,0,106,false);circle(0,0,97,false);c.restore();
        line(12,219,228,73);break;
    case "monet":
        light(55,79,120,"#67d7ae",.39);light(213,206,116,"#ea8f9f",.34);
        light(173,55,97,"#969df4",.24);break;
    case "pendolo":
        c.globalAlpha=.32;
        for(i=0;i<3;i++)circle(166,138,98+i*5,false);
        for(i=0;i<60;i++){
            a=i*Math.PI/30;x=Math.cos(a);y=Math.sin(a);k=i%5===0?90:95;
            line(166+x*k,138+y*k,166+x*102,138+y*102);
        }
        circle(158,240,20,false);circle(158,240,15,false);
        for(i=0;i<12;i++){a=i*Math.PI/6;line(158+17*Math.cos(a),240+17*Math.sin(a),158+22*Math.cos(a),240+22*Math.sin(a));}
        break;
    case "cappella":
        for(i=0;i<22;i++){c.globalAlpha=.02+rand(i+39)*.05;circle(rand(i)*240,28+rand(i+70)*220,4+rand(i+120)*13,true);}
        break;
    case "sonnet":
        for(i=0;i<28;i++){
            y=40+rand(i)*210;x=i%2?0:208;
            c.globalAlpha=.10+rand(i+31)*.15;c.fillStyle=i%2?accent:"#78efff";
            c.fillRect(x,y,6+rand(i+71)*31,1+rand(i+92)*4);
        }
        c.globalAlpha=.28;line(22,44,157,44);line(83,247,218,247);break;
    case "tempera":
        for(i=0;i<14;i++){
            c.globalAlpha=.12+(i%3)*.09;c.fillStyle=["#ffab48","#970c53","#6c49b7","#eb4932"][i%4];
            circle(240*rand(i),48+rand(i+42)*201,20+rand(i+17)*48,true);
        }
        c.globalAlpha=.55;c.strokeStyle="#ffc680";line(10,210,225,76);break;
    case "lumiere":
        light(70,39,97,accent,.35);
        for(i=0;i<7;i++){c.globalAlpha=.03+.04*rand(i);c.beginPath();c.moveTo(69,30);c.lineTo(10+i*39,260);c.lineTo(24+i*39,260);c.fill();}
        for(i=0;i<55;i++){c.globalAlpha=.22+.56*rand(i+59);circle(rand(i)*232,30+rand(i+90)*212,rand(i+98)*1.1,true);}
        c.globalAlpha=.45;
        for(i=0;i<14;i++)line(i*18,229-23*rand(i),i*18+18,229-23*rand(i+1));
        break;
    case "hanabi":
        for(j=0;j<3;j++){
            x=40+74*j+rand(j)*16;y=50+rand(10+j)*62;
            c.strokeStyle=["#fac794",accent,"#91c6ff"][j];
            for(i=0;i<28;i++){
                a=i*Math.PI/14;k=18+rand(i+j)*22;
                c.globalAlpha=.38+.50*rand(i+74);
                line(x+Math.cos(a)*k*.47,y+Math.sin(a)*k*.47,x+Math.cos(a)*k,y+Math.sin(a)*k+5);
            }
        }
        break;
    case "machi":
        light(155,125,92,"#ff9851",.32);
        c.globalAlpha=.9;circle(173,66,11,true);
        for(i=0;i<14;i++){
            x=i*19-8;y=83+rand(i)*58;
            c.fillStyle=i%2?"#121628":"#1b1f35";c.fillRect(x,y,20,164-y);
            c.fillStyle=i%3?accent:"#8cc9ec";
            for(j=0;j<6;j++)if(rand(i*10+j)>.44)c.fillRect(x+3+(j%2)*7,y+5+Math.floor(j/2)*9,4,3);
        }
        c.globalAlpha=.65;c.strokeStyle="#0b1426";line(31,51,31,171);line(19,62,44,62);
        c.beginPath();c.moveTo(-6,53);c.quadraticCurveTo(116,124,250,52);c.stroke();
        c.globalAlpha=.18;c.strokeStyle=accent;
        for(i=0;i<29;i++){x=rand(i)*240;y=167+rand(i+89)*82;line(x,y,x+rand(i+63)*15,y);}
        break;
    case "nebbia":
        light(183,202,90,"#deaa85",.29);
        for(i=0;i<88;i++){
            x=240*rand(i);y=28+rand(i+109)*224;k=rand(i+200);
            c.globalAlpha=.1+k*.22;circle(x,y,.45+k*1.25,false);
            if(k>.62)line(x,y-2,x+1,y-k*20);
        }
        break;
    case "metaphor":
        c.save();c.translate(120,143);c.rotate(Math.PI/4);
        for(i=0;i<18;i++){k=40+i*2.2;c.globalAlpha=.22-i*.009;c.strokeRect(-k,-k,k*2,k*2);}
        c.restore();circle(120,143,79,false);break;
    case "diorama":
        for(i=0;i<6;i++){
            k=Math.pow(.7,i);c.globalAlpha=.30-i*.036;
            c.strokeRect(120-110*k,144-112*k,220*k,224*k);
        }
        for(i=0;i<4;i++)line(i%2?230:10,i>1?256:32,120,144);
        for(i=0;i<45;i++){c.globalAlpha=rand(i+100)*.7;circle(rand(i)*240,36+rand(i+53)*208,.76,true);}
        break;
    }
    c.globalAlpha=1;
}
