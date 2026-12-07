"""Execute production QR completion with the real encoder, including VERIFY."""
import subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class QRCompletion(unittest.TestCase):
 def test_login_and_verification_complete(self):
  source=(ROOT/'sources/astrapod/apps-ipod/screens/cloud_music.c').read_text()
  function=source[source.index('static bool complete_qr('):source.index('static void task_completed(')]
  with tempfile.TemporaryDirectory() as td:
   code=r"""
#include <assert.h>
#include <string.h>
#include <stdbool.h>
#include <stdint.h>
#include "qrcodegen.h"
enum { LOGIN=10, VERIFY=12, SEARCHING=1 };
#define HZ 100
static uint8_t qr[qrcodegen_BUFFER_LEN_FOR_VERSION(10)];
static bool qr_active,verify_required;
static int qr_size,my_view;
static long qr_deadline,qr_poll_at,current_tick=500;
static char notice[160];
static const char *response;
static int result_line(char *s,int n){strlcpy(s,response,n);return strlen(s);}
"""
   main=r"""
int main(void){
 response="verify\thttp://192.168.44.2:12345/fixture-only/\n";
 assert(complete_qr(VERIFY,0));assert(qr_active&&qr_size>0&&verify_required&&my_view==5);
 assert(qr_deadline==current_tick+HZ*300&&qr_poll_at==current_tick+HZ*3);
 response="qr\thttps://music.163.com/login?codekey=fixture-only\n";
 assert(complete_qr(LOGIN,0));assert(qr_active&&!verify_required&&my_view==1);
 assert(complete_qr(VERIFY,0));assert(!qr_active&&qr_size==0&&*notice);
 response="verify\t\n";assert(complete_qr(VERIFY,0));assert(!qr_active&&*notice);
 response="verify\thttp://192.168.44.2/fixture";
 assert(complete_qr(VERIFY,1));assert(!qr_active);assert(!complete_qr(SEARCHING,0));
 return 0;
}
"""
   p=Path(td);(p/'test.c').write_text(code+function+main)
   subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I'+str(ROOT/'sources/astrapod/apps-ipod/ui'),str(p/'test.c'),str(ROOT/'sources/astrapod/apps-ipod/ui/qrcodegen.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)
if __name__=='__main__':unittest.main()
