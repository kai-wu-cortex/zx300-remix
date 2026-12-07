"""Exercise production CDN retry/Range handling against a local TLS fixture."""
import http.server, ssl, subprocess, tempfile, threading, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
DATA = bytes(range(256)) * 1024
class ResumeTests(unittest.TestCase):
 def test_interrupted_download_and_invalid_range(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)
   subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-keyout',str(p/'key.pem'),'-out',str(p/'ca.pem')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   counts={}; ranges={}
   class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
     key=self.path;counts[key]=counts.get(key,0)+1
     if key=='/busy':
      self.send_response(503);self.send_header('Content-Length','0');self.end_headers();return
     start=int(self.headers.get('Range','bytes=0-').split('=')[1].split('-')[0]);ranges.setdefault(key,[]).append(start)
     if counts[key]==1:
      self.send_response(200);self.send_header('Content-Length',str(len(DATA)));self.end_headers();self.wfile.write(DATA[:32768]);self.wfile.flush();self.close_connection=True;return
     status=200 if key=='/ignored' else 206
     self.send_response(status);self.send_header('Content-Length',str(len(DATA)-start))
     self.send_header('Content-Range',f'bytes {start+(1 if key=="/wrong" else 0)}-{len(DATA)-1}/{len(DATA)}')
     self.end_headers()
     try: self.wfile.write(DATA[start:])
     except (BrokenPipeError,ConnectionResetError,ssl.SSLError): pass
   server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
   ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(str(p/'ca.pem'),str(p/'key.pem'))
   server.socket=ctx.wrap_socket(server.socket,server_side=True)
   threading.Thread(target=server.serve_forever,daemon=True).start()
   source=(ROOT/'tools/pan/cloud_music.c').read_text()
   # Compile actual callbacks + fetch/retry functions, with only MD5 replaced by
   # a byte counter (full digest is independently enforced in cache_song).
   start=source.index('static volatile sig_atomic_t cancelled;')
   end=source.index('static cJSON *json_get')
   code='''#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <curl/curl.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include <signal.h>
#include <time.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <assert.h>
typedef size_t mbedtls_md5_context;
static int mbedtls_md5_update(mbedtls_md5_context *ctx,void *p,size_t n){(void)p;*ctx+=n;return 0;}
'''+source[start:end]+r'''
int main(int argc,char **argv){
 assert(argc==4);ui_mode=1;stream_mode=1;stream_total=262144;
 snprintf(stream_path,sizeof(stream_path),"%s/audio",argv[2]);snprintf(stream_state,sizeof(stream_state),"%s.state",stream_path);
 FILE *f=fopen(stream_path,"w+b");assert(f);assert(!ftruncate(fileno(f),stream_total));
 size_t hashed=0;struct sink s={.max=stream_total,.file=f,.md5=&hashed};
 assert(fetch_audio(argv[1],&s)==atoi(argv[3]));assert(hashed==s.size);
 if(atoi(argv[3]))assert(s.size==stream_total);else assert(s.size==(strstr(argv[1],"/busy")?0:32768));
 assert(!fflush(f));rewind(f);for(size_t i=0;i<s.size;i++)assert(fgetc(f)==(int)(i%256));
 assert(fclose(f)==0);return 0;
}
'''
   (p/'test.c').write_text(code)
   try:
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-deprecated-declarations','-fsanitize=address,undefined','-DCLOUD_HOST_TEST','-D_DARWIN_C_SOURCE',f'-DROOT="{td}"',f'-DACCOUNT="{td}/account"',str(p/'test.c'),'-lcurl','-o',str(p/'test')],check=True)
    for case in ('good','ignored','wrong','busy'):
     subprocess.run([str(p/'test'),f'https://localhost:{server.server_port}/{case}',td,'1' if case=='good' else '0'],check=True,capture_output=True,text=True,timeout=25)
     if case=='busy': self.assertEqual(counts['/busy'],5)
     else: self.assertEqual(ranges['/'+case],[0,32768])
   finally: server.shutdown();server.server_close()
if __name__=='__main__': unittest.main()
