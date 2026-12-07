// SPDX-License-Identifier: MIT
// Keep Sony's transition state machine, with GUI-side property interpolation.
import QtQuick 2.3
Item {
    id: bridge
    objectName: "ZX300SonyPageMotion"
    visible: false
    property var grid: null
    property var gesture: null
    property var nativeX: null
    property var nativeY: null
    property var proxyX: null
    property var proxyY: null
    property bool installed: false
    property int transitions: 0
    property bool changingTiming: false
    property int previousXDuration: 0
    property int previousYDuration: 0
    function settleDuration(distance) {
        return Math.round(Math.max(80,Math.min(280,90+0.35*Math.abs(distance))));
    }
    function prepareTiming(original) {
        if(!installed || changingTiming || original.running)return;
        changingTiming=true;
        original.duration=settleDuration(original.to-original.from);
        changingTiming=false;
    }
    function start(axis, original) {
        var animation=axis===0?moveX:moveY;
        animation.stop();
        animation.from=original.from;animation.to=original.to;
        animation.duration=original.duration;
        animation.start();transitions++;
    }
    NumberAnimation {id:moveX;target:bridge.grid;property:"x";easing.type:Easing.OutCubic}
    NumberAnimation {id:moveY;target:bridge.grid;property:"y";easing.type:Easing.OutCubic}
    Connections {target:bridge.nativeX;onDurationChanged:bridge.prepareTiming(bridge.nativeX);onRunningChanged:{if(bridge.nativeX.running)bridge.start(0,bridge.nativeX);else moveX.stop();}}
    Connections {target:bridge.nativeY;onDurationChanged:bridge.prepareTiming(bridge.nativeY);onRunningChanged:{if(bridge.nativeY.running)bridge.start(1,bridge.nativeY);else moveY.stop();}}
    Connections {target:bridge.gesture;onFinishedAnimation:{moveX.stop();moveY.stop();}}
    function install(root, touch, target) {
        if(installed || !root || !touch || !target)return false;
        var resources=touch.parent.resources,ax=null,ay=null;
        for(var i=0;i<resources.length;i++) {
            var a=resources[i],type=String(a);
            if(a.target!==target)continue;
            if(type.indexOf("QQuickXAnimator(")===0)ax=a;
            if(type.indexOf("QQuickYAnimator(")===0)ay=a;
        }
        if(!ax||!ay||ax.running||ay.running)return false;
        grid=target;gesture=touch;
        proxyX=Qt.createQmlObject('import QtQuick 2.3;Item{objectName:"ZX300AnimatorProxyX";y:-2000;width:1;height:1}',root);
        proxyY=Qt.createQmlObject('import QtQuick 2.3;Item{objectName:"ZX300AnimatorProxyY";x:-2000;width:1;height:1}',root);
        ax.target=proxyX;ay.target=proxyY;
        previousXDuration=ax.duration;previousYDuration=ay.duration;
        nativeX=ax;nativeY=ay;installed=true;
        prepareTiming(ax);prepareTiming(ay);
        return true;
    }
    function uninstall() {
        installed=false;
        if(nativeX && nativeX.running)nativeX.stop();
        if(nativeY && nativeY.running)nativeY.stop();
        moveX.stop();moveY.stop();
        if(nativeX){nativeX.target=grid;nativeX.duration=previousXDuration;}
        if(nativeY){nativeY.target=grid;nativeY.duration=previousYDuration;}
        nativeX=null;nativeY=null;
        if(proxyX)proxyX.destroy();if(proxyY)proxyY.destroy();
        proxyX=null;proxyY=null;
    }
    Component.onDestruction: uninstall()
}
