"""Read-only maintenance of an existing installation, independent of fresh setup."""
from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess
from first_install.archive import inspect, file_sha
from first_install import offline
from first_install.layout import allowed, WAMPY, WAMPY_SHA256
import setup_walkman_one as shared
from remix import B, require


def load_object(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=2*1024**2, '记录不存在、过大或不是普通文件。')
    value=json.loads(path.read_text(encoding='utf-8-sig'))
    require(isinstance(value,dict), '记录必须是 JSON 对象。')
    return value


def bundled_manifest():
    meta=offline.index();name='zx300-remix-full.zip'
    archive=offline.checked(name,meta['files'][name])
    return inspect(archive),meta['files'][name]


def file_digest(d,path):
    require(re.fullmatch(r'/[A-Za-z0-9/._+-]+',path), '不支持的校验路径。')
    out=d.shell('if test -f '+path+' && test ! -L '+path+'; then '+B+' sha256sum '+path+'; else echo unavailable; fi')
    fields=out.split()
    return fields[0] if len(fields)==2 and fields[1]==path and re.fullmatch('[0-9a-f]{64}',fields[0]) else None


def compare_payload(d,manifest,progress):
    files=manifest['files'];names=sorted(files)
    require(all(allowed(n) and re.fullmatch('[0-9a-f]{64}',files[n]['sha256']) for n in names),'发布清单路径或校验值无效。')
    result={'expected':len(names),'matched':0,'missing':[],'different':[],'unchecked':[], 'complete':False, 'failure':None}
    d.shell_timeout=120
    for offset in range(0,len(names),16):
        group=names[offset:offset+16]
        # No uploaded scripts, checksums or files. Hash only the fixed public payload.
        command='for p in '+' '.join('/'+n for n in group)+'; do if test -f "$p" && test ! -L "$p"; then '+B+' sha256sum "$p" || exit 1; else echo "MISSING $p"; fi; done'
        try:
            rows=d.shell(command).splitlines();actual={}
            for row in rows:
                # Legacy ADB/PTY transport can insert blank or whitespace-only lines.
                # Ignore only those lines; every nonempty record is still mandatory and strict.
                if not row.strip():continue
                parts=row.split()
                require(len(parts)==2 and parts[1].startswith('/') and parts[1][1:] in group and parts[1][1:] not in actual,'设备校验结果不完整或重复。')
                require(parts[0]=='MISSING' or re.fullmatch('[0-9a-f]{64}',parts[0]),'设备校验结果格式无效。')
                actual[parts[1][1:]]=parts[0]
            require(set(actual)==set(group),'未收到全部组件的校验结果。')
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            result['failure']={'kind':'invalid-response' if isinstance(exc,ValueError) else 'transport-error','batch_start':offset,'batch_count':len(group)}
            result['unchecked']=names[offset:];break
        for n in group:
            if actual[n]=='MISSING':result['missing'].append(n)
            elif actual[n]!=files[n]['sha256']:result['different'].append(n)
            else:result['matched']+=1
        progress('正在校验已有 Remix 组件',.25+.45*min(offset+len(group),len(names))/max(1,len(names)),str(min(offset+len(group),len(names)))+'/'+str(len(names))+'；仅在播放器读取文件哈希。')
    result['complete']=result['matched']==result['expected'] and not result['unchecked']
    return result


def space_report(d,manifest):
    result={}
    required=shared.full.required_space(manifest)
    for mount in ('/system','/contents'):
        try:
            value=int(d.shell(B+' df -k '+mount+' | '+B+" awk 'END{print $4}'"))*1024
            require(value>=0,'无效空间值')
        except (ValueError,OSError,subprocess.SubprocessError):value=None
        result[mount]={'available_bytes':value,'fresh_install_required_bytes':required[mount],
                       'fresh_install_space_sufficient':None if value is None else value>required[mount]}
    result['maintenance_blocked_by_space']=False
    return result


def transaction_report(work):
    known=[n for n in ('setup-state.json','windows-session.json','uninstall-state.json') if (work/n).exists()]
    custom=[n for n in ('force-state.json','modifications.json') if (work/n).exists()]
    return {'official_journals':known,'nonstandard_records_present':custom,
            'automatic_resume_supported':bool(known) and not custom,'nonstandard_records_executed':False,
            'entry_receipt_present':(work/'remix-backup/receipt.json').is_file()}


def backup_report(work,device):
    """Do not promote a skip flag or a boot image into a verified system backup."""
    report={'system_region':'not-found','entry_backup':'not-found','boot':'not-found'}
    receipt=work/'system-backup.json'
    if receipt.exists():
        try:
            r=load_object(receipt);p=Path(r['path'])
            require(r.get('stage')=='verified' and r.get('device',{}).get('identity')==device.get('identity') and r.get('device',{}).get('model_id')==device.get('model_id'),'备份设备身份或状态不符')
            require(p.is_file() and p.stat().st_size==2885156864 and file_sha(p)==r['sha256'],'系统区域备份校验失败')
            report['system_region']='verified-current-device'
        except (ValueError,OSError,KeyError,TypeError):report['system_region']='present-unverified'
    entry=work/'remix-backup/receipt.json'
    if entry.exists():
        try:
            r=load_object(entry)
            require(r.get('device_sha256')==hashlib.sha256(device['serial'].encode()).hexdigest() and r.get('model_id')==device['model_id'],'入口备份不属于当前设备')
            require(all(file_sha(entry.parent/n)==r['originals'][n] for n in ('wampy','appcfg')),'入口备份校验失败')
            report['entry_backup']='host-files-verified'
        except (ValueError,OSError,KeyError,TypeError):report['entry_backup']='present-unverified'
    boot=work/'bootstrap-backup/boot-before.img';sums=boot.parent/'SHA256SUMS'
    if boot.exists():
        report['boot']='present-unverified'
        try:
            require(boot.is_file() and not boot.is_symlink() and 1024**2<=boot.stat().st_size<=64*1024**2,'boot 长度异常')
            require(sums.stat().st_size<65536,'校验表过大')
            rows=[line.split() for line in sums.read_text().splitlines()]
            hashes=[h for h,n in rows if n in ('boot-before.img','*boot-before.img') and re.fullmatch('[0-9a-f]{64}',h)]
            if hashes==[file_sha(boot)]:report['boot']='local-checksum-matched-not-factory-image'
        except (OSError,ValueError):pass
    return report


def rollback_preflight(work,d):
    if not (work/'remix-backup/receipt.json').is_file():
        return {'passed':False,'reason':'未找到 remix-backup/receipt.json，请选择原工作目录；不需要伪造官方安装事务。'}
    try:
        shared.full.rollback(d,work/'remix-backup',False)
        return {'passed':True,'reason':'同一设备及电脑/机上入口备份一致；仅恢复安装前入口，不证明可恢复整个原厂固件。'}
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError):
        return {'passed':False,'reason':'回退预检未通过：核对原工作目录、同一设备、备份完整性及大容量存储状态。未执行写入。'}


def write_report(work,report,save):
    save(work/'existing-remix-check.json',report)
    p=report.get('payload',{});b=report.get('backups',{});fw=report.get('firmware',{})
    labels={'not-found':'未找到','present-unverified':'存在，尚未核实','verified-current-device':'已核实为当前设备的系统区域备份','host-files-verified':'电脑文件与同设备回执一致（机上副本见回退预检）','local-checksum-matched-not-factory-image':'本地校验值一致，不是整机原厂镜像'}
    lines=['ZX300 已有安装检查（只读）', '本次未安装、修复、回退或重启播放器。',
           '时间：'+report['checked_at'], '型号：'+report.get('model','未知'), '基础固件：'+fw.get('classification','unknown'),
           'Sony 主程序 MD5：'+fw.get('player_md5','未读取'),
           'Sony 主程序 SHA256：'+(fw.get('player_sha256') or '本次未读取'),
           '原始 Wampy 固定版本：'+('已核实' if report.get('originals',{}).get('pinned_original_present') else '未核实'),
           '发布组件：'+str(p.get('matched',0))+'/'+str(p.get('expected',0))+' 一致',
           '系统区域备份：'+labels.get(b.get('system_region'),'未检查'), '入口备份：'+labels.get(b.get('entry_backup'),'未检查'),
           'boot：'+labels.get(b.get('boot'),'未检查'),'回退预检：'+report.get('rollback',{}).get('reason','未检查'),
           '','空间（仅供首次安装参考，已有安装检查不受此门槛限制）：']
    for mount,v in report.get('space',{}).items():
        if not isinstance(v,dict):continue
        available=v.get('available_bytes');required=v.get('fresh_install_required_bytes')
        lines.append(mount+'：可用 '+('未知' if available is None else format(available/1024**3,'.3f')+' GiB')+'；首次安装需要 '+('未知' if required is None else format(required/1024**3,'.3f')+' GiB'))
    lines+=['','待处理事项：']+report['findings']+['','人工验收仍需：触控、声音、联网、登录、视频、锁屏唤醒。文件一致不代表这些功能通过。']
    (work/'existing-remix-check.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
