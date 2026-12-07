/* MIT. Bounded local-only catalogue; paths never come from HTTP callers. */
#ifndef ZX_CACHE_DIR
#define ZX_CACHE_DIR "/contents/.wiliwili-cache"
#endif
#ifndef ZX_VIDEO_DIR
#define ZX_VIDEO_DIR "/contents/VIDEO"
#endif
struct cache_item {char path[1024],title[600];struct stat st;bool fragment;};
static struct cache_item cache_items[256];
static unsigned cache_count,cache_revision;
static char local_video[1024];
static bool cache_ext(const char*s){const char*p=strrchr(s,'.');return p&&(!strcasecmp(p,".mp4")||!strcasecmp(p,".mkv")||!strcasecmp(p,".webm")||!strcasecmp(p,".mov"));}
static void cache_scan(const char*dir,bool fragments){
 DIR*d=opendir(dir);if(!d)return;struct dirent*e;
 while(cache_count<256&&(e=readdir(d))){
  if(e->d_name[0]=='.'||!cache_ext(e->d_name))continue;
  struct cache_item item={0};if(snprintf(item.path,sizeof(item.path),"%s/%s",dir,e->d_name)>=(int)sizeof(item.path))continue;
  if(lstat(item.path,&item.st)||!S_ISREG(item.st.st_mode)||item.st.st_size<=0)continue;
  item.fragment=fragments;snprintf(item.title,sizeof(item.title),"%s",e->d_name);
  if(fragments){char meta[1100];snprintf(meta,sizeof(meta),"%s.title",item.path);FILE*f=fopen(meta,"r");if(f){char title[512]={0};if(fgets(title,sizeof(title),f)&&title[0])snprintf(item.title,sizeof(item.title),"%s",title);fclose(f);}}
  cache_items[cache_count++]=item;
 }closedir(d);
}
static int cache_order(const void*a,const void*b){const struct cache_item*x=a,*y=b;return x->st.st_mtime<y->st.st_mtime?1:x->st.st_mtime>y->st.st_mtime?-1:strcmp(x->path,y->path);}
static char*cache_json(void){
 cache_count=0;cache_revision++;cache_scan(ZX_CACHE_DIR,true);cache_scan(ZX_VIDEO_DIR,false);qsort(cache_items,cache_count,sizeof(cache_items[0]),cache_order);
 cJSON*j=cJSON_CreateObject(),*items=cJSON_AddArrayToObject(j,"items");cJSON_AddNumberToObject(j,"revision",cache_revision);
 for(unsigned i=0;i<cache_count;i++){cJSON*o=cJSON_CreateObject();cJSON_AddNumberToObject(o,"id",i);cJSON_AddStringToObject(o,"title",cache_items[i].title);cJSON_AddNumberToObject(o,"bytes",cache_items[i].st.st_size);cJSON_AddBoolToObject(o,"fragment",cache_items[i].fragment);cJSON_AddItemToArray(items,o);}
 char*out=cJSON_PrintUnformatted(j);cJSON_Delete(j);return out;
}
static bool cache_select(const char*s){unsigned rev,index;int n=0;struct stat st;
 if(sscanf(s,"%u/%u%n",&rev,&index,&n)!=2||s[n]||rev!=cache_revision||index>=cache_count)return false;
 struct cache_item*i=&cache_items[index];
 if(lstat(i->path,&st)||!S_ISREG(st.st_mode)||st.st_dev!=i->st.st_dev||st.st_ino!=i->st.st_ino||st.st_size!=i->st.st_size||st.st_mtime!=i->st.st_mtime)return false;
 snprintf(local_video,sizeof(local_video),"%s",i->path);return true;
}
