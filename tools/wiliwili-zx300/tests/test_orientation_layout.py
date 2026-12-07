#!/usr/bin/env python3
"""Run the production resize method: fullscreen must not resize hidden pages."""
from pathlib import Path
import subprocess,tempfile
root=Path(__file__).resolve().parents[3]
p=root/'sources/wiliwili/library/borealis/library/lib/core/application.cpp'
s=p.read_text();method=s[s.index('void Application::setWindowSize('):s.index('void Application::onWindowResized(')]
pre='''#include <cassert>
#include <cmath>
#include <vector>
#include "borealis/core/touch/zx300_orientation.hpp"
#define ZX300_FBDEV 1
#define ORIGINAL_WINDOW_WIDTH 720
static bool zxLayoutLandscape=false;
namespace brls {
struct Activity;
struct Application {
 static inline int windowWidth,windowHeight;
 static inline float windowScale,contentWidth,contentHeight;
 static inline std::vector<Activity*> activitiesStack;
 static void setWindowSize(int,int);
 static void setActiveEvent(bool){}
};
struct Activity {int updates=0;float width=0,height=0;
 void onWindowSizeChanged(){++updates;width=Application::contentWidth;height=Application::contentHeight;}
};
'''
post='''}
int main(){using namespace brls;Activity detail;Application::activitiesStack={&detail};
 Application::setWindowSize(480,800);assert(detail.width==720&&detail.height==1200);
 zx300orientation::landscape=true;Application::setWindowSize(480,800);
 assert(Application::contentWidth==1200&&Application::contentHeight==720);
 assert(detail.width==720&&detail.height==1200&&detail.updates==1);
 Activity full;full.onWindowSizeChanged();assert(full.width==1200&&full.height==720);
 zx300orientation::landscape=false;Application::setWindowSize(480,800);
 assert(detail.width==720&&detail.height==1200&&detail.updates==2);
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d);(p/'test.cpp').write_text(pre+method+post)
 subprocess.run(['c++','-std=c++17','-I',str(root/'sources/wiliwili/library/borealis/library/include'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
print('Production orientation layout: portrait pages preserved during fullscreen and restored on exit: passed')
