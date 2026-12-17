// SPDX-License-Identifier: MIT
// Test actual wasm2js translation, not a mock.
const fs=require("fs"), vm=require("vm"), assert=require("assert");
const ctx=vm.createContext({Math});vm.runInContext(fs.readFileSync(process.argv[2],"utf8"),ctx);
const e=ctx.mergeEngineFactory(Math);
function pack(a){let lo=0,hi=0;for(let i=0;i<16;i++){if(i<8)lo|=a[i]<<(i*4);else hi|=a[i]<<((i-8)*4);}return [lo>>>0,hi>>>0];}
function unpack(lo,hi){return Array.from({length:16},(_,i)=>e.cell(lo,hi,i));}
function ref(a,d){
 let b=Array(16).fill(0),gain=0;
 function ix(l,k){return d===0?l*4+k:d===1?l*4+3-k:d===2?k*4+l:(3-k)*4+l;}
 for(let l=0;l<4;l++){
  let v=[];for(let k=0;k<4;k++)if(a[ix(l,k)])v.push(a[ix(l,k)]);
  let o=[];for(let k=0;k<v.length;k++){if(v[k]===v[k+1]&&v[k]<15){o.push(v[k]+1);gain+=2**(v[k]+1);k++;}else o.push(v[k]);}
  o.forEach((v,k)=>b[ix(l,k)]=v);
 }
 return [b,gain];
}
let seed=1337;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed;};
for(let t=0;t<3000;t++){
 let a=Array.from({length:16},()=>{let x=rand()>>>24;return t%3===0?x%4:t%3===1?(x%3===0?0:x%12+1):x%16;}),[lo,hi]=pack(a);
 let any=false;
 for(let d=0;d<4;d++){
  let [b,g]=ref(a,d),l=e.shift_lo(lo,hi,d)>>>0,h=e.shift_hi(lo,hi,d)>>>0;
  assert.deepStrictEqual(unpack(l,h),b);assert.equal(e.shift_gain(lo,hi,d),g);
  any=any||l!==lo||h!==hi;
 }
 assert.equal(e.is_over(lo,hi),any?0:1);
 assert.equal(e.max_exp(lo,hi),Math.max(...a));
 let b=unpack(e.spawn_lo(lo,hi,seed),e.spawn_hi(lo,hi,seed)),diff=b.filter((v,i)=>v!==a[i]);
 assert.equal(diff.length,a.includes(0)?1:0);
 for(let i=0;i<16;i++) if(a[i]!==b[i]){assert.equal(a[i],0);assert([1,2].includes(b[i]));}
}
console.log('MERGE_WASM2JS_TEST_OK: 12000 direction cases');
