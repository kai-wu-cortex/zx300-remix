/* SPDX-License-Identifier: MIT. Wili-only backlight lock, no system suspend. */
#ifndef ZX_SCREEN_PATH
#define ZX_SCREEN_PATH "/sys/class/leds/lcd-backlight/brightness"
#endif
static bool screen_locked, power_down;
static int screen_brightness=200;
static uint64_t last_power_edge;
static int screen_read(void){int n=-1;FILE*f=fopen(ZX_SCREEN_PATH,"r");if(f){if(fscanf(f,"%d",&n)!=1)n=-1;fclose(f);}return n;}
static bool screen_write(int n){FILE*f=fopen(ZX_SCREEN_PATH,"w");if(!f)return false;bool ok=fprintf(f,"%d\n",n)>0;return fclose(f)==0&&ok;}
static void screen_set(bool locked){
 if(screen_locked==locked)return;
 if(locked){int n=screen_read();if(n>0&&n<=255)screen_brightness=n;}
 if(!screen_write(locked?0:screen_brightness))return;
 screen_locked=locked;send_child(locked?"screen off":"screen on");
 printf("screen %s\n",locked?"off":"on");
}
static void power_event(int value,uint64_t now){
 if(!value){power_down=false;return;}
 if(value!=1||power_down)return;
 power_down=true;
 if(last_power_edge&&now-last_power_edge<250)return;
 last_power_edge=now;screen_set(!screen_locked);
}
