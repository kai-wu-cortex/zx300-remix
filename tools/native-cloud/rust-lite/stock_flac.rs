// SPDX-License-Identifier: MIT
//! Pull interface over the FLAC C API exported by ZX300 2.02's system codec.
//! This is a decoder in our process, not an OMX or Sony playback session.
//! The caller verifies the library and provides a cancellable range reader.
//! No path supplied by a track or user is passed to the dynamic loader.
use core::{ffi::{c_int, c_void}, mem, ptr};

type Handle = *mut c_void;
type ReadAt = unsafe extern "C" fn(Handle, u64, *mut u8, usize) -> usize;
type Read = unsafe extern "C" fn(Handle, *mut u8, *mut usize, Handle) -> c_int;
type Seek = unsafe extern "C" fn(Handle, u64, Handle) -> c_int;
type Tell = unsafe extern "C" fn(Handle, *mut u64, Handle) -> c_int;
type Eof = unsafe extern "C" fn(Handle, Handle) -> c_int;
type Write = unsafe extern "C" fn(Handle, *const Frame, *const *const i32, Handle) -> c_int;
type Meta = unsafe extern "C" fn(Handle, Handle, Handle);
type Error = unsafe extern "C" fn(Handle, c_int, Handle);
type Init = unsafe extern "C" fn(Handle, Read, Seek, Tell, Tell, Eof, Write, Option<Meta>,
                                 Error, Handle) -> c_int;
type Action = unsafe extern "C" fn(Handle) -> c_int;
type New = unsafe extern "C" fn() -> Handle;
type Delete = unsafe extern "C" fn(Handle);
type SeekSample = unsafe extern "C" fn(Handle, u64) -> c_int;
type Total = unsafe extern "C" fn(Handle) -> u64;
const SEARCH_FOR_FRAME_SYNC: c_int = 2;
const END_OF_STREAM: c_int = 4;
const HEAD: usize = 42;
const MAX_REQUEST: usize = 16384;

extern "C" {
    fn malloc(bytes: usize) -> Handle;
    fn free(p: Handle);
}

#[derive(Clone, Copy)]
#[repr(C)]
pub struct Info {
    samples: u64,
    first: u64,
    rate: u32,
    channels: u32,
    bits: u32,
}

// Public FLAC__Frame.header prefix. On a successful seek the first block may
// be trimmed to the requested sample. Use this blocksize, not the last getter.
#[repr(C)]
struct Frame {
    frames: u32,
    rate: u32,
    channels: u32,
    assignment: c_int,
    bits: u32,
}

#[derive(Clone, Copy)]
struct Input {
    ctx: Handle,
    read_at: ReadAt,
    size: u64,
}
impl Input {
    // A short positive read is never EOF. A zero inside a known file means
    // cancellation or a failed producer. The C reader waits for publication.
    unsafe fn exact(&self, at: u64, dst: &mut [u8]) -> bool {
        self.fill(at, dst.as_mut_ptr(), dst.len())
    }
    unsafe fn fill(&self, mut at: u64, mut dst: *mut u8, mut remaining: usize) -> bool {
        if at > self.size || remaining as u64 > self.size - at { return false; }
        while remaining != 0 {
            let n = (self.read_at)(self.ctx, at, dst, remaining);
            if n == 0 || n > remaining { return false; }
            at += n as u64;
            dst = dst.add(n);
            remaining -= n;
        }
        true
    }

    // Present a virtual native FLAC stream with STREAMINFO followed directly
    // by the original frames. Large covers, comments and seek tables are never
    // allocated by this loader or the system library. Absolute byte positions
    // below always refer to the virtual stream, apart from read_at's argument.
    unsafe fn inspect(&self) -> Option<([u8; HEAD], Info, u32)> {
        let mut h = [0u8; HEAD];
        if !(48..=536_870_912).contains(&self.size) || !self.exact(0, &mut h)
            || &h[..4] != b"fLaC" || h[4] & 127 != 0 || h[5..8] != [0, 0, 34] {
            return None;
        }
        let min = u16::from_be_bytes([h[8], h[9]]);
        let max = u16::from_be_bytes([h[10], h[11]]);
        if min < 16 || max < min { return None; }
        let packed = u64::from_be_bytes(h[18..26].try_into().ok()?);
        let rate = (packed >> 44) as u32;
        let channels = 1 + ((packed >> 41) & 7) as u32;
        let bits = 1 + ((packed >> 36) & 31) as u32;
        let samples = packed & ((1 << 36) - 1);
        if !(8000..=192000).contains(&rate) || !(4..=32).contains(&bits) { return None; }
        let mut first = HEAD as u64;
        let mut last = h[4] & 128 != 0;
        for _ in 0..256 {
            if last { break; }
            let mut header = [0u8; 4];
            if !self.exact(first, &mut header) || matches!(header[0] & 127, 0 | 127) { return None; }
            last = header[0] & 128 != 0;
            header[0] = 0;
            first += 4 + u32::from_be_bytes(header) as u64;
            if first > 32 * 1024 * 1024 { return None; }
        }
        if !last || first + 6 > self.size { return None; }
        h[4] |= 128;
        Some((h, Info { samples, first, rate, channels, bits }, max as u32))
    }
}

struct Channel {
    input: Input,
    header: [u8; HEAD],
    info: Info,
    max_block: u32,
    pos: u64,
    length: u64,
    pcm: *mut i32,
    frames: u32,
    offset: u32,
    delivered: u64,
    failed: bool,
    eof: bool,
}

unsafe extern "C" fn read(_: Handle, dst: *mut u8, bytes: *mut usize, data: Handle) -> c_int {
    let c = &mut *data.cast::<Channel>();
    if bytes.is_null() { c.failed = true; return 2; }
    let want = ptr::replace(bytes, 0).min(MAX_REQUEST);
    if c.failed || dst.is_null() || want == 0 || c.pos > c.length { c.failed = true; return 2; }
    if c.pos == c.length { return 1; }
    let n = if c.pos < HEAD as u64 {
        let n = want.min(HEAD - c.pos as usize);
        ptr::copy_nonoverlapping(c.header.as_ptr().add(c.pos as usize), dst, n);
        n
    } else {
        let at = c.pos - HEAD as u64 + c.info.first;
        let n = want.min((c.length - c.pos) as usize);
        // A short positive range read is not a complete decoder refill.
        // Coalesce into the codec's own bounded buffer, without extra PCM or
        // a new allocation. A cancelled read invalidates the whole request.
        if !c.input.fill(at, dst, n) { c.failed = true; return 2; }
        n
    };
    *bytes = n;
    c.pos += n as u64;
    0
}
unsafe extern "C" fn seek(_: Handle, to: u64, data: Handle) -> c_int {
    let c = &mut *data.cast::<Channel>();
    if c.failed || to > c.length { c.failed = true; return 1; }
    c.pos = to;
    0
}
unsafe extern "C" fn tell(_: Handle, out: *mut u64, data: Handle) -> c_int {
    if out.is_null() { return 1; }
    *out = (*data.cast::<Channel>()).pos;
    0
}
unsafe extern "C" fn length(_: Handle, out: *mut u64, data: Handle) -> c_int {
    if out.is_null() { return 1; }
    *out = (*data.cast::<Channel>()).length;
    0
}
unsafe extern "C" fn eof(_: Handle, data: Handle) -> c_int {
    let c = &*data.cast::<Channel>();
    (c.pos == c.length) as c_int
}
unsafe extern "C" fn error(_: Handle, _: c_int, data: Handle) {
    // A decoder can conceal a CRC failure by delivering silence. Never publish
    // samples after any decoder error, even if process_single returns true.
    (*data.cast::<Channel>()).failed = true;
}
unsafe extern "C" fn write(_: Handle, frame: *const Frame, src: *const *const i32, data: Handle) -> c_int {
    let c = &mut *data.cast::<Channel>();
    if c.failed || c.frames != 0 || frame.is_null() || src.is_null() {
        c.failed = true;
        return 1;
    }
    let f = &*frame;
    if f.channels != c.info.channels || f.rate != c.info.rate || f.bits != c.info.bits
        || f.frames == 0 || f.frames > c.max_block
        || (c.info.samples != 0 && c.delivered + f.frames as u64 > c.info.samples) {
        c.failed = true;
        return 1;
    }
    let shift = 32 - f.bits;
    let channels = f.channels as usize;
    let n = f.frames as usize;
    for k in 0..channels {
        let plane = *src.add(k);
        if plane.is_null() { c.failed = true; return 1; }
        // The planar pointers expire when the write callback returns.
        for i in 0..n {
            *c.pcm.add(i * channels + k) = (*plane.add(i)).wrapping_shl(shift);
        }
    }
    c.offset = 0;
    c.frames = f.frames;
    0
}

struct Api {
    lib: Handle,
    create: New,
    init: Init,
    metadata: Action,
    single: Action,
    state: Action,
    total: Total,
    seek: SeekSample,
    finish: Action,
    delete: Delete,
}

#[cfg(target_os = "linux")]
#[link(name = "dl")]
extern "C" {
    fn dlopen(name: *const u8, mode: c_int) -> Handle;
    fn dlsym(lib: Handle, name: *const u8) -> Handle;
    fn dlclose(lib: Handle) -> c_int;
}

impl Api {
    #[cfg(target_os = "linux")]
    unsafe fn load() -> Option<Self> {
        let lib = dlopen(b"/system/lib/libMtkOmxFlacDec.so\0".as_ptr(), 2); // RTLD_NOW, local
        if lib.is_null() { return None; }
        macro_rules! sym {
            ($name:literal,$ty:ty) => {{
                let p = dlsym(lib, concat!("FLAC__stream_decoder_", $name, "\0").as_ptr());
                if p.is_null() { dlclose(lib); return None; }
                mem::transmute::<Handle, $ty>(p)
            }};
        }
        Some(Self {
            lib,
            create: sym!("new",New),
            init: sym!("init_stream",Init),
            metadata: sym!("process_until_end_of_metadata",Action),
            single: sym!("process_single",Action),
            state: sym!("get_state",Action),
            total: sym!("get_total_samples",Total),
            seek: sym!("seek_absolute",SeekSample),
            finish: sym!("finish",Action),
            delete: sym!("delete",Delete),
        })
    }
    #[cfg(not(target_os = "linux"))]
    unsafe fn load() -> Option<Self> { None }
}

impl Drop for Api {
    fn drop(&mut self) {
        #[cfg(target_os = "linux")]
        if !self.lib.is_null() { unsafe { dlclose(self.lib); } }
    }
}

struct Decoder {
    api: Api,
    decoder: Handle,
    init: bool,
    io: Channel,
}

// The C library owns a pointer into this allocation. Keep it pinned through
// finish/delete and avoid live Rust references to io during callback dispatch.
unsafe fn create(api: Api, input: Input, out: *mut Info) -> Handle {
    let Some((header, info, max_block)) = input.inspect() else { return ptr::null_mut(); };
    let bytes = (info.channels * max_block) as usize * mem::size_of::<i32>();
    let pcm = malloc(bytes).cast::<i32>();
    if pcm.is_null() { return ptr::null_mut(); }
    let mem = malloc(mem::size_of::<Decoder>());
    if mem.is_null() { free(pcm.cast()); return ptr::null_mut(); }
    let decoder = (api.create)();
    if decoder.is_null() { free(mem); free(pcm.cast()); return ptr::null_mut(); }
    let d = mem.cast::<Decoder>();
    d.write(Decoder { api, decoder, init: false, io: Channel {
        input, header, info, max_block, pos: 0, length: input.size - info.first + HEAD as u64,
        pcm, frames: 0, offset: 0, delivered: 0, failed: false, eof: false,
    }});
    let context = ptr::addr_of_mut!((*d).io).cast();
    let ready = ((*d).api.init)(decoder, read, seek, tell, length, eof, write, None, error, context) == 0;
    (*d).init = ready;
    if !ready || ((*d).api.metadata)(decoder) == 0 || (*d).io.failed || (*d).io.frames != 0
        || ((*d).api.total)(decoder) != info.samples {
        zx_sf_close(mem);
        return ptr::null_mut();
    }
    out.write(info);
    mem
}

/// # Safety
/// The caller supplies writable info and a synchronous, non-reentrant reader
/// valid until close. The reader writes at most the requested byte count.
#[no_mangle]
pub unsafe extern "C" fn zx_sf_open(ctx: Handle, size: u64, read_at: Option<ReadAt>, out: *mut Info) -> Handle {
    let Some(read_at) = read_at else { return ptr::null_mut(); };
    if out.is_null() || ctx.is_null() { return ptr::null_mut(); }
    let Some(api) = Api::load() else { return ptr::null_mut(); };
    create(api, Input { ctx, read_at, size }, out)
}

/// # Safety
/// A single owner passes a live handle and storage for frames * channels
/// int32 samples. -1 means failure/interruption, zero exclusively clean EOF.
#[no_mangle]
pub unsafe extern "C" fn zx_sf_read(handle: Handle, pcm: *mut i32, frames: u32) -> c_int {
    let d = handle.cast::<Decoder>();
    if d.is_null() || pcm.is_null() || !(1..=512).contains(&frames) || (*d).io.failed { return -1; }
    if (*d).io.eof { return 0; }
    if (*d).io.frames == 0 {
        let dec = (*d).decoder;
        if ((*d).api.single)(dec) == 0 || (*d).io.failed {
            (*d).io.failed = true;
            return -1;
        }
        if (*d).io.frames == 0 {
            let total = (*d).io.info.samples;
            let state = ((*d).api.state)(dec);
            // ZX300A 2.02 can return success with no block and still be
            // looking for sync after its final sample. Never infer end from
            // read-ahead alone, and keep the C producer verification intact.
            let exact_end = state == SEARCH_FOR_FRAME_SYNC && total != 0
                && (*d).io.delivered == total && (*d).io.pos == (*d).io.length;
            if (state != END_OF_STREAM && !exact_end) || (*d).io.delivered == 0
                || (total != 0 && (*d).io.delivered != total) {
                (*d).io.failed = true;
                return -1;
            }
            (*d).io.eof = true;
            return 0;
        }
    }
    let io = &mut (*d).io;
    let n = frames.min(io.frames);
    let channels = io.info.channels as usize;
    ptr::copy_nonoverlapping(io.pcm.add(io.offset as usize * channels), pcm, n as usize * channels);
    io.frames -= n;
    io.offset += n;
    io.delivered += n as u64;
    n as c_int
}

/// # Safety
/// Exclusive live handle. The caller reopens after any aborted read/seek.
#[no_mangle]
pub unsafe extern "C" fn zx_sf_seek(handle: Handle, frame: u64) -> c_int {
    let d = handle.cast::<Decoder>();
    if d.is_null() || (*d).io.failed { return 0; }
    let total = (*d).io.info.samples;
    if total != 0 && frame > total || frame >= 1 << 36 { return 0; }
    (*d).io.frames = 0;
    (*d).io.delivered = frame;
    (*d).io.eof = total != 0 && frame == total;
    if (*d).io.eof { return 1; }
    if ((*d).api.seek)((*d).decoder, frame) == 0 || (*d).io.failed {
        (*d).io.failed = true;
        return 0;
    }
    1
}

/// # Safety
/// Pass NULL or an exclusively owned handle exactly once.
#[no_mangle]
pub unsafe extern "C" fn zx_sf_close(handle: Handle) {
    if handle.is_null() { return; }
    let d = handle.cast::<Decoder>();
    if (*d).init { ((*d).api.finish)((*d).decoder); }
    ((*d).api.delete)((*d).decoder);
    free((*d).io.pcm.cast());
    ptr::drop_in_place(d);
    free(handle);
}

#[cfg(test)]
mod tests {
    use super::*;
    const SAMPLES: u64 = 1024;
    const FIRST: usize = 117;
    struct Source {
        file: [u8; 300],
        blocked: bool,
        calls: usize,
    }
    impl Source {
        fn new() -> Self {
            let mut file = [0u8; 300];
            file[..8].copy_from_slice(b"fLaC\0\0\0\x22");
            file[8..12].copy_from_slice(&[4, 0, 4, 0]);
            let info = 96000u64 << 44 | 1 << 41 | 23 << 36 | SAMPLES;
            file[18..26].copy_from_slice(&info.to_be_bytes());
            file[42..46].copy_from_slice(&[4, 0, 0, 11]);
            file[57..61].copy_from_slice(&[0x86, 0, 0, 56]);
            file[FIRST] = 0xff;
            file[FIRST+1] = 0xf8;
            Self { file, blocked: false, calls: 0 }
        }
        fn input(&mut self) -> Input {
            Input { ctx: ptr::from_mut(self).cast(), read_at: short, size: self.file.len() as u64 }
        }
    }
    unsafe extern "C" fn short(ctx: Handle, at: u64, dst: *mut u8, request: usize) -> usize {
        let source = &mut *ctx.cast::<Source>();
        source.calls += 1;
        if source.blocked || at >= source.file.len() as u64 { return 0; }
        let bytes = request.min(7).min(source.file.len() - at as usize);
        ptr::copy_nonoverlapping(source.file.as_ptr().add(at as usize),dst,bytes);
        bytes
    }

    // Fake only the external codec. Exercise the actual callback addresses,
    // pinned context, metadata layout, output lifetime, seeking and close.
    unsafe extern "C" fn new_decoder() -> Handle { malloc(mem::size_of::<Handle>()) }
    unsafe extern "C" fn init(d: Handle, _: Read, _: Seek, _: Tell, _: Tell, _: Eof, _: Write,
                              _: Option<Meta>, _: Error, data: Handle) -> c_int {
        *d.cast::<Handle>() = data;
        0
    }
    unsafe extern "C" fn metadata(d: Handle) -> c_int {
        let mut n = 100;
        let mut header = [0u8; 100];
        let data = *d.cast::<Handle>();
        (read(d,header.as_mut_ptr(),&mut n,data)==0 && n == HEAD && header[4] == 128) as c_int
    }
    unsafe extern "C" fn single(d: Handle) -> c_int {
        let data = *d.cast::<Handle>();
        let mut at = 0;
        if tell(d,&mut at,data) != 0 { return 0; }
        if at > HEAD as u64 { return 1; }
        let mut n = 12;
        let mut sync = [0u8; 12];
        if read(d,sync.as_mut_ptr(),&mut n,data) != 0 || n != 12 || sync[..2] != [255,248] { return 0; }
        let start = (*data.cast::<Channel>()).delivered;
        let left = [-8_388_608; 1024];
        let right = [8_388_607; 1024];
        let f = Frame { frames: (SAMPLES - start) as u32, rate: 96000, channels: 2,
                        assignment: 0, bits: 24 };
        (write(d,&f,[left.as_ptr(),right.as_ptr()].as_ptr(),data)==0) as c_int
    }
    unsafe extern "C" fn seek_sample(d: Handle, _: u64) -> c_int {
        if seek(d,HEAD as u64,*d.cast::<Handle>()) != 0 { return 0; }
        single(d)
    }
    unsafe extern "C" fn end(_: Handle) -> c_int { END_OF_STREAM }
    unsafe extern "C" fn total(_: Handle) -> u64 { SAMPLES }
    fn api() -> Api {
        Api {lib:ptr::null_mut(),create:new_decoder,init,metadata,single,state:end,
             total,seek:seek_sample,finish:end,delete:free}
    }
    unsafe fn open(source: &mut Source) -> Handle {
        let mut info = mem::MaybeUninit::uninit();
        let d = create(api(),source.input(),info.as_mut_ptr());
        assert!(!d.is_null());
        let i = info.assume_init();
        assert_eq!((i.rate,i.bits,i.samples,i.first),(96000,24,SAMPLES,FIRST as u64));
        d
    }
    #[test]
    fn partial_reads_interleave_seek_and_finish() {
        unsafe {
            let mut src = Source::new();
            let d = open(&mut src);
            let mut pcm = [0i32;1024];
            assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),513),-1);
            assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),512);
            assert!(pcm.chunks_exact(2).all(|p|p == [i32::MIN,2_147_483_392]));
            let calls = src.calls;
            assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),512);
            assert_eq!(calls,src.calls);
            assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),0);
            assert_eq!(zx_sf_seek(d,1000),1);
            assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),24);
            assert_eq!(zx_sf_seek(d,0),1);
            assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),512);
            assert_eq!(zx_sf_seek(d,1024),1);
            assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),0);
            assert_eq!(zx_sf_seek(d,1025),0);
            zx_sf_close(d);
        }
    }
    #[test]
    fn stock_202_end_requires_complete_input_and_exact_nonzero_sample_count() {
        unsafe extern "C" fn sync(_: Handle) -> c_int { 2 }
        unsafe extern "C" fn aborted(_: Handle) -> c_int { 7 }
        unsafe extern "C" fn damaged(d: Handle) -> c_int {
            error(d, 2, *d.cast::<Handle>());
            1
        }
        unsafe {
            for case in 0..7 {
                let mut src = Source::new();
                let d = open(&mut src);
                let mut pcm = [0i32;1024];
                assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),512);
                assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),512);
                let dec = d.cast::<Decoder>();
                (*dec).api.state = sync;
                (*dec).io.pos = (*dec).io.length;
                match case {
                    1 => (*dec).io.pos -= 1,
                    2 => (*dec).io.delivered -= 1,
                    3 => (*dec).io.info.samples = 0,
                    4 => (*dec).api.state = aborted,
                    5 => (*dec).api.single = damaged,
                    6 => (*dec).io.delivered += 1,
                    _ => (),
                }
                let want = if case==0 { 0 } else { -1 };
                assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),want,"case {case}");
                assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),want);
                if case==0 {
                    assert_eq!(zx_sf_seek(d,37),1);
                    assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),512);
                }
                zx_sf_close(d);
            }
        }
    }
    #[test]
    fn malformed_metadata_is_rejected_before_decoder_allocation() {
        unsafe {
            for (index,value) in [(4,3),(8,8),(11,0),(18,255),(42,0),(57,127),(58,255)] {
                let mut src = Source::new();
                if index==11 { src.file[10] = 0; }
                src.file[index]=value;
                assert!(src.input().inspect().is_none());
            }
            let mut src = Source::new();
            src.blocked = true;
            assert!(src.input().inspect().is_none());
            zx_sf_close(ptr::null_mut());
        }
    }
    #[test]
    fn cancellations_and_decoder_errors_never_publish_a_block() {
        unsafe {
            for which in 0..4 {
                let mut src = Source::new();
                let d = open(&mut src);
                let io = ptr::addr_of_mut!((*d.cast::<Decoder>()).io);
                let mut pcm = [0i32;1024];
                match which {
                    0 => src.blocked = true,
                    1 => error(ptr::null_mut(),2,io.cast()),
                    2 => (*io).max_block = 512,
                    _ => (*io).pos += 1, // codec sees end before any frame
                }
                assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),-1);
                assert_eq!(zx_sf_read(d,pcm.as_mut_ptr(),512),-1);
                assert_eq!(zx_sf_seek(d,0),0);
                assert_eq!(pcm,[0;1024]);
                zx_sf_close(d);
            }
        }
    }
}
