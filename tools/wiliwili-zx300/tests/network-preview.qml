import QtQuick 2.3
import "../../../resources/astrapod" as Port
Rectangle {
 id:screen;width:480;height:800;color:"black"
 Item {id:home;width:480;height:800;property var function_icon_info:({dac_icon_normal:""})}
 QtObject {id:cloud;property bool visible:false;property bool opening:false}
 Port.SonyWiliEntry {id:entry;rootItem:screen;homeItem:home;nativeApp:cloud;networkOpen:true;networkText:"尚未联网，请先连接手机的蓝牙网络共享";phone:"AA:BB:CC:DD:EE:FF";phones:[{name:"Redmi 9",address:"AA:BB:CC:DD:EE:FF"}]}
}
