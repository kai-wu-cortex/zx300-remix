// SPDX-License-Identifier: MIT
// New UI, backed by existing Sony page signals and properties. No copied assets.
import QtQuick 2.3

Item {
    id: shell
    objectName: "ZX300SonyClassic"
    property var rootItem
    property var swipe
    property int route: -1
    property int attempts: 0
    property bool routing: route >= 0
    property var page: null
    property var rows: []
    property string title: "Sony 设置"
    property bool nativeOnly: false
    width: 480; height: 800; z: 100
    visible: !nativeOnly && !routing && page !== null && supported(page.objectName) && !dialogOpen()

    function pages() { return swipe.children[0].children[0].children }
    function find(name) {
        var c = pages();
        for (var i=0; i<c.length; i++) if (c[i].item && c[i].item.objectName === name) return c[i].item;
        return null;
    }
    function dialogOpen() {
        var d = rootItem.children[6];
        return d && d.children.length && d.children[0].children[2].item !== null;
    }
    function nav() {
        var result = null;
        function visit(o, depth) {
            if (!o || !o.visible || depth > 5 || o === shell) return;
            if (String(o).indexOf("NavigationBar_") >= 0) { result=o; return; }
            if (o.children) for (var i=0; i<o.children.length; i++) visit(o.children[i], depth+1);
        }
        visit(rootItem, 0); return result;
    }
    function supported(n) {
        return ["SettingTop", "SoundEnhancementSetting", "DeviceSetting", "PlaySetting", "DAC", "BtReceiver"].indexOf(n)>=0;
    }
    function row(t, action, state, cap, args) {
        return {text:t, action:action, state:state||"", cap:cap||"", args:args||[]};
    }
    function refresh() {
        var c=pages(), p=null;
        for(var i=0;i<c.length;i++) if(c[i].item && c[i].item.visible) { p=c[i].item; break; }
        if(p===page) return;
        page=p; menu.currentIndex=0;
        if(!p) return;
        var n=p.objectName;
        if(n==="SettingTop") {
            title="Sony 设置";
            rows=[row("播放设置","goToPlaySetting"),row("耳机 / DSD 输出","goToOutputSetting"),row("播放器设置","goToDeviceSetting"),
                  row("直接源","sourceDirectOnOffToggled","isSourceDirectOn","hasFeatureSourceDirect"),row("声音设置","goToSoundEnhancementSetting"),
                  row("保存的声音设置","goToUserPresetSetting","","hasFeatureUserPreset"),row("高品质音效指南","goToHighQualitySoundGuide","","hasFeatureHighQualitySoundGuide"),
                  row("连接蓝牙音频设备","goToBluetoothSetting"),row("蓝牙发送品质","goToAudioConnectSetting"),
                  row("蓝牙接收品质","clickedBtReceiverPlayingQualitySetting","","has_feature_bt_receiver"),row("接收器配对设备","clickedBtReceiverRegisteredManagement","","has_feature_bt_receiver"),
                  row("蓝牙遥控器","goToBleRemote","","hasFeatureBLERemote"),row("NFC","nfcOnOffToggled","isNfcOn"),row("蓝牙信息","goToBTInformation"),
                  row("USB DAC 充电","goToDacSetting","","hasFeatureDacModel"),row("本机信息","goToDeviceInfo"),row("证书","goToRegulationInfo","","hasFeatureRegulationInfo")];
        } else if(n==="SoundEnhancementSetting") {
            title="Sony 音效";
            rows=[row("均衡器与音调控制","goToEqAndToneControl"),row("DSEE HX","goToDseeHx","dsee_hx_enabled"),
                  row("DC 相位线性器","goToPhaseLinearizer","dc_phase_enabled","has_feature_dc_phase"),
                  row("动态音量均衡器","goToDynamicNormalizer","dynamic_normalizer_enabled"),
                  row("黑胶唱片处理器","selectVinylProcessor","is_vinyl_processor_on","has_feature_vinyl_processor")];
        } else if(n==="DeviceSetting") {
            title="播放器设置";
            rows=[row("提示音","operationSoundOnOffToggled","isOperationSoundOn","is_available_operation_sound"),
                  row("HOLD 时禁用触摸","disableScreenTouchDuringHoldOnOffToggled","isDisableScreenTouchDuringHold","is_available_hw_hold_sw"),
                  row("屏幕关闭定时器","goToScreenOffTimerSetting","screenOffTimer"),row("SD 卡","sd","sdCardStateInfo","hasSDCard"),
                  row("USB 连接","goToUsbSetting"),row("自动关闭电源","goToAutoShutdownSetting","autoShutdown","is_available_auto_shutdown"),
                  row("电池保养","batteryCareOnOffToggled","isBatteryCareOn","is_available_battery_care_setting"),
                  row("时钟","goToDateSettingTop"),row("语言","goToLanguageSetting","selectedLanguageName","isAvailableLanguageSelection"),
                  row("文本输入","imeSettingClicked","selectedIMEName","isAvailableIME"),row("初始化与格式化","goToInitializeSettingTop")];
        } else if(n==="PlaySetting") {
            title="播放设置";
            rows=[row("随机播放","shuffleOnOffToggled","isShuffle"),row("重复：关闭","changeRepeatMode","","",[0]),
                  row("重复：全部","changeRepeatMode","","",[2]),row("重复：单曲","changeRepeatMode","","",[1]),
                  row("播放范围：全部","changePlaybackRange","","",[0]),row("播放范围：选定范围","changePlaybackRange","","",[1]),
                  row("显示专辑演出者","changeArtistDisplayMode","","",[0]),row("显示歌曲演出者","changeArtistDisplayMode","","",[1]),
                  row("显示歌词时保持亮屏","displayOnShowingLyricsOnOffToggled","isDisplayOnShowingLyrics"),row("睡眠定时器及更多设置","native")];
        } else if(n==="DAC") {
            title="USB DAC 接收";
            rows=[row("连接状态","","isDacConnect"),row("音频格式","","streamingInfo"),row("音量","","volume"),
                  row("音量 −","downButtonClicked"),row("音量 ＋","upButtonClicked"),row("关闭 USB DAC","musicLibraryTopiconClicked")];
        } else if(n==="BtReceiver") {
            title="蓝牙接收";
            rows=[row("状态","","main_message"),row("设备","","connected_device_name"),row("编码","","connection_codec_name"),
                  row("连接操作","clickedMainButton","main_button_title"),row("退出蓝牙接收","clickedBackButton")];
        } else rows=[];
    }
    function invoke(r) {
        if(!page || !page.visible || dialogOpen()) return;
        if(r.action==="native") { nativeOnly=true; return; }
        if(!allowed(r)) return;
        if(r.action==="sd") {
            if(page.sd_card_slot_num===1) page.selectSdCardMountOrUnmount();
            else if(page.sd_card_slot_num>=2) page.gotoSdMountUmountSetting();
            return;
        }
        if(!r.action || typeof page[r.action]!=="function") return;
        if(r.args.length) page[r.action](r.args[0]); else page[r.action]();
    }
    function allowed(r) {
        if(!page || (r.cap && !page[r.cap])) return false;
        var a=r.action, n=page.objectName;
        if(n==="DeviceSetting" && ["sd","goToUsbSetting","goToDateSettingTop","goToLanguageSetting","imeSettingClicked","goToInitializeSettingTop"].indexOf(a)>=0)
            return page.isNotSettingForDac && page.is_not_setting_for_bt_receiver;
        if(n==="SettingTop") {
            if(a==="sourceDirectOnOffToggled") return !page.is_usb_audio_connect;
            if(a==="goToPlaySetting") return page.isNotSettingForDac && page.is_not_setting_for_bt_receiver;
            if(["goToBluetoothSetting","goToAudioConnectSetting","nfcOnOffToggled"].indexOf(a)>=0)
                return page.isNotSettingForDac && page.is_not_setting_for_bt_receiver;
            if(a==="clickedBtReceiverRegisteredManagement") return page.isNotSettingForDac && page.is_exist_bt_receiver_paired_device;
            if(["clickedBtReceiverPlayingQualitySetting","goToBleRemote","goToBTInformation"].indexOf(a)>=0) return page.isNotSettingForDac;
        }
        if(n==="SoundEnhancementSetting" && page.usb_connect) return false;
        if(n==="BtReceiver" && a==="clickedMainButton") return page.main_button_title.length>0;
        return true;
    }
    function stateText(r) {
        var radios={changeRepeatMode:"repeatMode",changePlaybackRange:"playbackRange",changeArtistDisplayMode:"artistDisplayMode"};
        if(page && radios[r.action]) return page[radios[r.action]]===r.args[0] ? "✓" : "";
        if(!page || !r.state) return r.action ? "›" : "";
        var v=page[r.state];
        if(r.state==="isDacConnect") return v ? "已连接" : "未连接";
        if(typeof v==="boolean") return v ? "开启" : "关闭";
        return v===undefined || v===null || v==="" ? "—" : String(v);
    }
    function routeStep() {
        if(!routing) return;
        if(++attempts>30 || dialogOpen()) { routing=false; return; }
        var lib=find("MusicPlayerTop"), s=find("SettingTop"), sound=find("SoundEnhancementSetting"), n=nav();
        if(n && n.objectName==="volumePopupNavigationBar" && n.properties.BackButton.Enabled) { n.back(); return; }
        if(route===0 || route===2) {
            if(lib && lib.visible) {
                routing=false;
                if(route===0 && lib.isAvailableDACMode) lib.daIconClicked();
                if(route===2 && lib.is_available_bt_receiver) lib.receiverIconClicked();
                return;
            }
        } else {
            if(route>=5 && route<=9 && sound && sound.visible) {
                routing=false;
                var actions=["goToEqAndToneControl","goToDseeHx","goToPhaseLinearizer","goToDynamicNormalizer","selectVinylProcessor"];
                sound[actions[route-5]](); return;
            }
            if(s && s.visible) {
                var actionsByRoute={1:"goToOutputSetting",3:"goToBluetoothSetting",5:"goToSoundEnhancementSetting",6:"goToSoundEnhancementSetting",7:"goToSoundEnhancementSetting",8:"goToSoundEnhancementSetting",9:"goToSoundEnhancementSetting",10:"goToUserPresetSetting",11:"goToHighQualitySoundGuide",12:"goToOutputSetting",13:"goToOutputSetting",14:"goToPlaySetting",15:"goToPlaySetting",16:"goToPlaySetting",17:"goToBluetoothSetting",18:"goToAudioConnectSetting",19:"clickedBtReceiverPlayingQualitySetting",20:"clickedBtReceiverRegisteredManagement",21:"goToBleRemote",23:"goToBTInformation",24:"goToDacSetting",25:"goToDeviceSetting",26:"goToDeviceSetting",27:"goToDeviceSetting",28:"goToDeviceSetting",29:"goToDeviceSetting",30:"goToDeviceSetting",31:"goToDeviceSetting",32:"goToDeviceSetting",33:"goToDeviceSetting",34:"goToDeviceSetting",35:"goToDeviceInfo"};
                if(route<5 || route>9) routing=false;
                var action=actionsByRoute[route]; if(action) s[action](); return;
            }
            if(lib && lib.visible && n && n.properties.OptionButton.Enabled) {
                // ID read from the original library menu, not an address or a guessed controller enum.
                var m=n.optionMenuModel;
                if(m && m.count()>0 && (m.listData(0)==="设置" || m.listData(0)==="Settings") && m.listIndex(0)===0) n.option(0);
                else routing=false;
                return;
            }
        }
        if(!n) { routing=false; return; }
        var msc=find("MSC");
        if(msc && msc.visible && n.properties.BackButton.Enabled) { n.back(); return; }
        if(n.properties.FunctionTopButton.Enabled) n.library(); else routing=false;
    }
    Timer { interval: 200; running: true; repeat: true; onTriggered: { shell.refresh(); shell.routeStep(); } }

    Rectangle { anchors.fill: parent; color: "white" }
    Rectangle {
        width: parent.width; height: 65
        gradient: Gradient { GradientStop { position:0; color:"#fbfbfc" } GradientStop { position:0.5; color:"#dedee0" } GradientStop { position:1; color:"#b6b8bc" } }
        Text { x:20; anchors.verticalCenter: parent.verticalCenter; text:shell.title; font.family:"SSTCJK"; font.pixelSize:28; font.bold:true; color:"#171717" }
        Rectangle { anchors.bottom:parent.bottom; width:parent.width; height:1; color:"#8c9095" }
    }
    ListView {
        id:menu; x:0; y:65; width:480; height:665; clip:true; model:shell.rows
        boundsBehavior: Flickable.StopAtBounds
        delegate: Rectangle {
            property bool available: shell.allowed(modelData)
            width:menu.width; height:available ? 72 : 0; visible:available
            color: mouse.pressed ? "#087ad5" : "white"
            Text { x:20; anchors.verticalCenter:parent.verticalCenter; width:300; elide:Text.ElideRight; text:modelData.text; font.family:"SSTCJK"; font.pixelSize:25; color:mouse.pressed ? "white":"#171717" }
            Text { x:325; width:135; anchors.verticalCenter:parent.verticalCenter; horizontalAlignment:Text.AlignRight; elide:Text.ElideRight; text:shell.stateText(modelData); font.family:"SSTCJK"; font.pixelSize:23; color:mouse.pressed ? "white":"#66717b" }
            Rectangle { x:20; anchors.bottom:parent.bottom; width:440; height:1; color:"#e4e6e8" }
            MouseArea { id:mouse; anchors.fill:parent; onClicked:shell.invoke(modelData) }
        }
    }
    Rectangle {
        y:730; width:480; height:70; color:"#e8eaed"
        Text { x:25; anchors.verticalCenter:parent.verticalCenter; text:"‹ 返回"; font.family:"SSTCJK"; font.pixelSize:25; color:"#172433" }
        MouseArea { width:170; height:parent.height; onClicked:{ var n=shell.nav(); if(n && n.properties.BackButton.Enabled) n.back(); } }
        Text { anchors.right:parent.right; anchors.rightMargin:24; anchors.verticalCenter:parent.verticalCenter; text:"原厂界面"; font.family:"SSTCJK"; font.pixelSize:22; color:"#52616e" }
        MouseArea { x:300; width:180; height:parent.height; onClicked:shell.nativeOnly=true }
    }
}
