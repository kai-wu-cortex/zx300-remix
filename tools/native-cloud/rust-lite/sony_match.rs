// SPDX-License-Identifier: MIT
//! Corroborate an RX2 handoff while the Sony signal page is visible.
//! MediaStoreService shares the PlayerService process. Its descriptor
//! advancing alongside PCM4 is evidence of a read, not proof of decoding.

#[repr(C)]
#[derive(Default, Copy, Clone, PartialEq, Eq)]
pub struct ReadPoint {
    time: u64,
    trigger: u64,
    incarnation: u64,
    tid: u32,
    pid: u32,
    fd: u32,
    pos: u32,
}

fn player(cmd: &[u8]) -> bool {
    cmd.starts_with(b"/system/vendor/sony/bin/hagodaemon\0MediaStoreService\0PlayerService\0")
}

fn other_media(path: &[u8]) -> bool {
    if !path.starts_with(b"/") {return false;}
    let p=path.strip_suffix(b" (deleted)").unwrap_or(path);
    // Refuse ambiguity even if Sony has merely pre-opened the next song.
    if p.starts_with(b"/contents/MUSIC/") {return true;}
    let Some(dot)=p.iter().rposition(|&c| c==b'.') else {return false;};
    let suffix=&p[dot+1..];
    b"mp3 flac wav wave m4a aac alac dsf dff aif aiff wma atrac oma aa3 ape ogg opus mp4"
        .split(|&x| x==b' ').any(|ext| ext.eq_ignore_ascii_case(suffix))
}

impl ReadPoint {
    fn update(&mut self,mut current:Self,info:&[u8],size:u32,pcm_advanced:bool)->bool {
        let old=core::mem::take(self);
        let flags=super::field(info,"flags").and_then(|s|u32::from_str_radix(s,8).ok());
        let Some(pos)=super::number(info,"pos") else {return false;};
        // Linux O_PATH must not count as a read descriptor.
        if !matches!(flags,Some(f) if f & (0o10000000|3)==0) || pos>size || size==0
            || current.trigger==0 || current.incarnation==0 || current.pid<2 || current.tid<2 {
            return false;
        }
        current.pos=pos;
        *self=current;
        let elapsed=current.time.saturating_sub(old.time);
        pcm_advanced && (100..=2200).contains(&elapsed) && old.pos<pos &&
            (Self {time:current.time,pos,..old})==current
    }
}

/// # Safety
/// The byte slice comes from a bounded cmdline or readlink call.
#[no_mangle]
pub unsafe extern "C" fn zx_sony_reader_kind(cmd:u32, data:*const u8, len:usize)->u32 {
    if data.is_null() || !(1..1024).contains(&len) {return 0;}
    let data=unsafe{core::slice::from_raw_parts(data,len)};
    match cmd {
        1=>player(data) as u32,
        2=>other_media(data) as u32,
        _=>0,
    }
}

/// # Safety
/// The event loop owns two distinct, initialized ReadPoint values. The fdinfo
/// buffer is valid for the given length and cannot alias either value.
#[no_mangle]
pub unsafe extern "C" fn zx_sony_read_progress(history:*mut ReadPoint, point:*const ReadPoint,
    data:*const u8, len:usize, size:u32, playing:u32)->u32 {
    let Some(h)=(unsafe {history.as_mut()}) else {return 0;};
    if point.is_null() || data.is_null() || !(1..512).contains(&len) {
        *h=ReadPoint::default();
        return 0;
    }
    let p=unsafe{*point};
    let info=unsafe{core::slice::from_raw_parts(data,len)};
    h.update(p,info,size,playing==1) as u32
}

#[cfg(test)]
mod tests {
    use super::*;
    const INFO: &[u8] = b"pos:\t474661\nflags:\t0100000\n";
    const NEXT: &[u8] = b"pos:\t502309\nflags:\t0100000\n";
    const SAMPLE: ReadPoint = ReadPoint {
        time: 1603720, trigger: 1584118673325, incarnation: 826,
        tid: 794, pid: 284, fd: 25, pos: 0,
    };
    const LATER: ReadPoint = ReadPoint { time: 1605410, ..SAMPLE };
    #[test]
    fn shared_service_only_and_ambiguous_descriptors() {
        let cmd=b"/system/vendor/sony/bin/hagodaemon\0MediaStoreService\0PlayerService\0userAndGroup=system,system\0";
        assert!(player(cmd));
        assert!(!player(b"/bin/logwrapper\0/system/vendor/sony/bin/hagodaemon\0MediaStoreService\0PlayerService\0"));
        assert!(!player(b"/system/vendor/sony/bin/hagodaemon\0MediaStoreService\0OneTrackPlayerService\0"));
        assert!(!player(b"/system/vendor/sony/bin/hagodaemon\0MediaStoreService\0PlayerService"));
        assert!(other_media(b"/contents/MUSIC/another.bin"));
        assert!(other_media(b"/mnt/ext1/another.FLAC (deleted)"));
        assert!(other_media(b"/mnt/External/foo.DsF"));
        assert!(!other_media(b"/data/media/database.db"));
        assert!(!other_media(b"socket:[54321]"));
    }
    #[test]
    fn only_concurrent_playback_and_read_progress() {
        let mut prior=ReadPoint::default();
        assert!(!prior.update(SAMPLE,INFO,2473509,false));
        assert!(prior.update(LATER,NEXT,2473509,true));
        for point in [
            ReadPoint {time: 1603721,..LATER}, ReadPoint {time: 1607000,..LATER},
            ReadPoint {time: 1600000,..LATER}, ReadPoint {trigger: 92,..LATER},
            ReadPoint {incarnation: 827,..LATER}, ReadPoint {pid: 777,..LATER},
            ReadPoint {tid: 795,..LATER}, ReadPoint {fd: 26,..LATER},
        ] {
            prior.update(SAMPLE,INFO,2473509,false);
            assert!(!prior.update(point,NEXT,2473509,true));
        }
        for info in [INFO, b"pos: 475000\nflags: 0100002\n", b"pos: 1\nflags: 0\n",
                     b"pos: 475000\npos: 475000\nflags: 0\n", b"pos: 475000\n",
                     b"pos: 2473510\nflags: 0\n", b"pos: 475000\nflags: 010000000\n"] {
            prior.update(SAMPLE,INFO,2473509,false);
            assert!(!prior.update(LATER,info,2473509,true));
        }
        prior.update(SAMPLE,INFO,2473509,false);
        assert!(!prior.update(LATER,NEXT,2473509,false));
        prior.update(SAMPLE,INFO,2473509,false);
        assert!(!prior.update(SAMPLE,b"",2473509,false));
        assert!(!prior.update(LATER,NEXT,2473509,true));
    }
}
