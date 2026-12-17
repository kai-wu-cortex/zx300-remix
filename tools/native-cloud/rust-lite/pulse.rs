// SPDX-License-Identifier: MIT
//! Hot fields of an acknowledged status poll. No formatting runtime or heap.
//! The normal status response is still the authoritative full snapshot.
use core::ffi::{c_char, CStr};

#[repr(C)]
pub struct Pulse {
    phase: *const c_char,
    cache_phase: *const c_char,
    song_id: *const c_char,
    ticket: *const c_char,
    flags: u32,
    elapsed: u32,
    volume: u32,
    received: u32,
    total: u32,
    index: u32,
    absolute: u32,
    tracks: u32,
    buffered: u32,
    size: u32,
}

pub(crate) struct Writer<'a> {
    pub(crate) buf: &'a mut [u8],
    pub(crate) pos: usize,
}

impl Writer<'_> {
    pub(crate) fn push(&mut self, s: &[u8]) -> Option<()> {
        self.buf.get_mut(self.pos..self.pos + s.len())?.copy_from_slice(s);
        self.pos += s.len();
        Some(())
    }

    pub(crate) fn number(&mut self, mut n: u64) -> Option<()> {
        let mut scratch = [0; 20];
        let mut i = scratch.len();
        loop {
            i -= 1;
            scratch[i] = b'0' + (n % 10) as u8;
            n /= 10;
            if n == 0 { return self.push(&scratch[i..]); }
        }
    }

    fn flag(&mut self, name: &[u8], value: bool) -> Option<()> {
        self.push(name)?;
        self.push(if value { b"true" } else { b"false" })
    }

    fn field(&mut self, name: &[u8], n: u32) -> Option<()> {
        self.push(name)?;
        self.number(n as u64)
    }
}

// SAFETY: strings passed through the adapter are NUL-terminated for this call.
// Only bounded ASCII words and digits enter raw JSON. Unusual input uses C.
unsafe fn encode(p: &Pulse, out: &mut [u8]) -> Option<usize> {
    let mut w = Writer { buf: out, pos: 0 };
    let text = |ptr: *const c_char| {
        if ptr.is_null() { None } else { Some(unsafe { CStr::from_ptr(ptr) }.to_bytes()) }
    };
    let phase = text(p.phase)?;
    let cache = text(p.cache_phase)?;
    let song = text(p.song_id)?;
    let ticket = text(p.ticket)?;
    let word = |s: &[u8]| (1..=16).contains(&s.len()) && s.iter().all(u8::is_ascii_lowercase);
    if !word(phase) || !word(cache) || song.len() > 18 || !song.iter().all(u8::is_ascii_digit)
        || ticket.len() > 31 || !ticket.iter().all(u8::is_ascii_digit)
        || (p.tracks != 0 && (ticket.is_empty() || p.absolute >= p.tracks)) || p.index >= 20
    {
        return None;
    }
    w.push(b"{\"phase\":\"")?;
    w.push(phase)?;
    w.flag(b"\",\"offline\":", p.flags & 1 != 0)?;
    w.flag(b",\"offlineOnly\":", p.flags & 2 != 0)?;
    w.field(b",\"elapsed\":", p.elapsed)?;
    w.field(b",\"volume\":", p.volume)?;
    w.flag(b",\"paused\":", p.flags & 4 != 0)?;
    w.flag(b",\"running\":", p.flags & 8 != 0)?;
    w.flag(b",\"waiting\":", p.flags & 16 != 0)?;
    w.flag(b",\"liked\":", p.flags & 32 != 0)?;
    w.field(b",\"received\":", p.received)?;
    w.field(b",\"total\":", p.total)?;
    w.field(b",\"index\":", p.index)?;
    if p.tracks != 0 {
        w.push(b",\"catalog\":\"")?;
        w.push(ticket)?;
        w.field(b"\",\"catalogIndex\":", p.absolute)?;
        w.field(b",\"catalogTotal\":", p.tracks)?;
    }
    w.push(b"}\0")?;
    let split = w.pos;
    w.push(b"{\"target\":\"")?;
    w.push(if p.flags & 64 != 0 { b"next" } else { b"current" })?;
    w.push(b"\",\"phase\":\"")?;
    w.push(cache)?;
    w.push(b"\",\"songId\":\"")?;
    w.push(song)?;
    w.field(b"\",\"received\":", p.buffered)?;
    w.field(b",\"total\":", p.size)?;
    w.push(b",\"percent\":")?;
    if p.size == 0 { w.push(b"-1")?; }
    else { w.number(p.buffered as u64 * 100 / p.size as u64)?; }
    w.push(b"}\0")?;
    Some(split)
}

/// # Safety
/// p and its four NUL-terminated strings must be readable. out must be a
/// separate writable region of cap bytes. A zero return invalidates both rows.
#[no_mangle]
pub unsafe extern "C" fn zx_status_rows(p: *const Pulse, out: *mut u8, cap: usize) -> usize {
    if p.is_null() || out.is_null() || cap > 1024 { return 0; }
    unsafe { core::ptr::write_bytes(out, 0, cap) };
    unsafe { encode(&*p, core::slice::from_raw_parts_mut(out, cap)) }.unwrap_or(0)
}

fn cursor(path: &[u8]) -> Option<[u32; 3]> {
    let mut fields = path.split(|&b| b == b'/');
    let mut out = [0u32; 3];
    for n in &mut out {
        let s = fields.next()?;
        if !(1..=10).contains(&s.len()) || !s.iter().all(u8::is_ascii_digit) { return None; }
        for &b in s { *n = n.checked_mul(10)?.checked_add((b - b'0') as u32)?; }
    }
    fields.next().is_none().then_some(out)
}

/// # Safety
/// src points to len readable bytes. dst points to three separate writable u32s.
#[no_mangle]
pub unsafe extern "C" fn zx_status_cursor(src: *const u8, len: usize, dst: *mut u32) -> u32 {
    if src.is_null() || dst.is_null() || !(5..=32).contains(&len) { return 0; }
    let Some(values) = cursor(unsafe { core::slice::from_raw_parts(src, len) }) else { return 0; };
    unsafe { core::ptr::copy_nonoverlapping(values.as_ptr(), dst, 3) };
    1
}

/// Metadata for display only. Playback still validates the actual file and
/// sidecar. Paths include the stream worker pid, so a retry is a new key.
#[repr(C)]
pub struct QualityKey {
    at: u64,
    play: u32,
    queue: u32,
    path: [u8; 512],
}

/// # Safety
/// key is a unique, initially zeroed instance. path is a separate buffer
/// of length bytes. The caller never reuses an unsuccessful sidecar read.
#[no_mangle]
pub unsafe extern "C" fn zx_quality_reuse(key: *mut QualityKey, now: u64, play: u32,
    queue: u32, path: *const u8, length: usize) -> u32 {
    if key.is_null() || path.is_null() || !(1..512).contains(&length) { return 0; }
    let (k, value) = unsafe { (&mut *key, core::slice::from_raw_parts(path,length)) };
    if k.play == play && k.queue == queue && now.saturating_sub(k.at) < 2000 &&
        now >= k.at && k.path[length] == 0 && k.path[..length] == *value {
        return 1;
    }
    k.at = now;
    k.play = play;
    k.queue = queue;
    k.path[..length].copy_from_slice(value);
    k.path[length] = 0;
    0
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn metadata_memo_never_survives_replay_retry_expiry_or_clock_reset() {
        let mut key = QualityKey { at:0, play:0, queue:0, path:[0;512] };
        let mut hit = |t,p,q,path:&[u8]| unsafe {
            zx_quality_reuse(&mut key,t,p,q,path.as_ptr(),path.len()) != 0
        };
        assert!(!hit(0,1,1,b"stream-1"));
        assert!(hit(1999,1,1,b"stream-1"));
        assert!(!hit(2000,1,1,b"stream-1"));
        assert!(!hit(2001,1,1,b"stream-2"));
        assert!(!hit(2002,1,1,b"stream"));
        assert!(!hit(2003,2,1,b"stream"));
        assert!(!hit(2004,2,2,b"stream"));
        assert!(!hit(10,2,2,b"stream"));
        assert!(!hit(11,2,2,b""));
    }
    fn fixture() -> Pulse {
        Pulse {
            phase:b"playing\0".as_ptr().cast(), cache_phase:b"downloading\0".as_ptr().cast(),
            song_id:b"55\0".as_ptr().cast(), ticket:b"12345678901234567890\0".as_ptr().cast(),
            flags:75, elapsed:u32::MAX, volume:22, received:987, total:987, index:3,
            absolute:140, tracks:211, buffered:333333333, size:500000000,
        }
    }

    #[test]
    fn exact_status_with_next_song_and_no_duplicate_queue() {
        let mut buf = [0; 768];
        let mut p = fixture();
        let split = unsafe { encode(&p, &mut buf) }.unwrap();
        assert_eq!(&buf[..split],b"{\"phase\":\"playing\",\"offline\":true,\"offlineOnly\":true,\"elapsed\":4294967295,\"volume\":22,\"paused\":false,\"running\":true,\"waiting\":false,\"liked\":false,\"received\":987,\"total\":987,\"index\":3,\"catalog\":\"12345678901234567890\",\"catalogIndex\":140,\"catalogTotal\":211}\0");
        assert!(buf[split..].starts_with(b"{\"target\":\"next\",\"phase\":\"downloading\",\"songId\":\"55\",\"received\":333333333,\"total\":500000000,\"percent\":66}\0"));
        let used = split + buf[split..].iter().position(|&x| x==0).unwrap() + 1;
        for n in 0..used { assert!(unsafe { encode(&p, &mut buf[..n]) }.is_none()); }
        p.song_id=b"1\"2\0".as_ptr().cast();
        assert!(unsafe { encode(&p,&mut buf) }.is_none());
        p.song_id=core::ptr::null();
        assert!(unsafe { encode(&p,&mut buf) }.is_none());
    }

    #[test]
    fn strict_independent_cursors() {
        assert_eq!(cursor(b"0/21/4294967295"),Some([0,21,u32::MAX]));
        for s in ["1/2", "0/0/3/4", "1//1", "+1/2/3", "1/2/3?", "1/2/4294967296", "1/2/00000000000"] {
            assert_eq!(cursor(s.as_bytes()),None);
        }
    }
}
