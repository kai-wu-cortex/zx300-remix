"""Run actual generated shell on synthetic local files; never uses adb.

Unix mode/uid/gid are an explicit metadata model because this host is Windows.
Copy, rename, SHA checks, shell errexit and transaction recovery run as real Bash.
"""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
import test_retained_repair as parent
U=None
ID='abcdef1234567890'
SHA=lambda b:hashlib.sha256(b).hexdigest()
from test_runtime import CONFIG
SHELL=CONFIG.bash
if not SHELL:raise ValueError('Pass --bash for the shell suite')
source=(CONFIG.base/'installer/tests/test_source_reconcile_engine.py').read_text()
BB=next(ast.literal_eval(n.value) for n in ast.parse(source).body if isinstance(n,ast.Assign) and
        any(isinstance(t,ast.Name) and t.id=='BB' for t in n.targets))
BB=BB.replace('zx300-remix-restore-','zx300-remix-source-')
BB=BB.replace('bb() {',r'''
groupfile() { printf 'group-meta/%s' "${1#./}"; }
groupget() { local m=$(groupfile "$1"); if test -f "$m"; then cat "$m"; else echo 0; fi; }
groupset() { local m=$(groupfile "$1"); command mkdir -p "${m%/*}"; printf '%s\n' "$2" > "$m"; }
bb() {''')
BB=BB.replace('    %s:%a:%u:%h)',
    '    %s:%a:%u:%g:%h) printf \'%s:%s:0:%s:1\\n\' "$(stat -c %s "$3")" "$(modeget "$3")" "$(groupget "$3")";;\n    %s:%a:%u:%h)')
BB=BB.replace('  chmod) modeset "$2" "$1";;',
    '  chown) test "$1" = 0:2000 || return 98; groupset "$2" 2000;;\n  chmod) modeset "$2" "$1";;')
BB=BB.replace('if test "$preserve" = 1; then modeset "$2" "$(modeget "$1")"; else modeset "$2" 600; fi;;',
    'if test "$preserve" = 1; then modeset "$2" "$(modeget "$1")"; groupset "$2" "$(groupget "$1")"; else modeset "$2" 600; groupset "$2" 0; fi;;')
BB=BB.replace('./device/system/vendor/rockbox-zx300/launcher; then',
    './device/system/vendor/rockbox-zx300/firmware-verify.sh; then')
BB=BB.replace('local m=$(modeget "$1")\n   command mv', 'local m=$(modeget "$1"); local g=$(groupget "$1")\n   command mv')
BB=BB.replace('modeset "$2" "$m";;', 'modeset "$2" "$m"; groupset "$2" "$g";;')
BB=BB.replace('    %d) echo 1;;','    %d|%i|%d:%i) stat -c "$2" "$3";;')
BB=BB.replace('    %s:%a:%u:%g:%h) printf',
    '    %d:%i:%s:%a:%u:%g:%h) printf \'%s:%s:%s:0:%s:%s\\n\' "$(stat -c %d:%i:%s "$3")" "$(modeget "$3")" "0" "$(groupget "$3")" "$(stat -c %h "$3")";;\n    %s:%a:%u:%g:%h) printf')
# Replace the composite case explicitly: all inode/link facts are real host FS.
BB=BB.replace("printf '%s:%s:%s:0:%s:%s\\n'", "printf '%s:%s:%s:%s:%s\\n'")
BB=BB.replace("printf '%s:%s:0:%s:1\\n'", "printf '%s:%s:0:%s:%s\\n'")
BB=BB.replace('"$(groupget "$3")";;','"$(groupget "$3")" "$(stat -c %h "$3")";;')
BB=BB.replace('  chmod) modeset',
    '  ln) command ln "$1" "$2" || return $?; modeset "$2" "$(modeget "$1")"; groupset "$2" "$(groupget "$1")";;\n'
    '  rm) command rm "$@";;\n  chmod) modeset')
BB=BB.replace('   echo "$2" >> remounts',
    '   echo "$2" >> remounts\n'
    '   if test "$2" = remount,ro; then\n'
    '    test ! -e force-ro-fail || return 97\n'
    '    while read -r inode; do find ./device/system -type f -printf \'%D:%i\\n\' | grep -Fqx "$inode" || return 97; done < mapped-inodes\n'
    '   fi')


@unittest.skipUnless(Path(SHELL).exists(),'requires Bash')
class Engine(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.device=self.root/'device'
        stage,private,tx=U.paths(ID)
        self.stage,self.private,self.tx=[self.device/p[1:] for p in (stage,private,tx)]
        self.enabled=self.device/'data/rockbox-zx300/enabled';self.saved=self.private/'enabled.saved'
        self.mounts=self.device/'proc/mounts'
        paths=U.source_platform.paths(U.ENTRY_PATHS)
        self.before=[('before%d'%i).encode() for i in range(8)]
        self.after=[('after%d'%i).encode() for i in range(8)]
        self.before[-1]=b''.join((SHA(self.before[i])+'  ./device/'+p+'\n').encode()
            for i,p in enumerate(paths[:-1]) if p!=U.source_platform.PATH)
        self.after[-1]=b''.join((SHA(self.after[i])+'  ./device/'+p+'\n').encode() for i,p in enumerate(paths[:-1]))
        extra=(SHA(b'keep')+'  ./device/system/vendor/rockbox-zx300/untouched\n').encode()
        self.before[-1]+=extra;self.after[-1]+=extra
        modes=[0o755,0o755,0o644,0o755,0o755,0o755,0o755,0o644]
        self.rows=[dict(path=p,before=SHA(a),before_size=len(a),before_mode=m,after=SHA(b),size=len(b),mode=m)
            for p,a,b,m in zip(paths,self.before,self.after,modes)]
        for name,data in [('contents/.zx300-native-update.lock',b''),('data/zx300-remix-first.lock',b''),
            ('tmp/zx300-launcher.lock',b''),('proc/asound/card0/pcm0p/sub0/status',b'closed\n'),
            ('proc/asound/card0/pcm4p/sub0/status',b'closed\n'),
            ('sys/class/android_usb/android0/f_mass_storage/lun/file',b''),
            ('proc/mounts',b'/emmc@android ./device/system ext4 ro,noatime\n'),
            (private[1:]+'/pending',b'pending'),('data/rockbox-zx300/enabled',b'marker'),
            ('system/vendor/rockbox-zx300/untouched',b'keep'),
            ('data/zx300-remix-source-old/result',b'old receipt')]:self.put(name,data)
        for i,row in enumerate(self.rows):
            self.put(row['path'],self.before[i],row['before_mode'],2000 if i==5 else 0)
            self.put(stage[1:]+'/new/'+row['path'],self.after[i])
        inode=subprocess.check_output([SHELL,'-c','stat -c %d:%i device/'+U.source_platform.PATH],cwd=self.root,text=True).strip()
        device_number,inode_number=map(int,inode.split(':'))
        (self.root/'mapped-inodes').write_bytes((inode+'\n').encode())
        self.transition=dict(schema=U.source_platform.TRANSITION,id=ID,path=U.source_platform.PATH,
            before=dict(sha256=SHA(self.before[5]),size=len(self.before[5]),mode=0o755,uid=0,gid=2000,nlink=1),
            after=dict(sha256=SHA(self.after[5]),size=len(self.after[5]),mode=0o755,uid=0,gid=2000,nlink=2),
            retained=dict(schema=U.source_retained.POLICY,device=device_number,inode=inode_number))

    def metadata(self,p,kind):return self.root/(kind+'-meta')/p.relative_to(self.root)
    def put(self,name,data,mode=0o600,gid=0):
        p=self.device/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
        for kind,value in [('mode','%o'%mode),('group',str(gid))]:
            q=self.metadata(p,kind);q.parent.mkdir(parents=True,exist_ok=True);q.write_text(value+'\n')
        return p
    def launch(self):
        self.put('proc/4242/exe',self.before[3]);self.put('proc/4242/stat',b'4242 (launcher) S '+b'0 '*18+b'1234\n')
        self.put('tmp/zx300-launcher.pid',b'4242\n')
        (self.root/'exe-path').write_text('./device/'+self.rows[3]['path']+'\n');(self.root/'running').write_text('4242\n')
    def archived(self,phase='committed'):
        # Seed an old on-disk transaction directly; no forward engine exists.
        tx=self.tx.relative_to(self.device)
        self.tx.mkdir(parents=True)
        if phase!='committed':
            self.enabled.rename(self.saved)
            if phase=='prewrite':return
        self.put(tx/'state',(phase+'\n').encode())
        self.put(tx/'engine-id',(U.source_retained.engine_id(self.rows)+'\n').encode())
        plugin=self.device/U.source_platform.PATH
        old=self.tx/'platform-original.inode';new=self.tx/'platform-candidate.inode'
        plugin.rename(old)
        for i,row in enumerate(self.rows):
            gid=2000 if i==5 else 0
            self.put(tx/'backup'/str(i),self.before[i],row['before_mode'],gid)
            if phase=='committed' or i<=5:self.put(row['path'],self.after[i],row['mode'],gid)
        new.hardlink_to(plugin)
        for inode in (old,new):
            for kind in ('mode','group'):
                self.metadata(inode,kind).write_bytes(self.metadata(plugin,kind).read_bytes())
        candidate=subprocess.check_output([SHELL,'-c','stat -c %d:%i device/'+U.source_platform.PATH],cwd=self.root,text=True).strip()
        with (self.root/'mapped-inodes').open('ab') as f:f.write((candidate+'\n').encode())
        record=U.source_retained.record_bytes(ID,SHA(b'pending'),self.rows,self.transition,*map(int,candidate.split(':')))
        self.put(tx/U.source_retained.LOCAL,record)

    def execute(self,rollback=True,guards='test -f locks'):
        code=U.source_platform.engine(U,dict(id=ID,rows=self.rows,pending=SHA(b'pending'),platform_transition=self.transition),guards,rollback).decode()
        code=code.replace('B=/system/xbin/busybox','B=bb')
        code=re.sub(r'(?<![\w.$/-])/(system|contents|tmp|sys|proc|data)\b',r'./device/\1',code)
        code=code.replace('ROOT=\n','ROOT=./device\n').replace('cd /;',':;')
        code=BB+code.replace("$B sh -s <<'ZX_ENGINE_EOF'\n","bash -s <<'ZX_ENGINE_EOF'\n"+BB)
        if '--trace' in sys.argv:code=code.replace('set -eu','set -eux')
        # Git Bash on Windows spawns a process for each simulated applet.
        # Only the local fixture gets extra time. Device deadlines are unchanged.
        p=subprocess.run([SHELL,'-s'],input=code,text=True,cwd=self.root,capture_output=True,
                         timeout=450 if sys.platform=='win32' else 90)
        if '--trace' in sys.argv and p.returncode:
            with (HERE/'retained-engine-trace-r2.txt').open('x',encoding='utf-8') as report:report.write(p.stderr)
        self.assertNotIn('Unexpected applet',p.stderr)
        return p
    def assert_files(self,side):
        for i,row in enumerate(self.rows):
            p=self.device/row['path'];self.assertEqual(p.read_bytes(),(self.before if side=='before' else self.after)[i])
            self.assertEqual(int(self.metadata(p,'mode').read_text(),8),row['before_mode' if side=='before' else 'mode'])
            self.assertEqual(int(self.metadata(p,'group').read_text()),2000 if i==5 else 0)
        self.assertEqual((self.device/'data/zx300-remix-source-old/result').read_bytes(),b'old receipt')
    def assert_enabled(self):
        self.assertIn(' ext4 ro,',self.mounts.read_text());self.assertFalse(self.saved.exists())
        self.assertEqual(self.enabled.read_bytes(),b'marker')
    def test_rollback_preserves_plugin_group_and_evidence(self):
        self.archived()
        self.assert_files('after');self.assert_enabled()
        self.assertEqual(int(self.metadata(self.tx/'backup/5','group').read_text()),2000)
        self.stage.rename(self.stage.with_name('retained-stage'));p=self.execute(True)
        self.assertEqual(p.returncode,0,p.stderr);self.assertIn('SOURCE_ROLLED_BACK',p.stdout)
        self.assert_files('before');self.assert_enabled();self.assertEqual(self.execute(True).returncode,0)
    def test_new_platform_write_is_retired(self):
        with self.assertRaisesRegex(ValueError,'rollback-only'):self.execute(False)
        with self.assertRaises(ValueError):
            U.source_platform_engine.generate(ID,self.rows,'true',SHA(b'pending'),transition=self.transition)
        self.assertFalse(self.tx.exists());self.assert_files('before');self.assert_enabled()

    def test_interrupted_plugin_write_and_corrupt_backup_gid(self):
        self.archived('writing')
        self.assertEqual((self.tx/'state').read_text().strip(),'writing');self.assertTrue(self.saved.exists())
        self.assertEqual((self.device/U.source_platform.PATH).read_bytes(),self.after[5])
        self.mounts.write_text('/emmc@android ./device/system ext4 ro,noatime\n')
        self.stage.rename(self.stage.with_name('retained-stage'))
        self.metadata(self.tx/'backup/5','group').write_text('0\n')
        self.assertNotEqual(self.execute(True).returncode,0);self.assertTrue(self.saved.exists());self.assertFalse(self.enabled.exists())
        self.metadata(self.tx/'backup/5','group').write_text('2000\n')
        p=self.execute(True);self.assertEqual(p.returncode,0,p.stderr);self.assert_files('before');self.assert_enabled()
    def test_prewrite_interruption_returns_before_without_fabricating_commit(self):
        self.archived('prewrite');self.assertFalse((self.tx/'state').exists())
        self.mounts.write_text('/emmc@android ./device/system ext4 ro,noatime\n')
        self.stage.rename(self.stage.with_name('retained-stage'))
        p=self.execute(True);self.assertEqual(p.returncode,0,p.stderr)
        self.assertFalse((self.tx/'state').exists());self.assert_files('before');self.assert_enabled()
    def test_foreign_file_blocks_rollback_before_any_restore(self):
        self.archived()
        p=self.device/U.source_platform.PATH;p.write_bytes(b'foreign')
        result=self.execute(True);self.assertNotEqual(result.returncode,0)
        self.assertEqual((self.tx/'state').read_text().strip(),'committed')
        self.assertEqual((self.device/self.rows[0]['path']).read_bytes(),self.after[0]);self.assertEqual(p.read_bytes(),b'foreign')
    def test_complete_inventory_failure_retains_disabled_marker(self):
        self.archived()
        self.put('system/vendor/rockbox-zx300/untouched',b'foreign')
        result=self.execute();self.assertNotEqual(result.returncode,0)
        self.assertEqual((self.tx/'state').read_text().strip(),'rolled-back')
        self.assert_files('before');self.assertTrue(self.saved.exists());self.assertFalse(self.enabled.exists())
        self.assertIn(' ext4 ro,',self.mounts.read_text())
    def test_idle_lock_and_metadata_blocks_before_writes(self):
        self.archived('writing')
        for name in ['running-client','running-client-audio','running-sony-stream-catalog-reader','running-sony-catalog-indexer','locked-7','locked-6']:
            p=self.root/name;p.touch();self.assertNotEqual(self.execute().returncode,0);p.unlink()
            self.assertTrue(self.saved.exists());self.assertFalse((self.root/'signals').exists())
        group=self.metadata(self.device/U.source_platform.PATH,'group');group.write_text('0\n')
        self.assertNotEqual(self.execute().returncode,0);group.write_text('2000\n')
        self.assertNotEqual(self.execute(guards='false\ntrue').returncode,0)
        for name in ['proc/asound/card0/pcm4p/sub0/status','sys/class/android_usb/android0/f_mass_storage/lun/file']:
            p=self.device/name;old=p.read_bytes();p.write_bytes(b'busy\n')
            self.assertNotEqual(self.execute().returncode,0);p.write_bytes(old)
        self.assertTrue(self.saved.exists());self.assertEqual((self.tx/'state').read_bytes(),b'writing\n')
    def test_generator_rejects_other_path_or_plugin_metadata(self):
        for rows,transition in [(self.rows[:-1],self.transition),
            (self.rows[:5]+[dict(self.rows[5],path='system/vendor/sony/lib/other.so')]+self.rows[6:],self.transition),
            (self.rows[:5]+[dict(self.rows[5],before=None)]+self.rows[6:],self.transition),
            (self.rows,dict(self.transition,before=dict(self.transition['before'],gid=0))),
            (self.rows[:5]+[dict(self.rows[5],mode=0o644)]+self.rows[6:],self.transition)]:
            with self.assertRaises(ValueError):U.source_platform_engine.generate(ID,rows,'true',SHA(b'pending'),rollback=True,transition=transition)

    def test_current_guard_tracks_prewrite_mixed_and_foreign_engine(self):
        previous=dict(profile=dict(normal={U.source_platform.ABS:SHA(self.before[5])}))
        transition=dict(self.transition,profile=SHA(U.canonical(previous['profile'])),parent_sources=SHA(U.canonical([])),
            source_commit='a'*40,source_tree='b'*40,build='c'*64)
        meta=dict(id=ID,rows=self.rows,pending=SHA(b'pending'),platform_transition=transition,sources=[],
            layout=U.source_platform.LAYOUT,source_schema=4,repair_parent='d'*16,commit='a'*40)
        def guard(rollback):
            code='set -eu\nB=bb\n'+U.source_platform.current_guard(U,previous,meta,rollback)
            code=re.sub(r'(?<![\w.$/-])/(system|contents|tmp|sys|proc|data)\b',r'./device/\1',code)
            return subprocess.run([SHELL,'-s'],input=BB+code,text=True,cwd=self.root,capture_output=True,timeout=30)
        self.assertEqual(guard(False).returncode,0)
        self.archived('writing')
        self.assertNotEqual(guard(False).returncode,0)
        self.assertEqual(guard(True).returncode,0)
        self.metadata(self.device/U.source_platform.PATH,'group').write_text('0\n')
        self.assertNotEqual(guard(True).returncode,0)
        self.metadata(self.device/U.source_platform.PATH,'group').write_text('2000\n')
        (self.tx/'engine-id').write_bytes(b'foreign\n')
        self.assertNotEqual(guard(True).returncode,0)


if __name__=='__main__':
    names=['source_retained','source_verify','source_platform','platform_elf','source_platform_transaction','source_platform_engine',
           'source_lateboot_r3','source_repair','source_upgrade']
    with parent.base.control.runtime() as original:
        saved={name:sys.modules.get(name) for name in names}
        try:
            manifest=json.loads((parent.OVER/'manifest.json').read_bytes())
            for name,digest in manifest['outputs'].items():
                if original.sha((parent.OVER/name).read_bytes())!=digest:raise ValueError('Changed review overlay')
            for name in names:parent.source_module(name,parent.OVER/'installer'/(name+'.py'))
            U=sys.modules['source_upgrade'];U.source_platform_engine=sys.modules['source_platform_engine']
            suite=unittest.defaultTestLoader.loadTestsFromTestCase(Engine)
            if '--test' in sys.argv:
                name=sys.argv[sys.argv.index('--test')+1]
                if not name.startswith('test_') or not hasattr(Engine,name):raise ValueError('Unknown isolated test')
                suite=unittest.TestSuite([Engine(name)])
            result=unittest.TextTestRunner(verbosity=2).run(suite)
        finally:
            for name,value in saved.items():
                if value is None:sys.modules.pop(name,None)
                else:sys.modules[name]=value
    raise SystemExit(0 if result.wasSuccessful() else 1)
