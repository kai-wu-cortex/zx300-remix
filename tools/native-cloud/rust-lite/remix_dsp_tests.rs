// SPDX-License-Identifier: MIT
use super::*;
use std::f32::consts::TAU;
fn sine(n:usize, rate:u32,hz:f32)->i16 {
    ((TAU * (n%rate as usize) as f32 * hz / rate as f32).sin()*12000.) as i16
}
#[test]
fn rate_and_format_policy(){
    for rate in [32000,88200,96000,176400,192000,0,u32::MAX] {
        assert_eq!(admit(7,rate,16),0);
    }
    for rate in [44100,48000] {
        assert_eq!(admit(7,rate,16),7);
        assert_eq!(admit(7,rate,32),5);
        assert_eq!(admit(2,rate,32),0);
        assert_eq!(admit(1,rate,24),0);
        assert_eq!(admit(9,rate,16),0);
    }
}
#[test]
fn transparent_and_recommendation_only(){
    let mut input=[i32::MIN,i32::MAX,-1321,4567,0x7fffffab,0];
    let raw=input;
    let mut e=Engine::new();
    for _ in 0..8000 {e.render(&mut input,44100,1);}
    assert_eq!(input,raw);
    let mut wave=[i16::MAX,i16::MIN,0x4567,0];
    let copy=wave;
    e.render(&mut wave,44100,0);
    assert_eq!(wave,copy);
}
#[test]
fn slow_filter_response_and_stereo_isolation(){
    for rate in [44100,48000] {
        for hz in [1000,10000,15000,18000,20000] {
            let mut e=Engine::new();
            let mut p=0.;let mut q=0.;
            for i in 0..rate as usize+100 {
                let x=sine(i,rate,hz as f32);
                let mut data=[x,0];
                e.render(&mut data,rate,4);
                assert_eq!(data[1],0);
                if i>=100 {p+=(x as f64).powi(2);q+=(data[0] as f64).powi(2);}
            }
            let db=10.*(q/p).log10();
            println!("{rate} Hz : {hz} Hz {db:.4} dB");
            if hz==1000 {assert!(db.abs()<0.01);}
            if hz==10000 {assert!((-0.18..0.).contains(&db));}
            if hz==18000 && rate==44100 {assert!((db+3.).abs()<0.02);}
            assert!(db<0.001 && db> -4.2);
        }
    }
}
#[test]
fn reset_and_split_blocks(){
    let mut src=[0i16;4096];
    for (i,s) in src.iter_mut().enumerate(){*s=sine(i/2,44100,5400.);}
    let mut single=src;
    let mut e=Engine::new();e.render(&mut single,44100,7);
    let mut chunks=src;
    let mut other=Engine::new();
    for block in chunks.chunks_mut(74){other.render(block,44100,7);}
    assert_eq!(chunks,single);
    assert_ne!(chunks,src);
    let mut reset=src;
    unsafe {
        let state=&mut e as *mut Engine;
        zx_dsp_reset(state);
        assert_eq!(zx_dsp_block(state,reset.as_mut_ptr().cast(),2048,44100,16,7)&7,7);
        assert_eq!(zx_dsp_block(state,reset.as_mut_ptr().cast(),2049,44100,16,7),0);
        assert_eq!(zx_dsp_block(state,core::ptr::null_mut(),3,44100,16,7),0);
    }
    assert_eq!(reset,single);
}
#[test]
fn silence_and_full_scale(){
    let mut e=Engine::new();
    for _ in 0..1000 {
        let mut s=[0i16;64];e.render(&mut s,48000,7);assert_eq!(s,[0;64]);
    }
    let mut s=[i32::MAX;i32::BITS as usize*2];
    e.render(&mut s,48000,4);
    // A nine-tap FIR settles on frame 8 (16 interleaved samples).
    assert!(s[8..16].iter().all(|&v| v>1_800_000_000));
    assert!(s[16..].iter().all(|&v| v==i32::MAX));
    assert!(std::mem::size_of::<Engine>()<=2048);
    println!("state {} bytes",std::mem::size_of::<Engine>());
}
