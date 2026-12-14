// SPDX-License-Identifier: MIT
const fs=require("fs"),assert=require("assert").strict;
function load(path){
  return new Function("Qt","swipeItem","launchUrl","tag","wiliUrl","viewstyle",fs.readFileSync(path,"utf8"));
}
const body=load(process.argv[2]), updated=load(process.argv[3]);
const root={children:[]}, swipe={parent:root,children:[]}, cases=[];
root.children.push(swipe);
let live=0,created=0,destroyed=0,failNext="",ignored="",wantWili="mock-wili",api="mock-api/open",style={};
const get=name=>root.children.find(x=>x.objectName===name);
function check(x){assert.ok(x);}
const Qt={createQmlObject(code,parent,name){
  if(failNext===name){failNext="";throw Error("intentional partial fixture");}
  const o={objectName:name.slice(0,-4),children:[],parent,externalApp:null,
           refresh(){},uninstall(){},destroy(){
             const idx=this.parent.children.indexOf(this);check(idx>=0);
             this.parent.children.splice(idx,1);this.parent=null;destroyed++;live--;
           }};
  if(ignored&&name==="ZX300NativeCloud.qml"){
    Object.defineProperty(o,ignored,{value:null,writable:false});ignored="";
  }
  parent.children.push(o);live++;created++;return o;
}};
function trial(label,expected,fn=body,expectError=false){
  const before=created,removed=destroyed,tag="t"+cases.length,prev=get("ZX300NativeCloud");
  const reply=fn(Qt,swipe,api,tag,wantWili,style);
  if(expectError)assert.match(reply,/^ZX300_CLOUD_ERROR/);
  else assert.equal(reply,"ZX300_CLOUD_READY_"+tag,label+" result");
  assert.equal(created-before,expected,label+" creations");
  if(!expected){assert.equal(destroyed,removed);check(get("ZX300NativeCloud")===prev);}
  if(!expectError){
    check(get("ZX300SonyScrollMotion").preserveNativePageMotion===true);
    check(!get("ZX300SonyPageMotion"));assert.equal(live,wantWili?6:5);
  }
  cases.push({label,created:created-before,destroyed:destroyed-removed,status:"PASS"});
}
trial("cold",6);
trial("repeat",0);
const library={parent:root,children:[]};root.children.push(library);
for(const name of ["ZX300SonyCloudEntry","ZX300SonyWiliEntry"]){
 const o=get(name);root.children.splice(root.children.indexOf(o),1);
 o.parent=library;library.children.push(o);
}
trial("library-reparent",0);
get("ZX300NativeCloud").shellReady=false;
trial("partial-marker",6);
for(const helper of ["ZX300SonyCloudEntry","ZX300SonyWiliEntry","ZX300SonyAnalyzerEntry",
                     "ZX300SonyBluetoothGuard","ZX300SonyScrollMotion"]){
 get(helper).destroy();trial("missing-"+helper,6);
}
get("ZX300SonyAnalyzerEntry").nativeApp=null;trial("broken-reference",6);
get("ZX300SonyScrollMotion").preserveNativePageMotion=false;trial("page-motion-policy",6);
style={};trial("style-changed",6);trial("repeat-style",0);
api="mock-next/open";trial("api-changed",6);
wantWili="mock-wili-2";trial("wili-changed",6);
trial("content-changed",6,updated);trial("repeat-changed",0,updated);
wantWili="";trial("disable-wili",5);
trial("repeat-no-wili",0);
wantWili="mock-wili";failNext="ZX300SonyScrollMotion.qml";
trial("late-construction-error",5,body,true);trial("repair-partial",6);trial("final-repeat",0);
ignored="shellGuard";style={};trial("silently-ignored-helper",6,body,true);
check(!get("ZX300NativeCloud").shellReady);
trial("repair-ignored-helper",6);
let deep=library;
for(let i=0;i<16;i++){const branch={parent:deep,children:[]};deep.children.push(branch);deep=branch;}
for(const name of ["ZX300SonyCloudEntry","ZX300SonyWiliEntry"]){
 const o=get(name);root.children.splice(root.children.indexOf(o),1);
 o.parent=deep;deep.children.push(o);
}
trial("deep-library-reparent",0);style={};trial("deep-library-rebuild",6);assert.equal(deep.children.length,0);
const foreign={parent:deep,rootItem:root,objectName:"ZX300SonyCloudEntry",nativeApp:{},
               destroy(){throw Error("must not destroy foreign item")}};
deep.children.push(foreign);get("ZX300NativeCloud").shellEntry=foreign;
trial("foreign-link",6);assert.equal(deep.children[0],foreign);
console.log(JSON.stringify(cases));
