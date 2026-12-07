#!/usr/bin/env python3
"""Read a bounded qrc QML resource through the temporary local Qt probe.
Original resources remain local analysis material, not distributable assets.
"""
import argparse
import json
from pathlib import Path
import time
from sony_qt_query import query

HOLDER = '(function(){var c=swipeItem.parent.children;for(var i=0;i<c.length;i++)if(c[i].objectName==="ZX300ProbeData")return c[i];return null;})()'

def extract(url):
    if not url.startswith('qrc:/') or '..' in url or not url.endswith('.qml'):
        raise ValueError('Only explicit qrc QML resource paths are accepted')
    qml = 'import QtQuick 2.0; Item { objectName: "ZX300ProbeData"; visible: false; property string payload: ""; property bool done: false; property var request; }'
    query('(function(){var h='+HOLDER+';if(!h)h=Qt.createQmlObject('+json.dumps(qml)+',swipeItem.parent);h.done=false;h.payload="";var r=new XMLHttpRequest();h.request=r;r.onreadystatechange=function(){if(r.readyState===4){h.payload=r.responseText;h.done=true;}};r.open("GET",'+json.dumps(url)+');r.send();return true;})()')
    for _ in range(10):
        state=query('(function(){var h='+HOLDER+';return {done:h.done,size:h.payload.length};})()')
        if state['done']:break
        time.sleep(.1)
    else:raise RuntimeError('Resource read timed out')
    if not 0 < state['size'] <= 128*1024:raise ValueError('Empty or oversized resource')
    parts=[]
    for i in range(0,state['size'],700):
        parts.append(query('('+HOLDER+').payload.slice(%d,%d)'%(i,i+700)))
    return ''.join(parts)

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('url');p.add_argument('output',type=Path);a=p.parse_args()
    a.output.parent.mkdir(parents=True,exist_ok=True)
    data=extract(a.url);a.output.write_text(data)
    print(str(a.output)+': '+str(len(data))+' characters')
