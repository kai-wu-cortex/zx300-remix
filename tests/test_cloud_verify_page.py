"""Parse and execute the shipped verification page's click/state handlers."""
import re,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class VerifyPage(unittest.TestCase):
 def test_click_sdk_submit_failure_and_expiry(self):
  html=(ROOT/'tools/pan/cloud_verify_page.html').read_text()
  script=re.search(r'<script>([\s\S]*?)</script>',html).group(1)
  harness=r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const script=fs.readFileSync(process.argv[2],'utf8');new vm.Script(script);
function page(failSDK=false,failInit=false,failPopup=false){
 let config,verifies=0,posts=0,posted,expired=false,stateFailure=false;
 const els={msg:{textContent:''},go:{disabled:false,hidden:false}};
 const context={location:{pathname:'/fixture/'},setTimeout:()=>1,clearTimeout:()=>{},setInterval:()=>{},
  document:{getElementById:id=>els[id],createElement:()=>({remove(){}}),head:{appendChild(s){queueMicrotask(()=>{
   if(failSDK){s.onerror();return;}
   context.initNECaptcha=(cfg,ok,error)=>{config=cfg;if(failInit){error();return;}ok({verify(){throw Error('wrong API for popup mode');},popUp(){if(failPopup)throw Error('popup unavailable');verifies++;},destroy(){}});};s.onload();
  });}}},
  fetch:async(url,opts)=>{if(url.endsWith('proof')){posts++;posted=JSON.parse(opts.body);return {ok:true,status:200};}
   if(stateFailure)throw Error('offline');return {ok:true,text:async()=>expired?'800':'8821'};}};
 context.window=context;vm.createContext(context);vm.runInContext(script,context);
 return {els,context,get config(){return config;},get verifies(){return verifies;},get posts(){return posts;},get posted(){return posted;},expire(){expired=true;},offline(){stateFailure=true;}};
}
(async()=>{
 const p=page();assert.equal(typeof p.els.go.onclick,'function');await p.els.go.onclick();
 assert.equal(p.config.mode,'popup');assert.equal(p.config.protocol,'https');assert.equal(p.verifies,1);assert.equal(p.els.go.disabled,false);assert.match(p.els.msg.textContent,/手动完成/);
 await p.config.onVerify(null,{validate:'human-fixture-only'});assert.equal(p.posts,1);assert.equal(p.posted.validate,'human-fixture-only');
 assert.match(p.els.msg.textContent,/已提交/);p.config.onClose();assert.match(p.els.msg.textContent,/已提交/);assert.equal(p.els.go.disabled,false);
 p.offline();await p.context.checkState();assert.match(p.els.msg.textContent,/入口已失效/);
 const f=page(true);await f.els.go.onclick();assert.equal(f.els.go.disabled,false);assert.match(f.els.msg.textContent,/下载失败.*load_failed/);
 const i=page(false,true);await i.els.go.onclick();assert.match(i.els.msg.textContent,/初始化失败.*init_failed/);assert.equal(i.els.go.disabled,false);
 const b=page(false,false,true);await b.els.go.onclick();assert.match(b.els.msg.textContent,/弹窗打开失败.*popup_failed/);assert.equal(b.els.go.disabled,false);
 const e=page();e.expire();await e.context.checkState();assert.equal(e.els.go.disabled,true);assert.match(e.els.msg.textContent,/登录已过期/);
 console.log('browser script: click, SDK init, proof submit, load failure and expiry passed');
})().catch(e=>{console.error(e);process.exit(1)});
'''
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'page.js').write_text(script);(p/'test.cjs').write_text(harness)
   subprocess.run(['node',str(p/'test.cjs'),str(p/'page.js')],check=True)
if __name__=='__main__':unittest.main()
