// SPDX-License-Identifier: MIT
//! Remix's advisory preset selector, trained solely on synthesized signals.
//! The vocal labels refer to HX timbre presets. This does not identify
//! singers or invoke Sony's AI or any hardware setting.
//! Rebuild model and evaluate with hx_select_train.rs.
#[path = "hx_select_model.rs"]
mod model;
#[cfg(test)]
#[path = "hx_select_tests.rs"]
mod tests;

const N: usize = 256;
const GROUP: usize = 8; // 2048 input frames per descriptor
const WINDOWS: u32 = 8; // ~340–372 ms per inference
pub(crate) type Features = [f32; 11];

pub struct Selector {
    x: [f32; N],
    rate: u32,
    frames: usize,
    mid: f32,
    side: f32,
    side_sum: f32,
    sum: f32,
    dec: f32,
    peak: f32,
    mean: Features,
    windows: u32,
    quiet: u32,
    active: u32,
    previous: f32,
    last: f32,
    slope: f32,
    roughness: f32,
    loudest: f32,
    energy: f32,
    mode: u8,
    candidate: u8,
    misses: u8,
}

impl Selector {
    pub const fn new() -> Self {
        Self {
            x: [0.0; N], rate: 0, frames: 0, mid: 0.0, side: 0.0, sum: 0.0, dec: 0.0,
            side_sum: 0.0, peak: 0.0, mean: [0.0; 11], windows: 0, quiet: 0, active: 0, previous: 0.0, loudest: 0.0, energy: 0.0,
            mode: 0, candidate: 0, misses: 0,
            last: 0.0, slope: 0.0, roughness: 0.0,
        }
    }
    /// 0 no signal, 1 standard, 2 female vocal, 3 male vocal,
    /// 4 percussion, 5 strings. Never applies the setting.
    pub fn mode(&self) -> u32 { self.mode as u32 }

    pub fn step(&mut self, left: f32, right: f32, rate: u32) {
        if let Some(f) = self.observe(left, right, rate) {
            self.consider(recommend(f));
        }
    }

    fn consider(&mut self, next: u8) {
        // Require two agreeing intervals to enter or change a preset.
        if self.mode == 0 { self.mode = 1; }
        if next == self.candidate {
            self.mode = next;
            self.misses = 0;
        } else if next == self.mode {
            self.misses = 0;
        } else {
            self.misses += 1;
            if self.misses >= 2 { self.mode = 1; self.misses = 0; }
        }
        self.candidate = next;
    }

    #[inline]
    pub(crate) fn observe(&mut self, left: f32, right: f32, rate: u32) -> Option<Features> {
        if !matches!(rate, 44100 | 48000) || !(left.abs() <= 1.0 && right.abs() <= 1.0) {
            if self.rate != 0 { *self = Self::new(); }
            return None;
        }
        if self.rate != rate {
            if self.rate != 0 { *self = Self::new(); }
            self.rate = rate;
        }
        let m = (left+right)*0.5;
        let s = (left-right)*0.5;
        // Full-rate curvature retains evidence above the pitch detector's
        // passband and separates breath-like tails from bowed overtones.
        let slope = m-self.last;
        let change = slope-self.slope;
        self.last = m;
        self.slope = slope;
        self.roughness += change*change;
        self.side += s*s;
        self.side_sum += s;
        self.mid += m*m;
        self.sum += m;
        self.dec += m;
        if m.abs() > self.peak { self.peak = m.abs(); }
        self.frames += 1;
        if self.frames % GROUP == 0 {
            self.x[self.frames/GROUP - 1] = self.dec / GROUP as f32;
            self.dec = 0.0;
        }
        if self.frames != N*GROUP { return None; }
        let result = self.finish();
        self.frames = 0;
        self.mid = 0.0;
        self.side = 0.0;
        self.side_sum = 0.0;
        self.sum = 0.0;
        self.peak = 0.0;
        self.roughness = 0.0;
        result
    }

    fn finish(&mut self) -> Option<Features> {
        let dc = self.sum / (N*GROUP) as f32;
        let mut e = 0.0;
        for val in &mut self.x { *val -= dc; e += *val * *val; }
        // Clamp bounded values explicitly. On ARMv7 f32::min/max can call libm.
        let ac = (self.mid - self.sum*dc).clamp(0.0, (N*GROUP) as f32);
        let side = (self.side - self.side_sum*self.side_sum / (N*GROUP) as f32)
            .clamp(0.0, (N*GROUP) as f32);
        if ac + side < 0.0005 || (e < 0.00001 && side < 0.0005 && dc.abs() > 0.001) {
            self.quiet += 1;
            // Hide the recommendation in silence. Keep the pending vote over
            // a short rest so a sparse rhythm can still confirm its class.
            if self.quiet >= 3 { self.mode = 0; }
            if self.quiet >= WINDOWS {
                self.clear_window();
                self.candidate = 0;
                self.misses = 0;
                self.quiet = 0;
                return None;
            }
            if self.windows == 0 { return None; }
            return self.aggregate(None,0.0);
        }
        self.quiet = 0;
        let mut descr = [0.0; 11];
        descr[4] = side / (ac + side + 1e-8);
        if ac >= 0.0005 && e >= 0.00001 {
            let (pitch, strength) = pitch(&self.x, self.rate);
            let mut d1 = 0.0;
            let mut cross = 0.0;
            let mut adjacent = 0.0;
            let mut center = 1e-12;
            for t in 2..N {
                let a = self.x[t] - self.x[t-1];
                let b = self.x[t] + self.x[t-2];
                d1 += a*a;
                adjacent += b*b;
                center += self.x[t-1]*self.x[t-1];
                cross += b*self.x[t-1];
            }
            // Squared sinusoid predictor residual proxy, plus brightness.
            let delta = d1 / e;
            descr[0] = (pitch-190.0)/120.0 * ((strength-0.45)*3.0).clamp(0.0,1.0);
            descr[1] = strength;
            descr[2] = delta;
            descr[3] = 1.0 - (e*GROUP as f32/ac).clamp(0.0,1.0);
            descr[5] = ((adjacent - cross*cross/center)/e).clamp(0.0, 3.0);
            descr[9] = (descr[3] / (delta + 0.01)).clamp(0.0, 2.0);
            descr[10] = self.roughness / ac;
            descr[6] = (self.peak*self.peak*N as f32*GROUP as f32/ac).clamp(0.0,50.0)/16.0;
        }
        self.aggregate(Some(descr),ac)
    }

    fn aggregate(&mut self, descr: Option<Features>, ac: f32) -> Option<Features> {
        if let Some(f) = descr {
            for (a,b) in self.mean.iter_mut().zip(f) { *a += b; }
            self.active += 1;
        }
        if self.windows > 0 { self.mean[8] += (ac - self.previous).abs(); }
        self.previous = ac;
        self.energy += ac;
        if ac > self.loudest { self.loudest = ac; }
        self.windows += 1;
        if self.windows < WINDOWS { return None; }
        let mut result = self.mean;
        for v in &mut result { *v /= self.active as f32; }
        result[7] = self.loudest / (self.energy + 1e-8);
        result[8] = self.mean[8] / (self.energy + 1e-8);
        let enough = self.active >= 3 && self.quiet < 3;
        self.clear_window();
        enough.then_some(result)
    }

    fn clear_window(&mut self) {
        self.mean = [0.0; 11];
        self.windows = 0;
        self.active = 0;
        self.energy = 0.0;
        self.loudest = 0.0;
    }
}

// Normalized autocorrelation of the decimated mid signal. A fixed comparison
// span keeps work bounded. Prefer an earlier local peak over octave errors.
fn pitch(x: &[f32; N], rate: u32) -> (f32,f32) {
    let mut scores = [0.0_f32; 80];
    let mut best = 0.0_f32;
    let mut index = 0;
    let first = rate as usize / GROUP / 440;
    let last = rate as usize / GROUP / 80;
    for lag in first-1..=last+1 {
        let mut dot = 0.0;
        let mut norm = 1e-10;
        for i in (80..N).step_by(2) {
            let a = x[i];
            let b = x[i-lag];
            dot += a*b;
            norm += a*a + b*b;
        }
        scores[lag] = 2.0*dot / norm;
    }
    for i in first..=last {
        if scores[i] >= scores[i-1] && scores[i] >= scores[i+1] && scores[i] > best {
            best = scores[i];
            index = i;
        }
    }
    if index == 0 { return (190.0,0.0); }
    for i in first..index {
        if scores[i] >= scores[i-1] && scores[i] >= scores[i+1] && scores[i] >= best*0.84 {
            index = i;
            break;
        }
    }
    (rate as f32 / (GROUP*index) as f32, best)
}

// Fixed-depth trees make the maximum inference cost known. Every
// specialist needs a clear majority. Nominally pure tones, side-only
// signals and weak periodic evidence for tonal presets fall back.
fn recommend(f: Features) -> u8 {
    if f[4] > 0.7 || f[5] < 0.00008 { return 1; }
    let mut votes = [0_u8;6];
    for tree in &model::FOREST {
        let mut node = 0;
        for _ in 0..6 {
            let (k, cut) = tree.0[node];
            node = 2*node + 1 + (f[k as usize] > cut) as usize;
        }
        votes[tree.1[node-63] as usize] += 1;
    }
    for mode in 2..=5 {
        if votes[mode] < 7 { continue; }
        if mode == 4 && (f[7] < 0.18 || f[8] < 0.42) { return 1; }
        if mode == 5 && f[1] < 0.90 { return 1; }
        if mode != 4 && f[1] < 0.80 { return 1; }
        // The vocal ranges overlap. Avoid a register change on uncertain
        // estimates near the boundary or a conflicting pitch vote.
        if (mode == 2 && f[0] < 0.10) || (mode == 3 && f[0] > -0.10) { return 1; }
        return mode as u8;
    }
    1
}
