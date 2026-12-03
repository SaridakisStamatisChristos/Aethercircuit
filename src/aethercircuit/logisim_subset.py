"""Narrow Logisim Evolution 5.0.0 / classic 2.7.1 pin-and-wire subset.
Only explicit endpoints join. Interior crossings do not join.
No upstream code or artwork is incorporated.
"""
import re
import xml.etree.ElementTree as ET
from .logic import integer
from .model import ident
from .compiler import compile_design

LOC=re.compile(r"\((-?[0-9]{1,6}),\s*(-?[0-9]{1,6})\)")
def location(text):
    m=LOC.fullmatch(text or "")
    if not m:raise ValueError("invalid wire/pin location")
    return tuple(map(int,m.groups()))

def import_logisim(source):
    if not isinstance(source,str) or len(source.encode("utf-8"))>262144:raise ValueError("XML byte cap")
    if "<!" in source.upper():raise ValueError("DTD, entities and declarations forbidden")
    try:root=ET.fromstring(source)
    except ET.ParseError as e:raise ValueError(f"XML parse error: {e}") from e
    if root.tag!="project" or root.get("version")!="1.0" or root.get("source") not in ("5.0.0","2.7.1"):raise ValueError("unsupported Logisim format/version")
    if set(root.attrib)!={"source","version"}:raise ValueError("unexpected project attribute")
    libs={}
    for e in root.findall("lib"):
        if set(e.attrib)!={"name","desc"} or list(e) or not e.get("desc","").startswith("#"):raise ValueError("external/configured library unsupported")
        if e.get("name") in libs:raise ValueError("duplicate library")
        libs[e.get("name")]=e.get("desc")
    if any(e.tag not in ("lib","main","circuit","options","mappings","toolbar") for e in root):raise ValueError("unsupported project element")
    for e in root.findall("options"):
        for a in e:
            if a.tag!="a" or a.get("name") not in ("gateUndefined","simlimit","simrand"):raise ValueError("unsupported simulation option")
            if a.get("name")=="simrand" and a.get("val")!="0":raise ValueError("random delay unsupported")
    circuits=root.findall("circuit");mains=root.findall("main")
    if len(circuits)!=1 or len(mains)!=1:raise ValueError("only one flat pin/wire circuit supported")
    circuit=circuits[0];mid=ident(circuit.get("name"))
    if mains[0].get("name")!=mid:raise ValueError("main circuit mismatch")
    if len(circuit)>2048:raise ValueError("element cap")
    points={};edges=[];pins=[]
    def point(p):
        if p not in points:points[p]=p
        return p
    def find(p):
        while p!=points[p]:points[p]=points[points[p]];p=points[p]
        return p
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:points[max(a,b)]=min(a,b)
    for e in circuit:
        if e.tag=="a":
            if e.get("name") not in ("circuit","clabel","clabelup","clabelfont","appearance"):raise ValueError("unsupported circuit property")
            continue
        if e.tag=="wire":
            if set(e.attrib)-{"from","to","buswidthpos"} or list(e):raise ValueError("unsupported wire property")
            a,b=location(e.get("from")),location(e.get("to"))
            if a==b or (a[0]!=b[0] and a[1]!=b[1]):raise ValueError("wire must be nonempty orthogonal segment")
            point(a);point(b);edges.append((a,b));continue
        if e.tag!="comp" or e.get("name")!="Pin" or libs.get(e.get("lib")) not in ("#Wiring","#Base"):raise ValueError("unsupported component; only Pin is admitted")
        if set(e.attrib)!={"name","lib","loc"}:raise ValueError("unsupported pin property")
        attrs={}
        for a in e:
            if a.tag!="a" or set(a.attrib)!={"name","val"} or list(a):raise ValueError("unsupported pin attribute syntax")
            k=a.get("name")
            if k in attrs or k not in ("label","width","output","facing","tristate","radix","appearance","labelloc","labelfont"):raise ValueError("unsupported/duplicate pin attribute "+str(k))
            attrs[k]=a.get("val")
        name=ident(attrs.get("label"))
        if any(p["id"]==name for p,_ in pins):raise ValueError("duplicate pin label")
        if attrs.get("output","false") not in ("true","false") or attrs.get("tristate","false")!="false":raise ValueError("unsupported pin mode")
        w=attrs.get("width","1")
        if not w.isdecimal() or len(w)>3:raise ValueError("invalid pin width")
        w=integer(int(w),1,256,"pin width")
        loc=point(location(e.get("loc")))
        pins.append(({"id":name,"direction":"out" if attrs.get("output")=="true" else "in","width":w},loc))
    def inside(p,a,b):
        return p!=a and p!=b and (a[0]==b[0]==p[0] and min(a[1],b[1])<p[1]<max(a[1],b[1]) or a[1]==b[1]==p[1] and min(a[0],b[0])<p[0]<max(a[0],b[0]))
    seen=set()
    for a,b in edges:
        key=tuple(sorted((a,b)))
        if key in seen:raise ValueError("duplicate wire")
        seen.add(key)
        if any(inside(p,a,b) for p in points):raise ValueError("unsplit tap or overlapping wire")
        union(a,b)
    groups={}
    for p,loc in pins:groups.setdefault(find(loc),[]).append(p)
    if {find(p) for p in points}-set(groups):raise ValueError("wire group without boundary pins")
    nets=[]
    for i,(_,group) in enumerate(sorted(groups.items())):
        widths={p["width"] for p in group}
        if len(widths)!=1:raise ValueError("bus width mismatch")
        if sum(p["direction"]=="in" for p in group)>1:raise ValueError("multiple input pins on one net unsupported")
        nets.append({"id":"n"+str(i),"width":widths.pop(),"endpoints":[["@",p["id"]] for p in group]})
    p={"schema_version":1,"project_id":"logisim_pin_import","name":"Logisim pin-wire subset","top_module":mid,"modules":[{"id":mid,"ports":[p for p,_ in pins],"instances":[],"nets":nets}],"layout":{mid:{"positions":{}}},"simulation":{},"testbenches":[]}
    compile_design(p)
    return {"project":p,"source_version":root.get("source"),"model":"flat named pins, exact widths, split orthogonal wires only; logical graph imported, physical pin/wire layout not retained","warnings":["Original wire geometry is not representable by v1 boundary port layout; explicit acknowledgement required."]}
