"""Generate fixed-file transactions; no device I/O or activation in this module."""
import hashlib,json,re

def validate(files):
    if not isinstance(files,list) or not 1<=len(files)<=32:raise ValueError('file count')
    names=set()
    for f in files:
        p=f['path']
        if not re.fullmatch(r'[A-Za-z0-9_-]+(?:[./][A-Za-z0-9_-]+)*',p) or '..' in p or p in names:raise ValueError('path')
        names.add(p)
        if f['before'] is not None and not re.fullmatch('[0-9a-f]{64}',f['before']):raise ValueError('before hash')
        if not re.fullmatch('[0-9a-f]{64}',f['after']):raise ValueError('after hash')
        if type(f['size']) is not int or not 0<f['size']<=16*1024*1024:raise ValueError('size')
        if f['mode'] not in ('644','755'):raise ValueError('mode')

def engine(files,*,system,transaction,checkpoint=None,mode='apply'):
    validate(files)
    if mode not in ('apply','rollback'):raise ValueError('mode')
    for p in (system,transaction):
        if not re.fullmatch(r'/[A-Za-z0-9_./-]+',p) or '..' in p:raise ValueError('root')
    if system==transaction or system.startswith(transaction+'/') or transaction.startswith(system+'/'):raise ValueError('overlapping roots')
    if checkpoint and not (system.startswith('/tmp/ft') and transaction.startswith('/tmp/ft')):raise ValueError('fault injection restricted to fixtures')
    ident=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()[:12]
    lines=['#!/bin/sh','set -eu','B=/xbin/busybox','SYS='+system,'TX='+transaction,
           'test -d "$SYS" && test ! -L "$SYS" && test -d "$TX" && test ! -L "$TX"',
           'test ! -L "$TX/engine.lock"','exec 9>"$TX/engine.lock"','$B flock -n 9',
           'digest() { $B sha256sum "$1" | $B cut -d " " -f1; }',
           'check() { test -f "$1" && test ! -L "$1" && test "$(digest "$1")" = "$2"; }',
           'state() { test ! -L "$TX/state.tmp" && test ! -L "$TX/events"; $B printf "%s\\n" "$1" >> "$TX/events"; $B sync; $B printf "%s\\n" "$1" > "$TX/state.tmp"; $B sync; $B mv "$TX/state.tmp" "$TX/state"; $B sync; }',
           'phase=none','if test -e "$TX/state"; then test ! -L "$TX/state"; phase=$($B cat "$TX/state"); fi',
           'case "$phase" in none|backing-up|prepared|writing|rolling-back|committed|rolled-back) ;; *) exit 21;; esac',
           'test ! -L "$TX/backup" && test ! -L "$TX/new"']
    def add(s):lines.append(s)
    def fault(name):
        if checkpoint==name:add('$B kill -9 $$')
    # Check destination ancestors and temporary names before all phases.
    for f in files:
        p=f['path'];parts=p.split('/')[:-1]
        for n in range(1,len(parts)+1):
            a='/'.join(parts[:n]);add(f'test -d "$SYS/{a}" && test ! -L "$SYS/{a}"')
        add(f'test ! -L "$SYS/{p}" && test ! -L "$SYS/{p}.fw-{ident}"')
        add(f'if test "$phase" = none || test "$phase" = backing-up; then test ! -e "$SYS/{p}.fw-{ident}"; fi')
    def before_checks(prefix):
        for i,f in enumerate(files):
            p=f['path'] if prefix=='SYS' else str(i)
            if f['before']:add(f'check "${prefix}/{p}" {f["before"]}')
            else:add(f'test ! -e "${prefix}/{p}" && test ! -L "${prefix}/{p}"')
    def after_checks():
        for f in files:add(f'check "$SYS/{f["path"]}" {f["after"]}')
    add('if test "$phase" = committed; then');after_checks()
    if mode=='rollback':add('phase=rolling-back')
    else:add('exit 0')
    add('fi')
    add('if test "$phase" = rolled-back; then');before_checks('SYS');add('exit 10; fi')
    add('if test "$phase" = prepared || test "$phase" = writing || test "$phase" = rolling-back; then')
    # Validate ALL backups and current originals/new files before changing any file.
    for i,f in enumerate(files):
        if f['before']:add(f'check "$TX/backup/{i}" {f["before"]}')
        p=f['path']
        if f['before']:add(f'h=$(digest "$SYS/{p}"); test "$h" = {f["before"]} || test "$h" = {f["after"]}')
        else:add(f'if test -e "$SYS/{p}"; then check "$SYS/{p}" {f["after"]}; fi')
    add('state rolling-back')
    for i,f in enumerate(files):
        p=f['path'];temp=f'$SYS/{p}.fw-{ident}'
        if f['before']:
            add(f'$B cp "$TX/backup/{i}" "{temp}"');add(f'$B chmod {f["mode"]} "{temp}"')
            add(f'check "{temp}" {f["before"]}');add('$B sync');add(f'$B mv "{temp}" "$SYS/{p}"')
        else:add(f'$B rm -f "$SYS/{p}" "{temp}"')
        add('$B sync');fault('restore-'+str(i))
    before_checks('SYS');add('state rolled-back');add('exit 10; fi')
    if mode=='rollback':add('exit 22')
    before_checks('SYS')
    for f in files:
        add(f'check "$TX/new/{f["path"]}" {f["after"]}')
        add(f'test "$($B stat -c %s "$TX/new/{f["path"]}")" = {f["size"]}')
    add('state backing-up');add('$B mkdir -p "$TX/backup"')
    for i,f in enumerate(files):
        if f['before']:
            add(f'test ! -L "$TX/backup/{i}" && test ! -L "$TX/backup/{i}.part"')
            add(f'$B cp "$SYS/{f["path"]}" "$TX/backup/{i}.part"')
            add(f'check "$TX/backup/{i}.part" {f["before"]}');add('$B sync');add(f'$B mv "$TX/backup/{i}.part" "$TX/backup/{i}"')
        fault('backup-'+str(i))
    add('$B sync');add('state prepared');fault('prepared')
    add('state writing')
    for i,f in enumerate(files):
        p=f['path'];temp=f'$SYS/{p}.fw-{ident}'
        add(f'$B cp "$TX/new/{p}" "{temp}"');add(f'$B chmod {f["mode"]} "{temp}"')
        add(f'check "{temp}" {f["after"]}');add('$B sync');fault('before-rename-'+str(i))
        add(f'$B mv "{temp}" "$SYS/{p}"');add('$B sync');fault('write-'+str(i))
    after_checks();add('state committed');add('exit 0')
    return '\n'.join(lines)+'\n'
