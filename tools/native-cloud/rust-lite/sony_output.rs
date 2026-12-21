// SPDX-License-Identifier: MIT
//! Confirm an advancing PCM4 stream owned by the Sony sound service.
//! Neither a format nor a sample rate identifies an effects algorithm.

#[path = "sony_match.rs"]
mod sony_match;

#[repr(C)]
#[derive(Default, Clone, Copy, PartialEq, Eq)]
struct Reading {
    trigger: u64, pointer: u64, tid: u32, group: u32, rate: u32, bits: u32,
}
#[repr(C)]
#[derive(Default)]
pub struct History { time: u64, prior: Reading }
fn field<'a>(data: &'a [u8], key: &str) -> Option<&'a str> {
    let mut found = core::str::from_utf8(data).ok()?.lines().filter_map(|line| {
        let (k, value) = line.split_once(':')?;
        (k.trim() == key).then_some(value.trim())
    });
    let val = found.next()?;
    found.next().is_none().then_some(val)
}
fn number(data: &[u8], key: &str) -> Option<u32> {
    field(data, key)?.parse().ok()
}
fn stream(data: &[u8]) -> Option<(u32, u64)> {
    if field(data,"state")? != "RUNNING" { return None; }
    let tid = number(data,"owner_pid")?;
    let (sec, ns) = field(data,"trigger_time")?.split_once('.')?;
    if tid < 2 || ns.len()!=9 || !ns.bytes().all(|v|v.is_ascii_digit()) { return None; }
    let start = sec.parse::<u64>().ok()?.checked_mul(1_000_000_000)?.checked_add(ns.parse().ok()?)?;
    (start != 0).then_some((tid,start))
}
fn parse(status: &[u8], params: &[u8], task: &[u8], cmd: &[u8]) -> Option<Reading> {
    let (tid,trigger) = stream(status)?;
    let group = number(task,"Tgid")?;
    if number(task,"Pid")? != tid || group<2 || field(task,"Name")? != "SoundServiceFw"
        || !cmd.starts_with(b"/system/vendor/sony/bin/hagodaemon\0SoundServiceFw\0")
        || number(params,"channels")? != 2 { return None; }
    let rate: u32 = field(params,"rate")?.split_ascii_whitespace().next()?.parse().ok()?;
    if !matches!(rate,32000|44100|48000|88200|96000|176400|192000) { return None; }
    let bits = match field(params,"format")? {"S16_LE"=>16,"S24_LE"=>24,"S32_LE"=>32,_=>return None};
    Some(Reading { trigger, pointer: field(status,"hw_ptr")?.parse().ok()?, tid, group, rate, bits })
}
impl History {
    fn observe(&mut self, time: u64, sample: Option<Reading>) -> Option<(u32,u32)> {
        let previous = core::mem::take(self);
        let current = sample?;
        self.time=time;
        self.prior=current;
        let elapsed=time.checked_sub(previous.time)?;
        let advanced=current.pointer.checked_sub(previous.prior.pointer)?;
        if (Reading { pointer: current.pointer, ..previous.prior }) != current
           || !(100..=2200).contains(&elapsed) || advanced==0
           || advanced > u64::from(current.rate)*(elapsed+500)/1000 {return None;}
        Some((current.rate,current.bits))
    }
}

// Read-only snapshots for the Sony signal tab and handoff. A bounded stack
// path and a fresh owner check prevent pairing fields across a PCM reopen.
#[cfg(any(target_os="linux", test))]
fn capture(mut read: impl FnMut(&[u8], &mut [u8]) -> Option<usize>) -> Option<Reading> {
    fn pid_file<'a>(out: &'a mut [u8;40], mut pid: u32, suffix: &[u8]) -> &'a [u8] {
        let mut pos=out.len()-suffix.len();
        out[pos..].copy_from_slice(suffix);
        loop {
            pos-=1;out[pos]=b'0'+(pid%10) as u8;
            pid/=10;
            if pid==0 {break;}
        }
        out[pos-6..pos].copy_from_slice(b"/proc/");
        &out[pos-6..]
    }
    const PCM: &[u8] = b"/proc/asound/card0/pcm4p/sub0/status\0";
    const OTHER: &[u8] = b"/proc/asound/card0/pcm0p/sub0/status\0";
    const PARAMS: &[u8] = b"/proc/asound/card0/pcm4p/sub0/hw_params\0";
    let (mut status,mut task,mut params,mut cmd,mut path) =
        ([0;512],[0;2048],[0;512],[0;512],[0;40]);
    let n=read(PCM,&mut status)?;
    let (tid,trigger)=stream(&status[..n])?;
    let t=read(pid_file(&mut path,tid,b"/status\0"),&mut task)?;
    let group=number(&task[..t],"Tgid")?;
    if group<2 || field(&task[..t],"Name")? != "SoundServiceFw" {return None;}
    let c=read(pid_file(&mut path,group,b"/cmdline\0"),&mut cmd)?;
    let p=read(PARAMS,&mut params)?;
    let result=parse(&status[..n],&params[..p],&task[..t],&cmd[..c])?;
    let count=read(OTHER,&mut status)?;
    if &status[..count] != b"closed\n" {return None;}
    let count=read(PCM,&mut status)?;
    (stream(&status[..count])? == (tid,trigger)).then_some(result)
}

/// A single launcher event loop owns the zero-initialized history.
/// # Safety
/// history points to an exclusive, initialized zx_sony_history.
#[cfg(target_os="linux")]
#[no_mangle]
pub unsafe extern "C" fn zx_sony_pcm(history: *mut History, time: u64, idle: u32) -> u32 {
    extern "C" {
        fn open(path:*const u8, flags:i32, ...) -> i32;
        fn read(fd:i32, dst:*mut u8, n:usize) -> isize;
        fn close(fd:i32) -> i32;
    }
    let Some(h) = (unsafe { history.as_mut() }) else {return 0;};
    let sample=if idle==1 {
        capture(|path,buf| {
            let fd=unsafe {open(path.as_ptr(),0x80000)}; // O_RDONLY | O_CLOEXEC
            if fd<0 {return None;}
            let n=unsafe {read(fd,buf.as_mut_ptr(),buf.len())};
            unsafe { close(fd); }
            (n>0 && (n as usize)<buf.len()).then_some(n as usize)
        })
    }else{None};
    h.observe(time,sample).map_or(0,|(rate,bits)| (rate<<8)|bits)
}
#[cfg(test)]
mod tests {
    use super::*;

    const STATUS: &[u8] = b"state: RUNNING\nowner_pid   : 794\ntrigger_time: 1584.118673325\nhw_ptr      : 933520\nappl_ptr    : 977624\n";
    const PARAMS: &[u8] = b"format: S16_LE\nsubformat: STD\nchannels: 2\nrate: 48000 (48000/1)\n";
    const FX: &[u8] = b"format: S32_LE\nchannels: 2\nrate: 192000 (192000/1)\n";
    const TASK: &[u8] = b"Name:\tSoundServiceFw\nTgid:\t517\nPid:\t794\n";
    const CMD: &[u8] = b"/system/vendor/sony/bin/hagodaemon\0SoundServiceFw\0capabilities=23\0";

    #[test]
    fn recheck_owner_and_exclude_other_pcm() {
        for mode in 0..=3 {
            let mut seen=false;
            let r=capture(|path,dst| {
                let data:&[u8]=match path {
                    b"/proc/asound/card0/pcm4p/sub0/status\0" => {
                        if mode==1 && seen {b"closed\n"} else {seen=true; STATUS}
                    },
                    b"/proc/asound/card0/pcm0p/sub0/status\0" if mode!=2 => b"closed\n",
                    b"/proc/794/status\0"=>TASK,
                    b"/proc/517/cmdline\0" if mode!=3=>CMD,
                    b"/proc/asound/card0/pcm4p/sub0/hw_params\0"=>PARAMS,
                    _=>return None,
                };
                dst[..data.len()].copy_from_slice(data);Some(data.len())
            });
            assert_eq!(r.is_some(),mode==0);
        }
    }

    #[test]
    fn stock_hx_mp3_pcm4_trace() {
        // Two consecutive ZX300A samples. Output format, not MP3 bit depth.
        let params=b"format: S32_LE\nchannels: 2\nrate: 176400 (176400/1)\n";
        let task=b"Name:\tSoundServiceFw\nTgid:\t564\nPid:\t858\n";
        let first=b"state: RUNNING\nowner_pid   : 858\ntrigger_time: 71.182749080\nhw_ptr      : 18638264\n";
        let next=b"state: RUNNING\nowner_pid   : 858\ntrigger_time: 71.182749080\nhw_ptr      : 18952832\n";
        let mut h=History::default();
        assert_eq!(h.observe(176931,parse(first,params,task,CMD)),None);
        assert_eq!(h.observe(178657,parse(next,params,task,CMD)),Some((176400,32)));
        assert_eq!(h.observe(179307,parse(next,params,task,CMD)),None);
    }
    #[test]
    fn only_the_real_thread_and_its_own_group_qualify() {
        let read = |s: &[u8], p: &[u8], t: &[u8], cmd: &[u8]| parse(s,p,t,cmd);
        assert_eq!(read(STATUS,PARAMS,TASK,CMD).unwrap().rate,48000);
        assert!(read(STATUS,FX,b"Name: cloud-player\nPid: 794\nTgid: 794\n",CMD).is_none());
        assert!(read(STATUS,FX,TASK,b"/system/vendor/sony/bin/hagodaemon\0OneTrackPlayerService\0SoundServiceFw\0").is_none());
        assert!(read(STATUS,FX,b"Name: SoundServiceFw\nPid: 795\nTgid: 517\n",CMD).is_none());
        assert!(read(b"closed\n",FX,TASK,CMD).is_none());
        assert!(read(STATUS,b"channels: 2\nformat: S32_LE\nrate: 192000x\n",TASK,CMD).is_none());
        assert!(read(STATUS,b"channels: 2\nformat: S32_LE\nrate: 192000\nrate: 48000\n",TASK,CMD).is_none());
    }

    #[test]
    fn require_fresh_progress_in_the_same_stream() {
        let mut p = parse(STATUS, PARAMS, TASK, CMD).unwrap();
        let mut history = History::default();
        assert_eq!(history.observe(1000,Some(p)),None);
        assert_eq!(history.observe(2000,Some(p)),None);
        p.pointer+=48000;
        assert_eq!(history.observe(3000,Some(p)),Some((48000,16)));
        p.pointer+=48000;p.trigger+=1;
        assert_eq!(history.observe(4000,Some(p)),None);
        p.pointer+=48000;p.group+=1;
        assert_eq!(history.observe(5000,Some(p)),None);
        assert_eq!(history.observe(5100,None),None);
        p.pointer+=48000;
        assert_eq!(history.observe(6000,Some(p)),None);
        p.pointer+=48000;
        assert_eq!(history.observe(10000,Some(p)),None);
        let mut high = parse(STATUS, FX, TASK, CMD).unwrap();
        assert_eq!(history.observe(11000,Some(high)),None);
        high.pointer+=192000;
        assert_eq!(history.observe(12000,Some(high)),Some((192000,32)));
        high.pointer+=192000;
        assert_eq!(history.observe(11999,Some(high)),None);
    }
}
