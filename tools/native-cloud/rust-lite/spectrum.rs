// SPDX-License-Identifier: MIT
//! Emit one JSON waterfall, bar or phase row into the launcher's scratch
//! space. The meter supplies dB bins (floor -120) or signed 8-bit traces.
//! No heap, floating-point formatting or per-bin calls across the C ABI.

const MAX_VALUES: usize = 320;

fn write(out: &mut [u8], values: &[i32]) -> Option<usize> {
    // One comma or '[' plus up to four characters for each sample, then
    // ']' and NUL. Zero-length rows aren't used by any analyzer view.
    if !(1..=MAX_VALUES).contains(&values.len()) || out.len() < values.len() * 5 + 2 {
        return None;
    }
    let mut pos = 0;
    for &v in values {
        if !(-999..=999).contains(&v) {
            return None;
        }
        let dst = out.get_mut(pos..pos + 5)?;
        dst[0] = if pos == 0 { b'[' } else { b',' };
        let mut i = 1;
        if v < 0 {
            dst[1] = b'-';
            i += 1;
        }
        let n = v.unsigned_abs();
        if n >= 100 {
            dst[i] = b'0' + (n / 100) as u8;
            i += 1;
        }
        if n >= 10 {
            dst[i] = b'0' + (n / 10 % 10) as u8;
            i += 1;
        }
        dst[i] = b'0' + (n % 10) as u8;
        pos += i + 1;
    }
    out[pos] = b']';
    out[pos + 1] = 0;
    Some(pos + 1)
}

/// Returns the JSON byte count excluding NUL, or zero on invalid input.
///
/// # Safety
/// Supply disjoint buffers with at least capacity initialized writable bytes and count
/// readable aligned i32 values. Ignore the output on a zero return.
#[no_mangle]
pub unsafe extern "C" fn zx_spectrum_array(
    out: *mut u8, capacity: usize, values: *const i32, count: usize,
) -> usize {
    if out.is_null() || values.is_null() || !values.is_aligned() ||
        !(1..=MAX_VALUES).contains(&count) || capacity < count * 5 + 2 {
        return 0;
    }
    // SAFETY: lengths bounded above and non-aliasing guaranteed by caller.
    let dst = unsafe { core::slice::from_raw_parts_mut(out, count * 5 + 2) };
    let bins = unsafe { core::slice::from_raw_parts(values, count) };
    write(dst, bins).unwrap_or(0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn matches_decimal_format_for_every_level_and_wire_shape() {
        for count in [64, 218, 320] {
            let mut bins = [0; MAX_VALUES];
            for shift in -999..=999 {
                for (i, x) in bins[..count].iter_mut().enumerate() {
                    *x = (999 + shift + i as i32) % 1999 - 999;
                }
                let mut buf = [0xa5; MAX_VALUES * 5 + 3];
                let n = unsafe { zx_spectrum_array(buf.as_mut_ptr(), count * 5 + 2, bins.as_ptr(), count) };
                let reference = format!("{:?}", &bins[..count]).replace(' ', "");
                assert_eq!(&buf[..n], reference.as_bytes());
                assert_eq!(&buf[n..=n+1], &[0, 0xa5]);
            }
        }
    }

    #[test]
    fn bounds_and_max_width() {
        let mut buf = [0u8; MAX_VALUES * 5 + 2];
        let bins = [-120; MAX_VALUES];
        assert_eq!(write(&mut buf, &bins), Some(MAX_VALUES * 5 + 1));
        assert_eq!(buf[buf.len()-1], 0);
        assert_eq!(write(&mut buf[1..], &bins), None);
        for bad in [i32::MIN, -1000, 1000, i32::MAX] {
            assert_eq!(write(&mut buf, &[bad]), None);
        }
        for count in [0, MAX_VALUES + 1, usize::MAX] {
            assert_eq!(unsafe { zx_spectrum_array(buf.as_mut_ptr(), buf.len(), bins.as_ptr(), count) }, 0);
        }
        assert_eq!(unsafe { zx_spectrum_array(buf.as_mut_ptr(), buf.len(), core::ptr::null(), 1) }, 0);
        assert_eq!(unsafe { zx_spectrum_array(core::ptr::null_mut(), 7, bins.as_ptr(), 1) }, 0);
    }
}
