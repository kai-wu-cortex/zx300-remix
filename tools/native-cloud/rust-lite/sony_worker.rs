// SPDX-License-Identifier: MIT
//! Parent side of the private sony-stream-reader pipes. No heap, no I/O.
//! One instance per child. Keep the producer pinned through waitpid.
use crate::sony_online::{Approval, Evidence, Session, Transport, Wired};
use crate::sony_session::Codec;

#[derive(Debug, PartialEq, Eq)]
pub enum Event<'a> {
    /// A candidate file in this worker's private mount, never a playback claim.
    Ready(&'a str),
    Candidate(&'a str),
    Armed,
    Sample(Option<Evidence>),
    SharedOutput(Evidence),
    Draining { handles: u8, pending: u8 },
    AwaitExit,
    Invalid,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Phase { Starting, Candidate, Rejected, Arming, Armed, Live, Draining(bool), Acknowledged, Failed }

// A live download has an identity before Sony assigns a queue entry.
// Never invent an entry to make Session::arm accept a virtual file.
#[derive(Clone, Copy, PartialEq, Eq)]
struct Source {
    ticket: u64, generation: u64, file: u64, issued_ms: u64,
    total: u32, audio_start: u32, output: Wired, codec: Codec,
}

impl Source {
    fn from_grant(g: Approval, codec: Codec) -> Option<Self> {
        Some(Self {ticket:g.ticket,generation:g.target.generation,file:g.file,issued_ms:g.issued_ms,
                   total:g.total,audio_start:g.audio_start?,output:g.output,codec})
    }
    fn format(self) -> u32 {
        // PlayerServiceClientUtil format table, not OneTrack or the worker enum.
        match self.codec { Codec::Mp3 => 2, Codec::Flac => 9 }
    }
}

pub struct Worker {
    session: Option<Session>,
    source: Source,
    path: [u8;48],
    catalog: bool,
    ack_pending: bool,
    phase: Phase,
    last: u64,
}

fn decimal(s: &str) -> Option<u32> {
    if s.len() > 10 || (s.len() > 1 && s.starts_with('0'))
        || !s.as_bytes().iter().all(u8::is_ascii_digit) { return None; }
    s.parse().ok()
}

impl Worker {
    pub fn new(grant: Approval, codec: Codec, now: u64) -> Option<Self> {
        let session = Session::arm(grant, now)?;
        let mut w=Self::prepare(Source::from_grant(grant,codec)?,now)?;
        w.session=Some(session);
        Some(w)
    }

    fn prepare(source: Source, now: u64) -> Option<Self> {
        if source.ticket==0 || source.generation==0 || source.file==0 ||
           source.total>512*1024*1024 || source.audio_start>=source.total ||
           now.checked_sub(source.issued_ms)? >= 5000 {return None;}
        Some(Self {session:None,source,path:[0;48],catalog:false,ack_pending:false,phase:Phase::Starting,last:now})
    }
    fn cancel(&mut self) {
        if let Some(s)=self.session.as_mut(){s.cancel();}
    }

    /// Send this byte once, then keep BOTH pipes open and consume all rows.
    /// Pausing does not request a drain: the Sony file can remain open.
    pub fn request_drain(&mut self) -> Option<u8> {
        if !matches!(self.phase,Phase::Live|Phase::Candidate|Phase::Rejected|Phase::Arming|Phase::Armed) { return None; }
        self.phase = Phase::Draining(false);
        self.cancel();
        Some(b'D')
    }

    /// Call only after EOF and reaping this exact worker. On failure the
    /// caller must independently check teardown before releasing files.
    pub fn finished(self, exit_code: Option<i32>) -> bool {
        self.phase == Phase::Acknowledged && exit_code == Some(0)
    }

    pub fn line<'a>(&mut self, now: u64, row: &'a [u8], clock: Option<Transport>) -> Event<'a> {
        let event = self.parse(now, row, clock);
        if let Some(event) = event { return event; }
        self.phase = Phase::Failed;
        self.cancel();
        Event::Invalid
    }

    fn parse<'a>(&mut self, now: u64, row: &'a [u8], clock: Option<Transport>) -> Option<Event<'a>> {
        if now < self.last || row.len() >= 2560 { return None; }
        self.last = now;
        let msg = core::str::from_utf8(row).ok()?.strip_suffix('\n')?;
        if !msg.bytes().all(|b| (32..=126).contains(&b)) { return None; }
        match self.phase {
            Phase::Starting => {
                let (path, size) = msg.strip_prefix("ready ")?.split_once(' ')?;
                let name = match self.source.codec { Codec::Mp3 => "/track.mp3", Codec::Flac => "/track.flac" };
                let prefix=if self.catalog {"/contents/MUSIC/ZXStream-"} else {"/tmp/zx-sony-stream-"};
                let id = path.strip_prefix(prefix)?.strip_suffix(name)?;
                if id.len() != 6 || !id.bytes().all(|b| b.is_ascii_alphanumeric())
                    || now.checked_sub(self.source.issued_ms)? >= 5000
                    || decimal(size)? != self.source.total { return None; }
                if self.session.is_none() {
                    self.path[..path.len()].copy_from_slice(path.as_bytes());
                    self.phase=Phase::Candidate;
                    return Some(Event::Candidate(path));
                }
                self.phase = Phase::Live;
                Some(Event::Ready(path))
            }
            Phase::Candidate|Phase::Rejected|Phase::Arming|Phase::Armed if msg.starts_with("sample ") => Some(Event::Sample(None)),
            Phase::Arming if msg=="armed" && self.ack_pending => {
                if now.checked_sub(self.source.issued_ms)? >= 5000 {return None;}
                self.ack_pending=false;
                self.phase=Phase::Armed;
                Some(Event::Armed)
            }
            Phase::Draining(false) if msg=="armed" && self.ack_pending => {
                self.ack_pending=false;
                Some(Event::Sample(None))
            }
            Phase::Live if msg.starts_with("sample ") => {
                let session=self.session.as_mut()?;
                if let Some(obs)=clock {
                    if matches!(obs.reader,crate::sony_online::Reader::SharedTask{..}) {
                        return Some(session.shared_output(now,row,obs)
                            .map_or(Event::Sample(None),Event::SharedOutput));
                    }
                }
                let evidence = match clock {
                    Some(obs) => session.observe_worker(now, row, obs),
                    None => session.observe(now, None),
                };
                Some(Event::Sample(evidence))
            }
            Phase::Draining(_) if msg.starts_with("sample ") => Some(Event::Sample(None)),
            Phase::Draining(true) if msg == "drained" => {
                self.phase = Phase::Acknowledged;
                Some(Event::AwaitExit)
            }
            Phase::Draining(_) => {
                let (h, p) = msg.strip_prefix("draining ")?.split_once(' ')?;
                let (handles, pending) = (decimal(h)?, decimal(p)?);
                if handles > 16 || pending > 8 { return None; }
                self.phase = Phase::Draining(handles == 0 && pending == 0);
                Some(Event::Draining { handles: handles as u8, pending: pending as u8 })
            }
            _ => None,
        }
    }
}

// C owns only the storage. Keep Rust discriminants and options private, and
// check size/alignment on both host and ARM. One slot lives until finish.
mod ffi {
    use super::{Approval, Codec, Event, Phase, Transport, Worker, Source};
    use crate::sony_online::{Reader, Wired};
    use crate::sony_session::Track;
    use core::mem::{align_of, size_of, MaybeUninit};

    #[repr(C)]
    pub struct Slot {
        live: u64,
        inner: MaybeUninit<Worker>,
    }
    const LIVE: u64 = 0x5a585357;
    impl Slot {
        fn active(&mut self) -> Option<&mut Worker> {
            if self.live != LIVE { return None; }
            // SAFETY: only init sets LIVE after writing the worker. finish
            // clears it before consuming the worker. No copies or races.
            Some(unsafe { self.inner.assume_init_mut() })
        }
    }

    #[repr(C)]
    #[derive(Clone, Copy, PartialEq, Eq)]
    pub struct Node {
        uri: [u8;48],
        format: u32,
    }
    const _: ()=assert!(size_of::<Node>()==52);
    #[repr(C)]
    pub struct Grant {
        ticket: u64, issued_ms: u64, generation: u64, file: u64,
        entry: u32, track: u32, tracks: u32, duration_ms: u32,
        output: u32, codec: u32, total: u32, audio_start: u32,
    }
    #[repr(C)]
    pub struct Clock {
        ticket: u64, generation: u64, file: u64, incarnation: u64,
        entry: u32, track: u32, tracks: u32, duration_ms: u32,
        output: u32, playing: u32, position_ms: u32, reader: u32, pid: u32, tid: u32,
    }
    #[repr(C)]
    pub struct Output {
        generation: u64, ticket: u64, handle: u64, at_ms: u64,
        entry: u32, position_ms: u32, rate: u32, bits: u32, handles: u32, pending: u32,
        path: [u8; 48],
    }
    const _: () = {
        assert!(size_of::<Slot>() <= 48 * 8 && align_of::<Slot>() <= align_of::<u64>());
        assert!(size_of::<Grant>() == 64 && size_of::<Clock>() == 72 && size_of::<Output>() == 104);
    };
    const EMPTY: Output = Output {
        generation: 0, ticket: 0, handle: 0, at_ms: 0, entry: 0, position_ms: 0,
        rate: 0, bits: 0, handles: 0, pending: 0, path: [0; 48],
    };
    fn route(value: u32) -> Option<Wired> {
        match value { 35 => Some(Wired::Stereo35), 44 => Some(Wired::Balanced44), _ => None }
    }
    impl Grant {
        fn source(&self) -> Option<Source> {
            let codec=match self.codec {1=>Codec::Mp3,2=>Codec::Flac,_=>return None};
            Some(Source {ticket:self.ticket, generation:self.generation,file:self.file,issued_ms:self.issued_ms,
                total:self.total,audio_start:self.audio_start,output:route(self.output)?,codec})
        }
        fn approval(&self) -> Option<Approval> {
            let target = Track { generation: self.generation, entry: self.entry, track: self.track,
                                 tracks: self.tracks, duration_ms: self.duration_ms };
            Some(Approval {
                ticket: self.ticket, issued_ms: self.issued_ms, target, output: route(self.output)?,
                file: self.file, total: self.total, audio_start: Some(self.audio_start),
            })
        }
        fn arm(&self, now: u64) -> Option<Worker> {
            Worker::new(self.approval()?,self.source()?.codec,now)
        }
    }
    impl Clock {
        fn transport(&self) -> Option<Transport> {
            let reader = match self.reader {
                1 => Reader::PlayerService { pid: self.pid, tid: self.tid, incarnation: self.incarnation },
                2 => Reader::SharedProcess,
                3 => Reader::Scanner,
                4 => Reader::SharedTask { pid: self.pid, tid: self.tid, incarnation: self.incarnation },
                _ => Reader::Unknown,
            };
            let track = Track { generation: self.generation, entry: self.entry, track: self.track,
                                tracks: self.tracks, duration_ms: self.duration_ms };
            Some(Transport {
                ticket: self.ticket, track, output: route(self.output)?, playing: self.playing == 1,
                repeat: self.playing == 2, position_ms: self.position_ms, reader, file: self.file,
            })
        }
    }

    /// # Safety
    /// The slot must be zero-initialized once, aligned, exclusive and never
    /// copied or edited by C. Non-null arguments must point to distinct,
    /// valid objects of the sizes documented in sony_worker.h.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_init(slot: *mut Slot, grant: *const Grant, now: u64) -> u32 {
        let (Some(slot), Some(grant)) = (slot.as_mut(), grant.as_ref()) else { return 0; };
        if slot.live != 0 { return 0; }
        let Some(worker) = grant.arm(now) else { return 0; };
        slot.inner.write(worker);
        slot.live = LIVE;
        1
    }

    /// # Safety
    /// Same as init. Only a reservation with NO Sony row may enter this path.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_stage(slot:*mut Slot, grant:*const Grant, now:u64)->u32 {
        stage(slot,grant,now,false)
    }

    /// # Safety
    /// Like stage, but only for a reader creating a new single-track folder.
    /// An existing private reader must never accept a MUSIC path or vice versa.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_catalog(slot:*mut Slot, grant:*const Grant, now:u64)->u32 {
        stage(slot,grant,now,true)
    }

    unsafe fn stage(slot:*mut Slot,grant:*const Grant,now:u64,catalog:bool)->u32 {
        let (Some(slot),Some(g))=(slot.as_mut(),grant.as_ref()) else{return 0;};
        if slot.live!=0 || (g.entry,g.track,g.tracks,g.duration_ms)!=(0,0,0,0){return 0;}
        let Some(mut w)=g.source().and_then(|s|Worker::prepare(s,now)) else{return 0;};
        w.catalog=catalog;
        slot.inner.write(w);
        slot.live=LIVE;
        1
    }

    /// # Safety
    /// Same slot as init. The output node must be writable and non-overlapping.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_node(slot:*mut Slot,now:u64,out:*mut Node)->u32 {
        let Some(out)=out.as_mut() else{return 0;};
        *out=Node{uri:[0;48],format:0};
        let Some(w)=slot.as_mut().and_then(Slot::active) else{return 0;};
        if w.phase!=Phase::Candidate || now<w.last || now-w.source.issued_ms>=5000 {return 0;}
        w.last=now;
        *out=Node{uri:w.path,format:w.source.format()};
        1
    }

    /// # Safety
    /// Same requirements as init. The trusted model adapter must read back
    /// the actual unique selected node; do not echo the proposal as proof.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_bind(slot:*mut Slot,now:u64,
        grant:*const Grant,observed:*const Node)->u32 {
        let Some(w)=slot.as_mut().and_then(Slot::active) else{return 0;};
        if w.phase!=Phase::Candidate{return 0;}
        w.phase=Phase::Rejected;
        let (Some(g),Some(node))=(grant.as_ref(),observed.as_ref()) else{return 0;};
        if now<w.last || node.uri!=w.path || node.format!=w.source.format() ||
           g.source()!=Some(w.source) {return 0;}
        let Some(armed)=g.arm(now) else{return 0;};
        w.session=armed.session;
        w.last=now;
        w.phase=Phase::Arming;
        w.ack_pending=true;
        u32::from(b'A')
    }

    /// # Safety
    /// One-shot dispatch permission. Re-read the model after the child ACK,
    /// then start the proof window here so pre-dispatch reads cannot qualify.
    /// # Safety
    /// As for bind. Caller must verify exclusive release, the only matching
    /// row, and the current physical output immediately before this call.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_take(slot:*mut Slot,now:u64,
        grant:*const Grant,observed:*const Node)->u32 {
        let Some(w)=slot.as_mut().and_then(Slot::active) else{return 0;};
        if w.phase!=Phase::Armed{return 0;}
        w.phase=Phase::Rejected;
        let (Some(g),Some(node))=(grant.as_ref(),observed.as_ref()) else{return 0;};
        let Some(expected)=g.approval() else{return 0;};
        if now<w.last || node.uri!=w.path || node.format!=w.source.format() ||
           g.source()!=Some(w.source) ||
           !w.session.as_ref().is_some_and(|s|s.matches_approval(&expected)){return 0;}
        let Some(live)=g.arm(now) else{return 0;};
        w.session=live.session;
        w.last=now;
        w.phase=Phase::Live;
        1
    }

    /// # Safety
    /// Same slot and non-overlap requirements as init. A non-null row
    /// must be readable for len bytes. out must be writable if non-null.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_line(
        slot: *mut Slot, now: u64, row: *const u8, len: usize, clock: *const Clock, out: *mut Output,
    ) -> u32 {
        if !out.is_null() { out.write(EMPTY); }
        let Some(worker) = slot.as_mut().and_then(Slot::active) else { return 0; };
        // Invalid framing must poison this worker, not just drop the row.
        if out.is_null() || row.is_null() || len >= 2560 {
            worker.line(now, &[], None);
            return 0;
        }
        let out = &mut *out;
        let row = core::slice::from_raw_parts(row, len);
        let obs = if worker.phase == Phase::Live && row.starts_with(b"sample ") {
            clock.as_ref().and_then(|c| {
                let obs = c.transport();
                // A known non-wired route revokes the session permanently.
                // A missing observation only interrupts continuity.
                if obs.is_none() { worker.cancel(); }
                obs
            })
        } else { None };
        match worker.line(now, row, obs) {
            Event::Invalid => 0,
            Event::Candidate(path) => {
                out.path[..path.len()].copy_from_slice(path.as_bytes());
                6
            }
            Event::Armed => 7,
            Event::Ready(path) => {
                // Worker::parse accepts only the two fixed-size mount names.
                out.path[..path.len()].copy_from_slice(path.as_bytes());
                1
            }
            Event::Sample(None) => 2,
            ref measured @ (Event::Sample(Some(e)) | Event::SharedOutput(e)) => {
                *out = Output {
                    generation: e.generation, ticket: e.ticket, handle: e.handle, at_ms: e.at_ms,
                    entry: e.entry, position_ms: e.position_ms, rate: e.rate, bits: e.bits, ..EMPTY
                };
                match (matches!(measured,Event::SharedOutput(_)),e.pinned) {
                    (false,false) => 3, (false,true) => 8,
                    (true,false) => 13, (true,true) => 14,
                }
            }
            Event::Draining { handles, pending } => {
                out.handles = handles.into();
                out.pending = pending.into();
                4
            }
            Event::AwaitExit => 5,
        }
    }

    /// # Safety
    /// Same exclusive, caller-owned slot as init.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_drain(slot: *mut Slot) -> u32 {
        slot.as_mut().and_then(Slot::active).and_then(Worker::request_drain).unwrap_or(0).into()
    }

    /// Diagnostic projection only. The caller serializes this immutable read
    /// with all mutation of the same live slot; it grants no control capability.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_phase(slot: *const Slot) -> u32 {
        let Some(slot)=slot.as_ref() else {return 0;};
        if slot.live!=LIVE {return 0;}
        match slot.inner.assume_init_ref().phase {
            Phase::Starting=>1, Phase::Candidate=>2, Phase::Rejected=>3,
            Phase::Arming=>4, Phase::Armed=>5, Phase::Live=>6,
            Phase::Draining(false)=>7, Phase::Draining(true)=>8,
            Phase::Acknowledged=>9, Phase::Failed=>10,
        }
    }

    /// # Safety
    /// Same exclusive, caller-owned slot as init. Reap the child first.
    #[no_mangle]
    pub unsafe extern "C" fn zx_sony_worker_finish(slot: *mut Slot, code: i32) -> u32 {
        let Some(slot) = slot.as_mut() else { return 0; };
        if slot.live != LIVE { return 0; }
        slot.live = 0;
        let worker = slot.inner.assume_init_read();
        worker.finished((code >= 0).then_some(code)).into()
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        use core::ptr::{null, null_mut};

        const READY: &[u8] = b"ready /tmp/zx-sony-stream-hUk322/track.flac 262149\n";
        const GRANT: Grant = Grant {
            ticket: 42, issued_ms: 900, generation: 5, file: 82,
            entry: 6, track: 2, tracks: 7, duration_ms: 65_000,
            output: 44, codec: 2, total: 262149, audio_start: 8192,
        };
        fn blank() -> Slot { Slot { live: 0, inner: MaybeUninit::uninit() } }
        #[test]
        fn diagnostic_starting_cancel_is_not_normal_drain() {
            let mut slot=blank();
            let reserved=Grant{entry:0,track:0,tracks:0,duration_ms:0,..GRANT};
            unsafe {
                assert_eq!(zx_sony_worker_phase(core::ptr::null()),0);
                assert_eq!(zx_sony_worker_phase(&slot),0);
                assert_eq!(zx_sony_worker_stage(&mut slot,&reserved,1000),1);
                assert_eq!(zx_sony_worker_phase(&slot),1);
                assert_eq!(zx_sony_worker_drain(&mut slot),0);
                assert_eq!(zx_sony_worker_phase(&slot),1);
                assert_eq!(zx_sony_worker_finish(&mut slot,0),0);
                assert_eq!(zx_sony_worker_phase(&slot),0);
            }
        }
        #[test]
        fn diagnostic_phase_does_not_relax_ack_or_exit_requirement() {
            for code in [0,15] {
                let mut slot=blank();let mut out=EMPTY;
                unsafe {
                    assert_eq!(zx_sony_worker_init(&mut slot,&GRANT,1000),1);
                    assert_eq!(line(&mut slot,1010,READY,null(),&mut out),1);
                    assert_eq!(zx_sony_worker_phase(&slot),6);
                    assert_eq!(zx_sony_worker_drain(&mut slot),68);
                    assert_eq!(zx_sony_worker_phase(&slot),7);
                    assert_eq!(line(&mut slot,1020,b"draining 0 0\n",null(),&mut out),4);
                    assert_eq!(zx_sony_worker_phase(&slot),8);
                    assert_eq!(line(&mut slot,1030,b"drained\n",null(),&mut out),5);
                    assert_eq!(zx_sony_worker_phase(&slot),9);
                    assert_eq!(zx_sony_worker_finish(&mut slot,code),u32::from(code==0));
                    assert_eq!(zx_sony_worker_phase(&slot),0);
                }
            }
        }
        #[test]
        fn diagnostic_invalid_stays_terminal() {
            let mut slot=blank();let mut out=EMPTY;
            unsafe {
                assert_eq!(zx_sony_worker_init(&mut slot,&GRANT,1000),1);
                assert_eq!(line(&mut slot,1010,b"invalid\n",null(),&mut out),0);
                assert_eq!(zx_sony_worker_phase(&slot),10);
                assert_eq!(zx_sony_worker_drain(&mut slot),0);
                assert_eq!(zx_sony_worker_finish(&mut slot,0),0);
            }
        }
        fn line(slot: &mut Slot, at: u64, row: &[u8], clock: *const Clock, out: &mut Output) -> u32 {
            unsafe { zx_sony_worker_line(slot, at, row.as_ptr(), row.len(), clock, out) }
        }
        #[test]
        fn catalog_restricts_the_single_file_to_its_own_namespace() {
            let row=&b"ready /contents/MUSIC/ZXStream-hUk322/track.flac 262149\n"[..];
            let grant=Grant{entry:0,track:0,tracks:0,duration_ms:0,..GRANT};
            for (catalog,input,expected) in [
                (false,row,0),(true,READY,0),(true,row,6),
                (true,b"ready /contents/MUSIC/ZXStream-hUk32./track.flac 262149\n",0),
                (true,b"ready /contents/MUSIC/ZXStream-hUk322/track.mp3 262149\n",0),
                (true,b"ready /contents/MUSIC/NetEase/track.flac 262149\n",0),
                (true,b"ready /contents/MUSIC/ZXStream-hUk322/../track.flac 262149\n",0),
            ] {
                let mut slot=blank();
                let mut out=EMPTY;
                let init=if catalog {zx_sony_worker_catalog} else {zx_sony_worker_stage};
                assert_eq!(unsafe{init(&mut slot,&grant,1000)},1);
                assert_eq!(line(&mut slot,1010,input,null(),&mut out),expected);
                if expected==6 {
                    let mut node=Node{uri:[0;48],format:0};
                    unsafe{
                        assert_eq!(zx_sony_worker_node(&mut slot,1011,&mut node),1);
                        assert_eq!(node.uri,out.path);
                        assert_eq!(zx_sony_worker_bind(&mut slot,1012,&GRANT,&node),b'A' as u32);
                        assert_eq!(line(&mut slot,1020,b"armed\n",null(),&mut out),7);
                        assert_eq!(zx_sony_worker_take(&mut slot,1021,&GRANT,&node),1);
                        assert_eq!(zx_sony_worker_take(&mut slot,1022,&GRANT,&node),0);
                    }
                }
                assert_eq!(unsafe{zx_sony_worker_finish(&mut slot,-1)},0);
            }
        }
        fn staged(codec:u32) -> (Slot,Node) {
            let mut slot=blank();
            let mut out=EMPTY;
            let mut node=Node{uri:[0;48],format:0};
            let reservation=Grant{entry:0,track:0,tracks:0,duration_ms:0,codec,..GRANT};
            unsafe {
                assert_eq!(zx_sony_worker_stage(&mut slot,&reservation,1000),1);
                assert_eq!(zx_sony_worker_node(&mut slot,1000,&mut node),0);
            }
            let row=if codec==1 {&b"ready /tmp/zx-sony-stream-hUk322/track.mp3 262149\n"[..]}else{READY};
            assert_eq!(line(&mut slot,1010,row,null(),&mut out),6);
            assert_eq!(unsafe{zx_sony_worker_node(&mut slot,1020,&mut node)},1);
            assert_eq!(node.uri,out.path);
            assert_eq!(node.format,if codec==1 {2}else{9});
            (slot,node)
        }
        #[test]
        fn staged_file_needs_exact_readback_and_reader_ack() {
            for codec in [1,2] {
                let(mut slot,node)=staged(codec);
                let mut out=EMPTY;
                let (row,clock)=observation(2000);
                assert_eq!(line(&mut slot,1030,row.as_bytes(),&clock,&mut out),2);
                let grant=Grant{codec,..GRANT};
                assert_eq!(unsafe{zx_sony_worker_bind(&mut slot,1040,&grant,&node)},65);
                assert_eq!(line(&mut slot,1050,row.as_bytes(),&clock,&mut out),2);
                assert_eq!(line(&mut slot,1060,b"armed\n",null(),&mut out),7);
                assert_eq!(out.rate,0);
                assert_eq!(line(&mut slot,1061,row.as_bytes(),&clock,&mut out),2);
                unsafe {
                    assert_eq!(zx_sony_worker_take(&mut slot,1070,&grant,&node),1);
                    assert_eq!(zx_sony_worker_take(&mut slot,1080,&grant,&node),0);
                }
                for t in [2000,2500] {
                    let (row,clock)=observation(t);
                    assert_eq!(line(&mut slot,t,row.as_bytes(),&clock,&mut out),if t==2000{2}else{3});
                }
                assert_eq!(out.ticket,42);
                assert_eq!(out.entry,6);
            }
        }
        #[test]
        fn stale_or_wrong_queue_cannot_retry_or_start() {
            for fault in 0..12 {
                let (mut slot,mut node)=staged(2);
                let original=node;
                let mut grant=GRANT;
                let mut now=1060;
                match fault {
                    0=>node.format=18, 1=>node.uri[24]=b'7', 2=>grant.entry=0,
                    3=>grant.output=35, 4=>grant.generation+=1, 5=>grant.file+=1,
                    6=>grant.ticket+=1, 7=>grant.audio_start+=1, 8=>grant.total+=1,
                    9=>now=5900, 10=>now=1019, _=>grant.issued_ms+=1,
                }
                unsafe {
                    assert_eq!(zx_sony_worker_bind(&mut slot,now,&grant,&node),0);
                    assert_eq!(zx_sony_worker_bind(&mut slot,1070,&GRANT,&original),0);
                    assert_eq!(zx_sony_worker_drain(&mut slot),68);
                }
            }
        }
        #[test]
        fn changed_row_after_ack_consumes_dispatch_permission() {
            let (mut slot,node)=staged(2);
            let mut out=EMPTY;
            unsafe {
                assert_eq!(zx_sony_worker_bind(&mut slot,1030,&GRANT,&node),65);
                assert_eq!(line(&mut slot,1050,b"armed\n",null(),&mut out),7);
                assert_eq!(zx_sony_worker_take(&mut slot,1060,&Grant{entry:7,..GRANT},&node),0);
                assert_eq!(zx_sony_worker_take(&mut slot,1070,&GRANT,&node),0);
                assert_eq!(zx_sony_worker_drain(&mut slot),68);
            }
        }
        #[test]
        fn cancel_during_arm_does_not_revive_the_queue() {
            let (mut slot,node)=staged(2);
            let mut out=EMPTY;
            unsafe {
                assert_eq!(zx_sony_worker_bind(&mut slot,1030,&GRANT,&node),65);
                assert_eq!(zx_sony_worker_drain(&mut slot),68);
            }
            assert_eq!(line(&mut slot,1050,b"armed\n",null(),&mut out),2);
            assert_eq!(line(&mut slot,1060,b"draining 0 0\n",null(),&mut out),4);
            assert_eq!(line(&mut slot,1070,b"drained\n",null(),&mut out),5);
            assert_eq!(unsafe{zx_sony_worker_finish(&mut slot,0)},1);
        }
        fn opened() -> Slot {
            let mut slot = blank();
            let mut out = EMPTY;
            unsafe {
                assert_eq!(zx_sony_worker_init(&mut slot, &GRANT, 1000), 1);
                assert_eq!(zx_sony_worker_drain(&mut slot), 0);
                assert_eq!(zx_sony_worker_init(&mut slot, &GRANT, 1000), 0);
            }
            assert_eq!(line(&mut slot, 1010, READY, null(), &mut out), 1);
            assert!(out.path.starts_with(b"/tmp/zx-sony-stream-hUk322/track.flac\0"));
            slot
        }
        fn observation(at: u64) -> (String, Clock) {
            let clock = Clock {
                ticket: 42, generation: 5, file: 82, incarnation: 231, entry: 6, track: 2,
                tracks: 7, duration_ms: 65_000, output: 44, playing: 1,
                position_ms: at as u32 - 1500, reader: 1, pid: 284, tid: 288,
            };
            let map = format!("5a5852310500040007{}", "00".repeat(1023));
            let row = format!("sample {at} 350 1100 {} 288 {} 8192 196608 0 1320000000 {} 794 517 {} {map}\n",
                              at - 50, (at - 1000) * 32, (at - 1320) * 48, (48000 << 8) | 16);
            (row, clock)
        }
        #[test]
        fn abi_proves_only_independent_live_progress_and_clears_old_fields() {
            let mut slot = opened();
            let mut out = EMPTY;
            for at in [2000, 2500] {
                let (row, clock) = observation(at);
                assert_eq!(line(&mut slot, at, row.as_bytes(), &clock, &mut out),
                           if at == 2000 { 2 } else { 3 });
            }
            assert_eq!((out.generation,out.ticket,out.handle,out.at_ms), (5,42,350,2500));
            assert_eq!((out.entry,out.position_ms,out.rate,out.bits), (6,1000,48000,16));
            assert_eq!(out.path, [0; 48]);
            assert_eq!(line(&mut slot, 2600, b"sample 0\n", null(), &mut out), 2);
            assert_eq!((out.generation,out.ticket,out.handle,out.at_ms), (0,0,0,0));
            assert_eq!((out.entry,out.position_ms,out.rate,out.bits), (0,0,0,0));
            for at in [3000, 3500, 4000, 4500] {
                let (row, mut clock) = observation(at);
                if at == 3500 { clock.reader = 2; }
                if at == 4500 { clock.ticket += 1; }
                assert_eq!(line(&mut slot, at, row.as_bytes(), &clock, &mut out), 2);
            }
            for at in [5000, 5500] {
                let (row, clock) = observation(at);
                assert_eq!(line(&mut slot, at, row.as_bytes(), &clock, &mut out), 2);
            }
        }
        #[test]
        fn abi_no_revival_after_route_change_or_framing_error() {
            let mut slot = opened();
            let mut out = EMPTY;
            for at in [2000, 2500, 3000, 3500] {
                let (row, mut clock) = observation(at);
                if at == 2500 { clock.output = 0; }
                assert_eq!(line(&mut slot, at, row.as_bytes(), &clock, &mut out), 2);
            }
            unsafe {
                let oversized = [b'a'; 2560];
                for (ptr, len) in [(null(), 1), (oversized.as_ptr(), oversized.len())] {
                    let mut w = opened();
                    assert_eq!(zx_sony_worker_line(&mut w, 1050, ptr, len, null(), &mut out), 0);
                    assert_eq!(zx_sony_worker_drain(&mut w), 0);
                    assert_eq!(zx_sony_worker_finish(&mut w, 0), 0);
                }
                assert_eq!(zx_sony_worker_line(&mut slot, 4000, READY.as_ptr(), READY.len(),
                                              null(), null_mut()), 0);
                assert_eq!(zx_sony_worker_drain(&mut slot), 0);
                assert_eq!(zx_sony_worker_init(null_mut(), &GRANT, 1000), 0);
                assert_eq!(zx_sony_worker_init(&mut blank(), null(), 1000), 0);
                assert_eq!(zx_sony_worker_drain(null_mut()), 0);
                assert_eq!(zx_sony_worker_finish(null_mut(), 0), 0);
            }
        }
        #[test]
        fn abi_only_reaped_clean_child_after_drained_can_finish() {
            unsafe {
                for code in [-1, 0, 18] {
                    let mut slot = opened();
                    let mut out = EMPTY;
                    assert_eq!(zx_sony_worker_drain(&mut slot), u32::from(b'D'));
                    assert_eq!(zx_sony_worker_drain(&mut slot), 0);
                    assert_eq!(line(&mut slot, 2000, b"draining 2 1\n", null(), &mut out), 4);
                    assert_eq!((out.handles, out.pending), (2, 1));
                    assert_eq!(line(&mut slot, 2001, b"draining 0 0\n", null(), &mut out), 4);
                    assert_eq!(line(&mut slot, 2002, b"drained\n", null(), &mut out), 5);
                    assert_eq!(zx_sony_worker_finish(&mut slot, code), u32::from(code == 0));
                    assert_eq!(zx_sony_worker_finish(&mut slot, 0), 0);
                    assert_eq!(line(&mut slot, 2010, READY, null(), &mut out), 0);
                    assert_eq!(zx_sony_worker_init(&mut slot, &GRANT, 2200), 1);
                    assert_eq!(zx_sony_worker_finish(&mut slot, 0), 0);
                }
            }
        }
        #[test]
        fn abi_refuses_bad_approval_and_supports_mp3_on_stereo() {
            unsafe {
                let mut slot = blank();
                for grant in [Grant { codec: 0, ..GRANT }, Grant { output: 0, ..GRANT },
                              Grant { audio_start: u32::MAX, ..GRANT }] {
                    assert_eq!(zx_sony_worker_init(&mut slot, &grant, 1000), 0);
                }
                let grant = Grant { codec: 1, output: 35, audio_start: 0, ..GRANT };
                assert_eq!(zx_sony_worker_init(&mut slot, &grant, 1000), 1);
                let row = b"ready /tmp/zx-sony-stream-AB1234/track.mp3 262149\n";
                let mut out = EMPTY;
                assert_eq!(line(&mut slot, 1200, row, null(), &mut out), 1);
                assert!(out.path.starts_with(b"/tmp/zx-sony-stream-AB1234/track.mp3\0"));
                assert_eq!(zx_sony_worker_finish(&mut slot, 0), 0);
            }
        }
    }
}
