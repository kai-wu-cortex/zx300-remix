// SPDX-License-Identifier: MIT
//! Emit one compact catalog row directly into the scan worker's scratch
//! space. Input still comes from verified cache_metadata(), never raw JSON.
//! Keep field order, escapes and integer formatting identical to cJSON.

use core::ffi::{c_char, CStr};

#[repr(C)]
pub struct Fields {
    id: *const c_char,
    name: *const c_char,
    artist: *const c_char,
    level: *const c_char,
    format: *const c_char,
    duration: i32,
    art: u32,
}

struct Row<'a> {
    out: &'a mut [u8],
    used: usize,
}

impl Row<'_> {
    fn push(&mut self, bytes: &[u8]) -> Option<()> {
        let end = self.used.checked_add(bytes.len())?;
        self.out.get_mut(self.used..end)?.copy_from_slice(bytes);
        self.used = end;
        Some(())
    }

    fn string(&mut self, bytes: &[u8]) -> Option<()> {
        if bytes.len() > self.out.len() - self.used { return None; }
        self.push(b"\"")?;
        let mut start = 0;
        for (i, &b) in bytes.iter().enumerate() {
            // Most names, including multibyte UTF-8, are one unchanged run.
            let escape = match b {
                b'"' | b'\\' => b,
                8 => b'b',
                12 => b'f',
                b'\n' => b'n',
                b'\r' => b'r',
                b'\t' => b't',
                0..=31 => b'u',
                _ => continue,
            };
            self.push(&bytes[start..i])?;
            self.push(&[b'\\', escape])?;
            if escape == b'u' {
                const HEX: &[u8] = b"0123456789abcdef";
                self.push(&[b'0', b'0', HEX[(b >> 4) as usize], HEX[(b & 15) as usize]])?;
            }
            start = i + 1;
        }
        self.push(&bytes[start..])?;
        self.push(b"\"")
    }

    fn integer(&mut self, value: i32) -> Option<()> {
        if value < 0 { self.push(b"-")?; }
        let mut n = value.unsigned_abs();
        let mut digits = [0u8; 10];
        let mut at = digits.len();
        loop {
            at -= 1;
            digits[at] = b'0' + (n % 10) as u8;
            n /= 10;
            if n == 0 { break; }
        }
        self.push(&digits[at..])
    }

    fn emit(&mut self, id: &[u8], name: &[u8], artist: &[u8], duration: i32,
            art: bool, quality: Option<(&[u8], &[u8])>) -> Option<usize> {
        if !(1..=18).contains(&id.len()) || !id.iter().all(u8::is_ascii_digit) {
            return None;
        }
        self.push(b"{\"id\":\"")?;
        self.push(id)?;
        self.push(b"\",\"name\":")?;
        self.string(if name.is_empty() { id } else { name })?;
        self.push(b",\"artist\":")?;
        self.string(artist)?;
        self.push(b",\"duration\":")?;
        self.integer(duration)?;
        self.push(if art { b",\"artLocal\":true" } else { b",\"artLocal\":false" })?;
        if let Some((level, format)) = quality {
            self.push(b",\"quality\":{\"level\":")?;
            self.string(level)?;
            self.push(b",\"format\":")?;
            self.string(format)?;
            self.push(b"}")?;
        }
        self.push(b"}\0")?;
        Some(self.used - 1)
    }
}

/// Success returns the JSON length excluding its NUL terminator. On zero,
/// discard the scratch contents and use the original unbounded row encoder.
///
/// # Safety
/// fields points to an initialized C struct. Its non-null strings must be
/// readable through their terminator. dst is a disjoint writable cap-byte
/// buffer. No pointers escape the call.
#[no_mangle]
pub unsafe extern "C" fn zx_library_row(fields: *const Fields, dst: *mut u8, cap: usize) -> usize {
    if fields.is_null() || dst.is_null() || !(1..=1025).contains(&cap) { return 0; }
    let f = unsafe { &*fields };
    if f.id.is_null() || f.name.is_null() || f.artist.is_null() || f.art > 1 ||
        f.level.is_null() != f.format.is_null() { return 0; }
    let quality = if f.level.is_null() { None } else {
        Some(unsafe { (CStr::from_ptr(f.level).to_bytes(), CStr::from_ptr(f.format).to_bytes()) })
    };
    unsafe {
        // The C scratch buffer can be uninitialized.
        core::ptr::write_bytes(dst, 0, cap);
        let mut row = Row { out: core::slice::from_raw_parts_mut(dst, cap), used: 0 };
        row.emit(CStr::from_ptr(f.id).to_bytes(), CStr::from_ptr(f.name).to_bytes(),
                 CStr::from_ptr(f.artist).to_bytes(), f.duration, f.art != 0, quality).unwrap_or(0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use core::ptr::null;

    #[test]
    fn escapes_unchanged_utf8_and_optional_quality() {
        let mut out = [0; 1025];
        let mut row = Row { out: &mut out, used: 0 };
        let n = row.emit(b"000123", "甲 / \"乙\"".as_bytes(), b"\\\x08\x0c\n\r\t\x01\x1e",
            i32::MIN, true, Some((b"lossless", b"flac"))).unwrap();
        let expected = r#"{"id":"000123","name":"甲 / \"乙\"","artist":"\\\b\f\n\r\t\u0001\u001e","duration":-2147483648,"artLocal":true,"quality":{"level":"lossless","format":"flac"}}"#;
        assert_eq!(&out[..n], expected.as_bytes());
        assert_eq!(out[n], 0);
    }

    #[test]
    fn exactly_one_terminator_and_no_writes_past_cap() {
        let f = Fields { id: b"0\0".as_ptr().cast(), name: b"\0".as_ptr().cast(),
                         artist: b"\0".as_ptr().cast(), level: null(), format: null(),
                         duration: 0, art: 0 };
        let expected = br#"{"id":"0","name":"0","artist":"","duration":0,"artLocal":false}"#;
        for cap in 0..=expected.len()+1 {
            let mut buf = [0x77; 128];
            let n = unsafe { zx_library_row(&f, buf.as_mut_ptr(), cap) };
            assert!(buf[cap..].iter().all(|&v| v == 0x77));
            if cap <= expected.len() { assert_eq!(n, 0); }
            else {
                assert_eq!(&buf[..n], expected);
                assert_eq!(buf[n], 0);
            }
        }
    }

    #[test]
    fn oversized_escaped_metadata_falls_back_without_truncation() {
        let mut out = [0; 1025];
        let mut row = Row { out: &mut out, used: 0 };
        assert!(row.emit(b"1", &[1; 220], b"", 0, false, None).is_none());
        row.used = 0;
        assert!(row.emit(b"2", &[b'a'; 2400], b"", 1, true, None).is_none());
        row.used = 0;
        assert!(row.emit(b"3", b"Title", b"Artist", i32::MAX, false, None).is_some());
    }
}
