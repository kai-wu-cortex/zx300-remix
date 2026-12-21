// SPDX-License-Identifier: MIT
use super::*;

#[test]
fn empty_invalid_and_discontinuity() {
    let mut s = Selector::new();
    assert!(core::mem::size_of::<Selector>() < 1580);
    for _ in 0..65536 { s.step(0.0, 0.0, 48000); }
    assert_eq!(s.mode(), 0);
    for rate in [44100,48000] {
        for i in 0..65536 {
            let x = 0.25 * (i as f32 * 900.0 * core::f32::consts::TAU / rate as f32).sin();
            s.step(x, x, rate);
        }
        assert_eq!(s.mode(), 1, "test tone should not get a specialist preset");
        s.step(0.0,0.0,92160);
        assert_eq!(s.mode(), 0);
    }
    for _ in 0..65536 { s.step(0.7,0.7,44100); }
    assert_eq!(s.mode(), 0, "DC");
    for _ in 0..65536 { s.step(0.5,-0.5,44100); }
    assert_eq!(s.mode(), 0, "side DC");
    for i in 0..65536 {
        let x = (i as f32 * 0.02).sin();
        s.step(x,-x,44100);
    }
    assert_eq!(s.mode(), 1, "side-only audio");
    s.step(f32::NAN,0.0,44100);
    assert_eq!(s.mode(), 0);
    for _ in 0..65536 { s.step(f32::INFINITY, -2.0,48000); }
    assert_eq!(s.mode(), 0);
}

#[test]
fn hold_then_release() {
    let mut s = Selector::new();
    s.consider(2);
    assert_eq!(s.mode(), 1);
    s.consider(2);
    assert_eq!(s.mode(), 2);
    s.consider(3);
    assert_eq!(s.mode(), 2);
    s.consider(4);
    assert_eq!(s.mode(), 1);
    s.consider(4);
    assert_eq!(s.mode(), 4);
    s.consider(1);
    s.consider(1);
    assert_eq!(s.mode(), 1);
    s.consider(3);
    s.consider(3);
    assert_eq!(s.mode(), 3);
    for _ in 0..8192 { s.step(0.0,0.0,44100); }
    assert_eq!(s.mode(), 0);
}

#[test]
fn seeded_percussion_and_constant_noise() {
    for rate in [44100,48000] {
        let mut s = Selector::new();
        let mut state=975u32;
        for i in 0..rate*2 {
            state=state.wrapping_mul(1664525).wrapping_add(1013904223);
            let e = (-55.0 * (i % (rate / 7)) as f32 / rate as f32).exp();
            let x = (state as i32 as f32 * 3.0e-10)*e;
            s.step(x,x,rate);
        }
        assert_eq!(s.mode(),4, "pulsed noise, rate {rate}");
        for _ in 0..rate*2 {
            state=state.wrapping_mul(1664525).wrapping_add(1013904223);
            let x = state as i32 as f32 * 3.0e-10;
            s.step(x,x,rate);
        }
        assert_eq!(s.mode(),1,"steady white noise");
        s.step(0.0,0.0,92100-rate);
        assert_eq!(s.mode(),0);
    }
}

#[test]
fn long_decay_kit_and_short_rests() {
    for rate in [44100,48000] {
        let mut s=Selector::new();
        let mut rng=2667u32;
        let mut hits=0;
        for i in 0..rate*5 {
            rng=rng.wrapping_mul(1664525).wrapping_add(1013904223);
            let step=rate/4;
            let phase=(i%step) as f32/rate as f32;
            let white=rng as i32 as f32 * 4e-10;
            let tone=(std::f32::consts::TAU*83.0*phase).sin();
            let x=match i/step%3 {
                0=>0.55*tone*(-18.0*phase).exp()+0.3*white*(-115.0*phase).exp(),
                1=>0.35*white*(-69.0*phase).exp(),
                _=>0.48*white*(-23.0*phase).exp(),
            };
            s.step(x,x,rate);
            if i>=rate && s.mode()==4 {hits+=1;}
        }
        assert!(hits>rate*2,"kit at {rate} Hz scored {hits}");
        for _ in 0..16384 {s.step(0.0,0.0,rate);}
        assert_eq!(s.mode(),0);
    }
}
