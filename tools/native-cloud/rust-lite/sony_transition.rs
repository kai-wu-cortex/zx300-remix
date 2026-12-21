// SPDX-License-Identifier: MIT
//! Sony's slider also emits playEnded after a drag. Require an independent
//! run of real-time progression ending exactly at the track boundary.
//! The host resets this history on a seek, route change or loss of identity.
const AT_END: u32 = 3;

#[no_mangle]
pub extern "C" fn zx_sony_tail_step(
    streak: u32, from: u32, to: u32, duration: u32, delta_ms: u64,
) -> u32 {
    if from >= to || to > duration || !(150..=750).contains(&delta_ms) {
        return 0;
    }
    let advance = u64::from(to - from);
    if advance > delta_ms + 130 {
        return 0;
    }
    if to == duration {
        // The final tick may be short, but a jump or a lone end point
        // cannot establish natural completion.
        return if streak == 2 { AT_END } else { 0 };
    }
    if advance.abs_diff(delta_ms) > (delta_ms / 3).max(100) {
        return 0;
    }
    if streak == 1 || streak == 2 { 2 } else { 1 }
}

// The 2.02 page can hold a whole-second value for one extra UI poll.
// The held poll contributes no advance. Require a full second of real
// progress across both fresh responses, including the exact end point.
#[no_mangle]
pub extern "C" fn zx_sony_tail_after_repeat(
    streak: u32, from: u32, to: u32, duration: u32, held_ms: u32, delta_ms: u64,
) -> u32 {
    if !(250..=700).contains(&held_ms) || !(250..=700).contains(&delta_ms)
        || !(850..=1150).contains(&(u64::from(held_ms)+delta_ms))
        || from == 0 || from % 1000 != 0 || to.checked_sub(from) != Some(1000)
        || to > duration || streak > 2 { return 0; }
    if to == duration { return if streak == 2 { AT_END } else { 0 }; }
    (streak+1).min(2)
}

// An admitted selection can progress through drain and an idle check
// once, never across a late exit or another owner. The two idle samples
// are measured AFTER successful child exit, not after sending D.
#[no_mangle]
pub extern "C" fn zx_sony_transfer_phase(
    request_ms: u64, clean_ms: u64, now_ms: u64, same_selection: u32, idle: u32,
) -> u32 {
    if request_ms == 0 || now_ms < request_ms || now_ms - request_ms > 5000
        || same_selection != 1 || idle != 1
    {
        return 0;
    }
    if clean_ms == 0 { return 1; }
    if clean_ms < request_ms || clean_ms > now_ms || now_ms - clean_ms > 750 {
        return 0;
    }
    if now_ms - clean_ms < 200 { 1 } else { 2 }
}

#[cfg(test)]
mod tests {
    use super::{zx_sony_tail_step as tick, zx_sony_transfer_phase as phase};

    #[test]
    fn whole_second_does_not_count_a_repeat_or_a_jump_as_an_extra_step() {
        use super::zx_sony_tail_after_repeat as step;
        assert_eq!(step(0, 60000, 61000, 63000, 510, 490),1);
        assert_eq!(step(1, 61000, 62000, 63000, 490, 510),2);
        assert_eq!(step(2, 62000, 63000, 63000, 500, 500),3);
        for (held,dt) in [(0,500),(500,0),(250,250),(700,700),(500,u64::MAX)] {
            assert_eq!(step(2,62000,63000,63000,held,dt),0);
        }
        for (streak,from,to) in [(1,62000,63000),(2,61000,63000),(2,62000,62000),
                                 (2,62000,61000),(2,61500,62500),(2,63000,64000)] {
            assert_eq!(step(streak,from,to,63000,500,500),0);
        }
    }

    #[test]
    fn continuous_tail_and_short_final_tick() {
        let a = tick(0, 58450, 58950, 60000, 500);
        let b = tick(a, 58950, 59450, 60000, 500);
        let c = tick(b, 59450, 59950, 60000, 500);
        assert_eq!((a, b, c, tick(c, 59950, 60000, 60000, 500)), (1, 2, 2, 3));
    }

    #[test]
    fn no_slider_only_jump_stall_or_replay() {
        for (s, from, to, dt) in [(0, 59900, 60000, 500), (1, 59900, 60000, 500),
            (2, 1000, 60000, 500), (2, 59800, 59800, 500), (2, 59900, 59800, 500),
            (2, 59999, 60001, 500), (2, 59901, 60000, 751), (2, 59900, 60000, 100),
            (3, 60000, 60000, 500), (2, 59000, 59001, 500)] {
            assert_eq!(tick(s, from, to, 60000, dt), 0);
        }
    }

    #[test]
    fn only_clean_exit_and_stable_idle_authorize_handoff() {
        assert_eq!(phase(100, 0, 5000, 1, 1), 1);
        assert_eq!(phase(100, 300, 499, 1, 1), 1);
        assert_eq!(phase(100, 300, 500, 1, 1), 2);
        for (start, clean, now, same, idle) in [(100, 300, 500, 0, 1), (100, 300, 500, 1, 0),
            (100, 300, 1051, 1, 1), (100, 4900, 5101, 1, 1), (100, 300, 250, 1, 1),
            (100, 50, 350, 1, 1), (100, 0, 99, 1, 1), (0, 300, 600, 1, 1)] {
            assert_eq!(phase(start, clean, now, same, idle), 0);
        }
    }
}
