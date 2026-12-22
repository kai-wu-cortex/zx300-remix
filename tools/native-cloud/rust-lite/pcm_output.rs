// SPDX-License-Identifier: MIT
//! Read only the current PCM4 hardware format for the analyzer.
//! A sample describes the output, never the decoder or the active effects.

#[repr(C)]
#[derive(Default, Clone, Copy, PartialEq, Eq)]
struct Reading {
    trigger: u64, pointer: u64, tid: u32, rate: u32, bits: u32,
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
fn parse(status: &[u8], params: &[u8]) -> Option<Reading> {
    let (tid,trigger) = stream(status)?;
    if number(params,"channels")? != 2 { return None; }
    let rate: u32 = field(params,"rate")?.split_ascii_whitespace().next()?.parse().ok()?;
    if !matches!(rate,32000|44100|48000|88200|96000|176400|192000) { return None; }
    let bits = match field(params,"format")? {"S16_LE"=>16,"S24_LE"=>24,"S32_LE"=>32,_=>return None};
    Some(Reading { trigger, pointer: field(status,"hw_ptr")?.parse().ok()?, tid, rate, bits })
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

// Recheck the stream after reading its format to reject a concurrent reopen.
#[cfg(any(target_os="linux", test))]
fn capture(mut read: impl FnMut(&[u8], &mut [u8]) -> Option<usize>) -> Option<Reading> {
    const PCM: &[u8] = b"/proc/asound/card0/pcm4p/sub0/status\0";
    const OTHER: &[u8] = b"/proc/asound/card0/pcm0p/sub0/status\0";
    const PARAMS: &[u8] = b"/proc/asound/card0/pcm4p/sub0/hw_params\0";
    let (mut status,mut params) = ([0;512],[0;512]);
    let n=read(PCM,&mut status)?;
    let (tid,trigger)=stream(&status[..n])?;
    let p=read(PARAMS,&mut params)?;
    let result=parse(&status[..n],&params[..p])?;
    let count=read(OTHER,&mut status)?;
    if &status[..count] != b"closed\n" {return None;}
    let count=read(PCM,&mut status)?;
    (stream(&status[..count])? == (tid,trigger)).then_some(result)
}

/// A single launcher event loop owns the zero-initialized history.
/// # Safety
/// history points to an exclusive, initialized zx_pcm_history.
#[cfg(target_os="linux")]
#[no_mangle]
pub unsafe extern "C" fn zx_pcm_observe(history: *mut History, time: u64, idle: u32) -> u32 {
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

    #[test]
    fn reject_reopen_and_concurrent_pcm() {
        for mode in 0..=3 {
            let mut seen=false;
            let r=capture(|path,dst| {
                let data:&[u8]=match path {
                    b"/proc/asound/card0/pcm4p/sub0/status\0" => {
                        if mode==1 && seen {b"closed\n"} else {seen=true; STATUS}
                    },
                    b"/proc/asound/card0/pcm0p/sub0/status\0" if mode!=2 => b"closed\n",
                    b"/proc/asound/card0/pcm4p/sub0/hw_params\0" if mode!=3=>PARAMS,
                    _=>return None,
                };
                dst[..data.len()].copy_from_slice(data);Some(data.len())
            });
            assert_eq!(r.is_some(),mode==0);
        }
    }

    #[test]
    fn parse_hardware_format_only() {
        let p=parse(STATUS, PARAMS).unwrap();
        assert_eq!((p.rate,p.bits),(48000,16));
        assert!(parse(b"closed\n",FX).is_none());
        assert!(parse(STATUS,b"channels: 2\nformat: S32_LE\nrate: 192000x\n").is_none());
        assert!(parse(STATUS,b"channels: 2\nformat: S32_LE\nrate: 192000\nrate: 48000\n").is_none());
        assert!(parse(STATUS,b"channels: 1\nformat: S32_LE\nrate: 48000\n").is_none());
    }

    #[test]
    fn require_fresh_progress_in_the_same_stream() {
        let mut p = parse(STATUS, PARAMS).unwrap();
        let mut history = History::default();
        assert_eq!(history.observe(1000,Some(p)),None);
        assert_eq!(history.observe(2000,Some(p)),None);
        p.pointer+=48000;
        assert_eq!(history.observe(3000,Some(p)),Some((48000,16)));
        p.pointer+=48000;p.trigger+=1;
        assert_eq!(history.observe(4000,Some(p)),None);
        p.pointer+=48000;p.tid+=1;
        assert_eq!(history.observe(5000,Some(p)),None);
        assert_eq!(history.observe(5100,None),None);
        p.pointer+=48000;
        assert_eq!(history.observe(6000,Some(p)),None);
        p.pointer+=48000;
        assert_eq!(history.observe(10000,Some(p)),None);
        let mut high = parse(STATUS, FX).unwrap();
        assert_eq!(history.observe(11000,Some(high)),None);
        high.pointer+=192000;
        assert_eq!(history.observe(12000,Some(high)),Some((192000,32)));
        high.pointer+=192000;
        assert_eq!(history.observe(11999,Some(high)),None);
    }
}
