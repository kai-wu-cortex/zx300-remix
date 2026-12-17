#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Opt-in Wiliwili-neighbour launcher. No game logic is embedded in main UI."""
import hashlib,json,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
MARK='ZX300_GAME_HUB_V1_BEGIN'

def patch_entry(q):
    if MARK in q:raise ValueError('Game hub already installed')
    for name in ('ZX300SonyWiliEntry','property int librarySlot:', 'property var libraryPager', 'property var homeItem', 'property var rootItem','property var nativeApp','function placeInLibrary(home)'):
        if name not in q:raise ValueError('Unknown Wiliwili layout: '+name)
    if q.count('function uninstall(){')!=1 or not q.rstrip().endswith('}'):raise ValueError('Unknown cleanup hook')
    q=q.replace('function uninstall(){','function uninstall(){if(mergeOpen)mergeClose();',1)
    p=q.rfind('}')
    return q[:p]+(HERE/'launcher.qmlpart').read_text(encoding='utf-8')+'\n'+q[p:]

def patch_bundle(src):
    ms=list(re.finditer(r'var\s+w\s*=\s*Qt\.createQmlObject\(\s*',src))
    if len(ms)!=1:raise ValueError('Wiliwili bundle constructor not unique')
    m=ms[0];q,n=json.JSONDecoder().raw_decode(src[m.end():])
    if not isinstance(q,str) or not re.match(r'\s*,\s*root\s*,',src[m.end()+n:]):raise ValueError('Unknown bundle')
    out=src[:m.end()]+json.dumps(patch_entry(q),ensure_ascii=True)+src[m.end()+n:]
    fm=list(re.finditer(r'var fingerprint="([0-9a-f]{64})";',out))
    if len(fm)!=1:raise ValueError('Unknown bundle fingerprint')
    a,b=fm[0].span(1);normalized=out[:a]+'__ZX300_SHELL_SHA256__'+out[b:]
    return normalized.replace('__ZX300_SHELL_SHA256__',hashlib.sha256(normalized.encode()).hexdigest(),1)

if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Usage: patch_entry.py SOURCE.qml|SOURCE.js OUTPUT')
    src=Path(sys.argv[1]);s=src.read_text(encoding='utf-8')
    Path(sys.argv[2]).write_text(patch_bundle(s) if src.suffix=='.js' else patch_entry(s),encoding='utf-8')
