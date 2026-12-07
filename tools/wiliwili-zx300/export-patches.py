#!/usr/bin/env python3
"""Export tracked port changes without touching any source checkout."""
from pathlib import Path
import subprocess, json, hashlib
root=Path(__file__).resolve().parents[2]
repos={'cpr':root/'sources/wiliwili/library/cpr','wiliwili':root/'sources/wiliwili','borealis':root/'sources/wiliwili/library/borealis','sdl':root/'sources/wiliwili/library/borealis/library/lib/extern/SDL'}
out=root/'patches/wiliwili-zx300';out.mkdir(parents=True,exist_ok=True)
manifest=json.loads((out/'revisions.json').read_text()) if (out/'revisions.json').exists() else {}
for name,p in repos.items():
 data=subprocess.check_output(['git','-C',str(p),'diff','--binary','--ignore-submodules=all'])
 added_files = {
  'wiliwili': ['wiliwili/include/utils/zx300_bridge.hpp', 'wiliwili/include/utils/zx300_cache.hpp',
               'wiliwili/include/utils/zx300_crash.hpp', 'resources/xml/activity/player_activity_zx300.xml',
               'resources/xml/activity/main_zx300.xml', 'resources/xml/activity/setting_zx300.xml',
               'resources/xml/fragment/home_tab_zx300.xml', 'resources/xml/views/video_view_zx300.xml'],
  'borealis': ['library/include/borealis/core/touch/zx300_velocity.hpp',
               'library/include/borealis/core/touch/zx300_scroll.hpp',
               'library/include/borealis/core/touch/zx300_orientation.hpp',
               'library/include/borealis/core/zx300_trace.h'],
  'sdl': ['src/video/offscreen/zx300_trace.h'],
 }.get(name, [])
 if added_files:
  for added in added_files:
   if subprocess.run(['git','-C',str(p),'ls-files','--error-unmatch',added],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
    result=subprocess.run(['git','diff','--no-index','--binary','--','/dev/null',added],cwd=p,stdout=subprocess.PIPE)
    if result.returncode not in (0,1):raise RuntimeError('Cannot export '+added)
    data+=result.stdout
 (out/(name+'.patch')).write_bytes(data)
 manifest[name]={'commit':subprocess.check_output(['git','-C',str(p),'rev-parse','HEAD'],text=True).strip(),'patch_sha256':hashlib.sha256(data).hexdigest()}
(out/'revisions.json').write_text(json.dumps(manifest,indent=2)+'\n')
