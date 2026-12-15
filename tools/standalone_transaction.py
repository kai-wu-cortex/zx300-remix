"""Fixed, allowlisted file transaction for complete Remix payloads.

No partition writes, mount changes, service control, activation or admission.
The recovery/first-boot wrapper owns those operations and the global lock.
An interrupted write always restores originals; it never resumes forward.
"""
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'installer'))
from first_install.layout import allowed, APPCFG


def validate(files):
    if not isinstance(files, list) or not 1 <= len(files) <= 20000:
        raise ValueError('Invalid file inventory size')
    seen = set()
    for f in files:
        name = f['path']
        if not isinstance(name, str) or not (allowed(name) or name == APPCFG) or name in seen:
            raise ValueError('Unowned/duplicate destination')
        seen.add(name)
        for key in ('before', 'after'):
            if key == 'before' and f[key] is None: continue
            if not isinstance(f[key], str) or not re.fullmatch('[0-9a-f]{64}', f[key]):
                raise ValueError('Invalid content digest')
        if type(f['size']) is not int or not 0 <= f['size'] <= 128*1024*1024:
            raise ValueError('Invalid file size')
        if type(f['mode']) is not int or f['mode'] not in (0o644, 0o755):
            raise ValueError('Invalid mode')
    if sum(f['size'] for f in files) > 1024*1024*1024:
        raise ValueError('Payload exceeds capacity')


def script(files, *, root='/', transaction, rollback=False, checkpoint=None, busybox='/xbin/busybox'):
    validate(files)
    if busybox not in ('/xbin/busybox', '/system/xbin/busybox'):
        raise ValueError('Unsupported transaction runtime')
    for path in (root, transaction):
        if not isinstance(path, str) or not re.fullmatch(r'/[A-Za-z0-9_./-]*', path) or '..' in path:
            raise ValueError('Unsafe root')
    root = root.rstrip('/')
    if transaction == root or (root and transaction.startswith(root+'/')):
        raise ValueError('Overlapping transaction and destinations')
    if checkpoint and ('/rx-fixture-' not in root or '/rx-fixture-' not in transaction):
        raise ValueError('Fault injection is restricted to isolated fixtures')
    identity = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    suffix = '.rx-' + identity[:12]
    out = ['#!/bin/sh', 'set -eu', 'umask 077', 'B='+busybox,
           'TX='+transaction, 'ROOT='+root,
           'test -d "$TX"', 'test ! -L "$TX"',
           'test ! -L "$TX/engine.lock"', 'exec 9>"$TX/engine.lock"', '$B flock -n 9',
           'digest() { $B sha256sum "$1" | $B cut -d " " -f1; }',
           'check() { test -f "$1"; test ! -L "$1"; test "$(digest "$1")" = "$2"; }',
           'absent() { test ! -e "$1"; test ! -L "$1"; }',
           'state() { test ! -L "$TX/events"; test ! -L "$TX/state.part"; '
           '$B printf "%s\\n" "$1" >> "$TX/events"; $B sync; '
           '$B printf "%s\\n" "$1" > "$TX/state.part"; $B sync; '
           '$B mv "$TX/state.part" "$TX/state"; $B sync; }',
           'test ! -L "$TX/state"', 'test ! -L "$TX/engine-id"',
           'phase=none', 'if test -e "$TX/state"; then phase=$($B cat "$TX/state"); fi',
           'case "$phase" in none|backing-up|prepared|writing|rolling-back|committed|rolled-back) ;; *) exit 21;; esac',
           'if test -e "$TX/engine-id"; then',
           ' test "$($B cat "$TX/engine-id")" = '+identity,
           'else', ' test "$phase" = none',
           ' (set -C; $B printf "%s\\n" '+identity+' > "$TX/engine-id")', '$B sync', 'fi',
           'test ! -L "$TX/new"', 'test ! -L "$TX/backup"']
    def add(line): out.append(line)
    def fault(point):
        if checkpoint == point: add('exit 97 # isolated interruption fixture')
    def current(f): return '$ROOT/'+f['path']
    def old(f):
        if f['before']: add(f'check "{current(f)}" {f["before"]}')
        else: add(f'absent "{current(f)}"')
    # Every ancestor is checked, including /system and /contents and stage paths.
    parents = set()
    for f in files:
        parts = f['path'].split('/')[:-1]
        parents.update('/'.join(parts[:i]) for i in range(1, len(parts)+1))
    for prefix in ('$ROOT', '$TX/new'):
        for parent in sorted(parents):
            p = prefix+'/'+parent
            add(f'test ! -L "{p}"')
            add(f'if test -e "{p}"; then test -d "{p}"; fi')
    for f in files:
        p=current(f)
        add(f'test ! -L "{p}"'); add(f'test ! -L "{p}{suffix}"')
        add(f'if test -e "{p}{suffix}"; then')
        add(' case "$phase" in prepared|writing|rolling-back) ;; *) exit 23;; esac')
        add(f' test -f "{p}{suffix}"')
        # A copy can be interrupted at any byte. Its incomplete destination is
        # evidence, not a rollback source. Validate all originals first below.
        add('fi')
    add('if test "$phase" = committed; then')
    for f in files: add(f'check "{current(f)}" {f["after"]}')
    add('phase=rolling-back' if rollback else 'exit 0')
    add('fi')
    add('if test "$phase" = rolled-back; then')
    for f in files: old(f)
    add('exit 10; fi')
    add('case "$phase" in prepared|writing|rolling-back)')
    # Validate every backup and destination before restoring the first file.
    for i, f in enumerate(files):
        if f['before']: add(f'check "$TX/backup/{i}" {f["before"]}')
        p=current(f)
        if f['before']:
            add(f'test -f "{p}"')
            add(f'case "$(digest "{p}")" in {f["before"]}|{f["after"]}) ;; *) exit 25;; esac')
        else: add(f'if test -e "{p}"; then check "{p}" {f["after"]}; fi')
    add('state rolling-back')
    add('test ! -L "$TX/interrupted"')
    add('if test -e "$TX/interrupted"; then test -d "$TX/interrupted"; else $B mkdir "$TX/interrupted"; fi')
    for i, f in enumerate(files):
        p=current(f)
        add(f'if test -e "{p}{suffix}"; then')
        add(' n=0')
        add(f' while test -e "$TX/interrupted/{i}.$n" || test -L "$TX/interrupted/{i}.$n"; do n=$((n+1)); done')
        add(f' $B mv "{p}{suffix}" "$TX/interrupted/{i}.$n"')
        add(' $B sync; fi')
        if f['before']:
            add(f'$B cp -p "$TX/backup/{i}" "{p}{suffix}"')
            add(f'check "{p}{suffix}" {f["before"]}')
            add('$B sync'); add(f'$B mv "{p}{suffix}" "{p}"')
        else: add(f'$B rm -f "{p}" "{p}{suffix}"')
        add('$B sync'); fault('restore-'+str(i))
    for f in files: old(f)
    add('state rolled-back'); add('exit 10;; esac')
    if rollback: add('exit 22')
    # No new backup directory or destination is written until all inputs pass.
    for f in files:
        old(f)
        add(f'check "$TX/new/{f["path"]}" {f["after"]}')
        add(f'test "$($B stat -c %s "$TX/new/{f["path"]}")" = {f["size"]}')
    add('state backing-up'); add('$B mkdir -p "$TX/backup"')
    for i, f in enumerate(files):
        if f['before']:
            add(f'test ! -L "$TX/backup/{i}"')
            add(f'if test -e "$TX/backup/{i}"; then')
            add(f' check "$TX/backup/{i}" {f["before"]}')
            add('else')
            add(f' absent "$TX/backup/{i}.part"')
            add(f' $B cp -p "{current(f)}" "$TX/backup/{i}.part"')
            add(f' check "$TX/backup/{i}.part" {f["before"]}')
            add(' $B sync'); add(f' $B mv "$TX/backup/{i}.part" "$TX/backup/{i}"')
            add('fi')
        fault('backup-'+str(i))
    add('$B sync'); add('state prepared'); fault('prepared')
    add('state writing')
    for parent in sorted(parents): add(f'$B mkdir -p "$ROOT/{parent}"')
    for i, f in enumerate(files):
        p=current(f)
        add(f'$B cp "$TX/new/{f["path"]}" "{p}{suffix}"')
        add(f'$B chmod {f["mode"]:o} "{p}{suffix}"')
        add(f'check "{p}{suffix}" {f["after"]}')
        add('$B sync'); fault('before-rename-'+str(i))
        add(f'$B mv "{p}{suffix}" "{p}"'); add('$B sync'); fault('write-'+str(i))
    for f in files: add(f'check "{current(f)}" {f["after"]}')
    add('state committed'); add('exit 0')
    return '\n'.join(out)+'\n'
