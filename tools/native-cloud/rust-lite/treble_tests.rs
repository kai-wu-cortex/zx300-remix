// SPDX-License-Identifier: MIT
use super::*;
use std::f32::consts::TAU;

#[test]
fn held_out_chirps() {
    // Different renderer and test clips from the fit. Frequency sweeps with
    // new phase, amplitude modulation and bass interference. No phase shift
    // or gain fitted on the output. Compare with the unmodified PCM.
    for rate in [44100, 48000] {
        let mut dry = 0.;
        let mut wet = 0.;
        let mut penalty = 0.;
        let mut better = 0;
        for n in 0..24 {
            let mut p = Treble::new();
            let mut phase = n as f32 * 1.73;
            let mut score = 0.;
            for j in 0..8192 {
                let t = j as f32;
                let hz = 5300. + 21. * n as f32 + (850.-n as f32*14.) * t/8192.;
                phase = (phase + TAU*hz/rate as f32) % TAU;
                let amp = (0.08+n as f32*0.005)*(0.8 + 0.2*(t*0.005).sin());
                let x = amp*phase.cos() + 0.17*(TAU*171.*t/rate as f32).sin();
                let target = amp*0.047*(3.*phase + (n as f32 * 0.31).sin()*0.53).cos();
                let (delta, right) = p.step(x,0.);
                assert_eq!(right, 0.);
                dry += f64::from(target*target);
                let err = target - delta;
                wet += f64::from(err*err);
                score += target*target - err*err;
                // Added error when there is NO underlying missing harmonic.
                penalty += f64::from(delta*delta);
            }
            if score > 0. {better += 1;}
        }
        let reduction_db = 10.*(dry/wet).log10();
        let false_dbfs = 10.*(penalty/(8192.*24.)).log10();
        println!("{rate}Hz synthetic chirps {better}/24 improved, missing harmonic error power reduction {reduction_db:.2} dB, spurious residual if that harmonic absent {false_dbfs:.2} dBFS");
        assert!(better >= 16 && reduction_db > 1. && false_dbfs < -32.);
    }
}

#[test]
fn upper_band_veto_and_spectral_leakage() {
    let mut p = Treble::new();
    let mut wet = 0.;
    let mut intact = 0.;
    let mut fundamental = [0., 0.];
    let mut triple = [0., 0.];
    for n in 0..32768 {
        let phase = TAU * ((n * 17) % 128) as f32 / 128.;
        let x = 0.22*phase.sin();
        let (a,b) = p.step(x, x + 0.04*(phase*3.).sin());
        if n < 2048 {continue;}
        wet += a*a;
        intact += b*b;
        fundamental[0] += a*phase.sin();
        fundamental[1] += a*phase.cos();
        triple[0] += a*(3.*phase).sin();
        triple[1] += a*(3.*phase).cos();
    }
    let energy = |v:[f32;2]| v[0]*v[0]+v[1]*v[1];
    let leak = 10.*(energy(fundamental)/energy(triple)).log10();
    let share = 2.*energy(triple)/(wet*30720.);
    println!("steady carrier, intact power {intact:.6}, residual fundamental leakage {leak:.1} dB, third harmonic share {share:.6}");
    assert!(wet > 0.001 && intact == 0. && leak < -35. && share > 0.98);
}

#[test]
fn silence_bounds_reset_and_polarity() {
    let mut p = Treble::new();
    for _ in 0..128 {assert_eq!(p.step(0.,0.), (0.,0.));}
    let mut peak = 0f32;
    for n in 0..65536 {
        let t = n as f32;
        let a = (0.81*t).sin() * ((t / 1024.).sin() * 0.5 + 0.5);
        let x = if n < 8192 && n%333 == 0 {1.} else {a};
        peak = x.abs().max(0.99*peak);
        let (l, r) = p.step(x,-x);
        assert_eq!(l, -r);
        assert!(l.abs() <= 0.02 && l.abs() <= 0.08*peak && (x+l).abs() <= 1.);
    }
    assert_eq!(p.step(f32::NAN,f32::INFINITY),(0.,0.));
    for _ in 0..128 {assert_eq!(p.step(0.,0.),(0.,0.));}
}

#[test]
fn out_of_band_and_sustained_silence() {
    for f in [0., 0.017, 0.06, 0.085, 0.18, 0.21, 0.26, 0.47, 0.5] {
        let mut p = Treble::new();
        let mut energy = 0.;
        for n in 0..4096 {
            let (a,b) = p.step((TAU*f*n as f32).cos()*0.6,0.);
            assert_eq!(b,0.);
            if n > 2048 {energy += a*a;}
        }
        assert!(energy < 1e-7, "f={f}, residual power {energy}");
    }
    let mut p = Treble::new();
    for n in 0..4096 {p.step(0.25*(n as f32*0.82).sin(),0.);}
    for _ in 0..32 {p.step(0.,0.);}
    for _ in 0..500 {assert_eq!(p.step(0.,0.),(0.,0.));}
}

#[test]
fn do_not_infer_arbitrary_phase() {
    // Negative control. With the exact same low band the missing component
    // may equally have either polarity. Average both errors, with no refit.
    let mut p = Treble::new();
    let (mut dry, mut reconstructed) = (0f64, 0f64);
    for n in 0..8192 {
        let a = TAU*((n*17)%128) as f32 / 128.;
        let high = 0.01*(3.*a).cos();
        let (delta,_) = p.step(0.21*a.cos(),0.);
        for expected in [high, -high] {
            dry += f64::from(expected).powi(2);
            reconstructed += f64::from(expected-delta).powi(2);
        }
    }
    let bias = 10.*(reconstructed/dry).log10();
    println!("unknown polarity pair, error power increase {bias:.2} dB");
    assert!(bias > 0. && bias < 6.);
}

#[test]
fn broadband_and_impulse_rejection() {
    let mut p = Treble::new();
    let mut rng = 16201u32;
    let mut largest = 0f32;
    for n in 0..48000 {
        rng = rng.wrapping_mul(1103515245).wrapping_add(12345);
        let noise = (rng as i32) as f32 / 2147483648.;
        let (l,r) = p.step(noise, if n%1024 == 0 { 1. } else {0.});
        largest = largest.max(l.abs()).max(r.abs());
    }
    println!("largest added sample on broadband noise and isolated impulses {largest:.8}");
    assert!(largest <= 0.002);
}

#[test]
fn stereo_cost() {
    let mut p = Treble::new();
    let frames = if cfg!(debug_assertions) {48000} else {4800000};
    let mut data = [0.; 1024];
    for (n,x) in data.iter_mut().enumerate() {
        *x = 0.25*(TAU*n as f32*135./1024.).cos();
    }
    let start = std::time::Instant::now();
    let mut sum = 0.;
    for n in 0..frames {
        let (a,b) = p.step(data[n&1023], data[(n+13)&1023]);
        sum += a.abs()+b.abs();
    }
    let secs = start.elapsed().as_secs_f64();
    assert!(std::hint::black_box(sum) > 1.);
    println!("{} B state, {} B weights, stereo host {:.1} ns/frame, {:.1}x 48kHz realtime",
        std::mem::size_of::<Treble>(), std::mem::size_of_val(&weights::WEIGHTS)+std::mem::size_of_val(&weights::ENVELOPE),
        secs * 1.0e9 / frames as f64, frames as f64/(secs*48000.));
}

#[test]
fn transient_envelope_needs_onset_and_empty_top_band() {
    for intact in [false,true] {
        let mut detector=Attack::EMPTY;
        let top=if intact {0.12} else {0.};
        for k in 1..=64 {detector.observe(0.02,0.1,top,0.002,k&31);}
        if intact {assert_eq!(detector.gain,0.);} else {
            assert!((detector.gain-0.0454).abs()<0.001);
        }
        for k in 1..=4096 {detector.observe(0.02,0.1,top,0.002,k&31);}
        assert_eq!(detector.gain,0.);
    }
}

#[test]
fn reject_unrelated_simultaneous_upper_partial() {
    assert!(std::mem::size_of::<Treble>() < 400);
    for fs in [44100.,48000.] {
        let mut p=Treble::new();
        for n in 0..4096 {
            let t=TAU*n as f32/fs;
            let x=0.5*(5700.*t).sin()+0.2*(11400.*t).sin();
            let (r,_)=p.step(x,0.);
            if n>=128 {assert_eq!(r,0.);}
        }
    }
}
