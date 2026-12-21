/* SPDX-License-Identifier: MIT. Share one random choice between prefetch,
 * manual advance and EOF. Never keep a second copy of the music list. */
#ifndef ZX_PLAY_ORDER_H
#define ZX_PLAY_ORDER_H
enum playback_order { ORDER_LINEAR, ORDER_RANDOM, ORDER_ONE };
static enum playback_order play_order;
static const char *const order_names[]={"sequence","shuffle","repeat-one"};
static struct {
    uint32_t seed;
    int count,from,to,previous;
    bool planned,has_previous;
} shuffle;
static void order_reset(void){
    shuffle.planned=shuffle.has_previous=false;
}
static int order_target(int current,int count,int direction){
    if(current<0||current>=count)return -1;
    if(direction==0&&play_order==ORDER_ONE)return current;
    if(direction<0){
        if(play_order==ORDER_RANDOM&&shuffle.has_previous&&shuffle.previous<count&&shuffle.previous!=current)
            return shuffle.previous;
        return current>0?current-1:0;
    }
    if(play_order!=ORDER_RANDOM)return current+1<count?current+1:-1;
    if(count==1)return current;
    if(!shuffle.planned||shuffle.from!=current||shuffle.count!=count){
        uint32_t x=shuffle.seed;
        if(!x)x=(uint32_t)now()|1u;
        x^=x<<13;x^=x>>17;x^=x<<5;
        shuffle.seed=x;shuffle.count=count;shuffle.from=current;
        shuffle.to=(int)(x%(uint32_t)(count-1));
        if(shuffle.to>=current)shuffle.to++;
        shuffle.planned=true;
    }
    return shuffle.to;
}
static cJSON *order_prefetch(void){
    if(play_order==ORDER_ONE||native.offline_only)return NULL;
    if(play_order==ORDER_LINEAR)return cJSON_GetArrayItem(native.queue,native.index+1);
    int to=order_target(native.index,cJSON_GetArraySize(native.queue),1);
    return to>=0&&to!=native.index?cJSON_GetArrayItem(native.queue,to):NULL;
}
#endif
