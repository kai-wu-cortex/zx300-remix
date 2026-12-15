// SPDX-License-Identifier: MIT
// The analyzer owns an 8-second ring of 10 ms onset levels. Linearize it once
// per measurement instead of doing two remainder operations per lag/sample.
const TICKS: usize = 800;
const MIN_LAG: usize = 30;
const MAX_LAG: usize = 100;

extern "C" {
    fn sqrt(x: f64) -> f64;
}

/// # Safety
/// When count == 800 and ticks >= 400, a non-null ring must point to 800
/// initialized, aligned f32 samples, immutable for the duration of this call.
#[no_mangle]
pub unsafe extern "C" fn zx_rust_tempo(ring: *const f32, count: u32, ticks: u32) -> i32 {
    if ticks < 400 || count as usize != TICKS || ring.is_null() {
        return 0;
    }
    let ring = unsafe { core::slice::from_raw_parts(ring, TICKS) };
    let len = (ticks as usize).min(TICKS);
    let mut samples = [0.0f32; TICKS];
    let mut head = ticks as usize % TICKS;
    for out in &mut samples[..len] {
        if head == 0 {
            head = TICKS;
        }
        head -= 1;
        *out = ring[head];
    }
    let data = &samples[..len];
    // Each lag uses a shorter prefix for the second channel of the
    // autocorrelation. Share the exact left-to-right sums. Avoid subtracting
    // cumulative sums for the first channel, which could alter quiet passages.
    let mut energy = [0.0f64; MAX_LAG + 1];
    let mut sum = 0.0;
    for (i, &v) in data[..len - MIN_LAG].iter().enumerate() {
        sum += (v * v) as f64;
        let lag = len - i - 1;
        if lag <= MAX_LAG {
            energy[lag] = sum;
        }
    }
    let mut best = 0.30;
    let mut bpm = 0;
    for (lag, &y) in energy.iter().enumerate().skip(MIN_LAG) {
        if y < 1e-6 {
            continue;
        }
        let mut x = 0.0;
        let mut xy = 0.0;
        for (&u, &v) in data[lag..].iter().zip(data) {
            x += (u * u) as f64;
            xy += (u * v) as f64;
        }
        if x < 1e-6 {
            continue;
        }
        let score = xy / unsafe { sqrt(x * y) };
        if score > best + 0.005 {
            best = score;
            bpm = (6000.0 / lag as f64 + 0.5) as i32;
        }
    }
    bpm
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rhythm_and_guards() {
        let mut ring = [0.0f32; TICKS];
        let measure = |r: &[f32], ticks| unsafe { zx_rust_tempo(r.as_ptr(), r.len() as u32, ticks) };
        assert_eq!(measure(&ring, 800), 0);
        for i in (0..TICKS).step_by(50) {
            ring[i] = 1.0;
        }
        assert_eq!(measure(&ring[..799], 800), 0);
        assert_eq!(measure(&ring, 399), 0);
        assert_eq!(measure(&ring, 400), 120);
        assert_eq!(measure(&ring, 934), 120);
        assert_eq!(unsafe { zx_rust_tempo(core::ptr::null(), 800, 800) }, 0);
    }
}
