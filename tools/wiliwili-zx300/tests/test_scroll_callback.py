#!/usr/bin/env python3
"""Run the production scroll callback through Borealis' copying Event::fire."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
inc = root / 'sources/wiliwili/library/borealis/library/include'
source = (root / 'sources/wiliwili/library/borealis/library/lib/views/scrolling_frame.cpp').read_text()
callback = source.split('new ScrollGestureRecognizer(', 1)[1].split(',\n        PanAxis::VERTICAL', 1)[0]
prefix = r'''
#include <borealis/core/event.hpp>
#include <borealis/core/touch/zx300_scroll.hpp>
#include <cassert>
#define ZX300_FBDEV 1
#define zx_diag_log(...) ((void)0)
using namespace brls;
enum class GestureState {FAILED,UNSURE,INTERRUPTED,START,STAY,END};
struct Point {float x=0,y=0;};
struct PanGestureStatus {GestureState state;bool deltaOnly=false;Point position,startPosition,delta;struct {Point distance,time;} acceleration;};
using Sound=int;
struct Offset {float value=0;operator float()const{return value;}void stop(){}};
struct Application {static void giveFocus(void*){}};
struct Frame {
    Offset contentOffsetY;
    float touchStartY=0;
    Event<PanGestureStatus,Sound*> event;
    float getContentHeight(){return 5600;}
    float getScrollingAreaHeight(){return 600;}
    void startScrolling(bool,float n){contentOffsetY.value=n;}
    void animateScrolling(float n,float){contentOffsetY.value=n;}
    Frame(float offset){contentOffsetY.value=offset;event.subscribe(
'''
suffix = r''');}
    void send(GestureState s,float y,float start){PanGestureStatus p{};p.state=s;p.position.y=y;p.startPosition.y=start;event.fire(p,nullptr);}
};
int main(){
    Frame a(1200),b(2000);
    a.send(GestureState::START,300,300);
    b.send(GestureState::START,400,400);
    a.send(GestureState::STAY,360,300);assert(a.contentOffsetY==1140);
    b.send(GestureState::STAY,350,400);assert(b.contentOffsetY==2050);
    a.send(GestureState::END,420,300);assert(a.contentOffsetY==1080);
    a.send(GestureState::START,500,500);
    a.send(GestureState::STAY,450,500);assert(a.contentOffsetY==1130);
    a.send(GestureState::END,400,500);assert(a.contentOffsetY==1180);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    def run(text):
        (tmp/'test.cpp').write_text(prefix + text + suffix)
        subprocess.run(['c++','-std=c++17','-I',str(inc),str(tmp/'test.cpp'),'-o',str(tmp/'test')],check=True)
        return subprocess.run([str(tmp/'test')],capture_output=True).returncode
    assert run(callback)==0, 'Production callback lost scroll origin'
    legacy=callback.replace('[this](PanGestureStatus state, Sound* soundToPlay) {',
                            '[this, touchStartY=0.f](PanGestureStatus state, Sound* soundToPlay) mutable {',1)
    assert legacy!=callback
    assert run(legacy)!=0, 'Regression must detect the old copied-capture bug'
print('Actual callback + Event::fire: consecutive drags and independent lists pass; old capture fails as expected')
