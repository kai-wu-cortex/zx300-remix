#include <assert.h>
#include "quality.h"
int main(void){
 const char *levels[]={"default","standard","exhigh","lossless","hires","jyeffect","sky","jymaster","vivid"};
 for(unsigned i=0;i<9;i++)assert(cloud_quality_valid(levels[i]));
 assert(!cloud_quality_valid(NULL));assert(!cloud_quality_valid("hires\n"));assert(!cloud_quality_valid("../hires"));assert(!cloud_quality_valid("dolby"));
 assert(!strcmp(cloud_quality_or_default(NULL),"default"));assert(!strcmp(cloud_quality_or_default("broken"),"default"));
 assert(!strcmp(cloud_quality_or_default("hires"),"hires"));return 0;
}
