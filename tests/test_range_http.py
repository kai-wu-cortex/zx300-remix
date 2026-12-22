"""Production downloader against local TLS: byte retries, seeks and range rejection."""
import http.server,json,os,shlex,ssl,struct,subprocess,tempfile,threading,time,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=bytes(range(256))*2048+b'tail'
class RangeHTTP(unittest.TestCase):
 def test_shared_deadline(self):
  with tempfile.TemporaryDirectory() as td:
   exe=Path(td)/('deadline.exe' if os.name=='nt' else 'deadline')
   includes=['-I'+os.environ['CURL_INCLUDE']] if os.environ.get('CURL_INCLUDE') else []
   subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c11','-O1','-UNDEBUG']+includes+[str(ROOT/'tools/pan/test_range_deadline.c'),'-o',str(exe)],check=True)
   subprocess.run([str(exe),str(Path(td)/'stream')],check=True,timeout=10)
 def test_out_of_order_download_and_rejected_responses(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);openssl=os.environ.get('OPENSSL','openssl')
   subprocess.run([openssl,'req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-keyout',str(p/'key.pem'),'-out',str(p/'ca.pem')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   requests={};cut=98304
   class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def handle(self):
     # A seek or a rejected response can close a write or an idle connection.
     try:super().handle()
     except (ConnectionError,ssl.SSLEOFError):pass
    def do_GET(self):
     case=self.path[1:];a,b=map(int,self.headers['Range'][6:].split('-'));requests.setdefault(case,[]).append((a,b))
     attempt=len(requests[case])
     interrupted=case in ('resume','seek','bad-retry') and attempt==1
     if case=='resume' and attempt==2:
      # A failed reconnect adds no bytes and must retain the partial block.
      self.send_response(503);self.send_header('Content-Length','0');self.end_headers();return
     start=65536 if case=='bad-retry' and attempt==2 else a+(case=='wrong')
     self.send_response(200 if case=='ignored' else 206)
     self.send_header('Content-Range',f'bytes {start}-{b}/{len(DATA)}')
     # A short body can also end cleanly as far as libcurl is concerned.
     size=1234 if case=='resume' and attempt==3 else b-a+1
     self.send_header('Content-Length',str(size));self.end_headers()
     if case=='pause' and attempt==1:
      # An active audio connection observes a pause after the first block.
      # Keep sending slowly until the client closes this transfer.
      self.wfile.write(DATA[:cut]);self.wfile.flush();time.sleep(.1)
      (p/'hold').write_bytes(b'')
      for offset in range(cut,b+1,16384):
       time.sleep(.1);self.wfile.write(DATA[offset:min(offset+16384,b+1)]);self.wfile.flush()
     elif interrupted:
      self.wfile.write(DATA[:cut]);self.wfile.flush();self.close_connection=True
     elif case=='good' and attempt==1:
      self.wfile.write(DATA[:65536]);self.wfile.flush()
      # Simulate a decoder dragging from the beginning to the last section.
      tmp=p/'good.request.next';tmp.write_bytes(struct.pack('<III',0x3152585a,len(DATA),7*65536));os.replace(tmp,p/'good.request')
      # Deliver bounded chunks so progress callbacks can observe the demand
      # before localhost finishes the whole track in one buffered read.
      for offset in range(65536,b+1,32768):
       time.sleep(.1);self.wfile.write(DATA[offset:min(offset+32768,b+1)]);self.wfile.flush()
     else:self.wfile.write(DATA[a:a+size])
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
#include "../native-cloud/stream_ranges.h"
static unsigned published,demand,pauses;
static int publish_stream(size_t n,int status){
 assert(status==0&&(n%STREAM_BLOCK==0||n==524292));published=(unsigned)n;return 1;
}
/* Inject a decoder request in the first backoff, without timing races. */
static void retry_pause(unsigned usec){
 (void)usec;
 if(!demand){
  const char *hold=getenv("ZX300_STREAM_PAUSE");
  assert(hold&&published>=STREAM_BLOCK&&!pauses++);
  assert(!unlink(hold));return;
 }
 struct stream_ranges m;
 assert(published==STREAM_BLOCK&&ranges_load(stream_path,524292,&m)==1);
 assert(ranges_end(&m,0)==STREAM_BLOCK&&!ranges_has(&m,STREAM_BLOCK));
 if(!pauses++)assert(ranges_request(stream_path,524292,demand));
}
#define usleep retry_pause
#include "range_download.h"
int main(int argc,char**argv){
 assert(argc==5);demand=(unsigned)atoi(argv[4]);snprintf(stream_path,sizeof(stream_path),"%s",argv[2]);FILE*f=fopen(stream_path,"w+b");assert(f);
 int ok=fetch_ranges(argv[1],f,524292);assert(ok==atoi(argv[3]));assert(!fclose(f));
 if(ok)assert(published==524292);
 if(!demand||demand==3*STREAM_BLOCK)assert(pauses==1);
 return 0;
}'''
   (p/'test.c').write_text(code)
   includes=['-I'+os.environ['CURL_INCLUDE']] if os.environ.get('CURL_INCLUDE') else []
   libraries=[os.environ['CURL_LIBRARY']] if os.environ.get('CURL_LIBRARY') else ['-lcurl']
   exe=p/('test.exe' if os.name=='nt' else 'test')
   try:
    subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c11','-O1','-UNDEBUG','-DCLOUD_HOST_TEST','-DROOT='+json.dumps(p.as_posix()),'-I'+str(ROOT/'tools/pan')]+includes+[str(p/'test.c')]+libraries+['-o',str(exe)],check=True)
    for case in ('good','ignored','wrong','resume','seek','bad-retry','pause'):
     success=case in ('good','resume','seek','pause')
     demand=0 if case=='pause' else 3*65536 if case=='seek' else 65536
     env=dict(os.environ,ZX300_STREAM_PAUSE=str(p/'hold') if case=='pause' else '')
     subprocess.run([str(exe),f'https://localhost:{server.server_port}/{case}',str(p/case),str(int(success)),str(demand)],env=env,check=True,timeout=25)
     if success:self.assertEqual((p/case).read_bytes(),DATA)
    self.assertEqual(requests['resume'],[(s,len(DATA)-1) for s in (0,cut,cut,cut+1234)])
    self.assertEqual(requests['seek'][1][0],3*65536)
    self.assertEqual(len(requests['pause']),2)
    self.assertGreaterEqual(requests['pause'][1][0],cut)
    self.assertLess(requests['pause'][1][0],len(DATA))
    self.assertEqual(requests['bad-retry'],[(0,len(DATA)-1),(cut,len(DATA)-1)])
    self.assertEqual((p/'bad-retry').read_bytes(),DATA[:cut])
    self.assertGreaterEqual(len(requests['good']),3)
    self.assertEqual(requests['good'][1][0],7*65536)
    self.assertLess(requests['good'][2][0],7*65536)
    self.assertEqual((p/'ignored').stat().st_size,0);self.assertEqual((p/'wrong').stat().st_size,0)
   finally:server.shutdown();server.server_close()
if __name__=='__main__':unittest.main()
