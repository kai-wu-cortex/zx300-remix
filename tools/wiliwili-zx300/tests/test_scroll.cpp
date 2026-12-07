#include <borealis/core/touch/zx300_scroll.hpp>
#include <cassert>
#include <cmath>
#include <cstdio>
using brls::ZX300ScrollCoast;
int main() {
    // A 120 px drag moves precisely 120 px from an existing offset.
    assert(ZX300ScrollCoast::drag(1200,300,420,5000)==1080);
    assert(ZX300ScrollCoast::drag(1200,420,300,5000)==1320);
    assert(ZX300ScrollCoast::drag(30,300,420,5000)==0);
    assert(ZX300ScrollCoast::drag(30,420,300,-10)==0);
    auto p=ZX300ScrollCoast::plan(1200,-1500,1000,580,5000);
    assert(p.target>=475 && p.target<1200 && p.duration<=750);
    // Boundary shortening also shortens time; never animate beyond the edge.
    p=ZX300ScrollCoast::plan(30,-1500,1000,580,5000);
    assert(p.target==0 && std::fabs(p.duration-20)<.01);
    p=ZX300ScrollCoast::plan(4980,1500,1000,580,5000);
    assert(p.target==4980 && p.duration==0); // sub-frame coast is ignored
    p=ZX300ScrollCoast::plan(1200,-10,100,580,5000);
    assert(p.target==1190 && p.duration==100);
    for(float v:{0.f,1.f,-1.f,NAN,INFINITY}) {
        p=ZX300ScrollCoast::plan(1200,v,100,580,5000);
        assert(p.target==1200 && p.duration==0);
    }
    puts("Scroll: 1:1 drag, bounded coast, both edges, invalid/short coast: passed");
}
