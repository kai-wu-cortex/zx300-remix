// SPDX-License-Identifier: MIT
//! The decoder reads its own range map. This module only handles the
//! launcher's contiguous-prefix publications. It never infers completion
//! from byte counts or delays a seek, a producer exit or a watchdog.

const MAX_BYTES: u32 = 512 * 1024 * 1024;
const WINDOW: usize = 32;

fn bytes(digits: &[u8]) -> Option<u32> {
    // The largest legal count has nine digits. All intermediate values fit u32.
    if !(1..=9).contains(&digits.len()) { return None; }
    let mut n = 0;
    for &ch in digits {
        let digit = ch.wrapping_sub(b'0');
        if digit > 9 { return None; }
        n = n * 10 + u32::from(digit);
    }
    Some(n)
}

fn publication(buf: &[u8]) -> Option<(u32, u32, i32)> {
    // RX2 has the same first line. library_open() verifies name and marker.
    let line = buf.split(|&b| b == b'\n').next()?;
    if line.len() >= WINDOW { return None; }
    let mut fields = line.split(u8::is_ascii_whitespace).filter(|s| !s.is_empty());
    let received = bytes(fields.next()?)?;
    let total = bytes(fields.next()?)?;
    if total == 0 || total > MAX_BYTES || received > total { return None; }
    let status = match fields.next()? {
        b"-1" => -1,
        b"0" => 0,
        b"1" if received == total => 1,
        _ => return None,
    };
    if fields.next().is_some() { return None; }
    Some((received, total, status))
}

/// On malformed input keep both caller counters untouched.
///
/// # Safety
/// The input must address length bytes and both output pointers must address
/// writable, aligned u32 values. No pointer is retained after return.
#[no_mangle]
pub unsafe extern "C" fn zx_stream_parse(
    data: *const u8, length: usize, received: *mut u32, total: *mut u32,
) -> i32 {
    if data.is_null() || length == 0 || length > WINDOW || received.is_null() || total.is_null() {
        return -2;
    }
    let buf = unsafe { core::slice::from_raw_parts(data, length) };
    let Some((n, size, status)) = publication(buf) else { return -2 };
    unsafe { received.write(n); total.write(size); }
    status
}

/// Minimum spacing between telemetry reads in steady playback. Use
/// cross-products to avoid two 64-bit divisions on the Cortex-A7. A value
/// of zero means check every pass. Stay at full cadence near prefetch.
#[no_mangle]
pub extern "C" fn zx_stream_poll_ms(received: u32, total: u32, elapsed: u32, duration: i32) -> u32 {
    if received == 0 || received >= total || total > MAX_BYTES ||
        duration <= 0 || elapsed >= duration as u32
    { return 0; }
    let duration = duration as u32;
    if duration - elapsed <= (duration / 4).min(30_000) + 200 { return 0; }
    let ready = u64::from(received) * u64::from(duration);
    let consumed = u64::from(total) * u64::from(elapsed);
    let margin = ready.saturating_sub(consumed);
    if margin >= u64::from(total) * 10_000 && margin >= u64::from(duration) * 262_144 {
        200
    } else if margin >= u64::from(total) * 4_000 && margin >= u64::from(duration) * 98_304 {
        100
    } else {
        0
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn prefixes_and_atomic_completion() {
        for total in [1, 65_536, 10_000_000, 50_507_983, MAX_BYTES] {
            for n in [0, total / 2, total - 1, total] {
                for status in [-1, 0, 1] {
                    let line = format!("{n} {total} {status}\n");
                    let valid = status != 1 || n == total;
                    assert_eq!(publication(line.as_bytes()), valid.then_some((n, total, status)));
                }
            }
        }
        assert_eq!(publication(b"123 123 1\nname.flac\nRX2\n"), Some((123,123,1)));
        assert_eq!(publication(b"3 3 1"), Some((3,3,1)));
        assert_eq!(publication(b"12\t  12   0\r\n"), Some((12,12,0)));
    }

    #[test]
    fn failure_does_not_publish_partial_counters() {
        let (mut n, mut total) = (3, 4);
        for data in ["", "0 0 0\n", "0 1\n", "1 2 1\n", "1 1 10\n", "1 1 1 extra",
                     "3 2 0", "0 536870913 0\n", "4294967297 1 1", "-1 7 0", "3 4\0 0",
                     "3 3 -2", "1 1 1                           ", "1 1 1                             "] {
            assert_eq!(unsafe {zx_stream_parse(data.as_ptr(), data.len(), &mut n, &mut total)}, -2);
            assert_eq!((n, total), (3, 4));
        }
        let buf = b"500 500 0\n";
        assert_eq!(unsafe {zx_stream_parse(buf.as_ptr(), buf.len(), &mut n, &mut total)}, 0);
        assert_eq!((n, total), (500, 500));
    }

    #[test]
    fn no_delay_at_seek_holes_tail_or_completion() {
        assert_eq!(zx_stream_poll_ms(50_000_000, 50_507_983, 227_909, 257_909), 0);
        assert_eq!(zx_stream_poll_ms(50_000_000, 50_507_983, 227_709, 257_909), 0);
        assert_eq!(zx_stream_poll_ms(1, 2, 0, 0), 0);
        assert_eq!(zx_stream_poll_ms(8_000_000, 9_000_000, 91_000, 100_000), 0);
        assert_eq!(zx_stream_poll_ms(1, 9_000_000, 20_000, 100_000), 0);
        assert_eq!(zx_stream_poll_ms(MAX_BYTES, MAX_BYTES, 500, 240_000), 0);
        assert_eq!(zx_stream_poll_ms(500_000, 10_000_000, 1000, 100_000), 100);
        assert_eq!(zx_stream_poll_ms(499_999, 10_000_000, 1000, 100_000), 0);
        assert_eq!(zx_stream_poll_ms(1_100_000, 10_000_000, 1000, 100_000), 200);
        assert_eq!(zx_stream_poll_ms(1_099_999, 10_000_000, 1000, 100_000), 100);
        assert_eq!(zx_stream_poll_ms(MAX_BYTES - 1, MAX_BYTES, 1, i32::MAX), 200);
    }
}
