"""Compile the production EAPI builder and check its encrypted wire payload."""
import hashlib,json,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class QualityRequest(unittest.TestCase):
 def test_encrypted_payloads(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);dep=ROOT/'build/audio-test-deps'
   source='#define CLOUD_HOST_TEST\n#define main cloud_main\n#include "'+(ROOT/'tools/pan/cloud_music.c').as_posix()+'"\n#undef main\n#include <assert.h>\nint main(int argc,char**argv){assert(argc==2);cJSON*p=quality_payload("123",argv[1]);if(!p)return 2;char*j=cJSON_PrintUnformatted(p),*wire=quality_params(j);assert(wire);puts(j);puts(wire);free(wire);free(j);cJSON_Delete(p);return 0;}\n'
   (p/'test.c').write_text(source)
   subprocess.run(['cc','-std=c11','-O1','-I'+str(dep),str(p/'test.c'),str(dep/'cJSON.c'),'-lcurl','-lmbedtls','-lmbedx509','-lmbedcrypto','-lm','-o',str(p/'test')],check=True)
   for level in ('standard','exhigh','lossless','hires','jyeffect','sky','jymaster','vivid'):
    raw,wire=subprocess.check_output([str(p/'test'),level],text=True).splitlines();payload=json.loads(raw)
    self.assertEqual(payload['ids'],[123]);self.assertEqual(payload['level'],level);self.assertEqual(payload['encodeType'],'flac');self.assertEqual(payload.get('immerseType'),'c51' if level=='sky' else None)
    decrypted=subprocess.check_output(['openssl','enc','-d','-aes-128-ecb','-K',b'e82ckenh8dichen8'.hex()],input=bytes.fromhex(wire.removeprefix('params='))).decode()
    path='/api/song/enhance/player/url/v1';digest=hashlib.md5(f'nobody{path}use{raw}md5forencrypt'.encode()).hexdigest()
    self.assertEqual(decrypted,f'{path}-36cd479b6b5-{raw}-36cd479b6b5-{digest}')
   self.assertEqual(subprocess.run([str(p/'test'),'../hires']).returncode,2)
if __name__=='__main__':unittest.main()
