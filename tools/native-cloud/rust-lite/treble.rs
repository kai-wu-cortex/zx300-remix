// SPDX-License-Identifier: MIT
//! Experimental residual for band-limited, 44.1/48 kHz decoded music.
//! A harmonic predictor and a separately fitted attack envelope. No delay
//! on the dry path. The envelope branch models energy only, not phase.
//! For the training distribution and its limitations see treble_train.rs.
#[path = "treble_weights.rs"]
mod weights;

// Real, imaginary parts of a 32-sample Hann projection at Fs/8. Pair samples
// around the centre. The outer two taps are zero. Scale a unit sinusoid to one.
const I: [f32; 16] = [
    0.0625, 0.043769585, 0., -0.040470142, -0.05334709, -0.03437357, 0.,
    0.026408015, 0.03125, 0.01778616, 0., -0.009820603, -0.009152913,
    -0.0037240307, 0., 0.0004245893,
];
const Q: [f32; 16] = [
    0., 0.043769585, 0.060121235, 0.040470142, 0., -0.03437357, -0.043208856,
    -0.026408015, 0., 0.01778616, 0.019291142, 0.009820603, 0.,
    -0.0037240307, -0.0023787646, -0.0004245893,
];
// Hamming high pass at 0.36 Fs. Used for veto only, never on the dry signal.
const HIGH: [f32; 9] = [
    0.28, -0.23667403, 0.13527261, -0.036600564, -0.015818987,
    0.022036713, -0.009618438, 0.00065550255, 0.002178981,
];

// Real Hann projection at Fs/4. Every odd tap is zero.
const UPPER: [f32; 8] = [0.0625, -0.060121235, 0.05334709, -0.043208856,
    0.03125, -0.019291142, 0.009152913, -0.0023787646];
// Separate veto above the common MP3 transition band.
const TOP: [f32; 9] = [0.18, -0.16458677, 0.12460541, -0.075374536, 0.03311037,
    -0.007160162, -0.0028330323, 0.0038125624, -0.0031267174];

#[derive(Clone, Copy)]
struct Attack {
    base: f32, upper: f32, existing: f32, flux: f32,
    slow: f32, gain: f32, delta: f32,
    ambiguous: bool,
}

impl Attack {
    const EMPTY: Self = Self {
        base:0., upper:0., existing:0., flux:0., slow:0., gain:0., delta:0.,
        ambiguous: true,
    };

    fn observe(&mut self, base: f32, upper: f32, existing: f32, change: f32, pos: usize) {
        self.gain = (self.gain + self.delta).clamp(0., 0.08);
        self.base += base;
        self.upper += upper * upper;
        self.existing += existing * existing;
        self.flux += change.abs();
        if pos != 0 {return;}
        // Require changing energy across two bands and little observed
        // treble. Narrow, stationary and already bright signals pass dry.
        let mut target = 0.;
        let b = self.base * 0.5;
        // Two comparably strong partials do not imply a third. Only allow
        // the coherent branch when the upper input band is nearly empty.
        self.ambiguous = self.upper > 0.015*b;
        if b > 0.00003 && self.upper > 0.35*b && self.upper < 8.*b
            && self.upper > self.slow * 1.6 && self.flux > 0.065*b
            && self.existing < 0.055*self.upper {
            let slope = self.upper / (self.upper+b);
            let [bias,weight] = weights::ENVELOPE;
            target = (bias + weight*slope).clamp(0., 0.08);
        }
        self.slow += (self.upper-self.slow) * (1./64.);
        if self.slow < 1e-16 {self.slow = 0.;}
        if self.gain < 1e-6 {self.gain = 0.;}
        self.delta = (target - self.gain) * (1./32.);
        self.base=0.; self.upper=0.; self.existing=0.; self.flux=0.;
    }
}

#[derive(Clone, Copy)]
struct Channel {
    samples: [f32; 32],
    pos: usize,
    i: f32,
    q: f32,
    high_power: f32,
    peak: f32,
    stable: u8,
    attack: Attack,
}

pub(crate) struct Features {
    pub(crate) pitch: f32,
    pub(crate) carrier: [f32; 2],
}

impl Channel {
    const EMPTY: Self = Self {
        samples: [0.; 32], pos: 0, i: 0., q: 0., high_power: 0., peak: 0., stable: 0,
        attack: Attack::EMPTY,
    };

    fn features(&mut self, x: f32) -> Option<Features> {
        if !x.is_finite() || x.abs() > 1.0 {
            *self = Self::EMPTY;
            return None;
        }
        let p = (self.pos + 1) & 31;
        self.pos = p;
        self.samples[p] = x;
        // Explicit finite comparisons avoid calling libm fminf/fmaxf for
        // every frame on the Cortex-A7 hard-float target.
        self.peak *= 0.99;
        if x.abs() > self.peak { self.peak = x.abs(); }
        if self.peak < 1e-6 {
            self.peak = 0.;
        }
        let m = p + 16;
        let mut i = self.samples[m & 31] * I[0];
        let mut q = 0.;
        let mut high = self.samples[m & 31] * HIGH[0];
        let mut upper = self.samples[m & 31] * UPPER[0];
        let mut top = self.samples[m & 31] * TOP[0];
        for j in 1..16 {
            let older = self.samples[(m - j) & 31];
            let newer = self.samples[(m + j) & 31];
            i += (older + newer) * I[j];
            q += (older - newer) * Q[j];
            if j < HIGH.len() {
                high += (older + newer) * HIGH[j];
                top += (older + newer) * TOP[j];
            }
            if j & 1 == 0 {
                upper += (older + newer) * UPPER[j/2];
            }
        }
        self.high_power += (high * high - self.high_power) * (1. / 128.);
        if self.high_power < 1e-18 {
            self.high_power = 0.;
        }
        let dot = i*self.i + q*self.q;
        let power = (i*i + q*q + self.i*self.i + self.q*self.q) * 0.5;
        let now = i*i + q*q;
        self.attack.observe(now, upper, top, now - (self.i*self.i + self.q*self.q), p);
        self.i = i;
        self.q = q;
        // Avoid dividing by a tiny power, or adding to existing treble.
        if power < 1e-8 || self.high_power * 5000. >= power {
            self.stable = 0;
            return None;
        }
        let inverse = 1. / power;
        // Consecutive complex projections estimate cos(2*pi*f/Fs). Fade
        // before tripling would fold over Nyquist. Limit extrapolation.
        let pitch = (dot * inverse - 0.66) * 10.;
        if pitch.abs() >= 1. {
            self.stable = 0;
            return None;
        }
        // One impulse can ring in the projection for up to 31 frames.
        // Require a longer run, then fade in over another 32 samples.
        self.stable = (self.stable + 1).min(64);
        if self.stable <= 32 {
            return None;
        }
        let fade = ((1. - pitch.abs()) * 6.).clamp(0., 1.);
        let gate = (1. - self.high_power * 5000. * inverse).clamp(0., 1.);
        let scale = gate * fade * inverse * (f32::from(self.stable - 32) / 32.);
        Some(Features {
            pitch,
            carrier: [i * (i*i - 3.*q*q) * scale, q * (3.*i*i - q*q) * scale],
        })
    }

    #[inline]
    fn harmonic(f: Features) -> f32 {
        // Learned readout on Chebyshev features. The carrier encodes phase
        // and level, the pitch branch learns time alignment and gain.
        let mut sum = 0.;
        let (mut a, mut b) = (1., f.pitch);
        for w in &weights::WEIGHTS {
            sum += a * (w[0]*f.carrier[0] + w[1]*f.carrier[1]);
            (a,b) = (b, 2.*f.pitch*b - a);
        }
        sum
    }

    fn step(&mut self, x: f32) -> f32 {
        let f = self.features(x);
        if self.peak == 0. {return 0.;}
        // Fold the Hann band around Fs/4. Apply the predicted envelope
        // without assuming the phase of the missing percussion waveform.
        let sum = match f {
            Some(frame) if !self.attack.ambiguous => Self::harmonic(frame),
            _ => self.attack.gain * if self.pos & 1 == 0 {self.i} else {-self.i},
        };
        let mut cap = self.peak * 0.08;
        if cap > 0.02 { cap = 0.02; }
        if cap > 1. - x.abs() { cap = 1. - x.abs(); }
        if sum > cap { cap } else if sum < -cap { -cap } else { sum }
    }
}

pub struct Treble {
    channels: [Channel; 2],
}

impl Treble {
    /// Start with a fresh instance at a new track, discontinuity or rate.
    pub const fn new() -> Self {
        Self { channels: [Channel::EMPTY; 2] }
    }

    /// Normalized stereo in, additive residual only out. Never changes rate.
    #[inline]
    pub fn step(&mut self, left: f32, right: f32) -> (f32, f32) {
        (self.channels[0].step(left), self.channels[1].step(right))
    }

    /// Same front end for the standalone offline fitter.
    #[cfg(treble_fit)]
    pub(crate) fn features(&mut self, x: f32) -> Option<Features> {
        self.channels[0].features(x)
    }
}

#[cfg(test)]
#[path = "treble_tests.rs"]
mod tests;
