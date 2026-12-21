/* SPDX-License-Identifier: MIT. No real devices or audio handles. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static struct { uint32_t ticket;uint64_t armed;bool direct,balanced,released;int jack; } sony_reader;
static struct { bool active,player,pcm4_open,clearing; } native;
static struct { bool running; } batch;
static struct { const char *id; } sony_target={"123"};
static bool keys,idle,power,current,port;
static int jack;
#define ZX_SONY_KEYS_RELEASED keys
static bool audio_idle_checked(bool strict){assert(strict);return idle;}
static bool decoder_power_pending(void){return power;}
static const char *native_output(void){return port?"balanced":"wired";}
static bool sony_confirm_target(const char *id){return current&&!strcmp(id,"123");}
static int sony_jack_kind(bool balanced){assert(balanced==port);return jack;}
static void sony_forget(void){memset(&sony_reader,0,sizeof(sony_reader));}
#include "sony_release.h"
static void arm(bool balanced){
 sony_reader.ticket=38;sony_reader.armed=1000;sony_reader.direct=true;sony_reader.released=false;
 sony_reader.balanced=port=balanced;sony_reader.jack=jack=balanced?1:2;
 keys=idle=current=true;power=batch.running=false;
 memset(&native,0,sizeof(native));
}
int main(void){
 for(int i=0;i<2;i++){
  arm(i);sony_exit_begin();
  keys=false;assert(sony_exit_wait(1040));
  keys=true;assert(sony_exit_wait(1240));
  power=true;assert(sony_exit_wait(1440));
  power=false;assert(sony_exit_wait(1640));
  idle=false;assert(sony_exit_wait(1840));
  idle=true;assert(sony_exit_wait(2040));
  assert(sony_exit_wait(2189));assert(!sony_exit_wait(2190));
  assert(!sony_exit_wait(2410));
  sony_exit_begin();assert(!sony_release_grant("38",2600,false));
  assert(sony_exit_wait(2800));assert(!sony_exit_wait(3000));
  arm(i);
  assert(!sony_release_grant("038",1001,false));
  assert(!sony_release_grant("37",1001,false));
  assert(!sony_reader.released);
  assert(!sony_session_ticket());
  assert(sony_release_grant("38",5999,false));
  assert(sony_reader.released);
  assert(!sony_release_grant("38",5999,false));
  assert(sony_session_ticket()==38);
  int old=jack;jack=0;
  assert(!sony_session_ticket());
  jack=old;assert(!sony_session_ticket());
 }
#define DENY(change,t,busy) do { arm(false);change; \
 assert(!sony_release_grant("38",t,busy));assert(!sony_reader.armed); \
 assert(!sony_release_grant("38",1010,false)); }while(0)
 DENY((void)0,1001,true);DENY((void)0,999,false);DENY((void)0,6000,false);
 DENY(sony_reader.armed=0,1001,false);DENY(power=true,1001,false);
 DENY(keys=false,1001,false);DENY(idle=false,1001,false);
 DENY(native.active=true,1001,false);DENY(native.player=true,1001,false);
 DENY(native.pcm4_open=true,1001,false);DENY(native.clearing=true,1001,false);
 DENY(batch.running=true,1001,false);DENY(current=false,1001,false);
 DENY(port=true,1001,false);DENY(jack=0,1001,false);DENY(jack=3,1001,false);
 puts("SONY_RELEASE_SIMULATION_OK");
 return 0;
}
