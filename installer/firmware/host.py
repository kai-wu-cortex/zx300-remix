"""Target-bound firmware updater coordinator. No network or credential reads."""
import argparse,hashlib,json,os,re,shlex,subprocess,sys,time,uuid
from pathlib import Path
# The EXE uses Python -I. Resolve only our co-packaged module, never the caller's cwd.
sys.path.insert(0,str(Path(__file__).resolve().parent))
import reconcile
B='/xbin/busybox'
BASE='/system/vendor/rockbox-zx300/'
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(65536),b''):h.update(b)
 return h.hexdigest()
def decode_shell(s):
 s=s.replace('\r','');m=re.search(r'\n?ZXFW_RC:(\d+)\s*$',s)
 if not m or int(m[1])!=0:raise RuntimeError('Device command failed: '+s[-1500:])
 return s[:m.start()].strip()
def require(c,msg):
 if not c:raise RuntimeError(msg)
def save(path,value):
 tmp=path.with_suffix('.tmp')
 with tmp.open('w',encoding='utf-8',newline='\n') as f:
  json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
 os.replace(tmp,path)

class Coordinator:
 def __init__(self,bundle,adb,work):
  self.bundle=Path(bundle);self.adb=str(adb);self.work=Path(work)
  self.p=json.loads((self.bundle/'package.json').read_text(encoding='utf-8'))
  for n,h in self.p['files'].items():
   require(n in ('manifest.json','engine.sh','rollback.sh','admit.sh','update.sh','NW_WM_FW.UPG'),'Unexpected package member')
   require(sha(self.bundle/n)==h,'Package hash mismatch: '+n)
  self.m=json.loads((self.bundle/'manifest.json').read_text(encoding='utf-8'))
  require(self.m.get('schema')==2,'Recovery-aware schema 2 required; legacy package is not installable')
  required={'/emmc@recovery','/xbin/busybox','/bin/nvpflag','/bin/nvpstr','/bin/fwpchk','/install_update_script/icx_start_update.sh'}
  require(required.issubset(self.m.get('recovery_guards',{})),'Recovery bindings missing')
  require(self.m['recovery_guards']['/emmc@recovery']==self.m.get('guards',{}).get('/emmc@recovery'),'Recovery image binding mismatch')
  if self.m.get('predecessor'):reconcile.validate(self.m['predecessor'])
  require(sha(self.bundle/'manifest.json')==self.p['manifest_sha256'],'Manifest identity')
  require(self.m['route']=='installed-remix-file-upgrade' and self.m['system_backup']=='explicit-skip','Unsupported route')
  require(re.fullmatch('[0-9a-f]{16}',self.m['id']) is not None,'Invalid transaction')
  self.tx='/contents/ZX300-FW-'+self.m['id'];self.serial=None
  self.work.mkdir(parents=True,exist_ok=True);self.jpath=self.work/'journal.json'
  self.j=json.loads(self.jpath.read_text(encoding='utf-8')) if self.jpath.exists() else {'package':self.p['upg_sha256'],'phase':'new'}
  require(self.j['package']==self.p['upg_sha256'],'Different package in work directory')
 def adb_run(self,*args,timeout=30,cwd=None):
  cmd=[self.adb]+(['-s',self.serial] if self.serial else [])+list(args)
  p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,cwd=cwd)
  require(p.returncode==0,'ADB command failed: '+p.stderr.decode(errors='replace')[-700:])
  return p.stdout.decode(errors='strict')
 def shell(self,code):return decode_shell(self.adb_run('shell',B+' sh -c '+shlex.quote('(set -eu; '+code+'); rc=$?; echo ZXFW_RC:$rc')))
 def connect(self):
  rows=self.adb_run('devices').splitlines();ids=[r.split()[0] for r in rows if re.fullmatch(r'\S+\s+device\s*',r)]
  require(len(ids)==1,'Exactly one authorized ADB player required')
  require(hashlib.sha256(ids[0].encode()).hexdigest()==self.m['device_sha256'],'Different player; no override supported')
  self.serial=ids[0]
 def digest(self,path):return self.shell(B+' sha256sum '+shlex.quote(path)).split()[0]
 def phase(self,p,**kw):
  self.j.setdefault('history',[]).append({'phase':p,'time':time.time()})
  self.j.update(phase=p,**kw);save(self.jpath,self.j);print(p,flush=True)
 def push(self,local,remote):
  local=Path(local).resolve()
  self.adb_run('push',local.name,remote,timeout=120,cwd=local.parent)
  require(self.digest(remote)==sha(local),'Transfer hash mismatch')
 def admission(self,after=False,postflight=False):
  predecessor=self.m.get('predecessor')
  if predecessor:reconcile.host_checks(predecessor,self.work.parent)
  self.connect()
  temp='/tmp/fg'+uuid.uuid4().hex[:8]
  self.shell('test ! -e '+temp+' && test ! -L '+temp+' && mkdir '+temp)
  try:
   self.push(self.bundle/'admit.sh',temp+'/check')
   self.shell(B+' sh '+temp+'/check')
  finally:self.shell(B+' rm -f '+temp+'/check; '+B+' rmdir '+temp)
  require(self.shell('/bin/nvpflag -x fup')=='0xFFFFFFFF','Update already armed; use status, never retrigger')
  require(self.shell('/bin/nvpstr ufn')=='NW_WM_FW','Unexpected Sony update filename')
  require('ro' in self.shell(B+" awk '$2==\"/system\" {print $4}' /proc/mounts").split(','),'System must be read-only')
  if not postflight:
   require(int(self.shell('cat /sys/class/power_supply/battery/capacity'))>=60,'Battery below 60%')
   require(self.shell('cat /sys/class/android_usb/android0/f_mass_storage/lun/file')=='','Turn off USB mass storage')
   require(set(self.shell('cat /proc/asound/card0/pcm*p/sub0/status').split())=={'closed'},'Stop playback first')
   self.shell('test ! -e /tmp/js && test ! -e /tmp/zx300-sony-dispatch.lock')
  for f in self.m['files']:
   p=BASE+f['path'];h=f['after'] if after else f['before']
   if h is None:self.shell('test ! -e '+p+' && test ! -L '+p)
   else:
    require(self.digest(p)==h,'Installed file differs: '+f['path'])
    require(self.shell(B+' stat -c %a '+p)==f['mode'],'Unexpected file permissions')
  other=self.shell('for d in /contents/ZX300-FW-*; do if test -d "$d"; then echo "$d"; fi; done')
  allowed={self.tx}
  if predecessor:allowed.add('/contents/ZX300-FW-'+predecessor['id'])
  require(all(p in allowed for p in other.splitlines()),'Another firmware transaction exists; reconcile it first')
  if postflight:return
  for part,needed in [('/contents',sum(f['size'] for f in self.m['files'])*4//1024+32768),('/system',sum(f['size'] for f in self.m['files'])//1024+8192)]:
   free=int(self.shell(B+' df -k '+part+' | '+B+" tail -n 1 | "+B+" awk '{print $4}'"))
   require(free>=needed,'Insufficient free space: '+part)
 def preflight(self):
  if self.j['phase']!='new':return self.status()
  self.admission()
  self.shell('test ! -e '+self.tx+' && test ! -L '+self.tx)
  present=self.shell('test ! -L /contents/NW_WM_FW.UPG; if test -e /contents/NW_WM_FW.UPG; then test -f /contents/NW_WM_FW.UPG; echo PRESENT; fi')
  if present:
   prior=self.m.get('predecessor',{}).get('files',{}).get('package.bin')
   require(prior is not None and self.digest('/contents/NW_WM_FW.UPG')==prior,'Published UPG is not the reconciled failed package')
  report={'passed':True,'route':self.m['route'],'package':self.p['upg_sha256'],'system_backup':'explicit-skip','flash_started':False}
  save(self.work/'preflight.json',report);print(json.dumps(report),flush=True)
  return report
 def prepare(self):
  if self.j['phase']=='new':
   self.preflight()
   require(not (self.work/'originals').exists(),'Unowned local backups; preserve and reconcile')
   self.phase('preparing',system_backup='explicit-skip',manifest=self.p['manifest_sha256'],intent='apply')
  require(self.j['phase'] in ('preparing','host-backup-verified'),'Preparation is not resumable in this phase')
  self.admission()
  backup=self.work/'originals';backup.mkdir(exist_ok=True)
  allowed={str(i)+suffix for i,f in enumerate(self.m['files']) if f['before'] for suffix in ('','.part')}
  require(all(p.name in allowed and p.is_file() and not p.is_symlink() for p in backup.iterdir()),'Unknown local backup content')
  for i,f in enumerate(self.m['files']):
   if f['before']:
    dest=backup/str(i)
    if not dest.exists():
     part=backup/(str(i)+'.part');self.adb_run('pull',BASE+f['path'],part.name,timeout=120,cwd=backup)
     require(sha(part)==f['before'],'Incomplete host original backup')
     with part.open('r+b') as stream:os.fsync(stream.fileno())
     os.replace(part,dest)
    require(sha(dest)==f['before'],'Host original backup changed')
  self.phase('host-backup-verified',system_backup='explicit-skip',manifest=self.p['manifest_sha256'])
  # A durable host journal owns this new directory before the first mkdir.
  # Existing completed files are immutable; only this transaction's .part files
  # may be retransferred. Unknown files, journals and states are never cleared.
  self.shell('test ! -L '+self.tx+'; if test ! -e '+self.tx+'; then mkdir '+self.tx+'; fi; test -d '+self.tx)
  names={'new','new/network','host-backup','host-backup-complete','admission','admission.part'}
  members={'engine.sh':self.bundle/'engine.sh','rollback.sh':self.bundle/'rollback.sh','manifest.json':self.bundle/'manifest.json','package.bin':self.bundle/'NW_WM_FW.UPG'}
  members.update({'host-backup/'+str(i):backup/str(i) for i,f in enumerate(self.m['files']) if f['before']})
  names.update(n+suffix for n in members for suffix in ('','.part'))
  found=self.shell(B+' find '+self.tx+' -mindepth 1')
  require(all(p.startswith(self.tx+'/') and p[len(self.tx)+1:] in names for p in found.splitlines()),'Unknown device transaction content; refusing resume')
  self.shell('test -z "$('+B+' find '+self.tx+' -type l)"')
  for d in ('new','new/network','host-backup'):
   self.shell('if test ! -e '+self.tx+'/'+d+'; then mkdir '+self.tx+'/'+d+'; fi; test -d '+self.tx+'/'+d)
  for n,local in members.items():self.stage_file(local,self.tx+'/'+n)
  self.shell('if test -e '+self.tx+'/admission; then test "$(cat '+self.tx+'/admission)" = '+self.p['manifest_sha256']+'; else '+B+' printf %s '+self.p['manifest_sha256']+' > '+self.tx+'/admission.part; '+B+' sync; '+B+' mv '+self.tx+'/admission.part '+self.tx+'/admission; fi; '+B+' touch '+self.tx+'/host-backup-complete; '+B+' sync')
  self.phase('staged')
 def stage_file(self,local,remote):
  self.shell('test ! -L '+remote+' && test ! -L '+remote+'.part')
  if self.shell('if test -e '+remote+'; then echo EXISTS; fi'):
   require(self.digest(remote)==sha(local),'Existing staged file differs; refusing overwrite: '+remote)
   return
  self.push(local,remote+'.part')
  self.shell(B+' sync; '+B+' mv '+remote+'.part '+remote+'; '+B+' sync')
 def verify_staged(self):
  self.shell('test -d '+self.tx+' && test ! -L '+self.tx+' && test ! -L '+self.tx+'/host-backup; test -f '+self.tx+'/host-backup-complete; test "$(cat '+self.tx+'/admission)" = '+self.p['manifest_sha256'])
  for n in ('manifest.json','engine.sh','rollback.sh'):
   self.shell('test ! -L '+self.tx+'/'+n)
   require(self.digest(self.tx+'/'+n)==self.p['files'][n],'Staged identity changed: '+n)
  for i,f in enumerate(self.m['files']):
   if f['before']:
    require(sha(self.work/'originals'/str(i))==f['before'],'Host backup mismatch')
    require(self.digest(self.tx+'/host-backup/'+str(i))==f['before'],'Device backup mismatch')
  require(self.digest(self.tx+'/package.bin')==self.p['upg_sha256'],'Staged UPG mismatch')
 def rollback(self):
  if self.j['phase']=='verified':
   self.status();self.admission(after=True);self.verify_staged()
   for i,f in enumerate(self.m['files']):
    if f['before']:require(self.digest(self.tx+'/backup/'+str(i))==f['before'],'Recovery backup mismatch')
   self.phase('rollback-preparing',intent='rollback')
  require(self.j['phase']=='rollback-preparing','Rollback only starts from verified completion')
  self.admission(after=True);self.verify_staged()
  self.shell('test ! -L '+self.tx+'/rollback.request; if test -e '+self.tx+'/rollback.request; then test "$(cat '+self.tx+'/rollback.request)" = '+self.p['manifest_sha256']+'; else test ! -L '+self.tx+'/rollback.request.part; '+B+' printf %s '+self.p['manifest_sha256']+' > '+self.tx+'/rollback.request.part; '+B+' sync; '+B+' mv '+self.tx+'/rollback.request.part '+self.tx+'/rollback.request; '+B+' sync; fi')
  self.phase('rollback-staged')
 def activate(self):
  require(self.j['phase'] in ('staged','rollback-staged'),'Only a verified staged transaction can activate')
  self.admission(after=self.j['phase']=='rollback-staged');self.verify_staged()
  self.publish()
  self.shell('test ! -L /contents/NW_WM_FW.UPG')
  require(self.digest('/contents/NW_WM_FW.UPG')==self.p['upg_sha256'],'Published UPG mismatch')
  self.shell('/bin/fwpchk -f /contents/NW_WM_FW.UPG -c')
  self.phase('activation-requested')
  # Save this phase before sending the single trigger. A disconnect is ambiguous,
  # so no retry is permitted: only status can follow it.
  try:self.shell('test "$(/bin/nvpflag -x fup)" = 0xFFFFFFFF && /bin/nvpflag fup 0x70555766 && '+B+' sync && /bin/reboot')
  except (RuntimeError,subprocess.TimeoutExpired):print('Activation transport ended; waiting for receipt, never retrying.',flush=True)
  self.wait()
 def publish(self):
  # Keep the failed published package byte-for-byte before replacing the slot.
  # The old transaction itself and its host journal are never modified.
  prior=self.m.get('predecessor',{}).get('files',{}).get('package.bin')
  part=self.tx+'/package.publish.part';archive=self.tx+'/superseded.UPG'
  code='test ! -L /data/zx300-remix-first.lock; exec 9>/data/zx300-remix-first.lock; '+B+' flock -n 9; test ! -L /contents/NW_WM_FW.UPG; '
  code+='if test -e /contents/NW_WM_FW.UPG; then test -f /contents/NW_WM_FW.UPG; published=$('+B+' sha256sum /contents/NW_WM_FW.UPG | '+B+' cut -d " " -f1); '
  code+='if test "$published" = '+self.p['upg_sha256']+'; then exit 0; fi; '
  if prior:
   code+='test "$published" = '+prior+'; test ! -L '+archive+' && test ! -L '+archive+'.part; '
   code+='if test ! -e '+archive+'; then '+B+' cp /contents/NW_WM_FW.UPG '+archive+'.part; test "$('+B+' sha256sum '+archive+'.part | '+B+' cut -d " " -f1)" = '+prior+'; '+B+' sync; '+B+' mv '+archive+'.part '+archive+'; '+B+' sync; fi; '
   code+='test -f '+archive+' && test "$('+B+' sha256sum '+archive+' | '+B+' cut -d " " -f1)" = '+prior+'; '
  else:code+='exit 23; '
  code+='fi; test ! -L '+part+'; '+B+' cp '+self.tx+'/package.bin '+part+'; test "$('+B+' sha256sum '+part+' | '+B+' cut -d " " -f1)" = '+self.p['upg_sha256']+'; '+B+' sync; '+B+' mv '+part+' /contents/NW_WM_FW.UPG; '+B+' sync'
  self.shell(code)
 def resume(self):
  phase=self.j['phase']
  if phase in ('new','preparing','host-backup-verified'):self.prepare();self.activate()
  elif phase=='rollback-preparing':self.rollback();self.activate()
  elif phase in ('staged','rollback-staged'):self.activate()
  elif phase=='activation-requested':self.wait()
  else:self.status()
 def status(self):
  self.connect()
  flag=self.shell('/bin/nvpflag -x fup')
  result=self.shell('if test -f '+self.tx+'/result; then cat '+self.tx+'/result; fi')
  state=self.shell('if test -f '+self.tx+'/state; then cat '+self.tx+'/state; fi')
  r={'phase':self.j['phase'],'fup':flag,'device_result':result,'device_state':state,'package':self.p['upg_sha256']}
  if flag=='0xFFFFFFFF' and result=='committed:0' and state=='committed':
   require(self.j.get('intent','apply')=='apply','Old completion while rollback is pending')
   self.admission(after=True,postflight=True)
   require(self.shell(B+" awk '$2==\"/system\" {print $4}' /proc/mounts").split(',').count('ro')==1,'System not read-only')
   require(self.digest(self.tx+'/manifest.json')==self.p['manifest_sha256'],'Receipt package identity')
   require(self.shell('cat '+self.tx+'/update-complete')==self.p['manifest_sha256'],'Missing completion receipt')
   self.phase('verified');r['phase']='verified';save(self.work/'result.json',r)
  elif flag=='0xFFFFFFFF' and result=='rolled-back:0' and state=='rolled-back' and self.j.get('intent')=='rollback':
   self.admission(after=False,postflight=True)
   require('ro' in self.shell(B+" awk '$2==\"/system\" {print $4}' /proc/mounts").split(','),'System not read-only')
   require(self.digest(self.tx+'/manifest.json')==self.p['manifest_sha256'],'Rollback package identity')
   self.phase('rollback-verified');r['phase']='rollback-verified';save(self.work/'rollback-result.json',r)
  elif result.startswith('rolled-back:') or result.startswith('recovery-required:') or result.startswith('failed:'):
   save(self.work/'result.json',r)
   raise RuntimeError('Firmware transaction did not commit: '+result+'; evidence preserved')
  print(json.dumps(r),flush=True);return r
 def wait(self):
  start=time.monotonic()
  while time.monotonic()-start<600:
   time.sleep(5)
   try:
    r=self.status()
    if r['phase'] in ('verified','rollback-verified'):return
   except (RuntimeError,subprocess.TimeoutExpired) as e:
    if 'Firmware transaction did not commit' in str(e):raise
   if int(time.monotonic()-start)%30<5:print('Waiting for Sony update and normal boot...',flush=True)
  raise RuntimeError('No verified completion within 10 minutes; use --status, never repeat activation')

def main():
 p=argparse.ArgumentParser(description='Target-bound Remix firmware updater; existing Remix only.')
 g=p.add_mutually_exclusive_group();g.add_argument('--preflight',action='store_true');g.add_argument('--apply',action='store_true');g.add_argument('--resume',action='store_true');g.add_argument('--status',action='store_true');g.add_argument('--rollback',action='store_true')
 p.add_argument('--skip-system-backup',action='store_true');p.add_argument('--work',type=Path,required=True)
 args=p.parse_args();root=Path(__file__).resolve().parent
 # OS releases this lock after process death; never unlink/recreate a live lock inode.
 args.work.mkdir(parents=True,exist_ok=True)
 lock=(args.work/'host.lock').open('a+b');lock.seek(0);lock.write(b'0');lock.flush();lock.seek(0)
 if os.name=='nt':
  import msvcrt
  msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
 c=Coordinator(root/'bundle',root/'runtime/adb/adb.exe',args.work)
 if args.apply or args.resume or args.rollback:
  require(args.skip_system_backup,'Explicit --skip-system-backup required; replaced-file backups remain mandatory')
  if args.resume:c.resume()
  elif args.rollback:c.rollback();c.activate()
  else:c.prepare();c.activate()
 elif args.status:c.status()
 else:c.preflight()
if __name__=='__main__':
 try:main()
 except Exception as e:print('STOPPED: '+str(e),file=sys.stderr,flush=True);sys.exit(2)
