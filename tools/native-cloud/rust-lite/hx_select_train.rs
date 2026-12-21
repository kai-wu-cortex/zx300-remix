// SPDX-License-Identifier: MIT
//! rustc -O --edition=2021 hx_select_train.rs -o hx_train
//! hx_train train hx_select_model.rs
//! Recompile and use evaluate, challenge and holdout for the three sets.
//! Host only. Generates waveforms, never reads music or player state.
#[path = "hx_select.rs"]
mod hx;
use hx::{ Features, Selector};
use std::fmt::Write;
use std::f32::consts::TAU;

struct Rng(u32);
impl Rng {
    fn range(&mut self, lo:f32, hi:f32) -> f32 {
        self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
        lo + ((self.0>>8) as f32 * (1.0 / 16777216.0))*(hi-lo)
    }
}

fn simulate(class:u8, rate:u32, seed:u32, validation:bool) -> (Vec<Features>,u32) {
    let mut rng=Rng(seed);
    let category=seed%4;
    let f0=match class {
        2 => rng.range(200.0,330.0),
        3 => rng.range(90.0,165.0),
        5 => rng.range(125.0,415.0),
        _ => rng.range(65.0,460.0)
    };
    let formant1=rng.range(450.0,815.0);
    let formant2=rng.range(1150.0,2400.0);
    let pan=rng.range(-0.20,0.20);
    let vib=rng.range(3.7,6.3);
    let depth=rng.range(0.003,0.018);
    let speed=rng.range(4.3,9.4);
    let decay=rng.range(31.0,78.0);
    let noise=rng.range(0.0005,0.006);
    let gain=rng.range(0.035,0.66);
    let mut phase=rng.range(0.0,TAU);
    let background=if validation {rng.range(0.01,0.06)} else {rng.range(0.0,0.02)};
    let mut harmonic=[0.0;12];
    for (i,w) in harmonic.iter_mut().enumerate() {
        let k=(i+1) as f32;
        let delta1=(k*f0-formant1)/190.0;
        let delta2=(k*f0-formant2)/240.0;
        *w=if class==5 {
            rng.range(0.65,1.05)/k.powf(0.83)
        }else{
            (0.38/(k*k)+0.58/(1.0+delta1*delta1)+0.22/(1.0+delta2*delta2))/k.sqrt()
        };
    }
    let mut result=Vec::new();
    let mut s=Selector::new();
    let mut m=Selector::new();
    let mut bass=0.0_f32;
    for i in 0..65536 {
        let t=i as f32/rate as f32;
        let pitch=f0*(1.0+depth*(TAU*vib*t).sin());
        phase=(phase+pitch*TAU/rate as f32)%TAU;
        let white=rng.range(-1.0,1.0);
        bass+=0.05*(white-bass);
        let chord=(phase*2.0).sin()*0.22+(TAU*1.48*f0*t).sin()*0.20;
        let a=match class {
            1 => match category {
                0 => white*0.52,
                1 => chord + 0.21*(TAU*1.27*f0*t).sin(),
                2 => phase.sin()*0.6,
                _ => bass*0.55+white*0.08,
            },
            4 => {
                let gate=(-decay*(t*speed).fract()/speed).exp();
                gate * match category {
                    0 => white*0.70,
                    1 => white*0.27 + 0.40*phase.sin(),
                    2 => white*0.48 + 0.06*phase.sin(),
                    _ => bass*0.45 + 0.24*white
                }
            },
            _ => {
                let mut base=0.0;
                let (sine,cos)=phase.sin_cos();
                let (mut prev,mut cur)=(0.0,sine);
                for &w in &harmonic {
                    base+=w*cur;
                    (prev,cur)=(cur,2.0*cos*cur-prev);
                }
                let env=if class==5 {0.88+0.08*(TAU*2.1*t).sin()}
                    else{0.68+0.30*(TAU*0.65*speed*t).sin()};
                base*env*0.35
            }
        };
        let m1=a+white*noise+background*(172.0*TAU*t).sin();
        let l=(gain*(m1*(1.0+pan)+background*chord)).clamp(-1.0,1.0);
        let r=(gain*(m1*(1.0-pan)-background*chord)).clamp(-1.0,1.0);
        if let Some(f)=s.observe(l,r,rate) {result.push(f);}
        if validation { m.step(l,r,rate); }
    }
    (result,m.mode())
}

// Broader training population. Each clip changes articulation, note length,
// pitch, overtone slope, pan, accompaniment and dynamics.
fn varied(class:u8,rate:u32,seed:u32,challenge:bool)->(Vec<Features>,u32) {
    poly(class,rate,seed,challenge,false)
}

fn poly(class:u8,rate:u32,seed:u32,challenge:bool,augment:bool)->(Vec<Features>,u32) {
    let mut random=Rng(seed);
    let sample_rate=rate as f32;
    let holdout=augment && challenge;
    let beat=if holdout {random.range(0.14,0.39)} else {random.range(0.115,0.36)};
    let detune=random.range(0.001,0.014);
    let vocal1=random.range(280.,840.);
    let vocal2=random.range(790.,2500.);
    let pan=random.range(-0.31,0.31);
    let rough=random.range(0.002,0.030);
    let fade=random.range(10.,52.);
    let gain=random.range(0.04,0.73);
    let shape=random.range(0.6,1.45);
    // Add variation independently across registers. No coupling between
    // oscillator brightness and background level in this extra population.
    let mut controls=Rng(seed ^ 0xa4673312);
    let tilt=controls.range(0.58,1.45);
    let odd=controls.range(0.20,1.22);
    let spread=controls.range(42.0,193.0);
    let saw=controls.range(0.0,1.0);
    let underlay=controls.range(0.001,0.044);
    let color=controls.range(1.12,2.49);
    let mut phase=0.0;
    let mut phase2=0.0;
    let mut pitch=220.0;
    let mut blend=0.0;
    let mut harmonic=[0.0;26];
    let mut prev=0;
    let mut last=0.0;
    let mut s=Selector::new();
    let mut m=Selector::new();
    let mut results=Vec::new();
    for i in 0..65536 {
        let t=i as f32/sample_rate;
        let k=(t/beat) as u32;
        let note=(t/beat).fract()*beat;
        if i==0||prev!=k/3 {
            prev=k/3;
            pitch=match class{
                2=>random.range(202.,427.),3=>random.range(81.,190.),
                _=>random.range(98.,610.),
            };
            blend=random.range(0.1,0.92);
            for (j,w) in harmonic.iter_mut().enumerate(){
                let h=(j+1) as f32;
                let f=h*pitch;
                // The holdout uses shifted formants, a mix of odd/even
                // harmonic strengths and a different source tilt.
                let width=if augment {spread} else if challenge {118.0}else{74.0};
                let weight=if augment && j%2==1 {odd}else if challenge && j%2==1 {0.63}else{1.0};
                let a=(f-vocal1)/width;
                let b=(f-vocal2)/(width*1.6);
                *w=if class==5 {
                    random.range(0.52,1.31)/h.powf(shape)
                }else{
                    weight*(0.20+1.6/(1.0+a*a)+0.9/(1.0+b*b))/h.powf(if augment {tilt} else if challenge{0.8}else{1.3})
                };
            }
        }
        let vibrato=1.0+detune*(TAU*6.1*t).sin();
        phase=(phase+pitch*vibrato/sample_rate).fract();
        let ratio=if augment{color}else{1.504};
        phase2=(phase2+pitch*ratio/sample_rate).fract();
        let white=random.range(-1.0,1.0);
        let dry=match class {
            1 => match seed%4 {
                0=>(TAU*phase+2.3*(TAU*phase2).sin()).sin()*0.35,
                1=>0.27*((TAU*phase).sin()+(TAU*phase2).sin()+(TAU*pitch*1.25*t).sin()),
                2=>0.26*white+0.30*(TAU*phase).sin(),
                _=>0.46*(TAU*phase).sin()+rough*white
            },
            4=>{
                // Layer impulsive, tonal and diffuse components with different
                // releases and rests. Include a pedal-like low drum.
                let lo=if holdout {55.0+25.0*blend} else if challenge {74.0}else{49.0+blend*44.0};
                let body=if k%3==0 {
                    (TAU*(lo*note + 1.8*(1.0-(-42.0*note).exp()))).sin()*0.55
                } else if k%3==1 {0.28*(TAU*pitch*note).sin()+0.28*white}
                    else {0.15*(white-last)};
                let click=if challenge {0.33*white} else {0.13*(white-last)};
                body*(-fade*note).exp()+click*(-random.range(36.,215.)*note).exp()
            },
            _=>{
                let (sine,cos)=(TAU*phase).sin_cos();
                let (mut p,mut c)=(0.,sine);
                let mut tone=0.0;
                for &w in &harmonic {
                    tone+=w*c;
                    (p,c)=(c,2.0*cos*c-p);
                }
                let onset=(t/(beat*3.0)).fract();
                let env=if holdout {0.27+0.73*(onset*std::f32::consts::PI).sin()}
                    else {(onset*12.).min(1.)*((1.-onset)*7.).min(1.)};
                if class==5 {
                    let bow=if augment {
                        let tri=1.0-4.0*(phase-0.5).abs();
                        saw*(2.0*phase-1.0)+(1.0-saw)*tri
                    }else if challenge {(TAU*phase).sin().tanh()}else{2.0*phase-1.0};
                    env*(0.19*tone*(1.0-blend)+0.43*bow*blend + rough*white)
                } else {
                    env*(tone*0.32 + 0.055*rough*white)
                }
            }
        };
        last=white;
        let bed=if augment {underlay}else if challenge {0.027}else{0.006};
        let accompaniment=if holdout {0.65*(phase2*TAU).sin()+0.35*(216.0*t*TAU).sin()}
            else {(phase2*TAU).sin()};
        let x=(dry + bed*accompaniment)*gain;
        let l=(x*(1.0-pan)).clamp(-1.0,1.0);
        let r=(x*(1.0+pan)).clamp(-1.0,1.0);
        if let Some(f)=s.observe(l,r,rate){ results.push(f); }
        if challenge {m.step(l,r,rate);}
    }
    (results,m.mode())
}

type Tree=([(u8,f32);63],[u8;64]);
type Row=(Features,u8);

fn grow(tree:&mut Tree,node:usize,rows:&mut[Row],rng:&mut Rng,parent:u8) {
    let mut totals=[0usize;6];
    for &(_,label) in rows.iter(){totals[label as usize]+=1;}
    let mode=if rows.is_empty(){parent}else{
        (1..=5).max_by_key(|&i|totals[i]).unwrap() as u8
    };
    if node>=63{tree.1[node-63]=mode;return;}
    let mut highest=0.0;
    let mut feature=0;
    let mut threshold=f32::MAX;
    if rows.len()>=16 && totals[mode as usize] < rows.len() {
        let mut candidates=[0,1,2,3,4,5,6,7,8,9,10];
        for n in 0..4 {
            let j=(rng.range(n as f32,11.0) as usize).min(10);
            candidates.swap(n,j);
            let col=candidates[n];
            rows.sort_unstable_by(|a,b|a.0[col].total_cmp(&b.0[col]));
            let mut left=[0usize;6];
            for i in 1..rows.len()-5 {
                left[rows[i-1].1 as usize]+=1;
                if i<6||rows[i].0[col]==rows[i-1].0[col] { continue; }
                let mut score=0.0;
                for k in 1..=5 {
                    let a=left[k] as f64;
                    let b=(totals[k]-left[k]) as f64;
                    score+=a*a/i as f64 + b*b/(rows.len()-i) as f64;
                }
                if score>highest {
                    highest=score;
                    feature=col;
                    threshold=(rows[i].0[col]+rows[i-1].0[col])*0.5;
                }
            }
        }
    }
    let split=if highest==0.0 {rows.len()}else{
        rows.sort_unstable_by(|a,b|a.0[feature].total_cmp(&b.0[feature]));
        rows.partition_point(|a|a.0[feature]<=threshold)
    };
    tree.0[node]=(feature as u8,if highest==0.0 {0.0}else{threshold});
    let (a,b)=rows.split_at_mut(split);
    grow(tree,2*node+1,a,rng,mode);
    grow(tree,2*node+2,b,rng,mode);
}

fn train(path:&str) {
    let mut text=String::from("// SPDX-License-Identifier: MIT\n// Generated with hx_select_train.rs from synthetic signals.\n");
    text.push_str("pub(super) const FOREST: [([(u8,f32);63],[u8;64]);11] = [\n");
    let mut items = Vec::new();
    for class in 1..=5 {
        for j in 0..200_u32 {
            let seed=j.wrapping_mul(2654435769) ^ (class as u32*37566341);
            let rate=if j%7<4{44100}else{48000};
            let old = simulate(class,rate,seed,false).0;
            let other = varied(class,rate,seed,false).0;
            let aug = poly(class,rate,seed ^ 0x27a673b0,false,true).0;
            items.extend(old.into_iter().chain(other).chain(aug).map(|f|(f,class)));
        }
    }
    let mut rng=Rng(123456789);
    for _ in 0..11 {
        let mut samples=(0..items.len()).map(|_|items[(rng.range(0.,items.len() as f32) as usize).min(items.len()-1)]).collect::<Vec<_>>();
        let mut tree=([(0,0.0);63],[1;64]);
        grow(&mut tree,0,&mut samples,&mut rng,1);
        writeln!(text,"    ([").unwrap();
        for chunk in tree.0.chunks(5) {
            text.push_str("        ");
            for pair in chunk { write!(text,"{pair:?},").unwrap(); }
            text.push('\n');
        }
        writeln!(text,"    ], {:?}),",tree.1).unwrap();
    }
    text.push_str("];\n");
    std::fs::write(path,text).unwrap();
}

fn evaluate(challenge:bool,holdout:bool) {
    println!("Challenge: {challenge}, holdout: {holdout}");
    println!("Synthetic only, held-out seeds with added interference. Columns: no signal, standard, higher pitch voice, lower pitch voice, bursts, strings");
    let mut exact=0;
    let mut uncertain=0;
    for class in 1..=5 {
        let mut counts=[0u32;6];
        for j in 0..200_u32 {
            let seed=(j+45678).wrapping_mul(2654435769) ^ (class as u32*37566341);
            let run=if challenge {varied}else{simulate};
            let rate=if j%7<4{44100}else{48000};
            let (_,mode)=if holdout{poly(class,rate,seed ^ 0xd354e1ab,true,true)}
                else{run(class,rate,if challenge{seed ^ 0x56ad79b1}else{seed},true)};
            counts[mode as usize]+=1;
        }
        println!("{class}: {counts:?}");
        exact+=counts[class as usize];
        if class!=1 { uncertain+=counts[1]+counts[0]; }
    }
    println!("Exact: {exact}/1000. Specialist classes sent to standard or none: {uncertain}/800");
    let mut s=Selector::new();
    let mut data=[0.0;4800];
    for (i,x) in data.iter_mut().enumerate(){*x=(i as f32*0.033).sin()*0.28;}
    let begin=std::time::Instant::now();
    for _ in 0..1200 {
        for &x in std::hint::black_box(&data) {s.step(x,x,48000);}
        std::hint::black_box(&s);
    }
    println!("State {} bytes. Model {} bytes. 120s synthetic PCM at 48000Hz, host elapsed {:?}",std::mem::size_of::<Selector>(),std::mem::size_of::<[Tree;11]>(),begin.elapsed());
}

fn main() {
    let args=std::env::args().collect::<Vec<_>>();
    match args.get(1).map(String::as_str) {
        Some("train")=>train(args.get(2).expect("output model path")),
        Some("evaluate")=>evaluate(false,false),
        Some("challenge")=>evaluate(true,false),
        Some("holdout")=>evaluate(true,true),
        _=>panic!("expected train MODEL, evaluate, challenge or holdout"),
    }
}
