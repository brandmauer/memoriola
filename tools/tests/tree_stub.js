/* Проверка assets/tree.js на заглушке DOM: python tests вызывает  node tests/tree_stub.js <data/tree.js> <assets/tree.js> */
const fs=require('fs'),vm=require('vm');
class El{constructor(t){this.tag=t;this.className='';this.style={};this.children=[];this.attrs={};this.parentNode=null;this.handlers={};this.clientWidth=1200;this.clientHeight=700;this._t='';this.hidden=false;this.tabIndex=0;this.title='';this.dataset={};
 const self=this;this.classList={add(c){self._cl(c,1)},remove(c){self._cl(c,0)},toggle(c,f){self._cl(c,f===undefined?!self.classList.contains(c):f)},contains(c){return (' '+self.className+' ').includes(' '+c+' ')}};}
 _cl(c,on){const a=this.className.split(/\s+/).filter(Boolean).filter(x=>x!==c);if(on)a.push(c);this.className=a.join(' ')}
 appendChild(c){c.parentNode=this;this.children.push(c);return c}removeChild(c){this.children=this.children.filter(x=>x!==c);c.parentNode=null}
 setAttribute(k,v){this.attrs[k]=String(v);if(k==='class')this.className=v}getAttribute(k){return this.attrs[k]}
 addEventListener(t,f){(this.handlers[t]=this.handlers[t]||[]).push(f)}
 set textContent(v){this._t=v;this.children=[]}get textContent(){return this._t}
 matches(sel){const m=sel.match(/^\.([\w-]+)(?:\[data-id="([^"]+)"\])?$/);if(!m)return false;if(!this.classList.contains(m[1]))return false;return !m[2]||this.attrs['data-id']===m[2]}
 all(sel,out){this.children.forEach(c=>{if(c.matches&&c.matches(sel))out.push(c);c.all(sel,out)});return out}
 querySelectorAll(sel){return this.all(sel,[])}querySelector(sel){return this.all(sel,[])[0]||null}getBoundingClientRect(){return{left:0,top:0}}}
function run(hash){
 const box=new El('div'),docH={};
 const doc={getElementById:id=>id==='treebox'?box:null,createElement:t=>new El(t),createElementNS:(n,t)=>new El(t),addEventListener(t,f){(docH[t]=docH[t]||[]).push(f)},activeElement:{tagName:'BODY'},fullscreenElement:null};
 const D=JSON.parse(fs.readFileSync(process.argv[2],'utf8').replace('window.GS_TREE=','').replace(/;\s*$/,''));
 const win={GS_TREE:D,addEventListener(){}};
 const ctx={document:doc,window:win,GS_TREE:D,localStorage:{getItem:()=>null,setItem(){}},location:{hash:hash},Math,JSON,Object,Array,parseFloat,decodeURIComponent,String,setTimeout:()=>0,console};
 vm.createContext(ctx);vm.runInContext(fs.readFileSync(process.argv[3],'utf8'),ctx);
 const canvas=box.children[0].children[0];
 const cards=canvas.querySelectorAll('.tc'),rows=canvas.querySelectorAll('.tr'),paths=canvas.children[0].children.length;
 return{cards:cards.length,rows:rows.length,paths,names:rows.map(r=>r.children[1]._t),canvas,panel:box.children[2]};
}
const out={};
for (const h of ['', '#I7']) { const r = run(h); out[h || 'I1'] = { cards: r.cards, rows: r.rows, paths: r.paths, panel: r.panel.children.length > 0 }; }
console.log(JSON.stringify(out));
