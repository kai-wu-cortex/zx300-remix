"""Offline production-function regressions; no ledger, device, or ADB imports.

Run --base CHECKOUT --candidate installer/source_repair.py --bash BASH.
Using the base repair source as candidate reproduces the original plus-path bug.
"""
import argparse
import ast
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

DEFAULT_BASE=Path(__file__).resolve().parents[2]
if __name__=='__main__':
    parser=argparse.ArgumentParser(add_help=False)
    parser.add_argument('--base',default=DEFAULT_BASE,type=Path)
    parser.add_argument('--candidate',type=Path)
    parser.add_argument('--bash',default=shutil.which('bash'))
    CONFIG,remaining=parser.parse_known_args()
    sys.argv[:]=[sys.argv[0]]+remaining
else:
    CONFIG=SimpleNamespace(base=DEFAULT_BASE,candidate=None,bash=shutil.which('bash'))
CONFIG.base=CONFIG.base.absolute()
CONFIG.candidate=(CONFIG.candidate or CONFIG.base/'installer/source_repair.py').absolute()


def extract(path,names,namespace):
    tree=ast.parse(path.read_bytes(),filename=str(path))
    nodes=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in names]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),namespace)
    return namespace


obs=extract(CONFIG.base/'installer/source_lateboot_r3.py',{'need','safe_path'},{'re':re})
legacy=extract(CONFIG.base/'installer/portable_contract.py',{'need','token','hash_guard'},{'re':re})
observation=SimpleNamespace(safe_path=obs['safe_path'],need=obs['need'],CONTENTS_GUARD='CONTENTS_BOUND',read=lambda p:p.read_bytes())
SOURCE=extract(CONFIG.candidate,{'_first_records','_observed_hash_guard','live_guards'},
               {'re':re,'observation':observation,'validate':None})
U=SimpleNamespace(token=legacy['token'],hash_guard=legacy['hash_guard'],
                  source_engine=SimpleNamespace(PAN_IDLE='PAN_IDLE_BOUND',CATALOG_IDLE='CATALOG_IDLE_BOUND'))
DIGEST=hashlib.sha256(b'fixture').hexdigest()
BOOT='71eea3fa-3002-4048-bb11-9772496b6004'
PATHS=[
    '/contents/.wiliwili-zx300/lib/libstdc++.so.6',
    '/contents/.wiliwili-zx300/licenses/debian/libaom0_1.0.0.errata1-3+deb11u1ubuntu0.1_armhf.deb.copyright',
    '/contents/.wiliwili-zx300/licenses/debian/libasn1-8-heimdal_7.7.0+dfsg-1ubuntu1.4_armhf.deb.copyright',
    '/contents/.wiliwili-zx300/licenses/debian/libcdio-cdda2_10.2+2.0.0-1_armhf.deb.copyright',
    '/contents/.wiliwili-zx300/licenses/debian/libx264-155_2_3a0.155.2917+git0a84d98-2_armhf.deb.copyright',
    '/system/vendor/sony/plugins/platforms/libqeglfs.so',
    '/system/vendor/rockbox-zx300/source-0123456789abcdef/backup/0',
    '/data/zx300-remix-source-0123456789abcdef/pending',
]


class Paths(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.work=Path(self.tmp.name);self.validator=Mock()
        SOURCE['validate']=self.validator

    def guards(self,rows):
        raw=('ZXL-BEGIN fixture\n'+'\n'.join('|'.join(row) for row in rows)+'\nZXL-END fixture\n').encode()
        (self.work/'repair-preflight.bin').write_bytes(raw)
        return SOURCE['live_guards'](U,self.work,{},dict(repair_parent='0123456789abcdef',boot=BOOT))

    def test_real_path_classes_all_generate_strict_live_guards(self):
        rows=[('FILE' if i<6 else 'BACKUP' if i==6 else 'TRANSACTION',p,DIGEST,'7:755:0:2000:1') for i,p in enumerate(PATHS)]
        output=self.guards(rows)
        self.validator.assert_called_once()
        for _,p,d,s in rows:
            self.assertIn('test -f '+p,output)
            self.assertIn('test ! -L '+p,output)
            self.assertEqual(output.count('stat -c %s:%a:%u:%g:%h '+p+')" = '+s),2)
            self.assertIn('sha256sum '+p+' |',output)
            self.assertIn('= '+d,output)
        for guard in (BOOT,'CONTENTS_BOUND','PAN_IDLE_BOUND','CATALOG_IDLE_BOUND','/proc/swaps'):
            self.assertIn(guard,output)

    def test_existing_plain_guard_output_is_identical(self):
        for p in PATHS[5:]:
            output=self.guards([('FILE',p,DIGEST,'7:755:0:0:1')])
            self.assertIn(U.hash_guard(p,DIGEST),output)

    def test_generic_portable_contract_still_rejects_plus(self):
        for p in PATHS[:5]:
            with self.assertRaises(ValueError):U.hash_guard(p,DIGEST)

    def test_shell_syntax_and_traversal_never_emitted(self):
        bad=['relative/path','/a//b','/a/./b','/a/../b','/a/ab..cd','/a/b c','/a/b\tc','/a/b\nc',
             "/a/b'c",'/a/b"c','/a/b`c','/a/$(touch-x)','/a/b;c','/a/b|c','/a/b&c','/a/b>c',
             '/a/b<c','/a/b*c','/a/b?c','/a/b[c]','/a/b\\c','/a/b:c','/a/非ASCII']
        for p in bad:
            with self.subTest(path=p),self.assertRaises(ValueError):
                self.guards([('FILE',p,DIGEST,'7:755:0:0:1')])

    def test_bad_digest_never_emitted(self):
        for digest in ('a'*63,'A'*64,'0'*65,'0'*63+';','$(true)',None):
            with self.subTest(digest=digest),self.assertRaises((ValueError,TypeError)):
                if digest is None:SOURCE.get('_observed_hash_guard',lambda u,p,d:U.hash_guard(p,d))(U,PATHS[0],digest)
                else:self.guards([('FILE',PATHS[0],digest,'7:755:0:0:1')])

    def test_owner_mode_link_and_stat_format_stay_strict(self):
        for metadata in ('7:755:1:0:1','7:755:0:0:2','7:888:0:0:1','-1:755:0:0:1',
                         '7:755:0:0:1;true','7:755:0:x:1','7:755:0:0'):
            with self.subTest(metadata=metadata),self.assertRaises(ValueError):
                self.guards([('FILE',PATHS[0],DIGEST,metadata)])

    def test_complete_evidence_validation_runs_first(self):
        self.validator.side_effect=ValueError('proof mismatch')
        with self.assertRaisesRegex(ValueError,'proof mismatch'):
            SOURCE['live_guards'](U,self.work,{},dict(repair_parent='0123456789abcdef',boot=BOOT))
        self.assertFalse((self.work/'repair-preflight.bin').exists())

    @unittest.skipUnless(CONFIG.bash,'Bash is unavailable; non-shell guard tests still run')
    def test_real_shell_literal_plus_hash_pass_and_corruption_fails(self):
        path=self.work/'libstdc++.so.6';path.write_bytes(b'fixture')
        posix=(subprocess.run([CONFIG.bash,'-c','cygpath -u "$1"','fixture',str(path)],capture_output=True,text=True,check=True).stdout.strip()
               if os.name=='nt' else str(path))
        # Exercise the actual generated hash clause, with only the file location changed.
        guard=self.guards([('FILE',posix,DIGEST,'7:755:0:0:1')])
        line=next(x for x in guard.splitlines() if 'sha256sum ' in x)
        script='set -eu\nb() { "$@"; }\nB=b\n'+line+'\nprintf "HASH_PASSED\\n"\n'
        good=subprocess.run([CONFIG.bash,'-c',script],capture_output=True,text=True)
        self.assertEqual(good.returncode,0,good.stderr);self.assertEqual(good.stdout,'HASH_PASSED\n')
        path.write_bytes(b'changed')
        bad=subprocess.run([CONFIG.bash,'-c',script],capture_output=True,text=True)
        self.assertNotEqual(bad.returncode,0);self.assertNotIn('HASH_PASSED',bad.stdout)


if __name__=='__main__':unittest.main()
