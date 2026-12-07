/* SPDX-License-Identifier: MIT. Validate options against the bundled ARM libmpv. */
#include <mpv/client.h>
#include <stdio.h>
#include <string.h>
int main(void){mpv_handle*m=mpv_create();if(!m)return 2;
 const char* options[][2]={{"vo","null"},{"ao","null"},{"video-timing-offset","0"},{"cache","yes"},{"cache-pause-initial","yes"},{"cache-pause-wait","3"},{"demuxer-readahead-secs","12"},{"demuxer-max-bytes","8MiB"},{"demuxer-max-back-bytes","2MiB"}};
 for(unsigned i=0;i<sizeof(options)/sizeof(options[0]);i++){int e=mpv_set_option_string(m,options[i][0],options[i][1]);printf("%s=%s: %d\n",options[i][0],options[i][1],e);if(e<0)return 3;}
 if(mpv_initialize(m)<0)return 4;
 const char* names[]={"decoder-frame-drop-count","frame-drop-count","demuxer-cache-duration","avsync","container-fps","estimated-vf-fps"};
 for(unsigned i=0;i<sizeof(names)/sizeof(names[0]);i++){int e=mpv_observe_property(m,100+i,names[i],i<2?MPV_FORMAT_INT64:MPV_FORMAT_DOUBLE);printf("observe %s: %d\n",names[i],e);if(e<0)return 5;}
 mpv_terminate_destroy(m);return 0;}
