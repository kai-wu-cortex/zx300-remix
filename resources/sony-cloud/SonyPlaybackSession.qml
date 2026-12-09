// SPDX-License-Identifier: MIT
// Control an EXISTING Sony session through its real, connected QML objects.
// This component does not create/import a queue or certify firmware, routing,
// PCM ownership, effects, or hardware decoding. The trusted host must verify
// those prerequisites before binding/acquiring. It is not enabled in packaging.
import QtQuick 2.3
Item {
    id: session
    objectName: "ZX300SonyPlaybackSession"
    visible: false
    property var controls: null
    property var playerPage: null
    property int commandTimeout: 5000
    readonly property string phase: internals.phase
    readonly property var lastResult: internals.lastResult
    signal observed(var state)
    signal commandCompleted(var result)
    QtObject {
        id: internals
        property string phase: "unbound"
        property string sessionId: ""
        property bool admitted: false
        property int lastId: 0
        property string fingerprint: ""
        property var pending: null
        property var lastResult: ({})
    }
    function integer(v) {return typeof v==="number" && isFinite(v) && Math.floor(v)===v;}
    function snapshot() {
        var unavailable={available:false,backend:"sony-session",pcm_released:false};
        if(!controls || !playerPage)return unavailable;
        var p=controls.properties;
        if(!p || typeof p.playState!=="boolean" || typeof p.playerButtonEnabled!=="boolean"
           || typeof playerPage.is_activated!=="boolean"
           || typeof playerPage.currently_playing_time!=="number"
           || !isFinite(playerPage.currently_playing_time)
           || typeof playerPage.total_playback_time!=="number"
           || !isFinite(playerPage.total_playback_time)
           || !integer(playerPage.currentry_playtrack_num)
           || !integer(playerPage.total_playtrack_num))return unavailable;
        // Preserve only scalar identities; never stringify an opaque QObject.
        var id=playerPage.entry_id;
        if(typeof id!=="string" && typeof id!=="number")id=null;
        return {available:true,backend:"sony-session",playing:p.playState,
                enabled:p.playerButtonEnabled,active:playerPage.is_activated,
                position_ms:playerPage.currently_playing_time,
                duration_ms:playerPage.total_playback_time,
                track:playerPage.currentry_playtrack_num,
                tracks:playerPage.total_playtrack_num,entry:id,pcm_released:false};
    }
    function acquire(id, localPcmReleased, sonyServicesRunning, routeCompatible) {
        // Host-only admission, never writable through request(). False/unknown
        // prerequisites cannot be converted to true by a client request.
        if(internals.phase!=="unbound" && internals.phase!=="released")return false;
        if(typeof id!=="string" || !/^[a-zA-Z0-9_-]{8,80}$/.test(id) || id===internals.sessionId)return false;
        if(localPcmReleased!==true || sonyServicesRunning!==true || routeCompatible!==true)return false;
        var state=snapshot();
        if(!state.available || !state.active || !state.enabled || state.track<1 || state.tracks<state.track)return false;
        if(typeof controls.playButtonClicked!=="function" || typeof controls.nextButtonClicked!=="function"
           || typeof controls.prevButtonClicked!=="function" || typeof playerPage.pressed!=="function"
           || typeof playerPage.released!=="function")return false;
        internals.sessionId=id;internals.lastId=0;internals.fingerprint="";
        internals.pending=null;internals.lastResult={};internals.admitted=true;internals.phase="ready";
        return true;
    }
    function error(code) {return {protocol:1,result:"error",error:code};}
    function finish(result, code) {
        var p=internals.pending;
        if(!p)return;
        deadline.stop();
        internals.pending=null;
        internals.lastResult={protocol:1,session:internals.sessionId,id:p.id,
            result:result,command:p.command,state:snapshot(),pcm_released:false};
        if(code)internals.lastResult.error=code;
        internals.phase=result==="error"?"uncertain":p.command==="release"?"released":"ready";
        if(internals.phase!=="ready")internals.admitted=false;
        commandCompleted(internals.lastResult);
    }
    function observe() {
        var state=snapshot();observed(state);
        var p=internals.pending;if(!p)return;
        if(!state.available){finish("error","sony_objects_unavailable");return;}
        var changed=state.track!==p.before.track ||
            (state.entry!==null && p.before.entry!==null && state.entry!==p.before.entry);
        var confirmed=false;
        if(p.command==="play")confirmed=state.playing;
        else if(p.command==="pause" || p.command==="release")confirmed=!state.playing;
        else if(p.command==="next")confirmed=changed;
        else if(p.command==="previous")confirmed=changed || state.position_ms+1500<p.before.position_ms;
        else if(p.command==="seek") {
            if(changed){finish("error","track_changed_during_seek");return;}
            confirmed=Math.abs(state.position_ms-p.position)<=1500;
        }
        if(confirmed)finish("observed","");
    }
    function request(req) {
        if(!req || req.protocol!==1)return error("protocol_mismatch");
        if(internals.phase==="unbound")return error("session_not_acquired");
        if(req.session!==internals.sessionId)return error("session_mismatch");
        if(!integer(req.id) || req.id<1 || req.id>2147483647)return error("invalid_request_id");
        var command=req.command;
        if(["play","pause","next","previous","seek","release"].indexOf(command)<0)return error("unsupported_command");
        var signature=command+":"+(command==="seek"?String(req.position_ms):"");
        if(req.id===internals.lastId)return signature===internals.fingerprint?internals.lastResult:error("request_id_reused");
        if(req.id<internals.lastId)return error("stale_request");
        if(internals.phase==="uncertain")return error("session_uncertain");
        if(internals.phase==="released" || !internals.admitted)return error("session_not_acquired");
        if(internals.pending)return error("command_pending");
        var state=snapshot();
        if(!state.available || !state.active || !state.enabled)return error("sony_session_unavailable");
        if(command==="seek" && (!integer(req.position_ms) || req.position_ms<0 ||
            req.position_ms>=state.duration_ms || req.position_ms>2147483647))return error("invalid_position");
        internals.lastId=req.id;internals.fingerprint=signature;
        internals.pending={id:req.id,command:command,before:state,position:req.position_ms};
        internals.phase="pending";
        internals.lastResult={protocol:1,session:internals.sessionId,id:req.id,result:"pending",command:command};
        // Idempotent desired-state operations do not toggle Sony twice.
        if((command==="play" && state.playing) ||
           ((command==="pause" || command==="release") && !state.playing) ||
           (command==="seek" && Math.abs(req.position_ms-state.position_ms)<1)){
            finish("observed","");return internals.lastResult;
        }
        deadline.interval=Math.max(50,Math.min(10000,commandTimeout));deadline.start();
        try {
            if(command==="play" || command==="pause" || command==="release")controls.playButtonClicked();
            else if(command==="next")controls.nextButtonClicked();
            else if(command==="previous")controls.prevButtonClicked();
            else {playerPage.pressed();playerPage.released(req.position_ms);}
        } catch(e) {finish("error","sony_dispatch_failed");}
        // Do not fabricate state or infer a completed operation from dispatch.
        return internals.lastResult;
    }
    function revoke() {
        internals.admitted=false;
        if(internals.pending)finish("error","ownership_changed");
        else if(internals.phase==="ready")internals.phase="uncertain";
    }
    onControlsChanged: revoke()
    onPlayerPageChanged: revoke()
    Connections {
        target: session.controls
        onPropertiesChanged: session.observe()
    }
    Connections {
        target: session.playerPage
        onCurrently_playing_timeChanged: session.observe()
        onTotal_playback_timeChanged: session.observe()
        onCurrentry_playtrack_numChanged: session.observe()
        onTotal_playtrack_numChanged: session.observe()
        onEntry_idChanged: session.observe()
        onIs_activatedChanged: session.observe()
    }
    // Runs only while awaiting a command. Screen visibility and frontend HTTP
    // heartbeat never start a pause, release, decoder, or synthetic wake lock.
    Timer {id:deadline;repeat:false;onTriggered:session.finish("error","sony_confirmation_timeout")}
}
