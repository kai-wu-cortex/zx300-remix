// SPDX-License-Identifier: MIT
//! One immutable, generation-scoped compressed track. The caller binds the
//! loopback listener, pins the file, and checks cancellation and producer health
//! on every read. No allocation, I/O, path construction or shared cursor here.

const LIMIT: u32 = 512 * 1024 * 1024;
const BLOCK: u32 = 65_536;
const SLAB: u32 = 16_384;
const MAP_SIZE: usize = 8 + (LIMIT / BLOCK / 8) as usize;
const INVALID: i32 = -1;
const WAIT: i32 = -2;

fn number(digits: &[u8]) -> Option<u32> {
    if !(1..=10).contains(&digits.len()) { return None; }
    let mut value = 0u32;
    for &b in digits {
        if !b.is_ascii_digit() { return None; }
        value = value.checked_mul(10)?.checked_add(u32::from(b - b'0'))?;
    }
    Some(value)
}

// Normalize an inclusive single byte range to [start, stop).
fn window(spec: &[u8], total: u32) -> Option<(u32, u32)> {
    if !spec.get(..6)?.eq_ignore_ascii_case(b"bytes=") { return None; }
    let mut fields = spec[6..].splitn(2, |&b| b == b'-');
    let (first, last) = (fields.next()?, fields.next()?);
    let (start, stop) = if first.is_empty() {
        (total.saturating_sub(number(last)?), total)
    } else {
        let stop = if last.is_empty() { total } else { number(last)?.saturating_add(1).min(total) };
        (number(first)?, stop)
    };
    (start < stop).then_some((start, stop))
}

fn token(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b"!#$%&'*+-.^_`|~".contains(&b)
}

// No body or pipelining. The transport closes every connection after one reply.
fn parse(req: &[u8], path: &[u8], port: u32, total: u32, out: &mut [u32; 3]) -> u32 {
    // Keep the last CR so every line is checked identically below.
    let Some(lines) = req.strip_suffix(b"\n\r\n") else { return 400; };
    let mut lines = lines.split(|&b| b == b'\n');
    let Some(request) = lines.next().and_then(|s| s.strip_suffix(b"\r")) else { return 400; };
    let mut words = request.split(|&b| b == b' ');
    let verb = words.next();
    let target = words.next();
    let host_required = match words.next() {
        Some(b"HTTP/1.0") => false,
        Some(b"HTTP/1.1") => true,
        _ => return 400,
    };
    if words.next().is_some() { return 400; }
    out[2] = match verb {
        Some(b"HEAD") => 1,
        Some(b"GET") => 0,
        _ => return 405,
    };
    if target != Some(path) { return 404; }

    let mut host = false;
    let mut length = false;
    let mut range = None;
    for raw in lines {
        let Some(line) = raw.strip_suffix(b"\r") else { return 400; };
        let Some(colon) = line.iter().position(|&b| b == b':') else { return 400; };
        let name = &line[..colon];
        let value = &line[colon + 1..];
        if name.is_empty() || !name.iter().copied().all(token)
            || !value.iter().all(|&b| b == b'\t' || (32..=126).contains(&b))
        { return 400; }
        let value = value.trim_ascii();
        if name.eq_ignore_ascii_case(b"host") {
            if host || value.strip_prefix(b"127.0.0.1:").and_then(number) != Some(port) {
                return 400;
            }
            host = true;
        } else if name.eq_ignore_ascii_case(b"range") {
            if range.replace(value).is_some() { return 400; }
        } else if name.eq_ignore_ascii_case(b"content-length") {
            if length || value != b"0" { return 400; }
            length = true;
        } else if name.eq_ignore_ascii_case(b"transfer-encoding")
            || name.eq_ignore_ascii_case(b"expect") || name.eq_ignore_ascii_case(b"upgrade")
            || name.eq_ignore_ascii_case(b"origin") || name.eq_ignore_ascii_case(b"authorization")
            || name.eq_ignore_ascii_case(b"proxy-authorization") || name.eq_ignore_ascii_case(b"cookie")
            || name.eq_ignore_ascii_case(b"if-range") || name.eq_ignore_ascii_case(b"timeseekrange.dlna.org")
        { return 400; }
    }
    if host_required && !host { return 400; }
    if let Some(spec) = range {
        let Some((start, stop)) = window(spec, total) else { return 416; };
        out[0] = start;
        out[1] = stop;
        return 206;
    }
    out[1] = total;
    200
}

/// Parse one complete GET or HEAD request (including CRLFCRLF) for this
/// exact capability path. Return the HTTP status and write [start, stop,
/// is_head]. Only a GET with status 200 or 206 permits a response body.
///
/// # Safety
/// The byte pointers must address their specified lengths. Output must
/// address three aligned writable u32 values, disjoint from both inputs.
#[no_mangle]
pub unsafe extern "C" fn zx_sony_http(
    req: *const u8, n: usize, path: *const u8, path_n: usize,
    port: u32, total: u32, out: *mut u32,
) -> u32 {
    if out.is_null() { return 400; }
    let mut result = [0u32; 3];
    let status = if req.is_null() || path.is_null() || !(1..=4096).contains(&n)
        || !(2..=512).contains(&path_n) || !(1..=65535).contains(&port)
        || !(1..=LIMIT).contains(&total) {
        400
    } else {
        let req = unsafe { core::slice::from_raw_parts(req, n) };
        let path = unsafe { core::slice::from_raw_parts(path, path_n) };
        if path[0] != b'/' || !path.iter().all(|b| b.is_ascii_alphanumeric() || b"/._-~".contains(b)) {
            400
        } else {
            parse(req, path, port, total, &mut result)
        }
    };
    unsafe { core::ptr::copy_nonoverlapping(result.as_ptr(), out, 3); }
    status
}

/// Return a bounded pread length, 0 only at the end of this request, -2 to
/// wait for a flushed block, or -1 to stop on malformed state. A missing
/// bitmap (NULL,0) permits only a known contiguous prefix. Never infer data
/// from sparse file length or accept a corrupt map as a sequential stream.
///
/// # Safety
/// If nonnull, map must point to n immutable bytes for the duration of the call.
#[no_mangle]
pub unsafe extern "C" fn zx_sony_range(
    map: *const u8, n: usize, total: u32, prefix: u32, pos: u32, stop: u32,
) -> i32 {
    if !(1..=LIMIT).contains(&total) || prefix > total || pos > stop || stop > total {
        return INVALID;
    }
    let mut end = prefix;
    if !map.is_null() {
        if n != MAP_SIZE { return INVALID; }
        let map = unsafe { core::slice::from_raw_parts(map, n) };
        if &map[..4] != b"ZXR1" || map[4..8] != total.to_le_bytes() { return INVALID; }
        if pos < stop {
            let block = pos / BLOCK;
            if map[8 + block as usize / 8] & (1 << (block % 8)) != 0 {
                end = end.max((block + 1) * BLOCK);
            }
        }
    } else if n != 0 {
        return INVALID;
    }
    if pos == stop { return 0; }
    if pos >= end { return WAIT; }
    ((end.min(stop) - pos).min(SLAB)) as i32
}

#[cfg(test)]
mod tests {
    use super::*;
    use core::ptr::null;

    const TOTAL: u32 = 2 * BLOCK + 107;
    const PATH: &[u8] = b"/session-72/file.flac";
    const GET: &str = "GET /session-72/file.flac HTTP/1.1\r\nHost: 127.0.0.1:9020\r\n";

    fn http(request: &[u8]) -> (u32, [u32; 3]) {
        let mut out = [42; 3];
        let status = unsafe {
            zx_sony_http(request.as_ptr(), request.len(), PATH.as_ptr(), PATH.len(),
                         9020, TOTAL, out.as_mut_ptr())
        };
        (status, out)
    }

    #[test]
    fn full_head_and_partial() {
        assert_eq!(http(format!("{GET}\r\n").as_bytes()), (200, [0, TOTAL, 0]));
        assert_eq!(http(b"HEAD /session-72/file.flac HTTP/1.0\r\n\r\n"), (200, [0, TOTAL, 1]));
        assert_eq!(http(b"HEAD /session-72/file.flac HTTP/1.1\r\nhOsT:127.0.0.1:9020\r\nRange: bytes=-8\r\n\r\n"),
                   (206, [TOTAL-8, TOTAL, 1]));
        for (spec, lo, hi) in [
            ("bytes=0-0", 0, 1), ("bytes=100-", 100, TOTAL), ("bytes=-300", TOTAL-300, TOTAL),
            ("bytes=5-4294967295", 5, TOTAL), ("bytes=-999999", 0, TOTAL), ("BYTES=65534-65536", 65534, 65537),
        ] {
            let req = format!("{GET}Accept: */*\r\nrAnGe:\t{spec} \r\nContent-Length: 0\r\n\r\n");
            assert_eq!(http(req.as_bytes()), (206, [lo, hi, 0]));
        }
    }

    #[test]
    fn reject_malformed_or_multiple_ranges() {
        for spec in ["bytes=", "bytes=131179-", "bytes=-0", "byte=0-1", "0-1", "bytes=1-0",
                     "bytes=0-2,4-9", "bytes=-", "bytes=+1-3", "bytes=1-4294967296", "bytes=1--", "bytes= 1-"] {
            let req = format!("{GET}Range: {spec}\r\n\r\n");
            assert_eq!(http(req.as_bytes()), (416, [0; 3]), "{spec}");
        }
        assert_eq!(http(format!("{GET}Range: bytes=0-\r\nrange: bytes=-1\r\n\r\n").as_bytes()).0, 400);
    }

    #[test]
    fn exact_client_and_framing() {
        for bad in [
            "GET /session-72/file.flac HTTP/1.1\r\n\r\n",
            "GET /session-72/file.flac HTTP/1.1\r\nHost: 127.0.0.1:9021\r\n\r\n",
            "GET /session-72/file.flac HTTP/1.0\r\nHost: localhost:9020\r\n\r\n",
            "GET /session-72/file.flac HTTP/1.0\n\n",
            "HEAD /session-72/file.flac HTTP/1.0  \r\n\r\n",
        ] {
            assert_eq!(http(bad.as_bytes()).0, 400, "{bad:?}");
        }
        for rest in [
            "Content-Length: 1\r\n\r\nx", "Content-Length: 1\r\n\r\n",
            "Content-length: 0\r\nContent-Length: 0\r\n\r\n", "Transfer-Encoding: chunked\r\n\r\n",
            "Host: 127.0.0.1:9020\r\n\r\n", "Host : 127.0.0.1:9020\r\n\r\n",
            "Origin: null\r\n\r\n", "Authorization: basic\r\n\r\n", "If-Range: x\r\n\r\n",
            " Range: bytes=1-\r\n\r\n", "A: 1\0\r\n\r\n", "A: 1\r2\r\n\r\n", "A: 1\nB: 2\r\n\r\n",
            "\r\nGET /session-72/file.flac HTTP/1.0\r\n\r\n", "\r\n\r\n", "\r", "",
        ] {
            assert_eq!(http(format!("{GET}{rest}").as_bytes()).0, 400, "{rest:?}");
        }
        assert_eq!(http(b"POST /session-72/file.flac HTTP/1.0\r\n\r\n").0, 405);
        assert_eq!(http(b"GET /session-73/file.flac HTTP/1.0\r\n\r\n").0, 404);
        assert_eq!(http(b"GET /session-72/file.flac?q=x HTTP/1.0\r\n\r\n").0, 404);
        assert_eq!(http(&[0; 4097]), (400, [0; 3]));
        let mut out = [42u32; 3];
        assert_eq!(unsafe { zx_sony_http(null(), 0, null(), 0, 0, 0, out.as_mut_ptr()) }, 400);
        assert_eq!(out, [0; 3]);
    }

    fn bitmap(total: u32) -> [u8; MAP_SIZE] {
        let mut map = [0; MAP_SIZE];
        map[..4].copy_from_slice(b"ZXR1");
        map[4..8].copy_from_slice(&total.to_le_bytes());
        map
    }
    fn read(map: Option<&[u8]>, prefix: u32, pos: u32, stop: u32) -> i32 {
        let (p, n) = map.map_or((null(), 0), |m| (m.as_ptr(), m.len()));
        unsafe { zx_sony_range(p, n, TOTAL, prefix, pos, stop) }
    }

    #[test]
    fn stops_before_holes_even_when_a_later_block_is_ready() {
        let mut map = bitmap(TOTAL);
        map[8] = 0b101;
        let b = Some(&map[..]);
        assert_eq!(read(b, 0, BLOCK - 50, TOTAL), 50);
        assert_eq!(read(b, BLOCK, BLOCK + 300, TOTAL), WAIT);
        assert_eq!(read(b, 0, TOTAL - 4, TOTAL), 4);
        assert_eq!(read(b, 0, TOTAL, TOTAL), 0);
        assert_eq!(read(b, BLOCK + 120, BLOCK + 100, TOTAL), 20);
        assert_eq!(read(b, BLOCK + 120, BLOCK + 120, TOTAL), WAIT);
        assert_eq!(read(b, 0, TOTAL + 1, TOTAL), INVALID);
        map[8] |= 2;
        assert_eq!(read(Some(&map), 0, BLOCK + 300, TOTAL), SLAB as i32);
    }

    #[test]
    fn prefix_only_short_end_and_backward_seek() {
        assert_eq!(read(None, 32, 17, 32), 15);
        assert_eq!(read(None, 32, 32, 32), 0);
        assert_eq!(read(None, 32, 32, TOTAL), WAIT);
        assert_eq!(read(None, 32, 18, TOTAL), 14);
        assert_eq!(read(None, TOTAL, 0, TOTAL), SLAB as i32);
    }

    #[test]
    fn corrupted_map_never_becomes_prefix_only() {
        let mut map = bitmap(TOTAL);
        for len in [0, 7, MAP_SIZE - 1] {
            assert_eq!(read(Some(&map[..len]), TOTAL, 0, TOTAL), INVALID);
        }
        assert_eq!(unsafe { zx_sony_range(null(), MAP_SIZE, TOTAL, TOTAL, 0, TOTAL) }, INVALID);
        assert_eq!(read(Some(&map), TOTAL+1, 0, TOTAL), INVALID);
        assert_eq!(read(Some(&map), TOTAL, 0, TOTAL+1), INVALID);
        map[4] ^= 1;
        assert_eq!(read(Some(&map), TOTAL, 0, TOTAL), INVALID);
        map[4] ^= 1;
        map[3] = b'2';
        assert_eq!(read(Some(&map), TOTAL, 0, TOTAL), INVALID);
    }

    #[test]
    fn final_bitmap_bit_and_size_cap() {
        let mut map = bitmap(LIMIT);
        let last = |m: &[u8]| unsafe { zx_sony_range(m.as_ptr(), m.len(), LIMIT, 0, LIMIT-1, LIMIT) };
        assert_eq!(last(&map), WAIT);
        map[MAP_SIZE-1] = 128;
        assert_eq!(last(&map), 1);
        for total in [0, LIMIT + 1, u32::MAX] {
            assert_eq!(unsafe { zx_sony_range(null(), 0, total, 0, 0, total) }, INVALID);
        }
    }
}
