import QtQuick 2.3
import "../../../resources/sony-cloud" as Cloud
Cloud.NativeCloud {
 visible:true
 function poll(){}
 function request(method,route,body,callback){}
 function art(id){return id?Qt.resolvedUrl("studio-cover.jpg"):""}
 property var demoSongs:[{id:"1",name:"森间",artist:"林间回声",duration:248000},{id:"2",name:"夜航",artist:"林间回声",duration:276000},{id:"3",name:"远山",artist:"旅人",duration:232000},{id:"4",name:"回声",artist:"旅人",duration:204000},{id:"5",name:"漫步",artist:"周末乐队",duration:184000},{id:"6",name:"月海",artist:"周末乐队",duration:241000}]
 sessionData:({active:true,network:"connected",player:{running:true,volume:31,elapsed:84000,song:demoSongs[0]},queue:demoSongs,cache:{percent:100,phase:"complete",target:"current"}})
 account:"音乐旅人";rows:demoSongs;listing:"cached";cachedCount:18;cachedBytes:73400320
 lyrics:[{at:0,text:"在安静的风里"},{at:60000,text:"听见时间的声音"},{at:80000,text:"让旋律留在此刻"},{at:100000,text:"穿过树影与远山"}];activeLine:2
 onPageChanged:{pageTitle=({home:"音乐",player:"正在播放",list:"已缓存音乐",library:"我的音乐",settings:"设置",lyrics:"歌词",search:"搜索","cache-settings":"播放缓存",connection:"蓝牙联网",login:"登录网易云"})[page]||page;tab=page==="settings"?3:page==="library"?2:page==="search"?1:0;history=page==="player"||page==="list"||page==="lyrics"?[{page:"home",title:"音乐"}]:[];}
}
