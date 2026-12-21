// SPDX-License-Identifier: MIT
//! rustc --edition=2021 --test -O tests/sony_range_offline.rs -o <tmp>/sony-range-tests
//! Run the binary directly. With FFMPEG pointing to a local ffmpeg executable,
//! pass --include-ignored to add the synthetic MP3 and FLAC comparison.
//! No network, external fixtures, user music or device access. The authority
//! and cancellation check belong to this mock caller, not to the pure parser.

#[path = "../tools/native-cloud/rust-lite/sony_range.rs"]
mod sony_range;
use sony_range::{zx_sony_http, zx_sony_range};
use std::io::Write;
use std::process::{Command, Stdio};

const BLOCK: u32 = 65_536;
const URL: &str = "/generation-a/source";
const REPLACEMENT: &str = "/generation-b/source";

struct Mock<'a> {
    path: &'static str,
    bytes: &'a [u8],
    prefix: u32,
    map: [u8; 1032],
}

struct Cursor {
    path: &'static str,
    pos: u32,
    stop: u32,
}

impl<'a> Mock<'a> {
    fn new(bytes: &'a [u8]) -> Self {
        let mut map = [0u8; 1032];
        map[..4].copy_from_slice(b"ZXR1");
        map[4..8].copy_from_slice(&(bytes.len() as u32).to_le_bytes());
        Self { path: URL, bytes, prefix: 0, map }
    }
    fn request(&self, path: &'static str, spec: &str) -> Result<Cursor, u32> {
        let req = format!("GET {path} HTTP/1.1\r\nHost: 127.0.0.1:9011\r\nRange: bytes={spec}\r\n\r\n");
        let mut out = [0; 3];
        let status = unsafe {
            zx_sony_http(req.as_ptr(), req.len(), self.path.as_ptr(), self.path.len(),
                         9011, self.bytes.len() as u32, out.as_mut_ptr())
        };
        if status != 206 { return Err(status); }
        assert_eq!(out[2], 0);
        Ok(Cursor { path, pos: out[0], stop: out[1] })
    }
    fn publish(&mut self, offset: u32) {
        assert_eq!(offset % BLOCK, 0);
        assert!(offset < self.bytes.len() as u32);
        let block = (offset / BLOCK) as usize;
        self.map[8 + block / 8] |= 1 << (block % 8);
    }
    // A production caller must also pin the underlying file across reads.
    fn plan(&self, cursor: &Cursor) -> Option<i32> {
        if cursor.path != self.path { return None; }
        Some(unsafe {
            zx_sony_range(self.map.as_ptr(), self.map.len(), self.bytes.len() as u32,
                          self.prefix, cursor.pos, cursor.stop)
        })
    }
    fn deliver(&mut self, cursor: &mut Cursor, sink: &mut impl Write) -> Vec<u32> {
        let mut demands = Vec::new();
        loop {
            match self.plan(cursor).expect("revoked generation") {
                0 => { assert_eq!(cursor.pos, cursor.stop); return demands; }
                -2 => {
                    // Emulate a delayed producer. Empty reads must never be EOF.
                    assert_eq!(self.plan(cursor), Some(-2));
                    let block = cursor.pos / BLOCK * BLOCK;
                    assert_ne!(demands.last(), Some(&block), "no progress after publication");
                    demands.push(block);
                    self.publish(block);
                }
                n @ 1..=16384 => {
                    let start = cursor.pos;
                    cursor.pos += n as u32;
                    assert!(cursor.pos <= cursor.stop);
                    sink.write_all(&self.bytes[start as usize..cursor.pos as usize]).unwrap();
                }
                other => panic!("invalid plan {other}"),
            }
        }
    }
}

fn score() -> Vec<u8> {
    (0..4*BLOCK+97).map(|i| (i.wrapping_mul(31) ^ (i >> 13)) as u8).collect()
}

#[test]
fn progressive_prefix_then_sparse_blocks() {
    let bytes = score();
    let mut m = Mock::new(&bytes);
    let mut c = m.request(URL, "0-").unwrap();
    assert_eq!(m.plan(&c), Some(-2));
    m.prefix = 7321;
    assert_eq!(m.plan(&c), Some(7321));
    let mut played = Vec::new();
    assert_eq!(m.deliver(&mut c, &mut played), [0, BLOCK, 2*BLOCK, 3*BLOCK, 4*BLOCK]);
    assert_eq!(played, bytes);
}

#[test]
fn second_reader_seeks_to_tail_then_back_without_moving_first() {
    let bytes = score();
    let mut m = Mock::new(&bytes);
    m.publish(0);
    let mut first = m.request(URL, "65530-131075").unwrap();
    assert_eq!(m.plan(&first), Some(6));
    let mut tail = m.request(URL, "-73").unwrap();
    let mut played = Vec::new();
    assert_eq!(m.deliver(&mut tail, &mut played), [4*BLOCK]);
    assert_eq!(played, &bytes[bytes.len()-73..]);
    assert_eq!(m.plan(&first), Some(6));
    played.clear();
    assert_eq!(m.deliver(&mut first, &mut played), [BLOCK, 2*BLOCK]);
    assert_eq!(played, &bytes[65530..131076]);
    played.clear();
    let mut back = m.request(URL, "234-812").unwrap();
    assert!(m.deliver(&mut back, &mut played).is_empty());
    assert_eq!(played, &bytes[234..813]);
}

#[test]
fn revoke_waiting_cursor_and_refuse_old_url_after_switch() {
    let bytes = score();
    let mut m = Mock::new(&bytes);
    let stale = m.request(URL, "65536-").unwrap();
    assert_eq!(m.plan(&stale), Some(-2));
    m.path = REPLACEMENT;
    m.publish(BLOCK);
    assert_eq!(m.plan(&stale), None);
    assert!(matches!(m.request(URL, "65536-"), Err(404)));
    let live = m.request(REPLACEMENT, "65536-").unwrap();
    assert_eq!(m.plan(&live), Some(16384));
}

fn ffmpeg() -> Command {
    let mut cmd = Command::new(std::env::var_os("FFMPEG").expect("set FFMPEG to the local executable"));
    cmd.args(["-nostdin", "-hide_banner", "-loglevel", "error"]);
    cmd
}

fn pcm_hash(format: &str, supply: impl FnOnce(&mut std::process::ChildStdin)) -> Vec<u8> {
    let mut child = ffmpeg()
        .args(["-protocol_whitelist", "pipe", "-f", format, "-i", "pipe:0", "-map", "0:a:0",
               "-c:a", "pcm_s16le", "-f", "hash", "-hash", "sha256", "pipe:1"])
        .stdin(Stdio::piped()).stdout(Stdio::piped()).spawn().unwrap();
    supply(&mut child.stdin.take().unwrap());
    let result = child.wait_with_output().unwrap();
    assert!(result.status.success());
    let hash = std::str::from_utf8(&result.stdout).unwrap().trim();
    assert_eq!(hash.len(), 71);
    assert!(hash.starts_with("SHA256="));
    assert_ne!(hash, "SHA256=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    result.stdout
}

#[test]
#[ignore = "set FFMPEG to a local ffmpeg with lavfi, libmp3lame and flac"]
fn ffmpeg_decodes_identical_pcm_from_progressive_windows() {
    for (format, encoder, rate) in [("mp3", "libmp3lame", "44100"), ("flac", "flac", "48000")] {
        let tone = format!("sine=frequency=831:sample_rate={rate}:duration=18");
        let output = ffmpeg().args(["-f", "lavfi", "-i", &tone, "-ac", "2", "-c:a", encoder,
                                   "-b:a", "128k", "-f", format, "pipe:1"]).output().unwrap();
        assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
        let bytes = output.stdout;
        assert!(bytes.len() > 2*BLOCK as usize);
        let direct = pcm_hash(format, |stdin| stdin.write_all(&bytes).unwrap());
        let staged = pcm_hash(format, |stdin| {
            let mut m = Mock::new(&bytes);
            let mut a = m.request(URL, "0-65545").unwrap();
            let mut b = m.request(URL, "65546-").unwrap();
            assert_eq!(m.deliver(&mut a, stdin), [0, BLOCK]);
            assert!(!m.deliver(&mut b, stdin).is_empty());
        });
        assert_eq!(direct, staged, "{format}");
    }
}
