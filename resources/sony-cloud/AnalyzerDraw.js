// SPDX-License-Identifier: MIT
// All chart dimensions are in the ZX300's 480 x 800 logical portrait space.
var white="#f4f3ee",orange="#ff732b",red="#ff3933";
var glyphs={
 "0":"0e11131519110e","1":"040c140404041f","2":"0e11010204081f","3":"1e01010e01011e",
 "4":"02060a121f0202","5":"1f10101e01011e","6":"0e10101e11110e","7":"1f010204080808",
 "8":"0e11110e11110e","9":"0e11110f01010e","-":"0000001f000000","+":"0004041f040400",
 ".":"00000000000c0c","%":"19190204081313","#":"0a0a1f0a1f0a0a","m":"00001a15151515",
 "A":"0e11111f111111","B":"1e11111e11111e","C":"0f10101010100f","D":"1e11111111111e",
 "E":"1f10101e10101f","F":"1f10101e101010","G":"0f10101711110f"
};
function dot(c,x,y,r){c.moveTo(x+r,y);c.arc(x,y,r,0,Math.PI*2);}
function line(c,x,y,a,b){c.moveTo(x,y);c.lineTo(a,b);}
function number(c,s,w,h){
 c.reset();c.clearRect(0,0,w,h);
 var n=0,i,x=1;
 for(i=0;i<s.length;i++)n+=s[i]==="."?3:6;
 var pitch=Math.min(6.95,w/n,(h-2)/7);
 c.fillStyle=s==="--"?"#696969":white;c.beginPath();
 for(i=0;i<s.length;i++){
  var pattern=glyphs[s[i]]||glyphs["-"];
  for(var row=0;row<7;row++){
   var mask=parseInt(pattern.substr(2*row,2),16);
   for(var col=0;col<5;col++)if(mask&(16>>col))
    dot(c,x+(col+.46-(s[i]==="."?1:0))*pitch,h/2+(row-3)*pitch,.41*pitch);
  }
  x+=pitch*(s[i]==="."?3:6);
 }
 c.fill();
}
function energy(db){return typeof db!=="number"?0:Math.min(1,Math.max(0,(db+76)/76));}
function mask(c,mono){
 c.reset();c.fillStyle="#060606";c.fillRect(0,0,436,196);
 c.globalCompositeOperation="destination-out";
 c.fillStyle="#fff";c.beginPath();
 if(mono){
  for(var b=0;b<12;b++)for(var r=0;r<30;r++)c.rect(b*436/12+2,190-r*6.45,436/12-4,4);
 }else{
  for(var i=0;i<64;i++)for(var j=0;j<15;j++){
   dot(c,(i+.5)*436/64,94-j*6.4,2.4);
   dot(c,(i+.5)*436/64,102+j*6.4,2.4);
  }
 }
 c.fill();c.globalCompositeOperation="source-over";
}
// Two copies of the same ring let a clipped viewport scroll without
// Canvas pixel readback (unreliable on older Qt software renderers).
var shades=[null];
function history(c,frames,first,end,offset,latest,width){
 for(var row=first;row<end;row++){
  var y=(offset+row)%80;
  c.clearRect(0,y,width,1);c.clearRect(0,y+80,width,1);
  var data=latest>=row?frames[(latest-row)%80]:null;
  if(!data||!data.count)continue;
  // Keep the loudest bin when shrinking. Merge runs and reuse colours to
  // avoid creating two draw calls and a new string for every source bin.
  var prev=0,start=0;
  for(var x=0;x<=width;x++){
   var level=0;
   if(x<width){
    var j=Math.floor(x*data.count/width);
    level=data.bins[j];
    var next=Math.floor((x+1)*data.count/width);
    while(++j<next)if(data.bins[j]>level)level=data.bins[j];
   }
   if(level===prev)continue;
   if(prev){
    if(!shades[prev])shades[prev]=prev===255?red:"rgb("+prev+","+prev+","+prev+")";
    c.fillStyle=shades[prev];
    c.fillRect(start,y,x-start,1);c.fillRect(start,y+80,x-start,1);
   }
   prev=level;start=x;
  }
 }
}
function dial(c){
 c.reset();c.clearRect(0,0,350,350);
 c.translate(175,175);c.strokeStyle="#474748";c.lineWidth=.8;
 for(var n=1;n<=4;n++){c.beginPath();c.arc(0,0,168*n/4,0,2*Math.PI);c.stroke();}
 c.beginPath();
 for(var i=0;i<8;i++) {line(c,0,0,0,-168);c.rotate(Math.PI/4);}
 c.stroke();c.strokeStyle="#bcbcb9";c.beginPath();
 for(i=0;i<120;i++){line(c,0,-168,0,i%5===0?-157:-163);c.rotate(Math.PI/60);}
 c.stroke();
}
function scope(c,traces,size){
 c.reset();c.clearRect(0,0,size,size);c.scale(size/350,size/350);
 c.translate(175,175);c.strokeStyle=white;c.lineWidth=.86;
 for(var j=0;j<traces.length;j++){
  var p=traces[j];if(!p||!p.length)continue;
  c.globalAlpha=.09+.54*Math.pow((j+1)/traces.length,3);
  c.beginPath();c.moveTo(p[0]*1.4,-p[1]*1.4);
  for(var i=2;i<p.length;i+=2)c.lineTo(p[i]*1.4,-p[i+1]*1.4);
  c.stroke();
 }
}
function levels(c,data){
 c.reset();c.clearRect(0,0,400,65);
 for(var j=0;j<2;j++){
  var value=j?data.rdb:data.ldb;
  var top=typeof value==="number"?Math.min(46,Math.max(0,Math.round((value+60)*40/60))):0;
  for(var i=0;i<46;i++){
   c.fillStyle=i>=top?"#292929":i===top-1?red:white;
   c.fillRect(i*8.7,5+j*26,7,6);c.fillRect(i*8.7,13+j*26,7,6);
  }
 }
 c.beginPath();c.strokeStyle="#777";for(i=0;i<=10;i++)line(c,i*34.7,50,i*34.7,54);c.stroke();
}
function meter(c,v){
 c.reset();c.clearRect(0,0,264,32);
 c.strokeStyle="#ddd";c.beginPath();line(c,2,14,262,14);
 for(var i=0;i<=20;i++)line(c,2+13*i,14,2+13*i,i%5===0?26:20);
 c.stroke();if(typeof v==="number"){c.fillStyle=orange;c.fillRect(131+130*v,2,2.5,26);}
}
function signal(c,history){
 c.reset();c.clearRect(0,0,436,103);
 c.fillStyle="#505052";
 for(var y=6;y<95;y+=22)for(var x=0;x<436;x+=8)c.fillRect(x,y,4,1);
 var max=1,i;for(i=0;i<history.length;i++)max=Math.max(max,history[i]||0);
 c.fillStyle=white;
 for(i=0;i<history.length;i++){
  var h=history[i]/max*68;
  if(h>0)c.fillRect(432-(history.length-1-i)*5,99-h,3,h);
 }
}
function jacks(c){
 c.reset();c.clearRect(0,0,72,282);
 c.lineWidth=1.45;c.strokeStyle=white;c.beginPath();line(c,6,36,6,245);
 for(var i=0;i<4;i++)line(c,6,36+70*i,25,36+70*i);
 c.stroke();c.fillStyle=orange;c.beginPath();
 for(i=0;i<4;i++)dot(c,6,36+70*i,4);c.fill();
 c.beginPath();c.moveTo(25,17);c.lineTo(49,17);c.lineTo(61,29);c.lineTo(61,55);c.lineTo(25,55);c.closePath();
 line(c,49,17,49,29);line(c,49,29,61,29);
 for(i=0;i<6;i++){var b=[3,7,11,4,8,3][i];line(c,33+i*4,39-b,33+i*4,39+b);}
 c.rect(27,91,30,30);
 for(i=0;i<4;i++){
  line(c,33+i*6,85,33+i*6,91);line(c,33+i*6,121,33+i*6,127);
  line(c,21,97+i*6,27,97+i*6);line(c,57,97+i*6,63,97+i*6);
 }
 c.rect(23,157,38,38);c.moveTo(27,176);c.bezierCurveTo(39,145,45,207,57,176);
 c.rect(20,239,22,14);c.rect(42,242,22,8);
 line(c,51,242,51,250);line(c,58,242,58,250);line(c,64,242,69,246);line(c,69,246,64,250);
 c.stroke();
}
