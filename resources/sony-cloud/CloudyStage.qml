// SPDX-License-Identifier: AGPL-3.0-only
// Adapted from nya-owo/cloudy v1.4.2. See third_party/cloudy/NOTICE.md.
import QtQuick 2.3
import "CloudyMotion.js" as CloudyMotion
Item {
 id:sky
 objectName:"CloudyStage"
 property var timeline:null
 readonly property string styleKey:timeline.mode
 readonly property bool tilt:styleKey==="cloudyTilt"
 readonly property var line:timeline.current
 readonly property var following:timeline.lines[timeline.focusIndex+1]||null
 readonly property real endAt:line?(line.end||Math.min(line.at+6000,following?following.at:line.at+6000)):0
 readonly property real now:timeline.position
 readonly property bool intro:timeline.cursor<0
 readonly property bool quiet:!!line&&(intro||(!!following&&following.at-endAt>4000&&now>endAt+1000))
 readonly property string nextText:intro?timeline.currentText:following?following.text:""
 readonly property real rest:quiet?(intro?now/Math.max(1,line.at):(now-endAt)/(following.at-endAt)):0
 property var plan:({words:[],guides:[]})
 readonly property var burst:quiet?null:CloudyMotion.latest(plan.words,now)
 // This binding has no clock dependency. Measurement runs once per layout,
 // including late lyric arrivals and same-time song changes.
 readonly property var inputs:[styleKey,line,endAt,timeline.face]
 property bool ready:false
 onInputsChanged:if(ready)rebuild()
 Component.onCompleted:{ready=true;rebuild();}
 function rebuild(){
  ruler.font.bold=!tilt;
  plan=CloudyMotion.arrange(styleKey,line,endAt,function(s){
   ruler.text=s;return ruler.implicitWidth;
  });
 }
 Text {
  id:ruler;visible:false;font.pixelSize:40;font.family:sky.timeline.face;textFormat:Text.PlainText
 }
 Item {
  visible:!sky.quiet
  Repeater {
   model:sky.plan.guides
   delegate:Rectangle {
    readonly property real age:sky.now-modelData.at+80
    readonly property real fraction:CloudyMotion.ease(age/400)
    width:modelData.w*fraction;height:1
    x:modelData.x+(modelData.side>0?modelData.w-width:0);y:modelData.y
    color:sky.timeline.ink[2];opacity:fraction*(sky.now>modelData.end?.29:.84)
    Rectangle {
     x:modelData.side<0?6:parent.width-6;y:7-height;width:1;height:30*parent.fraction;color:parent.color
    }
   }
  }
  Repeater {
   model:sky.plan.words
   delegate:Text {
    id:unit
    objectName:"CloudyWord"+index
    readonly property var cue:modelData
    readonly property real elapsed:sky.now-cue.at
    readonly property real after:Math.max(0,sky.now-Math.max(cue.end,cue.at+150))
    readonly property real sincePart:sky.now-cue.part+(sky.tilt?250:80)
    readonly property real reveal:sky.tilt?CloudyMotion.ease((sincePart-cue.order*(cue.lean?50:40))/500):
                                             Math.max(0,Math.min(1,(elapsed+80)/100))
    readonly property real arrival:sky.tilt?CloudyMotion.ease(sincePart/560):sky.timeline.springAt(elapsed+80)
    readonly property real settle:CloudyMotion.ease(after/500)
    text:cue.text;textFormat:Text.PlainText;font.family:sky.timeline.face
    font.pixelSize:cue.size;font.bold:!sky.tilt;font.italic:cue.lean
    x:cue.x-width/2+(sky.tilt?0:Math.sin(cue.y)*67*(1-arrival)+cue.side*40*(1-sky.timeline.springAt(sincePart)))
    y:cue.y-height/2+(sky.tilt?22*(1-arrival):Math.cos(cue.x)*38*(1-arrival))
    scale:sky.tilt?1+(cue.lean?.18:.15)*CloudyMotion.swell(elapsed,cue.end-cue.at):
          .5+(cue.scale*(1.21-.21*settle)-.5)*arrival
    rotation:sky.tilt?0:cue.angle+20*(1-arrival)+cue.drift*Math.min(1,after/5000)
    opacity:reveal*(sky.tilt?.58+.42*CloudyMotion.ease((elapsed+150)/210):1-.37*settle)
    color:cue.lean||(!sky.tilt&&elapsed>=0&&after===0)?sky.timeline.ink[2]:sky.timeline.ink[3]
   }
  }
  Text {
   objectName:"CloudyFallback";visible:!sky.plan.words.length
   text:visible?sky.timeline.currentText:"";textFormat:Text.PlainText
   x:38;y:185;width:404;height:345;wrapMode:Text.Wrap
   horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
   font.family:sky.timeline.face;font.pixelSize:40;fontSizeMode:Text.Fit;minimumPixelSize:16
   color:sky.timeline.ink[3];clip:true
  }
 }
 // A single reusable burst follows the latest word. No textures per word.
 Item {
  id:flare
  visible:!!sky.burst
  readonly property real t:sky.burst?(sky.now-sky.burst.at)/600:1
  readonly property real seed:sky.burst?sky.burst.at/1000:0
  readonly property bool last:!!sky.burst&&sky.burst===sky.plan.words[sky.plan.words.length-1]
  readonly property real reach:sky.burst?sky.burst.size*(last?1.32:.85):0
  x:sky.burst?sky.burst.x:0;y:sky.burst?sky.burst.y:0
  opacity:.9*(1-t)*(1-t)
  Repeater {
   model:12
   delegate:Rectangle {
    visible:flare.last||index%4!==0
    readonly property real angle:(index+.7*CloudyMotion.random(flare.seed,index))*Math.PI/6
    readonly property real velocity:.55+.45*CloudyMotion.random(flare.seed,index+50)
    readonly property real distance:flare.reach*(.52+velocity*(1-Math.pow(1-flare.t,3)))
    x:Math.cos(angle)*distance-width/2;y:Math.sin(angle)*distance-height/2
    width:flare.reach*.28*(1-flare.t);height:2;rotation:angle*180/Math.PI
    color:flare.t<.17?"white":sky.timeline.ink[2]
   }
  }
 }
 Row {
  visible:sky.quiet;x:(480-width)/2;y:357;spacing:18
  Repeater {
   model:3
   delegate:Rectangle {
    width:15;height:15;radius:8;color:sky.timeline.ink[2]
    opacity:.22+.72*Math.max(0,Math.min(1,sky.rest*3-index))
    scale:sky.quiet?1+.12*Math.sin(sky.now/420):1
   }
  }
 }
 Text {
  x:32;y:576;width:416;height:54;color:sky.timeline.ink[3];opacity:.51
  text:sky.nextText;textFormat:Text.PlainText;elide:Text.ElideRight
  horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
  font.family:sky.timeline.face;font.pixelSize:21
 }
}
