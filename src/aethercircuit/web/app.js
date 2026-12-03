"use strict";
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name="aether-token"]').content, NS="http://www.w3.org/2000/svg";
let state,registry=[],moduleId="main",geometry,placing,selected,firstPin,job,view=[0,0,1000,650],drag,serial=0,generation=0,editing=false;
const canvas=$("canvas");
function status(t){$("status").textContent=t;}
function error(e){status(e.message);$("diagnostics").textContent=e.message;}
async function api(path,body){
 const init={headers:{"X-Aether-Token":token}};
 if(body!==undefined){init.method="POST";init.headers["Content-Type"]="application/json";init.body=JSON.stringify(body);}
 const response=await fetch("/api/v1/"+path,init),data=await response.json();
 if(!response.ok){const e=new Error(data.error||response.statusText);e.data=data;throw e;}return data;
}
function on(id,fn){$(id).onclick=()=>Promise.resolve().then(fn).catch(error);}
const clone=v=>JSON.parse(JSON.stringify(v));
const current=(p=state.project)=>p.modules.find(m=>m.id===moduleId);
function el(name,attrs={},text){const e=document.createElementNS(NS,name);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(text!==undefined)e.textContent=text;return e;}
function world(event){const pt=canvas.createSVGPoint();pt.x=event.clientX;pt.y=event.clientY;return pt.matrixTransform(canvas.getScreenCTM().inverse());}
function setView(){canvas.setAttribute("viewBox",view.join(" "));}
function netFor(m,i,p){return m.nets.find(n=>n.endpoints.some(e=>e[0]===i&&e[1]===p));}
function netValue(n){
 if(!job||job.revision!==state.revision)return "Z".repeat(n.width);
 const direct=job.values[moduleId+"/"+n.id];if(direct!==undefined)return direct;
 if(moduleId===state.project.top_module)return "Z".repeat(n.width);
 const paths=[];function walk(mid,path,depth=0){if(depth>64)return;if(mid===moduleId)paths.push(path);for(const i of state.project.modules.find(m=>m.id===mid).instances)if(i.kind==="module")walk(i.params.module,path+"/"+i.id,depth+1);}
 walk(state.project.top_module,state.project.top_module);
 return paths.length===1?(job.values[paths[0]+"/"+n.id]??"Z".repeat(n.width)):"Z".repeat(n.width);
}
function color(v){return v.includes("X")?"var(--x)":v.includes("Z")?"var(--z)":v.includes("1")?"var(--hi)":"var(--lo)";}
function draw(){
 if(!geometry)return;
 const m=current(),g=$("drawing");g.replaceChildren();if(!m)return;
 const pinMap=new Map(geometry.pins.map(p=>[p.instance+"|"+p.pin,p]));
 for(const n of m.nets){
   const pts=n.endpoints.map(e=>pinMap.get(e.join("|"))).filter(Boolean);if(pts.length<2)continue;
   const value=netValue(n),stroke=color(value),trunk=pts.reduce((a,p)=>a+p.x+(p.direction==="out"?20:-20),0)/pts.length,ys=pts.map(p=>p.y);
   const attrs={class:"wire"+(selected?.kind==="net"&&selected.id===n.id?" selected":""),"data-net":n.id,stroke,"stroke-width":n.width>1?4:2};
   if(/[XZ]/.test(value))attrs["stroke-dasharray"]="6 5";
   const wire=el("g",{"data-net":n.id});
   const route=state.project.layout[moduleId]?.routes?.[n.id];
   if(pts.length===2&&route?.length){wire.append(el("polyline",{...attrs,points:[[pts[0].x,pts[0].y],...route,[pts[1].x,pts[1].y]].map(p=>p.join(",")).join(" ")}));}
   else{
   wire.append(el("line",{...attrs,x1:trunk,y1:Math.min(...ys),x2:trunk,y2:Math.max(...ys)}));
   for(const p of pts){wire.append(el("line",{...attrs,x1:p.x,y1:p.y,x2:trunk,y2:p.y}));if(pts.length>2)wire.append(el("circle",{cx:trunk,cy:p.y,r:4,fill:stroke,"data-net":n.id}));}
   }
   wire.append(el("text",{x:trunk+5,y:Math.min(...ys)-6,fill:stroke,"font-size":11,"data-net":n.id},n.id+" "+value.slice(0,20)));
   wire.onclick=e=>{e.stopPropagation();selected={kind:"net",id:n.id};inspect();draw();};g.append(wire);
 }
 for(const i of m.instances){
   const b=geometry.boxes[i.id];if(!b)continue;const [x,y,w,h]=b;
   const group=el("g",{"data-node":i.id,transform:"translate(0 0)"});
   group.append(el("rect",{x,y,width:w,height:h,rx:7,class:"node"+(selected?.kind==="node"&&selected.id===i.id?" selected":""),"data-node":i.id}));
   group.append(el("text",{x:x+10,y:y+18,class:"node-text","font-weight":700,"font-size":14},i.id));
   group.append(el("text",{x:x+10,y:y+33,fill:"var(--hi)","font-size":10,"pointer-events":"none"},i.kind.toUpperCase()));
   for(const p of geometry.pins.filter(p=>p.instance===i.id)){
     const active=firstPin?.instance===p.instance&&firstPin?.pin===p.pin;
     const c=el("circle",{cx:p.x,cy:p.y,r:6,class:"pin"+(active?" selected":""),"data-instance":p.instance,"data-pin":p.pin,tabindex:0,role:"button","aria-label":i.id+" "+p.pin+" "+p.width+" bit "+p.direction});
     c.append(el("title",{},p.pin+" ["+p.width+"] "+p.direction));c.onclick=e=>{e.stopPropagation();connect(p).catch(error);};
     c.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();connect(p).catch(error);}};
     group.append(c);group.append(el("text",{x:p.x+(p.direction==="out"?-9:9),y:p.y+4,"text-anchor":p.direction==="out"?"end":"start",class:"node-text","font-size":11},p.pin+(p.width>1?"["+p.width+"]":"")));
   }g.append(group);
 }
 for(const p of geometry.pins.filter(p=>p.instance==="@")){
    const c=el("circle",{cx:p.x,cy:p.y,r:7,class:"pin","data-instance":"@","data-pin":p.pin,tabindex:0,role:"button","aria-label":"module "+p.pin});
    c.onclick=e=>{e.stopPropagation();connect(p).catch(error);};g.append(c);g.append(el("text",{x:p.x,y:p.y-10,class:"node-text","font-size":12},p.pin+" ["+p.width+"]"));
 }
}
function inspect(){
 const m=current(),i=selected?.kind==="node"?m.instances.find(x=>x.id===selected.id):null;
 $("selection").textContent=i?i.id+" · "+i.kind:selected?.kind==="net"?selected.id:"Select a component or wire.";
 $("params").value=i?JSON.stringify(i.params,null,2):selected?.kind==="net"?JSON.stringify(state.project.layout[moduleId]?.routes?.[selected.id]||[]):"";
}
function palette(){
 $("palette").replaceChildren();
 for(const x of registry.filter(x=>x.kind.includes($("search").value.toLowerCase()))){
   const b=document.createElement("button");b.textContent=x.kind;b.dataset.kind=x.kind;b.classList.toggle("active",placing?.kind===x.kind);
   b.onclick=()=>{placing=x;firstPin=null;status("Place "+x.kind+" on canvas");palette();};$("palette").append(b);
 }
}
async function refresh(){
 if(!state.project.modules.some(m=>m.id===moduleId))moduleId=state.project.top_module;
 $("project-name").textContent=state.project.name;$("revision").textContent="rev "+state.revision;
 $("modules").replaceChildren(...state.project.modules.map(m=>{const o=document.createElement("option");o.value=m.id;o.textContent=m.id;return o;}));$("modules").value=moduleId;
 geometry=await api("geometry",{module:moduleId});draw();inspect();palette();
}
async function change(mutator){
 if(editing)throw new Error("Edit already in progress");editing=true;
 try{const p=clone(state.project);mutator(p,current(p));state=await api("edit",{revision:state.revision,project:p});await refresh();status("Edited revision "+state.revision);}finally{editing=false;}
}
function newId(prefix,m){let id;do{id=prefix+(++serial);}while(m.instances.some(x=>x.id===id)||m.nets.some(x=>x.id===id));return id;}
async function addAt(pt){
 if(!placing)return;const kind=placing.kind,params=clone(placing.params);placing=null;
 await change((p,m)=>{const id=newId(kind==="module"?"mod":kind,m);m.instances.push({id,kind,params});p.layout[moduleId]??={positions:{}};p.layout[moduleId].positions[id]=[Math.round(pt.x/20)*20,Math.round(pt.y/20)*20];selected={kind:"node",id};});
}
async function connect(pin){
 if(!firstPin){firstPin=pin;draw();status("Select second pin");return;}
 const a=firstPin,b=pin;firstPin=null;
 if(a.instance===b.instance&&a.pin===b.pin){draw();return;}
 if(a.width!==b.width){draw();throw new Error("Pin widths differ");}
 await change((p,m)=>{
   const na=netFor(m,a.instance,a.pin),nb=netFor(m,b.instance,b.pin);
   if(na&&nb&&na!==nb){if(!confirm("Join these two logical nets?"))return;na.endpoints.push(...nb.endpoints);m.nets=m.nets.filter(n=>n!==nb);if(p.layout[moduleId]?.routes)delete p.layout[moduleId].routes[nb.id];selected={kind:"net",id:na.id};}
   else if(na||nb){const n=na||nb,x=na?b:a;if(!n.endpoints.some(e=>e[0]===x.instance&&e[1]===x.pin))n.endpoints.push([x.instance,x.pin]);selected={kind:"net",id:n.id};}
   else{const id=newId("net",m);m.nets.push({id,width:a.width,endpoints:[[a.instance,a.pin],[b.instance,b.pin]]});selected={kind:"net",id};}
 });
}
canvas.addEventListener("pointerdown",e=>{
 if(e.button!==0||e.target.closest("[data-pin], [data-net]"))return;
 const pt=world(e),node=e.target.closest("[data-node]")?.dataset.node;
 if(node){selected={kind:"node",id:node};inspect();draw();drag={node,start:pt,original:geometry.boxes[node].slice(0,2)};}
 else{drag={start:pt,client:[e.clientX,e.clientY],view:[...view],placing:!!placing};}
 canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener("pointermove",e=>{
 if(!drag)return;
 if(drag.node){const pt=world(e),dx=pt.x-drag.start.x,dy=pt.y-drag.start.y;const g=[...$("drawing").children].find(x=>x.dataset.node===drag.node);if(g)g.setAttribute("transform","translate("+dx+" "+dy+")");}
 else if(!drag.placing){const rect=canvas.getBoundingClientRect(),dx=(e.clientX-drag.client[0])*view[2]/rect.width,dy=(e.clientY-drag.client[1])*view[3]/rect.height;view=[drag.view[0]-dx,drag.view[1]-dy,drag.view[2],drag.view[3]];setView();}
});
canvas.addEventListener("pointerup",e=>{
 if(!drag)return;const d=drag;drag=null;if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId);
 if(d.node){const pt=world(e),dx=pt.x-d.start.x,dy=pt.y-d.start.y;if(Math.abs(dx)+Math.abs(dy)>4){change((p,m)=>{p.layout[moduleId]??={positions:{}};p.layout[moduleId].positions[d.node]=[Math.round((d.original[0]+dx)/20)*20,Math.round((d.original[1]+dy)/20)*20];}).catch(error);}else draw();}
 else if(d.placing)addAt(world(e)).catch(error);
});
canvas.addEventListener("wheel",e=>{e.preventDefault();const p=world(e),f=e.deltaY>0?1.12:.89,w=Math.min(100000,Math.max(100,view[2]*f)),s=w/view[2];view=[p.x+(view[0]-p.x)*s,p.y+(view[1]-p.y)*s,w,view[3]*s];setView();},{passive:false});
function fit(){const bs=Object.values(geometry.boxes);if(!bs.length){view=[0,0,1000,650];}else{const x=Math.min(...bs.map(b=>b[0]))-60,y=Math.min(...bs.map(b=>b[1]))-60;view=[x,y,Math.max(400,Math.max(...bs.map(b=>b[0]+b[2]))-x+60),Math.max(300,Math.max(...bs.map(b=>b[1]+b[3]))-y+60)];}setView();}
async function remove(){if(!selected)return;const s=selected;selected=null;await change((p,m)=>{if(s.kind==="node"){m.instances=m.instances.filter(i=>i.id!==s.id);m.nets=m.nets.map(n=>({...n,endpoints:n.endpoints.filter(e=>e[0]!==s.id)})).filter(n=>n.endpoints.length);delete p.layout[moduleId]?.positions[s.id];}else m.nets=m.nets.filter(n=>n.id!==s.id);if(p.layout[moduleId]?.routes)for(const id of Object.keys(p.layout[moduleId].routes))if(!m.nets.some(n=>n.id===id))delete p.layout[moduleId].routes[id];});}
function updateJob(j){const prior=job?.id;job=j;if(!j)return;
 if(prior!==j.id){$("wave-signals").replaceChildren(...Object.keys(j.values).sort().map(k=>{const o=document.createElement("option");o.value=k;o.textContent=k+" ["+j.values[k].length+"]";return o;}));$("wave-start").value="0";$("wave-end").value="";}$("logical-time").textContent="t = "+j.tick+" "+(state.project.simulation.tick_unit||"ns");$("diagnostics").textContent=j.error||JSON.stringify(j.diagnostics,null,2);status(j.state+" · "+j.events+" events"+(j.revision!==state.revision?" · older revision":""));draw();}
async function start(){generation++;const bench=state.project.testbenches.find(b=>b.id===$("bench-id").value);updateJob(await api("start",{revision:state.revision,until:Number($("until").value),bench:bench?.id}));}
async function action(a){if(!job||job.revision!==state.revision)await start();updateJob(await api("job",{id:job.id,action:a}));}
async function pump(g){if(g!==generation||job?.state!=="running")return;const id=job.id,j=await api("job",{id,action:"advance"});if(g!==generation||job?.id!==id)return;updateJob(j);if(j.state==="running")setTimeout(()=>pump(g).catch(error),25);else await wave();}
async function wave(){if(!job)return;let signals=[...$("wave-signals").selectedOptions].map(o=>o.value);
 if($("expand-bus").checked)signals=signals.flatMap(k=>Array.from({length:job.values[k].length},(_,i)=>k+"["+i+"]"));
 const start=Number($("wave-start").value),end=$("wave-end").value===""?job.tick:Number($("wave-end").value);
 const data=await api("waveform",{theme:$("theme").value,start,end,signals:signals.length?signals:undefined});$("wave-image").src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(data.svg);}
function download(name,content,type){const u=URL.createObjectURL(new Blob([content],{type})),a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
on("recover",async()=>{if(!confirm("Restore the unsaved recovery checkpoint?"))return;generation++;state=await api("recover",{revision:state.revision});job=null;moduleId=state.project.top_module;selected=null;await refresh();fit();status("Recovered checkpoint");});
on("new",async()=>{if(!confirm("Discard the current unsaved design?"))return;generation++;state=await api("new",{revision:state.revision});job=null;moduleId=state.project.top_module;selected=null;await refresh();fit();});
on("open",async()=>{if(state.recovery_available&&!confirm("Discard the current unsaved design?"))return;const names=await api("files"),name=prompt("Workspace project filename:\n"+names.join("\n"));if(!name)return;generation++;state=await api("open",{name,revision:state.revision});job=null;moduleId=state.project.top_module;selected=null;await refresh();fit();});
on("save",async()=>{const name=state.filename||prompt("Workspace filename","circuit.acircuit.json");if(!name)return;state=await api("save",{name,revision:state.revision});status("Saved "+name);});
for(const id of ["undo","redo"])on(id,async()=>{state=await api("history",{revision:state.revision,redo:id==="redo"});selected=null;await refresh();});
on("validate",async()=>{const d=await api("validate",{});$("diagnostics").textContent=JSON.stringify(d,null,2);status("Valid design");});
on("fit",fit);on("delete",remove);
on("apply-params",async()=>{if(!selected)return;const params=JSON.parse($("params").value);await change((p,m)=>{if(selected.kind==="node")m.instances.find(i=>i.id===selected.id).params=params;else{p.layout[moduleId]??={positions:{}};p.layout[moduleId].routes??={};p.layout[moduleId].routes[selected.id]=params;}});});
on("run",async()=>{await start();await action("resume");await pump(generation);});
on("pause",async()=>{generation++;if(job)await action("pause");});
on("step",async()=>{generation++;await action("step");await wave();});
on("delta",async()=>{generation++;await action("delta");await wave();});
on("clock-step",async()=>{generation++;await action("clock");await wave();});
on("reset",start);on("cancel",async()=>{generation++;if(job)await action("cancel");});
on("wave",wave);
on("preview",async()=>{const d=await api("preview",{module:moduleId,theme:$("theme").value});download("circuit.svg",d.svg,"image/svg+xml");});
on("export-trace",async()=>{const format=$("trace-format").value,d=await api("export",{format});download("trace."+format,d.text,"text/plain");});
function addRow(expect){const row=document.createElement("div");row.className="bench-row";const fields=expect?["tick","signal","value","mask"]:["tick","driver","value"];const inputs={};for(const field of fields){const input=document.createElement("input");input.placeholder=field;input.setAttribute("aria-label",field);if(field==="tick"){input.type="number";input.value="0";}inputs[field]=input;row.append(input);}const apply=document.createElement("button");apply.textContent="Append";apply.onclick=()=>{try{const entry={};for(const field of fields){if(field==="mask"&&!inputs[field].value)continue;entry[field]=field==="tick"?Number(inputs[field].value):inputs[field].value;}const target=$(expect?"expect":"stimuli"),rows=JSON.parse(target.value);rows.push(entry);target.value=JSON.stringify(rows,null,2);row.remove();}catch(e){error(e);}};const remove=document.createElement("button");remove.textContent="Cancel";remove.onclick=()=>row.remove();row.append(apply,remove);$("bench-rows").append(row);}
on("add-stimulus",()=>addRow(false));on("add-expect",()=>addRow(true));
on("load-bench",()=>{const b=state.project.testbenches.find(x=>x.id===$("bench-id").value);if(!b)throw new Error("Unknown bench");$("stimuli").value=JSON.stringify(b.stimuli,null,2);$("expect").value=JSON.stringify(b.expect,null,2);$("until").value=b.until;});
on("save-bench",async()=>{const id=$("bench-id").value,b={id,stimuli:JSON.parse($("stimuli").value),expect:JSON.parse($("expect").value),until:Number($("until").value)};await change(p=>{p.testbenches=p.testbenches.filter(x=>x.id!==id);p.testbenches.push(b);});});
on("test-bench",async()=>{try{const d=await api("bench",{revision:state.revision,bench:$("bench-id").value});$("diagnostics").textContent=JSON.stringify(d,null,2);status("Testbench passed");}catch(e){if(e.data?.failures){$("diagnostics").textContent=JSON.stringify(e.data.failures,null,2);$("cursor").value=e.data.failures[0].tick;status("Testbench failed");}else throw e;}});
on("add-module",async()=>{const id=prompt("Module identifier");if(!id)return;const ports=JSON.parse(prompt("Module ports JSON","[]")||"[]");await change(p=>{p.modules.push({id,ports,instances:[],nets:[]});p.layout[id]={positions:{}};});moduleId=id;await refresh();});
on("insert-module",()=>{const id=prompt("Module to instantiate",state.project.modules.find(m=>m.id!==moduleId)?.id||"");if(!id)return;placing={kind:"module",params:{module:id}};status("Place module on canvas");});
$("modules").onchange=()=>{moduleId=$("modules").value;selected=null;firstPin=null;refresh().then(fit).catch(error);};
$("search").oninput=palette;
$("theme").onchange=()=>{document.body.className=$("theme").value;draw();wave().catch(error);};
$("cursor").onchange=async()=>{try{if(!job)return;const t=Number($("cursor").value),vals={};for(const signal of Object.keys(job.values).slice(0,20)){const d=await api("trace",{signal,start:t,end:t});vals[signal]=d.value;}$("cursor-values").textContent=JSON.stringify(vals,null,2);}catch(e){error(e);}};
document.addEventListener("keydown",e=>{if(e.target.matches("input,textarea,select"))return;if(e.key==="Delete")remove().catch(error);if(e.key==="Escape"){placing=null;firstPin=null;selected=null;draw();inspect();palette();}if(e.ctrlKey&&e.key==="z"){e.preventDefault();$("undo").click();}if(e.ctrlKey&&e.key==="y"){e.preventDefault();$("redo").click();}});
(async()=>{state=await api("project");registry=await api("registry");moduleId=state.project.top_module;await refresh();status("Ready — local session");})().catch(error);
