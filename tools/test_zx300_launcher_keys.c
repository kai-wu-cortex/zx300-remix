/* SPDX-License-Identifier: MIT. Exercise the launcher's evdev code without a device. */
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
enum {EV_SYN=0,EV_KEY=1,SYN_REPORT=0,SYN_DROPPED=3,KEY_POWER=116,KEY_MAX=767,EVIOCGRAB=1};
#define EVIOCGKEY(n) (2+(int)(n))
struct input_event { int type,code,value; };
static unsigned char state[(KEY_MAX+8)/8];
static int grabbed,queued,read_error,grab_error,state_error;
static int mock_read(int fd,struct input_event *event,size_t size)
{
    assert(fd==7&&size==sizeof(*event));
    if(read_error){errno=read_error;read_error=0;return -1;}
    if(!queued){errno=EAGAIN;return -1;}
    *event=(struct input_event){EV_KEY,28,(--queued)&1};
    return (int)size;
}
static int mock_ioctl(int fd,int request,...)
{
    va_list args;va_start(args,request);
    assert(fd==7);
    int rc=0;
    if(request==EVIOCGRAB){
        if(grab_error)rc=-1;
        else grabbed=va_arg(args,int);
    }else{
        assert(request==EVIOCGKEY(sizeof(state)));
        if(state_error)rc=-1;
        else memcpy(va_arg(args,unsigned char *),state,sizeof(state));
    }
    va_end(args);
    return rc;
}
#define read mock_read
#define ioctl mock_ioctl
#include "zx300_launcher_keys.h"
static struct launcher_keys keys;
static bool hold,down[KEY_MAX+1];
static enum launcher_key_action route(bool active,int type,int code,int value){
    struct input_event event={type,code,value};
    return launcher_key_route(&keys,active,&event);
}
static void held(int key){state[key/8]|=1u<<(key%8);}
int main(void)
{
    assert(route(true,EV_KEY,28,1)==ZX_KEY_SKIP);
    /* Inactive cloud never intercepts Sony keys or launches a removed app. */
    assert(route(false,EV_KEY,115,1)==ZX_KEY_SKIP);
    assert(route(false,EV_KEY,KEY_POWER,1)==ZX_KEY_SKIP);
    assert(route(true,EV_SYN,SYN_REPORT,0)==ZX_KEY_SKIP);
    queued=2;read_error=EINTR;held(28);held(35);
    assert(launcher_keys_grab(&keys,7,true,&hold,down));
    assert(!queued&&grabbed&&keys.grabbed&&hold&&down[28]&&down[35]);
    assert(route(true,EV_KEY,28,0)==ZX_KEY_CLOUD);
    assert(route(false,EV_KEY,28,1)==ZX_KEY_SKIP);
    assert(!keys.dropped);
    assert(route(true,EV_SYN,SYN_DROPPED,0)==ZX_KEY_SKIP&&keys.dropped);
    assert(route(true,EV_KEY,28,1)==ZX_KEY_SKIP);
    assert(route(true,EV_KEY,105,1)==ZX_KEY_SKIP);
    assert(route(true,EV_SYN,SYN_REPORT,0)==ZX_KEY_RESYNC);
    memset(state,0,sizeof(state));held(115);queued=2;
    assert(launcher_keys_sync(&keys,7,&hold,down));
    assert(!queued&&!hold&&!down[28]&&down[115]&&!keys.dropped);
    assert(route(true,EV_KEY,KEY_POWER,0)==ZX_KEY_SKIP);
    assert(route(true,EV_KEY,KEY_POWER,2)==ZX_KEY_SKIP);
    assert(route(false,EV_KEY,115,1)==ZX_KEY_SKIP);
    assert(route(false,EV_KEY,KEY_POWER,1)==ZX_KEY_SKIP);
    assert(route(true,EV_KEY,KEY_POWER,1)==ZX_KEY_HANDOFF);
    keys.passing_power=true;keys.grabbed=false;grabbed=0;
    assert(route(true,EV_KEY,28,1)==ZX_KEY_SKIP);
    assert(route(true,EV_KEY,KEY_POWER,0)==ZX_KEY_SKIP&&!keys.passing_power);
    assert(route(true,EV_KEY,28,1)==ZX_KEY_SKIP);
    queued=4;assert(launcher_keys_grab(&keys,7,true,&hold,down)&&!queued);
    assert(route(true,EV_KEY,28,1)==ZX_KEY_CLOUD);
    held(KEY_POWER);
    assert(launcher_keys_sync(&keys,7,&hold,down));
    assert(keys.passing_power&&!grabbed&&!keys.grabbed);
    memset(state,0,sizeof(state));held(115);
    assert(launcher_keys_sync(&keys,7,&hold,down)&&!keys.passing_power);
    assert(launcher_keys_grab(&keys,7,true,&hold,down));
    assert(launcher_keys_grab(&keys,7,false,&hold,down));
    assert(!grabbed&&!keys.grabbed&&!keys.passing_power&&!keys.dropped);
    assert(down[115]&&!hold);
    assert(route(false,EV_KEY,115,1)==ZX_KEY_SKIP);
    assert(route(true,EV_KEY,115,1)==ZX_KEY_SKIP);

    grab_error=1;assert(!launcher_keys_grab(&keys,7,true,&hold,down)&&!keys.grabbed);
    grab_error=0;state_error=1;
    assert(!launcher_keys_grab(&keys,7,true,&hold,down)&&grabbed);
    launcher_keys_reset(&keys,7);assert(!keys.grabbed&&!grabbed);
    state_error=0;read_error=ENODEV;
    assert(!launcher_keys_grab(&keys,7,true,&hold,down));
    keys.dropped=true;keys.passing_power=true;
    launcher_keys_reset(&keys,7);
    assert(!keys.grabbed&&!grabbed&&!keys.dropped&&!keys.passing_power);
    assert(route(true,EV_KEY,28,1)==ZX_KEY_SKIP);
    queued=1024;assert(!launcher_keys_grab(&keys,7,true,&hold,down));
    launcher_keys_reset(&keys,7);
    puts("launcher keys: ownership, stale taps, hold, resync, power, fd loss and failures passed");
    return 0;
}
