// SPDX-License-Identifier: MIT
#![cfg_attr(not(test), no_std)]
// No heap, threads, async runtime or external crates. All sizes are KiB unless noted.
#[cfg(not(test))]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    extern "C" {
        fn abort() -> !;
    }
    unsafe { abort() }
}

mod tempo;
mod catalog;
mod artwork;
mod cover_job;
mod cover_budget;
mod spectrum;
mod pulse;
mod lyrics;
mod library;
mod stream;

const MIB: u32 = 1024;
const LOW: u32 = 1;
const BUSY: u32 = 4;
const INCOMPLETE: u32 = 8;
const NOT_DUE: u32 = 16;
const UNKNOWN: u32 = 32;
const BACKOFF: u32 = 64;
const WRITE_BUSY: u32 = 128;
const LATCHES: u32 = LOW | BACKOFF | WRITE_BUSY;

#[derive(Default, Debug)]
struct Mem {
    free: Option<u32>,
    available: Option<u32>,
    inactive_file: Option<u32>,
    cached: u32,
    reclaim: u32,
    shmem: u32,
    dirty: u32,
    writeback: u32
}

fn parse(data: &[u8]) -> Mem {
    let mut m = Mem::default();
    for line in data.split(|&b| b == b'\n') {
        let Some(colon) = line.iter().position(|&b| b == b':') else { continue };
        let mut it = line[colon + 1..].iter().copied().skip_while(|b| b.is_ascii_whitespace());
        let mut n = 0u32;
        let mut digits = false;
        for b in &mut it {
            if !b.is_ascii_digit() {
                break;
            }
            digits = true;
            n = n.saturating_mul(10).saturating_add((b - b'0') as u32);
        }
        if !digits { continue; }
        match &line[..colon] {
            b"MemFree" => m.free = Some(n),
            b"MemAvailable" => m.available = Some(n),
            b"Inactive(file)" => m.inactive_file = Some(n),
            b"Cached" => m.cached = n,
            b"SReclaimable" => m.reclaim = n,
            b"Shmem" => m.shmem = n,
            b"Dirty" => m.dirty = n,
            b"Writeback" => m.writeback = n,
            _ => {}
        }
    }
    m
}

// Return low-memory latch; missing data blocks background work. Use conservative
// fallback on old kernels without MemAvailable. Hysteresis avoids thrashing.
fn pressure(m: &Mem, prev: u32) -> u32 {
    // A failed sample blocks work but cannot by itself latch low memory.
    let Some(free) = m.free else { return UNKNOWN | (prev & LATCHES); };
    let clean = m.cached
        .saturating_add(m.reclaim)
        .saturating_sub(m.shmem)
        .saturating_sub(m.dirty)
        .saturating_sub(m.writeback);
    let avail = m.available.unwrap_or(free.saturating_add(clean / 2));
    let write_busy = if prev & WRITE_BUSY != 0 {
        m.dirty >= 8 * MIB || m.writeback >= 4 * MIB
    } else {
        m.dirty >= 16 * MIB || m.writeback >= 8 * MIB
    };
    let low = if prev & LOW != 0 {
        avail < 64 * MIB || free < 24 * MIB || m.dirty >= 8 * MIB || m.writeback >= 4 * MIB
    } else {
        avail < 48 * MIB || free < 16 * MIB || write_busy
    };
    // The ZX300A can sit below 48 MiB at idle. Reserve the higher tier for
    // periodic copies. Let one download or companion make progress
    // above the analyzer's severe pressure band and the 8 MiB kernel reserve.
    let backoff = if prev & BACKOFF != 0 {
        avail < 32 * MIB || free < 12 * MIB
    } else {
        avail < 22 * MIB || free < 10 * MIB
    };
    let mut flags = if backoff { LOW | BACKOFF } else if low { LOW } else { 0 };
    if write_busy { flags |= WRITE_BUSY; }
    flags
}

/// # Safety
/// A non-null input of 1..=4096 bytes must be readable for this call.
#[no_mangle]
pub unsafe extern "C" fn zx_rust_pressure(data: *const u8, len: usize, prev: u32) -> u32 {
    if data.is_null() || len == 0 || len > 4096 { return UNKNOWN | (prev & LATCHES); }
    pressure(&parse(unsafe { core::slice::from_raw_parts(data, len) }), prev)
}

// UI-only background downloads share RAM with the Sony renderer. Active
// mappings and slab cache are not spare image buffers on the stock kernel.
// Return a spacing interval, or MAX to pause new speculative transfers.
/// # Safety
/// A non-null input of 1..=4096 bytes must be readable for this call.
#[no_mangle]
pub unsafe extern "C" fn zx_thumbnail_delay_ms(data: *const u8, len: usize, prior: u32) -> u32 {
    if data.is_null() || len == 0 || len > 4096 { return u32::MAX; }
    let m = parse(unsafe { core::slice::from_raw_parts(data, len) });
    let Some(free) = m.free else { return u32::MAX };
    let clean = m.cached.min(m.inactive_file.unwrap_or(0))
        .saturating_sub(m.shmem).saturating_sub(m.dirty).saturating_sub(m.writeback);
    let available = m.available.unwrap_or(free.saturating_add(clean.saturating_mul(3) / 4));
    if free < 10 * MIB || available < (if prior == u32::MAX { 32 } else { 26 }) * MIB {
        u32::MAX
    } else if available < (if prior == 0 { 38 } else { 42 }) * MIB {
        4000
    } else {
        0
    }
}

// A disk-backed FLAC does not occupy its file size in RAM. Allow one next
// download at normal ZX300 idle pressure, but respect writeback and backoff.
// The common C gate also checks producer lifetime and the playable reserve
// (including discontiguous ranges after a seek) before calling this function.
#[no_mangle]
pub extern "C" fn zx_rust_prefetch(
    pressure: u32,
    total: u32,
    received: u32,
    status: i32,
    elapsed: u32,
    duration: i32,
    saves: u32
) -> u32 {
    let mut why = pressure & (WRITE_BUSY | BACKOFF | UNKNOWN);
    if saves != 0 { why |= BUSY; }
    if total == 0 || received > total || !matches!(status, 0 | 1) || (status == 1 && total != received) {
        why |= INCOMPLETE;
    }
    if duration > 0 && elapsed >= duration as u32 {
        why |= NOT_DUE;
    } else if status != 1 && (duration <= 0
        || (duration as u32).saturating_sub(elapsed) > core::cmp::min(duration as u32 / 4, 30000)) {
        why |= NOT_DUE;
    }
    why
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn thumbnail_downloads_have_a_separate_reserve() {
        let delay = |s: &[u8], prev| unsafe { zx_thumbnail_delay_ms(s.as_ptr(),s.len(),prev) };
        let recent = b"MemFree: 29792 kB\nCached: 23512 kB\nInactive(file): 9372 kB\nShmem: 180 kB\nDirty: 364 kB\n";
        assert_eq!(delay(recent, 0), 4000);
        let earlier = b"MemFree: 18276 kB\nCached: 86596 kB\nSReclaimable: 5904 kB\nInactive(file): 3372 kB\nShmem: 216 kB\nDirty: 304 kB\n";
        assert_eq!(delay(earlier, 0), u32::MAX);
        assert_eq!(pressure(&parse(earlier), 0) & BACKOFF, 0);
        let recovering = b"MemFree: 28000 kB\nMemAvailable: 30000 kB\n";
        assert_eq!(delay(recovering, u32::MAX), u32::MAX);
        assert_eq!(delay(recent, u32::MAX), 4000);
        assert_eq!(delay(b"MemFree: 32000 kB\nMemAvailable: 40000 kB\n", 4000), 4000);
        assert_eq!(delay(b"MemFree: 32000 kB\nMemAvailable: 45000 kB\n", 4000), 0);
        assert_eq!(delay(b"MemFree: 9000 kB\nMemAvailable: 45000 kB\n", 0), u32::MAX);
        assert_eq!(delay(b"Cached: 50000 kB\n", 0), u32::MAX);
    }

    #[test]
    fn old_kernel() {
        let m = parse(b"MemFree: 33100 kB\nCached: 78672 kB\nDirty: 0 kB\n");
        assert_eq!(pressure(&m, 0), 0);
    }

    #[test]
    fn requested_work_recovers_independently_of_speculative_prefetch() {
        let idle = parse(b"MemFree: 32448 kB\nCached: 18820 kB\nSReclaimable: 9436 kB\nShmem: 108 kB\n");
        assert_eq!(pressure(&idle, 0), LOW);
        assert_eq!(pressure(&idle, LOW | BACKOFF), LOW);
        let critical = pressure(&parse(b"MemFree: 9300 kB\nCached: 98000 kB\n"), 0);
        assert_eq!(critical, LOW | BACKOFF);
        let missing = pressure(&Mem::default(), critical);
        assert_eq!(missing, LOW | BACKOFF | UNKNOWN);
        let partial = parse(b"MemFree: 13500 kB\nMemAvailable: 30000 kB\n");
        assert_eq!(pressure(&partial, missing), critical);
        assert_eq!(pressure(&partial, LOW), LOW);
        assert_eq!(pressure(&parse(b"MemFree: 19000 kB\nMemAvailable: 20000 kB\n"), 0), critical);
    }

    #[test]
    fn pressure_hysteresis() {
        let sample = b"MemFree: 26000 kB\nMemAvailable: 55000 kB\n";
        let read = |prev| unsafe { zx_rust_pressure(sample.as_ptr(), sample.len(), prev) };
        assert_eq!(read(UNKNOWN), 0);
        assert_eq!(read(0), 0);
        assert_eq!(read(LOW), LOW);
        assert_eq!(read(LOW | UNKNOWN), LOW);
        let missing = |prev| unsafe { zx_rust_pressure(core::ptr::null(), 0, prev) };
        assert_eq!(missing(UNKNOWN), UNKNOWN);
        assert_eq!(read(missing(0)), 0);
        assert_eq!(read(missing(LOW)), LOW);
    }

    #[test]
    fn dirty_and_unknown() {
        let busy = LOW | WRITE_BUSY;
        assert_eq!(pressure(&parse(b"MemFree: 80000 kB\nDirty: 17000 kB\n"), 0), busy);
        assert_eq!(pressure(&parse(b"MemFree: 80000 kB\nWriteback: 9000 kB\n"), 0), busy);
        assert_eq!(pressure(&parse(b"bad"), busy), busy | UNKNOWN);
        assert_eq!(pressure(&parse(b"MemFree: 80000 kB\nDirty: 10000 kB\n"), busy | UNKNOWN), busy);
        assert_eq!(pressure(&parse(b"MemFree: 80000 kB\nDirty: 4000 kB\n"), busy), 0);
        assert_eq!(pressure(&parse(b"bad"), 0), UNKNOWN);
        assert_eq!(pressure(&parse(b"bad"), LOW), LOW | UNKNOWN);
    }

    #[test]
    fn admission() {
        assert_eq!(zx_rust_prefetch(0, 20_000_000, 20_000_000, 1, 190000, 200000, 0), 0);
        let idle = pressure(&parse(b"MemFree: 35156 kB\nCached: 26508 kB\n"), LOW);
        let flac = 50_507_983;
        assert_eq!(zx_rust_prefetch(idle, flac, flac, 1, 12000, 257909, 0), 0);
        assert_eq!(zx_rust_prefetch(idle, flac, flac, 1, 12000, 0, 0), 0);
        assert_eq!(zx_rust_prefetch(idle, flac, flac, 0, 12000, 257909, 0), NOT_DUE);
        assert_eq!(zx_rust_prefetch(idle, flac, 49_500_000, 0, 227908, 257909, 0), NOT_DUE);
        assert_eq!(zx_rust_prefetch(idle, flac, 49_500_000, 0, 227909, 257909, 0), 0);
        assert_eq!(zx_rust_prefetch(idle, flac, 49_500_000, 0, 227909, 257909, 1), BUSY);
        for bit in [BACKOFF, UNKNOWN, WRITE_BUSY] {
            assert_eq!(zx_rust_prefetch(idle | bit, flac, flac, 1, 12000, 257909, 0), bit);
        }
        assert_eq!(zx_rust_prefetch(0, flac, flac, -1, 235000, 257909, 0), INCOMPLETE);
        assert_eq!(zx_rust_prefetch(0, flac, flac - 1, 1, 235000, 257909, 0), INCOMPLETE);
    }

    #[test]
    fn edge_cases() {
        assert_ne!(zx_rust_prefetch(0, 0, 0, 1, 0, 0, 0), 0);
        assert_ne!(zx_rust_prefetch(0, 1, 1, 1, u32::MAX, i32::MAX, 0), 0);
    }
}
