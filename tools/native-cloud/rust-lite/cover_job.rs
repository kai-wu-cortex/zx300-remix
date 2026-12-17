// SPDX-License-Identifier: MIT
// The launcher increments attempts before fork. A launch failure consumes
// the same finite budget as a worker failure. Zero means no pending retry.
#[no_mangle]
pub extern "C" fn zx_cover_retry_ms(attempts: u32, spawn_failure: u32) -> u32 {
    match (attempts, spawn_failure) {
        (1 | 2, 1) => 3000,
        (1, 0) => 1500,
        (2, 0) => 5000,
        _ => 0,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn last_launch_failure_never_leaves_a_timer() {
        for (spawn, expected) in [(1, [3000, 3000, 0]), (0, [1500, 5000, 0])] {
            assert_eq!([1, 2, 3].map(|n| zx_cover_retry_ms(n, spawn)), expected);
            assert_eq!(zx_cover_retry_ms(0, spawn), 0);
            assert_eq!(zx_cover_retry_ms(u32::MAX, spawn), 0);
        }
    }
}
