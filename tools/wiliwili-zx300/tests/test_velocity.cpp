#include <borealis/core/touch/zx300_velocity.hpp>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <vector>
struct Point{float x,y;};
struct Velocity {std::vector<Point> h;void add(float x,float y,uint64_t t){brls::ZX300TouchVelocity::add(h,x,y,t);}float velocity(bool y){return brls::ZX300TouchVelocity::velocity(h,y);}void clear(){h.clear();}};
int main(){
 for(int hz:{30,60,120}){Velocity v;for(int i=0;i<=hz;i++){float t=float(i)/hz;v.add(100,800-600*t,1000000+uint64_t(t*1000000));}assert(std::fabs(v.velocity(true)-600)<2);assert(v.velocity(false)==0);}
 Velocity v;v.add(0,0,1);v.add(200,0,16001);assert(v.velocity(false)==-3000);v.add(200,0,216001);assert(v.velocity(false)==0);
 v.clear();v.add(0,0,10);v.add(1,1,16010);assert(v.velocity(true)==0);v.add(2,2,16010);assert(v.velocity(true)==0);
 v.clear();v.add(50,50,1);assert(v.velocity(false)==0);
 v.clear();v.add(0,0,4294960000ULL);v.add(0,-60,4295060000ULL);assert(std::fabs(v.velocity(true)-600)<2);
 puts("Touch inertia: actual time, 30/60/120Hz equivalence, stationary release, jitter rejection, clamp and reset: passed");
}
