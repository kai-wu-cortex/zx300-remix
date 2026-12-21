// SPDX-License-Identifier: MIT
//! ZX300 2.02 factory MP3 codec. Caller verifies the system library hash
//! before constructing a context. No raw addresses or Sony queue objects.
use core::ffi::{c_int, c_void};
use core::ptr;

const INPUT:usize=4096;
const WORDS:usize=2304;
const WORK:usize=0x3f8c;
const SCRATCH:usize=0x7b4;
const RATES:[u32;9]=[44100,48000,32000,22050,24000,16000,11025,12000,8000];
type Init=unsafe extern "C" fn(*mut u8,*mut u8)->*mut u8;
type Decode=unsafe extern "C" fn(*mut u8,*mut i16,*const u8,i32,*const u8)->i32;
#[cfg(target_os="linux")]
type Sizes=unsafe extern "C" fn(*mut i32,*mut i32,*mut i32,*mut i32);
#[cfg(target_os="linux")]
type Version=unsafe extern "C" fn()->u32;

#[repr(C,align(8))]
struct Storage {
    work:[u8;WORK],
    scratch:[u8;SCRATCH],
    ring:[u8;INPUT],
    pcm:[i16;WORDS],
}
#[repr(C)]
struct Engine {
    buf:Storage,
    lib:*mut c_void,
    init:Init,
    decode:Decode,
}
fn report(header:&[u8],rate:u32,channels:u32)->Option<usize>{
    let index=u16::from_le_bytes(header[..2].try_into().ok()?);
    let actual=u16::from_le_bytes(header[2..4].try_into().ok()?) as u32;
    let samples=u32::from_le_bytes(header[4..8].try_into().ok()?);
    if samples==0{return Some(0);}
    if RATES.get(index as usize)!=Some(&rate)||actual!=channels||!(1..=2).contains(&channels)||
        samples>if rate>=32000{1152}else{576}{return None;}
    Some(samples as usize)
}
#[cfg(target_os="linux")]
extern "C" {
    fn dlopen(name:*const u8,flags:i32)->*mut c_void;
    fn dlsym(h:*mut c_void,s:*const u8)->*mut c_void;
    fn dlclose(h:*mut c_void)->c_int;
    fn calloc(n:usize,size:usize)->*mut c_void;
    fn free(p:*mut c_void);
}
#[cfg(target_os="linux")]
#[no_mangle]
pub unsafe extern "C" fn zx_stock_mp3_new()->*mut c_void{
    let lib=dlopen(b"/system/lib/libMtkOmxMp3Dec.so\0".as_ptr(),2);
    if lib.is_null(){return ptr::null_mut();}
    macro_rules! get {
        ($s:literal,$t:ty)=>{{
            let p=dlsym(lib,concat!($s,"\0").as_ptr());
            if p.is_null(){dlclose(lib);return ptr::null_mut();}
            core::mem::transmute::<*mut c_void,$t>(p)
        }}
    }
    let version=get!("MP3Dec_GetVersion",Version);
    let sizes=get!("MP3Dec_GetMemSize",Sizes);
    let init=get!("MP3Dec_Init",Init);
    let decode=get!("MP3Dec_Decode",Decode);
    let (mut a,mut b,mut c,mut d)=(0,0,0,0);
    sizes(&mut a,&mut b,&mut c,&mut d);
    if version()!=0x82000006||[a,b,c,d]!=[INPUT as i32,2*WORDS as i32,WORK as i32,SCRATCH as i32]{
        dlclose(lib);return ptr::null_mut();
    }
    let h=calloc(1,core::mem::size_of::<Engine>()) as *mut Engine;
    if h.is_null(){dlclose(lib);return ptr::null_mut();}
    ptr::addr_of_mut!((*h).lib).write(lib);
    ptr::addr_of_mut!((*h).init).write(init);
    ptr::addr_of_mut!((*h).decode).write(decode);
    if zx_stock_mp3_reset(h.cast())==0{zx_stock_mp3_delete(h.cast());return ptr::null_mut();}
    h.cast()
}
#[no_mangle]
pub unsafe extern "C" fn zx_stock_mp3_reset(h:*mut c_void)->c_int{
    let e=h.cast::<Engine>();
    if e.is_null(){return 0;}
    // Init retains pointers to work and scratch across decode calls. Never
    // create a Rust reference spanning either buffer while the codec runs.
    let b=ptr::addr_of_mut!((*e).buf);
    ptr::write_bytes(b,0,1);
    let work=ptr::addr_of_mut!((*b).work).cast::<u8>();
    let scratch=ptr::addr_of_mut!((*b).scratch).cast::<u8>();
    (((*e).init)(work,scratch)==work) as c_int
}
/// The input starts at a checked frame boundary. The decoder receives a
/// private ring with only published bytes. Return bytes consumed separately
/// from PCM frame count (a reservoir warm-up can consume but emit nothing).
#[no_mangle]
pub unsafe extern "C" fn zx_stock_mp3_read(h:*mut c_void,src:*const u8,len:usize,
    rate:u32,channels:u32,pcm:*mut i16,capacity:usize,consumed:*mut u32)->i32{
    let e=h.cast::<Engine>();
    if e.is_null()||src.is_null()||pcm.is_null()||consumed.is_null()||len<4||capacity<WORDS||
       !RATES.contains(&rate)||!(1..=2).contains(&channels){return -1;}
    let n=len.min(INPUT);
    let b=ptr::addr_of_mut!((*e).buf);
    let p=ptr::addr_of_mut!((*b).ring).cast::<u8>();
    let out=ptr::addr_of_mut!((*b).pcm).cast::<i16>();
    let work=ptr::addr_of_mut!((*b).work).cast::<u8>();
    ptr::copy_nonoverlapping(src,p,n);
    ptr::write_bytes(p.add(n),0,INPUT-n);
    ptr::write_bytes(out,0,WORDS);
    let count=((*e).decode)(work,out,p,n as i32,p);
    if count<=0||count as usize>n{return -1;}
    let header=ptr::read_unaligned(work.cast::<[u8;8]>());
    let Some(frames)=report(&header,rate,channels) else{return -1};
    ptr::copy_nonoverlapping(out,pcm,frames*channels as usize);
    *consumed=count as u32;
    frames as i32
}
#[cfg(target_os="linux")]
#[no_mangle]
pub unsafe extern "C" fn zx_stock_mp3_delete(h:*mut c_void){
    if h.is_null(){return;}
    let lib=(*h.cast::<Engine>()).lib;
    free(h);dlclose(lib);
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn bounded_format(){
        let mut h=[0,0,2,0,128,4,0,0];
        assert_eq!(report(&h,44100,2),Some(1152));
        assert_eq!(report(&h,48000,2),None);
        assert_eq!(report(&h,44100,1),None);
        h[0]=3;
        assert_eq!(report(&h,22050,2),None);
        h[4]=64;h[5]=2;
        assert_eq!(report(&h,22050,2),Some(576));
        h[0]=255;assert_eq!(report(&h,44100,2),None);
    }
    unsafe extern "C" fn init(p:*mut u8,_:*mut u8)->*mut u8{p}
    unsafe extern "C" fn decode(w:*mut u8,x:*mut i16,p:*const u8,n:i32,_:*const u8)->i32{
        if n!=417||*p.add(417)!=0{return -2;}
        *w.add(2)=2;*w.add(4)=2;*x=189;n
    }
    #[test]
    fn private_ring_and_reset(){
        let mut e=Engine{buf:unsafe{core::mem::zeroed()},lib:ptr::null_mut(),init,decode};
        let h=(&mut e as *mut Engine).cast();
        let mut n=0;
        let mut pcm=[0i16;2304];
        let b=[1u8;500];
        unsafe {
            assert_eq!(zx_stock_mp3_reset(h),1);
            e.buf.ring.fill(42);
            assert_eq!(zx_stock_mp3_read(h,b.as_ptr(),417,44100,2,pcm.as_mut_ptr(),2304,&mut n),2);
            assert_eq!((pcm[0],n),(189,417));
            assert_eq!(zx_stock_mp3_read(h,b.as_ptr(),418,44100,2,pcm.as_mut_ptr(),2304,&mut n),-1);
            assert_eq!(zx_stock_mp3_read(h,b.as_ptr(),417,44100,2,pcm.as_mut_ptr(),64,&mut n),-1);
            assert_eq!(zx_stock_mp3_reset(h),1);assert_eq!(e.buf.work[4],0);
        }
    }
}
