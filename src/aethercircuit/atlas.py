"""Deterministic print-detail archive; geometry and electrical truth stay shared."""
import hashlib
import io
import textwrap
import zipfile
from .geometry import geometry,instance_paths
from .model import canonical,design_hash,indexed,project_hash
from .render import Scene,THEMES,scene,svg,raster
from .storage import atomic_write

MAX_PAGES=128
MAX_BYTES=64*1024*1024

def detail_windows(g,width,height):
    """Cover every component envelope and boundary-port label in at least one tile."""
    # 1.15 px/world unit gives ordinary 10-unit pin text ~11.5 px.
    w=(width-60)/1.15;h=(height-85-(100 if width<520 else 76))/1.15
    targets={k:list(b) for k,b in g["boxes"].items()}
    for p in g["pins"]:
        if p["instance"]=="@":
            targets["@"+p["pin"]]=[p["x"]-50,p["y"]-25,110+7*len(p["pin"]),45]
    windows=[];remaining=set(targets)
    while remaining:
        key=min(remaining,key=lambda k:(targets[k][0],targets[k][1],k))
        x,y,bw,bh=targets[key]
        ww=max(w,bw+100);hh=max(h,bh+100)
        x0=x-50;y0=y-50
        contained=sorted(k for k in remaining if
            x0+20<=targets[k][0] and y0+20<=targets[k][1] and
            targets[k][0]+targets[k][2]<=x0+ww-20 and targets[k][1]+targets[k][3]<=y0+hh-20)
        if key not in contained:raise RuntimeError("detail coverage invariant")
        windows.append({"viewport":[x0,y0,ww,hh],"objects":contained,"scale":min((width-60)/ww,(height-85-(100 if width<520 else 76))/hh,2)})
        remaining.difference_update(contained)
        if len(windows)>MAX_PAGES:raise ValueError("detail atlas page cap; export a smaller module")
    return windows

def connection_inventory(project,module,values,context):
    m=indexed(project["modules"])[module];g=geometry(project,module)
    nets={tuple(e):n["id"] for n in m["nets"] for e in n["endpoints"]}
    nodes=[]
    for i in sorted(m["instances"],key=lambda i:i["id"]):
        pins=[{"pin":p["pin"],"direction":p["direction"],"width":p["width"],"net":nets.get((i["id"],p["pin"]))} for p in g["pins"] if p["instance"]==i["id"]]
        nodes.append({"id":i["id"],"kind":i["kind"],"pins":pins})
    return {"components":nodes,"ports":[{"pin":p["pin"],"width":p["width"],"direction":p["direction"],"net":nets.get(("@",p["pin"]))} for p in g["pins"] if p["instance"]=="@"],
            "nets":[{"id":n["id"],"width":n["width"],"value":values.get(context+"/"+n["id"]) if context else None,"endpoints":sorted(n["endpoints"])} for n in sorted(m["nets"],key=lambda n:n["id"])]}

def register_lines(inv,width):
    # No identifiers are truncated; long tokens wrap onto continuation lines.
    chars=max(20,(width-90)//10)
    def wrap(value):
        return textwrap.wrap(value,width=chars,subsequent_indent="    ",break_long_words=True,break_on_hyphens=False) or [""]
    for n in inv["nets"]:
        v=n["value"]
        display="unobserved" if v is None else v if len(v)<=48 else v[:48]+"... (full value in inventory.json)"
        yield from wrap("NET "+n["id"]+"  ["+str(n["width"])+"]  "+display)
        yield from wrap("    "+", ".join(i+"."+p for i,p in n["endpoints"]))
    for i in inv["components"]:
        yield from wrap("COMPONENT "+i["id"]+"  "+i["kind"].upper())
        for p in i["pins"]:
            yield from wrap("    "+p["pin"]+" ["+str(p["width"])+"] "+p["direction"]+"  ->  "+(p["net"] or "(unconnected)"))
    for p in inv["ports"]:
        yield from wrap("PORT "+p["pin"]+" ["+str(p["width"])+"]  ->  "+(p["net"] or "(unconnected)"))

def export_atlas(project,path,*,sim=None,module=None,instance_path=None,width=1920,height=1080,theme="textbook",overwrite=False,cancel=None):
    if type(width) is not int or type(height) is not int or not 640<=width<=3840 or not 480<=height<=2160:raise ValueError("atlas requires at least 640x480")
    if theme not in THEMES:raise ValueError("unknown atlas theme")
    module=module or project["top_module"]
    if sim is not None and (not sim.complete or not sim.settled or sim.design.hash!=design_hash(project)):raise ValueError("atlas requires matching completed trace")
    values=sim.snapshot() if sim is not None else {}
    paths=instance_paths(project,module)
    if instance_path is not None and instance_path not in paths:raise ValueError("invalid instance context")
    context=instance_path or (paths[0] if len(paths)==1 else None)
    g=geometry(project,module);windows=detail_windows(g,width,height)
    inv=connection_inventory(project,module,values,context)
    payload={};total=0
    def add(name,data):
        nonlocal total
        if cancel and cancel():raise RuntimeError("CANCELLED")
        total+=len(data)
        if total>MAX_BYTES:raise ValueError("atlas payload cap")
        payload[name]=data
    def png(pic):
        buf=io.BytesIO();raster(pic).save(buf,format="PNG");return buf.getvalue()
    common={"module":module,"instance_path":context,"width":width,"height":height,"theme":theme}
    overview=scene(project,values,**common,caption="Overview / use detail sheets and connection register for dense labels")
    add("overview.svg",svg(overview).encode());add("overview.png",png(overview))
    for j,w in enumerate(windows,1):
        pic=scene(project,values,**common,viewport=w["viewport"],caption=f"Detail {j}/{len(windows)} / adjacent components may continue on other sheets")
        filename=f"detail-{j:03d}.svg";w["file"]=filename
        add(filename,svg(pic).encode())
        if j==1:add("detail-preview.png",png(pic))
    bg,panel,ink,hi,*_=THEMES[theme]
    lines=list(register_lines(inv,width));capacity=max(1,(height-140)//24)
    pages=(len(lines)+capacity-1)//capacity
    if pages+len(windows)>MAX_PAGES:raise ValueError("atlas page cap; export a smaller module")
    for j in range(pages):
        p=Scene(width,height,bg,[])
        p.text(32,22,"CONNECTION REGISTER / "+module.upper(),ink,23)
        p.text(32,56,f"Sheet {j+1}/{pages}  ·  full electrical names and pin mappings",hi,14)
        for k,line in enumerate(lines[j*capacity:(j+1)*capacity]):
            if k%2==0:p.rect(24,92+k*24,width-48,24,panel,panel,0)
            p.text(34,94+k*24,line,ink,16)
        p.text(32,height-32,"Electrical connections are explicit nets; crossing lines are not junctions.",ink,12)
        add(f"register-{j+1:03d}.svg",svg(p).encode())
    add("inventory.json",canonical(inv))
    meta={"schema_version":1,"project_hash":project_hash(project),"design_hash":design_hash(project),"trace_hash":sim.trace_hash() if sim else None,"module":module,"instance_path":context,
        "width":width,"height":height,"theme":theme,"details":windows,"register_pages":pages,"files":{k:hashlib.sha256(v).hexdigest() for k,v in sorted(payload.items())}}
    add("manifest.json",canonical(meta))
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(payload.items()):
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
    if cancel and cancel():raise RuntimeError("CANCELLED")
    atomic_write(path,buf.getvalue(),overwrite=overwrite)
    return meta
