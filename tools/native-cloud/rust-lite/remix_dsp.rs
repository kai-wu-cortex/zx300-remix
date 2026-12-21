// SPDX-License-Identifier: MIT
#![cfg_attr(not(test), no_std)]
mod hx_select;
mod treble;
mod stock_mp3;
mod stock_flac;
#[cfg(test)]
#[path="remix_dsp_tests.rs"]
mod tests;

// One decoder per process, owned by its audio thread. No allocation,
// system calls, locks, or mutable global state on this path.
#[cfg(not(test))]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    extern "C" {fn abort() -> !;}
    unsafe {abort()}
}
const RECOMMEND:u32=1;
const HARMONIC:u32=2;
const SLOW:u32=4;
fn admit(flags:u32,rate:u32,bits:u32)->u32 {
    if flags>7 || !matches!(rate,44100|48000) { return 0; }
    match bits {
        16 => flags, // MP3 decoder
        32 => flags & !HARMONIC, // FLAC decoder
        _ => 0,
    }
}

// A linear-phase approximation to the DMP-Z1 Slow filter's in-band
// roll-off only. H(f) = 1 - 0.409372 * sin(pi*f/Fs)^8. Align the
// measured -3 dB at 18 kHz / 44.1 kHz; scale by Fs for 48 kHz.
// Symmetric nine-tap FIR with four frames of latency, unity DC gain.
struct Slow([f32;8]);
impl Slow {
    #[inline]
    fn step(&mut self,x:f32)->f32 {
        let d=&mut self.0;
        let correction=(x+d[0])-8.*(d[1]+d[7])+28.*(d[2]+d[6])
                      -56.*(d[3]+d[5])+70.*d[4];
        let v=d[4]-0.0015991095*correction;
        d.copy_within(1..,0);
        d[7]=x;
        v
    }
}

trait Sample: Copy + PartialEq {
    fn normalized(self)->f32;
    fn quantize(self,v:f32)->Self;
}
macro_rules! pcm {
    ($t:ty,$scale:expr) => {
        impl Sample for $t {
            #[inline] fn normalized(self)->f32 {self as f32 * (1.0 / $scale)}
            #[inline] fn quantize(self,v:f32)->Self {
                if self.normalized()==v || !v.is_finite(){return self}
                // Rust float-to-int casts saturate. Round small values
                // symmetrically, including sub-LSB negative residuals.
                (v*$scale + if v<0.0 {-0.5} else {0.5}) as $t
            }
        }
    }
}
pcm!(i16,32768.0);
pcm!(i32,2147483648.0);

pub struct Engine {
    selector:hx_select::Selector,
    high:treble::Treble,
    left:Slow,
    right:Slow,
}
const _: ()=assert!(core::mem::size_of::<Engine>()<=2048 && core::mem::align_of::<Engine>()<=8);
impl Engine {
    fn new()->Self {
        Self{selector:hx_select::Selector::new(),high:treble::Treble::new(),
             left:Slow([0.;8]),right:Slow([0.;8])}
    }
    fn render<S:Sample>(&mut self,pcm:&mut [S],rate:u32,active:u32)->u32 {
        if active==0 {return 0;}
        for frame in pcm.chunks_exact_mut(2) {
            let (mut l,mut r)=(frame[0].normalized(),frame[1].normalized());
            if active&RECOMMEND!=0 { self.selector.step(l,r,rate); }
            if active&HARMONIC!=0 {
                let (a,b)=self.high.step(l,r);
                l+=a;r+=b;
            }
            if active&SLOW!=0 { l=self.left.step(l);r=self.right.step(r); }
            if active&(HARMONIC|SLOW)!=0 {
                frame[0]=frame[0].quantize(l);
                frame[1]=frame[1].quantize(r);
            }
        }
        active | if active&RECOMMEND!=0 { self.selector.mode()<<8 } else {0}
    }
}

/// # Safety
/// The caller supplies 2048 bytes aligned to 8, exclusively owned for
/// one playback session. Invoke before the first block and on every seek.
#[no_mangle]
pub unsafe extern "C" fn zx_dsp_reset(state:*mut Engine){
    if !state.is_null() && state.is_aligned(){unsafe{state.write(Engine::new())}}
}

/// # Safety
/// State was initialized by zx_dsp_reset. The PCM pointer must be writable
/// for 2*frames contiguous i16 (MP3) or i32 (FLAC) values, disjoint from
/// state. Rate, format and flags are immutable until the next reset.
#[no_mangle]
pub unsafe extern "C" fn zx_dsp_block(state:*mut Engine,pcm:*mut u8,frames:u32,
                                      rate:u32,bits:u32,flags:u32)->u32 {
    let active=admit(flags,rate,bits);
    if active==0 || frames==0 || frames>2048 || state.is_null() || !state.is_aligned()
        || pcm.is_null() || pcm as usize % (bits as usize/8)!=0 {return 0}
    let n=frames as usize*2;
    unsafe {
        if bits==16 {
            (*state).render(core::slice::from_raw_parts_mut(pcm.cast::<i16>(),n),rate,active)
        } else {
            (*state).render(core::slice::from_raw_parts_mut(pcm.cast::<i32>(),n),rate,active)
        }
    }
}
