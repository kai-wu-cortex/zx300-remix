import QtQuick 2.3
import "../../../resources/sony-cloud" as Cloud
Cloud.NativeCloud {
 visible:true;flowVertical:true
 function poll(){}
 function request(method,route,body,callback){}
 function art(id){return id?Qt.resolvedUrl(id==="1"?"reference-player-art.jpg":id==="2"?"reference-lyrics-art.jpg":"reference-flow-art.jpg"):""}
 property var demoSongs:[{id:"1",name:"1% Low Battery Girl",artist:"Sān-Z & HOYO-MiX",duration:207000},{id:"2",name:"时代曲 (Remastered 2026)",artist:"陈奕迅",duration:248000},{id:"3",name:"Zeus’s Law",artist:"Ludwig Göransson",duration:232000},{id:"4",name:"我不难过",artist:"孙燕姿",duration:204000},{id:"2",name:"Versailles",artist:"Carly Rae Jepsen",duration:184000},{id:"1",name:"Love Depressed",artist:"Carly Rae Jepsen",duration:241000}]
 sessionData:({active:true,network:"connected",player:{running:true,volume:31,elapsed:0,song:demoSongs[0]},queue:demoSongs,cache:{percent:100,phase:"complete",target:"current"}})
 account:"音乐旅人";rows:demoSongs;listing:"cached";cachedCount:18;cachedBytes:73400320
 lyrics:[{at:0,text:"城市渐渐沉睡"},{at:60000,text:"趕於舞曲奏盡前離座"},{at:80000,text:"当灯光渐暗"}];activeLine:1
 Timer {id:flowPreview;interval:60;onTriggered:flowIndex=2}
 onPageChanged:{if(page==="flow")flowPreview.restart();pageTitle=({home:"音乐",player:"正在播放",list:"已缓存音乐",flow:"封面浏览",library:"我的音乐",settings:"设置",lyrics:"歌词",search:"搜索","cache-settings":"播放缓存",connection:"蓝牙联网",login:"登录网易云"})[page]||page;tab=page==="settings"?3:page==="library"?2:page==="search"?1:0;history=page==="player"||page==="list"||page==="lyrics"||page==="flow"?[{page:"home",title:"音乐"}]:[];if(page==="lyrics")sessionData={active:true,network:"connected",player:{running:true,volume:31,elapsed:84000,song:demoSongs[1]},queue:demoSongs,cache:{percent:100,phase:"complete",target:"current"}};}
}
