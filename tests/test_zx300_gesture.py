"""Replay noisy contacts through the actual ZX300 input recognizer."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class GestureTests(unittest.TestCase):
    def test_noise_bounce_reversal_and_taps(self):
        source = r'''
#include <assert.h>
#include "zx300-gesture.h"
static struct zx300_gesture g;
static int samples[7];
static void feed(unsigned t,bool down,int x,int y){
 struct zx300_gesture_event e=zx300_gesture_sample(&g,down,x,y,t,true);
 samples[e.kind]++;
}
static void reset(void){g=(struct zx300_gesture){0};for(int i=0;i<7;i++)samples[i]=0;}
static void end(unsigned t,int x,int y){feed(t,false,x,y);feed(t+30,false,x,y);}
int main(void){
 /* Small position noise still gives one tap, never a swipe. */
 reset();feed(0,true,200,300);
 for(unsigned t=10;t<120;t+=10)feed(t,true,200+(int)(t%7)-3,300+(int)(t%9)-4);
 end(120,200,300);feed(170,false,200,300);
 assert(samples[ZX300_GESTURE_TAP]==1 && !samples[ZX300_GESTURE_UP] && !samples[ZX300_GESTURE_DOWN]);
 /* An isolated coordinate spike must not commit a horizontal gesture. */
 reset();feed(0,true,200,300);feed(10,true,280,302);feed(20,true,202,300);end(80,202,300);
 assert(!samples[ZX300_GESTURE_RIGHT] && !samples[ZX300_GESTURE_TAP]);
 /* A short contact dropout during a swipe is the same gesture. */
 reset();feed(0,true,200,300);feed(30,true,260,304);feed(40,true,270,305);
 feed(50,false,270,305);feed(60,true,275,306);feed(80,true,350,302);
 feed(100,true,150,290);feed(120,true,350,400);end(150,350,400);
 assert(samples[ZX300_GESTURE_RIGHT]==1 && !samples[ZX300_GESTURE_LEFT]);
 assert(!samples[ZX300_GESTURE_UP] && !samples[ZX300_GESTURE_DOWN] && !samples[ZX300_GESTURE_TAP]);
 /* A genuine next contact must remain usable, including reverse swipes. */
 feed(220,true,350,300);feed(260,true,280,300);feed(270,true,270,300);end(300,270,300);
 assert(samples[ZX300_GESTURE_LEFT]==1);
 /* Vertical reversal needs more travel than forward stepping. */
 reset();feed(0,true,200,200);feed(40,true,203,240);feed(50,true,202,245);
 feed(70,true,201,285);feed(80,true,200,310);
 feed(90,true,202,270);feed(100,true,198,305);feed(110,true,203,265);
 assert(samples[ZX300_GESTURE_DOWN]==2 && !samples[ZX300_GESTURE_UP]);
 feed(120,true,200,250);feed(140,true,200,210);end(160,200,210);
 assert(samples[ZX300_GESTURE_UP]==2 && !samples[ZX300_GESTURE_TAP]);
 /* Brief release chatter must not turn a tap into two taps. */
 reset();feed(0,true,200,300);feed(80,false,200,300);feed(90,true,202,301);end(120,202,301);
 assert(samples[ZX300_GESTURE_TAP]==1);
 /* A new contact at a distant row is not swallowed as release chatter. */
 reset();feed(0,true,200,100);feed(80,false,200,100);feed(90,true,200,400);end(180,200,400);
 assert(samples[ZX300_GESTURE_TAP]==2);
 /* Long press, contact noise shorter than 20 ms, clock wrap, and HOLD. */
 reset();feed(0,true,200,300);end(600,200,300);assert(samples[ZX300_GESTURE_HOLD]==1);
 reset();feed(0,true,200,300);end(10,200,300);assert(!samples[ZX300_GESTURE_TAP]);
 reset();feed(0xfffffff0u,true,200,300);end(100,200,300);assert(samples[ZX300_GESTURE_TAP]==1);
 reset();feed(0,true,200,300);zx300_gesture_sample(&g,true,200,300,100,false);end(120,200,300);
 assert(!samples[ZX300_GESTURE_TAP] && !samples[ZX300_GESTURE_HOLD]);
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'test.c').write_text(source)
            subprocess.run(['cc', '-std=c99', '-fsanitize=address,undefined',
                            '-I', str(ROOT / 'sources/astrapod/firmware/export'),
                            str(p / 'test.c'), '-o', str(p / 'test')], check=True)
            subprocess.run([str(p / 'test')], check=True)


if __name__ == '__main__':
    unittest.main()
