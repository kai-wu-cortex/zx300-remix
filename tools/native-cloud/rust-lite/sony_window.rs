// SPDX-License-Identifier: MIT
//! All-or-wait planning for a read from a single, pinned Sony stream.

use crate::sony_range::zx_sony_range;

const MAX_READ: u32 = 128 * 1024;
const INVALID: i32 = -1;
const WAIT: i32 = -2;

/// Return the full read length, clipped only at EOF. A hole anywhere in
/// that window returns -2 and sets `missing` to its first unpublished byte.
/// Invalid state returns -1. The caller must retry with a fresh snapshot
/// from the same live producer before reading any bytes after a wait.
///
/// # Safety
/// A non-null map must address n immutable bytes for the entire call.
/// The output must address an aligned writable u32 disjoint from the map.
#[no_mangle]
pub unsafe extern "C" fn zx_sony_window(
    map: *const u8, n: usize, total: u32, prefix: u32, pos: u64, count: u32,
    missing: *mut u32,
) -> i32 {
    if missing.is_null() || !missing.is_aligned() || count > MAX_READ || pos > u64::from(total) {
        return INVALID;
    }
    let start = pos as u32;
    let stop = start + count.min(total - start);
    let mut cursor = start;
    // Check even empty windows through the same ZXR1 validator. Its 16 KiB
    // read cap is internal: a short FUSE reply could expose zero-filled data.
    loop {
        match unsafe { zx_sony_range(map, n, total, prefix, cursor, stop) } {
            WAIT => {
                unsafe { missing.write(cursor); }
                return WAIT;
            }
            0 if cursor == stop => return 0,
            step if step > 0 && step as u32 <= stop - cursor => {
                cursor += step as u32;
                if cursor == stop { return (stop - start) as i32; }
            }
            _ => return INVALID,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use core::ptr::{null, null_mut};

    const BLOCK: u32 = 65_536;
    const TOTAL: u32 = 3 * BLOCK + 17;
    const LIMIT: u32 = 512 * 1024 * 1024;
    const UNCHANGED: u32 = u32::MAX;

    fn bitmap(total: u32, first: u8) -> [u8; 1032] {
        let mut map = [0; 1032];
        map[..4].copy_from_slice(b"ZXR1");
        map[4..8].copy_from_slice(&total.to_le_bytes());
        map[8] = first;
        map
    }

    fn plan(map: Option<&[u8]>, total: u32, prefix: u32, pos: u64, count: u32) -> (i32, u32) {
        let (p, n) = map.map_or((null(), 0), |m| (m.as_ptr(), m.len()));
        let mut missing = UNCHANGED;
        let result = unsafe { zx_sony_window(p, n, total, prefix, pos, count, &mut missing) };
        (result, missing)
    }

    #[test]
    fn unaligned_max_read_retries_until_all_three_blocks_are_published() {
        let mut map = bitmap(TOTAL, 0);
        for gap in [1, BLOCK, 2 * BLOCK] {
            assert_eq!(plan(Some(&map), TOTAL, 0, 1, MAX_READ), (WAIT, gap));
            map[8] |= 1 << (gap / BLOCK);
        }
        assert_eq!(plan(Some(&map), TOTAL, 0, 1, MAX_READ), (MAX_READ as i32, UNCHANGED));
        map[8] = 0b101;
        assert_eq!(plan(Some(&map), TOTAL, BLOCK + 9, 1, MAX_READ), (WAIT, BLOCK + 9));
        assert_eq!(plan(Some(&map), TOTAL, 2 * BLOCK, 1, MAX_READ), (MAX_READ as i32, UNCHANGED));
    }

    #[test]
    fn prefix_only_never_returns_a_partial_buffer() {
        assert_eq!(plan(None, TOTAL, 65_550, 19, MAX_READ), (WAIT, 65_550));
        assert_eq!(plan(None, TOTAL, 0, 70_000, 1), (WAIT, 70_000));
        assert_eq!(plan(None, TOTAL, TOTAL, 0, MAX_READ), (MAX_READ as i32, UNCHANGED));
        assert_eq!(plan(None, TOTAL, 0, 40, 0), (0, UNCHANGED));
    }

    #[test]
    fn tail_is_clipped_at_eof_and_never_crosses_a_hole() {
        let map = bitmap(TOTAL, 0b1000);
        let tail = u64::from(TOTAL - 17);
        assert_eq!(plan(Some(&map), TOTAL, 0, tail, MAX_READ), (17, UNCHANGED));
        assert_eq!(plan(Some(&map), TOTAL, 0, tail - 1, MAX_READ), (WAIT, TOTAL - 18));
        assert_eq!(plan(Some(&map), TOTAL, 0, TOTAL.into(), MAX_READ), (0, UNCHANGED));
        let mut last = bitmap(LIMIT, 0);
        last[1031] = 0x80;
        assert_eq!(plan(Some(&last), LIMIT, 0, (LIMIT - BLOCK).into(), MAX_READ),
                   (BLOCK as i32, UNCHANGED));
    }

    #[test]
    fn invalid_arguments_and_corrupt_maps_fail_even_at_eof() {
        let bad = (INVALID, UNCHANGED);
        for size in [0, LIMIT + 1, u32::MAX] {
            assert_eq!(plan(None, size, 0, size.into(), MAX_READ), bad);
        }
        for pos in [u64::from(TOTAL) + 1, 1 << 32, u64::MAX] {
            assert_eq!(plan(None, TOTAL, TOTAL, pos, MAX_READ), bad);
        }
        assert_eq!(plan(None, TOTAL, TOTAL, 1, MAX_READ + 1), bad);
        assert_eq!(plan(None, TOTAL, TOTAL + 1, 0, 1), bad);
        let mut map = bitmap(TOTAL, 0xff);
        assert_eq!(plan(Some(&map[..1031]), TOTAL, TOTAL, 0, 1), bad);
        assert_eq!(plan(Some(&map), TOTAL - 1, 0, 0, 1), bad);
        map[0] = 0;
        assert_eq!(plan(Some(&map), TOTAL, TOTAL, TOTAL.into(), 0), bad);
        assert_eq!(unsafe { zx_sony_window(null(), 1, TOTAL, TOTAL, 0, 1, &mut 0) }, INVALID);
        assert_eq!(unsafe { zx_sony_window(null(), 0, TOTAL, 0, 0, 1, null_mut()) }, INVALID);
    }
}
