/* SPDX-License-Identifier: MIT. POSIX adapter for one owned decoder.
 * Only publish a PID and descriptors after all setup has succeeded. */
static int decoder_send(const char *data,size_t size){
    return (int)write(native.player_in,data,size);
}
static void decoder_control(enum playback_command op,unsigned value){
    if(native.player>0&&native.player_in>=0)playback_queue(&native.session,op,value);
}
static void decoder_detach(void){
#ifdef ZX_ANALYZER
    az_detach();
#endif
    if(native.player_in>=0)close(native.player_in);
    if(native.player_out>=0)close(native.player_out);
    native.player_in=native.player_out=-1;
    native.player=0;
    native.pipe_error_at=0;
    native.buffering=false;
    native.tail_ready=false;
    playback_reset(&native.session);
}
static void native_stop_decoder(void){
    /* SIGTERM wakes the decoder even when the command pipe is full. */
    native_cancel_timeout(&native.player,400);
    decoder_detach();
}
static bool native_prime_player(int fd){
    char command[96];
    int n=snprintf(command,sizeof(command),"seek %u\npause %d\n",native.start_seek,native.paused?1:0);
    if(n<=0||(size_t)n>=sizeof(command))return false;
    ssize_t sent;
    do {sent=write(fd,command,(size_t)n);} while(sent<0&&errno==EINTR);
    return sent==n;
}
static bool decoder_nonblocking(int fd){
    int flags=fcntl(fd,F_GETFL);
    return flags>=0&&fcntl(fd,F_SETFL,flags|O_NONBLOCK)==0;
}
static bool decoder_launch(void){
    if(native.player||native.player_in>=0||native.player_out>=0)return false;
    int in[2]={-1,-1},out[2]={-1,-1};
    const char *route=native_output();
    char volume[12];snprintf(volume,sizeof(volume),"%d",native.volume);
    if(pipe2(in,O_CLOEXEC)<0||pipe2(out,O_CLOEXEC)<0||
       !decoder_nonblocking(out[0])||!decoder_nonblocking(in[1])||!native_prime_player(in[1]))goto fail;
#ifdef ZX_ANALYZER
    int tap[2];az_pair(tap);
#endif
    pid_t pid=fork();
#ifdef ZX_ANALYZER
    if(!pid)az_pass(tap[1]);
    else{
        if(tap[1]>=0)close(tap[1]);
        if(pid<0){if(tap[0]>=0)close(tap[0]);}
        else{az_detach();az_fd=tap[0];}
    }
#endif
    if(pid<0)goto fail;
    if(!pid){
        /* The launcher's standard descriptors may have been closed at boot. */
        if(dup2(in[0],0)<0||dup2(out[1],1)<0||fcntl(0,F_SETFD,0)<0||fcntl(1,F_SETFD,0)<0)_exit(126);
        /* All pipe ends other than stdin/stdout are CLOEXEC. */
        execl(BASE "/network/cloud-player","cloud-player",native.stream_path,volume,
              strcmp(route,"wired")?route:NULL,(char*)NULL);
        _exit(127);
    }
    close(in[0]);close(out[1]);
    playback_reset(&native.session);
    native.player=pid;native.player_in=in[1];native.player_out=out[0];
    native.pcm_buffer_ms=native.pcm_xruns=native.pcm_suspends=native.pcm_latency=0;
    native.ended=native.decoder_error=native.transport_lost=false;
    native.start_seek=0;native.message[0]=0;
    return true;
fail:
    for(int i=0;i<2;i++){
        if(in[i]>=0)close(in[i]);
        if(out[i]>=0)close(out[i]);
    }
    return false;
}
static void decoder_event(const char *line){
    cJSON *j=cJSON_ParseWithOpts(line,NULL,1);
    if(!cJSON_IsObject(j)){native.session.invalid++;cJSON_Delete(j);return;}
    cJSON *elapsed=cJSON_GetObjectItem(j,"elapsed");
    if(cJSON_IsNumber(elapsed)&&elapsed->valuedouble>=0&&elapsed->valuedouble<=86400000&&
       !(native.session.pending&(1u<<PB_SEEK))){
        native.elapsed=(unsigned)elapsed->valueint;
        if(native.reconnect_deadline&&native.elapsed>native.reconnect_position+3000){
            native.reconnect_deadline=native.reconnect_after=0;
            native.reconnect_attempt=0;
        }
    }
    cJSON *buffer=cJSON_GetObjectItem(j,"buffering");
    if(cJSON_IsBool(buffer))native.buffering=cJSON_IsTrue(buffer);
    cJSON *tail=cJSON_GetObjectItem(j,"tailReady");
    if(cJSON_IsBool(tail))native.tail_ready=cJSON_IsTrue(tail);
    if(cJSON_IsTrue(cJSON_GetObjectItem(j,"transportError")))native.transport_lost=true;
    if(cJSON_IsNumber(cJSON_GetObjectItem(j,"pcmBufferMs"))){
        native.pcm_buffer_ms=nint(j,"pcmBufferMs");native.pcm_xruns=nint(j,"pcmXruns");
        native.pcm_suspends=nint(j,"pcmSuspends");native.pcm_latency=nint(j,"pcmLatency")==1;
    }
    if(nint(j,"sourceRate")>0){
        native.source_rate=nint(j,"sourceRate");native.source_bits=nint(j,"sourceBits");
        native.source_channels=nint(j,"sourceChannels");native.output_bits=nint(j,"outputBits");
    }
    if(cJSON_IsTrue(cJSON_GetObjectItem(j,"cacheError")))native.stream_failed=true;
    if(cJSON_IsTrue(cJSON_GetObjectItem(j,"ended"))){
        native.ended=true;
        if(cJSON_IsTrue(cJSON_GetObjectItem(j,"error")))native.decoder_error=true;
    }
    cJSON_Delete(j);
}
static void decoder_drain(void){
    if(native.player_out<0)return;
    char data[1024];
    /* Bound work per service turn. The final drain runs after waitpid. */
    for(unsigned i=0;i<64;i++){
        ssize_t n=read(native.player_out,data,sizeof(data));
        if(n>0)playback_feed(&native.session,data,(size_t)n,decoder_event);
        else if(n<0&&errno==EINTR)continue;
        else break;
    }
}
