#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#define ZX_SCREEN_PATH "/tmp/zx300-test-screen-brightness"
static char sent[32];
static void send_child(const char*s){snprintf(sent,sizeof(sent),"%s",s);}
#include "../screen.h"
int main(void){
 assert(screen_write(173));
 power_event(1,1000);assert(screen_locked&&screen_read()==0&&!strcmp(sent,"screen off"));
 power_event(2,1300);power_event(1,1400);assert(screen_locked); /* repeat/duplicate */
 power_event(0,1500);power_event(1,1600);assert(!screen_locked&&screen_read()==173&&!strcmp(sent,"screen on"));
 power_event(0,1610);power_event(1,1620);assert(!screen_locked); /* contact bounce */
 power_event(0,1700);power_event(1,2000);assert(screen_locked);
 screen_set(false);assert(screen_read()==173); /* crash/exit restoration */
 unlink(ZX_SCREEN_PATH);puts("screen toggle, repeat filtering, debounce and restore: PASS");
}
