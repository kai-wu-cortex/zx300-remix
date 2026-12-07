/* MIT. Test the bundled libmpv muxer and re-open its output without any network. */
#include <mpv/client.h>
#include <stdio.h>
#include <time.h>
static int play(const char*path,const char*record){
 mpv_handle*m=mpv_create();if(!m)return 2;
 mpv_set_option_string(m,"vo","null");mpv_set_option_string(m,"ao","null");mpv_set_option_string(m,"untimed","yes");
 if(record&&mpv_set_option_string(m,"stream-record",record)<0)return 3;
 if(mpv_initialize(m)<0)return 4;
 const char*cmd[]={"loadfile",path,NULL};if(mpv_command(m,cmd)<0)return 5;
 int loaded=0,ended=0,code=0;time_t end=time(NULL)+30;
 while(time(NULL)<end){mpv_event*e=mpv_wait_event(m,.2);
  if(e->event_id==MPV_EVENT_FILE_LOADED){loaded=1;double d=0;mpv_get_property(m,"duration",MPV_FORMAT_DOUBLE,&d);printf("loaded duration=%.2f\n",d);}
  if(e->event_id==MPV_EVENT_END_FILE){mpv_event_end_file*x=e->data;code=x->error;ended=x->reason==MPV_END_FILE_REASON_EOF;break;}
 }
 mpv_terminate_destroy(m);return loaded&&ended&&code>=0?0:6;
}
int main(int argc,char**argv){if(argc!=3)return 2;int r=play(argv[1],argv[2]);if(r)return r;r=play(argv[2],NULL);printf("record and local reopen=%d\n",r);return r;}
