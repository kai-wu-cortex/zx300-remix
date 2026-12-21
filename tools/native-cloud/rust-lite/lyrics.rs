// SPDX-License-Identifier: MIT
//! Prepare the UI's compact LRC timeline once per lyric revision. A cue is
//! milliseconds * (UTF-16 length + 1) + UTF-16 line start. At 65535 bytes
//! even the largest allowed cue fits exactly in a JS double. Unusual syntax
//! or excessive work falls back to the existing QML parser, never truncates.
use super::pulse::Writer;

const MAX_CUES: usize = 768;
const LIMIT: usize = 65535;

fn uint(s: &str) -> Option<u64> {
    if s.is_empty() { return None; }
    s.as_bytes().iter().try_fold(0u64, |x, &d| {
        if !d.is_ascii_digit() { return None; }
        x.checked_mul(10)?.checked_add((d - b'0') as u64)
    })
}

fn millis(tag: &str) -> Option<u32> {
    let (m, tail) = tag.split_once(':')?;
    let (s, frac) = match tail.split_once('.') {
        None => (tail, 0),
        Some((s, f)) if f.len() <= 3 => (s, uint(f)? * [1000, 100, 10, 1][f.len()]),
        _ => return None,
    };
    let t = uint(m)?.checked_mul(60000)?.checked_add(uint(s)?.checked_mul(1000)?)?;
    t.checked_add(frac)?.try_into().ok()
}

fn space(c: char) -> bool {
    // JS trim treats BOM as whitespace but not NEXT LINE.
    c == '\u{feff}' || (c.is_whitespace() && c != '\u{85}')
}

fn index(text: &str, out: &mut [u8]) -> Option<usize> {
    if text.len() > LIMIT { return None; }
    let stride = (text.encode_utf16().count() + 1) as u64;
    let mut cues = [0u64; MAX_CUES];
    let mut n = 0;
    let mut start = 0;
    for line in text.split('\n') {
        let keep = n;
        let mut rest = line;
        let mut words = false;
        while let Some((before, raw)) = rest.split_once('[') {
            let (tag, after) = raw.split_once(']')?;
            if tag.contains('[') { return None; }
            words |= before.chars().any(|c| !space(c));
            if tag.as_bytes().first().is_some_and(u8::is_ascii_digit) {
                let at = millis(tag)?;
                *cues.get_mut(n)? = u64::from(at) * stride + start;
                n += 1;
            }
            rest = after;
        }
        if !words && rest.chars().all(space) { n = keep; }
        start += line.encode_utf16().count() as u64 + 1;
    }
    if n == 0 { return None; }
    cues[..n].sort_unstable();
    let mut w = Writer {buf:out, pos:0};
    w.push(b"[")?;
    for (i,&v) in cues[..n].iter().enumerate() {
        if i > 0 { w.push(b",")?; }
        w.number(v)?;
    }
    w.push(b"]\0")?;
    Some(w.pos - 1)
}

/// # Safety
/// src must point to len readable bytes. out is a separate writable region
/// of cap bytes, initialized before exposing it as a Rust slice. Zero means
/// no complete index is available and the caller must ignore the scratch.
#[no_mangle]
pub unsafe extern "C" fn zx_lyric_index(src:*const u8,len:usize,out:*mut u8,cap:usize)->usize {
    if src.is_null() || out.is_null() || !(1..=LIMIT).contains(&len) || !(4..=12800).contains(&cap) {
        return 0;
    }
    let Ok(text) = core::str::from_utf8(unsafe { core::slice::from_raw_parts(src,len) }) else {return 0};
    unsafe { core::ptr::write_bytes(out,0,cap) };
    index(text,unsafe { core::slice::from_raw_parts_mut(out,cap) }).unwrap_or(0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shared_reordered_unicode_and_duplicate_cues() {
        let s="[ar:例]\r\n[00:03.25][0:01]🌊夜\r\n[0:01.0]风\n[0:00] \u{feff}";
        let stride=s.encode_utf16().count()+1;
        let a=s.split_once("[00:03").unwrap().0.encode_utf16().count();
        let b=s.split_once("[0:01.0]").unwrap().0.encode_utf16().count();
        let mut out=[0u8;128];
        let n=index(s,&mut out).unwrap();
        assert_eq!(core::str::from_utf8(&out[..n]).unwrap(),format!("[{},{},{}]",1000*stride+a,1000*stride+b,3250*stride+a));
        assert_eq!(out[n],0);
        assert!(index(s,&mut out[..n]).is_none());
    }

    #[test]
    fn no_truncation_or_partial_index() {
        let mut out=[0;12800];
        for s in ["[00:00]ok\n[02:01.0005]extra", "[[00:00]]x", "[00:00]ok\n[1:]bad",
                  "[999999999999999999:12]o", "[00:01]  \t", "[00:00]a\n[unclosed"] {
            assert!(index(s,&mut out).is_none());
        }
        assert!(index(&"[00:00]x\n".repeat(MAX_CUES),&mut out).is_some());
        assert!(index(&"[00:00]x\n".repeat(MAX_CUES+1),&mut out).is_none());
        assert!(index(&"[00:00]x\n".repeat(8192),&mut out).is_none());
    }

    #[test]
    fn strictly_match_supported_qml_precision() {
        assert_eq!(millis("0:0.123"),Some(123));
        assert_eq!(millis("00:12.5"),Some(12500));
        assert_eq!(millis("71582:47.295"),Some(u32::MAX));
        assert_eq!(millis("71582:47.296"),None);
        assert_eq!(millis("0:3."),None);
        assert_eq!(millis("0:1.0005"),None);
    }
}
