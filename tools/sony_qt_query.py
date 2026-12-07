#!/usr/bin/env python3
"""Local diagnostic query after the verified in-memory Qt probe is installed.
Does not install the probe, modify the firmware file, or claim audio readiness.
"""
import argparse
import json
from pathlib import Path
import shlex
import socket
import subprocess
import tempfile
import time
import uuid

def adb(*args):
    return subprocess.run(['adb', *args], check=True, capture_output=True,
                          text=True, timeout=12).stdout.strip()

def query(expression):
    tag = uuid.uuid4().hex
    marker = 'ZX300Q_' + tag + ':'
    prefix = '"ZX300Q_"+' + json.dumps(tag + ':')
    source = ('(function(){try{var v=(' + expression + ');return ' + prefix +
              '+JSON.stringify(v);}catch(e){return ' + prefix +
              '+JSON.stringify({error:String(e)});}})()')
    with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8') as f:
        f.write(source); f.flush()
        adb('push', f.name, '/tmp/js')
    adb('shell', 'chmod 644 /tmp/js')
    port = adb('forward', 'tcp:0', 'localfilesystem:/tmp/wampy.sock')
    try:
        with socket.create_connection(('127.0.0.1', int(port)), timeout=5) as s:
            s.sendall(bytes.fromhex('08051000'))
            reply = s.recv(4096)
            if reply != bytes.fromhex('08051000'):
                raise RuntimeError('Unexpected probe response: ' + reply.hex())
        deadline = time.monotonic() + 2
        matches = []
        while time.monotonic() < deadline:
            log = adb('shell', 'logcat -d -v brief | /system/xbin/busybox grep ' + shlex.quote(marker))
            matches = [line.split(marker, 1)[1] for line in log.splitlines() if marker in line]
            if matches:
                break
            time.sleep(0.05)
        if not matches:
            raise RuntimeError('No tagged Qt response; probe may be absent')
        return json.loads(matches[-1])
    finally:
        adb('forward', '--remove', 'tcp:'+port)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('expression', help='JS expression or @local-file containing one')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    expression = Path(args.expression[1:]).read_text() if args.expression.startswith('@') else args.expression
    result = query(expression)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output: args.output.write_text(rendered+'\n')
    print(rendered)
