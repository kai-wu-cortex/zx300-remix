/* SPDX-License-Identifier: MIT. Sony route snapshot owned by the supervisor. */
static snd_ctl_t *ctl;
static snd_pcm_t *pcm;
static struct saved {const char *name;snd_ctl_elem_value_t *value;} saved[]={
 {"master volume",NULL},{"master gain",NULL},{"analog playback mute",NULL},
 {"analog input device",NULL},{"output device",NULL},{"headphone amp",NULL},
 {"playback mute",NULL},{"digital playback mute",NULL},{"headphone mute",NULL}};
static int volume;
static int control(const char *name,long value,const char *item,bool maximum){
 snd_ctl_elem_info_t *info;snd_ctl_elem_info_alloca(&info);
 snd_ctl_elem_info_set_interface(info,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_info_set_name(info,name);
 if(snd_ctl_elem_info(ctl,info)<0)return -1;
 snd_ctl_elem_type_t type=snd_ctl_elem_info_get_type(info);unsigned count=snd_ctl_elem_info_get_count(info);
 if(count!=1)return -1;
 if(item){
  if(type!=SND_CTL_ELEM_TYPE_ENUMERATED)return -1;
  unsigned n=snd_ctl_elem_info_get_items(info),i;
  for(i=0;i<n;i++){snd_ctl_elem_info_set_item(info,i);if(snd_ctl_elem_info(ctl,info)<0)return -1;if(!strcmp(item,snd_ctl_elem_info_get_item_name(info)))break;}
  if(i==n)return -1;value=i;
 }else if(type==SND_CTL_ELEM_TYPE_INTEGER){
  long lo=snd_ctl_elem_info_get_min(info),hi=snd_ctl_elem_info_get_max(info);
  if(maximum)value=hi;if(value<lo||value>hi)return -1;
 }else if(type!=SND_CTL_ELEM_TYPE_BOOLEAN)return -1;
 snd_ctl_elem_value_t *v;snd_ctl_elem_value_alloca(&v);snd_ctl_elem_value_set_interface(v,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_value_set_name(v,name);
 if(type==SND_CTL_ELEM_TYPE_ENUMERATED)snd_ctl_elem_value_set_enumerated(v,0,value);
 else if(type==SND_CTL_ELEM_TYPE_BOOLEAN)snd_ctl_elem_value_set_boolean(v,0,value);
 else snd_ctl_elem_value_set_integer(v,0,value);
 return snd_ctl_elem_write(ctl,v);
}
static int route(void){
 if(snd_ctl_open(&ctl,"hw:0",0)<0)return -1;
 for(unsigned i=0;i<sizeof(saved)/sizeof(saved[0]);i++){
  if(snd_ctl_elem_value_malloc(&saved[i].value)<0)return -1;
  snd_ctl_elem_value_set_interface(saved[i].value,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_value_set_name(saved[i].value,saved[i].name);
  if(snd_ctl_elem_read(ctl,saved[i].value)<0){snd_ctl_elem_value_free(saved[i].value);saved[i].value=NULL;if(i>=7)continue;fprintf(stderr,"missing mixer: %s\n",saved[i].name);return -1;}
 }
 if(control("master volume",0,NULL,false)<0)return -1;
 if(control("master gain",0,NULL,true)<0 || control("analog playback mute",1,NULL,false)<0 ||
    control("analog input device",0,"off",false)<0 || control("output device",0,"headphone",false)<0 ||
    control("headphone amp",0,"smaster-se",false)<0 || control("playback mute",0,NULL,false)<0 ||
    (saved[7].value&&control("digital playback mute",0,NULL,false)<0) || (saved[8].value&&control("headphone mute",0,NULL,false)<0))return -1;
 return control("master volume",volume,NULL,false);
}
static void restore(void){
 if(pcm){snd_pcm_drop(pcm);snd_pcm_close(pcm);pcm=NULL;}
 if(ctl){
  (void)control("master volume",0,NULL,false);
  for(int i=(int)(sizeof(saved)/sizeof(saved[0]))-1;i>=0;i--)if(saved[i].value){snd_ctl_elem_write(ctl,saved[i].value);snd_ctl_elem_value_free(saved[i].value);saved[i].value=NULL;}
  snd_ctl_close(ctl);ctl=NULL;
 }
}
