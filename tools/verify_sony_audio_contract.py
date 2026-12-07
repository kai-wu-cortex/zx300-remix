#!/usr/bin/env python3
"""Check bridge action signatures against the supplied firmware metaobject dump."""
import json
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def verify(catalog, source):
    classes = re.search(r'classes\[\] = \{(.*?)\};', source, re.S)
    names = re.findall(r'"(dmpapp::\w+)"', classes[1])
    actual = {c['class']: c for c in catalog['classes']}
    actions = re.findall(r'\{"([\w.]+)", classes\[(\d+)\], "(\w+)", (nullptr|"\w+"), "(\w+)"\}', source)
    errors = []
    for action, index, method, argument, result_type in actions:
        name = names[int(index)]
        expected = [] if argument == 'nullptr' else [argument.strip('"')]
        match = [m for m in actual.get(name, {}).get('methods', [])
                 if m['name'] == method and m['kind'] != 'signal'
                 and [a['type'] for a in m['arguments']] == expected
                 and m['return_type'] == result_type]
        if len(match) != 1:
            errors.append(action + ': missing/ambiguous original signature')
    if not actions: errors.append('no bridge actions parsed')
    return len(actions), errors

if __name__ == '__main__':
    catalog = json.loads((ROOT/'evidence/pcm-routing/sony-qt-audio.json').read_text())
    source = (ROOT/'bridge/sony-audio/sony_audio_adapter.cpp').read_text()
    count, errors = verify(catalog, source)
    print(json.dumps({'firmware_sha256': catalog['sha256'], 'actions_checked': count,
                      'errors': errors}, indent=2))
    raise SystemExit(bool(errors))
