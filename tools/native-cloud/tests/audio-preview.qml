import QtQuick 2.3
import "../../../resources/sony-cloud" as Cloud
Cloud.NativeCloud {
 visible:true;page:"audio-output";pageTitle:"音频输出"
 property string previewMode:"pan-bluetooth"
 function poll(){}
 function request(method,path,data,done){}
 sessionData:({active:true,busy:false,network:"connected",audioOutput:previewMode,panAudioAvailable:true,panAudioStatus:"ready",player:{volume:24},queue:[]})
}
