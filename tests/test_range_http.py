"""Production downloader against local TLS: seek preemption and range rejection."""
import http.server,json,os,shlex,shutil,ssl,struct,subprocess,tempfile,threading,time,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=bytes(range(256))*2048+b'tail'
class RangeHTTP(unittest.TestCase):
 def test_out_of_order_download_and_rejected_responses(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);openssl=os.environ.get('OPENSSL','openssl')
   subprocess.run([openssl,'req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-keyout',str(p/'key.pem'),'-out',str(p/'ca.pem')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   requests={}
   class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def do_GET(self):
     case=self.path[1:];a,b=map(int,self.headers['Range'][6:].split('-'));requests.setdefault(case,[]).append((a,b))
     self.send_response(200 if case=='ignored' else 206)
     self.send_header('Content-Range',f'bytes {a+(case=="wrong")}-{b}/{len(DATA)}')
     self.send_header('Content-Length',str(b-a+1));self.end_headers()
     try:
      if case=='good' and len(requests[case])==1:
       self.wfile.write(DATA[:65536]);self.wfile.flush()
       # Simulate a decoder dragging from the beginning to the last section.
       tmp=p/'good.request.next';tmp.write_bytes(struct.pack('<III',0x3152585a,len(DATA),7*65536));os.replace(tmp,p/'good.request')
       # Deliver bounded chunks so progress callbacks can observe the demand
       # before localhost finishes the whole track in one buffered read.
       for offset in range(65536,b+1,32768):
        time.sleep(.1);self.wfile.write(DATA[offset:min(offset+32768,b+1)]);self.wfile.flush()
      else:self.wfile.write(DATA[a:b+1])
     except (BrokenPipeError,ConnectionResetError,ssl.SSLError):pass
   server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
   ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(p/'ca.pem',p/'key.pem');server.socket=ctx.wrap_socket(server.socket,server_side=True)
   threading.Thread(target=server.serve_forever,daemon=True).start()
   code=r'''#define _DEFAULT_SOURCE
#include <curl/curl.h>
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>
static volatile int cancelled;
static char stream_path[512];static bool last_download_retryable;static const char*err="";
static int publish_stream(size_t n,int status){(void)n;assert(status==0);return 1;}
#include "range_download.h"
int main(int argc,char**argv){
 assert(argc==4);snprintf(stream_path,sizeof(stream_path),"%s",argv[2]);FILE*f=fopen(stream_path,"w+b");assert(f);
 int ok=fetch_ranges(argv[1],f,524292);assert(ok==atoi(argv[3]));assert(!fclose(f));return 0;
}'''
   (p/'test.c').write_text(code)
   includes=['-I'+os.environ['CURL_INCLUDE']] if os.environ.get('CURL_INCLUDE') else []
   libraries=[os.environ['CURL_LIBRARY']] if os.environ.get('CURL_LIBRARY') else ['-lcurl']
   exe=p/('test.exe' if os.name=='nt' else 'test')
   try:
    subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c11','-O1','-UNDEBUG','-DCLOUD_HOST_TEST','-DROOT='+json.dumps(p.as_posix()),'-I'+str(ROOT/'tools/pan')]+includes+[str(p/'test.c')]+libraries+['-o',str(exe)],check=True)
    for case in ('good','ignored','wrong'):
     subprocess.run([str(exe),f'https://localhost:{server.server_port}/{case}',str(p/case),'1' if case=='good' else '0'],check=True,timeout=25)
    self.assertEqual((p/'good').read_bytes(),DATA)
    self.assertGreaterEqual(len(requests['good']),3)
    self.assertEqual(requests['good'][1][0],7*65536)
    self.assertLess(requests['good'][2][0],7*65536)
    self.assertEqual((p/'ignored').stat().st_size,0);self.assertEqual((p/'wrong').stat().st_size,0)
   finally:server.shutdown();server.server_close()
if __name__=='__main__':unittest.main()
