import QtQuick 2.3
import QtTest 1.0
import "../resources/sony-cloud" as Sony
Item {
    id: root
    Item {
        id: controls
        property var properties: ({playState:false, playerButtonEnabled:true})
        property int toggles: 0
        property int nexts: 0
        property int prevs: 0
        signal playButtonClicked()
        signal nextButtonClicked()
        signal prevButtonClicked()
        onPlayButtonClicked: toggles++
        onNextButtonClicked: nexts++
        onPrevButtonClicked: prevs++
    }
    Item {
        id: player
        property bool is_activated: true
        property real currently_playing_time: 10000
        property real total_playback_time: 180000
        property int currentry_playtrack_num: 1
        property int total_playtrack_num: 2
        property var entry_id: "track-a"
        property int presses: 0
        property bool switchOnPress:false
        property bool tickOnPress:false
        property int seeks: 0
        property int requestedTime: -1
        signal pressed()
        signal released(int time)
        onPressed: {presses++;if(switchOnPress)entry_id="track-b";if(tickOnPress)currently_playing_time++;}
        onReleased: {seeks++; requestedTime=time;}
    }
    Item {
        id: effectPage
        objectName: "DseeHx"
        property var dsee_hx: true
        property var is_source_direct: false
        property var usb_connect: false
        property var is_clear_audio_plus: false
        property var is_activated: true
        property int changes: 0
        signal dseeHxChange(bool on)
        onDseeHxChange: changes++
    }
    // Stock SoundSettingBase derives from ScreenBase without is_activated.
    Item {
        id: stockEffectPage
        objectName: "DseeHx"
        property bool dsee_hx: true
        property bool is_source_direct: false
        property bool usb_connect: false
        property bool is_clear_audio_plus: false
    }
    Component {id: factory; Sony.SonyPlaybackSession {}}
    TestCase {
        name: "SonyPlaybackSession"
        when: windowShown
        property var bridge
        function init() {
            controls.properties={playState:false,playerButtonEnabled:true};
            controls.toggles=controls.nexts=controls.prevs=0;
            player.is_activated=true;player.currently_playing_time=10000;
            player.currentry_playtrack_num=1;player.entry_id="track-a";
            player.total_playback_time=180000;player.total_playtrack_num=2;
            player.presses=player.seeks=0;player.requestedTime=-1;player.switchOnPress=false;player.tickOnPress=false;
            effectPage.visible=true;effectPage.enabled=true;effectPage.opacity=1;
            effectPage.is_activated=true;effectPage.dsee_hx=true;effectPage.is_source_direct=false;
            effectPage.usb_connect=false;effectPage.is_clear_audio_plus=false;effectPage.changes=0;
            bridge=factory.createObject(root);
            bridge.controls=controls;bridge.playerPage=player;
            bridge.commandTimeout=1500;
        }
        function cleanup() {bridge.destroy();wait(5);}
        function arm() {verify(bridge.acquire("local-session-1",true,true,true));}
        function request(id,command,position) {
            var r={protocol:1,session:"local-session-1",id:id,command:command};
            if(position!==undefined)r.position_ms=position;
            return bridge.request(r);
        }
        function playing(value) {controls.properties={playState:value,playerButtonEnabled:true};}
        function test_requires_ownership_and_live_state() {
            compare(request(1,"play").error,"session_not_acquired");
            verify(!bridge.acquire("local-session-1",false,true,true));
            verify(!bridge.acquire("local-session-1",true,false,true));
            verify(!bridge.acquire("local-session-1",true,true,false));
            player.is_activated=false;
            verify(!bridge.acquire("local-session-1",true,true,true));
            compare(controls.toggles,0);
        }
        function test_async_ack_and_duplicate() {
            arm();compare(request(1,"play").result,"pending");
            compare(controls.toggles,1);compare(bridge.snapshot().playing,false);
            compare(request(1,"play").result,"pending");compare(controls.toggles,1);
            compare(request(1,"pause").error,"request_id_reused");
            compare(request(2,"next").error,"command_pending");
            playing(true);tryCompare(bridge,"phase","ready");
            compare(request(1,"play").result,"observed");compare(controls.toggles,1);
            compare(request(2,"pause").result,"pending");
            playing(false);tryCompare(bridge,"phase","ready");
            compare(controls.toggles,2);
        }
        function test_idempotent_pause_and_stale_requests() {
            arm();compare(request(2,"pause").result,"observed");compare(controls.toggles,0);
            compare(request(1,"play").error,"stale_request");
            compare(bridge.request({protocol:1,session:"old-session",id:3,command:"play"}).error,"session_mismatch");
        }
        function test_next_waits_for_original_track_change() {
            arm();request(1,"next");compare(controls.nexts,1);
            player.currently_playing_time=11000;compare(bridge.phase,"pending");
            player.entry_id="track-b";player.currentry_playtrack_num=2;
            bridge.observe();compare(bridge.phase,"pending");
            tryCompare(bridge,"phase","ready");compare(bridge.lastResult.result,"observed");
        }
        function test_next_rejects_mixed_entry_and_old_metadata() {
            arm();request(1,"next");
            player.entry_id="track-b";
            wait(185);compare(bridge.phase,"pending");
            player.currentry_playtrack_num=2;
            player.total_playback_time=0;
            wait(185);compare(bridge.phase,"pending");
            player.total_playback_time=240000;
            bridge.observe();compare(bridge.phase,"pending");
            tryCompare(bridge,"phase","ready");
            compare(bridge.lastResult.state.duration_ms,240000);
            compare(bridge.lastResult.state.track,2);compare(controls.nexts,1);
        }
        function test_previous_requires_two_matching_snapshots() {
            player.entry_id="track-b";player.currentry_playtrack_num=2;
            arm();request(1,"previous");player.currentry_playtrack_num=1;
            wait(165);compare(bridge.phase,"pending");
            player.entry_id="track-a";compare(bridge.phase,"pending");
            player.entry_id=null;wait(165);compare(bridge.phase,"pending");
            player.entry_id="track-a";bridge.observe();compare(bridge.phase,"pending");
            tryCompare(bridge,"phase","ready");compare(bridge.lastResult.state.entry,"track-a");
            compare(controls.prevs,1);
        }
        function test_next_mixed_frame_times_out_without_retry() {
            bridge.commandTimeout=220;arm();request(1,"next");player.entry_id="track-b";
            tryCompare(bridge,"phase","uncertain",1000);
            compare(bridge.lastResult.error,"sony_confirmation_timeout");
            player.currentry_playtrack_num=2;wait(165);
            compare(bridge.phase,"uncertain");compare(controls.nexts,1);
        }
        function test_stable_change_window_and_duration_rollover() {
            var p={command:"next",before:bridge.snapshot()};
            player.entry_id="track-b";player.currentry_playtrack_num=2;
            var b=bridge.snapshot();
            verify(!bridge.stableChange(p,b,0));verify(!bridge.stableChange(p,b,99));
            verify(bridge.stableChange(p,b,100));verify(bridge.stableChange(p,b,1000));
            verify(!bridge.stableChange(p,b,1001));
            player.total_playback_time=210000;b=bridge.snapshot();
            verify(!bridge.stableChange(p,b,1101));verify(!bridge.stableChange(p,b,1100));
            verify(!bridge.stableChange(p,b,1199));verify(bridge.stableChange(p,b,1200));
        }
        function test_unknown_identity_prevents_dispatch_and_revoke_cancels_resample() {
            arm();player.entry_id=null;
            compare(request(1,"next").error,"sony_track_unavailable");compare(controls.nexts,0);
            player.entry_id="track-a";request(1,"next");
            player.entry_id="track-b";player.currentry_playtrack_num=2;
            bridge.revoke();wait(170);
            compare(bridge.phase,"uncertain");compare(bridge.lastResult.error,"ownership_changed");
            compare(controls.nexts,1);
        }
        function test_switch_unavailable_or_disabled_does_not_confirm() {
            arm();request(1,"next");player.is_activated=false;
            player.entry_id="track-b";player.currentry_playtrack_num=2;
            wait(165);compare(bridge.phase,"pending");
            controls.properties={playState:false,playerButtonEnabled:false};player.is_activated=true;
            wait(165);compare(bridge.phase,"pending");
            playing(false);compare(bridge.phase,"pending");
            tryCompare(bridge,"phase","ready");
        }
        function test_previous_can_restart_current_track() {
            arm();request(1,"previous");compare(controls.prevs,1);
            player.currently_playing_time=0;
            tryCompare(bridge,"phase","ready");
        }
        function test_seek_milliseconds_and_bounds() {
            arm();compare(request(1,"seek",180000).error,"invalid_position");
            compare(request(1,"seek",-1).error,"invalid_position");
            compare(request(1,"seek",4.5).error,"invalid_position");
            compare(request(1,"seek",NaN).error,"invalid_position");
            compare(request(1,"seek",90000).result,"pending");
            compare(player.presses,1);compare(player.seeks,1);compare(player.requestedTime,90000);
            player.currently_playing_time=90050;tryCompare(bridge,"phase","ready");
        }
        function test_timeout_never_retries_or_falls_back() {
            bridge.commandTimeout=80;arm();request(1,"play");tryCompare(bridge,"phase","uncertain",1000);
            compare(bridge.lastResult.error,"sony_confirmation_timeout");
            compare(request(2,"play").error,"session_uncertain");
            playing(true);wait(30);compare(bridge.phase,"uncertain");
            verify(!bridge.acquire("new-session",true,true,true));
            compare(controls.toggles,1);
        }
        function test_hidden_owner_does_not_expire() {
            arm();playing(true);bridge.visible=false;wait(160);
            compare(bridge.phase,"ready");compare(bridge.snapshot().playing,true);
            compare(controls.toggles,0);
        }
        function test_release_requires_pause_confirmation_not_pcm_claim() {
            arm();playing(true);compare(request(1,"release").result,"pending");
            compare(bridge.phase,"pending");playing(false);tryCompare(bridge,"phase","released");
            compare(bridge.lastResult.pcm_released,false);
            compare(request(2,"play").error,"session_not_acquired");
        }
        function test_rebinding_or_revocation_during_command_is_uncertain() {
            arm();request(1,"play");bridge.revoke();
            compare(bridge.phase,"uncertain");compare(controls.toggles,1);
        }
        function test_destroyed_page_does_not_toggle_another_owner() {
            arm();request(1,"play");bridge.playerPage=null;
            tryCompare(bridge,"phase","uncertain");
            compare(request(2,"pause").error,"session_uncertain");compare(controls.toggles,1);
        }
        function test_selection_change_cannot_ack_pause(){
            arm();playing(true);compare(request(1,"pause").result,"pending");
            player.entry_id="other";playing(false);
            compare(bridge.lastResult.error,"sony_selection_changed");compare(bridge.phase,"uncertain");
        }
        function test_seek_press_cannot_release_on_replacement(){
            arm();player.switchOnPress=true;
            compare(request(1,"seek",90000).error,"track_changed_during_seek");
            compare(player.presses,1);compare(player.seeks,0);
        }
        function test_tick_during_press_still_pairs_seek(){
            arm();player.tickOnPress=true;
            compare(request(1,"seek",10500).result,"pending");
            compare(player.presses,1);compare(player.seeks,1);compare(player.requestedTime,10500);
        }
        function test_track_change_during_seek_is_not_success() {
            arm();request(1,"seek",90000);player.entry_id="track-b";
            tryCompare(bridge,"phase","uncertain");
            compare(bridge.lastResult.error,"track_changed_during_seek");
        }
        function test_effect_snapshot_is_read_only_and_reports_bypass() {
            compare(bridge.effectSnapshot(stockEffectPage).status,"enabled");
            var s=bridge.effectSnapshot(effectPage);
            verify(s.available);compare(s.status,"enabled");compare(s.dsee_hx,true);
            effectPage.is_source_direct=true;
            compare(bridge.effectSnapshot(effectPage).status,"direct");
            effectPage.usb_connect=true;
            compare(bridge.effectSnapshot(effectPage).status,"usb");
            effectPage.is_source_direct=false;effectPage.usb_connect=false;
            effectPage.is_clear_audio_plus=true;
            compare(bridge.effectSnapshot(effectPage).status,"clear_audio_plus");
            effectPage.is_clear_audio_plus=false;effectPage.dsee_hx=false;
            compare(bridge.effectSnapshot(effectPage).status,"disabled");
            compare(s.dsee_hx,true);compare(effectPage.changes,0);compare(controls.toggles,0);
            compare(bridge.phase,"unbound");
        }
        function test_effect_snapshot_rejects_stale_or_invalid_pages() {
            compare(bridge.effectSnapshot(null).status,"unavailable");
            compare(bridge.effectSnapshot(player).status,"unreliable");
            compare(bridge.effectSnapshot({objectName:"DseeHx",visible:true,opacity:1,enabled:true,
                is_activated:true,dsee_hx:true,is_source_direct:false,is_clear_audio_plus:false,usb_connect:false}).status,"unreliable");
            effectPage.visible=false;compare(bridge.effectSnapshot(effectPage).status,"unreliable");
            effectPage.visible=true;effectPage.is_activated=false;
            compare(bridge.effectSnapshot(effectPage).status,"unreliable");
            effectPage.is_activated=true;effectPage.opacity=0.5;
            compare(bridge.effectSnapshot(effectPage).status,"unreliable");
            effectPage.opacity=1;
            var keys=["dsee_hx","is_source_direct","is_clear_audio_plus","usb_connect"];
            for(var i=0;i<keys.length;i++) {
                var k=keys[i],v=effectPage[k];effectPage[k]=1;
                compare(bridge.effectSnapshot(effectPage).status,"missing");
                effectPage[k]=undefined;compare(bridge.effectSnapshot(effectPage).available,false);
                effectPage[k]=v;
            }
            compare(effectPage.changes,0);
        }
        function test_request_cannot_acquire_or_inject_a_state() {
            compare(bridge.request({protocol:1,session:"local-session-1",id:1,command:"play",
                admitted:true,localPcmReleased:true,sonyServicesRunning:true}).error,"session_not_acquired");
            arm();compare(request(1,"OnNotifyPlayState").error,"unsupported_command");
            compare(bridge.request({protocol:2,session:"local-session-1",id:1,command:"play"}).error,"protocol_mismatch");
            compare(controls.toggles,0);
        }
    }
}
