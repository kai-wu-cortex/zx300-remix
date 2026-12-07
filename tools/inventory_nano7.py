#!/usr/bin/env python3
"""Verify the official nano 7 input and inventory decoded local UI resources."""
import argparse, hashlib, json, struct, zipfile
from collections import Counter
from pathlib import Path
from extract_silver_images import records

URL='https://appldnld.apple.com/ipod/sbml/osx/bundles/031-59796-20160525-8E6A5D46-21FF-11E6-89D1-C5D3662719FC/iPod_1.1.2_39A10023.ipsw'
EXPECTED='960d570aa073f278f21b2c99d1aa3601ef136539353492b71cc71f462870a252'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path);a=p.parse_args();root=a.directory
    ipsw=root/'iPod_1.1.2_39A10023.ipsw'
    if sha(ipsw)!=EXPECTED:raise ValueError('Unexpected IPSW SHA-256')
    with zipfile.ZipFile(ipsw) as z:
        if z.testzip() is not None:raise ValueError('ZIP CRC failed')
        for name in ['Firmware.MSE','N31.bootloader.rb3']:
            if hashlib.sha256(z.read(name)).hexdigest()!=sha(root/name):raise ValueError('Extracted input changed')
        (root/'manifest.plist').write_bytes(z.read('manifest.plist'))
    extracted=json.loads((root/'resources/extraction-manifest.json').read_text())
    for e in extracted['files']:
        path=root/'resources'/e['path']
        if path.stat().st_size!=e['size'] or sha(path)!=e['sha256']:raise ValueError('Resource changed: '+e['path'])
    db=root/'resources/Resources/UI/SilverDB.zh_CN.LE.bin'
    layout=[]
    for section,ident,raw in records(db.read_bytes()):
        if section=='VLyt':
            # Preserve raw layout words; their coordinates/constraints are not
            # yet fully understood. Do not turn heuristic guesses into facts.
            n=len(raw)//4
            layout.append(dict(resource_id=f'{ident:08x}',size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
                               words_le=list(struct.unpack_from('<'+str(n)+'I',raw)),tail_hex=raw[n*4:].hex()))
    (root/'layout-raw.json').write_text(json.dumps(dict(format='VLyt raw words; semantics not recovered',entries=layout),indent=2)+'\n')
    images=json.loads((root/'images/manifest.json').read_text())
    analysis=json.loads((root/'ui-analysis.json').read_text())
    font_files=[e['path'] for e in extracted['files'] if '/Fonts/' in e['path']]
    report=dict(version='1.1.2',build='39A10023',model='iPod nano 7 (2015 refresh)',source_url=URL,
                ipsw_sha256=EXPECTED,zip_crc_valid=True,apple_signature_verified=False,
                mse_sha256=sha(root/'Firmware.MSE'),resource_files=len(extracted['files']),
                resource_sha256_verified=True,bitmap_status=images['counts'],
                chinese_strings=analysis['strings']['count'],layout_records=len(layout),fonts=font_files,
                img1_images=analysis['images'],decryption_performed=False,
                boundary='RSRC IMG1 format 4 is plaintext. OSOS and other IMG1 format 3 bodies remain encrypted. Hardware AES route requires a matching nano device; no key recovered.',
                references=['https://github.com/nfzerox/ipod_theme',
                            'https://github.com/freemyipod/wInd3x',
                            'https://github.com/spotlightishere/silverutil',
                            'https://github.com/olievans123/nano7-untethered'])
    (root/'analysis-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ['resource_files','bitmap_status','chinese_strings','layout_records','decryption_performed']},ensure_ascii=False))
if __name__=='__main__':main()
