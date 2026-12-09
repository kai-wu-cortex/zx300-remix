"""Execute the production inquiry-complete handler and watchdog policy."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
CC=shlex.split(os.environ.get('CC','cc'))
@unittest.skipUnless(shutil.which(CC[0]),'C compiler required')
class InquiryCompletion(unittest.TestCase):
 def test_completion_returns_before_watchdog_and_timeout_is_failure(self):
  source=(ROOT/'tools/pan/pan_client.c').read_text()
  handler=source.split('    case GAP_EVENT_INQUIRY_COMPLETE:',1)[1].split('    case HCI_EVENT_USER_CONFIRMATION_REQUEST:',1)[0]
  finish=source.split('static void finish(',1)[1].split('static void network_cleanup',1)[0]
  harness='''#include <assert.h>
#include <stdio.h>
#include <setjmp.h>
typedef int btstack_timer_source_t;
static int connect_mode,code;
static jmp_buf stopped;
static void done(int c){code=c;longjmp(stopped,1);}
#define exit done
static int gap_event_inquiry_complete_get_status(unsigned char*p){return p[2];}
static void finish('''+finish+'''
static void event(unsigned char*packet){switch(packet[0]){case 42:'''+handler+'''
default:break;}}
int main(void){unsigned char packet[]={42,1,0};code=-1;
 if(!setjmp(stopped)){event(packet);assert(0);}assert(code==0);
 packet[2]=5;if(!setjmp(stopped)){event(packet);assert(0);}assert(code==4);
 code=-1;connect_mode=1;event(packet);assert(code==-1);
 connect_mode=0;if(!setjmp(stopped)){finish(NULL);assert(0);}assert(code==4);
 connect_mode=1;if(!setjmp(stopped)){finish(NULL);assert(0);}assert(code==0);
 return 0;}
'''
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'scan.c').write_text(harness)
   exe=p/('scan.exe' if os.name=='nt' else 'scan')
   subprocess.run(CC+['-std=c11','-Wall','-Wextra','-Werror',str(p/'scan.c'),'-o',str(exe)],check=True)
   subprocess.run([str(exe)],check=True)
if __name__=='__main__':unittest.main()
