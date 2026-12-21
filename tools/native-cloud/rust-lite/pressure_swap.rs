// SPDX-License-Identifier: MIT
//! Admission of a single file swap request, never activation.
//! The OS-facing caller must independently validate the volume and the
//! absence of prior swap. The supported firmware's zram remains off.
use super::{pressure, Mem, BACKOFF, WRITE_BUSY};

const FOLLOWUP_MS: u64 = 8_000;
const MAX_GAP_MS: u64 = 4_000;

#[repr(C)]
#[derive(Default)]
pub struct SwapWatch {
    last_ms: u64,
    armed_ms: u64,
    requested: u32,
}

// A partial sample may suffice to defer a thumbnail. It cannot establish
// that there is no swap and no write pressure. Require complete kB fields,
// rejecting duplicates, overflows and truncated reads.
fn checked_mem(data: &[u8]) -> Option<Mem> {
    if !data.ends_with(b"\n") || data.len() >= 4096 { return None; }
    let mut values = [None; 9];
    for line in data.split(|&b| b == b'\n') {
        let mut fields = line.split(u8::is_ascii_whitespace).filter(|s| !s.is_empty());
        let i = match fields.next() {
            Some(b"MemFree:") => 0,
            Some(b"Dirty:") => 1,
            Some(b"Writeback:") => 2,
            Some(b"SwapTotal:") => 3,
            Some(b"SwapFree:") => 4,
            Some(b"MemAvailable:") => 5,
            Some(b"Inactive(file):") => 6,
            Some(b"Cached:") => 7,
            Some(b"Shmem:") => 8,
            _ => continue,
        };
        let digits = fields.next()?;
        if values[i].is_some() || fields.next()? != b"kB" || fields.next().is_some() {
            return None;
        }
        let mut n = 0u32;
        for &d in digits {
            if !d.is_ascii_digit() { return None; }
            n = n.checked_mul(10)?.checked_add((d - b'0') as u32)?;
        }
        values[i] = Some(n);
    }
    let [free, dirty, writeback, total, left, available, inactive, cached, shmem] = values;
    if total? != 0 || left? != 0 { return None; }
    let mut m = Mem {
        free: Some(free?), dirty: dirty?, writeback: writeback?, available, ..Mem::default()
    };
    if available.is_none() {
        m.inactive_file = Some(inactive?);
        m.cached = cached?;
        m.shmem = shmem?;
    }
    Some(m)
}

impl SwapWatch {
    fn observe(&mut self, data: &[u8], now: u64, trimmed: bool) -> bool {
        let gap = now.saturating_sub(self.last_ms);
        self.last_ms = now;
        if gap == 0 || gap > MAX_GAP_MS {
            self.armed_ms = 0;
        }
        let Some(m) = checked_mem(data) else {
            self.armed_ms = 0;
            return false;
        };
        // Use the stricter writeback exit thresholds even on first entry.
        let latched = pressure(&m, BACKOFF | WRITE_BUSY);
        if latched & (BACKOFF | WRITE_BUSY) == 0 {
            self.requested = 0;
        }
        if now == 0 || self.requested != 0 || latched & WRITE_BUSY != 0 ||
            pressure(&m, 0) & BACKOFF == 0 {
            self.armed_ms = 0;
            return false;
        }
        if trimmed { self.armed_ms = now; }
        if self.armed_ms == 0 || now.saturating_sub(self.armed_ms) < FOLLOWUP_MS {
            return false;
        }
        self.armed_ms = 0;
        self.requested = 1;
        true
    }
}

/// # Safety
/// A non-null watch must be a unique initialized SwapWatch. Non-null input
/// shorter than 4096 bytes must be readable and disjoint from the watch.
#[no_mangle]
pub unsafe extern "C" fn zx_swap_after_trim(
    watch: *mut SwapWatch, data: *const u8, len: usize, now_ms: u64, trimmed: u32,
) -> u32 {
    let Some(w) = (unsafe { watch.as_mut() }) else { return 0 };
    let bytes = if data.is_null() || len >= 4096 || trimmed > 1 {
        &[][..]
    } else {
        unsafe { core::slice::from_raw_parts(data, len) }
    };
    w.observe(bytes, now_ms, trimmed == 1) as u32
}

#[cfg(test)]
mod tests {
    use super::*;

    const LOW: &[u8] = b"MemFree: 18276 kB\nCached: 86596 kB\nInactive(file): 3372 kB\nShmem: 216 kB\nDirty: 304 kB\nWriteback: 0 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n";
    const RECOVERY_BAND: &[u8] = b"MemFree: 15000 kB\nMemAvailable: 28000 kB\nDirty: 0 kB\nWriteback: 0 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n";
    const OK: &[u8] = b"MemFree: 42000 kB\nMemAvailable: 51000 kB\nDirty: 0 kB\nWriteback: 0 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n";

    #[test]
    fn sustained_pressure_requires_actual_trim_and_only_requests_once() {
        let mut w = SwapWatch::default();
        for i in 1..=10 {
            assert!(!w.observe(LOW, i * 2000, false));
        }
        for i in 11..=60 {
            assert_eq!(w.observe(LOW, i * 2000, i % 15 == 11), i == 15);
        }
        for (i, s) in [RECOVERY_BAND, b"", RECOVERY_BAND].iter().enumerate() {
            assert!(!w.observe(s, 122000 + i as u64 * 2000, false));
            assert_eq!(w.requested,1);
        }
        assert!(!w.observe(OK,128000,false));
        assert_eq!(w.requested,0);
        for i in 65..=70 {
            assert_eq!(w.observe(LOW,i * 2000,i == 65), i == 69);
        }
    }

    #[test]
    fn reject_partial_samples_unknown_memory_write_pressure_and_existing_swap() {
        let low = core::str::from_utf8(LOW).unwrap();
        for invalid in [
            low.replace("SwapTotal: 0","SwapTotal: 16380"),
            low.replace("SwapFree: 0","SwapFree: 1"),
            low.replace("SwapFree: 0 kB\n",""),
            low.replace("SwapTotal: 0","SwapTotal: +0"),
            low.replace("SwapFree: 0 kB","SwapFree: 0 KiB"),
            low.replace("SwapTotal: 0","SwapTotal: 4294967296"),
            low.replace("Writeback: 0","Writeback: 4096"),
            low.replace("Dirty: 304","Dirty: 8192"),
            low.replace("Inactive(file): 3372 kB\n",""),
            low.replace("Shmem: 216 kB\n",""),
            low.trim_end().into(),
            format!("{}SwapFree: 0 kB\n",low),
            String::from_utf8_lossy(RECOVERY_BAND).into_owned(),
        ] {
            let mut w=SwapWatch::default();
            for i in 1..=10 {
                let bytes = if i==5 { invalid.as_bytes() } else { LOW };
                assert!(!w.observe(bytes,i*2000,i==1),"{invalid}");
            }
        }
    }

    #[test]
    fn sampling_gaps_and_bad_ffi_input_cancel_the_pending_window() {
        for t in [0, 1, 2000, 6001, u64::MAX] {
            let mut w=SwapWatch::default();
            assert!(!w.observe(LOW,2000,true));
            assert!(!w.observe(LOW,t,false));
            assert_eq!(w.armed_ms,0);
        }
        let mut w=SwapWatch::default();
        unsafe {
            assert_eq!(zx_swap_after_trim(core::ptr::null_mut(), LOW.as_ptr(), LOW.len(),1000,1),0);
            assert_eq!(zx_swap_after_trim(&mut w,LOW.as_ptr(),LOW.len(),2000,1),0);
            assert_eq!(w.armed_ms,2000);
            assert_eq!(zx_swap_after_trim(&mut w,core::ptr::null(),24,4000,0),0);
            assert_eq!(w.armed_ms,0);
            assert_eq!(zx_swap_after_trim(&mut w,LOW.as_ptr(),LOW.len(),6000,2),0);
            assert_eq!(w.armed_ms,0);
        }
    }
}
