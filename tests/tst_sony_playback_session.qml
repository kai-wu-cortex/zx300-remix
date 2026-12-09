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
        property int seeks: 0
        property int requestedTime: -1
        signal pressed()
        signal released(int time)
        onPressed: presses++
        onReleased: {seeks++; requestedTime=time;}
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
            player.presses=player.seeks=0;player.requestedTime=-1;
            bridge=factory.createObject(root);
            bridge.controls=controls;bridge.playerPage=player;
            bridge.commandTimeout=80;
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
            tryCompare(bridge,"phase","ready");compare(bridge.lastResult.result,"observed");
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
            arm();request(1,"play");tryCompare(bridge,"phase","uncertain",1000);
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
        function test_track_change_during_seek_is_not_success() {
            arm();request(1,"seek",90000);player.entry_id="track-b";
            tryCompare(bridge,"phase","uncertain");
            compare(bridge.lastResult.error,"track_changed_during_seek");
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
