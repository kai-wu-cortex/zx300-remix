/* SPDX-License-Identifier: MIT. Include after linux/input.h or the evdev test double. */
#ifndef ZX300_LAUNCHER_KEYS_H
#define ZX300_LAUNCHER_KEYS_H
#include "zx300_hotkey.h"
#include <errno.h>

struct launcher_keys {
    struct hotkey shortcut;
    bool grabbed, passing_power, dropped;
};

enum launcher_key_action { ZX_KEY_SKIP, ZX_KEY_SHORTCUT, ZX_KEY_CLOUD, ZX_KEY_HANDOFF, ZX_KEY_RESYNC };

static inline void launcher_keys_reset(struct launcher_keys *keys,int fd)
{
    /* A forked cache writer may still hold a duplicate until it exits. */
    if(fd>=0&&keys->grabbed)(void)ioctl(fd,EVIOCGRAB,0);
    *keys=(struct launcher_keys){0};
}

static inline int launcher_key_read(int fd,struct input_event *event)
{
    for (;;) {
        int n=(int)read(fd,event,sizeof(*event));
        if(n==(int)sizeof(*event))return 1;
        if(n<0&&errno==EINTR)continue;
        return n<0&&(errno==EAGAIN||errno==EWOULDBLOCK)?0:-1;
    }
}

/* A pre-grab tap may already have reached Sony. Never replay it, or treat a
 * held volume key as the start of a shortcut after returning to Sony. */
static inline bool launcher_keys_sync(struct launcher_keys *keys,int fd,
                                      bool *hold,bool *down)
{
    struct input_event event;
    unsigned char bits[(KEY_MAX+8)/8]={0};
    for(unsigned i=0;;i++){
        if(i>=512)return false; /* do not starve playback on a broken fd */
        int rc=launcher_key_read(fd,&event);
        if(rc<0)return false;
        if(!rc)break;
    }
    if(ioctl(fd,EVIOCGKEY(sizeof(bits)),bits)<0)return false;
    for(unsigned key=0;key<=KEY_MAX;key++)down[key]=(bits[key/8]>>(key%8))&1;
    *hold=down[35];
    keys->shortcut=(struct hotkey){.hold=*hold,.up=down[115],.down=down[114],
                                   .cooldown=keys->shortcut.cooldown};
    keys->dropped=false;
    /* On a shared-key variant Sony must see the release of an earlier press. */
    if(keys->grabbed&&down[KEY_POWER]){
        if(ioctl(fd,EVIOCGRAB,0)<0)return false;
        keys->grabbed=false;
        keys->passing_power=true;
    }else if(!down[KEY_POWER])keys->passing_power=false;
    return true;
}

static inline bool launcher_keys_grab(struct launcher_keys *keys,int fd,bool grab,
                                      bool *hold,bool *down)
{
    if(ioctl(fd,EVIOCGRAB,grab?1:0)<0)return false;
    keys->grabbed=grab;
    return launcher_keys_sync(keys,fd,hold,down);
}

static inline enum launcher_key_action launcher_key_route(struct launcher_keys *keys,
                                                          bool active,const struct input_event *e)
{
    if(e->type==EV_SYN&&e->code==SYN_DROPPED){
        keys->dropped=true;
        keys->shortcut.pending=false;
        keys->shortcut.step=0;
    }
    if(keys->dropped)
        return e->type==EV_SYN&&e->code==SYN_REPORT?ZX_KEY_RESYNC:ZX_KEY_SKIP;
    if(e->type!=EV_KEY)return ZX_KEY_SKIP;
    if(!active)return keys->grabbed?ZX_KEY_SKIP:ZX_KEY_SHORTCUT;
    if(keys->passing_power){
        if(e->code==KEY_POWER&&e->value==0)keys->passing_power=false;
        return ZX_KEY_SKIP;
    }
    if(!keys->grabbed)return ZX_KEY_SKIP;
    if(e->code==KEY_POWER)return e->value!=0&&e->value!=2?ZX_KEY_HANDOFF:ZX_KEY_SKIP;
    return ZX_KEY_CLOUD;
}
#endif
