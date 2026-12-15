// SPDX-License-Identifier: MIT
// Independent LZ4 blocks with a fixed external dictionary. Adjacent rows never
// depend on one another. Only the immutable JSON schema and quality labels
// are match sources. This subset needs neither history RAM nor a match table
// per song. No user data goes in the dictionary. Keep the tag in cache_catalog.h
// versioned if the dictionary changes.
const MAX: usize = 1024;
const DICT: &[u8] = br#"{"id":"","name":"","artist":"","duration":,"artLocal":true,"artLocal":false,"quality":{"level":"lossless","format":"flac"}},"level":"standard","format":"mp3"}},"level":"exhigh","level":"hires","level":"default","#;

// Only one candidate per 4-byte key. Collisions reduce compression, never
// correctness. Store offset+1, reserving zero for a miss.
const fn key(a: &[u8], i: usize) -> usize {
    let n = u32::from_le_bytes([a[i], a[i+1], a[i+2], a[i+3]]);
    (n.wrapping_mul(0x9e3779b1) >> 23) as usize
}
const INDEX: [u8; 512] = {
    assert!(DICT.len() < 255);
    let mut index = [0; 512];
    let mut i = DICT.len() - 3;
    while i > 0 {
        i -= 1;
        index[key(DICT, i)] = (i + 1) as u8;
    }
    index
};

// Match length is 4..18, so there are no match length extensions. Per
// LZ4 block rules the last match starts at least 12 bytes before the end
// and the final sequence always has at least five literals.
fn pack(input: &[u8], out: &mut [u8]) -> Option<usize> {
    let (mut i, mut start, mut used) = (0, 0, 0);
    while i + 12 <= input.len() {
        let slot = INDEX[key(input, i)];
        if slot == 0 { i += 1; continue; }
        let pos = slot as usize - 1;
        let limit = 18.min(DICT.len() - pos).min(input.len() - i - 5);
        let mut size = 0;
        while size < limit && input[i + size] == DICT[pos + size] { size += 1; }
        if size < 4 { i += 1; continue; }
        used += literals(&input[start..i], (size - 4) as u8, &mut out[used..])?;
        let distance = (DICT.len() + i - pos) as u16;
        out.get_mut(used..used + 2)?.copy_from_slice(&distance.to_le_bytes());
        used += 2;
        i += size;
        start = i;
    }
    used += literals(&input[start..], 0, &mut out[used..])?;
    Some(used)
}

fn literals(bytes: &[u8], low: u8, out: &mut [u8]) -> Option<usize> {
    *out.first_mut()? = (bytes.len().min(15) as u8) << 4 | low;
    let mut at = 1;
    if bytes.len() >= 15 {
        let mut left = bytes.len() - 15;
        loop {
            *out.get_mut(at)? = left.min(255) as u8;
            at += 1;
            if left < 255 { break; }
            left -= 255;
        }
    }
    out.get_mut(at..at + bytes.len())?.copy_from_slice(bytes);
    Some(at + bytes.len())
}

// Decode only this writer's subset. Invalid lengths, history references,
// embedded NULs and truncated blocks invalidate the entire requested window.
fn unpack(mut input: &[u8], out: &mut [u8]) -> Option<()> {
    let mut n = 0;
    loop {
        let (&token, rest) = input.split_first()?;
        input = rest;
        let mut count = (token >> 4) as usize;
        if count == 15 {
            loop {
                let (&extra, rest) = input.split_first()?;
                count += extra as usize;
                input = rest;
                if extra < 255 { break; }
            }
        }
        out.get_mut(n..n + count)?.copy_from_slice(input.get(..count)?);
        n += count;
        input = &input[count..];
        if input.is_empty() {
            return (n == out.len() && count >= 5 && token & 15 == 0 &&
                    !out.contains(&0)).then_some(());
        }
        if token & 15 == 15 || input.len() < 2 || n + 12 > out.len() { return None; }
        let distance = u16::from_le_bytes([input[0], input[1]]) as usize;
        input = &input[2..];
        let pos = (DICT.len() + n).checked_sub(distance)?;
        let size = 4 + (token & 15) as usize;
        out.get_mut(n..n + size)?.copy_from_slice(DICT.get(pos..pos + size)?);
        n += size;
    }
}

/// # Safety
/// For lengths in 1..=1024, the caller supplies non-overlapping readable
/// input and writable output of the indicated sizes. C uses zero for
/// 'keep original' when encoding and 'reject row' when decoding.
#[no_mangle]
pub unsafe extern "C" fn zx_catalog_lz4(src: *const u8, len: usize,
                                       dst: *mut u8, cap: usize, decode: u32) -> usize {
    if src.is_null() || dst.is_null() || len == 0 || len > MAX || cap == 0 || cap > MAX {
        return 0;
    }
    let input = unsafe { core::slice::from_raw_parts(src, len) };
    // The C destination can be uninitialized, so expose it as a byte slice
    // only after initialization.
    unsafe { core::ptr::write_bytes(dst, 0, cap); }
    let out = unsafe { core::slice::from_raw_parts_mut(dst, cap) };
    match decode {
        0 => pack(input, out).unwrap_or(0),
        1 if unpack(input, out).is_some() => cap,
        _ => 0,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_trip_and_truncation() {
        let mut row = [b'Z'; MAX];
        let mut encoded = [0; MAX];
        let mut output = [0; MAX];
        for n in 24..=MAX {
            row[..15].copy_from_slice(&DICT[..15]);
            let input = &row[..n];
            if let Some(k) = pack(input, &mut encoded) {
                let out = &mut output[..n];
                assert!(unpack(&encoded[..k], out).is_some());
                assert_eq!(input, out);
                assert!(unpack(&encoded[..k-1], out).is_none());
                assert!(pack(input, &mut encoded[..k-1]).is_none());
            }
        }
    }

    #[test]
    fn invalid_blocks_are_rejected() {
        for data in [&[0, 0, 0][..], &[0xF0,255], &[0x0F,1,0], &[0,255,255],
                     &[0x50,1,0,3,4,5], &[0,1,0,0x50,1,2,3,4,5]] {
            assert_eq!(unpack(data, &mut [0;24]), None);
        }
    }
}
