// SPDX-License-Identifier: MIT
//! Read-only Sony handoff preflight. No player controls, database writes or heap.
//! Run with rustc --edition=2021 --test sony_session.rs.
#[path = "sony_cache.rs"]
mod sony_cache;
#[path = "sony_format.rs"]
mod sony_format;
pub use sony_cache::parse_state;
pub use sony_format::{Codec, Format};

/// Only the RX2 sidecar supplies the relative MUSIC/NetEase path. The caller
/// validates the numeric id against cache metadata and opens that exact file
/// as a regular file without following symlinks. All reads use that same fd.
pub struct Candidate<'a> {
    pub filename: &'a str,
    pub format: Format,
}

pub fn inspect<'a>(
    id: &str, state: &'a [u8], metadata_bytes: u64, file_bytes: u64,
    mut read_exact_at: impl FnMut(u64, &mut [u8]) -> bool,
) -> Option<Candidate<'a>> {
    let record = parse_state(state, metadata_bytes)?;
    if record.bytes != file_bytes { return None; }
    let mut window = [0u8; 1536];
    let prefix = &mut window[..104.min(file_bytes as usize)];
    if !read_exact_at(0, prefix) || !sony_cache::marker_matches(prefix, id, record.filename) {
        return None;
    }
    let offset = sony_format::audio_offset(prefix, file_bytes)?;
    let format = if offset == 0 {
        // The comment block is required by RX2. It cannot consume the audio.
        let comment = u32::from_be_bytes([0, prefix[43], prefix[44], prefix[45]]);
        let frame = u32::from_be_bytes([0, prefix[15], prefix[16], prefix[17]]);
        if 46 + u64::from(comment) + u64::from(frame.max(6)) > file_bytes { return None; }
        sony_format::probe(prefix, file_bytes)?
    } else {
        let remaining = file_bytes - offset;
        let data = &mut window[..1536.min(remaining as usize)];
        if !read_exact_at(offset, data) || data.starts_with(b"ID3") { return None; }
        sony_format::probe(data, remaining)?
    };
    if (format.codec == Codec::Flac) != record.filename.ends_with(".flac") { return None; }
    Some(Candidate { filename: record.filename, format })
}

/// Validate the RX2 record against an already open, size-checked library file.
/// The return value is the sample rate, or zero. A successful probe also
/// confirms that the codec matches the supplied filename's extension.
///
/// # Safety
/// Non-null pointers must be readable for their stated lengths during this
/// call. The callback must copy exactly len bytes to the borrowed destination
/// before returning 1, or return 0 on failure, and never retain its pointer.
#[no_mangle]
pub unsafe extern "C" fn zx_sony_cached_rate(
    id: *const u8, id_len: usize, state: *const u8, state_len: usize,
    filename: *const u8, name_len: usize, bytes: u32, fd: i32,
    read: Option<unsafe extern "C" fn(i32, u32, *mut u8, usize) -> i32>,
) -> u32 {
    let Some(read) = read else { return 0 };
    if fd < 0 || id.is_null() || state.is_null() || filename.is_null()
        || !(1..=18).contains(&id_len) || !(1..320).contains(&state_len)
        || !(1..240).contains(&name_len)
    {
        return 0;
    }
    let Ok(id) = core::str::from_utf8(unsafe { core::slice::from_raw_parts(id, id_len) })
        else { return 0 };
    let state = unsafe { core::slice::from_raw_parts(state, state_len) };
    let name = unsafe { core::slice::from_raw_parts(filename, name_len) };
    let candidate = inspect(id, state, bytes.into(), bytes.into(), |at, buf| {
        // RX2 files are limited to 512 MiB, including the tag.
        unsafe { read(fd, at as u32, buf.as_mut_ptr(), buf.len()) == 1 }
    });
    candidate.filter(|c| c.filename.as_bytes() == name)
        .map_or(0, |c| c.format.sample_rate)
}

/// A trusted library lookup must resolve the exact path to one unique entry.
/// Sony may announce the next entry before its track number and duration.
#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub struct Track {
    pub generation: u64,
    pub entry: u32,
    pub track: u32,
    pub tracks: u32,
    pub duration_ms: u32,
}

pub struct Selection {
    expected: Track,
    first_ms: Option<u64>,
    last_ms: u64,
    deadline_ms: u64,
}

impl Candidate<'_> {
    /// Resolve only one matching Sony row. A matching title or time alone
    /// is insufficient. Reject ambiguous matches and stale duration metadata.
    pub fn select(&self, rows: &[(&str, Track)], now_ms: u64) -> Option<Selection> {
        let mut matches = rows.iter().filter(|(name, _)| *name == self.filename);
        let expected = matches.next()?.1;
        if matches.next().is_some() || expected.generation == 0 || expected.entry == 0
            || expected.track == 0 || expected.track > expected.tracks || expected.duration_ms == 0
            || self.format.duration_ms.is_some_and(|ms| ms.abs_diff(expected.duration_ms) > 1)
        {
            return None;
        }
        Some(Selection { expected, first_ms: None, last_ms: now_ms,
                         deadline_ms: now_ms.checked_add(5000)? })
    }
}

#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub enum Status { Pending, Selected, Expired }

impl Selection {
    /// Feed complete monotonic snapshots (None when unavailable). Two
    /// agreeing observations certify selection only, never actual playback.
    pub fn observe(&mut self, now_ms: u64, sample: Option<Track>) -> Status {
        if now_ms < self.last_ms || now_ms >= self.deadline_ms
            || sample.is_some_and(|s| s.generation != self.expected.generation)
        {
            self.deadline_ms = 0;
            return Status::Expired;
        }
        self.last_ms = now_ms;
        if sample != Some(self.expected) {
            self.first_ms = None;
            return Status::Pending;
        }
        match self.first_ms.map(|t| now_ms - t) {
            Some(100..=1000) => return Status::Selected,
            Some(0..=99) => (),
            _ => self.first_ms = Some(now_ms),
        }
        Status::Pending
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const STATE: &[u8] = b"10000 10000 1\nsong.mp3\nRX2\n";
    const TARGET: Track = Track { generation: 7, entry: 268437830,
                                  track: 2, tracks: 481, duration_ms: 52767 };
    fn mp3(at: u64, dst: &mut [u8]) -> bool {
        match at {
            0 => dst[..34].copy_from_slice(b"ID3\x03\0\0\0\0\x40\0PRIV\0\0\0\x0e\0\0zx300-remix\x0042"),
            8202 => {
                dst[..4].copy_from_slice(&[0xff, 0xfb, 0x90, 0]);
                dst[417..421].copy_from_slice(&[0xff, 0xfb, 0x90, 0]);
            }
            _ => return false,
        }
        true
    }

    #[test]
    fn ffi_rejects_rotated_name_bad_lengths_and_read_failure() {
        unsafe extern "C" fn read(fd: i32, at: u32, dest: *mut u8, len: usize) -> i32 {
            if fd != 7 || len > 1536 { return 0; }
            mp3(at.into(), unsafe { core::slice::from_raw_parts_mut(dest, len) }) as i32
        }
        let run = |name: &[u8], n: usize, fd| unsafe {
            zx_sony_cached_rate(b"42".as_ptr(), 2, STATE.as_ptr(), n, name.as_ptr(),
                                name.len(), 10000, fd, Some(read))
        };
        assert_eq!(run(b"song.mp3", STATE.len(), 7), 44100);
        assert_eq!(run(b"wrong.mp3", STATE.len(), 7), 0);
        assert_eq!(run(b"song.mp3", STATE.len()-1, 7), 0);
        assert_eq!(run(b"song.mp3", STATE.len(), 8), 0);
        assert_eq!(unsafe { zx_sony_cached_rate(core::ptr::null(), 0, STATE.as_ptr(),
             STATE.len(), b"song.mp3".as_ptr(), 8, 10000, 7, Some(read)) }, 0);
    }

    #[test]
    fn two_bounded_reads_skip_artwork_and_identify_the_actual_codec() {
        let mut bytes = 0;
        let c = inspect("42", STATE, 10000, 10000, |at, dst| {
            bytes += dst.len();
            mp3(at, dst)
        }).unwrap();
        assert_eq!((c.format.codec, c.format.sample_rate, bytes), (Codec::Mp3, 44100, 1640));
        assert!(inspect("43", STATE, 10000, 10000, mp3).is_none());
        assert!(inspect("42", STATE, 10000, 9999, |_, _| panic!()).is_none());
        assert!(inspect("42", STATE, 10000, 10000, |at, d| at == 0 && mp3(at, d)).is_none());
        assert!(inspect("42", STATE, 10000, 10000, |at, d| {
            mp3(at, d);
            if at > 0 { d[..3].copy_from_slice(b"ID3"); }
            true
        }).is_none());
    }

    #[test]
    fn flac_comment_and_library_duration_must_fit() {
        let state = b"4096 4096 1\nsong.flac\nRX2\n";
        let mut h = [0u8; 104];
        h[..12].copy_from_slice(b"fLaC\0\0\0\x22\x10\0\x10\0");
        let info: u64 = (44100 << 44) | (1 << 41) | (15 << 36) | 441000;
        h[18..26].copy_from_slice(&info.to_be_bytes());
        h[42..61].copy_from_slice(b"\x84\0\0\x24\x0b\0\0\0ZX300 Remix");
        h[61] = 1;
        h[65] = 13;
        h[69..82].copy_from_slice(b"NETEASE_ID=42");
        let check = |h: &[u8]| inspect("42", state, 4096, 4096, |at, d| {
            assert_eq!(at, 0); d.copy_from_slice(h); true
        });
        let c = check(&h).unwrap();
        assert_eq!(c.format.duration_ms, Some(10000));
        assert!(c.select(&[("song.flac", TARGET)], 0).is_none());
        let t = Track { duration_ms: 10001, ..TARGET };
        assert!(c.select(&[("song.flac", t)], 0).is_some());
        h[44] = 16;
        assert!(check(&h).is_none());
    }

    #[test]
    fn observed_next_entry_with_previous_metadata_is_not_a_confirmation() {
        let c = inspect("42", STATE, 10000, 10000, mp3).unwrap();
        let row = ("song.mp3", TARGET);
        assert!(c.select(&[("other.mp3", TARGET)], 0).is_none());
        assert!(c.select(&[row, row], 0).is_none());
        let mut s = c.select(&[row], 0).unwrap();
        let stale = Track { track: 1, duration_ms: 234866, ..TARGET };
        assert_eq!(s.observe(100, Some(stale)), Status::Pending);
        assert_eq!(s.observe(150, Some(TARGET)), Status::Pending);
        assert_eq!(s.observe(210, Some(TARGET)), Status::Pending);
        assert_eq!(s.observe(260, None), Status::Pending);
        assert_eq!(s.observe(310, Some(TARGET)), Status::Pending);
        assert_eq!(s.observe(450, Some(TARGET)), Status::Selected);
        assert_eq!(s.observe(451, Some(stale)), Status::Pending);
    }

    #[test]
    fn gaps_restart_observation_and_generations_invalidate_selection() {
        let c = inspect("42", STATE, 10000, 10000, mp3).unwrap();
        for (end, gen) in [(3000, 8), (5000, 7), (100, 7)] {
            let mut s = c.select(&[("song.mp3", TARGET)], 0).unwrap();
            assert_eq!(s.observe(100, Some(TARGET)), Status::Pending);
            assert_eq!(s.observe(1110, Some(TARGET)), Status::Pending);
            assert_eq!(s.observe(end, Some(Track {generation: gen, ..TARGET})), Status::Expired);
            assert_eq!(s.observe(3100, Some(TARGET)), Status::Expired);
        }
    }
}
