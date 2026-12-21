// SPDX-License-Identifier: MIT
//! Bounded codec probe for a complete cache file. Headers identify a candidate,
//! not successful decoding, file integrity, or Sony library membership.

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Codec { Mp3, Flac }

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Format {
    pub sample_rate: u32,
    pub channels: u8,
    pub bits: u8, // Zero for MP3. Do not infer PCM precision from bitrate.
    pub codec: Codec,
    pub duration_ms: Option<u32>,
}

/// Read only the first ten bytes before seeking past a potentially large ID3v2
/// tag. Its four size octets are synchsafe and exclude header and v2.4 footer.
pub fn audio_offset(prefix: &[u8], file_len: u64) -> Option<u64> {
    if file_len < 4 || prefix.len() < 4 { return None; }
    if !prefix.starts_with(b"ID3") { return Some(0); }
    let h = prefix.get(..10)?;
    let flags = match h[3] { 2 => 0xc0, 3 => 0xe0, 4 => 0xf0, _ => return None };
    if h[4] == 0xff || h[5] & !flags != 0 { return None; }
    let mut size = 0u64;
    for &b in &h[6..10] {
        if b >= 128 { return None; }
        size = (size << 7) | b as u64;
    }
    let offset = size + if h[5] & 0x10 != 0 { 20 } else { 10 };
    (offset + 4 <= file_len).then_some(offset)
}

/// Pass the full prefix and file length, or a window and remaining length
/// starting at audio_offset(). 1536 bytes after ID3 suffice in both cases.
pub fn probe(header: &[u8], file_len: u64) -> Option<Format> {
    let offset = audio_offset(header, file_len)?;
    let audio = header.get(offset as usize..)?;
    let bytes = file_len - offset;
    if audio.starts_with(b"fLaC") { return flac(audio.get(..42)?, bytes); }

    // Maximum first frame is 1441 bytes. VBR and padding may change between
    // frames. Require the second frame to fit the file, not the read window.
    let (first, n) = mp3_frame(audio)?;
    let (second, m) = mp3_frame(audio.get(n..)?)?;
    (first == second && (n + m) as u64 <= bytes).then_some(first)
}

fn flac(h: &[u8], bytes: u64) -> Option<Format> {
    if h[4] & 0x7f != 0 || h[5..8] != [0, 0, 34] { return None; }
    let min_block = u16::from_be_bytes([h[8], h[9]]);
    let max_block = u16::from_be_bytes([h[10], h[11]]);
    let min_frame = u32::from_be_bytes([0, h[12], h[13], h[14]]);
    let max_frame = u32::from_be_bytes([0, h[15], h[16], h[17]]);
    let payload_at = if h[4] & 0x80 != 0 { 42 } else { 46 };
    if min_block < 16 || min_block > max_block || (max_frame != 0 && max_frame < min_frame)
        || bytes < payload_at + max_frame.max(min_frame).max(6) as u64 { return None; }

    let info = u64::from_be_bytes(h[18..26].try_into().ok()?);
    let sample_rate = (info >> 44) as u32;
    let channels = ((info >> 41) & 7) as u8 + 1;
    let bits = ((info >> 36) & 31) as u8 + 1;
    let samples = info & ((1 << 36) - 1);
    if sample_rate == 0 || bits < 4 || samples == 0 { return None; }
    let ms = u32::try_from(samples * 1000 / sample_rate as u64).ok()?;
    Some(Format { sample_rate, channels, bits, codec: Codec::Flac, duration_ms: Some(ms) })
}

/// The API and old cache records can omit the duration or round it to a
/// second. The stock clock must still match the actual file to the ms.
/// # Safety
/// A non-null header must point to the first 42 published bytes of the
/// pinned file. The caller independently checks its first audio frame.
#[no_mangle]
pub unsafe extern "C" fn zx_sony_flac_duration(header: *const [u8; 42], total: u32, listed: u32) -> u32 {
    const DAY: u32 = 86_400_000;
    if header.is_null() || listed > DAY { return 0; }
    let h = unsafe { &*header };
    if !h.starts_with(b"fLaC") { return 0; }
    let Some(ms) = flac(h, total.into()).and_then(|f| f.duration_ms) else { return 0; };
    if ms > DAY || (listed != 0 && listed.abs_diff(ms) >= 1000) { return 0; }
    ms
}

fn mp3_frame(h: &[u8]) -> Option<(Format, usize)> {
    let h = h.get(..4)?;
    let version = (h[1] >> 3) & 3;
    let index = (h[2] >> 4) as usize;
    if h[0] != 0xff || h[1] & 0xe6 != 0xe2 || version == 1 || index == 0 || index == 15
        || h[3] & 3 == 2 { return None; }
    let base = [44100, 48000, 32000].get(((h[2] >> 2) & 3) as usize)?;
    let sample_rate = base / match version { 3 => 1, 2 => 2, _ => 4 };
    let channels = if h[3] >> 6 == 3 { 1 } else { 2 };
    let scaled = if version == 3 {
        144000 * [0,32,40,48,56,64,80,96,112,128,160,192,224,256,320][index]
    } else {
        72000 * [0,8,16,24,32,40,48,56,64,80,96,112,128,144,160][index]
    };
    let size = scaled / sample_rate + ((h[2] >> 1) & 1) as u32;
    Some((Format { sample_rate, channels, bits: 0, codec: Codec::Mp3, duration_ms: None }, size as usize))
}

/// Locate real compressed audio, not a cover, comment or ID3 page. The
/// producer may preallocate the file, so bound every read by the flushed
/// prefix. Do not linear-scan metadata or allocate a tag-sized buffer.
fn first_audio(codec: Codec, total: u32, prefix: u32,
               read: impl FnMut(u32, &mut [u8]) -> bool) -> Option<u32> {
    inspect_audio(codec,total,prefix,&mut 0,read)
}

// Only a missing, in-bounds part of a header can postpone admission.
// Invalid metadata and failed reads are terminal, even for a growing file.
fn inspect_audio(codec: Codec, total: u32, prefix: u32, need: &mut u32,
                 mut read: impl FnMut(u32, &mut [u8]) -> bool) -> Option<u32> {
    *need = u32::MAX;
    if prefix >= total { return None; }
    let mut published = |offset: u32, buf: &mut [u8]| {
        let end = offset.checked_add(buf.len() as u32)?;
        if end > total { return None; }
        if end > prefix { *need = end; return None; }
        read(offset,buf).then_some(())
    };
    let mut window = [0u8;42];
    published(0,&mut window[..10])?;
    let offset = u32::try_from(audio_offset(&window[..10], total.into())?).ok()?;
    if codec == Codec::Mp3 {
        let h = &mut window[..4];
        published(offset,h)?;
        let (first,n) = mp3_frame(h)?;
        let second_at = offset.checked_add(n as u32)?;
        published(second_at,h)?;
        let (second,m) = mp3_frame(h)?;
        return (first==second && second_at.checked_add(m as u32)?<=total).then_some(offset);
    }
    if offset != 0 || !window.starts_with(b"fLaC") { return None; }
    published(10,&mut window[10..])?;
    if probe(&window,total.into())?.codec != Codec::Flac { return None; }
    let mut last = window[4] & 128 != 0;
    let mut pos = 42u32;
    // Bound the number of positional reads even for zero-length blocks.
    for _ in 0..64 {
        if last { break; }
        let mut h = [0;4];
        published(pos,&mut h)?;
        if !(1..=6).contains(&(h[0] & 127)) { return None; }
        last = h[0] & 128 != 0;
        pos = pos.checked_add(4 + u32::from_be_bytes([0,h[1],h[2],h[3]]))?;
    }
    let mut f = [0;6];
    if !last { return None; }
    published(pos,&mut f)?;
    if f[0] != 255 || f[1] & 254 != 248 || f[2] >> 4 == 0 || f[2] & 15 == 15 ||
        f[3] >> 4 > 10 || f[3] & 1 != 0 || (f[3] >> 1) & 7 == 3 { return None; }
    Some(pos)
}

/// Zero means ready, MAX means rejected, otherwise the next prefix length.
/// # Safety
/// Same pinned read-only callback contract as zx_sony_stream_audio_start.
#[no_mangle]
pub unsafe extern "C" fn zx_sony_stream_header_need(
    codec: u32, total: u32, prefix: u32, feed: *const core::ffi::c_void,
    read: Option<unsafe extern "C" fn(*const core::ffi::c_void,u32,*mut u8,usize)->i32>,
) -> u32 {
    let Some(read) = read else { return u32::MAX; };
    if feed.is_null() { return u32::MAX; }
    let format = match codec { 1 => Codec::Mp3, 2 => Codec::Flac, _ => return u32::MAX };
    let mut need = u32::MAX;
    if inspect_audio(format,total,prefix,&mut need,|at,buf| unsafe {
        read(feed,at,buf.as_mut_ptr(),buf.len()) == 1
    }).is_some() { 0 } else { need }
}

/// # Safety
/// The callback must fill exactly n bytes before returning 1, or return 0.
/// The caller owns the pinned feed. Neither side retains borrowed pointers.
#[no_mangle]
pub unsafe extern "C" fn zx_sony_stream_audio_start(
    codec: u32, total: u32, prefix: u32, feed: *const core::ffi::c_void,
    read: Option<unsafe extern "C" fn(*const core::ffi::c_void,u32,*mut u8,usize)->i32>,
) -> u32 {
    let Some(read) = read else { return u32::MAX; };
    if feed.is_null() { return u32::MAX; }
    let format = match codec { 1 => Codec::Mp3, 2 => Codec::Flac, _ => return u32::MAX };
    first_audio(format,total,prefix,|at,buf| unsafe {
        read(feed,at,buf.as_mut_ptr(),buf.len()) == 1
    }).unwrap_or(u32::MAX)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn streaminfo(samples: u64) -> [u8; 42] {
        let mut h = [0; 42];
        h[..12].copy_from_slice(b"fLaC\x80\0\0\x22\x10\0\x10\0");
        let info = (96000 << 44) | (1 << 41) | (23 << 36) | samples;
        h[18..26].copy_from_slice(&info.to_be_bytes());
        h
    }

    #[test]
    fn catalog_clock_uses_published_sample_count() {
        let header = streaminfo(96_000 * 12 + 12_000);
        for listed in [0, 12000, 12125, 13000] {
            assert_eq!(unsafe { zx_sony_flac_duration(&header, 80_000, listed) }, 12125);
        }
        for listed in [11125, 13125, u32::MAX] {
            assert_eq!(unsafe { zx_sony_flac_duration(&header, 80_000, listed) }, 0);
        }
        for broken in [[0u8;42], streaminfo(0), streaminfo(96_000 * 86_401)] {
            assert_eq!(unsafe { zx_sony_flac_duration(&broken, 80_000, 0) }, 0);
        }
        assert_eq!(unsafe { zx_sony_flac_duration(&header, 42, 0) }, 0);
        assert_eq!(unsafe { zx_sony_flac_duration(core::ptr::null(), 80_000, 0) }, 0);
    }

    #[test]
    fn partial_header_only_waits_for_reachable_published_bytes() {
        let mut f = [0u8;128];
        f[..42].copy_from_slice(&streaminfo(96000));
        f[4]=0;
        f[42..46].copy_from_slice(&[6,0,0,24]);
        f[70..74].copy_from_slice(&[0x81,0,0,16]);
        f[90..96].copy_from_slice(&[255,249,0x90,0x18,0,0]);
        let mut need = 0;
        for (n,expected) in [(0,10),(10,42),(42,46),(46,74),(73,74),(74,96),(95,96)] {
            assert_eq!(inspect_audio(Codec::Flac,1000,n,&mut need,|at,dst|{
                assert!(at as usize+dst.len()<=n as usize);
                dst.copy_from_slice(&f[at as usize..][..dst.len()]);true
            }),None);
            assert_eq!(need,expected);
        }
        for (total,broken) in [(92,false),(1000,true)] {
            assert_eq!(inspect_audio(Codec::Flac,total,74,&mut need,|at,dst|{
                dst.copy_from_slice(&f[at as usize..][..dst.len()]);!broken
            }),None);
            assert_eq!(need,u32::MAX);
        }
        f[42]=127;
        assert_eq!(inspect_audio(Codec::Flac,1000,46,&mut need,|at,dst|{
            dst.copy_from_slice(&f[at as usize..][..dst.len()]);true
        }),None);
        assert_eq!(need,u32::MAX);
    }

    #[test]
    fn stream_skips_cover_and_rejects_truncated_or_false_flac_frames() {
        let mut file = [0;128];
        file[..42].copy_from_slice(&streaminfo(48000));
        file[4] = 0;
        file[42..50].copy_from_slice(&[6,0,0,24,255,248,0x90,0x18]);
        file[70..74].copy_from_slice(&[0x81,0,0,16]);
        file[90..96].copy_from_slice(&[255,249,0x90,0x18,0,0]);
        let locate = |data:&[u8], prefix:u32| first_audio(Codec::Flac,1000,prefix,|at,dst| {
            assert!(at as usize+dst.len() <= prefix as usize);
            dst.copy_from_slice(&data[at as usize..][..dst.len()]);true
        });
        for n in 0..96 { assert_eq!(locate(&file,n),None); }
        assert_eq!(locate(&file,96),Some(90));
        for (pos,bad) in [(42,0),(42,127),(43,255),(70,1),(91,250),(93,1)] {
            let mut bad_file = file;
            bad_file[pos] = bad;
            assert_eq!(locate(&bad_file,96),None);
        }
    }
    #[test]
    fn stream_mp3_uses_two_headers_and_never_reads_preallocated_tail() {
        let mut file = [0;520];
        file[..10].copy_from_slice(b"ID3\x04\0\x10\0\0\0\x40");
        file[84..88].copy_from_slice(&[0xff,0xfb,0x92,0]);
        file[502..506].copy_from_slice(&[0xff,0xfb,0x92,0]);
        for (prefix,want) in [(10,None),(505,None),(506,Some(84))] {
            assert_eq!(first_audio(Codec::Mp3,1000,prefix,|at,dst|{
                assert!(at as usize+dst.len() <= prefix as usize);
                dst.copy_from_slice(&file[at as usize..][..dst.len()]);true
            }),want);
        }
    }
    #[test]
    fn streaminfo_duration_uses_all_36_bits() {
        let h = streaminfo(96000 * 45000);
        assert_eq!(probe(&h, 50_000_000), Some(Format {
            sample_rate: 96000, channels: 2, bits: 24, codec: Codec::Flac,
            duration_ms: Some(45_000_000),
        }));
        for i in 0..42 { assert_eq!(probe(&h[..i], 1000), None); }
        assert_eq!(probe(&h, 42), None);
        assert_eq!(probe(&streaminfo(0), 1000), None);
        for (at, value) in [(4, 1), (7, 33), (8, 0), (10, 1), (15, 1)] {
            let mut broken = h;
            broken[at] = value;
            assert_eq!(probe(&broken, 1000), None);
        }
    }

    #[test]
    fn id3_footer_padding_and_vbr() {
        let mut h = [0; 442];
        h[..10].copy_from_slice(b"ID3\x04\0\x10\0\0\0\0");
        h[20..24].copy_from_slice(&[0xff, 0xfb, 0x92, 0]);
        h[438..].copy_from_slice(&[0xff, 0xfa, 0xa0, 0x40]);
        let total = 20 + 418 + 522;
        let expected = Some(Format { sample_rate: 44100, channels: 2, bits: 0,
            codec: Codec::Mp3, duration_ms: None });
        assert_eq!(probe(&h, total), expected);
        assert_eq!(probe(&h[20..], total - 20), expected);
        assert_eq!(probe(&h, total - 1), None);
        for i in 0..h.len() { assert_eq!(probe(&h[..i], total), None); }
        for (at, value) in [(438, 0), (439, 0xfd), (440, 0xa4), (440, 0xac),
                            (440, 0xf0), (440, 0), (441, 0xc0)] {
            let mut broken = h;
            broken[at] = value;
            assert_eq!(probe(&broken, total), None);
        }
    }

    #[test]
    fn seek_large_tag_without_buffering_it() {
        let mut id = *b"ID3\x03\0\0\x04\0\0\0";
        assert_eq!(audio_offset(&id, 10_000_000), Some(8_388_618));
        assert_eq!(audio_offset(&id, 8_388_618), None);
        id[7] = 128;
        assert_eq!(audio_offset(&id, 10_000_000), None);
        id[7] = 0;
        id[5] = 16; // footer bit not defined by ID3v2.3
        assert_eq!(audio_offset(&id, 10_000_000), None);
    }

    #[test]
    fn low_rate_mono_and_longest_frames() {
        for (version, n, hz) in [(0xe3, 1441, 8000), (0xf3, 721, 16000)] {
            let mut h = [0; 1536];
            let frame = [0xff, version, 0xea, 0xc0];
            h[..4].copy_from_slice(&frame);
            h[n..n+4].copy_from_slice(&frame);
            let f = probe(&h, 2 * n as u64).unwrap();
            assert_eq!((f.sample_rate, f.channels), (hz, 1));
        }
    }
}
