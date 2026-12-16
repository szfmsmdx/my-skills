"use strict";
const $ = id => document.getElementById(id);
const {families,links,tile:[w,h,cols,rows]}=window.FONT_CATALOG;
const access={official:"官方单款",publisher:"自取核对"};
const langs={SC:"简体",TC:"繁体",EN:"西文",JP:"日文"};
const maps=[], chosen=new Set(), limit=18;
let lang="zh",page=0,only=false,round=0;
const review=window.FONT_CATALOG.review;
const singles=families.filter(f=>f.supply==="official");
const countZh=items=>items.filter(f=>["SC","TC"].includes(f.lang)).length;
function sourcing(){
  const opt=$("self").checked;
  const scope=opt?families:singles;
  $("total").textContent=scope.length+" 个字族　/　中文 "+countZh(scope)+" 个";
  const notice=$("notice");notice.replaceChildren();
  if(opt){
    notice.append("可多看 "+(families.length-singles.length)+" 个字族。可自行到 ",link("100font 组合包",review.pack)," 查找。请核对具体文件与作者许可。这里不会下载整包。");
  }else{
    notice.append("默认只选有官方单款和校验信息的字体。点字样查看下载地址和许可。");
  }
  $("source").querySelector('[value="publisher"]').disabled=!opt;
  if(!opt&&$("source").value==="publisher")$("source").value="";
}
const blind=()=>$("blind").checked;
function order(items,context){
  // Stable within a search. New cues or a new round change the order, independently of availability.
  function hash(id){
    let n=2166136261;
    for(const c of context+"|"+id)n=Math.imul(n^c.codePointAt(0),16777619);
    n=Math.imul(n^(n>>>16),0x7feb352d);
    n=Math.imul(n^(n>>>15),0x846ca68b);
    return (n^(n>>>16))>>>0;
  }
  for(const item of items)item.rank=hash(item.f.id);
  items.sort((a,b)=>a.missing.length-b.missing.length||a.rank-b.rank);
  const seen=new Set();
  for(const item of items){
    const key=item.x.fingerprint+"/"+item.x.idx,lineage=item.f.lineage;
    item.later=seen.has(key)||!!(lineage&&seen.has(lineage));
    if(!item.later){seen.add(key);if(lineage)seen.add(lineage)}
  }
  items.sort((a,b)=>a.missing.length-b.missing.length||a.later-b.later);
}
function el(tag,text,cls){
  const node=document.createElement(tag);
  if(text!==undefined)node.textContent=text;
  if(cls)node.className=cls;
  return node;
}
const button=(name,action,cl)=>{const b=el("button",name,cl);b.onclick=action;return b};
function link(text,url,cl){
  if(!url.startsWith("https://"))throw new Error("Invalid URL");
  const a=el("a",text,cl);a.href=url;a.target="_blank";a.rel="noopener noreferrer";return a;
}
function strip(s){
  let cell=s.cell;
  const t=el("span",undefined,"strip");
  t.style.backgroundImage="url(assets/plate-"+String(Math.floor(cell/(cols*rows))).padStart(2,"0")+".webp)";
  t.style.backgroundSize=cols*100+"% "+rows*100+"%";
  t.style.backgroundPosition=(cell%cols)*100/(cols-1)+"% "+Math.floor(cell/cols)%rows*100/(rows-1)+"%";
  t.setAttribute("role","img");t.setAttribute("aria-label","样张 "+s.text);return t;
}
function relevant(){
  return families.filter(f=>($("self").checked||f.supply==="official")&&(lang==="all"||lang===f.lang||lang==="zh"&&["SC","TC"].includes(f.lang))&&(!only||chosen.has(f.id)));
}
function categories(){
  let last=$("cat").value;
  const options=[...new Set(relevant().map(f=>f.category))].sort((a,b)=>a.localeCompare(b,"zh-CN"));
  $("cat").replaceChildren(new Option("全部类别",""),...options.map(x=>new Option(x,x)));
  if(options.includes(last))$("cat").value=last;
}
function absent(face,chars){
  const bits=maps[face.coverage];
  return chars.filter(c=>{let u=c.codePointAt(0);return !(bits[u>>3]&(1<<(u%8)))}).join("");
}
const ink=s=>s.ink<17?"light":s.ink>=30?"heavy":"normal";
const mode=(face,f)=>f.supply;
const chars=()=>[...new Set([...$("chars").value].filter(c=>c.trim()))];
function best(f,txt){
  const options=f.faces.filter(x=>!$("source").value||mode(x,f)===$("source").value);
  const tiles=f.samples.filter(s=>!$("ink").value||ink(s)===$("ink").value);
  if(!options.length||!tiles.length)return;
  let pick,score=Infinity;
  for(const x of options){
    const missing=absent(x,txt);
    const s=tiles.find(t=>t.face===x.id)||tiles[0];
    const value=missing.length*100000+(x.id===s.face?0:10000)+(x.italic?2000:0)+Math.abs(s.weight-400)+Math.abs(x.weight-s.weight);
    if(value<score){score=value;pick={f,x,s,missing}}
  }
  return pick;
}
const itemWeight=(s,x)=>s.face===x.id?s.weight:x.weight;
function inspect(item){
  let {f,x}=item;
  $("infoid").textContent=f.id+"  /  "+langs[f.lang]+"  /  "+f.category;
  const box=$("details");box.replaceChildren(el("h2",f.name));
  if(f.name!==f.family)box.append(el("p",f.family,"small"));
  const area=el("div"), select=el("select");
  select.setAttribute("aria-label","选择具体字面");
  for(const face of f.faces){
    select.add(new Option(face.style+" · "+(face.axis?face.axis.join("–"):face.weight)+" · "+access[mode(face,f)],face.id));
  }
  select.value=x.id;box.append(select,area);
  function update(){
    x=f.faces.find(t=>t.id===select.value);
    const mine=f.samples.filter(t=>t.face===x.id);
    const s=(x===item.x&&mine.includes(item.s))?item.s:(mine[0]||f.samples[0]);
    const file=links[x.link],msg=absent(x,chars());
    area.replaceChildren(strip(s),el("p","样张用字　"+s.text+"　/　字重 "+s.weight,"small"));
    if(!mine.length)area.append(el("p","此字面未单独制样，上方为同族样张。","note"));
    if(mine.length>1)for(const other of mine.filter(t=>t!==s))area.append(strip(other),el("p","字重 "+other.weight,"small"));
    if(chars().length)area.append(el("p",msg?"此字面缺少　"+msg:"样张版本覆盖了输入的文字",msg?"note":""));
    if(f.note)area.append(el("p",f.note,"note"));
    if(x.different)area.append(el("p","官方文件与样张版本不同，请下载后重排原文。","note"));
    if(file?.local_digest)area.append(el("p","发布页未提供文件摘要。取用时将按本地样张的 SHA-256 校验。","small"));
    const rights=f.rights||{};
    if(!file){
      area.append(el("p","需自行取得，不能自动下载。"+rights.note,"small"),
        el("p","许可记录　"+rights.license),el("p","再分发　"+rights.redis,"small"));
      area.append(el("span","样张 SHA-256　"+x.fingerprint,"digest"));
    }
    if(file?.license)area.append(el("p","许可记录　"+file.license));
    const nav=el("div",undefined,"row");
    if(file?.mode==="official"){
      nav.append(link("下载单款",file.url,"solid"),link("官方文件页",file.source));
      area.append(el("span","文件校验　"+file.hash,"digest"));
      const command=el("code","python scripts/font_index.py get "+f.id+" --face "+x.id+" --weight "+itemWeight(s,x)+" --text \"实际用字\" --out work/"+f.id+"-"+x.id+" --fetch");
      area.append(el("p","在子 Skill 目录执行下方命令前，请把「实际用字」换成要用的文字。脚本会核对文件和缺字。","small"),command);
    }
    if(file?.terms)nav.append(link("许可原文",file.terms));
    if(f.page && f.page!==file?.source)nav.append(link("作者或厂商入口",f.page));
    if(!file&&rights.terms)nav.append(link("许可说明",rights.terms));
    if(rights.single)nav.append(link("100font 单款或系列页",rights.single));
    if(!file)nav.append(link("100font 组合包",review.pack));
    area.append(nav,el("p","字面编号　"+x.id,"id"));
  }
  select.onchange=update;update();$("info").showModal();
}
function card(item,index){
  const {f,x,s,missing}=item;
  const article=el("article",undefined,chosen.has(f.id)?"selected":"");
  const top=el("div",undefined,"itemtop");
  const label=blind()?"S"+String(page*limit+index+1).padStart(4,"0"):f.name;
  const title=button(label,()=>inspect(item));title.title=blind()?"查看字族与来源":f.name+" / "+f.family;
  const star=button(chosen.has(f.id)?"★ 已选":"☆ 入选",()=>{
    chosen.has(f.id)?chosen.delete(f.id):chosen.add(f.id);
    $("copy").textContent="复制入选编号";render();
  },"star");
  star.setAttribute("aria-pressed",chosen.has(f.id));star.setAttribute("aria-label","入选 "+label);
  top.append(title,star);
  const sample=button("",()=>inspect(item),"sample");sample.append(strip(s));sample.setAttribute("aria-label","查看 "+label+" 详情");
  const bottom=el("div",undefined,"bottom");
  bottom.append(el("span",blind()?"":f.id,"id"),el("span",(blind()?"字重 ":f.category+" · ")+s.weight+(s.face===x.id?"":" 同族")),
                button(blind()?"揭晓字族":access[mode(x,f)]+" ↗",()=>inspect(item),"more"));
  article.append(top,sample,bottom);
  if(missing)article.append(el("p","缺字　"+missing,"note"));
  return article;
}
function render(reset=false){
  if(reset)page=0;
  sourcing();
  const txt=chars(),q=$("name").value.trim().toLowerCase();
  const found=[];let rejected=0;
  for(const f of relevant()){
    if($("cat").value&&f.category!==$("cat").value)continue;
    if(![f.name,f.family,f.id].join(" ").toLowerCase().includes(q))continue;
    const item=best(f,txt);
    if(!item)continue;
    if(item.missing){rejected++;if(!$("all").checked)continue}
    found.push(item);
  }
  if(only)found.sort((a,b)=>[...chosen].indexOf(a.f.id)-[...chosen].indexOf(b.f.id));
  else order(found,JSON.stringify([lang,txt,$("cat").value,$("ink").value,round]));
  const pages=Math.ceil(found.length/limit);page=Math.max(0,Math.min(page,pages-1));
  $("grid").replaceChildren(...found.slice(page*limit,(page+1)*limit).map(card));
  if(!found.length)$("grid").append(el("div",only&&!chosen.size?"还没有入选字族。回到字体列表，点「入选」即可并排比较。":"没有匹配项。放宽字形条件，或勾选「显示缺字」查看原因。","empty"));
  $("shuffle").disabled=only||found.length<2;
  $("result").textContent=found.length+" 个字族"+(rejected?"　·　"+rejected+" 个有缺字":"");
  $("prev").disabled=page===0;$("next").disabled=page>=pages-1;
  $("page").textContent=(pages?page+1:0)+" / "+pages;
  $("saved").textContent=(only?"★ 返回全部":"☆ 入选")+" "+chosen.size;
  $("saved").setAttribute("aria-pressed",only);
  $("tray").hidden=chosen.size===0||blind();$("chosen").textContent=[...chosen].join(" ");
  for(const b of $("tabs").children)b.setAttribute("aria-pressed",!only&&b.dataset.lang===lang);
}
function reset(){
  for(const id of ["name","chars","cat","source","ink"])$(id).value="";
  $("all").checked=false;categories();render(true);
}
let userFont=null,userFontEpoch=0;
function clearFont(reset=true){
  userFontEpoch++;
  if(userFont)document.fonts.delete(userFont);
  userFont=null;
  $("localSample").style.fontFamily="";
  $("localSample").textContent="";
  $("localTrial").hidden=true;
  $("localState").textContent="";
  $("localFile").value="";
  $("localText").value="";
  if(reset)$("localOk").checked=false;
  $("localFile").disabled=!$("localOk").checked;
}
function previewLocal(){
  if(userFont)$("localSample").textContent=$("localText").value||"山水之间  ·  Paper 0123";
}
$("localText").oninput=previewLocal;
$("localClear").onclick=()=>clearFont();
$("localOk").onchange=()=>clearFont(false);
$("localFile").onchange=async()=>{
  const file=$("localFile").files[0];
  clearFont(false);
  if(!$("localOk").checked||!file)return;
  const epoch=userFontEpoch;
  try{
    if(!/\.(ttf|otf)$/i.test(file.name)||file.size>96000000)throw new Error();
    const bytes=await file.arrayBuffer();
    if(epoch!==userFontEpoch)return;
    const header=new DataView(bytes).getUint32(0);
    if(![0x00010000,0x4f54544f,0x74727565].includes(header))throw new Error();
    const face=await new FontFace("UserReference"+epoch,bytes).load();
    if(epoch!==userFontEpoch)return;
    userFont=face;document.fonts.add(face);
    $("localSample").style.fontFamily=face.family;
    $("localState").textContent=file.name+"　·　仅供对照";
    $("localText").value=$("chars").value.slice(0,120);
    $("localTrial").hidden=false;previewLocal();
  }catch{
    if(epoch===userFontEpoch)$("localState").textContent="无法预览。请选择 96 MB 内的有效 TTF 或 OTF 文件。";
  }
};
clearFont();
$("saved").onclick=()=>{only=!only;lang="all";reset()};
function setSelf(){
  if(!$("self").checked){
    for(const f of families)if(f.supply!=="official")chosen.delete(f.id);
    $("copy").textContent="复制入选编号";
  }
  categories();render(true);
}
$("single").onchange=$("self").onchange=setSelf;
$("reset").onclick=()=>{only=false;lang="zh";round=0;$("single").checked=true;clearFont();$("local").open=false;setSelf();reset()};
$("shuffle").onclick=()=>{round++;render(true)};
$("blind").onchange=()=>{
  if(blind()){$("source").value="";$("name").value=""}
  $("name").disabled=$("source").disabled=blind();
  render(true);
};
$("clear").onclick=()=>{chosen.clear();only=false;categories();render(true)};
$("copy").onclick=async()=>{try{await navigator.clipboard.writeText([...chosen].join(" "));$("copy").textContent="已复制"}catch{const rng=document.createRange();rng.selectNodeContents($("chosen"));const sel=getSelection();sel.removeAllRanges();sel.addRange(rng);$("copy").textContent="编号已选中，可手动复制"}};
$("close").onclick=()=>$("info").close();
for(const b of $("tabs").children)b.onclick=()=>{only=false;lang=b.dataset.lang;categories();render(true)};
for(const id of ["name","chars","cat","source","ink","all"])$(id).oninput=()=>render(true);
for(const id of ["prev","next"])$(id).onclick=()=>{page+=id==="next"?1:-1;render();$("tabs").scrollIntoView()};
(async()=>{
  $("single").checked=true;$("chars").disabled=true;
  try{
    const buf=Uint8Array.from(atob(window.FONT_COVERAGE),c=>c.charCodeAt(0));
    const stream=new Blob([buf]).stream().pipeThrough(new DecompressionStream("deflate"));
    const data=new Uint8Array(await new Response(stream).arrayBuffer());
    const view=new DataView(data.buffer);
    for(let i=0;i<data.length;){
      const n=view.getUint32(i,true);i+=4;maps.push(data.subarray(i,i+n));i+=n;
    }
    $("chars").disabled=false;
  }catch{$("chars").placeholder="请用新版浏览器或命令行查缺字"}
  categories();render();
})();
