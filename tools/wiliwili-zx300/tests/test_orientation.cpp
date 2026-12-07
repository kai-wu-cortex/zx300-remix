// Framebuffer rotation and inverse touch coordinates must agree.
#include <cassert>
#include <cmath>
#include <initializer_list>
#include "borealis/core/touch/zx300_orientation.hpp"
using namespace brls::zx300orientation;
static bool eq(float a,float b){return std::abs(a-b)<.0001f;}
int main(){
 for(bool rotated:{false,true})for(float x:{0.f,.15f,.5f,1.f})for(float y:{0.f,.3f,.8f,1.f}){
  auto physical=clip(x*2-1,1-y*2,rotated);
  auto logical=touch((physical.x+1)/2,(1-physical.y)/2,rotated);
  assert(eq(logical.x,x)&&eq(logical.y,y));
 }
 // Landscape seek moves along physical Y, not physical X.
 auto a=touch(.8f,.2f,true),b=touch(.8f,.7f,true);
 assert(b.x>a.x&&eq(a.y,b.y));
}
