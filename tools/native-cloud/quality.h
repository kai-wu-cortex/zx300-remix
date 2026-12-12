/* SPDX-License-Identifier: MIT. Shared source preference; no credentials. */
#ifndef ZX_CLOUD_QUALITY_H
#define ZX_CLOUD_QUALITY_H
#include <string.h>
#define CLOUD_AUDIO_MAX (512u*1024u*1024u)
#ifndef CLOUD_QUALITY_FILE
#define CLOUD_QUALITY_FILE "/data/rockbox-zx300/cloud-quality"
#endif
static const char *const cloud_quality_levels[]={"default","standard","exhigh","lossless","hires","jyeffect","sky","jymaster","vivid"};
static int cloud_quality_valid(const char *q){
 if(!q)return 0;
 for(unsigned i=0;i<sizeof(cloud_quality_levels)/sizeof(*cloud_quality_levels);i++)if(!strcmp(q,cloud_quality_levels[i]))return 1;
 return 0;
}
static inline const char *cloud_quality_or_default(const char *q){return cloud_quality_valid(q)?q:"default";}
#endif
