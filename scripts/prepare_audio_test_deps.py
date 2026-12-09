#!/usr/bin/env python3
"""Fetch pinned cJSON and extract the authored QR/hotkey additions for tests."""
import hashlib
import json
from pathlib import Path
import urllib.request
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/audio-test-deps'
def main():
 OUT.mkdir(parents=True,exist_ok=True)
 pin=json.loads((ROOT/'tools/pan/dependencies.json').read_text())['cJSON']
 for name,sha in pin['files'].items():
  path=OUT/name
  if not path.exists():
   with urllib.request.urlopen(pin['base_url']+name,timeout=60) as r:data=r.read()
   if hashlib.sha256(data).hexdigest()!=sha:raise ValueError('cJSON checksum mismatch')
   path.write_bytes(data)
  if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:raise ValueError('Cached cJSON checksum mismatch')
 lock=json.loads((ROOT/'upstream.lock.json').read_text())['astrapod']
 patch=(ROOT/lock['patch']).read_bytes()
 if hashlib.sha256(patch).hexdigest()!=lock['patch_sha256']:raise ValueError('Patch checksum mismatch')
 text=patch.decode()
 for name in ('apps-ipod/ui/qrcodegen.c','apps-ipod/ui/qrcodegen.h'):
  block=text.split('diff --git a/'+name+' b/'+name+'\n',1)[1].split('\ndiff --git ',1)[0]
  if 'new file mode' not in block:raise ValueError('Expected complete new source')
  code='\n'.join(s[1:] for s in block.splitlines() if s.startswith('+') and not s.startswith('+++'))+'\n'
  (OUT/Path(name).name).write_text(code,encoding='utf-8',newline='\n')
if __name__=='__main__':main()
