// SPDX-License-Identifier: MIT
// ZX300 Number Merge: packed board (4 bits per cell), scalar Rust game rules.
#![cfg_attr(not(test), no_std)]
#[cfg(not(test))]
#[panic_handler]
fn panic(_info: &core::panic::PanicInfo<'_>) -> ! {
    #[cfg(target_arch="wasm32")]
    core::arch::wasm32::unreachable();
    #[cfg(not(target_arch="wasm32"))]
    loop {}
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Board { lo: u32, hi: u32 }
impl Board {
    #[inline(always)]
    fn get(self, i: u32) -> u32 {
        let v = if i < 8 { self.lo } else { self.hi };
        (v >> ((i & 7) * 4)) & 15
    }
    #[inline(always)]
    fn put(&mut self, i: u32, v: u32) {
        let sh = (i & 7) * 4;
        if i < 8 { self.lo = (self.lo & !(15 << sh)) | ((v & 15) << sh); }
        else { self.hi = (self.hi & !(15 << sh)) | ((v & 15) << sh); }
    }
}
// Each row oriented toward the swipe: 0 left, 1 right, 2 up, 3 down.
#[inline(always)]
fn index(d: u32, line: u32, k: u32) -> u32 {
    match d & 3 { 0 => line*4+k, 1 => line*4+3-k,
        2 => k*4+line, _ => (3-k)*4+line }
}
#[inline(always)]
fn slide(b: Board, dir: u32) -> (Board, u32) {
    let mut o = Board {lo:0,hi:0};
    let mut gain = 0u32;
    let mut line = 0;
    while line < 4 {
        let mut k = 0;
        let mut dest = 0;
        let mut pending = 0;
        while k < 4 {
            let x = b.get(index(dir,line,k));
            if x != 0 {
                if pending == 0 { pending = x; }
                else if pending == x && x < 15 {
                    let v = x+1;
                    o.put(index(dir,line,dest),v);
                    gain += 1u32 << v;
                    dest += 1; pending = 0;
                } else {
                    o.put(index(dir,line,dest),pending);
                    dest += 1; pending = x;
                }
            }
            k += 1;
        }
        if pending != 0 { o.put(index(dir,line,dest),pending); }
        line += 1;
    }
    (o,gain)
}
#[inline(always)]
fn random(mut s: u32) -> u32 {
    if s == 0 { s=0x6d2b79f5; }
    s ^= s << 13; s ^= s >> 17; s ^= s << 5; s
}
#[inline(always)]
fn spawn(b: Board, seed: u32) -> Board {
    let mut count=0;
    let mut i=0;
    while i<16 { if b.get(i)==0 {count+=1;} i+=1; }
    if count==0 {return b;}
    let mut n = random(seed) % count;
    let v = if random(random(seed)) % 10 == 0 {2} else {1};
    let mut o=b;
    i=0;
    while i<16 {
        if b.get(i)==0 {
            if n==0 {o.put(i,v);break;}
            n-=1;
        }
        i+=1;
    }
    o
}
#[no_mangle] pub extern "C" fn shift_lo(lo:u32,hi:u32,d:u32)->u32 {slide(Board{lo,hi},d).0.lo}
#[no_mangle] pub extern "C" fn shift_hi(lo:u32,hi:u32,d:u32)->u32 {slide(Board{lo,hi},d).0.hi}
#[no_mangle] pub extern "C" fn shift_gain(lo:u32,hi:u32,d:u32)->u32 {slide(Board{lo,hi},d).1}
#[no_mangle] pub extern "C" fn spawn_lo(lo:u32,hi:u32,s:u32)->u32 {spawn(Board{lo,hi},s).lo}
#[no_mangle] pub extern "C" fn spawn_hi(lo:u32,hi:u32,s:u32)->u32 {spawn(Board{lo,hi},s).hi}
#[no_mangle] pub extern "C" fn next_seed(s:u32)->u32 {random(random(s))}
#[no_mangle] pub extern "C" fn cell(lo:u32,hi:u32,i:u32)->u32 {Board{lo,hi}.get(i&15)}
#[no_mangle] pub extern "C" fn is_over(lo:u32,hi:u32)->u32 {
    let b=Board{lo,hi};
    let mut d=0;
    while d<4 { if slide(b,d).0!=b {return 0;} d+=1; } 1
}
#[no_mangle] pub extern "C" fn max_exp(lo:u32,hi:u32)->u32 {
    let b=Board{lo,hi}; let mut m=0; let mut i=0;
    while i<16 {let v=b.get(i); if v>m {m=v;} i+=1;} m
}
#[cfg(test)]
mod tests {
    use super::*;
    fn pack(a:[u32;16])->Board {let mut b=Board{lo:0,hi:0};for i in 0..16{b.put(i,a[i as usize]);}b}
    fn unpack(b:Board)->[u32;16] {let mut a=[0;16];for i in 0..16{a[i as usize]=b.get(i);}a}
    #[test] fn pair_once() {
        let b=pack([1,1,1,1, 1,1,2,0, 1,0,1,2, 0,0,0,0]);
        let (o,s)=slide(b,0);
        assert_eq!(unpack(o),[2,2,0,0, 2,2,0,0, 2,2,0,0, 0,0,0,0]);assert_eq!(s,16);
    }
    #[test] fn directions() {
        let b=pack([0,1,0,0,0,1,0,0,0,0,0,0,0,0,0,0]);
        assert_eq!(slide(b,2).0.get(1),2);
        assert_eq!(slide(b,3).0.get(13),2);
        assert_eq!(slide(b,1).0.get(3),1);
    }
    #[test] fn game_over_and_spawn() {
        let b=pack([1,2,1,2,2,1,2,1,1,2,1,2,2,1,2,1]);
        assert_eq!(is_over(b.lo,b.hi),1);
        assert_eq!(spawn(b,42),b);
        let s=spawn(Board{lo:0,hi:0},42);
        assert_eq!((0..16).filter(|i|s.get(*i)!=0).count(),1);
        assert!(max_exp(s.lo,s.hi)<=2);
        assert_eq!(is_over(s.lo,s.hi),0);
    }
    #[test] fn maximum_saturates_without_wrap() {
        let b=pack([15,15,0,0,0,0,0,0,0,0,0,0,0,0,0,0]);
        assert_eq!(slide(b,0).0,b);
    }
}
