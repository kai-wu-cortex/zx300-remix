"""Explicit local baseline + overlay, source-only imports, no ADB entry."""
import argparse
from contextlib import contextmanager
import importlib.util
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

ap=argparse.ArgumentParser(add_help=False)
ap.add_argument('--base',type=Path,required=True)
ap.add_argument('--overlay',type=Path,required=True)
ap.add_argument('--bash',default=shutil.which('bash'))
CONFIG,remaining=ap.parse_known_args()
CONFIG.base=CONFIG.base.absolute();CONFIG.overlay=CONFIG.overlay.absolute()
for p in (CONFIG.base/'installer/source_upgrade.py',CONFIG.overlay/'manifest.json'):
    if not p.is_file() or p.is_symlink():raise ValueError('Plain explicit source paths required')
sys.argv[:]=[sys.argv[0]]+remaining

def source_module(name,path,expected=None):
    path=Path(path).absolute()
    if path.is_symlink() or path.resolve()!=path or not path.is_file():raise ValueError('Plain source required')
    raw=path.read_bytes()
    if expected:
        import hashlib
        if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('Changed source')
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec);sys.modules[name]=value
    exec(compile(raw,str(path),'exec',dont_inherit=True),value.__dict__)
    return value

@contextmanager
def runtime():
    saved=dict(sys.modules);oldpath=list(sys.path)
    try:
        sys.path[:0]=[str(CONFIG.base/'installer'),str(CONFIG.base/'tools')]
        u=source_module('_retained_test_baseline',CONFIG.base/'installer/source_upgrade.py')
        def no_device(*args,**kwargs):raise AssertionError('Offline tests cannot select a device')
        u.unique=no_device
        yield u
    finally:
        sys.path[:]=oldpath
        for key,value in list(sys.modules.items()):
            filename=getattr(value,'__file__',None)
            if filename and any(Path(filename).absolute().is_relative_to(root) for root in (CONFIG.base,CONFIG.overlay)):
                if key in saved:sys.modules[key]=saved[key]
                else:sys.modules.pop(key,None)

control=SimpleNamespace(runtime=runtime)
