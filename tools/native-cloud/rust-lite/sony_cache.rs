// SPDX-License-Identifier: MIT
// Read-only subset of cache.h and music_library.h for Sony handoff.
// Only RX2 carries both a library name and an ID embedded by music_tags.h.

pub struct Record<'a> {
    pub bytes: u64,
    pub filename: &'a str,
}

fn library_name(name: &str) -> bool {
    name.len() < 240
        && !name.starts_with(['.', ' '])
        && (name.ends_with(".mp3") || name.ends_with(".flac"))
        && !name.chars().any(|c| c.is_control() || "/\\:*?\"<>|".contains(c))
}

/// Parse the *whole* sidecar and cross-check the byte count from metadata.
/// The caller must still check the actual regular file length.
pub fn parse_state(state: &[u8], expected_bytes: u64) -> Option<Record<'_>> {
    if state.len() >= 320 || !(1..=512 * 1024 * 1024).contains(&expected_bytes) {
        return None;
    }
    let data = core::str::from_utf8(state).ok()?;
    let (progress, filename) = data.strip_suffix("\nRX2\n")?.split_once('\n')?;
    let (got, total) = progress.strip_suffix(" 1")?.split_once(' ')?;
    if got != total || got.len() > 9 || got.starts_with('0')
        || !got.bytes().all(|b| b.is_ascii_digit()) || !library_name(filename)
    {
        return None;
    }
    let bytes = got.parse::<u64>().ok()?;
    (bytes == expected_bytes).then_some(Record { bytes, filename })
}

/// Inspect only the first private field. Read up to 104 bytes as in
/// library_marked(), passing only bytes actually read, never zero padding.
/// An ID match does not establish decodability or Sony library membership.
pub fn marker_matches(prefix: &[u8], id: &str, filename: &str) -> bool {
    let n = id.len();
    if !(1..=18).contains(&n) || !id.bytes().all(|b| b.is_ascii_digit())
        || !library_name(filename)
    {
        return false;
    }
    if filename.ends_with(".mp3") {
        // ID3v2.3: synchsafe tag length, big-endian PRIV frame length.
        if prefix.len() < 32 + n || !prefix.starts_with(b"ID3\x03\0\0") {
            return false;
        }
        let mut size = 0usize;
        for &b in &prefix[6..10] {
            if b >= 128 { return false; }
            size = (size << 7) | b as usize;
        }
        return size >= 22 + n
            && &prefix[10..17] == b"PRIV\0\0\0"
            && prefix[17] as usize == 12 + n
            && &prefix[18..32] == b"\0\0zx300-remix\0"
            && &prefix[32..32 + n] == id.as_bytes();
    }
    // STREAMINFO precedes the Vorbis comment block. Its big-endian payload
    // length must cover vendor, count, first field and remaining length words.
    if prefix.len() < 80 + n || !prefix.starts_with(b"fLaC\0\0\0\x22")
        || prefix[42] & 0x7f != 4
    {
        return false;
    }
    let size = u32::from_be_bytes([0, prefix[43], prefix[44], prefix[45]]);
    let count = u32::from_le_bytes([prefix[61], prefix[62], prefix[63], prefix[64]]);
    (1..=4096 + 7).contains(&count)
        && size >= 34 + n as u32 + 4 * (count - 1)
        && &prefix[46..61] == b"\x0b\0\0\0ZX300 Remix"
        && prefix[65] as usize == 11 + n
        && &prefix[66..80] == b"\0\0\0NETEASE_ID="
        && &prefix[80..80 + n] == id.as_bytes()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rx2_borrows_complete_library_name() {
        let s = "536870912 536870912 1\n甲 - 歌 (2).flac\nRX2\n";
        let r = parse_state(s.as_bytes(), 536870912).unwrap();
        assert_eq!(r.bytes, 536870912);
        assert_eq!(r.filename, "甲 - 歌 (2).flac");
        assert!(parse_state(s.as_bytes(), 536870911).is_none());
        assert!(parse_state(b"536870913 536870913 1\na.mp3\nRX2\n", 536870913).is_none());
        assert!(parse_state(b"0 0 1\na.mp3\nRX2\n", 0).is_none());
    }

    #[test]
    fn rejects_partial_legacy_and_ambiguous_states() {
        let s = b"99 99 1\na.mp3\nRX2\n";
        assert!(parse_state(s, 99).is_some());
        for end in 0..s.len() {
            assert!(parse_state(&s[..end], 99).is_none());
        }
        for state in [
            "99 99 1\na.mp3\nRX2\nx", "99 99 1\na.mp3\nextra\nRX2\n",
            "98 99 1\na.mp3\nRX2\n", "99 99 0\na.mp3\nRX2\n",
            "+99 +99 1\na.mp3\nRX2\n", "099 099 1\na.mp3\nRX2\n",
            "99 99 1\n../a.mp3\nRX2\n", "99 99 1\nx\\a.mp3\nRX2\n",
            "99 99 1\n.a.mp3\nRX2\n", "99 99 1\nx:a.mp3\nRX2\n",
            "99 99 1\nx\0a.mp3\nRX2\n", "99 99 1\na.wav\nRX2\n",
        ] {
            assert!(parse_state(state.as_bytes(), 99).is_none());
        }
        assert!(parse_state(b"99 99 1\n\xff.mp3\nRX2\n", 99).is_none());
        let mut name = [b'a'; 240];
        name[236..].copy_from_slice(b".mp3");
        assert!(!library_name(core::str::from_utf8(&name).unwrap()));
        assert!(library_name(core::str::from_utf8(&name[1..]).unwrap()));
    }

    #[test]
    fn mp3_private_field_must_fit_and_match_exactly() {
        let mut p = *b"ID3\x03\0\0\0\0\0\x18PRIV\0\0\0\x0e\0\0zx300-remix\x0042";
        assert!(marker_matches(&p, "42", "a.mp3"));
        for end in 0..p.len() {
            assert!(!marker_matches(&p[..end], "42", "a.mp3"));
        }
        for id in ["", "4", "43", "420", "a2", "1234567890123456789"] {
            assert!(!marker_matches(&p, id, "a.mp3"));
        }
        assert!(!marker_matches(&p, "42", "a.flac"));
        p[9] = 23;
        assert!(!marker_matches(&p, "42", "a.mp3"));
        p[9] = 128;
        assert!(!marker_matches(&p, "42", "a.mp3"));
        p[9] = 24;
        p[31] = b'x';
        assert!(!marker_matches(&p, "42", "a.mp3"));
    }

    #[test]
    fn flac_first_comment_and_metadata_boundaries() {
        let id = "123456789012345678";
        let mut p = [0u8; 104];
        p[..8].copy_from_slice(b"fLaC\0\0\0\x22");
        p[42..61].copy_from_slice(b"\x84\0\0\x34\x0b\0\0\0ZX300 Remix");
        p[61] = 1;
        p[65] = 29;
        p[69..80].copy_from_slice(b"NETEASE_ID=");
        p[80..98].copy_from_slice(id.as_bytes());
        assert!(marker_matches(&p, id, "a.flac"));
        p[42] = 4;
        assert!(marker_matches(&p[..98], id, "a.flac"));
        for end in 0..98 {
            assert!(!marker_matches(&p[..end], id, "a.flac"));
        }
        assert!(!marker_matches(&p, &id[..17], "a.flac"));
        assert!(!marker_matches(&p, id, "a.mp3"));
        for pos in [4, 42, 45, 50, 61, 65, 69, 97] {
            let mut invalid = p;
            invalid[pos] = if pos == 4 { 128 } else { 0 };
            assert!(!marker_matches(&invalid, id, "a.flac"));
        }
    }
}
