"use strict";
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name="aether-token"]').content, NS="http://www.w3.org/2000/svg";
let state,registry=[],moduleId="main",geometry,placing,selected,firstPin,job,view=[0,0,1000,650],drag,serial=0,generation=0,editing=false;
let selectedNodes=new Set(),selectMode=false,waypointMode=false,contextPath=null,exportId=null;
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
 const prefix=contextPath||((geometry?.contexts?.length===1)?geometry.contexts[0]:null);
 return prefix?(job.values[prefix+"/"+n.id]??"Z".repeat(n.width)):"Z".repeat(n.width);
}
function color(v){return v.includes("X")?"var(--x)":v.includes("Z")?"var(--z)":v.includes("1")?"var(--hi)":"var(--lo)";}
function draw(){
 if(!geometry)return;
 const m=current(),g=$("drawing"),active=document.activeElement;
 const focus=active&&g.contains(active)?{node:active.dataset.node,instance:active.dataset.instance,pin:active.dataset.pin,net:active.dataset.net}:null;
 g.replaceChildren();if(!m)return;
 for(const n of m.nets){
   const route=geometry.routes[n.id];if(!route?.segments.length)continue;
   const value=netValue(n),stroke=color(value);
   const attrs={class:"wire"+(selected?.kind==="net"&&selected.id===n.id?" selected":""),"data-net":n.id,stroke,"stroke-width":n.width>1?4:2};
   if(/[XZ]/.test(value)||route.warnings.length)attrs["stroke-dasharray"]="6 5";
   const wire=el("g",{"data-net":n.id,tabindex:0,role:"button","aria-label":n.id+" "+n.width+" bit net "+value,"aria-pressed":String(selected?.kind==="net"&&selected.id===n.id)});
   for(const [a,b] of route.segments)wire.append(el("line",{...attrs,x1:a[0],y1:a[1],x2:b[0],y2:b[1]}));
   for(const [x,y] of route.junctions)wire.append(el("circle",{cx:x,cy:y,r:4,fill:stroke,"data-net":n.id}));
   if(route.label)wire.append(el("text",{x:route.label[0],y:route.label[1]+10,fill:stroke,"font-size":11,"data-net":n.id},n.id+" "+value.slice(0,20)));
   wire.append(el("title",{},n.id+" ["+n.width+"] "+value+(route.warnings.length?" · "+route.warnings.join(", "):"")));
   const selectWire=()=>{selectedNodes.clear();selected={kind:"net",id:n.id};inspect();draw();};
   wire.onclick=e=>{e.stopPropagation();selectWire();};wire.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();selectWire();}};g.append(wire);
 }
 const order=state.project.layout[moduleId]?.z_order||[];
 const invalid=new Set(geometry.diagnostics.filter(d=>["WIDTH_MISMATCH","UNKNOWN_ENDPOINT","COMPONENT_OVERLAP"].includes(d.code)).flatMap(d=>d.objects));
 for(const i of [...m.instances].sort((a,b)=>(order.indexOf(a.id)-order.indexOf(b.id))||a.id.localeCompare(b.id))){
   const b=geometry.boxes[i.id];if(!b)continue;const [x,y,w,h]=b;
   const group=el("g",{"data-node":i.id,transform:"translate(0 0)",tabindex:0,role:"button","aria-pressed":String(selectedNodes.has(i.id)),"aria-label":i.id+" "+i.kind+(invalid.has(i.id)?" invalid":"")});
   group.onkeydown=e=>{if(e.target!==group)return;if(e.key==="Enter"||e.key===" "){e.preventDefault();chooseNode(i.id,e.shiftKey);}};
   group.append(el("rect",{x,y,width:w,height:h,rx:7,class:"node"+(selectedNodes.has(i.id)||(selected?.kind==="node"&&selected.id===i.id)?" selected":"")+(invalid.has(i.id)?" invalid":""),"data-node":i.id}));
   group.append(el("text",{x:x+10,y:y+18,class:"node-text","font-weight":700,"font-size":14},i.id));
   group.append(el("text",{x:x+10,y:y+33,fill:"var(--hi)","font-size":10,"pointer-events":"none"},i.kind.toUpperCase()));
   for(const path of geometry.symbols[i.id].paths)group.append(el("polyline",{points:path.map(p=>p.join(",")).join(" "),fill:"none",stroke:"var(--hi)","stroke-width":1.5,"pointer-events":"none"}));
   for(const [cx,cy,r] of geometry.symbols[i.id].rings)group.append(el("circle",{cx,cy,r,fill:"none",stroke:"var(--hi)","pointer-events":"none"}));
   for(const p of geometry.pins.filter(p=>p.instance===i.id)){
     const active=firstPin?.instance===p.instance&&firstPin?.pin===p.pin;
     const c=el("circle",{cx:p.x,cy:p.y,r:6,class:"pin"+(active?" selected":""),"data-instance":p.instance,"data-pin":p.pin,tabindex:0,role:"button","aria-label":i.id+" "+p.pin+" "+p.width+" bit "+p.direction});
     c.append(el("title",{},p.pin+" ["+p.width+"] "+p.direction));c.onclick=e=>{e.stopPropagation();connect(p).catch(error);};
     c.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();connect(p).catch(error);}};
     group.append(c);group.append(el("text",{x:p.x-p.dx*9,y:p.y+(p.dy===1?-8:p.dy===-1?16:4),"text-anchor":p.dx===1?"end":p.dx===-1?"start":"middle",class:"node-text","font-size":11},p.pin+(p.width>1?"["+p.width+"]":"")));
   }g.append(group);
 }
 for(const p of geometry.pins.filter(p=>p.instance==="@")){
    const c=el("circle",{cx:p.x,cy:p.y,r:7,class:"pin","data-instance":"@","data-pin":p.pin,tabindex:0,role:"button","aria-label":"module "+p.pin});
    c.onclick=e=>{e.stopPropagation();connect(p).catch(error);};c.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();connect(p).catch(error);}};g.append(c);g.append(el("text",{x:p.x,y:p.y-10,class:"node-text","font-size":12},p.pin+" ["+p.width+"]"));
 }
 // Rebuilding the SVG must not eject keyboard users from the canvas.
 if(focus){
   const next=[...g.querySelectorAll('[tabindex="0"]')].find(x=>focus.pin!==undefined?x.dataset.instance===focus.instance&&x.dataset.pin===focus.pin:focus.node!==undefined?x.dataset.node===focus.node:focus.net!==undefined&&x.dataset.net===focus.net);
   if(next)next.focus({preventScroll:true});else canvas.focus({preventScroll:true});
 }
}
function inspect(){
 const m=current(),i=selected?.kind==="node"?m.instances.find(x=>x.id===selected.id):null;
 $("selection").textContent=selectedNodes.size>1?selectedNodes.size+" components selected":i?i.id+" · "+i.kind:selected?.kind==="net"?selected.id:"Select a component or wire.";
 $("set-input").disabled=!i||i.kind!=="switch"||selectedNodes.size>1;
 $("params").value=i?JSON.stringify(i.params,null,2):selected?.kind==="net"?JSON.stringify(state.project.layout[moduleId]?.routes?.[selected.id]||[]):"";
}
function palette(){
 $("palette").replaceChildren();
 const filtered=registry.filter(x=>x.kind.includes($("search").value.toLowerCase()));
 for(const category of [...new Set(filtered.map(x=>x.category))]){
   const title=document.createElement("div");title.className="category";title.textContent=category;$("palette").append(title);
   for(const x of filtered.filter(x=>x.category===category)){
     const b=document.createElement("button");b.textContent=x.kind;b.dataset.kind=x.kind;b.classList.toggle("active",placing?.kind===x.kind);
     b.onclick=()=>{placing=x;firstPin=null;selectMode=false;waypointMode=false;status("Place "+x.kind+" on canvas");palette();};$("palette").append(b);
   }
 }
}
async function refresh(){
 const ids=new Set((current()?.instances||[]).map(i=>i.id));selectedNodes=new Set([...selectedNodes].filter(id=>ids.has(id)));if(!selected)selectedNodes.clear();
 if(!state.project.modules.some(m=>m.id===moduleId))moduleId=state.project.top_module;
 $("project-name").textContent=state.project.name;$("revision").textContent="rev "+state.revision;
 $("modules").replaceChildren(...state.project.modules.map(m=>{const o=document.createElement("option");o.value=m.id;o.textContent=m.id;return o;}));$("modules").value=moduleId;
 geometry=await api("geometry",{module:moduleId});
 if(!geometry.contexts.includes(contextPath))contextPath=geometry.contexts.length===1?geometry.contexts[0]:null;
 $("module-context").replaceChildren(new Option("No unique live context",""),...geometry.contexts.map(p=>new Option(p,p)));$("module-context").value=contextPath||"";
 draw();inspect();palette();if(geometry.diagnostics.length)$("diagnostics").textContent=JSON.stringify(geometry.diagnostics,null,2);
}
async function change(mutator){
 if(editing)throw new Error("Edit already in progress");editing=true;
 try{const p=clone(state.project);if(mutator(p,current(p))===false)return;state=await api("edit",{revision:state.revision,project:p});await refresh();status("Edited revision "+state.revision);}finally{editing=false;}
}
function newId(prefix,m){let id;do{id=prefix+(++serial);}while(m.instances.some(x=>x.id===id)||m.nets.some(x=>x.id===id));return id;}
async function addAt(pt){
 if(!placing)return;const kind=placing.kind,params=clone(placing.params);placing=null;
 await change((p,m)=>{const id=newId(kind==="module"?"mod":kind,m);m.instances.push({id,kind,params});p.layout[moduleId]??={positions:{}};p.layout[moduleId].positions[id]=[Math.round(pt.x/20)*20,Math.round(pt.y/20)*20];selected={kind:"node",id};selectedNodes=new Set([id]);});
}
async function connect(pin){
 if(!firstPin){firstPin=pin;draw();status("Select second pin");return;}
 const a=firstPin,b=pin;firstPin=null;
 if(a.instance===b.instance&&a.pin===b.pin){draw();return;}
 if(a.width!==b.width){draw();throw new Error("Pin widths differ");}
 await change((p,m)=>{
   const na=netFor(m,a.instance,a.pin),nb=netFor(m,b.instance,b.pin);
   if(na&&nb&&na!==nb){if(!confirm("Join these two logical nets?")){status("Net join cancelled");return false;}na.endpoints.push(...nb.endpoints);m.nets=m.nets.filter(n=>n!==nb);if(p.layout[moduleId]?.routes)delete p.layout[moduleId].routes[nb.id];selected={kind:"net",id:na.id};}
   else if(na||nb){const n=na||nb,x=na?b:a;if(!n.endpoints.some(e=>e[0]===x.instance&&e[1]===x.pin))n.endpoints.push([x.instance,x.pin]);selected={kind:"net",id:n.id};}
   else{const id=newId("net",m);m.nets.push({id,width:a.width,endpoints:[[a.instance,a.pin],[b.instance,b.pin]]});selected={kind:"net",id};}
   selectedNodes.clear();
 });
 draw();
}
function chooseNode(node,add=false){
 if(add){if(selectedNodes.has(node))selectedNodes.delete(node);else selectedNodes.add(node);}
 else if(!selectedNodes.has(node))selectedNodes=new Set([node]);
 selected=selectedNodes.size?{kind:"node",id:node}:null;
 if(selected&&!selectedNodes.has(selected.id))selected.id=[...selectedNodes][0];inspect();draw();
}
canvas.addEventListener("pointerdown",e=>{
 if(e.button!==0||e.target.closest("[data-pin], [data-net]"))return;
 const pt=world(e),node=e.target.closest("[data-node]")?.dataset.node;
 if(waypointMode&&!node){drag={waypoint:true,start:pt};}
 else if(node&&!placing){chooseNode(node,e.shiftKey);if(!selectedNodes.has(node))return;drag={nodes:[...selectedNodes],start:pt,original:Object.fromEntries([...selectedNodes].map(id=>[id,geometry.boxes[id].slice(0,2)]))};}
 else if(!placing&&(selectMode||e.shiftKey)){drag={select:true,start:pt};$("selection-overlay").replaceChildren(el("rect",{x:pt.x,y:pt.y,width:0,height:0,class:"selection-box"}));}
 else{drag={start:pt,client:[e.clientX,e.clientY],view:[...view],placing:!!placing};}
 canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener("pointermove",e=>{
 if(!drag)return;
 const pt=world(e);
 if(drag.nodes){const dx=pt.x-drag.start.x,dy=pt.y-drag.start.y;for(const id of drag.nodes){const g=[...$("drawing").children].find(x=>x.dataset.node===id);if(g)g.setAttribute("transform","translate("+dx+" "+dy+")");}}
 else if(drag.select){const x=Math.min(pt.x,drag.start.x),y=Math.min(pt.y,drag.start.y);$("selection-overlay").replaceChildren(el("rect",{x,y,width:Math.abs(pt.x-drag.start.x),height:Math.abs(pt.y-drag.start.y),class:"selection-box"}));}
 else if(!drag.placing&&!drag.waypoint){const rect=canvas.getBoundingClientRect(),dx=(e.clientX-drag.client[0])*view[2]/rect.width,dy=(e.clientY-drag.client[1])*view[3]/rect.height;view=[drag.view[0]-dx,drag.view[1]-dy,drag.view[2],drag.view[3]];setView();}
});
canvas.addEventListener("pointerup",e=>{
 if(!drag)return;const d=drag;drag=null;if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId);
 const pt=world(e);
 if(d.nodes){const dx=pt.x-d.start.x,dy=pt.y-d.start.y;if(Math.abs(dx)+Math.abs(dy)>4){change(p=>{p.layout[moduleId]??={positions:{}};for(const id of d.nodes)p.layout[moduleId].positions[id]=[Math.round((d.original[id][0]+dx)/20)*20,Math.round((d.original[id][1]+dy)/20)*20];}).catch(error);}else draw();}
 else if(d.select){const x0=Math.min(pt.x,d.start.x),x1=Math.max(pt.x,d.start.x),y0=Math.min(pt.y,d.start.y),y1=Math.max(pt.y,d.start.y);selectedNodes=new Set(Object.entries(geometry.boxes).filter(([id,b])=>b[0]>=x0&&b[0]+b[2]<=x1&&b[1]>=y0&&b[1]+b[3]<=y1).map(([id])=>id));selected=selectedNodes.size?{kind:"node",id:[...selectedNodes][0]}:null;$("selection-overlay").replaceChildren();inspect();draw();}
 else if(d.waypoint&&selected?.kind==="net"){change(p=>{p.layout[moduleId]??={positions:{}};p.layout[moduleId].routes??={};p.layout[moduleId].routes[selected.id]??=[];p.layout[moduleId].routes[selected.id].push([Math.round(pt.x/10)*10,Math.round(pt.y/10)*10]);}).catch(error);}
 else if(d.placing)addAt(pt).catch(error);
});
canvas.addEventListener("pointercancel",()=>{drag=null;$("selection-overlay").replaceChildren();draw();});
canvas.addEventListener("wheel",e=>{e.preventDefault();const p=world(e),f=e.deltaY>0?1.12:.89,w=Math.min(100000,Math.max(100,view[2]*f)),s=w/view[2];view=[p.x+(view[0]-p.x)*s,p.y+(view[1]-p.y)*s,w,view[3]*s];setView();},{passive:false});
function fit(){
 let x0=Infinity,y0=Infinity,x1=-Infinity,y1=-Infinity;
 function include(x,y){x0=Math.min(x0,x);y0=Math.min(y0,y);x1=Math.max(x1,x);y1=Math.max(y1,y);}
 for(const [x,y,w,h] of Object.values(geometry.boxes)){include(x,y);include(x+w,y+h);}
 for(const p of geometry.pins){include(p.x-10,p.y-25);include(p.x+(p.instance==="@"?Math.max(20,8*(p.pin.length+6)):10),p.y+15);}
 for(const [id,r] of Object.entries(geometry.routes)){
   for(const [a,b] of r.segments){include(...a);include(...b);}
   if(r.label){const n=current().nets.find(n=>n.id===id);include(...r.label);include(r.label[0]+7*(id.length+1+Math.min(n.width,20)),r.label[1]+15);}
 }
 if(!Number.isFinite(x0))view=[0,0,1000,650];
 else{const w=Math.max(400,x1-x0+120),h=Math.max(300,y1-y0+120);view=[(x0+x1-w)/2,(y0+y1-h)/2,w,h];}
 setView();
}
async function remove(){
 if(!selected&&!selectedNodes.size)return;
 const ids=selected?.kind==="node"?new Set(selectedNodes.size?selectedNodes:[selected.id]):new Set(),s=selected;selected=null;selectedNodes.clear();
 await change((p,m)=>{const l=p.layout[moduleId]||{};
 if(ids.size){m.instances=m.instances.filter(i=>!ids.has(i.id));m.nets=m.nets.map(n=>({...n,endpoints:n.endpoints.filter(e=>!ids.has(e[0]))})).filter(n=>n.endpoints.length);
 for(const id of ids){if(l.positions)delete l.positions[id];if(l.rotation)delete l.rotation[id];}
 if(l.z_order)l.z_order=l.z_order.filter(x=>!ids.has(x));for(const g of Object.keys(l.groups||{})){l.groups[g]=l.groups[g].filter(x=>!ids.has(x));if(!l.groups[g].length)delete l.groups[g];}}
 else if(s?.kind==="net")m.nets=m.nets.filter(n=>n.id!==s.id);
 if(l.routes)for(const id of Object.keys(l.routes))if(!m.nets.some(n=>n.id===id))delete l.routes[id];
 });
}
function updateJob(j){const prior=job?.id;job=j;if(!j)return;
 if(prior!==j.id){$("wave-signals").replaceChildren(...Object.keys(j.values).sort().map(k=>{const o=document.createElement("option");o.value=k;o.textContent=k+" ["+j.values[k].length+"]";return o;}));$("wave-start").value="0";$("wave-end").value="";}$("logical-time").textContent="t = "+j.tick+" "+(state.project.simulation.tick_unit||"ns")+(j.settled?"":" · debug/unsettled");$("run-history").textContent=(j.history||[]).map(h=>"#"+h.id+" "+h.name+" · "+h.state+" · t="+h.tick).join("\n");$("diagnostics").textContent=j.error||JSON.stringify(j.diagnostics,null,2);status(j.state+" · "+j.events+" events"+(j.revision!==state.revision?" · older revision":""));draw();}
async function start(){generation++;const bench=state.project.testbenches.find(b=>b.id===$("bench-id").value);updateJob(await api("start",{revision:state.revision,until:Number($("until").value),bench:bench?.id}));}
async function action(a){if(!job||job.revision!==state.revision)await start();updateJob(await api("job",{id:job.id,action:a}));}
async function pump(g){if(g!==generation||job?.state!=="running")return;const id=job.id,j=await api("job",{id,action:"advance"});if(g!==generation||job?.id!==id)return;updateJob(j);if(j.state==="running")setTimeout(()=>pump(g).catch(error),25);else await wave();}
function waveSelection(){return [...$("wave-signals").selectedOptions].map(o=>o.value);}
async function wave(){
 if(!job||job.last_settled_tick<0)return;
 let signals=waveSelection();
 if($("expand-bus").checked){
   const parts=$("bit-range").value.trim().split(":").map(Number),lo=parts[0],hi=parts.length===2?parts[1]:lo;
   if(!Number.isInteger(lo)||!Number.isInteger(hi)||lo<0||hi<lo||hi-lo>31)throw new Error("Choose a bit range of at most 32 bits");
   signals=signals.flatMap(k=>Array.from({length:Math.max(0,Math.min(hi,job.values[k].length-1)-lo+1)},(_,i)=>k+"["+(i+lo)+"]"));
 }
 if(signals.length>32)throw new Error("Choose at most 32 displayed traces");
 const max=job.last_settled_tick,start=Math.min(max,Number($("wave-start").value)),end=Math.min(max,$("wave-end").value===""?max:Number($("wave-end").value));
 const data=await api("waveform",{theme:$("theme").value,start,end,signals:signals.length?signals:undefined,cursor:Number($("cursor").value)});$("wave-image").src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(data.svg);
}
async function cursorValues(){
 if(!job||job.last_settled_tick<0)return;
 const t=Math.max(0,Math.min(job.last_settled_tick,Number($("cursor").value)));$("cursor").value=t;
 const vals={},signals=waveSelection();for(const signal of (signals.length?signals:Object.keys(job.values).slice(0,20))){const d=await api("trace",{signal,start:t,end:t});vals[signal]=d.value;}$("cursor-values").textContent=JSON.stringify(vals,null,2);await wave();
}
function waveWindow(scale,shift=0){
 if(!job||job.last_settled_tick<0)return;const max=job.last_settled_tick,a=Number($("wave-start").value),b=$("wave-end").value===""?max:Number($("wave-end").value);
 const size=Math.max(1,Math.min(max+1,Math.round((b-a||1)*scale))),mid=(a+b)/2+shift*(b-a||1);
 const start=Math.max(0,Math.min(Math.max(0,max-size),Math.round(mid-size/2)));$("wave-start").value=start;$("wave-end").value=Math.min(max,start+size);return wave();
}
function download(name,content,type){const u=URL.createObjectURL(new Blob([content],{type})),a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
on("recover",async()=>{if(!confirm("Restore the unsaved recovery checkpoint?"))return;generation++;state=await api("recover",{revision:state.revision});job=null;moduleId=state.project.top_module;selected=null;await refresh();fit();status("Recovered checkpoint");});
on("new",async()=>{if(!confirm("Discard the current unsaved design?"))return;generation++;state=await api("new",{revision:state.revision});job=null;moduleId=state.project.top_module;selected=null;await refresh();fit();});
on("open",async()=>{if(state.recovery_available&&!confirm("Discard the current unsaved design?"))return;const names=await api("files"),name=prompt("Workspace project filename:\n"+names.join("\n"));if(!name)return;generation++;state=await api("open",{name,revision:state.revision});job=null;moduleId=state.project.top_module;selected=null;await refresh();fit();});
on("save",async()=>{const name=state.filename||prompt("Workspace filename","circuit.acircuit.json");if(!name)return;state=await api("save",{name,revision:state.revision});status("Saved "+name);});
for(const id of ["undo","redo"])on(id,async()=>{state=await api("history",{revision:state.revision,redo:id==="redo"});selected=null;await refresh();});
on("validate",async()=>{const d=await api("validate",{});$("diagnostics").textContent=JSON.stringify(d,null,2);status("Valid design");});
on("fit",fit);on("delete",remove);
on("apply-params",async()=>{if(!selected)return;const params=JSON.parse($("params").value);await change((p,m)=>{if(selected.kind==="node")m.instances.find(i=>i.id===selected.id).params=params;else{p.layout[moduleId]??={positions:{}};p.layout[moduleId].routes??={};p.layout[moduleId].routes[selected.id]=params;}});});
on("run",async()=>{if(!job||job.revision!==state.revision||!["paused","running"].includes(job.state))await start();generation++;await action("resume");await pump(generation);});
on("pause",async()=>{generation++;if(job)await action("pause");});
on("step",async()=>{generation++;await action("step");await wave();});
on("delta",async()=>{generation++;await action("delta");await wave();});
on("clock-step",async()=>{generation++;await action("clock");await wave();});
on("reset",start);on("cancel",async()=>{generation++;if(job)await action("cancel");});
on("wave",wave);
on("preview",async()=>{const d=await api("preview",{module:moduleId,theme:$("theme").value,instance_path:contextPath||undefined});download("circuit.svg",d.svg,"image/svg+xml");});
on("export-trace",async()=>{const format=$("trace-format").value,signals=waveSelection(),d=await api("export",{format,signals:signals.length?signals:undefined});download("trace."+format,d.text,"text/plain");});
function addRow(expect){const row=document.createElement("div");row.className="bench-row";const fields=expect?["tick","signal","value","mask"]:["tick","driver","value"];const inputs={};for(const field of fields){const input=document.createElement("input");input.placeholder=field;input.setAttribute("aria-label",field);if(field==="tick"){input.type="number";input.value="0";}inputs[field]=input;row.append(input);}const apply=document.createElement("button");apply.textContent="Append";apply.onclick=()=>{try{const entry={};for(const field of fields){if(field==="mask"&&!inputs[field].value)continue;entry[field]=field==="tick"?Number(inputs[field].value):inputs[field].value;}const target=$(expect?"expect":"stimuli"),rows=JSON.parse(target.value);rows.push(entry);target.value=JSON.stringify(rows,null,2);row.remove();}catch(e){error(e);}};const remove=document.createElement("button");remove.textContent="Cancel";remove.onclick=()=>row.remove();row.append(apply,remove);$("bench-rows").append(row);}
on("add-stimulus",()=>addRow(false));on("add-expect",()=>addRow(true));
on("load-bench",()=>{const b=state.project.testbenches.find(x=>x.id===$("bench-id").value);if(!b)throw new Error("Unknown bench");$("stimuli").value=JSON.stringify(b.stimuli,null,2);$("expect").value=JSON.stringify(b.expect,null,2);$("until").value=b.until;});
on("save-bench",async()=>{const id=$("bench-id").value,b={id,stimuli:JSON.parse($("stimuli").value),expect:JSON.parse($("expect").value),until:Number($("until").value)};await change(p=>{p.testbenches=p.testbenches.filter(x=>x.id!==id);p.testbenches.push(b);});});
on("test-bench",async()=>{
 const d=await api("bench",{revision:state.revision,bench:$("bench-id").value});updateJob(d.job);
 if(d.pass){$("diagnostics").textContent=JSON.stringify(d,null,2);status("Testbench passed");return;}
 const fail=d.failures[0];$("diagnostics").textContent=JSON.stringify(d.failures,null,2);
 for(const o of $("wave-signals").options)o.selected=o.value===fail.signal;
 $("cursor").value=fail.tick;$("wave-start").value=Math.max(0,fail.tick-5);$("wave-end").value=Math.min(job.last_settled_tick,fail.tick+5);
 await cursorValues();status("Testbench failed");
});
on("add-module",async()=>{const id=prompt("Module identifier");if(!id)return;const ports=JSON.parse(prompt("Module ports JSON","[]")||"[]");await change(p=>{p.modules.push({id,ports,instances:[],nets:[]});p.layout[id]={positions:{}};});moduleId=id;await refresh();});
on("insert-module",()=>{const id=prompt("Module to instantiate",state.project.modules.find(m=>m.id!==moduleId)?.id||"");if(!id)return;placing={kind:"module",params:{module:id}};status("Place module on canvas");});
$("modules").onchange=()=>{moduleId=$("modules").value;selected=null;selectedNodes.clear();contextPath=null;firstPin=null;refresh().then(fit).catch(error);};
$("search").oninput=palette;
$("theme").onchange=()=>{document.body.className=$("theme").value;draw();wave().catch(error);};
$("cursor").onchange=()=>cursorValues().catch(error);
$("module-context").onchange=()=>{contextPath=$("module-context").value||null;draw();};
on("select-mode",()=>{selectMode=!selectMode;waypointMode=false;placing=null;$("select-mode").setAttribute("aria-pressed",String(selectMode));status(selectMode?"Drag a selection rectangle":"Pan mode");});
on("rotate",async()=>{if(!selectedNodes.size)return;await change(p=>{const l=p.layout[moduleId]??={positions:{}};l.rotation??={};for(const id of selectedNodes)l.rotation[id]=((l.rotation[id]||0)+90)%360;});});
on("front",async()=>{if(!selectedNodes.size)return;await change((p,m)=>{const l=p.layout[moduleId]??={positions:{}};l.z_order=[...(l.z_order||[]).filter(id=>!selectedNodes.has(id)),...selectedNodes];});});
on("group",async()=>{if(selectedNodes.size<2)return;const id=prompt("Group identifier");if(!id)return;await change(p=>{const l=p.layout[moduleId]??={positions:{}};l.groups??={};l.groups[id]=[...selectedNodes];});});
on("waypoint",()=>{if(selected?.kind!=="net")throw new Error("Select a wire first");waypointMode=!waypointMode;selectMode=false;placing=null;status(waypointMode?"Click canvas to append route waypoints":"Waypoint mode off");});
on("clear-route",async()=>{if(selected?.kind!=="net")return;await change(p=>{if(p.layout[moduleId]?.routes)delete p.layout[moduleId].routes[selected.id];});});
on("auto-layout",async()=>{if(!confirm("Replace positions and manual routes for this module?"))return;state=await api("auto-layout",{revision:state.revision,module:moduleId});await refresh();fit();status("Edited revision "+state.revision);});
on("set-input",async()=>{
 const i=current().instances.find(x=>x.id===selected?.id);if(!i||i.kind!=="switch")return;
 const value=prompt("Exact bit value",i.params.initial||"0");if(value===null)return;
 if(job&&job.revision===state.revision&&["paused","running"].includes(job.state)&&contextPath){
   updateJob(await api("switch",{id:job.id,driver:contextPath+"/"+i.id,value,tick:job.tick+1}));
 }else await change((p,m)=>{m.instances.find(x=>x.id===i.id).params.initial=value;});
});
on("load-example",async()=>{const name=$("examples").value;if(!name)return;if(state.recovery_available&&!confirm("Discard unsaved edits?"))return;
 generation++;state=await api("example",{revision:state.revision,name});job=null;moduleId=state.project.top_module;contextPath=null;selected=null;selectedNodes.clear();await refresh();fit();
 const b=state.project.testbenches[0];if(b){$("bench-id").value=b.id;$("load-bench").click();}status("Loaded example");
});
on("wave-in",()=>waveWindow(.5));on("wave-out",()=>waveWindow(2));on("wave-left",()=>waveWindow(1,-.5));on("wave-right",()=>waveWindow(1,.5));
on("wave-fit",()=>{$("wave-start").value=0;$("wave-end").value="";return wave();});
on("next-transition",async()=>{const signal=waveSelection()[0];if(!signal||!job)throw new Error("Select a signal");const c=await api("trace-next",{signal,tick:Number($("cursor").value),direction:"next"});if(!c){status("No later settled transition");return;}$("cursor").value=c.tick;await cursorValues();});
$("signal-search").oninput=()=>{const q=$("signal-search").value.toLowerCase();for(const o of $("wave-signals").options)o.hidden=!o.value.toLowerCase().includes(q);};
on("add-clock",()=>{const row={op:"clock",tick:Number(prompt("Start tick","0")),driver:prompt("Switch driver","main/clock"),initial:prompt("Initial level","0"),high:Number(prompt("High ticks","5")),low:Number(prompt("Low ticks","5")),cycles:Number(prompt("Cycles","2"))};if(!row.driver)return;const rows=JSON.parse($("stimuli").value);rows.push(row);$("stimuli").value=JSON.stringify(rows,null,2);});
async function watchExport(id){
 const e=await api("export-status");if(!e||e.id!==id)return;
 $("export-status").textContent=e.state+(e.error?" · "+e.error:"")+" · "+e.name;
 if(e.state==="running")setTimeout(()=>watchExport(id).catch(error),300);
}
on("export-start",async()=>{const format=$("media-format").value,name=$("media-name").value;const e=await api("export-start",{revision:state.revision,options:{format,name,module:moduleId,instance_path:contextPath||undefined,theme:$("theme").value,width:Number($("media-width").value),height:Number($("media-height").value),frames:Number($("media-frames").value),fps:Number($("media-fps").value)}});exportId=e.id;await watchExport(e.id);});
on("export-cancel",async()=>{if(exportId!==null)await api("export-cancel",{id:exportId});});
async function installGenerated(next){
 generation++;state=next;job=null;moduleId=state.project.top_module;contextPath=null;selected=null;selectedNodes.clear();firstPin=null;
 await refresh();fit();status("Edited revision "+state.revision);
}
on("hdl-import",async()=>{
 const result=await api("hdl-import",{revision:state.revision,source:$("hdl-source").value});
 await installGenerated(result.state);$("hdl-result").textContent=JSON.stringify(result.source_map,null,2);
});
on("hdl-export",async()=>{
 const result=await api("hdl-export",{revision:state.revision});
 $("hdl-source").value=result.source;$("hdl-result").textContent=JSON.stringify({top:result.top,ports:result.ports,model:result.model},null,2);
});
on("expression-build",async()=>{const result=await api("expression",{revision:state.revision,expression:$("expression").value,variables:JSON.parse($("expression-vars").value)});await installGenerated(result);$("hdl-result").textContent="Editable synthesized circuit";});
on("analog-example",()=>{
 $("analog-project").value=JSON.stringify({schema_version:1,kind:"aether-analog",name:"RC step and low-pass",nodes:["0","in","out"],components:[{id:"V1",kind:"V",p:"in",n:"0",dc:0,ac_magnitude:1,steps:[{time:.00001,value:1}]},{id:"R1",kind:"R",p:"in",n:"out",value:1000},{id:"C1",kind:"C",p:"out",n:"0",value:.000001,initial:0}]},null,2);
});
on("analog-run",async()=>{
 const result=await api("analog-run",{revision:state.revision,project:JSON.parse($("analog-project").value),options:JSON.parse($("analog-options").value),theme:$("theme").value});
 $("analog-result").textContent=JSON.stringify({status:result.result.status,model:result.result.model,final:result.result.samples?.at(-1)||result.result.voltages||result.result.diagnostics},null,2);
 $("analog-diagram").src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(result.schematic);
 if(result.plot)$("analog-plot").src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(result.plot);else $("analog-plot").removeAttribute("src");
});
on("story-example",()=>{
 if(!state.filename||!state.project.testbenches.length)throw new Error("Save a circuit with a testbench first");
 const scene={kind:"circuit",source:state.filename,bench:state.project.testbenches[0].id,frames:24,caption:"Trace-driven lesson"};
 $("story-document").value=JSON.stringify({schema_version:1,title:state.project.name,fps:24,width:1280,height:720,scenes:[scene,{...scene,caption:"Replay and inspect"}]},null,2);$("story-frame").value=0;
});
async function storyPreview(){
 const d=await api("story-preview",{revision:state.revision,document:JSON.parse($("story-document").value),frame:Number($("story-frame").value)});
 $("story-frame").max=d.frames-1;$("story-result").textContent="Scene "+(d.scene+1)+" · tick "+d.tick+" · "+d.frames+" frames";
 $("story-image").src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(d.svg);
}
on("story-preview",storyPreview);
on("story-last",async()=>{const doc=JSON.parse($("story-document").value);$("story-frame").value=doc.scenes.reduce((n,s)=>n+s.frames,0)-1;await storyPreview();});
on("story-save",async()=>{const d=await api("story-save",{revision:state.revision,name:$("story-name").value,document:JSON.parse($("story-document").value)});$("story-result").textContent="Saved "+d.identity;});
on("story-open",async()=>{const d=await api("story-open",{revision:state.revision,name:$("story-name").value});$("story-document").value=JSON.stringify(d.document,null,2);$("story-frame").value=0;await storyPreview();});
document.addEventListener("keydown",e=>{if(e.target.matches("input,textarea,select"))return;if(e.key==="Delete")remove().catch(error);if(e.key==="Escape"){placing=null;firstPin=null;selected=null;selectedNodes.clear();waypointMode=false;selectMode=false;$("select-mode").setAttribute("aria-pressed","false");draw();inspect();palette();}if(e.ctrlKey&&e.key==="z"){e.preventDefault();$("undo").click();}if(e.ctrlKey&&e.key==="y"){e.preventDefault();$("redo").click();}});
(async()=>{state=await api("project");registry=await api("registry");const examples=await api("examples");$("examples").replaceChildren(...examples.map(x=>new Option(x.name,x.id)));moduleId=state.project.top_module;await refresh();status("Ready — local session");})().catch(error);
