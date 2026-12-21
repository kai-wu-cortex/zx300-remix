// SPDX-License-Identifier: MIT
//! Correlate read completions, the selected Sony track and SoundServiceFw.
//! No I/O, heap, playback actions or claims about the codec or effects.
//! Input is from trusted local observers, never a request from the UI.
//! The caller discards this session on release, seek, selection or output change.

use crate::sony_session::Track;
use crate::sony_window::zx_sony_window;

const LIMIT: u32 = 512 * 1024 * 1024;
const OBSERVE_MS: u64 = 180_000;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Wired { Stereo35, Balanced44 }

/// Issued only after the unique selection and release checks have passed.
/// file is a non-reused identity for this pinned stream. audio_start must
/// come from the parser (zero is valid for raw MP3), not the filename.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Approval {
    pub ticket: u64,
    pub issued_ms: u64,
    pub target: Track,
    pub output: Wired,
    pub file: u64,
    pub total: u32,
    pub audio_start: Option<u32>,
}

/// MediaStoreService shares the player process. Process identification
/// alone is deliberately insufficient: require the actual request thread
/// to be attributed independently, or report SharedProcess/Unknown.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Reader {
    PlayerService { pid: u32, tid: u32, incarnation: u64 },
    /// 2.02 may inherit the truncated name MediaStoreServi. The task
    /// identity can corroborate PCM output but cannot name the decoder.
    SharedTask { pid: u32, tid: u32, incarnation: u64 },
    SharedProcess,
    Scanner,
    Unknown,
}

#[derive(Clone, Copy)]
pub enum Publication<'a> {
    /// Snapshot at read completion. A missing map means ONLY a sequential
    /// producer. Never discard a bad map and substitute a prefix instead.
    Live { prefix: u32, map: Option<&'a [u8]> },
    // The reader has revalidated a read-only descriptor after finalization.
    // Never combine this with a live observation or label it as streaming.
    Pinned,
    Complete,
    OfflineRx2,
}

/// A successful, non-interrupted READ reply. Neither an OPEN, a range
/// request, a queued reply nor a read served from another handle qualifies.
#[derive(Clone, Copy)]
pub struct Read<'a> {
    pub generation: u64,
    pub file: u64,
    pub handle: u64,
    pub opened_ms: u64,
    pub delivered_ms: u64,
    pub thread_pid: u32,
    pub reader: Reader,
    pub offset: u64,
    pub len: u32,
    pub total: u32,
    pub publication: Publication<'a>,
}

/// Same capture as sony_output::zx_sony_pcm, with its successful, packed
/// return value. An open PCM, a sample rate or a previous call is not enough.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Pcm {
    pub at_ms: u64,
    /// ALSA trigger_time, in monotonic nanoseconds. Reject an already-open stream.
    pub trigger: u64,
    pub pointer: u64,
    pub tid: u32,
    pub group: u32,
    pub verified_format: u32,
}

#[derive(Clone, Copy)]
pub struct Snapshot<'a> {
    pub ticket: u64,
    pub track: Track,
    pub output: Wired,
    pub playing: bool,
    pub position_ms: u32,
    pub at_ms: u64,
    pub read: Read<'a>,
    pub pcm: Pcm,
}

/// Selection, thread attribution and media clock observed independently by
/// the coordinator. Never trust a filename, an OPEN or the worker alone.
#[derive(Clone, Copy)]
pub struct Transport {
    pub ticket: u64,
    pub track: Track,
    pub output: Wired,
    pub playing: bool,
    pub repeat: bool,
    pub position_ms: u32,
    pub reader: Reader,
    pub file: u64,
}

fn worker_point<'a>(line: &[u8], obs: Transport, total: u32, map: &'a mut [u8;1032]) -> Option<Snapshot<'a>> {
    // One private pipe per approved stream. Keep publication bytes from
    // the successful READ response, not a later and possibly complete map.
    if line.len() >= 2560 { return None; }
    let raw = core::str::from_utf8(line).ok()?.strip_suffix('\n')?.strip_prefix("sample ")?;
    let mut tokens = raw.split(' ');
    let mut number = || -> Option<u64> {
        let t = tokens.next()?;
        if t.len()>20 || t.is_empty() || !t.as_bytes().iter().all(u8::is_ascii_digit) { return None; }
        t.parse().ok()
    };
    let at_ms = number()?;
    let handle = number()?;
    let opened_ms = number()?;
    let delivered_ms = number()?;
    let thread_pid = number()?.try_into().ok()?;
    let offset = number()?;
    let len = number()?.try_into().ok()?;
    let prefix = number()?.try_into().ok()?;
    let state=number()?;
    let pcm = Pcm {
        at_ms, trigger: number()?, pointer: number()?, tid: number()?.try_into().ok()?,
        group: number()?.try_into().ok()?, verified_format: number()?.try_into().ok()?,
    };
    let bitmap = tokens.next()?.as_bytes();
    if tokens.next().is_some() { return None; }
    let publication=if state==2&&prefix==total&&bitmap==b"-" {
        Publication::Pinned
    } else {
        if state!=0||bitmap.len()!=map.len()*2 {return None;}
        fn hex(n:u8)->Option<u8>{
            match n { b'0'..=b'9'=>Some(n-b'0'), b'a'..=b'f'=>Some(n-b'a'+10), _=>None }
        }
        for (slot,pair) in map.iter_mut().zip(bitmap.chunks_exact(2)) {
            *slot=(hex(pair[0])?<<4)|hex(pair[1])?;
        }
        Publication::Live { prefix, map:Some(map) }
    };
    Some(Snapshot {
        ticket:obs.ticket, track:obs.track, output:obs.output, playing:obs.playing,
        position_ms:obs.position_ms, at_ms, pcm,
        read: Read { generation:obs.track.generation, file:obs.file, handle, opened_ms,
            delivered_ms, thread_pid, reader:obs.reader, offset, len, total,
            publication },
    })
}

/// Evidence for this pair of observations only. Never cache as playback
/// state. A later call returning None supersedes it.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Evidence {
    pub pinned: bool,
    pub generation: u64,
    pub ticket: u64,
    pub entry: u32,
    pub handle: u64,
    pub at_ms: u64,
    pub position_ms: u32,
    pub rate: u32,
    pub bits: u32,
}

#[derive(Clone, Copy)]
struct Point {
    pinned: bool,
    at_ms: u64,
    position_ms: u32,
    handle: u64,
    opened_ms: u64,
    delivered_ms: u64,
    offset: u64,
    end: u64,
    reader: Reader,
    pcm: Pcm,
}

pub struct Session {
    approval: Approval,
    armed_ms: u64,
    last_ms: u64,
    previous: Option<Point>,
    cancelled: bool,
}

impl Read<'_> {
    fn verified_end(&self, a: &Approval, armed: u64, at: u64, previous: Option<Point>) -> Option<u64> {
        let (pid, tid, incarnation) = match self.reader {
            Reader::PlayerService { pid, tid, incarnation } |
            Reader::SharedTask { pid, tid, incarnation } => (pid, tid, incarnation),
            _ => return None,
        };
        let end = self.offset.checked_add(u64::from(self.len))?;
        if self.generation != a.target.generation || self.file != a.file || self.total != a.total
            || self.handle == 0 || self.opened_ms < armed || self.delivered_ms < self.opened_ms
            || at.checked_sub(self.delivered_ms)? > 1000 || tid != self.thread_pid
            || pid < 2 || tid < 2 || incarnation == 0
            || self.len == 0 || self.offset < u64::from(a.audio_start?)
            || end > u64::from(self.total)
        { return None; }
        if matches!(self.publication,Publication::Pinned) {
            return (self.len<=65536).then_some(end);
        }
        let Publication::Live { prefix, map } = self.publication else {return None;};
        if end==u64::from(self.total)||prefix>=self.total {return None;}

        let (ptr, size) = map.map_or((core::ptr::null(), 0), |m| (m.as_ptr(), m.len()));
        let published = |offset, len| {
            let mut missing = 0;
            // SAFETY: map is borrowed for this call, missing is a distinct u32.
            let planned = unsafe {
                zx_sony_window(ptr, size, self.total, prefix, offset, len, &mut missing)
            };
            planned > 0 && planned as u32 == len
        };
        if !published(self.offset, self.len) { return None; }
        // The same immutable source must still cover the earlier read.
        // A replaced map could otherwise stitch two different tracks together.
        if let Some(old) = previous {
            if !published(old.offset, (old.end - old.offset) as u32) { return None; }
        }
        if let Some(m) = map {
            // A valid ZXR1 bitmap may already cover every byte even when
            // the producer's contiguous prefix has not caught up.
            const BLOCK: u32 = 65_536;
            if m.len() != 1032 || (prefix / BLOCK..self.total.div_ceil(BLOCK)).all(|i|
                m[8 + i as usize / 8] & (1 << (i % 8)) != 0)
            { return None; }
        }
        Some(end)
    }
}

impl Session {
    pub(super) fn matches_approval(&self, expected: &Approval) -> bool {
        !self.cancelled && self.approval == *expected
    }

    pub fn arm(approval: Approval, now_ms: u64) -> Option<Self> {
        let t = approval.target;
        if approval.ticket == 0 || now_ms.checked_sub(approval.issued_ms)? >= 5000
            || t.generation == 0 || t.entry == 0 || t.track == 0 || t.track > t.tracks
            || t.duration_ms == 0 || approval.file == 0 || approval.total > LIMIT
            || approval.audio_start? >= approval.total
        { return None; }
        Some(Self { approval, armed_ms: now_ms, last_ms: now_ms, previous: None, cancelled: false })
    }

    pub fn cancel(&mut self) {
        self.cancelled = true;
        self.previous = None;
    }

    /// For the single current worker only. A packet from an older channel,
    /// a broken clock or an invalid packet cannot extend the previous proof.
    pub fn observe_worker(&mut self, now_ms:u64, row:&[u8], obs:Transport) -> Option<Evidence> {
        self.measure_worker(now_ms,row,obs).filter(|_| matches!(obs.reader,Reader::PlayerService{..}))
    }

    // Used only by the worker's distinct output-only event. Never return
    // these measurements from the playback proof API above.
    pub(super) fn shared_output(&mut self, now_ms:u64, row:&[u8], obs:Transport) -> Option<Evidence> {
        if !matches!(obs.reader,Reader::SharedTask{..}) { self.previous=None;return None; }
        self.measure_worker(now_ms,row,obs)
    }

    fn measure_worker(&mut self, now_ms:u64, row:&[u8], obs:Transport) -> Option<Evidence> {
        if obs.file!=self.approval.file || obs.ticket!=self.approval.ticket ||
            obs.track!=self.approval.target || obs.output!=self.approval.output {
            self.cancel();
            return None;
        }
        let mut map=[0u8;1032];
        let point=worker_point(row,obs,self.approval.total,&mut map);
        self.measure(now_ms,point,obs.repeat)
    }

    /// Sample clock and PCM together. Unknown or incomplete readings break
    /// continuity. A changed selection, expired window or reversed clock
    /// invalidates this grant permanently, even if the same song returns.
    pub fn observe(&mut self, now_ms: u64, sample: Option<Snapshot<'_>>) -> Option<Evidence> {
        self.measure(now_ms,sample,false).filter(|_| matches!(sample.map(|p|p.read.reader),Some(Reader::PlayerService{..})))
    }

    fn measure(&mut self, now_ms: u64, sample: Option<Snapshot<'_>>, repeat: bool) -> Option<Evidence> {
        let previous = self.previous.take();
        let limit=OBSERVE_MS.max(u64::from(self.approval.target.duration_ms)+90_000);
        if self.cancelled || now_ms < self.last_ms || now_ms - self.armed_ms > limit {
            self.cancel();
            return None;
        }
        self.last_ms = now_ms;
        let s = sample?;
        let a = self.approval;
        if s.ticket != a.ticket || s.track != a.target || s.output != a.output {
            self.cancel();
            return None;
        }
        let pcm = s.pcm;
        let rate = pcm.verified_format >> 8;
        let bits = pcm.verified_format & 255;
        if s.playing==repeat || s.position_ms >= s.track.duration_ms
            || s.at_ms < self.armed_ms || now_ms.checked_sub(s.at_ms)? > 200
            || pcm.at_ms != s.at_ms || pcm.trigger == 0 || pcm.group < 2 || pcm.tid < 2
            || !(self.armed_ms..=s.at_ms).contains(&(pcm.trigger / 1_000_000))
            || !matches!(rate, 32000|44100|48000|88200|96000|176400|192000)
            || !matches!(bits, 16|24|32)
        { return None; }
        let end = s.read.verified_end(&a, self.armed_ms, s.at_ms, previous)?;
        let point = Point {
            pinned:matches!(s.read.publication,Publication::Pinned),
            at_ms: s.at_ms, position_ms: s.position_ms, handle: s.read.handle,
            opened_ms: s.read.opened_ms, delivered_ms: s.read.delivered_ms,
            offset: s.read.offset, end,
            reader: s.read.reader, pcm,
        };
        if !repeat { self.previous = Some(point); }
        let old = previous?;
        let elapsed = point.at_ms.checked_sub(old.at_ms)?;
        let clock = u64::from(point.position_ms.checked_sub(old.position_ms)?);
        let frames = pcm.pointer.checked_sub(old.pcm.pointer)?;
        if point.pinned!=old.pinned || !(200..=2200).contains(&elapsed)
            || frames < u64::from(rate) * elapsed / 2000
            || frames > u64::from(rate) * (elapsed + 500) / 1000
            || pcm != (Pcm { at_ms: point.at_ms, pointer: pcm.pointer, ..old.pcm })
            || point.handle != old.handle || point.opened_ms != old.opened_ms
            || point.reader != old.reader || point.delivered_ms <= old.at_ms
            || point.offset <= old.offset || point.end <= old.end
        { return None; }
        // A 500 ms poll can land between two whole-second updates.
        // Preserve only the original point. Never refresh its timestamp,
        // and never mint evidence from the duplicate itself.
        if repeat {
            if elapsed<=700 && clock==0 && old.position_ms%1000==0 {
                self.previous=Some(old);
            }
            return None;
        }
        if clock==0 || clock.abs_diff(elapsed) > (elapsed / 3).max(100) { return None; }
        Some(Evidence {
            pinned:point.pinned,
            generation: a.target.generation, ticket: a.ticket, entry: a.target.entry,
            handle: point.handle, at_ms: point.at_ms, position_ms: point.position_ms, rate, bits,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const BLOCK: u32 = 65_536;
    const TOTAL: u32 = BLOCK * 4 + 5;
    const TARGET: Track = Track {
        generation: 5, entry: 6, track: 2, tracks: 7, duration_ms: 65_000,
    };
    const GRANT: Approval = Approval {
        ticket: 42, issued_ms: 900, target: TARGET, output: Wired::Stereo35,
        file: 82, total: TOTAL, audio_start: Some(8192),
    };

    fn fixture() -> Session { Session::arm(GRANT, 1000).unwrap() }

    #[test]
    fn reader_requires_one_valid_mount_and_confirmed_clean_exit() {
        use crate::sony_session::Codec;
        use crate::sony_worker::{Event, Worker};
        let start=||Worker::new(GRANT,Codec::Mp3,1000).unwrap();
        let ready=format!("ready /tmp/zx-sony-stream-aB93u1/track.mp3 {TOTAL}\n");
        for wrong in [ready.replace(".mp3",".flac"), ready.replace("aB93u1","../bad"),
                      ready.replace(&TOTAL.to_string(),"1"),ready.repeat(2),ready.trim_end().to_string()] {
            let mut w=start();
            assert_eq!(w.line(1000,wrong.as_bytes(),None),Event::Invalid);
            assert_eq!(w.line(1050,ready.as_bytes(),None),Event::Invalid);
            assert!(!w.finished(Some(0)));
        }
        let mut late=start();
        assert_eq!(late.line(GRANT.issued_ms+5000,ready.as_bytes(),None),Event::Invalid);
        for control in [b"draining 1 0\n".as_slice(),b"draining 0 1\n",b"draining 0 0\n",
                        b"draining 17 0\n",b"draining 0 9\n"] {
            let mut w=start();
            assert!(matches!(w.line(1050,ready.as_bytes(),None),Event::Ready(_)));
            assert_eq!(w.request_drain(),Some(b'D'));
            w.line(1100,control,None);
            let ack=w.line(1101,b"drained\n",None);
            if control==b"draining 0 0\n" {
                assert_eq!(ack,Event::AwaitExit);
                assert!(!w.finished(Some(17)));
            } else {
                assert_eq!(ack,Event::Invalid);
                assert!(!w.finished(Some(0)));
            }
        }
    }

    #[test]
    fn live_worker_pipe_requires_original_map_and_an_independent_clock() {
        let pair=|t:u64| {
            let s=sample(t);
            let obs=Transport{track:s.track,file:s.read.file,ticket:s.ticket,position_ms:s.position_ms,
                output:s.output,playing:s.playing,repeat:false,reader:s.read.reader};
            let mut map=[0u8;1032];
            map[..4].copy_from_slice(b"ZXR1");
            map[4..8].copy_from_slice(&TOTAL.to_le_bytes());
            map[8]=3;
            let encoded:String=map.iter().map(|b|format!("{b:02x}")).collect();
            let row=format!("sample {t} 350 1100 {} 288 {} 8192 131072 0 1320000000 {} 794 517 {} {encoded}\n",
                t-50,s.read.offset,s.pcm.pointer,s.pcm.verified_format);
            (row,obs)
        };
        let (first,a)=pair(2000);
        let (second,b)=pair(2500);
        {
            use crate::sony_session::Codec;
            use crate::sony_worker::{Event, Worker};
            let mut w=Worker::new(GRANT,Codec::Flac,1000).unwrap();
            assert_eq!(w.request_drain(),None);
            let path="/tmp/zx-sony-stream-R83dF9/track.flac";
            let ready=format!("ready {path} {TOTAL}\n");
            assert_eq!(w.line(1050,ready.as_bytes(),None),Event::Ready(path));
            assert_eq!(w.line(2000,first.as_bytes(),Some(a)),Event::Sample(None));
            let Event::Sample(Some(proof))=w.line(2500,second.as_bytes(),Some(b)) else {panic!()};
            assert_eq!(proof.rate,48000);
            assert_eq!(w.request_drain(),Some(b'D'));
            assert_eq!(w.request_drain(),None);
            assert_eq!(w.line(2600,b"draining 1 0\n",None),Event::Draining{handles:1,pending:0});
            assert_eq!(w.line(2700,second.as_bytes(),Some(b)),Event::Sample(None));
            assert_eq!(w.line(2800,b"draining 0 0\n",None),Event::Draining{handles:0,pending:0});
            assert_eq!(w.line(2800,b"drained\n",None),Event::AwaitExit);
            assert!(w.finished(Some(0)));
        }
        let mut session=fixture();
        assert_eq!(session.observe_worker(2000,first.as_bytes(),a),None);
        assert_eq!(session.observe_worker(2500,second.as_bytes(),b).unwrap().rate,48000);
        for bad in [second.replace(" 0 1320000000"," 1 1320000000"),second.replace("5a585231","ffffffff"),
                    second.replace(" 288 "," 289 "),second.trim_end().to_owned(),second.repeat(2)] {
            let mut session=fixture();
            session.observe_worker(2000,first.as_bytes(),a);
            assert_eq!(session.observe_worker(2500,bad.as_bytes(),b),None);
        }
        let mut session=fixture();
        session.observe_worker(2000,first.as_bytes(),a);
        assert_eq!(session.observe_worker(2500,second.as_bytes(),Transport{reader:Reader::SharedProcess,..b}),None);
    }

    fn sample<'a>(t: u64) -> Snapshot<'a> {
        Snapshot {
            ticket: 42, track: TARGET, output: Wired::Stereo35,
            playing: true, position_ms: (t - 1500) as u32, at_ms: t,
            read: Read {
                generation: 5, file: 82, handle: 350, opened_ms: 1100,
                delivered_ms: t - 50, thread_pid: 288,
                reader: Reader::PlayerService { pid: 284, tid: 288, incarnation: 231 },
                offset: (t - 1000) * 32, len: 8192, total: TOTAL,
                publication: Publication::Live { prefix: BLOCK * 2, map: None },
            },
            pcm: Pcm {
                at_ms: t, trigger: 1_320_000_000, pointer: (t - 1320) * 48,
                tid: 794, group: 517, verified_format: (48000 << 8) | 16,
            },
        }
    }

    #[test]
    fn repeat_must_match_the_original_read_and_output() {
        for variant in 0..9 {
            let mut session=fixture();
            assert_eq!(session.observe(2500,Some(sample(2500))),None);
            let mut held=sample(3000);
            held.playing=false;
            held.position_ms=1000;
            match variant {
                0 => (),
                1 => held.pcm.trigger+=100,
                2 => held.pcm.pointer=sample(2500).pcm.pointer,
                3 => held.read.handle+=1,
                4 => held.read.reader=Reader::SharedProcess,
                5 => held.position_ms=1100,
                6 => held.read.offset=0,
                7 => held.playing=true,
                _ => held.read.thread_pid+=1,
            }
            assert_eq!(session.measure(3000,Some(held),true),None);
            assert_eq!(session.observe(3500,Some(sample(3500))).is_some(),variant==0);
        }
    }

    #[test]
    fn shared_task_cannot_be_playback_proof() {
        let mut s=fixture();
        for t in [2000,2500,3000] {
            let mut point=sample(t);
            point.read.reader=Reader::SharedTask {pid:284,tid:288,incarnation:231};
            assert_eq!(s.observe(t,Some(point)),None);
        }
        assert_eq!(s.observe(3500,Some(sample(3500))),None);
        assert!(s.observe(4000,Some(sample(4000))).is_some());
    }

    #[test]
    fn file_read_proof_cannot_reuse_stream_history() {
        let pinned = |t| {
            let mut s=sample(t);
            s.read.publication=Publication::Pinned;
            s
        };
        let mut s=fixture();
        assert_eq!(s.observe(2000,Some(sample(2000))),None);
        assert_eq!(s.observe(2500,Some(pinned(2500))),None);
        assert!(s.observe(3000,Some(pinned(3000))).unwrap().pinned);
        for index in 0..4 {
            let mut session=fixture();
            session.observe(2000,Some(pinned(2000)));
            let mut bad=pinned(2500);
            match index {
                0=>bad.read.reader=Reader::SharedProcess,
                1=>bad.read.offset=u64::from(TOTAL),
                2=>bad.read.len=65537,
                _=>bad.read.file+=1,
            }
            assert_eq!(session.observe(2500,Some(bad)),None);
        }
    }

    #[test]
    fn long_track_observations_remain_bounded_by_duration() {
        let mut approval=GRANT;
        approval.target.duration_ms=240000;
        let mut s=Session::arm(approval,1000).unwrap();
        let point=|t| {
            let mut a=sample(t);
            a.track=approval.target;
            a.read.offset=(t-180000)*32;
            a
        };
        assert_eq!(s.observe(182000,Some(point(182000))),None);
        assert!(s.observe(182500,Some(point(182500))).is_some());
        assert_eq!(s.observe(331001,None),None);
        assert!(s.cancelled);
    }

    fn pair(later: Snapshot<'_>) -> Option<Evidence> {
        let mut s = fixture();
        assert_eq!(s.observe(2000, Some(sample(2000))), None);
        s.observe(3000, Some(later))
    }

    #[test]
    fn requires_active_approved_selection_and_known_audio_offset() {
        macro_rules! reject {
            ($($field:ident).+ = $v:expr) => {{
                let mut a = GRANT;
                a.$($field).+ = $v;
                assert!(Session::arm(a, 1000).is_none());
            }};
        }
        reject!(ticket = 0);
        reject!(issued_ms = 1001);
        reject!(target.generation = 0);
        reject!(target.entry = 0);
        reject!(target.track = 0);
        reject!(target.tracks = 1);
        reject!(target.duration_ms = 0);
        reject!(file = 0);
        reject!(total = 0);
        reject!(total = u32::MAX);
        reject!(audio_start = None);
        reject!(audio_start = Some(TOTAL));
        assert!(Session::arm(GRANT, 5900).is_none());
    }

    #[test]
    fn only_joint_progress_is_evidence_on_either_wired_output() {
        for output in [Wired::Stereo35, Wired::Balanced44] {
            let mut session = Session::arm(Approval { output, ..GRANT }, 1000).unwrap();
            let event = |t| Snapshot { output, ..sample(t) };
            assert_eq!(session.observe(2000, Some(event(2000))), None);
            assert_eq!(session.observe(3000, Some(event(3000))), Some(Evidence {
                generation: 5, ticket: 42, entry: 6, handle: 350, at_ms: 3000,
                position_ms: 1500, rate: 48000, bits: 16, pinned:false,
            }));
            assert_eq!(session.observe(3100, None), None);
            assert_eq!(session.observe(3300, Some(event(3300))), None);
            session.cancel();
            assert_eq!(session.observe(3900, Some(event(3900))), None);
        }
    }

    #[test]
    fn track_or_ticket_change_revokes_even_if_the_same_song_returns() {
        for i in 0..7 {
            let mut s = fixture();
            let mut event = sample(2000);
            match i {
                0 => event.track.generation += 1,
                1 => event.ticket += 1,
                2 => event.track.entry += 1,
                3 => event.track.track += 1,
                4 => event.track.tracks += 1,
                5 => event.track.duration_ms += 1,
                _ => event.output = Wired::Balanced44,
            }
            assert_eq!(s.observe(2000, Some(event)), None);
            assert_eq!(s.observe(2001, Some(sample(2001))), None);
            assert_eq!(s.observe(3000, Some(sample(3000))), None);
        }
    }

    #[test]
    fn sparse_range_must_be_fully_published_but_song_must_not_be_complete() {
        // Cross the block boundary. The first bit is the beginning of
        // the track, the second bit covers the end of this exact READ.
        for bits in [0, 1, 2, 3, 15, 31, 255] {
            let mut map = [0; 1032];
            map[..4].copy_from_slice(b"ZXR1");
            map[4..8].copy_from_slice(&TOTAL.to_le_bytes());
            map[8] = bits;
            let mut point = sample(3000);
            point.read.publication = Publication::Live { prefix: 0, map: Some(&map) };
            assert_eq!(pair(point).is_some(), matches!(bits, 3|15));
            point.read.publication = Publication::Live { prefix: BLOCK, map: Some(&map) };
            assert_eq!(pair(point).is_some(), matches!(bits, 2|3|15));
        }
        for map in [&[0u8; 1031][..], &[0u8; 1032][..]] {
            let mut point = sample(3000);
            point.read.publication = Publication::Live { prefix: BLOCK * 3, map: Some(map) };
            assert_eq!(pair(point), None);
        }
    }

    #[test]
    fn independent_replies_cannot_reuse_a_cursor_or_retract_published_blocks() {
        let mut point = sample(3000);
        point.read.offset = sample(2000).read.offset;
        point.read.len *= 2;
        assert!(pair(point).is_none());
        for bits in [2, 3] {
            let mut map = [0; 1032];
            map[..4].copy_from_slice(b"ZXR1");
            map[4..8].copy_from_slice(&TOTAL.to_le_bytes());
            map[8] = bits;
            let mut event = sample(3000);
            event.read.offset = u64::from(BLOCK);
            event.read.publication = Publication::Live { prefix: 0, map: Some(&map) };
            assert_eq!(pair(event).is_some(), bits == 3);
        }
    }

    #[test]
    fn reject_offline_files_header_scans_prefetch_or_reused_handles() {
        macro_rules! reject {
            ($field:ident = $v:expr) => {{
                let mut point = sample(3000);
                point.read.$field = $v;
                assert_eq!(pair(point), None);
            }};
        }
        reject!(publication = Publication::Complete);
        reject!(publication = Publication::OfflineRx2);
        reject!(publication = Publication::Live { prefix: TOTAL, map: None });
        reject!(publication = Publication::Live { prefix: BLOCK, map: None });
        reject!(reader = Reader::Scanner);
        reject!(reader = Reader::SharedProcess);
        reject!(reader = Reader::Unknown);
        reject!(reader = Reader::PlayerService { pid: 284, tid: 288, incarnation: 232 });
        reject!(thread_pid = 284);
        reject!(offset = 0);
        reject!(offset = 8191);
        reject!(offset = u64::MAX);
        reject!(offset = sample(2000).read.offset);
        reject!(len = 0);
        reject!(len = 131073);
        reject!(total = TOTAL - 1);
        reject!(generation = 4);
        reject!(file = 83);
        reject!(handle = 0);
        reject!(handle = 351);
        reject!(opened_ms = 950);
        reject!(opened_ms = 1200);
        reject!(delivered_ms = 1999);
        reject!(delivered_ms = 2000);
        reject!(delivered_ms = 3001);
        // Two increasing reads entirely inside the file header.
        let mut s = fixture();
        for t in [2000, 3000, 4000] {
            let mut point = sample(t);
            point.read.offset = t;
            point.read.len = 500;
            assert_eq!(s.observe(t, Some(point)), None);
        }
    }

    #[test]
    fn reject_pcm_only_seeks_old_clock_reopen_or_implausible_advances() {
        macro_rules! reject {
            ($($field:ident).+ = $v:expr) => {{
                let mut point = sample(3000);
                point.$($field).+ = $v;
                assert_eq!(pair(point), None);
            }};
        }
        reject!(playing = false);
        reject!(position_ms = 500);
        reject!(position_ms = 400);
        reject!(position_ms = 501);
        reject!(position_ms = 4000);
        reject!(at_ms = 2799);
        reject!(at_ms = 3001);
        reject!(pcm.at_ms = 2999);
        reject!(pcm.trigger = 0);
        reject!(pcm.trigger = 1_720_000_000);
        reject!(pcm.tid = 795);
        reject!(pcm.group = 518);
        reject!(pcm.verified_format = 0);
        reject!(pcm.verified_format = (48000 << 8) | 32);
        reject!(pcm.pointer = sample(2000).pcm.pointer);
        reject!(pcm.pointer = sample(2000).pcm.pointer + 1);
        reject!(pcm.pointer = u64::MAX);
        for mode in 0..4 {
            let mut s = fixture();
            for t in [2000, 3000] {
                let mut event = sample(t);
                match mode {
                    0 => event.pcm.trigger = 999_999_999,
                    1 => event.pcm.trigger = 4_000_000_000,
                    2 => event.pcm.verified_format = (48000 << 8) | 8,
                    _ => event.pcm.verified_format = (8000 << 8) | 16,
                }
                assert_eq!(s.observe(t, Some(event)), None);
            }
        }
    }

    #[test]
    fn stale_or_missing_samples_cannot_be_joined_over_a_gap() {
        for when in [1900, 181_001] {
            let mut s = fixture();
            assert_eq!(s.observe(2000, Some(sample(2000))), None);
            assert_eq!(s.observe(when, None), None);
            assert_eq!(s.observe(3000, Some(sample(3000))), None);
            assert_eq!(s.observe(3900, Some(sample(3900))), None);
        }
        let mut s = fixture();
        assert_eq!(s.observe(2000, Some(sample(2000))), None);
        assert_eq!(s.observe(2500, None), None);
        assert_eq!(s.observe(3000, Some(sample(3000))), None);
        assert_eq!(s.observe(3900, Some(sample(3900))).unwrap().entry, 6);
    }
}
